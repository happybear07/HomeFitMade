"""실시간 랜덤 대결: 규칙(순수 함수), 두 저장소(SQLite·MongoDB), 웹 흐름."""
import mongomock
import pytest
from cryptography.fernet import Fernet

from homefit.logic import battle as rules
from homefit.storage.accounts import AccountStore
from homefit.storage.mongo_accounts import MongoAccountStore

from .test_deploy_render import PARTS, TODAY, make, record
from .test_v2_web import PW, post, profile, signup

NOW = 1_800_000_000.0
T = rules.TIME_LIMIT


def match(**kw):
    base = dict(id="m", creator=1, opponent=2, exercise="pushup", time_limit=T, created=NOW,
                creator_ready=None, opponent_ready=None, start_at=None, creator_live=None, opponent_live=None,
                creator_result=None, opponent_result=None)
    return {**base, **kw}


def final(good=10, reps=12, duration=T, avg=2.1, sd=0.3, partial=0):
    return dict(reps=reps, good_reps=good, partial_reps=partial, form_score=round(100 * good / reps) if reps else 0,
                duration_sec=duration, source="camera", avg_rep_sec=avg, tempo_sd=sd)


# ---------- 규칙 ----------

def test_phases():
    m = match()
    assert rules.phase(m, NOW + 10) == "ready"
    assert rules.phase(m, NOW + rules.READY_SECONDS) == "cancelled"
    s = NOW + 20
    m = match(start_at=s)
    assert [rules.phase(m, t) for t in (s - 1, s, s + T - 0.1, s + T, s + T + rules.GRACE_SECONDS)] == \
        ["countdown", "live", "live", "finishing", "done"]
    both = match(start_at=s, creator_result=final(), opponent_result=final())
    assert rules.phase(both, s + T) == "done"                                  # 둘 다 냈으면 바로 끝


def test_outcome_and_rating():
    s = NOW
    end = s + T + rules.GRACE_SECONDS
    win = match(start_at=s, creator_result=final(good=12), opponent_result=final(good=9))
    assert rules.outcome(win, end)["winner"] == 1
    assert not hasattr(rules, "coin_delta") and not hasattr(rules, "STAKES")     # 대결은 코인을 걸지 않는다
    # 결과를 못 낸 쪽은 마지막 실시간 개수로 판정한다
    left = match(start_at=s, creator_result=final(good=5, reps=5), opponent_live={"reps": 8, "good_reps": 8})
    assert rules.outcome(left, end)["winner"] == 2
    gone = match(start_at=s, creator_live={"reps": 1, "good_reps": 1})
    assert rules.outcome(gone, end)["winner"] == 1
    nobody = match(start_at=s)
    assert rules.outcome(nobody, end)["winner"] is None and rules.rating_change(nobody, 1000, 1000, end) is None
    # Elo: 같은 점수끼리 이기면 +16, 강한 사람을 이기면 더 많이 오른다
    assert rules.rating_change(win, 1000, 1000, end) == (16, -16)
    assert rules.elo(1000, 1400, 1) > 16 > rules.elo(1400, 1000, 1)
    tie = match(start_at=s, creator_result=final(), opponent_result=final())
    assert rules.rating_change(tie, 1000, 1000, end) == (0, 0)


def test_input_checks():
    assert rules.clean_progress({"reps": "3", "good_reps": "2"}, None, 5) == ({"reps": 3, "good_reps": 2}, None)
    assert rules.clean_progress({"reps": 2, "good_reps": 2}, {"reps": 3, "good_reps": 2}, 5)[1]   # 줄어듦
    assert rules.clean_progress({"reps": 30, "good_reps": 30}, None, 5)[1]                       # 너무 빠름
    assert rules.clean_progress({"reps": 3, "good_reps": 4}, None, 5)[1]
    assert rules.clean_result(final(), T)[0]["avg_rep_sec"] == 2.1
    assert rules.clean_result({**final(), "source": "file"}, T)[1]                              # 카메라만
    assert rules.clean_result(final(avg=0.2), T)[1]                                             # 0.2초에 1회는 불가능
    assert rules.clean_result({**final(), "avg_rep_sec": ""}, T)[0]["avg_rep_sec"] is None
    m = match(start_at=NOW, creator_live={"reps": 14, "good_reps": 12})
    assert rules.finish_ok(m, "creator", final(), NOW + T)[1]                                   # 실시간보다 적음
    assert rules.finish_ok(match(start_at=NOW), "creator", final(), NOW + 5)[1]                 # 흐른 시간보다 김
    assert rules.public_name("happybear") == "ha***" and rules.public_name(None) == "탈퇴한 사용자"


