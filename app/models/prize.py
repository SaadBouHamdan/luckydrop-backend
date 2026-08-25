from decimal import Decimal

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base


class Prize(Base):
    __tablename__ = "prizes"
    __table_args__ = (
        CheckConstraint("price_per_entry > 0", name="ck_prizes_positive_price"),
        CheckConstraint("total_entries > 0", name="ck_prizes_positive_total_entries"),
        CheckConstraint("sold_entries >= 0 AND sold_entries <= total_entries", name="ck_prizes_sold_entries_range"),
        CheckConstraint(
            "status IN ('active', 'sold_out', 'ready', 'drawing', 'revealing', 'completed', 'archived')",
            name="ck_prizes_status",
        ),
        CheckConstraint("winning_entry_number IS NULL OR winning_entry_number > 0", name="ck_prizes_winning_entry_positive"),
        CheckConstraint("reveal_duration_seconds IS NULL OR reveal_duration_seconds > 0", name="ck_prizes_reveal_duration_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    subtitle: Mapped[str] = mapped_column(String(300), default="", server_default=text("''"))
    price_per_entry: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("1.00"), server_default=text("1.00"))
    total_entries: Mapped[int] = mapped_column(Integer, default=200, server_default=text("200"))
    sold_entries: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    status: Mapped[str] = mapped_column(String(30), default="active", server_default=text("'active'"))
    image_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    image_public_id: Mapped[str | None] = mapped_column(String(300), nullable=True)
    winning_entry_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    winner_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", name="fk_prizes_winner_user_id_users"), nullable=True)
    winner_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    winner_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    winner_selected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reveal_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reveal_duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)

    entries = relationship("Entry", back_populates="prize", cascade="all, delete-orphan")
    winner_user = relationship("User")
