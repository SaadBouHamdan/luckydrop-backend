import argparse
import sys

from sqlalchemy import select

from ..database import SessionLocal
from ..models import User


def main() -> int:
    parser = argparse.ArgumentParser(description="Promote an existing LuckyDrop user to admin.")
    parser.add_argument("email", help="Email address of the existing user")
    args = parser.parse_args()
    email = args.email.strip().lower()

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if not user:
            print(f"Error: no LuckyDrop user exists with email '{email}'.", file=sys.stderr)
            return 1

        user.role = "admin"
        db.commit()
        print(f"Success: '{user.email}' is now an admin.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
