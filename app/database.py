from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models import Base
from app.repositories.accounts import Users
from app.services.accounts import bootstrap


class Database:
    def __init__(self, cfg):
        self.engine = create_async_engine(
            cfg.database_url, pool_pre_ping=True, hide_parameters=True
        )
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    async def initialize(self, cfg):
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with self.sessions.begin() as session:
            await bootstrap(Users(session), cfg)
