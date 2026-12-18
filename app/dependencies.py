from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.covers import OpenLibrary
from app.adapters.storage import S3Storage
from app.config import Settings
from app.errors import Forbidden
from app.models import User
from app.repositories.accounts import Users
from app.repositories.catalog import Authors, Books
from app.repositories.loans import Loans
from app.services.accounts import Accounts
from app.services.catalog import Catalog, Writers
from app.services.loans import Lending


async def session(request: Request):
    async with request.app.state.db.sessions.begin() as db:
        yield db


async def config(request: Request):
    return request.app.state.settings


async def covers(request: Request):
    return request.app.state.covers


async def storage(request: Request):
    return request.app.state.storage


async def today():
    return datetime.now(UTC).date()


DB = Annotated[AsyncSession, Depends(session, scope="function")]
Cfg = Annotated[Settings, Depends(config)]
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


async def users(db: DB):
    return Users(db)


async def authors(db: DB):
    return Authors(db)


async def books(db: DB):
    return Books(db)


async def loans(db: DB):
    return Loans(db)


async def accounts(repo: Annotated[Users, Depends(users)], cfg: Cfg):
    return Accounts(repo, cfg)


Auth = Annotated[Accounts, Depends(accounts)]


async def current(service: Auth, credentials: Credentials):
    return await service.authenticate(credentials)


Actor = Annotated[User, Depends(current)]


async def admin(actor: Actor):
    if not actor.is_admin:
        raise Forbidden()
    return actor


Admin = Annotated[User, Depends(admin)]


async def writers(repo: Annotated[Authors, Depends(authors)]):
    return Writers(repo)


WriterService = Annotated[Writers, Depends(writers)]
BookRepo = Annotated[Books, Depends(books)]


async def catalog(
    repo: BookRepo,
    service: WriterService,
    external: Annotated[OpenLibrary, Depends(covers)],
    files: Annotated[S3Storage, Depends(storage)],
):
    return Catalog(repo, service, external, files)


async def lending(
    repo: Annotated[Loans, Depends(loans)],
    catalog_repo: BookRepo,
    cfg: Cfg,
    now: Annotated[date, Depends(today)],
):
    return Lending(repo, catalog_repo, cfg, now)


BookService = Annotated[Catalog, Depends(catalog)]
LoanService = Annotated[Lending, Depends(lending)]
