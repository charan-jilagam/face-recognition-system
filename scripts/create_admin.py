#!/usr/bin/env python
"""Create the first administrator account.

    python scripts/create_admin.py --code ADMIN01 --name "Asha Rao" --email admin@college.edu

The password is prompted for (or read from FRS_ADMIN_PASSWORD for automation).
There is deliberately no default account.
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.college.envfile import load_env_file  # noqa: E402

load_env_file()

from app import config  # noqa: E402
from app.college.core import AppError, check_password_strength  # noqa: E402
from app.college.database import database_url, make_engine, make_session_factory, run_migrations  # noqa: E402
from app.college.models import ADMIN  # noqa: E402
from app.college.people import create_account  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Create an administrator account.")
    parser.add_argument("--code", required=True, help="Unique ID, e.g. ADMIN01")
    parser.add_argument("--name", required=True)
    parser.add_argument("--email", required=True)
    args = parser.parse_args()

    password = os.environ.get("FRS_ADMIN_PASSWORD") or getpass.getpass("Password: ")
    config.ensure_directories()
    run_migrations()
    with make_session_factory(make_engine(database_url()))() as db:
        try:
            check_password_strength(password)
            user = create_account(db, None, ADMIN, {"code": args.code, "name": args.name, "email": args.email},
                                  password)
            user.must_change_password = False
            db.commit()
        except AppError as exc:
            print(f"ERROR: {exc.message}")
            return 1
    print(f"Administrator '{args.name}' created. Sign in with {args.email} or {args.code}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
