"""탭 아이콘 표정과 앱 아이콘 숫자 배지 (v1.1.0)."""
from datetime import date, timedelta
from pathlib import Path

from homefit.clock import today as clock_today
from homefit.logic.mascot import BODIES, MASCOTS, MOODS, body_stage, favicon, image, pick
from homefit.logic.streak import MOOD, goal_left

from .test_deploy_render import make
from .test_v2_web import PW, post, profile, signup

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


def test_every_mascot_has_every_picture():
    for animal in MASCOTS:
        for mood in MOOD.values():
            assert (STATIC / "img/mascot" / animal / f"favicon-{mood}.png").exists(), (animal, mood)
        for pose in MOODS + BODIES:
            assert (STATIC / "img/mascot" / animal / f"{pose}.webp").exists(), (animal, pose)


def test_mascot_rules():
    assert pick("cat") == "cat" and pick("dragon") == "bear" and pick(None) == "bear"
    assert [body_stage(n) for n in (1, 5, 6, 9, 10, 20)] == ["base", "base", "toned", "toned", "buff", "buff"]
    assert image("puppy", "sad") == "img/mascot/puppy/sad.webp"
    assert image("puppy", "../x") == "img/mascot/puppy/happy.webp"        # 이상한 값은 기본 표정
    assert favicon("rabbit", "angry") == "img/mascot/rabbit/favicon-angry.png"


def test_pages_carry_mood_icon_and_badge(tmp_path):
    app = make(tmp_path)
    store = app.extensions["homefit_accounts"]
    c = app.test_client()
    page = c.get("/login").get_data(as_text=True)
    assert "bear/favicon-happy.png" in page and 'data-badge=""' in page          # 로그인 전: 기본 곰, 배지 없음

    signup(c, "alpha"); profile(c)                                          # 주 3일 목표
    page = c.get("/records").get_data(as_text=True)
    assert "favicon-happy.png" in page and 'data-badge="0"' in page          # 기록이 없으면 쉰 날짜 0

    owner = store.authenticate("alpha", PW)
    repo = store.record_repo(owner)
    today = clock_today()
    repo.append(rec(today, "t1"))
    assert 'data-badge="0"' in c.get("/records").get_data(as_text=True)    # 오늘 운동했으면 배지 없음(0)

    # 마지막 운동이 10일 전이면 화난 곰(g2)
    for r in repo.all():
        repo.update(r["id"], date=(today - timedelta(days=10)).isoformat())
    page = c.get("/records").get_data(as_text=True)
    assert "favicon-angry.png" in page and 'data-badge="10"' in page       # 배지 = 쉰 날짜(핏이 알림과 같은 숫자)
    # 홈 화면 시연용 ?stage= 는 탭 아이콘도 같이 바꾼다
    assert "favicon-fallen.png" in c.get("/?stage=g3").get_data(as_text=True)


def test_choose_mascot_changes_every_picture(tmp_path):
    app = make(tmp_path)
    c = app.test_client()
    signup(c, "bravo"); profile(c)
    page = c.get("/setup").get_data(as_text=True)
    assert 'value="bear" checked' in page and "img/mascot/cat/base.webp" in page   # 기본은 곰, 네 동물 다 보임
    assert "img/mascot/bear/level0.webp" in c.get("/").get_data(as_text=True)              # 곰은 핏이 11단계 그림
    post(c, "/setup", {"height": "175", "weight": "70", "level": "중급", "weekly_goal": "3", "mascot": "rabbit"})
    home = c.get("/").get_data(as_text=True)
    assert "img/mascot/rabbit/level0.webp" in home and "img/mascot/rabbit/favicon-happy.png" in home
    assert "img/mascot/rabbit/base.webp" in home                                  # 나의 핏이(Lv.1) 성장 그림
    assert "img/mascot/bear/" not in home
    shop = c.get("/shop").get_data(as_text=True)
    assert "img/mascot/rabbit/toned.webp" in shop and "img/mascot/rabbit/buff.webp" in shop   # 성장 미리보기
    # 다른 값을 보내도 저장된 동물은 그대로(이상한 값은 무시)
    post(c, "/setup", {"height": "175", "weight": "70", "level": "중급", "weekly_goal": "3", "mascot": "dragon"})
    assert "img/mascot/rabbit/level0.webp" in c.get("/").get_data(as_text=True)


def test_every_mascot_has_eleven_level_pictures(tmp_path):
    """곰·토끼·강아지·고양이 모두 핏이 11단계 그림(홈 SVG + 알림 PNG)이 있고, 홈은 고른 동물의 단계 그림을 쓴다."""
    from pathlib import Path
    from homefit.logic.mascot import MASCOTS, level_image, level_png
    static = Path(__file__).resolve().parents[1] / "static"
    for animal in MASCOTS:
        for n in range(11):
            assert (static / level_image(animal, n)).is_file()
            assert (static / level_png(animal, n)).is_file()
    app = make(tmp_path)
    c = app.test_client()
    signup(c, "charlie"); profile(c)
    post(c, "/setup", {"height": "175", "weight": "70", "level": "중급", "weekly_goal": "3", "mascot": "cat"})
    home = c.get("/?bear=8").get_data(as_text=True)
    assert "img/mascot/cat/level8.webp" in home and "고양이" in home
