from datetime import date
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StringConstraints,
    field_validator,
)

Id = Annotated[int, Field(gt=0, le=2147483647)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*")
    @classmethod
    def validate_text(cls, value):
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("Нулевой символ недопустим")
        return value


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserIn(Input):
    name: Name
    email: EmailStr


class Register(UserIn):
    password: SecretStr = Field(min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def check_bytes(cls, v):
        if len(v.get_secret_value().encode()) > 72:
            raise ValueError("Пароль длиннее 72 байт")
        return v


class Login(Input):
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=72)


class UserOut(Output):
    id: int
    email: EmailStr
    name: str
    is_admin: bool


class Refresh(Input):
    refresh_token: SecretStr = Field(max_length=2048)


class Tokens(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"


class AuthorIn(Input):
    name: Name


class AuthorOut(Output):
    id: int
    name: str


class BookIn(Input):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=250)]
    isbn: str = Field(pattern=r"^(?:[0-9]{13}|[0-9]{9}[0-9X])$", examples=["9780140328721"])
    author_id: Id
    copies: int = Field(ge=1, le=100000)

    @field_validator("isbn")
    @classmethod
    def checksum(cls, v):
        digits = [10 if c == "X" else int(c) for c in v]
        if len(v) == 10:
            invalid = sum((10 - i) * d for i, d in enumerate(digits)) % 11
        else:
            invalid = sum((1 if i % 2 == 0 else 3) * d for i, d in enumerate(digits)) % 10
        if invalid:
            raise ValueError("Некорректная контрольная цифра ISBN")
        return v


class BookOut(Output):
    id: int
    title: str
    isbn: str
    author_id: int
    copies: int
    available: int


class BorrowIn(Input):
    book_id: Id


class BorrowUpdate(Input):
    status: Literal["returned"]


class BorrowOut(Output):
    id: int
    book_id: int
    user_id: int
    borrowed_on: date
    due_on: date
    returned_on: date | None
    daily_fine_rub: int
    overdue_days: int
    fine_rub: int


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


class Paging(Input):
    limit: int = Field(20, ge=1, le=100)
    offset: int = Field(0, ge=0, le=2147483647)


class Search(Paging):
    q: str | None = Field(None, max_length=120)


class BookFilters(Search):
    author_id: Id | None = None
    available: bool | None = None


class LoanFilters(Paging):
    book_id: Id | None = None
    user_id: Id | None = None
    status: Literal["active", "returned", "overdue"] | None = None


class Scan(BaseModel):
    book_id: int
    page: int
    size: int


class ErrorInfo(BaseModel):
    code: str
    message: str
    field: str | None = None
    details: dict = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    error: ErrorInfo
    request_id: str


class Cover(BaseModel):
    url: str
