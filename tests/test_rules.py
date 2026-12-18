from datetime import date, timedelta
from types import SimpleNamespace

import httpx
import pytest
from pydantic import ValidationError

from app.adapters.covers import OpenLibrary
from app.errors import AppError
from app.schemas import BookIn, Register
from app.services.loans import describe


@pytest.mark.parametrize(
    "days,returned,expected",
    [(-1, None, 0), (0, None, 0), (1, None, 10), (10, None, 100), (30, 3, 30), (10, 0, 0)],
)
def test_overdue(days, returned, expected):
    due = date(2026, 12, 31)
    row = SimpleNamespace(
        id=1,
        user_id=2,
        book_id=3,
        borrowed_on=due - timedelta(days=14),
        due_on=due,
        returned_on=None if returned is None else due + timedelta(days=returned),
        daily_fine_rub=10,
    )
    assert describe(row, due + timedelta(days=days)).fine_rub == expected


def test_bcrypt_byte_limit():
    with pytest.raises(ValidationError):
        Register(name="А", email="a@example.com", password="ю" * 37)


@pytest.mark.parametrize("isbn", ["9780140328721", "0140328726", "080442957X"])
def test_isbn(isbn):
    assert BookIn(isbn=isbn, title="Книга", copies=1, author_id=1).isbn == isbn


@pytest.mark.parametrize("code,expected", [(200, 200), (404, 404), (503, 502)])
async def test_open_library(code, expected):
    async def remote(request):
        assert request.url.params["default"] == "false"
        return httpx.Response(code, headers={"content-type": "image/jpeg"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(remote)) as http:
        service = OpenLibrary(http)
        if expected == 200:
            assert "9780140328721-M.jpg" in await service.fetch("9780140328721")
        else:
            with pytest.raises(AppError) as err:
                await service.fetch("9780140328721")
            assert err.value.status == expected


async def test_unreachable_cover():
    async def timeout(request):
        raise httpx.ReadTimeout("timeout", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(timeout)) as http:
        with pytest.raises(AppError) as err:
            await OpenLibrary(http).fetch("9780140328721")
        assert err.value.status == 502


def test_reject_null_in_text():
    with pytest.raises(ValidationError):
        BookIn(isbn="9780140328721", title="Матильда\x00", copies=1, author_id=1)
