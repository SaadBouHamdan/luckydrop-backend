from datetime import datetime, timezone
import logging
from secrets import choice

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from ..database import get_db
from ..models import Entry, Prize, User
from ..routers.prizes import to_out
from ..schemas.admin import AdminEntryOut, PrizeCreate, PrizeUpdate, WinnerOut
from ..schemas.prize import PrizeOut
from ..security import get_current_admin
from ..services.prize_images import destroy_image, read_and_validate_image, upload_image

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(get_current_admin)])
logger = logging.getLogger(__name__)


def winner_out(prize: Prize) -> WinnerOut:
    return WinnerOut(
        prize_id=prize.id, prize_slug=prize.slug, prize_title=prize.title,
        winning_entry_number=prize.winning_entry_number, winner_user_id=prize.winner_user_id,
        winner_email=prize.winner_email, winner_name=prize.winner_name,
        selected_at=prize.winner_selected_at, status=prize.status,
        reveal_started_at=prize.reveal_started_at,
        reveal_duration_seconds=prize.reveal_duration_seconds,
    )


@router.get("/prizes", response_model=list[PrizeOut])
def list_draws(db: Session = Depends(get_db)):
    return [to_out(prize) for prize in db.scalars(select(Prize).order_by(Prize.id)).all()]


@router.get("/prizes/{prize_id}/entries", response_model=list[AdminEntryOut])
def list_draw_entries(prize_id: int, db: Session = Depends(get_db)):
    if not db.get(Prize, prize_id):
        raise HTTPException(status_code=404, detail="Prize not found")
    entries = db.scalars(select(Entry).where(Entry.prize_id == prize_id).order_by(Entry.entry_number)).all()
    return [AdminEntryOut(id=e.id, prize_id=e.prize_id, user_id=e.user_id, user_email=e.user_email,
                          user_name=e.user.full_name if e.user else None, entry_number=e.entry_number) for e in entries]


@router.post("/prizes", response_model=PrizeOut, status_code=201)
def create_prize(payload: PrizeCreate, db: Session = Depends(get_db)):
    if db.scalar(select(Prize).where(Prize.slug == payload.slug)):
        raise HTTPException(status_code=409, detail="A prize with this slug already exists")
    prize = Prize(**payload.model_dump(), sold_entries=0, status="active")
    db.add(prize)
    db.commit()
    db.refresh(prize)
    return to_out(prize)


@router.put("/prizes/{prize_id}", response_model=PrizeOut)
def update_prize(prize_id: int, payload: PrizeUpdate, db: Session = Depends(get_db)):
    prize = db.get(Prize, prize_id)
    if not prize:
        raise HTTPException(status_code=404, detail="Prize not found")
    if prize.status == "completed":
        raise HTTPException(status_code=409, detail="Completed draws cannot be edited")
    values = payload.model_dump(exclude_unset=True)
    if "total_entries" in values and values["total_entries"] < prize.sold_entries:
        raise HTTPException(status_code=409, detail="Entry cap cannot be below sold entries")
    if "slug" in values and db.scalar(select(Prize).where(Prize.slug == values["slug"], Prize.id != prize.id)):
        raise HTTPException(status_code=409, detail="A prize with this slug already exists")
    for field, value in values.items():
        setattr(prize, field, value)
    if prize.status != "archived":
        prize.status = "sold_out" if prize.sold_entries >= prize.total_entries else "active"
    db.commit()
    db.refresh(prize)
    return to_out(prize)


