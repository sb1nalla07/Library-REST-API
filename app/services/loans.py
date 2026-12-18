from datetime import date, timedelta

from app.config import Settings
from app.errors import Conflict, Forbidden, NotFound
from app.repositories.catalog import Books
from app.repositories.loans import Loans
from app.schemas import BorrowOut


def describe(loan, today: date) -> BorrowOut:
    late = max(0, ((loan.returned_on or today) - loan.due_on).days)
    return BorrowOut(
        id=loan.id,
        user_id=loan.user_id,
        book_id=loan.book_id,
        borrowed_on=loan.borrowed_on,
        due_on=loan.due_on,
        returned_on=loan.returned_on,
        daily_fine_rub=loan.daily_fine_rub,
        overdue_days=late,
        fine_rub=late * loan.daily_fine_rub,
    )


class Lending:
    def __init__(self, repo: Loans, books: Books, cfg: Settings, today: date):
        self.repo, self.books, self.cfg, self.today = repo, books, cfg, today

    async def create(self, actor, data):
        # Сначала блокируем книгу, затем считаем выдачи отдельным запросом в READ COMMITTED.
        book = await self.books.get(data.book_id, lock=True)
        if not book:
            raise NotFound("book", data.book_id)
        if await self.repo.active(actor.id, book.id):
            raise Conflict("ALREADY_BORROWED", "У вас уже есть экземпляр этой книги")
        if await self.books.issued(book.id) >= book.copies:
            raise Conflict("NO_COPIES", "Нет свободных экземпляров")
        row = await self.repo.add(
            user_id=actor.id,
            book_id=book.id,
            borrowed_on=self.today,
            due_on=self.today + timedelta(days=self.cfg.loan_days),
            daily_fine_rub=self.cfg.daily_fine_rub,
        )
        return describe(row, self.today)

    async def list(self, actor, filters):
        if not actor.is_admin and filters.user_id not in (None, actor.id):
            raise Forbidden()
        page = await self.repo.list(
            filters, filters.user_id if actor.is_admin else actor.id, self.today
        )
        page["items"] = [describe(x, self.today) for x in page["items"]]
        return page

    async def find(self, actor, ident, lock=False):
        row = await self.repo.get(ident, lock=lock)
        if not row or (not actor.is_admin and row.user_id != actor.id):
            raise NotFound("borrowing", ident)
        return row

    async def get(self, actor, ident):
        return describe(await self.find(actor, ident), self.today)

    async def update(self, actor, ident, data):
        row = await self.find(actor, ident, True)
        if data.status == "returned" and row.returned_on is None:
            await self.repo.update(row, returned_on=self.today)
        return describe(row, self.today)

    async def delete(self, actor, ident):
        row = await self.find(actor, ident, True)
        if not row.returned_on:
            raise Conflict("LOAN_ACTIVE", "Сначала верните книгу")
        await self.repo.delete(row)