def test_overall_score():
    assert set(rules.WEIGHTS) == set(rules.EXERCISES)                  # 대결 종목마다 반영 비율이 있다
    assert rules.WEIGHTS == {"pushup": 1.0, "squat": 0.8, "leg_raise": 0.81, "knee_pushup": 0.54, "bridge": 0.54}
    assert rules.PLACEMENT_GAMES == 3
    placed = {"pushup": {"rating": 1080, "games": 3}, "squat": {"rating": 1040, "games": 5}}
    assert rules.overall_score(placed) == 1112                          # 1000 + 1.0×80 + 0.8×40
    assert rules.overall_score({}) == 1000
    # 1000점보다 낮은 종목은 0으로 친다(새 종목에 도전해도 종합이 떨어지지 않음)
    assert rules.overall_score({**placed, "squat": {"rating": 960, "games": 9}}) == 1080
    # 배치 판(3판) 전인 종목은 넣지 않는다
    assert rules.overall_score({**placed, "squat": {"rating": 1200, "games": 2}}) == 1080
    assert rules.overall_score({"squat": {"rating": 1016, "games": 3}}) == 1013   # 0.8×16 = 12.8 → 반올림
    assert rules.overall_score({"plank": {"rating": 1500, "games": 9}}) == 1000   # 비율이 없는 종목은 0
    assert rules.counted({"wins": 2, "losses": 1, "draws": 0}) and not rules.counted({"games": 2})


def test_overall_board_and_standing():
    row = lambda o, ex, r, w=3, l=0, d=0: dict(owner=o, username=f"u{o}", exercise=ex, rating=r, wins=w, losses=l, draws=d)
    rows = [row(1, "pushup", 1050), row(1, "squat", 990, 1, 2),
            row(2, "squat", 1100, 4), row(3, "pushup", 1300, 1, 0), row(4, "pushup", 1050, 2, 1)]
    board = rules.overall_board(rows)
    assert [(b["owner"], b["rating"]) for b in board] == [(2, 1080), (1, 1050), (4, 1050), (3, 1000)]
    assert board[1] == {"owner": 1, "username": "u1", "rating": 1050, "wins": 4, "losses": 2, "draws": 0}
    assert rules.standing(board, 4)["rank"] == 2 and rules.standing(board, 1)["rank"] == 2   # 같은 점수는 같은 순위
    assert rules.standing(board, 3) == {"rating": 1000, "wins": 1, "losses": 0, "draws": 0, "games": 1, "rank": 4}
    assert rules.standing(board, 9) == {"rating": 1000, "wins": 0, "losses": 0, "draws": 0, "games": 0, "rank": None}


def test_replay_rebuilds_per_exercise():
    s = NOW
    games = [match(id="a", created=s, start_at=s, settled=True, creator_result=final(good=12), opponent_result=final(good=9)),
             match(id="b", created=s + 1, start_at=s, settled=True, exercise="squat",
                   creator_result=final(good=5), opponent_result=final(good=9)),
             match(id="c", created=s + 2, settled=True),                          # 취소: 반영 안 함
             match(id="d", created=s + 3, start_at=s, settled=False, creator_result=final(good=12))]  # 정산 전
    table = rules.replay(games)
    assert table == {(1, "pushup"): {"rating": 1016, "wins": 1, "losses": 0, "draws": 0},
                     (2, "pushup"): {"rating": 984, "wins": 0, "losses": 1, "draws": 0},
                     (1, "squat"): {"rating": 984, "wins": 0, "losses": 1, "draws": 0},
                     (2, "squat"): {"rating": 1016, "wins": 1, "losses": 0, "draws": 0}}
    assert rules.tally(None, 1) == (0, 0, 1) and rules.tally(2, 1) == (0, 1, 0)


