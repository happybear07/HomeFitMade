"""핏이 알림(웹 푸시 + 아이콘 배지)과 1년 로그인 유지."""
import json
import time
from datetime import date, timedelta

import pytest

from homefit import push
from homefit.logic.streak import BEAR_TEXT

PW = 'Strong-test-password!'
SUB = {"endpoint": "https://push.example.test/abc", "keys": {"p256dh": "BPkey", "auth": "authkey"}}


@pytest.fixture
def secure_app(app):
    app.config['LEGACY_TEST_MODE'] = False
    sent = []
    app.config['PUSH_SENDER'] = lambda sub, payload, store, subject: sent.append((sub['endpoint'], payload)) or True
    app.sent = sent
    return app


def post(client, path, data=None):
    with client.session_transaction() as sess:
        csrf = sess['_csrf']
    return client.post(path, data={**(data or {}), '_csrf': csrf})


def login_new(client, name='pushuser'):
    client.get('/signup')
    post(client, '/signup', {'username': name, 'password': PW, 'confirm': PW})
    post(client, '/setup', {'height': '175', 'weight': '70', 'level': '중급', 'weekly_goal': '3'})
    with client.session_transaction() as sess:
        return sess['account_id']


def add_workout(app, uid, day):
    app.extensions['homefit_accounts'].record_repo(uid).append({'date': day.isoformat(), 'completed': True})


# ---------- 문구 ----------
def test_message_follows_bear_level():
    today = date(2026, 12, 8)
    assert push.message_for([{'date': '2026-12-08', 'completed': True}], today) is None   # 오늘 했으면 안 보냄
    first = push.message_for([], today)
    assert first['badge'] == 1 and '첫 운동' in first['title']
    msg = push.message_for([{'date': '2026-11-28', 'completed': True}], today)          # 10일 쉼 → 4단계
    assert msg['badge'] == 10 and msg['level'] == 4
    assert BEAR_TEXT[4][1] in msg['title'] and msg['body'] == BEAR_TEXT[4][2]


def test_keys_are_created_once(tmp_path):
    store = push.PushStore(tmp_path)
    key = store.public_key()
    assert len(key) == 87 and store.public_key() == key          # 65바이트 공개키, 다시 불러도 같음


# ---------- 구독과 발송 ----------
def test_subscribe_and_tick_sends_once_per_day(secure_app, monkeypatch):
    c = secure_app.test_client()
    uid = login_new(c)
    add_workout(secure_app, uid, date.today() - timedelta(days=3))
    assert post(c, '/push/subscribe', {'subscription': json.dumps(SUB), 'hour': '0'}).get_json()['ok']
    assert 'push-box on' in c.get('/account').get_data(as_text=True)

    anon = secure_app.test_client()                                 # GitHub Actions 처럼 로그인 없이 부른다
    first = anon.get('/push/tick').get_json()
    assert first['sent'] == 1
    endpoint, payload = secure_app.sent[0]
    assert endpoint == SUB['endpoint'] and payload['badge'] == 3 and payload['level'] == 2
    assert payload['image'].endswith('img/mascot/bear/png/level2.png')
    assert anon.get('/push/tick').get_json()['sent'] == 0         # 같은 날 두 번 보내지 않음


def test_no_push_when_already_worked_out_today(secure_app):
    c = secure_app.test_client()
    uid = login_new(c)
    add_workout(secure_app, uid, date.today())
    post(c, '/push/subscribe', {'subscription': json.dumps(SUB), 'hour': '0'})
    out = secure_app.test_client().get('/push/tick').get_json()
    assert out == {**out, 'sent': 0, 'skipped': 1} and not secure_app.sent


def test_hour_not_reached_yet_is_not_sent(secure_app, monkeypatch):
    c = secure_app.test_client()
    login_new(c)
    post(c, '/push/subscribe', {'subscription': json.dumps(SUB), 'hour': '23'})

    class Early:
        @staticmethod
        def now(tz=None):
            from datetime import datetime
            return datetime(2026, 12, 8, 7, 0, tzinfo=tz)
    monkeypatch.setattr(push, 'datetime', Early)
    assert secure_app.test_client().get('/push/tick').get_json()['sent'] == 0


def test_test_button_and_unsubscribe(secure_app):
    c = secure_app.test_client()
    login_new(c)
    assert post(c, '/push/test').get_json()['sent'] == 0          # 아직 구독 전
    post(c, '/push/subscribe', {'subscription': json.dumps(SUB), 'hour': '20'})
    assert post(c, '/push/hour', {'hour': '7'}).get_json()['ok']
    assert '오전 7시' in c.get('/account').get_data(as_text=True)
    assert post(c, '/push/test').get_json()['sent'] == 1
    post(c, '/push/unsubscribe', {'endpoint': SUB['endpoint']})
    assert 'push-box on' not in c.get('/account').get_data(as_text=True)


def test_bad_subscription_and_csrf(secure_app):
    c = secure_app.test_client()
    login_new(c)
    assert post(c, '/push/subscribe', {'subscription': '{"endpoint": "http://evil"}'}).status_code == 400
    assert c.post('/push/subscribe', data={'subscription': json.dumps(SUB)}).status_code == 400   # CSRF 없음
    assert secure_app.test_client().post('/push/test').status_code == 400


def test_service_worker_served_from_root_without_login(secure_app):
    r = secure_app.test_client().get('/sw.js')
    assert r.status_code == 200 and 'javascript' in r.content_type and b'setAppBadge' in r.data


def test_home_sets_badge_and_shows_bell(secure_app):
    c = secure_app.test_client()
    uid = login_new(c)
    add_workout(secure_app, uid, date.today() - timedelta(days=5))
    page = c.get('/').get_data(as_text=True)
    assert 'data-badge="5"' in page and '핏이 알림 받기' in page and 'js/push.js' in page


# ---------- 로그인 1년 유지 ----------
def test_login_lasts_a_year_and_renews(secure_app):
    c = secure_app.test_client()
    uid = login_new(c)
    store = secure_app.extensions['homefit_accounts']
    with store.db() as db:
        expires = db.execute('SELECT expires FROM auth_sessions WHERE owner=?', (uid,)).fetchone()['expires']
    assert expires > time.time() + 360 * 86400                       # 첫 요청 뒤 1년으로 늘어남
    with store.db() as db:                                           # 기한이 줄어든 상황을 만든다
        db.execute('UPDATE auth_sessions SET expires=? WHERE owner=?', (time.time() + 3600, uid))
    assert c.get('/').status_code == 200                             # 다시 열면
    with store.db() as db:
        expires = db.execute('SELECT expires FROM auth_sessions WHERE owner=?', (uid,)).fetchone()['expires']
    assert expires > time.time() + 360 * 86400                       # 다시 1년
    cookie = c.get_cookie('session')
    assert cookie is not None and cookie.expires is not None         # 브라우저를 닫아도 남는 쿠키
