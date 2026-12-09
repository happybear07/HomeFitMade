from datetime import date
from homefit.logic.motivation import motivation, goal_value
from homefit.logic.personalize import personalized_routine, LOAD_REGIONS, REGIONS, item_seconds
from homefit.logic.recommend import build_routine


def test_xp_unique_days_and_week():
    records = [{'date':'2026-12-07','completed':True}]*3 + [
        {'date':'2026-12-06','completed':True},{'date':'2026-12-08','completed':True},
        {'date':'2026-12-07','completed':False}]
    m = motivation(records,date(2026,12,7),3)
    assert m['xp'] == 100 and m['weekly'] == 1 and m['percent'] == 33


def test_return_mission_and_goal():
    assert motivation([{'date':'2026-11-30','completed':True}],date(2026,12,7))['returning']
    assert goal_value('8') == 3


def test_catalog_tags(exercises):
    assert set(LOAD_REGIONS) == {e.id for e in exercises}


def test_default_unchanged(exercises):
    for level in ('초급','중급','고급'):
        for bmi in (18,21,24,27,32):
            assert personalized_routine(level,bmi,exercises)[0] == build_routine(level,bmi,exercises)


def test_time_and_exclusions(exercises):
    routine,_ = personalized_routine('중급',23,exercises,minutes=5,excluded=(REGIONS[0],),effort='가볍게')
    assert routine.items
    assert sum(map(item_seconds,routine.items)) <= 300
    assert all(REGIONS[0] not in LOAD_REGIONS[i.id] for i in routine.items)


def test_all_excluded(exercises):
    assert not personalized_routine('중급',23,exercises,excluded=REGIONS)[0].items


def test_catalog_and_goal(user_client):
    page = user_client.get('/exercises').get_data(as_text=True)
    assert '0</b> / 26 발견' in page and page.count('class="dex-cell"') == 26     # 도감: 26칸, 아직 발견 0
    assert '하체' in user_client.get('/exercises/glute_bridge').get_data(as_text=True)
    assert user_client.get('/exercises/nope').status_code == 404
    assert '핏이와 함께 성장하기' in user_client.get('/').get_data(as_text=True)
    user_client.post('/setup',data={'height':'175','weight':'70','level':'중급','weekly_goal':'4'})
    assert '0 / 4일' in user_client.get('/').get_data(as_text=True)


def test_preview_start_same(user_client):
    res = user_client.get('/routine',query_string={'minutes':'5','effort':'가볍게','excluded':REGIONS[0]})
    assert res.status_code == 200
    user_client.post('/workout/start',data={'minutes':'5','effort':'가볍게','excluded':REGIONS[0]})
    with user_client.session_transaction() as session:
        state=session['workout']
        assert state['personalized'] and state['items']
        assert all(REGIONS[0] not in LOAD_REGIONS[i['id']] for i in state['items'])


def test_empty_direct_start(user_client):
    res=user_client.post('/workout/start',data={'excluded':list(REGIONS)})
    assert res.status_code == 302 and '/routine' in res.headers['Location']
    with user_client.session_transaction() as session:
        assert 'workout' not in session
