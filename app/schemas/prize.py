from decimal import Decimal
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PrizeOut(BaseModel):
    id: int
    slug: str
    title: str
    subtitle: str
    price_per_entry: Decimal
    total_entries: int
    sold_entries: int
    remaining_entries: int
    progress_percent: float
    status: str
    image_url: str | None = None
    winning_entry_number: int | None = None
    winner_name: str | None = None
    winner_selected_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)
