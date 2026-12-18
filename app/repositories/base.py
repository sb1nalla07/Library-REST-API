from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Base


class Repository[T: Base]:
    model: type[T]

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get(self, ident: int, *, lock=False) -> T | None:
        stmt = select(self.model).where(self.model.id == ident)
        if lock:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return await self.db.scalar(stmt)

    async def add(self, **values) -> T:
        row = self.model(**values)
        self.db.add(row)
        await self.db.flush()
        return row

    async def update(self, row: T, **values) -> T:
        for key, value in values.items():
            setattr(row, key, value)
        await self.db.flush()
        return row

    async def delete(self, row: T):
        await self.db.delete(row)
        await self.db.flush()

    async def page(self, stmt, filters, *, pairs=False):
        total = await self.db.scalar(select(func.count()).select_from(stmt.subquery()))
        result = await self.db.execute(
            stmt.order_by(self.model.id).limit(filters.limit).offset(filters.offset)
        )
        items = result.all() if pairs else result.scalars().all()
        return dict(total=total, limit=filters.limit, offset=filters.offset, items=items)
