from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Entry, Prize, User
from ..schemas.entry import EntryCreate, EntryOut, EntryPurchaseResult
from ..security import get_current_user
from .prizes import to_out

router = APIRouter(prefix="/api/entries", tags=["entries"])


@router.post("", response_model=EntryPurchaseResult, status_code=201)
def create_entries(
    payload: EntryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # with_for_update() becomes useful with PostgreSQL and prevents two purchases
    # from claiming the same final spots at the same time.
    prize = db.scalar(
        select(Prize).where(Prize.id == payload.prize_id).with_for_update()
    )
    if not prize:
        raise HTTPException(status_code=404, detail="Prize not found")
    if prize.status != "active":
        raise HTTPException(status_code=409, detail="This draw is not accepting entries")

    remaining = prize.total_entries - prize.sold_entries
    if payload.quantity > remaining:
        raise HTTPException(
            status_code=409,
            detail=f"Only {remaining} entries remain",
        )

    start = prize.sold_entries + 1
    numbers = list(range(start, start + payload.quantity))

    for number in numbers:
        db.add(
            Entry(
                prize_id=prize.id,
                user_id=current_user.id,
                user_email=current_user.email,
                entry_number=number,
            )
        )

    prize.sold_entries += payload.quantity
    if prize.sold_entries >= prize.total_entries:
        prize.status = "sold_out"

    db.commit()

    return EntryPurchaseResult(
        prize_id=prize.id,
        quantity=payload.quantity,
        entry_numbers=numbers,
        sold_entries=prize.sold_entries,
        remaining_entries=prize.total_entries - prize.sold_entries,
    )


@router.get("", response_model=list[EntryOut])
def list_entries(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    entries = db.scalars(
        select(Entry)
        .where(
            or_(
                Entry.user_id == current_user.id,
                and_(Entry.user_id.is_(None), Entry.user_email == current_user.email),
            )
        )
        .order_by(Entry.id.desc())
    ).all()
    return [
        EntryOut(
            id=entry.id,
            prize_id=entry.prize_id,
            user_email=entry.user_email,
            entry_number=entry.entry_number,
            prize=to_out(entry.prize),
        )
        for entry in entries
    ]
