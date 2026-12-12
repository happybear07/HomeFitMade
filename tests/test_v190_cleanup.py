"""v1.9.0: 스타일 점검·리팩터링에서 고친 것들.

- 로그인 1년 유지가 MongoDB 저장소에서도 되는지(예전에는 SQLite에서만 늘어났다)
- 핏이 알림 숫자가 홈 화면 배지처럼 보호권을 쓴 날을 이어 주는지
- 관리자 화면 같은 403 오류가 브라우저 기본 글자 대신 앱 화면으로 나오는지
- 글자로 쓰는 부위 색이 흰 카드·옅은 배경 위에서 4.5:1 이상인지
"""
import time
from datetime import date, timedelta

import pytest

from homefit import push
from homefit.views import PART_TONE

PW = 'Strong-test-password!'


def _contrast(a: str, b: str) -> float:
    def lum(h):
        v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("part", list(PART_TONE))
def test_part_text_colors_are_readable(part):
    bg, fg = PART_TONE[part]
    assert _contrast(fg, bg) >= 4.5 and _contrast(fg, "#FFFFFF") >= 4.5


def test_mongo_store_extends_login_like_sqlite():
    import mongomock
    from cryptography.fernet import Fernet
    from homefit.storage.mongo_accounts import MongoAccountStore, _ts
    store = MongoAccountStore(mongomock.MongoClient()['homefit_test'], Fernet.generate_key())
    owner = store.register('mongologin', PW)
    owner = owner if isinstance(owner, (int, str)) else owner['id']
    token = store.new_session(owner)
    expires = lambda: _ts(store.db_.auth_sessions.find_one({"owner": owner})["expires"])   # noqa: E731
    assert expires() < time.time() + 8 * 86400                       # 처음에는 7일
    store.extend_session(owner, token, 365)
    assert expires() > time.time() + 360 * 86400                     # 1년으로 늘어남
    store.extend_session(owner, 'other-token', 365)                  # 다른 토큰은 건드리지 않음
    assert store.session_account(owner, token)


def test_push_message_counts_shield_days_like_home_badge():
    today = date(2026, 12, 10)
    records = [{'date': '2026-12-07', 'completed': True}]
    assert push.message_for(records, today)['badge'] == 3
    shields = {date(2026, 12, 8), date(2026, 12, 9)}                 # 보호권으로 지킨 날은 쉰 날로 세지 않음
    assert push.message_for(records, today, shields)['badge'] == push.message_for(records, today)['badge'] - 2


@pytest.fixture
def secure_app(app):
    app.config['LEGACY_TEST_MODE'] = False
    return app


def test_forbidden_page_uses_app_screen(secure_app):
    c = secure_app.test_client()
    c.get('/signup')
    with c.session_transaction() as s:
        csrf = s['_csrf']
    c.post('/signup', data={'username': 'first', 'password': PW, 'confirm': PW, '_csrf': csrf})
    other = secure_app.test_client()
    other.get('/signup')
    with other.session_transaction() as s:
        csrf = s['_csrf']
    other.post('/signup', data={'username': 'second', 'password': PW, 'confirm': PW, '_csrf': csrf})
    r = other.get('/admin/videos')
    page = r.get_data(as_text=True)
    assert r.status_code == 403 and '이 화면은 열 수 없어요' in page and 'class="message"' in page


def test_bad_form_token_page_uses_app_screen(secure_app):
    r = secure_app.test_client().post('/login', data={'username': 'x'})
    assert r.status_code == 400 and '요청을 처리하지 못했어요' in r.get_data(as_text=True)


def test_push_tick_uses_korean_date(secure_app, monkeypatch):
    """서버 시계가 UTC 전날이어도 한국 날짜로 '오늘 운동했는지'를 본다."""
    from datetime import datetime
    c = secure_app.test_client()
    c.get('/signup')
    with c.session_transaction() as s:
        csrf = s['_csrf']
    c.post('/signup', data={'username': 'kst', 'password': PW, 'confirm': PW, '_csrf': csrf})
    with c.session_transaction() as s:
        uid, csrf = s['account_id'], s['_csrf']
    c.post('/setup', data={'height': '175', 'weight': '70', 'level': '중급', 'weekly_goal': '3', '_csrf': csrf})
    korean_day = date(2026, 12, 11)
    secure_app.extensions['homefit_accounts'].record_repo(uid).append({'date': korean_day.isoformat(), 'completed': True})
    sent = []
    secure_app.config['PUSH_SENDER'] = lambda sub, payload, store, subject: sent.append(payload) or True
    secure_app.extensions['homefit_push'].save(uid, {"endpoint": "https://push.example.test/k",
                                                    "keys": {"p256dh": "k", "auth": "a"}}, 0)

    class KoreanMorning:   # 한국 12-11 오전 8시 = UTC 12-10 오후 11시
        @staticmethod
        def now(tz=None):
            return datetime(2026, 12, 11, 8, 0, tzinfo=tz)
    monkeypatch.setattr(push, 'datetime', KoreanMorning)
    out = secure_app.test_client().get('/push/tick').get_json()
    assert out['skipped'] == 1 and not sent                          # 한국 날짜로 오늘 이미 운동함


def test_real_sender_fails_softly_on_bad_subscription(app, tmp_path):
    """pywebpush가 설치돼 있어도(uv run app.py) 잘못된 구독은 500 대신 '보내지 못함'으로 끝난다."""
    store = push.PushStore(tmp_path)
    bad = {"endpoint": "https://push.example.test/bad", "p256dh": "not-a-key", "auth": "x"}
    with app.test_request_context('/'):
        assert push._send(bad, {"title": "t"}, store, "https://localhost") is False


def test_pywebpush_is_a_uv_dependency():
    import tomllib
    from pathlib import Path
    deps = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    assert any(d.startswith("pywebpush") for d in deps)