@router.post("/prizes/{prize_id}/image", response_model=PrizeOut)
async def replace_prize_image(
    prize_id: int,
    image: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    prize = db.get(Prize, prize_id)
    if not prize:
        raise HTTPException(status_code=404, detail="Prize not found")
    if prize.status == "completed":
        raise HTTPException(status_code=409, detail="Completed draws cannot be edited")

    stream, image_format = await read_and_validate_image(image)
    image_url, public_id = await run_in_threadpool(upload_image, stream, image_format)
    previous_public_id = prize.image_public_id
    prize.image_url = image_url
    prize.image_public_id = public_id
    try:
        db.commit()
        db.refresh(prize)
    except Exception:
        db.rollback()
        try:
            await run_in_threadpool(destroy_image, public_id)
        except Exception:
            logger.exception("Failed to remove an unattached Supabase Storage image")
        raise

    if previous_public_id and previous_public_id != public_id:
        try:
            await run_in_threadpool(destroy_image, previous_public_id)
        except Exception:
            logger.exception("Failed to remove replaced Supabase Storage image %s", previous_public_id)
    return to_out(prize)


@router.delete("/prizes/{prize_id}")
def delete_prize(prize_id: int, db: Session = Depends(get_db)):
    prize = db.scalar(select(Prize).where(Prize.id == prize_id).with_for_update())
    if not prize:
        raise HTTPException(status_code=404, detail="Prize not found")
    entry_count = db.scalar(select(Entry.id).where(Entry.prize_id == prize_id).limit(1))
    if prize.sold_entries > 0 or entry_count is not None:
        raise HTTPException(
            status_code=409,
            detail="Prizes with sold entries cannot be permanently deleted. Archive this prize instead.",
        )
    image_public_id = prize.image_public_id
    db.delete(prize)
    db.commit()
    if image_public_id:
        try:
            destroy_image(image_public_id)
        except Exception:
            logger.exception("Failed to remove Supabase Storage image for deleted prize %s", prize_id)
    return {"detail": "Prize permanently deleted", "prize_id": prize_id}


@router.post("/prizes/{prize_id}/archive", response_model=PrizeOut)
def archive_prize(prize_id: int, db: Session = Depends(get_db)):
    prize = db.scalar(select(Prize).where(Prize.id == prize_id).with_for_update())
    if not prize:
        raise HTTPException(status_code=404, detail="Prize not found")
    if prize.status in {"completed", "revealing"}:
        raise HTTPException(status_code=409, detail="Completed or in-progress draws cannot be archived")
    prize.status = "archived"
    db.commit()
    db.refresh(prize)
    return to_out(prize)


@router.post("/prizes/{prize_id}/ready", response_model=PrizeOut)
def mark_ready(prize_id: int, db: Session = Depends(get_db)):
    prize = db.scalar(select(Prize).where(Prize.id == prize_id).with_for_update())
    if not prize:
        raise HTTPException(status_code=404, detail="Prize not found")
    if prize.status == "completed":
        raise HTTPException(status_code=409, detail="This draw is already completed")
    if prize.sold_entries != prize.total_entries:
        raise HTTPException(status_code=409, detail="The draw must be full before it can be marked ready")
    prize.status = "ready"
    db.commit()
    db.refresh(prize)
    return to_out(prize)


@router.post("/prizes/{prize_id}/winner", response_model=WinnerOut)
def select_winner(prize_id: int, db: Session = Depends(get_db)):
    prize = db.scalar(select(Prize).where(Prize.id == prize_id).with_for_update())
    if not prize:
        raise HTTPException(status_code=404, detail="Prize not found")
    if prize.winning_entry_number is not None or prize.status == "completed":
        raise HTTPException(status_code=409, detail="A winner has already been selected")
    if prize.sold_entries != prize.total_entries:
        raise HTTPException(status_code=409, detail="A winner cannot be selected before the draw is full")
    if prize.status != "ready":
        raise HTTPException(status_code=409, detail="Mark the full draw ready before selecting a winner")
    claimed = db.execute(
        update(Prize)
        .where(
            Prize.id == prize.id,
            Prize.status == "ready",
            Prize.winning_entry_number.is_(None),
        )
        .values(status="drawing")
    )
    if claimed.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="This draw is already being completed")
    locked_entries = db.scalars(select(Entry).where(Entry.prize_id == prize.id).order_by(Entry.entry_number)).all()
    if len(locked_entries) != prize.total_entries:
        raise HTTPException(status_code=409, detail="The locked entry list does not match the entry cap")
    winner = choice(locked_entries)
    winner_user = winner.user or db.scalar(select(User).where(User.email == winner.user_email))
    prize.winning_entry_number = winner.entry_number
    prize.winner_user_id = winner_user.id if winner_user else None
    prize.winner_email = winner.user_email
    prize.winner_name = winner_user.full_name if winner_user else winner.user_email.split("@")[0]
    now = datetime.now(timezone.utc)
    prize.winner_selected_at = now
    prize.reveal_started_at = now
    prize.reveal_duration_seconds = 7
    prize.status = "revealing"
    db.commit()
    db.refresh(prize)
    return winner_out(prize)
