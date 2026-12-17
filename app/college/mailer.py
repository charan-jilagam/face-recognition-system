"""Email through Brevo's HTTPS API, sent off the request thread.

Without BREVO_API_KEY and EMAIL_FROM nothing is sent and the attempt is logged
as SKIPPED, so every feature keeps working on a machine with no email account.
"""

from __future__ import annotations

import html
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from typing import Iterable, Optional, Sequence

import httpx

from app.college.core import now_local
from app.college.models import EmailLog

logger = logging.getLogger(__name__)
BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def configured() -> bool:
    return bool(os.environ.get("BREVO_API_KEY") and os.environ.get("EMAIL_FROM"))


def render(title: str, lines: Sequence[str], facts: Iterable[tuple[str, str]] = (),
           highlight: Optional[str] = None) -> str:
    """A small, inline-styled layout. All values are escaped."""
    esc = html.escape
    body = "".join(f'<p style="margin:0 0 12px;line-height:1.6">{esc(line)}</p>' for line in lines)
    if highlight:
        body += (f'<p style="margin:18px 0;font-size:34px;font-weight:700;letter-spacing:6px;'
                 f'color:#2456e6">{esc(highlight)}</p>')
    rows = "".join(f'<tr><td style="padding:8px 0;color:#64748b">{esc(k)}</td>'
                   f'<td style="padding:8px 0;text-align:right;font-weight:600">{esc(v)}</td></tr>' for k, v in facts)
    if rows:
        body += f'<table style="width:100%;border-collapse:collapse;border-top:1px solid #e2e8f0">{rows}</table>'
    link = os.environ.get("APP_URL", "")
    if link.startswith(("http://", "https://")):
        body += (f'<p style="margin-top:20px"><a href="{esc(link)}" style="background:#2456e6;color:#fff;'
                 'padding:11px 18px;border-radius:10px;text-decoration:none">Open CampusPresence</a></p>')
    return ('<div style="background:#f1f0fb;padding:24px;font-family:Arial,sans-serif;color:#1e1b4b">'
            '<div style="max-width:520px;margin:auto;background:#fff;border-radius:16px;padding:28px">'
            '<p style="margin:0 0 4px;color:#2456e6;font-weight:700">CampusPresence</p>'
            f'<h1 style="font-size:22px;margin:0 0 16px">{esc(title)}</h1>{body}</div></div>')


class Mailer:
    def __init__(self, sessions) -> None:
        self.sessions = sessions
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="mail")

    def send(self, to: str, name: str, subject: str, content: str, kind: str) -> None:
        """Queue one message; never raises into the calling request."""
        self.pool.submit(self._deliver, to, name, subject, content, kind)

    def close(self) -> None:
        self.pool.shutdown(wait=True)

    def _deliver(self, to: str, name: str, subject: str, content: str, kind: str) -> None:
        status, error = "SKIPPED", "Email is not configured."
        if configured():
            try:
                response = httpx.post(
                    BREVO_URL, timeout=15,
                    headers={"api-key": os.environ["BREVO_API_KEY"], "accept": "application/json"},
                    json={"sender": {"email": os.environ["EMAIL_FROM"],
                                     "name": os.environ.get("EMAIL_FROM_NAME", "CampusPresence")},
                          "to": [{"email": to, "name": name}], "subject": subject, "htmlContent": content},
                )
                ok = response.status_code < 300
                status, error = ("SENT", "") if ok else ("FAILED", f"HTTP {response.status_code}: {response.text[:200]}")
            except Exception as exc:  # network problems must not break attendance
                status, error = "FAILED", type(exc).__name__
        try:
            with self.sessions() as db:
                db.add(EmailLog(at=now_local(), recipient=to, subject=subject[:200], kind=kind,
                                status=status, error=error[:300]))
                db.commit()
        except Exception:
            logger.exception("Could not record email status")
