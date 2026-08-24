import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Entry, Prize, User
from app.routers.admin import (
    archive_prize,
    create_prize,
    delete_prize,
    list_draw_entries,
    list_draws,
    mark_ready,
    select_winner,
    update_prize,
)
from app.routers.auth import login, me, register
from app.routers.draws import draw_status, finalize_expired_reveal
from app.routers.entries import create_entries, list_entries
from app.routers.prizes import get_prize, list_prizes
from app.routers.winners import list_winners
from app.schemas.admin import PrizeCreate, PrizeUpdate
from app.schemas.auth import UserLogin, UserRegister
from app.schemas.entry import EntryCreate
from app.security import get_current_admin, get_current_user


class ApplicationFlowTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_path = Path(self.temp_dir.name) / "qa.db"
        self.engine = create_engine(f"sqlite:///{database_path}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)

        self.user_auth = register(
            UserRegister(full_name="First Player", email="first@example.com", password="password-one"),
            self.db,
        )
        self.other_auth = register(
            UserRegister(full_name="Second Player", email="second@example.com", password="password-two"),
            self.db,
        )
        self.user = self.db.get(User, self.user_auth.user.id)
        self.other_user = self.db.get(User, self.other_auth.user.id)
        self.admin = User(
            full_name="Admin",
            email="admin@example.com",
            password_hash=self.user.password_hash,
            role="admin",
        )
        self.db.add(self.admin)
        self.db.commit()
        self.db.refresh(self.admin)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def make_prize(self, slug="qa-prize", total_entries=3):
        return create_prize(
            PrizeCreate(
                slug=slug,
                title=slug.replace("-", " ").title(),
                subtitle="QA prize",
                price_per_entry="2.50",
                total_entries=total_entries,
            ),
            self.db,
        )

    def test_signup_login_token_persistence_and_admin_boundary(self):
        logged_in = login(UserLogin(email="FIRST@example.com", password="password-one"), self.db)
        persisted_user = get_current_user(logged_in.access_token, self.db)

        self.assertEqual(persisted_user.id, self.user.id)
        self.assertEqual(me(persisted_user).email, "first@example.com")
        self.assertEqual(get_current_admin(self.admin).id, self.admin.id)
        with self.assertRaises(HTTPException) as forbidden:
            get_current_admin(self.user)
        self.assertEqual(forbidden.exception.status_code, 403)
        with self.assertRaises(HTTPException) as duplicate:
            register(UserRegister(full_name="Duplicate", email="first@example.com", password="password-three"), self.db)
        self.assertEqual(duplicate.exception.status_code, 409)
        with self.assertRaises(HTTPException) as invalid_login:
            login(UserLogin(email="first@example.com", password="wrong-password"), self.db)
        self.assertEqual(invalid_login.exception.status_code, 401)

    def test_prize_create_edit_delete_archive_and_public_filtering(self):
        deletable = self.make_prize("deletable-prize")
        edited = update_prize(
            deletable.id,
            PrizeUpdate(title="Edited Prize", price_per_entry="3.00", total_entries=4),
            self.db,
        )
        self.assertEqual(edited.title, "Edited Prize")
        self.assertEqual(get_prize(edited.id, self.db).id, edited.id)
        self.assertIn(edited.id, [prize.id for prize in list_prizes(self.db)])

        delete_prize(edited.id, self.db)
        self.assertNotIn(edited.id, [prize.id for prize in list_draws(self.db)])
        with self.assertRaises(HTTPException):
            get_prize(edited.id, self.db)

        archived = self.make_prize("archived-prize")
        create_entries(EntryCreate(prize_id=archived.id, quantity=1), self.db, self.user)
        with self.assertRaises(HTTPException) as blocked:
            delete_prize(archived.id, self.db)
        self.assertEqual(blocked.exception.status_code, 409)

        result = archive_prize(archived.id, self.db)
        self.assertEqual(result.status, "archived")
        self.assertNotIn(archived.id, [prize.id for prize in list_prizes(self.db)])
        self.assertIn(archived.id, [prize.id for prize in list_draws(self.db)])
        self.assertEqual(len(list_entries(self.db, self.user)), 1)

        still_archived = update_prize(archived.id, PrizeUpdate(subtitle="Still retained"), self.db)
        self.assertEqual(still_archived.status, "archived")

    def test_entry_capacity_ownership_admin_list_and_complete_draw(self):
        prize = self.make_prize("full-draw", total_entries=3)
        first_purchase = create_entries(EntryCreate(prize_id=prize.id, quantity=2), self.db, self.user)
        second_purchase = create_entries(EntryCreate(prize_id=prize.id, quantity=1), self.db, self.other_user)

        self.assertEqual(first_purchase.entry_numbers, [1, 2])
        self.assertEqual(second_purchase.entry_numbers, [3])
        self.assertEqual(len(set(first_purchase.entry_numbers + second_purchase.entry_numbers)), 3)
        self.assertEqual(self.db.get(Prize, prize.id).status, "sold_out")
        with self.assertRaises(HTTPException) as full:
            create_entries(EntryCreate(prize_id=prize.id, quantity=1), self.db, self.user)
        self.assertEqual(full.exception.status_code, 409)

        self.assertEqual({entry.entry_number for entry in list_entries(self.db, self.user)}, {1, 2})
        self.assertEqual({entry.entry_number for entry in list_entries(self.db, self.other_user)}, {3})
        self.assertEqual({entry.entry_number for entry in list_draw_entries(prize.id, self.db)}, {1, 2, 3})
        self.assertNotIn(prize.id, [item.id for item in list_prizes(self.db)])

        ready = mark_ready(prize.id, self.db)
        self.assertEqual(ready.status, "ready")
        selected = select_winner(prize.id, self.db)
        self.assertIn(selected.winning_entry_number, {1, 2, 3})
        self.assertEqual(self.db.get(Prize, prize.id).winning_entry_number, selected.winning_entry_number)
        with self.assertRaises(HTTPException) as duplicate_winner:
            select_winner(prize.id, self.db)
        self.assertEqual(duplicate_winner.exception.status_code, 409)

        viewer_one = draw_status(prize.id, self.db)
        viewer_two = draw_status(prize.id, self.db)
        self.assertEqual(viewer_one.reveal_started_at, viewer_two.reveal_started_at)
        self.assertIsNone(viewer_one.winning_entry_number)

        stored = self.db.get(Prize, prize.id)
        completed = finalize_expired_reveal(
            stored,
            self.db,
            datetime.now(timezone.utc) + timedelta(seconds=stored.reveal_duration_seconds + 1),
        )
        self.assertTrue(completed)
        final_status = draw_status(prize.id, self.db)
        self.assertEqual(final_status.status, "completed")
        self.assertEqual(final_status.winning_entry_number, selected.winning_entry_number)
        self.assertEqual(list_winners(self.db)[0].prize_id, prize.id)
        self.assertNotIn(prize.id, [item.id for item in list_prizes(self.db)])

        self.db.close()
        self.db = Session(self.engine)
        reloaded = self.db.get(Prize, prize.id)
        self.assertEqual(reloaded.status, "completed")
        self.assertEqual(reloaded.winning_entry_number, selected.winning_entry_number)
        self.assertEqual(len(self.db.scalars(select(Entry).where(Entry.prize_id == prize.id)).all()), 3)

    def test_draw_cannot_be_prepared_early_or_archived_after_completion(self):
        prize = self.make_prize("protected-draw", total_entries=2)
        create_entries(EntryCreate(prize_id=prize.id, quantity=1), self.db, self.user)
        with self.assertRaises(HTTPException) as early:
            mark_ready(prize.id, self.db)
        self.assertEqual(early.exception.status_code, 409)

        create_entries(EntryCreate(prize_id=prize.id, quantity=1), self.db, self.user)
        mark_ready(prize.id, self.db)
        select_winner(prize.id, self.db)
        stored = self.db.get(Prize, prize.id)
        finalize_expired_reveal(stored, self.db, datetime.now(timezone.utc) + timedelta(seconds=10))
        with self.assertRaises(HTTPException) as protected:
            archive_prize(prize.id, self.db)
        self.assertEqual(protected.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()
