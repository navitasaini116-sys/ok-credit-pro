from datetime import date
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class InputModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class OtpRequest(InputModel):
    phone: str = Field(min_length=10, max_length=20)


class OtpVerify(InputModel):
    phone: str = Field(min_length=10, max_length=20)
    otp: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class BusinessIn(InputModel):
    name: str = Field(min_length=1, max_length=120)
    category: str | None = Field(default=None, max_length=60)
    language: str = Field(default="en", min_length=2, max_length=5)
    upi_id: str | None = Field(default=None, max_length=80)


class CustomerIn(InputModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    due_date: date | None = None


class TxnIn(InputModel):
    kind: Literal["given", "received"]
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2, description="Rupees; converted to paise")
    note: str | None = Field(default=None, max_length=500)
    txn_date: date | None = None
    send_sms: bool = False
