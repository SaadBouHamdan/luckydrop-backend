from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base


class Entry(Base):
    __tablename__ = "entries"
    __table_args__ = (
        UniqueConstraint("prize_id", "entry_number", name="uq_prize_entry_number"),
        CheckConstraint("entry_number > 0", name="ck_entries_positive_entry_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    prize_id: Mapped[int] = mapped_column(ForeignKey("prizes.id", name="fk_entries_prize_id_prizes"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", name="fk_entries_user_id_users"), index=True, nullable=True)
    user_email: Mapped[str] = mapped_column(String(320), index=True)
    entry_number: Mapped[int] = mapped_column(Integer)

    prize = relationship("Prize", back_populates="entries")
    user = relationship("User", back_populates="entries")