# ---------- 저장소 ----------

@pytest.fixture(params=["sqlite", "mongo"])
def store(request, tmp_path):
    if request.param == "sqlite":
        return AccountStore(tmp_path)
    key = Fernet.generate_key()
    s = MongoAccountStore(mongomock.MongoClient()["homefit_test"], key)
    s.test_key = key           # 같은 DB를 다시 여는 테스트(옮기기)에서 쓴다
    return s


def reopen(store):
    """앱을 다시 켠 것처럼 같은 DB로 저장소를 새로 만든다."""
    if isinstance(store, AccountStore):
        return AccountStore(store.path.parent)
    s = MongoAccountStore(store.db_, store.test_key)
    s.test_key = store.test_key
    return s


def rich(store, name):
    uid = store.register(name, PW)
    store.record_repo(uid).append(record())
    return uid


def test_store_battle_flow(store):
    a, b, c = rich(store, "alpha"), rich(store, "beta"), store.register("gamma", PW)
    coins = store.game(a, TODAY, PARTS)["coins"]
    assert store.battle_queue(a, "pushup", now=NOW) == (None, None)        # 기다림
    assert store.battle_queue(b, "squat", now=NOW + 1) == (None, None)     # 다른 운동은 안 붙음
    bid, err = store.battle_queue(b, "pushup", now=NOW + 2)
    assert bid and err is None
    assert store.battle_queue(a, "pushup", now=NOW + 3) == (bid, None)     # 기다리던 사람도 같은 대결
    assert store.game(a, TODAY, PARTS)["coins"] == coins                                     # 코인은 걸지 않는다

    m = store.battle(bid)
    assert (m["creator"], m["opponent"], m["time_limit"]) == (a, b, T)
    assert store.battle_ready(bid, c, now=NOW + 4) == "이 대결의 참가자가 아니에요."
    store.battle_ready(bid, a, now=NOW + 4)
    assert store.battle(bid)["start_at"] is None
    store.battle_ready(bid, b, now=NOW + 6)
    start = store.battle(bid)["start_at"]
    assert start == NOW + 6 + rules.COUNTDOWN

    assert store.battle_progress(bid, a, {"reps": 3, "good_reps": 3}, now=start + 3) is None
    assert store.battle_progress(bid, a, {"reps": 2, "good_reps": 2}, now=start + 4)         # 줄어들면 거절
    assert store.battle_progress(bid, b, {"reps": 4, "good_reps": 3}, now=start + 4) is None
    assert store.battle(bid)["opponent_live"] == {"reps": 4, "good_reps": 3}
    assert store.battle_finish(bid, a, final(good=12, reps=13), now=start + T + 1) is None
    assert store.battle_finish(bid, a, final(), now=start + T + 1) == "이미 결과를 냈어요."
    assert store.battle_finish(bid, b, final(good=8, reps=12), now=start + T + 2) is None

    done = start + T + 2
    store.battle_settle(bid, now=done)
    store.battle_settle(bid, now=done)                                                       # 두 번 불러도 한 번만
    # 푸시업 점수만 바뀐다. 스쿼트는 그대로, 종합은 배치 판(3판) 전이라 1000
    assert store.rating(a, "pushup")["rating"] == 1016 and store.rating(b, "pushup")["rating"] == 984
    assert store.rating(a, "pushup")["wins"] == 1 and store.rating(b, "pushup")["losses"] == 1
    assert store.rating(a, "pushup")["rank"] == 1 and store.rating(b, "pushup")["rank"] == 2
    assert store.rating(a, "squat") == {"rating": 1000, "wins": 0, "losses": 0, "draws": 0, "games": 0, "rank": None}
    assert store.rating(a) == {"rating": 1000, "wins": 1, "losses": 0, "draws": 0, "games": 1, "rank": 1}
    assert store.rating(c) == {"rating": 1000, "wins": 0, "losses": 0, "draws": 0, "games": 0, "rank": None}
    assert [r["username"] for r in store.leaderboard(exercise="pushup")] == ["alpha", "beta"]
    assert store.leaderboard(exercise="squat") == []
    assert [r["username"] for r in store.leaderboard()] == ["alpha", "beta"]          # 종합: 같은 점수면 승 많은 순
    assert store.battle(bid)["creator_delta"] == 16
    assert store.game(a, TODAY, PARTS)["coins"] == coins and store.game(b, TODAY, PARTS)["coins"] >= 0
    assert store.export(a)["battles"][0]["id"] == bid and store.export(a)["rating"]["wins"] == 1
    assert store.export(a)["ratings"]["pushup"]["rating"] == 1016

    store.delete(b)
    assert [r["username"] for r in store.leaderboard()] == ["alpha"]
    assert [r["username"] for r in store.leaderboard(exercise="pushup")] == ["alpha"]


