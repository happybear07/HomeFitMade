"""v1.8.1 기록 달력: 날짜를 누르면 그날 운동 기록을 본다."""
from datetime import timedelta

from homefit import context as ctx
from homefit.clock import today


def _add(app, day, completed=True, effort=None):
    item = {'id': 'bodyweight_squat', 'sets_done': 3, 'sets_planned': 3, 'skipped': False,
            'unit': '회', 'reps': 12, 'rest_sec': 60}
    if effort:
        item['effort'] = effort
    skipped = {'id': 'plank', 'sets_done': 0, 'sets_planned': 2, 'skipped': True, 'unit': '초', 'reps': 30, 'rest_sec': 30}
    with app.app_context():
        ctx.records().append({'date': day.isoformat(), 'started_at': f'{day.isoformat()}T07:30:00+09:00',
                              'completed': completed, 'part': '하체', 'minutes': 14, 'calories': 88,
                              'items': [item, skipped], 'feedback': '적당해요'})


def test_calendar_days_are_links(user_client):
    page = user_client.get('/records').get_data(as_text=True)
    t = today()
    assert f'href="/records?day={t.isoformat()}#cal"' in page
    # 미래 날짜는 누를 수 없다
    tomorrow = t + timedelta(days=1)
    if tomorrow.month == t.month:
        assert f'day={tomorrow.isoformat()}' not in page


def test_picked_day_shows_that_days_workout(app, user_client):
    day = today() - timedelta(days=3)
    _add(app, day, effort='힘들었어요')
    page = user_client.get(f'/records?day={day.isoformat()}').get_data(as_text=True)
    assert 'class="card dd"' in page and 'is-sel' in page
    assert '07:30 · 하체 루틴' in page and '맨몸 스쿼트' in page and '플랭크' in page
    assert '12회 × 3/3세트' in page and '건너뜀' in page and '😮‍💨' in page
    assert '88' in page and '적당해요' in page
    # 그 달로 넘어가 있다
    assert f'{day.year}년 {day.month}월' in page


def test_defaults_to_latest_workout_and_rest_days(app, user_client):
    day = today() - timedelta(days=1)
    _add(app, day)
    if day.month == today().month:
        page = user_client.get('/records').get_data(as_text=True)
        assert 'class="card dd"' in page and '07:30' in page
    rest = today() - timedelta(days=5)
    page = user_client.get(f'/records?day={rest.isoformat()}').get_data(as_text=True)
    assert '이 날은 쉬었어요' in page


def test_bad_or_future_day_is_ignored(user_client):
    for value in ('nope', (today() + timedelta(days=3)).isoformat()):
        r = user_client.get(f'/records?day={value}')
        assert r.status_code == 200 and 'class="card dd"' not in r.get_data(as_text=True)
