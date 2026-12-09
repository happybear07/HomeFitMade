"""주간 리그(티어): 규칙(순수 함수), 두 저장소(SQLite·MongoDB), 웹 흐름."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from homefit.logic import battle as battle_rules
from homefit.logic import league as rules

from .test_battle import final, match, store  # noqa: F401  (store는 SQLite·Mongo 둘 다 도는 fixture)
from .test_deploy_render import PARTS, TODAY, form, make
from .test_v2_web import PW, post, profile, signup

KST = ZoneInfo("Asia/Seoul")


def kst(*args) -> float:
    return datetime(*args, tzinfo=KST).timestamp()


MON = kst(2026, 12, 7)           # 2026-12-07(월) 0시
NEXT = MON + 7 * 86400


# ---------- 규칙 ----------

def test_week_boundaries_are_korean_monday():
    assert rules.week_key(MON) == "2026-12-07"
    assert rules.week_key(MON - 1) == "2026-11-30"                       # 일요일 23:59:59는 지난주
    assert rules.week_key(kst(2026, 12, 13, 23, 59)) == "2026-12-07"
    assert rules.week_end("2026-12-07") == NEXT
    assert rules.time_left("2026-12-07", NEXT - 2 * 86400 - 5 * 3600) == "2일 5시간"
    assert rules.time_left("2026-12-07", NEXT - 3 * 3600 - 600) == "3시간 10분"
    assert rules.time_left("2026-12-07", NEXT + 5) == "0분"


def test_zones_promote_and_demote():
    assert rules.zones(20, 0) == (5, 0)                 # 브론즈는 강등 없음
    assert rules.zones(20, 3) == (5, 3)
    assert rules.zones(20, rules.TOP) == (0, 3)         # 챔피언은 승급 없음
    assert rules.zones(6, 3) == (2, 0)                  # 6명 이하 방은 강등 없음
    assert rules.zones(1, 2) == (1, 0)
    assert [rules.move(r, 20, 3) for r in (1, 5, 6, 17, 18, 20)] == [1, 1, 0, 0, -1, -1]
    assert rules.move(1, 1, 0, xp=rules.PROMOTE_MIN_XP - 1) == 0                # 승급권이어도 XP가 모자라면 유지


def test_board_ties_go_to_who_got_there_first():
    rows = [dict(owner=1, xp=50, last=30.0), dict(owner=2, xp=50, last=10.0), dict(owner=3, xp=80, last=99.0),
            dict(owner=4, xp=5, last=1.0)]
    b = rules.board(rows, 1)
    assert [(r["owner"], r["rank"], r["zone"]) for r in b] == [(3, 1, "up"), (2, 2, None), (1, 3, None), (4, 4, None)]
    assert rules.settle(rows, 3, 1) == {"rank": 1, "n": 4, "tier": 1, "new_tier": 2, "move": 1}
    assert rules.settle(rows, 9, 1) is None
    assert rules.tier_info(99)["key"] == "champion" and rules.tier_info(-1)["name"] == "브론즈"
    assert len({t["key"] for t in rules.TIERS}) == len(rules.TIERS) == 7


def test_xp_rules():
    s = 100.0
    end = s + battle_rules.TIME_LIMIT + battle_rules.GRACE_SECONDS
    win = match(start_at=s, creator_result=final(good=12), opponent_result=final(good=9))
    assert rules.battle_xp(win, 1, end) == 12 + 20 and rules.battle_xp(win, 2, end) == 9 + 5
    tie = match(start_at=s, creator_result=final(), opponent_result=final())
    assert rules.battle_xp(tie, 1, end) == 10 + 10
    gone = match(start_at=s, creator_result=final(good=3, reps=3))
    assert rules.battle_xp(gone, 1, end) == 23 and rules.battle_xp(gone, 2, end) == 0   # 기록 없는 쪽은 0
    assert rules.battle_xp(match(), 1, s + battle_rules.READY_SECONDS) == 0                # 취소된 대결
    assert rules.battle_xp(win, 3, end) == 0                                                # 참가자 아님
    assert rules.challenge_xp({"good_reps": 11}) == 16
    sets = lambda n, done=True: {"completed": done, "items": [{"sets_done": n}]}
    assert rules.workout_xp(sets(4)) == 22 and rules.workout_xp(sets(4, False)) == 12
    assert rules.workout_xp(sets(50)) == 70 and rules.workout_xp(sets(0)) == 0


# ---------- 저장소 ----------

def test_store_award_is_idempotent_and_capped(store):
    a = store.register("alpha", PW)
    assert store.league(a, MON + 10) == {"week": "2026-12-07", "tier": 0, "joined": False, "xp": 0, "rows": [],
                                         "last": {"week": None, "rank": None, "n": 0, "tier": 0, "new_tier": 0, "move": 0}}
    assert store.league_award(a, "workout:r1", 22, now=MON + 10) == 22
    assert store.league_award(a, "workout:r1", 22, now=MON + 20) == 0                 # 같은 기록은 한 번만
    assert store.league_award(a, "practice:2026-12-07", 30, now=MON + 30, cap=50) == 30
    assert store.league_award(a, "practice:2026-12-07", 30, now=MON + 40, cap=50) == 20   # 하루 상한 50
    assert store.league_award(a, "practice:2026-12-07", 5, now=MON + 50, cap=50) == 0
    assert store.league_award(a, "zero", 0, now=MON + 60) == 0
    view = store.league(a, MON + 100)
    assert view["joined"] and view["xp"] == 72 and view["tier"] == 0
    assert [(r["owner"], r["username"], r["xp"]) for r in view["rows"]] == [(a, "alpha", 72)]
    assert store.league(a, NEXT + 1)["xp"] == 0                                        # 다음 주는 0부터


def test_store_weekly_promotion(store, monkeypatch):
    monkeypatch.setattr(rules, "GROUP_SIZE", 3)
    a, b, c, d = (store.register(n, PW) for n in ("alpha", "beta", "gamma", "delta"))
    for who, xp in ((a, 30), (b, 20), (c, 10), (d, 5)):
        store.league_award(who, "w1", xp, now=MON + who)
    groups = {}
    for who in (a, b, c, d):
        rows = store.league(who, MON + 100)["rows"]
        groups[who] = tuple(sorted(r["owner"] for r in rows))
    assert groups[a] == groups[b] == groups[c] == tuple(sorted((a, b, c))) and groups[d] == (d,)   # 3명 차면 새 방

    # 다음 주: 3명 방의 1등(a, 30XP)만 실버로. 혼자 방의 d는 1등이지만 XP가 승급 최소(30)보다 적어 유지
    after = {who: store.league(who, NEXT + 10) for who in (a, b, c, d)}
    assert after[a]["tier"] == 1 and after[a]["last"]["move"] == 1 and after[a]["last"]["rank"] == 1
    assert after[b]["tier"] == 0 and after[b]["last"]["move"] == 0 and after[b]["last"]["n"] == 3
    assert after[d]["tier"] == 0 and after[d]["last"]["rank"] == 1
    assert not after[a]["joined"]
    store.league_award(a, "w2", 7, now=NEXT + 20)
    store.league_award(b, "w2", 9, now=NEXT + 30)
    assert store.league(a, NEXT + 40)["tier"] == 1 and store.league(b, NEXT + 40)["tier"] == 0
    assert [r["owner"] for r in store.league(a, NEXT + 40)["rows"]] == [a]              # 실버 방은 따로

    # 한 주 쉬어도 티어는 그대로(마지막으로 참가한 주의 결과)
    assert store.league(a, NEXT + 14 * 86400)["tier"] == 1


def test_store_battle_and_challenge_give_xp(store):
    a, b = store.register("alpha", PW), store.register("beta", PW)
    now = MON + 3600
    store.battle_queue(a, "pushup", now=now)
    bid, _ = store.battle_queue(b, "pushup", now=now + 1)
    store.battle_ready(bid, a, now=now + 2)
    store.battle_ready(bid, b, now=now + 3)
    start = store.battle(bid)["start_at"]
    store.battle_finish(bid, a, final(good=12, reps=13), now=start + battle_rules.TIME_LIMIT)
    store.battle_finish(bid, b, final(good=8, reps=12), now=start + battle_rules.TIME_LIMIT + 1)
    done = start + battle_rules.TIME_LIMIT + 2
    store.battle_settle(bid, done)
    store.battle_settle(bid, done + 5)                                                 # 두 번 정산해도 한 번만
    assert store.league(a, done)["xp"] == 32 and store.league(b, done)["xp"] == 13

    code, err = store.create_challenge(a, "pushup", 0, 30, TODAY, PARTS)
    assert err is None
    assert store.submit_challenge(code, a, dict(final(good=11), submitted_at=done)) is None
    assert store.league(a, done + 10)["xp"] == 32 + 16


def test_store_export_and_delete(store):
    a, b = store.register("alpha", PW), store.register("beta", PW)
    store.league_award(a, "workout:r1", 22, now=MON + 10)
    store.league_award(b, "workout:r1", 12, now=MON + 11)
    data = store.export(a)
    assert [x["key"] for x in data["league_xp"]] == ["workout:r1"] and data["league_weeks"][0]["week"] == "2026-12-07"
    store.delete(a)
    assert [r["owner"] for r in store.league(b, MON + 20)["rows"]] == [b]               # 탈퇴한 사람은 방에서 빠짐


# ---------- 웹 ----------

def test_league_web_flow(tmp_path):
    app = make(tmp_path)
    c = app.test_client()
    assert c.get("/league").status_code == 302                                         # 로그인 필요
    signup(c, "alpha"); profile(c)
    page = c.get("/league").get_data(as_text=True)
    assert "브론즈 리그" in page and "참가 전" in page and "XP는 이렇게 모아요" in page
    assert "주간 리그 · 브론즈" in c.get("/").get_data(as_text=True)
    # 카메라 연습: 정자세 개수만큼, 하루 50XP까지
    assert "주간 리그 +30 XP" in post(c, "/pose/result", form(good=30, reps=31, duration=50)).get_data(as_text=True)
    assert "주간 리그 +20 XP" in post(c, "/pose/result", form(good=30, reps=31, duration=50)).get_data(as_text=True)
    assert "주간 리그 +" not in post(c, "/pose/result", form(good=30, reps=31, duration=50)).get_data(as_text=True)
    page = c.get("/league").get_data(as_text=True)
    assert "1위 / 1명" in page and ">나<" in page and "50 XP" in page and "여기까지 승급" in page
    # 루틴 운동을 끝내면 기록 XP
    assert post(c, "/workout/start", {"part": "전신"}).status_code == 302
    for _ in range(100):
        if post(c, "/workout/set-done").headers["Location"].endswith("/complete"):
            break
    else:
        pytest.fail("운동 완료 안 됨")
    s = app.extensions["homefit_accounts"]
    uid = s.authenticate("alpha", PW)
    rec = s.record_repo(uid).all()[-1]
    assert s.league(uid)["xp"] == 50 + rules.workout_xp(rec) > 50
