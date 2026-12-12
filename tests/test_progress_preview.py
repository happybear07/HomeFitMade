from homefit.logic.progress_preview import progress_preview
from homefit.logic.recommend import build_routine
from homefit.routes.routine import recommend_for_user


def test_progress_empty(exercises):
    result = progress_preview(None, exercises)
    assert result['saved'] is None
    assert (result['min_percent'], result['max_percent']) == (70, 130)


def test_progress_matches_actual_routine(exercises):
    user = dict(height_cm=175, weight_kg=70, level='중급', rep_multiplier=1.21,
                adjust_reason='test', coach_v3={'enabled': True})
    routine = build_routine('중급', 22, exercises, multiplier=1.21)
    saved = progress_preview(user, exercises, routine, ['actual reason'])['saved']
    assert saved['percent'] == 121 and saved['effective_percent'] == 121
    assert saved['adaptive'] and saved['reasons'] == ['actual reason']
    assert [r['actual'] for r in saved['rows']] == [it.reps for it in routine.items]
    assert any(r['delta'] > 0 for r in saved['rows'])


def test_progress_collapsed_and_read_only(client, app):
    repo = app.extensions['homefit'].users
    page = client.get('/setup').get_data(as_text=True)
    assert '점진적 과부하 보기' in page and '아직 개인별 기록이 없어요' in page
    assert 'id="progress-preview"' in page
    assert repo.get() is None
    client.post('/setup', data={'height':'175', 'weight':'70', 'level':'중급'})
    user = repo.get()
    repo.save({**user, 'rep_multiplier':1.21, 'adjust_reason':'테스트 변경 이유'})
    before = repo.get()
    with client.application.test_request_context('/setup'):
        expected, _ = recommend_for_user(before, '전신')
    page = client.get('/setup').get_data(as_text=True)
    assert '121%' in page and '테스트 변경 이유' in page and 'rp-personal-table' in page
    for item in expected.items:
        assert f'{item.reps}{item.unit}' in page
    assert repo.get() == before