def test_store_queue_stale_and_leave(store):
    a, b = rich(store, "alpha"), rich(store, "beta")
    store.battle_queue(a, "squat", now=NOW)
    # a가 QUEUE_STALE초 넘게 확인하지 않았으면 나간 것으로 보고 짝을 짓지 않는다
    assert store.battle_queue(b, "squat", now=NOW + rules.QUEUE_STALE + 1) == (None, None)
    store.battle_leave(b)
    assert store.battle_queue(a, "squat", now=NOW + 20) == (None, None)
    bid, _ = store.battle_queue(b, "squat", now=NOW + 21)
    assert bid
    # 준비하지 않으면 취소: 랭킹 변화 없음, 다시 줄 설 수 있다
    late = NOW + 21 + rules.READY_SECONDS
    store.battle_settle(bid, now=late)
    assert store.battle(bid)["settled"] and store.rating(a)["games"] == 0
    assert store.battle_queue(a, "squat", now=late) == (None, None)


def play(store, a, b, exercise, good_a, good_b, at):
    """a와 b가 한 판 해서 정산까지 마친다. 반환: 대결 id."""
    store.battle_queue(a, exercise, now=at)
    bid, _ = store.battle_queue(b, exercise, now=at + 1)
    store.battle_ready(bid, a, now=at + 2)
    store.battle_ready(bid, b, now=at + 2)
    start = store.battle(bid)["start_at"]
    first, second = store.battle(bid)["creator"], store.battle(bid)["opponent"]
    goods = {a: good_a, b: good_b}
    for who in (first, second):
        assert store.battle_finish(bid, who, final(good=goods[who], reps=max(goods[who], 1)), now=start + T + 1) is None
    store.battle_settle(bid, now=start + T + 2)
    return bid


def test_store_per_exercise_and_overall(store):
    a, b, c = (store.register(n, PW) for n in ("alpha", "beta", "gamma"))
    t = NOW
    for i in range(3):                                   # 푸시업: a가 b를 3번 이김
        play(store, a, b, "pushup", 12, 8, t)
        t += 200
    play(store, c, a, "squat", 10, 6, t)                 # 스쿼트: c가 a를 이김
    t += 200
    play(store, c, b, "squat", 10, 10, t)                # 스쿼트: c와 b 무승부

    pa = store.rating(a, "pushup")
    assert (pa["wins"], pa["games"], pa["rank"]) == (3, 3, 1) and pa["rating"] > 1040
    assert store.rating(a, "squat")["losses"] == 1 and store.rating(c, "squat")["rank"] == 1
    assert store.rating(b, "squat")["draws"] == 1
    # 종합: a는 푸시업 3판을 채워서 들어가고, 스쿼트(1판, 1000 미만)는 빠진다. c는 스쿼트 2판뿐이라 1000
    assert store.rating(a)["rating"] == rules.overall_score({"pushup": pa}) == pa["rating"]
    assert store.rating(c)["rating"] == 1000 and store.rating(a)["rank"] == 1
    assert store.rating(a)["games"] == 4 and store.rating(a)["losses"] == 1
    assert [r["username"] for r in store.leaderboard()] == ["alpha", "gamma", "beta"]
    assert [r["username"] for r in store.leaderboard(exercise="squat")][0] == "gamma"
    assert [r["username"] for r in store.leaderboard(exercise="pushup")] == ["alpha", "beta"]
    assert [r["username"] for r in store.leaderboard(2)] == ["alpha", "gamma"]
    keys = {"owner", "username", "rating", "wins", "losses", "draws"}
    assert all(set(r) == keys for ex in (None, "pushup") for r in store.leaderboard(exercise=ex))


