"""v1.8.0 코인 쓸 곳: 연속 기록 보호권(쉬는 날 하루 지키기)과 보스 전리품(처치해야 열리는 꾸미기)."""
from datetime import date, timedelta

import pytest

from homefit.clock import today
from homefit.logic import game
from homefit.logic.game import ITEMS, SHIELD_PRICE, shield_error, shield_offer
from homefit.logic.streak import gap_days, streak_days, week_marks

PW = 'Strong-test-password!'
D = date(2026, 12, 10)   # 목요일


def rec(day, rid=None):
    return {'id': rid or f'r{day}', 'date': day.isoformat(), 'completed': True, 'minutes': 12,
            'items': [{'id': 'bodyweight_squat', 'sets_done': 2, 'sets_planned': 2, 'skipped': False,
                       'unit': '회', 'reps': 10, 'rest_sec': 60}]}


# ── 순수 규칙 ─────────────────────────────────────────────
def test_shield_bridges_streak_without_counting():
    records = [rec(D - timedelta(days=n)) for n in (2, 3, 4)]   # 어제만 쉼
    assert streak_days(records, D) == 0 and gap_days(records, D) == 2
    shields = {D - timedelta(days=1)}
    assert streak_days(records, D, shields) == 3          # 지킨 날은 세지 않고 이어 준다
    assert gap_days(records, D, shields) == 1
    marks = dict(week_marks(records, D, shields))
    assert marks[D - timedelta(days=1)] == 'shield'


def test_shield_rules():
    done = {D - timedelta(days=2)}
    assert shield_error(D - timedelta(days=1), D, set(), done) is None
    assert shield_error(D, D, set(), done) is None
    assert '오늘이나 어제' in shield_error(D - timedelta(days=2), D, set(), set())
    assert '이미 운동한' in shield_error(D - timedelta(days=2), D - timedelta(days=1), set(), done)
    # 한 주(월~일)에 한 번
    assert '한 주에 한 번' in shield_error(D, D, {D - timedelta(days=1)}, done)
    monday = D - timedelta(days=D.weekday())
    assert shield_error(monday, monday, {monday - timedelta(days=1)}, set()) is None   # 지난주 일요일은 별개


def test_shield_offer_only_when_streak_is_at_stake():
    y = D - timedelta(days=1)
    assert shield_offer(D, set(), {y - timedelta(days=1)}) == {'day': y, 'kind': 'yesterday'}
    assert shield_offer(D, set(), {y}) == {'day': D, 'kind': 'today'}
    assert shield_offer(D, set(), {D}) is None                       # 오늘 이미 운동
    assert shield_offer(D, set(), {D - timedelta(days=5)}) is None   # 이미 오래 쉼: 지킬 연속이 없다


def test_boss_loot_items_are_cosmetic_and_tied_to_bosses():
    from homefit.logic.boss import BOSSES
    keys = {b[0] for b in BOSSES}
    loot = {sku: it for sku, it in ITEMS.items() if it.get('boss')}
    assert {it['boss'] for it in loot.values()} == keys        # 보스마다 하나씩
    assert all(it['slot'] in ('head', 'body', 'medal', 'room') for it in loot.values())


# ── 웹(계정 저장소) ───────────────────────────────────────
@pytest.fixture
def secure_app(app):
    app.config['LEGACY_TEST_MODE'] = False
    return app


def _post(c, path, data=None):
    with c.session_transaction() as s:
        csrf = s['_csrf']
    return c.post(path, data={**(data or {}), '_csrf': csrf})


def _signup(app, name):
    c = app.test_client()
    c.get('/signup')
    _post(c, '/signup', {'username': name, 'password': PW, 'confirm': PW})
    _post(c, '/setup', {'height': '175', 'weight': '70', 'level': '중급', 'weekly_goal': '3'})
    store = app.extensions['homefit_accounts']
    with store.db() as db:
        owner = db.execute('SELECT id FROM accounts WHERE username=?', (name,)).fetchone()['id']
    return c, store, owner


