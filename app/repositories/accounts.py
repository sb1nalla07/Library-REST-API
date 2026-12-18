from sqlalchemy import delete, func, select

from app.models import SessionToken, User

from .base import Repository


class Users(Repository[User]):
    model = User

    async def by_email(self, email):
        return await self.db.scalar(select(User).where(User.email == email))

    async def list(self, filters):
        stmt = select(User)
        if filters.q:
            stmt = stmt.where(
                User.name.icontains(filters.q, autoescape=True)
                | User.email.icontains(filters.q, autoescape=True)
            )
        return await self.page(stmt, filters)

    async def start(self, sid, user_id, expires):
        await self.db.execute(
            delete(SessionToken).where(
                SessionToken.user_id == user_id, SessionToken.expires_at <= func.now()
            )
        )
        self.db.add(SessionToken(id=sid, user_id=user_id, expires_at=expires))
        await self.db.flush()

    async def current(self, sid, user_id):
        return await self.db.scalar(
            select(User)
            .join(SessionToken)
            .where(SessionToken.id == sid, User.id == user_id, SessionToken.expires_at > func.now())
        )

    async def consume(self, sid, user_id):
        # Атомарно забираем сессию. При параллельном refresh победит один запрос.
        return await self.db.scalar(
            delete(SessionToken)
            .where(
                SessionToken.id == sid,
                SessionToken.user_id == user_id,
                SessionToken.expires_at > func.now(),
            )
            .returning(SessionToken.user_id)
        )
