from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Prize
from ..schemas.admin import PublicWinnerOut
from .draws import finalize_expired_reveal

router = APIRouter(prefix="/api/winners", tags=["winners"])


@router.get("", response_model=list[PublicWinnerOut])
def list_winners(db: Session = Depends(get_db)):
    revealing = db.scalars(select(Prize).where(Prize.status == "revealing")).all()
    for prize in revealing:
        finalize_expired_reveal(prize, db)
    prizes = db.scalars(select(Prize).where(Prize.status == "completed").order_by(Prize.winner_selected_at.desc())).all()
    return [PublicWinnerOut(prize_id=p.id, prize_slug=p.slug, prize_title=p.title,
                            winning_entry_number=p.winning_entry_number, winner_name=p.winner_name,
                            selected_at=p.winner_selected_at, status=p.status, image_url=p.image_url) for p in prizes]
