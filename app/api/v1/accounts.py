from typing import Annotated

from fastapi import APIRouter, Query

from app.dependencies import Actor, Admin, Auth, Credentials
from app.schemas import Id, Login, Page, Refresh, Register, Search, Tokens, UserIn, UserOut

auth = APIRouter(prefix="/auth", tags=["Вход и сессии"])
users = APIRouter(prefix="/users", tags=["Читатели"])


@auth.post(
    "/register", response_model=UserOut, status_code=201, summary="Зарегистрировать читателя"
)
async def register(data: Register, service: Auth):
    return await service.register(data)


@auth.post("/login", response_model=Tokens, summary="Получить пару JWT")
async def login(data: Login, service: Auth):
    return await service.login(data)


@auth.post("/refresh", response_model=Tokens, summary="Заменить пару токенов")
async def refresh(data: Refresh, service: Auth):
    return await service.refresh(data)


@auth.post("/logout", status_code=204, summary="Завершить текущую сессию")
async def logout(credentials: Credentials, service: Auth):
    await service.logout(credentials)


@users.post("", response_model=UserOut, status_code=201, summary="Создать читателя · библиотекарь")
async def create_user(data: Register, service: Auth, actor: Admin):
    return await service.register(data)


@users.get("", response_model=Page[UserOut], summary="Найти читателей · библиотекарь")
async def list_users(filters: Annotated[Search, Query()], service: Auth, actor: Admin):
    return await service.list(filters)


@users.get("/{user_id}", response_model=UserOut, summary="Посмотреть профиль")
async def get_user(user_id: Id, actor: Actor, service: Auth):
    return await service.get(actor, user_id)


@users.put("/{user_id}", response_model=UserOut, summary="Изменить профиль")
async def update_user(user_id: Id, data: UserIn, actor: Actor, service: Auth):
    return await service.update(actor, user_id, data)


@users.delete("/{user_id}", status_code=204, summary="Удалить профиль без выдач")
async def delete_user(user_id: Id, actor: Actor, service: Auth):
    await service.delete(actor, user_id)
