"""핏이 알림: 웹 푸시 알림 + 홈 화면 아이콘의 빨간 숫자 배지.

- 사용자는 알림을 켜고 받을 시각(0~23시, 한국 시간)을 고른다.
- /push/tick 을 15분마다 부르면(GitHub Actions), 그 시각이 된 사람 중 오늘 운동하지 않은 사람에게
  쉰 날짜에 맞는 핏이 단계 문구를 보내고, 아이콘 배지 숫자를 쉰 날짜로 맞춘다.
- 같은 날 두 번 보내지 않는다(tick 을 여러 번 불러도 안전).
- 보내기에는 pywebpush 가 필요하다(서버에만 설치). 없으면 알림 기능만 꺼진 채 앱은 그대로 동작한다.
"""
from __future__ import annotations

import base64
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from flask import Blueprint, current_app, g, jsonify, request, url_for

from . import clock
from .logic import mascot as mascots
from .logic.streak import BEAR_TEXT, bear_level, completed_dates, gap_days

DEFAULT_HOUR = 20   # 알림 시각은 한국 시간(clock.zone()) 기준
bp = Blueprint("push", __name__)


# ---------- 저장소 ----------
class PushStore:
    def __init__(self, data_dir: Path):
        data_dir = Path(data_dir)
        data_dir.mkdir(parents=True, exist_ok=True)
        self.path = data_dir / "push.sqlite3"
        self.key_path = data_dir / "vapid_private.pem"
        with self.db() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS subs(
                endpoint TEXT PRIMARY KEY, owner INTEGER NOT NULL, p256dh TEXT NOT NULL, auth TEXT NOT NULL,
                hour INTEGER NOT NULL DEFAULT 20, last_sent TEXT NOT NULL DEFAULT '')""")
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    @contextmanager
    def db(self):
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        finally:
            c.close()

    # VAPID 키: 처음 한 번 만들어 data/ 에 저장한다(깃에는 올리지 않음)
    def private_key_path(self) -> str:
        if not self.key_path.exists():
            key = ec.generate_private_key(ec.SECP256R1())
            pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption())
            fd = os.open(self.key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as out:
                out.write(pem)
        return str(self.key_path)

    def public_key(self) -> str:
        key = serialization.load_pem_private_key(Path(self.private_key_path()).read_bytes(), None)
        raw = key.public_key().public_bytes(serialization.Encoding.X962,
                                            serialization.PublicFormat.UncompressedPoint)
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    def save(self, owner: int, sub: dict, hour: int):
        keys = sub.get("keys") or {}
        endpoint, p256dh, auth = sub.get("endpoint", ""), keys.get("p256dh", ""), keys.get("auth", "")
        if not endpoint.startswith("https://") or not p256dh or not auth or len(endpoint) > 1000:
            raise ValueError("알림 구독 정보가 올바르지 않아요.")
        with self.db() as c:
            c.execute("""INSERT INTO subs(endpoint, owner, p256dh, auth, hour) VALUES(?,?,?,?,?)
                         ON CONFLICT(endpoint) DO UPDATE SET owner=excluded.owner, p256dh=excluded.p256dh,
                         auth=excluded.auth, hour=excluded.hour""", (endpoint, owner, p256dh, auth, hour))

    def set_hour(self, owner: int, hour: int):
        with self.db() as c:
            c.execute("UPDATE subs SET hour=?, last_sent='' WHERE owner=?", (hour, owner))

    def remove(self, owner: int, endpoint: str | None = None):
        with self.db() as c:
            if endpoint:
                c.execute("DELETE FROM subs WHERE owner=? AND endpoint=?", (owner, endpoint))
            else:
                c.execute("DELETE FROM subs WHERE owner=?", (owner,))

    def drop_endpoint(self, endpoint: str):
        with self.db() as c:
            c.execute("DELETE FROM subs WHERE endpoint=?", (endpoint,))

    def for_owner(self, owner: int) -> list[dict]:
        with self.db() as c:
            return [dict(r) for r in c.execute("SELECT * FROM subs WHERE owner=?", (owner,))]

    def due(self, hour: int, today: str) -> list[dict]:
        """받을 시각이 지났는데 오늘 아직 안 보낸 구독(tick 이 조금 늦어도 빠뜨리지 않게)."""
        with self.db() as c:
            return [dict(r) for r in c.execute("SELECT * FROM subs WHERE hour<=? AND last_sent<>?", (hour, today))]

    def mark_sent(self, endpoint: str, today: str):
        with self.db() as c:
            c.execute("UPDATE subs SET last_sent=? WHERE endpoint=?", (today, endpoint))


# ---------- 알림 문구 ----------
def message_for(records: list[dict], today: date, shields=()) -> dict | None:
    """오늘 운동했으면 None(보내지 않음). 아니면 쉰 날짜에 맞는 핏이 단계 문구와 배지 숫자.
    shields(연속 기록 보호권을 쓴 날)를 넣어 홈 화면 배지와 같은 숫자가 나오게 한다."""
    done = completed_dates(records)
    if today in done:
        return None
    if not done:
        return {"title": "핏이가 첫 운동을 기다려요 🐻", "body": "오늘 5분만 같이 움직여 볼까요?", "badge": 1, "level": 1}
    gap = gap_days(records, today, shields)
    level = bear_level(gap)
    _, title, body = BEAR_TEXT[level]
    return {"title": f"{title} · {gap}일째 쉬는 중", "body": body, "badge": gap, "level": level}


def _send(sub: dict, payload: dict, store: PushStore, subject: str) -> bool:
    """실제 전송. 만료된 구독(404/410)은 지운다. 성공하면 True."""
    try:
        from pywebpush import WebPushException, webpush   # pyproject·requirements에 있음(안드로이드 앱에는 없음)
    except ImportError:
        current_app.logger.warning("pywebpush가 없어 알림을 보내지 못했어요.")
        return False
    try:
        webpush({"endpoint": sub["endpoint"], "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]}},
                json.dumps(payload, ensure_ascii=False), vapid_private_key=store.private_key_path(),
                vapid_claims={"sub": subject}, ttl=12 * 3600, timeout=10)
        return True
    except WebPushException as e:
        status = getattr(getattr(e, "response", None), "status_code", None)
        if status in (404, 410):
            store.drop_endpoint(sub["endpoint"])
        current_app.logger.warning("push 실패 %s: %s", status, e)
        return False
    except Exception as e:   # 알림 서버 연결 실패·잘못된 구독 키 등: 한 사람 실패로 tick 전체가 멈추지 않게
        current_app.logger.warning("push 보내기 오류: %s", e)
        return False


def sender():
    return current_app.config.get("PUSH_SENDER") or _send


def store() -> PushStore:
    return current_app.extensions["homefit_push"]


def _mascot(owner: int) -> str:
    """알림 그림에 쓸 내가 고른 핏이(곰·토끼·강아지·고양이). 내 정보가 없으면 곰."""
    try:
        user = current_app.extensions["homefit_accounts"].user_repo(owner).get() or {}
    except Exception:
        user = {}
    return mascots.pick(user.get("mascot"))


def _payload(msg: dict, owner: int | None = None) -> dict:
    animal = _mascot(owner) if owner is not None else mascots.DEFAULT
    return {**msg, "icon": url_for("static", filename="icons/icon-192.png"),
            "image": url_for("static", filename=mascots.level_png(animal, msg["level"])), "url": url_for("home.index")}


def _message(owner: int, today: date) -> dict | None:
    """그 사람의 기록과 보호권으로 오늘 보낼 알림 문구를 만든다."""
    accounts = current_app.extensions["homefit_accounts"]
    return message_for(accounts.record_repo(owner).all(), today, accounts.shields(owner))


def _hour(value) -> int:
    try:
        hour = int(value)
    except (TypeError, ValueError):
        return DEFAULT_HOUR
    return hour if 0 <= hour <= 23 else DEFAULT_HOUR


# ---------- 화면에서 부르는 주소 ----------
@bp.get("/push/key")
def key():
    return jsonify(key=store().public_key())


@bp.post("/push/subscribe")
def subscribe():
    try:
        sub = json.loads(request.form.get("subscription", ""))
        store().save(g.account["id"], sub, _hour(request.form.get("hour")))
    except (ValueError, TypeError, AttributeError) as e:
        return jsonify(ok=False, error=str(e) or "알림 구독 정보가 올바르지 않아요."), 400
    return jsonify(ok=True)


@bp.post("/push/hour")
def set_hour():
    store().set_hour(g.account["id"], _hour(request.form.get("hour")))
    return jsonify(ok=True)


@bp.post("/push/unsubscribe")
def unsubscribe():
    store().remove(g.account["id"], request.form.get("endpoint") or None)
    return jsonify(ok=True)


@bp.post("/push/test")
def test():
    """지금 바로 내 단계 알림을 보내 본다(시연용). 오늘 운동했어도 보낸다."""
    owner = g.account["id"]
    msg = _message(owner, clock.today()) or {"title": "핏이가 신났어요 ✨", "body": "오늘도 운동 완료! 내일도 만나요",
                                                   "badge": 0, "level": 0}
    subs = store().for_owner(owner)
    sent = sum(sender()(s, _payload(msg, owner), store(), request.host_url.rstrip("/")) for s in subs)
    return jsonify(ok=bool(sent), sent=sent, subscriptions=len(subs))


@bp.get("/push/tick")
def tick():
    """15분마다 GitHub Actions 가 부른다. 로그인 없이 열려 있지만, 같은 날 두 번 보내지 않아서 여러 번 불러도 안전하다."""
    now = datetime.now(clock.zone())      # 서버 시계가 UTC여도 한국 날짜·시각으로 판단
    today = now.date()
    today_key = today.isoformat()
    sent = skipped = 0
    for sub in store().due(now.hour, today_key):
        msg = _message(sub["owner"], today)
        if msg is None:
            skipped += 1
        elif sender()(sub, _payload(msg, sub["owner"]), store(), request.host_url.rstrip("/")):
            sent += 1
        else:
            continue   # 실패하면 다음 tick 에 다시 시도
        store().mark_sent(sub["endpoint"], today_key)
    return jsonify(sent=sent, skipped=skipped, hour=now.hour)


def register(app):
    app.extensions["homefit_push"] = PushStore(app.config["DATA_DIR"])
    app.register_blueprint(bp)

    @app.context_processor
    def push_context():
        account = g.get("account")
        subs = app.extensions["homefit_push"].for_owner(account["id"]) if account else []
        return {"push_subscribed": bool(subs), "push_hour": subs[0]["hour"] if subs else DEFAULT_HOUR}
