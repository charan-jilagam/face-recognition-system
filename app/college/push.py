"""In-app notifications, with Web Push to devices that opted in.

Every notification is stored for the bell in the app. Push delivery runs off the
request thread and never raises into it.
"""

from __future__ import annotations

import base64
import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from typing import Iterable, Optional
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid01
from pywebpush import WebPushException, webpush
from sqlalchemy import delete, select

from app import config
from app.college.core import AppError, now_local
from app.college.models import ADMIN, FACULTY, STUDENT, Attendance, LeaveRequest, Notification, PushSubscription, User

logger = logging.getLogger(__name__)

# The server POSTs to whatever endpoint a browser registers, so only the
# browser vendors' push services are accepted.
PUSH_HOSTS = ("fcm.googleapis.com", "updates.push.services.mozilla.com", ".push.apple.com", ".notify.windows.com")


def check_endpoint(endpoint: str) -> None:
    parts = urlsplit(endpoint)
    host = parts.hostname or ""
    known = any(host.endswith(h) if h.startswith(".") else host == h for h in PUSH_HOSTS)
    if parts.scheme != "https" or parts.username or parts.port not in (None, 443) or not known:
        raise AppError(422, "PUSH_UNSUPPORTED", "This browser's notification service is not supported.")


def vapid() -> Vapid01:
    """The server's push identity, created once and kept with the data."""
    path = config.DATA_DIR / "vapid_private.pem"
    if not path.exists():
        key = Vapid01()
        key.generate_keys()
        key.save_key(str(path))
        os.chmod(path, 0o600)
    return Vapid01.from_file(str(path))


def public_key() -> str:
    point = vapid().public_key.public_bytes(serialization.Encoding.X962,
                                            serialization.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(point).rstrip(b"=").decode()


class Notifier:
    def __init__(self, sessions) -> None:
        self.sessions = sessions
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="push")

    def close(self) -> None:
        self.pool.shutdown(wait=True)

    def send(self, user_ids: Iterable[int], title: str, body: str, path: str) -> None:
        """``path`` is relative to the reader's area, e.g. "history"."""
        ids = list(dict.fromkeys(user_ids))
        if not ids:
            return
        try:
            with self.sessions() as db:
                users = db.scalars(select(User).where(User.id.in_(ids), User.is_active.is_(True))).unique().all()
                jobs = []
                for user in users:
                    url = f"/{user.role.lower()}/{path}"
                    db.add(Notification(user_id=user.id, at=now_local(), title=title[:120], body=body[:300], url=url))
                    for sub in db.scalars(select(PushSubscription).where(PushSubscription.user_id == user.id)):
                        jobs.append((sub.endpoint, sub.p256dh, sub.auth, url))
                db.commit()
            for endpoint, p256dh, auth, url in jobs:
                self.pool.submit(self._push, endpoint, p256dh, auth, {"title": title, "body": body, "url": url})
        except Exception:  # a notification must never undo or fail the action it reports
            logger.exception("Could not create notification")

    def _push(self, endpoint: str, p256dh: str, auth: str, message: dict) -> None:
        try:
            sender = os.environ.get("EMAIL_FROM") or "admin@example.com"
            webpush({"endpoint": endpoint, "keys": {"p256dh": p256dh, "auth": auth}}, json.dumps(message),
                    vapid_private_key=vapid(), vapid_claims={"sub": f"mailto:{sender}"}, timeout=10, ttl=43200)
        except WebPushException as exc:
            if exc.response is not None and exc.response.status_code in (404, 410):  # unsubscribed
                with self.sessions() as db:
                    db.execute(delete(PushSubscription).where(PushSubscription.endpoint == endpoint))
                    db.commit()
            else:
                logger.warning("Push failed: %s", type(exc).__name__)
        except Exception as exc:
            logger.warning("Push failed: %s", type(exc).__name__)

    # -- events ---------------------------------------------------------------

    def attendance(self, db, user: User, record: Attendance, event: str) -> None:
        """``event`` is "checkin", "checkout" or "manual"."""
        clock = lambda value: value.strftime("%I:%M %p").lstrip("0") if value else "-"
        away = {"checkin": record.outside_campus, "checkout": record.check_out_outside}.get(event, False)
        title = {"checkin": "Attendance marked", "checkout": "Checked out",
                 "manual": "Attendance updated"}[event]
        body = {"checkin": f"Login at {clock(record.check_in_at)}.",
                "checkout": f"Logout at {clock(record.check_out_at)}.",
                "manual": f"An administrator updated {record.attendance_date:%d %b}."}[event]
        if away:
            body += " Recorded outside campus. You can retake it today."
        self.send([user.id], title, body, "attendance" if away else "history")
        if away:
            self._outside(db, user, event)

    def _outside(self, db, user: User, event: str) -> None:
        """Tell administrators, and the faculty of a student's own department."""
        reviewers = db.scalars(select(User).where(User.role.in_((ADMIN, FACULTY)), User.id != user.id)).unique().all()
        department = user.profile.department_id if user.profile else None
        ids = [r.id for r in reviewers
               if r.role == ADMIN or (user.role == STUDENT and department is not None
                                      and r.profile is not None and r.profile.department_id == department)]
        step = "check-in" if event == "checkin" else "check-out"
        self.send(ids, "Outside campus", f"{user.person.name}'s {step} was recorded outside campus.", "outside")

    def leave_requested(self, db, user: User, leave: LeaveRequest) -> None:
        admins = db.scalars(select(User.id).where(User.role == ADMIN)).all()
        self.send(admins, "Leave request", f"{user.person.name} asked for leave from {leave.start_date:%d %b}.", "leaves")

    def leave_decided(self, leave: LeaveRequest) -> None:
        self.send([leave.user_id], f"Leave {leave.status.lower()}",
                  f"Your leave from {leave.start_date:%d %b} was {leave.status.lower()}.", "leave")
