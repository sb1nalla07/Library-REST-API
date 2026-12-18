import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import bcrypt
import jwt

from app.config import Settings
from app.errors import Conflict, Forbidden, NotFound, Unauthorized
from app.repositories.accounts import Users
from app.schemas import Register, Tokens


async def hash_password(value: str):
    if len(value.encode()) > 72:
        raise ValueError("Длина пароля превышает 72 байта")
    return (
        await asyncio.to_thread(lambda: bcrypt.hashpw(value.encode(), bcrypt.gensalt(rounds=12)))
    ).decode()


async def bootstrap(repo: Users, config: Settings):
    email = config.admin_email.lower()
    if not await repo.by_email(email):
        await repo.add(
            name="Библиотекарь",
            email=email,
            is_admin=True,
            password_hash=await hash_password(config.admin_password.get_secret_value()),
        )


class Accounts:
    def __init__(self, repo: Users, config: Settings):
        self.repo = repo
        self.cfg = config

    async def register(self, data: Register):
        email = data.email.lower()
        if await self.repo.by_email(email):
            raise Conflict("EMAIL_TAKEN", "Email уже занят")
        return await self.repo.add(
            email=email,
            name=data.name,
            password_hash=await hash_password(data.password.get_secret_value()),
        )

    async def login(self, data):
        user = await self.repo.by_email(data.email.lower())
        password = data.password.get_secret_value().encode()
        if (
            not user
            or len(password) > 72
            or not await asyncio.to_thread(bcrypt.checkpw, password, user.password_hash.encode())
        ):
            raise Unauthorized()
        return await self.issue(user.id)

    async def issue(self, user_id):
        now = datetime.now(UTC)
        expires = now + timedelta(days=self.cfg.refresh_days)
        sid = uuid4()
        await self.repo.start(sid, user_id, expires)

        def sign(kind, exp):
            return jwt.encode(
                dict(sub=str(user_id), sid=str(sid), typ=kind, iat=now, exp=exp, iss="library-api"),
                self.cfg.jwt_secret.get_secret_value(),
                algorithm="HS256",
            )

        return Tokens(
            access_token=sign("access", now + timedelta(minutes=self.cfg.access_minutes)),
            refresh_token=sign("refresh", expires),
        )

    def decode(self, token, kind):
        try:
            claims = jwt.decode(
                token,
                self.cfg.jwt_secret.get_secret_value(),
                algorithms=["HS256"],
                issuer="library-api",
                options={"require": ["exp", "iat", "sub", "typ", "sid"]},
            )
            if claims["typ"] != kind:
                raise Unauthorized()
            return UUID(claims["sid"]), int(claims["sub"])
        except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError) as exc:
            raise Unauthorized() from exc

    async def authenticate(self, credentials):
        if not credentials:
            raise Unauthorized()
        user = await self.repo.current(*self.decode(credentials.credentials, "access"))
        if not user:
            raise Unauthorized()
        return user

    async def refresh(self, data):
        user_id = await self.repo.consume(
            *self.decode(data.refresh_token.get_secret_value(), "refresh")
        )
        if not user_id:
            raise Unauthorized()
        return await self.issue(user_id)

    async def logout(self, credentials):
        if not credentials or not await self.repo.consume(
            *self.decode(credentials.credentials, "access")
        ):
            raise Unauthorized()

    async def list(self, filters):
        return await self.repo.list(filters)

    async def get(self, actor, ident, lock=False):
        if not actor.is_admin and actor.id != ident:
            raise Forbidden()
        user = await self.repo.get(ident, lock=lock)
        if not user:
            raise NotFound("user", ident)
        return user

    async def update(self, actor, ident, data):
        user = await self.get(actor, ident, True)
        email = data.email.lower()
        if user.is_admin and user.email != email:
            raise Conflict("ADMIN_EMAIL", "Адрес библиотекаря задан в конфигурации")
        return await self.repo.update(user, email=email, name=data.name)

    async def delete(self, actor, ident):
        user = await self.get(actor, ident, True)
        if user.is_admin:
            raise Forbidden()
        await self.repo.delete(user)
