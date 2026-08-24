from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Prize
from ..schemas.admin import DrawStatusOut

router = APIRouter(prefix="/api/draws", tags=["draws"])


def as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def finalize_expired_reveal(prize: Prize, db: Session, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    if prize.status != "revealing" or not prize.reveal_started_at or not prize.reveal_duration_seconds:
        return False
    ends_at = as_utc(prize.reveal_started_at) + timedelta(seconds=prize.reveal_duration_seconds)
    if now < ends_at:
        return False
    prize.status = "completed"
    db.commit()
    db.refresh(prize)
    return True


@router.get("/{prize_id}/status", response_model=DrawStatusOut)
def draw_status(prize_id: int, db: Session = Depends(get_db)):
    prize = db.get(Prize, prize_id)
    if not prize:
        raise HTTPException(status_code=404, detail="Draw not found")
    now = datetime.now(timezone.utc)
    finalize_expired_reveal(prize, db, now)
    reveal_finished = prize.status == "completed"
    return DrawStatusOut(
        prize_id=prize.id,
        prize_title=prize.title,
        total_entries=prize.total_entries,
        sold_entries=prize.sold_entries,
        status=prize.status,
        server_time=now,
        reveal_started_at=prize.reveal_started_at,
        reveal_duration_seconds=prize.reveal_duration_seconds,
        winning_entry_number=prize.winning_entry_number if reveal_finished else None,
        winner_name=prize.winner_name if reveal_finished else None,
        winner_selected_at=prize.winner_selected_at if reveal_finished else None,
    )
