from sqlalchemy import func, select

from app.models import Author, Book, Borrowing

from .base import Repository


class Authors(Repository[Author]):
    model = Author

    async def list(self, filters):
        stmt = select(Author)
        if filters.q:
            stmt = stmt.where(Author.name.icontains(filters.q, autoescape=True))
        return await self.page(stmt, filters)


class Books(Repository[Book]):
    model = Book

    async def issued(self, book_id):
        return await self.db.scalar(
            select(func.count())
            .select_from(Borrowing)
            .where(Borrowing.book_id == book_id, Borrowing.returned_on.is_(None))
        )

    async def list(self, filters):
        issued = (
            select(func.count())
            .select_from(Borrowing)
            .where(Borrowing.book_id == Book.id, Borrowing.returned_on.is_(None))
            .correlate(Book)
            .scalar_subquery()
        )
        left = Book.copies - issued
        stmt = select(Book, left)
        if filters.q:
            stmt = stmt.where(
                Book.title.icontains(filters.q, autoescape=True)
                | Book.isbn.contains(filters.q, autoescape=True)
            )
        if filters.author_id:
            stmt = stmt.where(Book.author_id == filters.author_id)
        if filters.available is not None:
            stmt = stmt.where(left > 0 if filters.available else left == 0)
        return await self.page(stmt, filters, pairs=True)
