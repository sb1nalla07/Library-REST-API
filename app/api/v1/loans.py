from typing import Annotated

from fastapi import APIRouter, Query

from app.dependencies import Actor, Admin, LoanService
from app.schemas import BorrowIn, BorrowOut, BorrowUpdate, Id, LoanFilters, Page

router = APIRouter(prefix="/borrowings", tags=["Выдачи"])


@router.post("", response_model=BorrowOut, status_code=201, summary="Взять книгу на свой аккаунт")
async def borrow(data: BorrowIn, actor: Actor, service: LoanService):
    return await service.create(actor, data)


@router.get("", response_model=Page[BorrowOut], summary="Получить историю выдач и начисления")
async def list_loans(filters: Annotated[LoanFilters, Query()], actor: Actor, service: LoanService):
    return await service.list(actor, filters)


@router.get("/{borrowing_id}", response_model=BorrowOut, summary="Посмотреть срок и штраф")
async def get_loan(borrowing_id: Id, actor: Actor, service: LoanService):
    return await service.get(actor, borrowing_id)


@router.put("/{borrowing_id}", response_model=BorrowOut, summary="Вернуть книгу")
async def update_loan(borrowing_id: Id, data: BorrowUpdate, actor: Actor, service: LoanService):
    return await service.update(actor, borrowing_id, data)


@router.delete(
    "/{borrowing_id}", status_code=204, summary="Удалить завершённую выдачу · библиотекарь"
)
async def delete_loan(borrowing_id: Id, actor: Admin, service: LoanService):
    await service.delete(actor, borrowing_id)
