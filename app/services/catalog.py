import asyncio
from io import BytesIO

from PIL import Image, ImageOps

from app.adapters.covers import OpenLibrary
from app.adapters.storage import S3Storage
from app.errors import AppError, Conflict, NotFound
from app.repositories.catalog import Authors, Books
from app.schemas import BookOut, Scan


class Writers:
    def __init__(self, repo: Authors):
        self.repo = repo

    async def get(self, ident, lock=False):
        row = await self.repo.get(ident, lock=lock)
        if not row:
            raise NotFound("author", ident)
        return row

    async def list(self, filters):
        return await self.repo.list(filters)

    async def create(self, data):
        return await self.repo.add(**data.model_dump())

    async def update(self, ident, data):
        return await self.repo.update(await self.get(ident, True), **data.model_dump())

    async def delete(self, ident):
        await self.repo.delete(await self.get(ident, True))


def book_view(book, available):
    return BookOut(
        id=book.id,
        title=book.title,
        isbn=book.isbn,
        author_id=book.author_id,
        copies=book.copies,
        available=available,
    )


def normalize_scan(raw):
    try:
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG"]) as img:
            if img.width * img.height > 16_000_000:
                raise AppError(413, "IMAGE_TOO_LARGE", "Максимум 16 мегапикселей")
            photo = ImageOps.exif_transpose(img).convert("RGB")
            out = BytesIO()
            photo.save(out, format="JPEG", quality=90)
            return out.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as e:
        raise AppError(422, "INVALID_SCAN", "Нужен корректный JPEG или PNG", "file") from e


class Catalog:
    def __init__(self, books: Books, writers: Writers, covers: OpenLibrary, storage: S3Storage):
        self.books, self.writers, self.covers, self.storage = books, writers, covers, storage

    async def find(self, ident, lock=False):
        book = await self.books.get(ident, lock=lock)
        if not book:
            raise NotFound("book", ident)
        return book

    async def list(self, filters):
        page = await self.books.list(filters)
        page["items"] = [book_view(book, left) for book, left in page["items"]]
        return page

    async def create(self, data):
        await self.writers.get(data.author_id)
        book = await self.books.add(**data.model_dump())
        return book_view(book, book.copies)

    async def get(self, ident):
        book = await self.find(ident)
        return book_view(book, book.copies - await self.books.issued(ident))

    async def update(self, ident, data):
        book = await self.find(ident, True)
        await self.writers.get(data.author_id)
        issued = await self.books.issued(ident)
        if data.copies < issued:
            raise Conflict("COPIES_IN_USE", "Число экземпляров меньше числа активных выдач")
        await self.books.update(book, **data.model_dump())
        return book_view(book, book.copies - issued)

    async def delete(self, ident):
        book = await self.find(ident, True)
        if await self.storage.any(f"books/{book.storage_id}/"):
            raise Conflict("HAS_SCANS", "Сначала удалите сканы")
        await self.books.delete(book)

    async def cover(self, ident):
        book = await self.find(ident)
        return {"url": await self.covers.fetch(book.isbn)}

    async def key(self, ident, page, lock=False):
        book = await self.find(ident, lock)
        return f"books/{book.storage_id}/{page}.jpg"

    async def upload(self, ident, page, file):
        limit = 5 * 1024 * 1024
        raw = await file.read(limit + 1)
        if len(raw) > limit:
            raise AppError(413, "FILE_TOO_LARGE", "Файл больше 5 МиБ", "file")
        data = await asyncio.to_thread(normalize_scan, raw)
        await self.storage.put(await self.key(ident, page, True), data)
        return Scan(book_id=ident, page=page, size=len(data))

    async def download(self, ident, page):
        return await self.storage.get(await self.key(ident, page))

    async def remove_scan(self, ident, page):
        await self.storage.delete(await self.key(ident, page, True))