def test_store_migrates_old_single_rating(store):
    """예전 DB(사람마다 점수 하나)를 열면 정산된 대결을 다시 계산해 종목별 점수로 옮긴다."""
    a, b = store.register("alpha", PW), store.register("beta", PW)
    play(store, a, b, "pushup", 12, 8, NOW)
    play(store, a, b, "squat", 5, 9, NOW + 200)
    before = {(who, ex): store.rating(who, ex) for who in (a, b) for ex in rules.EXERCISES}
    if isinstance(store, AccountStore):
        with store.db(True) as c:
            c.execute("DROP TABLE ratings")
            c.execute("CREATE TABLE ratings(owner INTEGER PRIMARY KEY, rating INTEGER NOT NULL, wins INTEGER NOT NULL DEFAULT 0, "
                      "losses INTEGER NOT NULL DEFAULT 0, draws INTEGER NOT NULL DEFAULT 0)")
            c.execute("INSERT INTO ratings VALUES(?,1000,1,1,0)", (a,))
    else:
        store.db_.ratings.drop()
        store.db_.ratings.insert_one({"_id": a, "delta": 0, "wins": 1, "losses": 1, "draws": 0})
    fresh = reopen(store)
    assert {(who, ex): fresh.rating(who, ex) for who in (a, b) for ex in rules.EXERCISES} == before
    assert reopen(fresh).rating(a, "pushup") == before[(a, "pushup")]       # 한 번만 옮긴다


# ---------- 웹 흐름 ----------

