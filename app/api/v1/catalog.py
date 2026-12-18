from typing import Annotated

from fastapi import APIRouter, Query, Response, UploadFile

from app.dependencies import Actor, Admin, BookService, WriterService
from app.schemas import (
    AuthorIn,
    AuthorOut,
    BookFilters,
    BookIn,
    BookOut,
    Cover,
    Id,
    Page,
    Scan,
    Search,
)

authors = APIRouter(prefix="/authors", tags=["Авторы"])
books = APIRouter(prefix="/books", tags=["Книги"])


@authors.post(
    "", response_model=AuthorOut, status_code=201, summary="Добавить автора · библиотекарь"
)
async def create_author(data: AuthorIn, service: WriterService, actor: Admin):
    return await service.create(data)


@authors.get("", response_model=Page[AuthorOut], summary="Поиск по имени")
async def list_authors(filters: Annotated[Search, Query()], service: WriterService, actor: Actor):
    return await service.list(filters)


@authors.get("/{author_id}", response_model=AuthorOut, summary="Получить автора")
async def get_author(author_id: Id, service: WriterService, actor: Actor):
    return await service.get(author_id)


@authors.put("/{author_id}", response_model=AuthorOut, summary="Изменить автора · библиотекарь")
async def update_author(author_id: Id, data: AuthorIn, service: WriterService, actor: Admin):
    return await service.update(author_id, data)


@authors.delete("/{author_id}", status_code=204, summary="Удалить автора · библиотекарь")
async def delete_author(author_id: Id, service: WriterService, actor: Admin):
    await service.delete(author_id)


@books.post("", response_model=BookOut, status_code=201, summary="Добавить книгу · библиотекарь")
async def create_book(data: BookIn, service: BookService, actor: Admin):
    return await service.create(data)


@books.get("", response_model=Page[BookOut], summary="Поиск по названию, ISBN, автору и наличию")
async def list_books(filters: Annotated[BookFilters, Query()], service: BookService, actor: Actor):
    return await service.list(filters)


@books.get("/{book_id}", response_model=BookOut, summary="Посмотреть книгу и остаток")
async def get_book(book_id: Id, service: BookService, actor: Actor):
    return await service.get(book_id)


@books.put("/{book_id}", response_model=BookOut, summary="Изменить книгу · библиотекарь")
async def update_book(book_id: Id, data: BookIn, service: BookService, actor: Admin):
    return await service.update(book_id, data)


@books.delete("/{book_id}", status_code=204, summary="Удалить книгу · библиотекарь")
async def delete_book(book_id: Id, service: BookService, actor: Admin):
    await service.delete(book_id)


@books.get("/{book_id}/cover", response_model=Cover, summary="Проверить обложку в Open Library")
async def get_cover(book_id: Id, service: BookService, actor: Actor):
    return await service.cover(book_id)


@books.post(
    "/{book_id}/scans/{page}",
    response_model=Scan,
    summary="Загрузить или заменить страницу · библиотекарь",
)
async def upload_scan(book_id: Id, page: Id, file: UploadFile, service: BookService, actor: Admin):
    return await service.upload(book_id, page, file)


@books.get(
    "/{book_id}/scans/{page}",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}}},
    summary="Скачать страницу",
)
async def download_scan(book_id: Id, page: Id, service: BookService, actor: Actor):
    return Response(
        await service.download(book_id, page),
        media_type="image/jpeg",
        headers={"Cache-Control": "private, no-store"},
    )


@books.delete("/{book_id}/scans/{page}", status_code=204, summary="Удалить страницу · библиотекарь")
async def remove_scan(book_id: Id, page: Id, service: BookService, actor: Admin):
    await service.remove_scan(book_id, page)
