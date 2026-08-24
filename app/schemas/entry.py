from pydantic import BaseModel, EmailStr, Field

from .prize import PrizeOut


class EntryCreate(BaseModel):
    prize_id: int
    quantity: int = Field(ge=1, le=20)


class EntryOut(BaseModel):
    id: int
    prize_id: int
    user_email: EmailStr
    entry_number: int
    prize: PrizeOut

    model_config = {"from_attributes": True}


class EntryPurchaseResult(BaseModel):
    prize_id: int
    quantity: int
    entry_numbers: list[int]
    sold_entries: int
    remaining_entries: int
