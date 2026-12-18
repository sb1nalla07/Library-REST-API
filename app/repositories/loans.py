from sqlalchemy import select

from app.models import Borrowing

from .base import Repository


class Loans(Repository[Borrowing]):
    model = Borrowing

    async def active(self, user_id, book_id):
        return await self.db.scalar(
            select(Borrowing.id).where(
                Borrowing.user_id == user_id,
                Borrowing.book_id == book_id,
                Borrowing.returned_on.is_(None),
            )
        )

    async def list(self, filters, user_id, today):
        stmt = select(Borrowing)
        if user_id:
            stmt = stmt.where(Borrowing.user_id == user_id)
        if filters.book_id:
            stmt = stmt.where(Borrowing.book_id == filters.book_id)
        if filters.status == "returned":
            stmt = stmt.where(Borrowing.returned_on.is_not(None))
        if filters.status in ("active", "overdue"):
            stmt = stmt.where(Borrowing.returned_on.is_(None))
        if filters.status == "overdue":
            stmt = stmt.where(Borrowing.due_on < today)
        return await self.page(stmt, filters)
