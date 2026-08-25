from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Prize
from ..schemas.prize import PrizeOut

router = APIRouter(prefix="/api/prizes", tags=["prizes"])


def to_out(prize: Prize) -> PrizeOut:
    remaining = max(prize.total_entries - prize.sold_entries, 0)
    progress = round((prize.sold_entries / prize.total_entries) * 100, 1) if prize.total_entries else 0
    return PrizeOut(
        id=prize.id,
        slug=prize.slug,
        title=prize.title,
        subtitle=prize.subtitle,
        price_per_entry=prize.price_per_entry,
        total_entries=prize.total_entries,
        sold_entries=prize.sold_entries,
        remaining_entries=remaining,
        progress_percent=progress,
        status=prize.status,
        image_url=prize.image_url,
        winning_entry_number=prize.winning_entry_number,
        winner_name=prize.winner_name,
        winner_selected_at=prize.winner_selected_at,
    )


@router.get("", response_model=list[PrizeOut])
def list_prizes(db: Session = Depends(get_db)):
    prizes = db.scalars(select(Prize).where(Prize.status == "active").order_by(Prize.id)).all()
    return [to_out(p) for p in prizes]


@router.get("/{prize_id}", response_model=PrizeOut)
def get_prize(prize_id: int, db: Session = Depends(get_db)):
    prize = db.get(Prize, prize_id)
    if not prize or prize.status != "active":
        raise HTTPException(status_code=404, detail="Prize not found")
    return to_out(prize)
