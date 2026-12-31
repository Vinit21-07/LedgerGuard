"""One-time admin CLI script to recover access to an existing account.

Prompts securely for a new password (never passed on the command line or logged),
updates ONLY `users.password_hash` using the app's salted scrypt hasher, and
preserves the user, organisation, documents, audit log, and `google_sub`.

Usage (from `backend/`):
    python scripts/recover_account.py --email user@example.com

After running:
    1. Sign in at https://pay-parakh.vercel.app/app with your email and new password.
    2. Open Settings -> Link Google account to attach your verified Google account.
"""

import argparse
import getpass
import sys
from pathlib import Path

# Allow running directly as `python scripts/recover_account.py`
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.database import SessionLocal
from app.models import User


def find_user_by_email(db: Session, email: str) -> User | None:
    normalized = email.strip().lower()
    return db.execute(select(User).where(User.email == normalized)).scalar_one_or_none()


def recover_user_password(db: Session, user: User, new_password: str) -> None:
    if len(new_password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if user.is_demo:
        raise ValueError("Refusing to modify a demo account.")
    user.password_hash = hash_password(new_password)
    db.add(user)
    db.commit()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Safely set a new password for an existing PayParakh user."
    )
    parser.add_argument("--email", required=True, help="Exact account email address")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        user = find_user_by_email(db, args.email)
        if user is None:
            print(f"No user found with email: {args.email.strip().lower()}")
            return 1

        print("\nAccount found:")
        print(f"  User ID:         {user.id}")
        print(f"  Email:           {user.email}")
        print(f"  Organization ID: {user.organization_id}")
        print(f"  Role:            {user.role}")
        print(f"  Google linked:   {'yes' if user.google_sub else 'no'}")
        print(f"  Is demo:         {'yes' if user.is_demo else 'no'}")

        if user.is_demo:
            print("\nAborted: demo accounts cannot be recovered.")
            return 1

        confirm = input("\nType YES to set a new password for this account: ").strip()
        if confirm != "YES":
            print("Aborted. No changes were made.")
            return 0

        pw1 = getpass.getpass("Enter new password (min 8 chars): ")
        if len(pw1) < 8:
            print("Error: password must be at least 8 characters. No changes made.")
            return 1
        pw2 = getpass.getpass("Confirm new password: ")
        if pw1 != pw2:
            print("Error: passwords do not match. No changes made.")
            return 1

        recover_user_password(db, user, pw1)
        print("\nPassword updated successfully. No user data or google_sub was changed.")
        print("Next steps:")
        print("  1. Sign in at https://pay-parakh.vercel.app/app with your email and new password.")
        print("  2. Open Settings -> Link Google account to attach your Google account.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
