"""The signed-in user's notifications and device subscriptions."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from api.security import current_user, get_db
from app.college import push
from app.college.core import iso_local, now_local
from app.college.models import Notification, PushSubscription, User

router = APIRouter(prefix="/api/notifications", tags=["notifications"])
MAX_DEVICES = 5


class Keys(BaseModel):
    p256dh: str = Field(min_length=20, max_length=200)
    auth: str = Field(min_length=8, max_length=100)


class SubscriptionIn(BaseModel):
    endpoint: str = Field(max_length=600)
    keys: Keys


class EndpointIn(BaseModel):
    endpoint: str = Field(max_length=600)


@router.get("")
def index(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    mine = select(Notification).where(Notification.user_id == user.id)
    unread = db.scalar(select(func.count()).select_from(Notification)
                       .where(Notification.user_id == user.id, Notification.read_at.is_(None)))
    rows = db.scalars(mine.order_by(Notification.id.desc()).limit(30))
    return {"unread": unread, "items": [{"id": n.id, "at": iso_local(n.at), "title": n.title, "body": n.body,
                                         "url": n.url, "read": n.read_at is not None} for n in rows]}


@router.post("/read")
def mark_read(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
               .values(read_at=now_local()))
    db.commit()
    return {"unread": 0}


@router.get("/push-key")
def push_key(_: User = Depends(current_user)) -> dict:
    return {"key": push.public_key()}


@router.post("/subscribe")
def subscribe(body: SubscriptionIn, request: Request, user: User = Depends(current_user),
              db: Session = Depends(get_db)) -> dict:
    request.app.state.limiter.check(f"subscribe:{user.id}", 10)
    push.check_endpoint(body.endpoint)
    row = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == body.endpoint))
    if row is None:
        row = PushSubscription(endpoint=body.endpoint)
        db.add(row)
    row.user_id, row.p256dh, row.auth, row.created_at = user.id, body.keys.p256dh, body.keys.auth, now_local()
    db.flush()
    keep = db.scalars(select(PushSubscription.id).where(PushSubscription.user_id == user.id)
                      .order_by(PushSubscription.created_at.desc()).limit(MAX_DEVICES)).all()
    db.execute(delete(PushSubscription).where(PushSubscription.user_id == user.id, PushSubscription.id.not_in(keep)))
    db.commit()
    return {"subscribed": True}


@router.post("/unsubscribe")
def unsubscribe(body: EndpointIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    db.execute(delete(PushSubscription).where(PushSubscription.endpoint == body.endpoint,
                                              PushSubscription.user_id == user.id))
    db.commit()
    return {"subscribed": False}