def test_battle_web_flow(tmp_path):
    app = make(tmp_path)
    s = app.extensions["homefit_accounts"]
    a, b, x = app.test_client(), app.test_client(), app.test_client()
    for c, name in ((a, "alpha"), (b, "beta"), (x, "gamma")):
        signup(c, name); profile(c)
    ua, ub = s.authenticate("alpha", PW), s.authenticate("beta", PW)
    with app.app_context():
        from homefit.clock import today
        day, parts = today(), {e.id: e.part for e in app.extensions["homefit"].exercises.all}
    done = dict(id="r1", date=day.isoformat(), completed=True, minutes=10,
                items=[{"id": e, "sets_done": 3} for e in list(parts)[:4]])
    for uid in (ua, ub):
        s.record_repo(uid).append(done)

    assert a.get("/battle").status_code == 200 and "랜덤 상대 찾기" in a.get("/battle").get_data(as_text=True)
    assert "실시간 랜덤 대결" in a.get("/").get_data(as_text=True)
    assert post(a, "/battle/queue", {"exercise": "plank"}).status_code == 400
    assert "걸 코인" not in a.get("/battle").get_data(as_text=True)
    assert post(a, "/battle/queue", {"exercise": "pushup"}).json == {"status": "waiting"}
    r = post(b, "/battle/queue", {"exercise": "pushup"}).json
    assert r["status"] == "matched"
    url = r["url"]
    assert post(a, "/battle/queue", {"exercise": "pushup"}).json["url"] == url
    bid = url.rsplit("/", 1)[1]

    page = a.get(url).get_data(as_text=True)
    assert 'data-battle="1"' in page and "js/battle/match.js" in page and "be***" in page and "beta" not in page
    assert x.get(url).status_code == 404 and post(x, f"{url}/sync").status_code == 404

    st = post(a, f"{url}/sync", {"action": "ready"}).json
    assert st["phase"] == "ready" and st["me"]["ready"] and not st["other"]["ready"]
    st = post(b, f"{url}/sync", {"action": "ready"}).json
    assert st["phase"] == "countdown" and 0 < st["start_in"] <= rules.COUNTDOWN

    # 시계를 앞으로 돌린 것처럼 시작 시각을 과거로 옮겨서 대결 중·끝 상태를 만든다
    m = s.battle(bid)
    shift = m["start_at"] - (__import__("time").time() - 3)
    with s.db(True) as c:
        c.execute("UPDATE battles SET start_at=start_at-? WHERE id=?", (shift, bid))
    st = post(a, f"{url}/sync", {"action": "tick", "reps": "2", "good_reps": "2"}).json
    assert st["phase"] == "live" and st["me"]["reps"] == 2 and st["error"] is None
    st = post(b, f"{url}/sync", {"action": "tick", "reps": "1", "good_reps": "1"}).json
    assert st["other"]["good_reps"] == 2                                            # 상대 개수가 실시간으로 보인다
    assert post(b, f"{url}/sync", {"action": "tick", "reps": "90", "good_reps": "90"}).json["error"]

    with s.db(True) as c:
        c.execute("UPDATE battles SET start_at=start_at-? WHERE id=?", (T, bid))
    fin = {k: str(v) for k, v in final(good=9, reps=10, duration=T, avg=2.5, sd=0.4).items()}
    st = post(a, f"{url}/sync", {"action": "finish", **fin}).json
    assert st["phase"] == "finishing" and st["me"]["final"]
    fin_b = {k: str(v) for k, v in final(good=6, reps=10, duration=T, avg=2.8, sd="").items()}
    st = post(b, f"{url}/sync", {"action": "finish", **fin_b}).json
    assert st["phase"] == "done" and st["result"]["result"] == "lose" and "coins" not in st["result"]
    assert st["result"]["rating"] == -16 and st["other"]["avg_rep_sec"] == 2.5 and st["me"]["tempo_sd"] is None
    st = post(a, f"{url}/sync").json
    assert st["result"]["result"] == "win" and st["result"]["rating"] == 16

    board = a.get("/ranking?exercise=pushup").get_data(as_text=True)
    assert "al***" in board and "1016" in board and "alpha" not in board and 'class="is-me"' in board
    assert 'aria-current="page">푸시업' in board
    overall = a.get("/ranking").get_data(as_text=True)
    assert 'aria-current="page">종합' in overall and "내 종합 점수" in overall and "배치 1/3" in overall
    assert "al***" in overall and "be***" in overall and "beta" not in overall
    squat = a.get("/ranking?exercise=squat").get_data(as_text=True)
    assert "아직 스쿼트 대결을 한 사람이 없어요" in squat and "al***" not in squat
    assert 'aria-current="page">종합' in a.get("/ranking?exercise=plank").get_data(as_text=True)
    assert "푸시업 1016점" in a.get(url).get_data(as_text=True)           # 대결 화면은 그 종목 점수
    lobby = a.get("/battle").get_data(as_text=True)
    assert "승리" in lobby and " C" not in lobby and "+16점" in lobby
    assert "내 점수 1016" in lobby and "1위" in lobby and "1승 0패 0무" in lobby
    assert "종합 랭크 · 배치 중" in lobby and "배치 1/3판" in lobby               # 1판만 했으면 등급은 아직 '?'
    assert post(a, "/battle/leave").json == {"status": "left"}


def test_practice_result_shows_tempo(tmp_path):
    c = make(tmp_path).test_client()
    signup(c, "alpha"); profile(c)
    data = {"exercise": "pushup", "challenge": "", "reps": "6", "good_reps": "6", "partial_reps": "0",
            "form_score": "100", "duration_sec": "20", "source": "camera", "avg_rep_sec": "2.25", "tempo_sd": "0.3"}
    page = post(c, "/pose/result", data).get_data(as_text=True)
    assert "평균 템포 2.2초/회" in page or "평균 템포 2.3초/회" in page


# ---------- 새 종목(무릎 푸시업·브릿지·레그 레이즈) 연결 ----------

