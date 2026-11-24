from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
)


def _normalize_code(value):
    return value.strip().upper() if isinstance(value, str) else value


CurrencyCode = Annotated[
    str,
    BeforeValidator(_normalize_code),
    Field(pattern=r"^[A-Z]{3}$"),
]

Money = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]


class UserCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    default_currency: CurrencyCode | None = None


class CategoryCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)


class CurrencyCreate(BaseModel):
    code: CurrencyCode
    rate: Decimal = Field(gt=0, max_digits=18, decimal_places=6)


class RecordCreate(BaseModel):
    user_id: int = Field(gt=0)
    category_id: int = Field(gt=0)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: CurrencyCode | None = None


class RecordDTO(BaseModel):
    user_id: int = Field(gt=0)
    category_id: int = Field(gt=0)
    currency_id: int = Field(gt=0)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)


class CurrencyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    rate: Money


class UserOut(BaseModel):
    id: int
    name: str
    default_currency_id: int
    default_currency: str


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class RecordOut(BaseModel):
    id: int
    user_id: int
    category_id: int
    currency_id: int
    currency: str
    amount: Money
    created_at: datetime