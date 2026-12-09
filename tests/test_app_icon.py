"""탭 아이콘 표정과 앱 아이콘 숫자 배지 (v1.1.0)."""
from datetime import date, timedelta
from pathlib import Path

from homefit.clock import today as clock_today
from homefit.logic.streak import MOOD, goal_left

from .test_deploy_render import make
from .test_v2_web import PW, profile, signup

STATIC = Path(__file__).resolve().parent.parent / "static"


def rec(day: date, rid: str, completed=True):
    return dict(id=rid, date=day.isoformat(), completed=completed, minutes=4, items=[])


def test_goal_left_counts_this_week_only():
    wed = date(2026, 12, 9)                       # 수요일
    mon, sun_before = wed - timedelta(days=2), wed - timedelta(days=3)
    records = [rec(mon, "a"), rec(wed, "b"), rec(wed, "c"),   # 같은 날 두 번은 하루
               rec(sun_before, "d"),                          # 지난주 일요일은 안 셈
               rec(wed - timedelta(days=1), "e", completed=False)]   # 중단 기록은 안 셈
    assert goal_left(records, wed, 3) == 1
    assert goal_left(records, wed, 2) == 0
    assert goal_left([], wed, 5) == 5
    assert goal_left(records, wed, "모름") == 1            # 이상한 목표 값은 기본 3일


def test_every_mood_has_an_icon():
    for mood in MOOD.values():
        assert (STATIC / "img/bear" / f"favicon-{mood}.png").exists()
        assert (STATIC / "img/bear" / f"{mood}.webp").exists()


def test_pages_carry_mood_icon_and_badge(tmp_path):
    app = make(tmp_path)
    store = app.extensions["homefit_accounts"]
    c = app.test_client()
    page = c.get("/login").get_data(as_text=True)
    assert "favicon-happy.png" in page and 'data-badge=""' in page          # 로그인 전: 기본 곰, 배지 없음

    signup(c, "alpha"); profile(c)                                          # 주 3일 목표
    page = c.get("/records").get_data(as_text=True)
    assert "favicon-happy.png" in page and 'data-badge="3"' in page

    owner = store.authenticate("alpha", PW)
    repo = store.record_repo(owner)
    today = clock_today()
    repo.append(rec(today, "t1"))
    assert 'data-badge="2"' in c.get("/records").get_data(as_text=True)    # 오늘 하나 하면 2일 남음

    # 마지막 운동이 10일 전이면 화난 곰(g2)
    for r in repo.all():
        repo.update(r["id"], date=(today - timedelta(days=10)).isoformat())
    page = c.get("/records").get_data(as_text=True)
    assert "favicon-angry.png" in page
    # 홈 화면 시연용 ?stage= 는 탭 아이콘도 같이 바꾼다
    assert "favicon-fallen.png" in c.get("/?stage=g3").get_data(as_text=True)