def test_shield_web_flow(secure_app):
    c, store, owner = _signup(secure_app, 'shieldy')
    with secure_app.app_context():
        t = today()
        for n in range(2, 12):                       # 그제까지 10일 연속, 어제는 쉼
            store.record_repo(owner).append(rec(t - timedelta(days=n)))
    parts = {'bodyweight_squat': '하체'}
    before = store.game(owner, t, parts)['coins']
    assert before >= SHIELD_PRICE

    home = c.get('/').get_data(as_text=True)
    assert '어제 쉰 날을 지킬까요?' in home and 'sh-offer' in home

    r = _post(c, '/shield', {'day': (t - timedelta(days=1)).isoformat()})
    assert r.status_code == 302
    assert store.game(owner, t, parts)['coins'] == before - SHIELD_PRICE
    home = c.get('/').get_data(as_text=True)
    assert '10일째' in home and 'sh-offer' not in home and 'day shield' in home

    # 같은 주 두 번째, 지난 날짜, 이상한 값은 거절(코인 그대로)
    for day in (t.isoformat(), (t - timedelta(days=3)).isoformat(), 'nope'):
        _post(c, '/shield', {'day': day})
    assert store.game(owner, t, parts)['coins'] == before - SHIELD_PRICE
    shop = c.get('/shop').get_data(as_text=True)
    assert '연속 기록 보호권' in shop and '이번 주' in shop
    assert store.export(owner)['streak_shields'] == [(t - timedelta(days=1)).isoformat()]


def test_shield_needs_coins(secure_app):
    c, store, owner = _signup(secure_app, 'broke')
    with secure_app.app_context():
        t = today()
        store.record_repo(owner).append(rec(t - timedelta(days=2)))   # 10C뿐
    _post(c, '/shield', {'day': (t - timedelta(days=1)).isoformat()})
    assert store.shields(owner) == set()


def test_boss_loot_locked_until_defeated(secure_app, monkeypatch):
    c, store, owner = _signup(secure_app, 'looter')
    with secure_app.app_context():
        t = today()
        for n in range(1, 25):
            store.record_repo(owner).append(rec(t - timedelta(days=n)))
    shop = c.get('/shop').get_data(as_text=True)
    assert '보스 전리품' in shop and 'is-locked' in shop and '처치하면 열려요' in shop
    _post(c, '/shop/buy', {'sku': 'frost_band'})
    assert 'frost_band' not in store.game(owner, t, {})['owned']

    real = game.raid_state
    monkeypatch.setattr(game, 'raid_state', lambda *a: dict(real(*a), defeated_keys=['dragon']))
    shop = c.get('/shop').get_data(as_text=True)
    assert '나태의 얼음용 처치' in shop
    _post(c, '/shop/buy', {'sku': 'frost_band'})
    assert 'frost_band' in store.game(owner, t, {})['owned']
    _post(c, '/shop/buy', {'sku': 'flame_suit'})                  # 불꽃 마왕은 아직
    assert 'flame_suit' not in store.game(owner, t, {})['owned']


def test_mongo_store_shields_match_sqlite():
    import mongomock
    from cryptography.fernet import Fernet
    from homefit.storage.mongo_accounts import MongoAccountStore
    store = MongoAccountStore(mongomock.MongoClient()['homefit_test'], Fernet.generate_key())
    owner = store.register('mongoshield', PW)
    owner = owner if isinstance(owner, (int, str)) else owner['id']
    for n in range(2, 12):
        store.record_repo(owner).append(rec(D - timedelta(days=n)))
    coins = store.game(owner, D, {})['coins']
    assert store.use_shield(owner, D - timedelta(days=1), D, {}) is None
    assert store.use_shield(owner, D, D, {}) is not None            # 같은 주 두 번째
    g = store.game(owner, D, {})
    assert g['coins'] == coins - SHIELD_PRICE and g['shields'] == [D - timedelta(days=1)]
    assert '쓰러뜨려' in store.buy(owner, 'slime_crown', D, {})
    assert store.export(owner)['streak_shields'] == [(D - timedelta(days=1)).isoformat()]
