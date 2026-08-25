from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, EmailStr, Field


class PrizeCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    title: str = Field(min_length=2, max_length=200)
    subtitle: str = Field(default="", max_length=300)
    price_per_entry: Decimal = Field(default=Decimal("1.00"), gt=0)
    total_entries: int = Field(ge=1)


class PrizeUpdate(BaseModel):
    slug: str | None = Field(default=None, min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    title: str | None = Field(default=None, min_length=2, max_length=200)
    subtitle: str | None = Field(default=None, max_length=300)
    price_per_entry: Decimal | None = Field(default=None, gt=0)
    total_entries: int | None = Field(default=None, ge=1)


class AdminEntryOut(BaseModel):
    id: int
    prize_id: int
    user_id: int | None
    user_email: EmailStr
    user_name: str | None
    entry_number: int


class WinnerOut(BaseModel):
    prize_id: int
    prize_slug: str
    prize_title: str
    winning_entry_number: int
    winner_user_id: int | None
    winner_email: EmailStr
    winner_name: str
    selected_at: datetime
    status: str
    reveal_started_at: datetime
    reveal_duration_seconds: int


class PublicWinnerOut(BaseModel):
    prize_id: int
    prize_slug: str
    prize_title: str
    winning_entry_number: int
    winner_name: str
    selected_at: datetime
    status: str
    image_url: str | None = None


class DrawStatusOut(BaseModel):
    prize_id: int
    prize_title: str
    total_entries: int
    sold_entries: int
    status: str
    server_time: datetime
    reveal_started_at: datetime | None
    reveal_duration_seconds: int | None
    winning_entry_number: int | None
    winner_name: str | None
    winner_selected_at: datetime | None
