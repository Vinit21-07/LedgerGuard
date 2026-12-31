import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth import hash_password, verify_password
from app.database import Base
from app.models import Organization, User

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from recover_account import find_user_by_email, recover_user_password  # noqa: E402


def test_recover_account_updates_only_password_hash(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'recover.db').as_posix()}")
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine)

    with SessionLocal() as db:
        org = Organization(id="org-1", name="Test Org", is_demo=False)
        user = User(
            id="user-1",
            organization_id=org.id,
            email="owner@example.com",
            full_name="Owner",
            password_hash=hash_password("old-random-uuid-password"),
            google_sub=None,
            role="admin",
            is_demo=False,
        )
        db.add_all([org, user])
        db.commit()

        found = find_user_by_email(db, "  OWNER@Example.COM ")
        assert found is not None
        assert found.id == "user-1"

        with pytest.raises(ValueError):
            recover_user_password(db, found, "short")

        recover_user_password(db, found, "NewStrongPass!99")
        db.refresh(found)

        assert verify_password("NewStrongPass!99", found.password_hash) is True
        assert verify_password("old-random-uuid-password", found.password_hash) is False
        assert found.google_sub is None
        assert found.organization_id == "org-1"
        assert found.role == "admin"

    engine.dispose()
