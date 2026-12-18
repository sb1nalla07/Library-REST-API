"""Данные для локальной демонстрации. Запускать после старта API."""

import asyncio
from datetime import UTC, datetime, timedelta

from app.config import Settings
from app.database import Database
from app.repositories.accounts import Users
from app.repositories.catalog import Authors, Books
from app.repositories.loans import Loans
from app.schemas import BookFilters, BookIn, BorrowIn
from app.services.loans import Lending, describe


async def seed():
    cfg = Settings()
    db = Database(cfg)
    try:
        async with db.sessions.begin() as session:
            admin = await Users(session).by_email(cfg.admin_email.lower())
            books = Books(session)
            if (await books.list(BookFilters()))["total"]:
                print("Каталог уже заполнен. Данные не изменены.")
                return
            author = await Authors(session).add(name="Роальд Даль")
            for title, isbn in [
                ("Матильда", "9780140328721"),
                ("Чарли и шоколадная фабрика", "9780142410318"),
            ]:
                data = BookIn(title=title, isbn=isbn, author_id=author.id, copies=1)
                book = await books.add(**data.model_dump())
                print(f"{title} · book_id={book.id}")
            today = datetime.now(UTC).date()
            backdated = today - timedelta(days=cfg.loan_days + 3)
            service = Lending(Loans(session), books, cfg, backdated)
            row = await service.create(admin, BorrowIn(book_id=book.id))
            print(f"Выдача #{row.id} · просрочка 3 дня · {describe(row, today).fine_rub} ₽")
    finally:
        await db.engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