def test_exercise_lists_match_counter_js():
    """서버 종목 목록·속도 제한·반영 비율이 브라우저 카운터(counter.js)와 어긋나지 않는다."""
    import re
    from pathlib import Path
    from homefit.logic import challenge
    js = (Path(__file__).resolve().parent.parent / "static/js/pose/counter.js").read_text(encoding="utf-8")
    body = js.split("const RULES = {", 1)[1].split("\n};", 1)[0]
    js_rules = dict(re.findall(r"\n  (\w+): \{.*?minRepMs: (\d+)", body, re.S))
    assert list(js_rules) == list(challenge.EXERCISES)
    assert set(challenge.MIN_REP_SEC) == set(rules.WEIGHTS) == set(challenge.EXERCISES)
    for ex, ms in js_rules.items():
        assert int(ms) == round(challenge.MIN_REP_SEC[ex] * 1000), ex


def test_speed_limit_per_exercise():
    from homefit.logic import challenge
    fast = final(good=31, reps=31, duration=30, avg=0.95)
    assert challenge.plausible(fast, 30, "pushup") is None                  # 푸시업 0.95초에 1회는 가능
    assert challenge.plausible(fast, 30, "leg_raise")                       # 레그 레이즈는 1초에 1회가 한계
    assert rules.clean_result(fast, 30, "leg_raise")[1]
    assert rules.clean_progress({"reps": 9, "good_reps": 9}, None, 5, "leg_raise")[1]
    assert rules.clean_progress({"reps": 9, "good_reps": 9}, None, 5, "knee_pushup")[1] is None


def test_new_exercises_on_pages_and_queue(tmp_path):
    app = make(tmp_path)
    s = app.extensions["homefit_accounts"]
    a, b = app.test_client(), app.test_client()
    signup(a, "alpha"); profile(a); signup(b, "beta"); profile(b)
    page = a.get("/pose?exercise=bridge").get_data(as_text=True)
    assert 'data-exercise="bridge"' in page and 'data-guide="bridge" >' in page   # 브릿지 촬영 안내가 보임
    assert 'data-guide="squat" hidden' in page and 'img/setup/bridge.webp' in page
    assert "레그 레이즈" in a.get("/battle").get_data(as_text=True)
    assert post(a, "/battle/queue", {"exercise": "leg_raise"}).json == {"status": "waiting"}
    url = post(b, "/battle/queue", {"exercise": "leg_raise"}).json["url"]
    assert "다리를 펴고 누워요" in b.get(url).get_data(as_text=True)
    assert s.battle(url.rsplit("/", 1)[1])["exercise"] == "leg_raise"
    assert "글루트 브릿지" in a.get("/ranking?exercise=bridge").get_data(as_text=True)


def test_grade_badges():
    g = rules.grade
    assert g(1000)["letter"] == "C" and g(1000)["next_letter"] == "B" and g(1000)["to_next"] == 50
    assert [g(n)["letter"] for n in (0, 949, 950, 1049, 1050, 1150, 1250, 1399, 1400, 2000)] ==         ["D", "D", "C", "C", "B", "A", "S", "S", "SS", "SS"]
    assert g(1500)["next_letter"] is None and g(1500)["to_next"] is None          # 최고 등급
    assert g(1300, placed=False)["letter"] == "?"                                  # 배치 판 전에는 등급 없음
    lows = [row[0] for row in rules.GRADES]
    assert lows == sorted(lows, reverse=True) and lows[-1] == 0


def test_grade_emblem_pictures_exist():
    from pathlib import Path
    static = Path(__file__).resolve().parent.parent / "static"
    images = {rules.grade(low)["image"] for low, *_ in rules.GRADES} | {rules.grade(0, placed=False)["image"]}
    assert len(images) == len(rules.GRADES) + 1
    for img in images:
        assert (static / img).exists(), img


def test_every_pose_exercise_has_a_setup_picture():
    """자세 분석 운동마다 촬영 준비 장면 그림이 있어야 한다(static/img/setup/<운동>.webp)."""
    from pathlib import Path
    from homefit.logic.challenge import EXERCISES
    root = Path(__file__).resolve().parent.parent / "static" / "img" / "setup"
    assert sorted(p.stem for p in root.glob("*.webp")) == sorted(EXERCISES)
