"""루틴 추천 근거 보여주기, 체형별 비교 화면, 운동 완료 때 핏이 회복 (12/12 피드백 반영)."""
from datetime import timedelta

import pytest

from homefit.clock import today as real_today
from homefit.logic.recommend import explain
from homefit.routes import workout as workout_routes

from .test_v2_web import post, profile, signup


@pytest.fixture
def secure_app(app):
    app.config['LEGACY_TEST_MODE'] = False
    return app


def test_explain_states_the_rules():
    lines = explain("초급", 22.9)
    assert lines[0].startswith("BMI 22.9") and "초급" in lines[0]
    assert "상체 1개 · 하체 2개 · 코어 1개" in lines[1] and "10회" in lines[1] and "× 2세트" in lines[1]
    assert not any("관절" in l for l in lines)                       # BMI 25 미만이면 대체 규칙 문장 없음
    heavy = explain("중급", 29.4, 1.1)
    assert any("관절 부담" in l for l in heavy) and any("+10%" in l for l in heavy)
    assert any("-10%" in l for l in explain("고급", 20.0, 0.9))


def test_routine_page_shows_why_and_compare_page_differs(secure_app):
    c = secure_app.test_client(); signup(c, 'alpha'); profile(c)
    page = c.get('/routine').get_data(as_text=True)
    assert '왜 이 루틴인가요?' in page and 'BMI 22.9' in page and '/routine/compare' in page
    cmp = c.get('/routine/compare').get_data(as_text=True)
    assert cmp.count('cmp-col') >= 3 and '마른 초보' in cmp and '체중 많은 중급' in cmp
    assert '관절 보호:' in cmp                                       # BMI 30.4 → 점프 운동 대체
    custom = c.get('/routine/compare?h0=180&w0=60&l0=고급').get_data(as_text=True)
    assert 'value="180"' in custom and 'BMI <strong class="num">18.5</strong>' in custom
    assert c.get('/routine/compare?h0=abc&w0=-5&l0=전문가').status_code == 200   # 이상한 값은 기본값


def _finish_workout(c):
    assert post(c, '/workout/start', {'part': '전신'}).status_code == 302
    for _ in range(100):
        if post(c, '/workout/set-done').headers['Location'].endswith('/complete'):
            return
    pytest.fail('운동 완료 안 됨')


def test_complete_shows_fiti_revived_after_a_break(secure_app, monkeypatch):
    c = secure_app.test_client(); signup(c, 'alpha'); profile(c)
    _finish_workout(c)
    assert '핏이가 다시 웃었어요' not in c.get('/complete').get_data(as_text=True)   # 첫 운동은 회복 없음
    later = real_today() + timedelta(days=10)                          # 10일 쉬고 다시 운동 → 4단계에서 회복
    monkeypatch.setattr(workout_routes, 'today', lambda: later)
    _finish_workout(c)
    page = c.get('/complete').get_data(as_text=True)
    assert '핏이가 다시 웃었어요' in page and '운동 전 · 4단계' in page and 'level0.webp' in page
