"""배포(Render + MongoDB Atlas) 준비, 보안 헤더, PWA, 자세 분석 결과, 푸시업 내기 테스트."""
import shutil
from datetime import date

import mongomock
import pytest
from cryptography.fernet import Fernet

from homefit import config, create_app
from homefit.logic import challenge as rules
from homefit.storage.accounts import AccountStore
from homefit.storage.mongo_accounts import MongoAccountStore

from .conftest import DATA
from .test_v2_web import PW, post, profile, signup, token

TODAY = date(2026, 12, 7)
PARTS = {"a": "상체", "b": "하체"}
NOW = 1_800_000_000.0


def record(rid="r1"):
    return dict(id=rid, date=TODAY.isoformat(), completed=True, minutes=4,
                items=[{"id": "a", "sets_done": 1}, {"id": "b", "sets_done": 1}])


def result(good=10, reps=12, duration=58, source="camera", partial=1):
    return dict(reps=reps, good_reps=good, partial_reps=partial,
                form_score=round(100 * good / reps) if reps else 0, duration_sec=duration, source=source)


# ---------- 내기 규칙 (순수 함수) ----------

def test_plausible_accepts_normal_and_rejects_impossible():
    assert rules.plausible(result(), 60) is None
    assert rules.plausible(result(good=13, reps=12), 60)                      # 정자세가 전체보다 많음
    assert rules.plausible(result(duration=90), 60)                           # 제한 시간 초과
    assert rules.plausible(result(good=100, reps=100, duration=30), 30)       # 1초에 3회 넘게
    assert rules.plausible(result(source="upload"), 60)
    assert rules.plausible({**result(), "form_score": 100}, 60)                # 점수가 비율과 안 맞음
    assert rules.plausible({"reps": "열", "good_reps": 1}, 60)
    assert rules.plausible(result(good=0, reps=0, partial=0), 60) is None      # 0개도 결과로는 인정


def challenge(**kw):
    base = dict(code="x", creator=1, opponent=2, exercise="pushup", stake=20, time_limit=60,
                created=NOW - 10, expires=NOW + 3600, creator_result=None, opponent_result=None)
    return {**base, **kw}


def test_outcome_and_coins():
    open_ = challenge(opponent=None)
    assert rules.outcome(open_, NOW) == {"state": "open", "winner": None}
    assert rules.coin_delta(open_, 1, NOW) == -20                              # 진행 중엔 묶어 둔다
    assert rules.coin_delta(open_, 1, NOW + 7200) == 0                         # 아무도 안 오면 환불

    done = challenge(creator_result=result(good=10), opponent_result=result(good=9))
    assert rules.outcome(done, NOW)["winner"] == 1
    assert rules.coin_delta(done, 1, NOW) == 20 and rules.coin_delta(done, 2, NOW) == -20
    assert rules.coin_delta(done, 3, NOW) == 0

    tie_break = challenge(creator_result=result(good=10, reps=12), opponent_result=result(good=10, reps=14))
    assert rules.outcome(tie_break, NOW)["winner"] == 2                       # 정자세 같으면 전체 개수
    tie = challenge(creator_result=result(), opponent_result=result())
    assert rules.outcome(tie, NOW)["winner"] is None and rules.coin_delta(tie, 1, NOW) == 0

    only_one = challenge(opponent_result=result())
    assert rules.outcome(only_one, NOW)["state"] == "playing"
    assert rules.outcome(only_one, NOW + 7200) == {"state": "expired", "winner": 2}
    assert rules.coin_delta(challenge(stake=0, creator_result=result(1), opponent_result=result(9)), 1, NOW) == 0


# ---------- 두 저장소(SQLite, MongoDB)가 같은 규칙으로 동작 ----------

@pytest.fixture(params=["sqlite", "mongo"])
def store(request, tmp_path):
    if request.param == "sqlite":
        return AccountStore(tmp_path)
    return MongoAccountStore(mongomock.MongoClient()["homefit_test"], Fernet.generate_key())


def test_store_challenge_flow(store):
    a, b, c = (store.register(n, PW) for n in ("alpha", "beta", "gamma"))
    store.record_repo(a).append(record())
    assert store.game(a, TODAY, PARTS)["coins"] == 10                          # 루틴 마무리만
    assert store.check_habit(a, TODAY, "diet") and store.check_habit(a, TODAY, "run") and store.check_habit(a, TODAY, "run")
    assert not store.check_habit(a, TODAY, "move")
    assert store.game(a, TODAY, PARTS)["coins"] == 35                          # + 식단 10 + 러닝 15(한 번만)
    assert store.create_challenge(b, "pushup", 10, 60, TODAY, PARTS) == (None, "코인이 부족해요.")

    code, err = store.create_challenge(a, "pushup", 30, 60, TODAY, PARTS)
    assert err is None and store.game(a, TODAY, PARTS)["coins"] == 5           # 건 코인은 묶인다
    assert store.buy(a, "mint_band", TODAY, PARTS) is not None                 # 묶인 코인으로는 못 산다
    assert store.join_challenge(code, a, TODAY, PARTS)                         # 내 내기엔 참가 못 함
    assert store.join_challenge(code, b, TODAY, PARTS) == "코인이 부족해요."
    store.record_repo(b).append(record()); store.check_habit(b, TODAY, "diet"); store.check_habit(b, TODAY, "run")
    assert store.join_challenge(code, b, TODAY, PARTS) is None
    assert store.join_challenge(code, c, TODAY, PARTS)                         # 자리가 찼다

    assert store.submit_challenge(code, c, result()) == "이 내기의 참가자가 아니에요."
    assert store.submit_challenge(code, a, result(good=11)) is None
    assert store.submit_challenge(code, a, result(good=12))                    # 한 번만
    assert store.submit_challenge(code, b, result(good=7)) is None

    ch = store.challenge(code)
    assert ch["creator_name"] == "alpha" and ch["opponent_name"] == "beta"
    assert ch["creator_result"]["good_reps"] == 11
    assert store.game(a, TODAY, PARTS)["coins"] == 65
    assert store.game(b, TODAY, PARTS)["coins"] == 5
    assert [x["code"] for x in store.challenges(b)] == [code]
    assert store.export(a)["challenges"][0]["code"] == code


def test_store_admin_and_rate_limit(store):
    a = store.register("alpha", PW)
    assert store.account(a)["admin"] == 0
    assert store.set_admin("ALPHA", True) and store.account(a)["admin"] == 1
    assert not store.set_admin("nobody", True)
    assert all(store.hit_limit("ip:1:signup", 3, 3600) for _ in range(3))
    assert not store.hit_limit("ip:1:signup", 3, 3600)
    assert store.hit_limit("ip:2:signup", 3, 3600)


def test_mongo_store_rejects_other_key():
    db = mongomock.MongoClient()["homefit_test"]
    MongoAccountStore(db, Fernet.generate_key())
    with pytest.raises(RuntimeError):
        MongoAccountStore(db, Fernet.generate_key())


def test_mongo_encrypts_profile():
    db = mongomock.MongoClient()["homefit_test"]
    s = MongoAccountStore(db, Fernet.generate_key())
    a = s.register("alpha", PW)
    s.user_repo(a).save({"height_cm": 177.123})
    raw = db.profiles.find_one({"_id": a})
    assert b"177.123" not in bytes(raw["payload"]) and s.user_repo(a).get()["height_cm"] == 177.123
    assert PW not in db.accounts.find_one({"_id": a})["password"]


# ---------- 설정과 앱 조립 ----------

def make(tmp_path, **extra):
    data_dir = tmp_path / "data"
    data_dir.mkdir(exist_ok=True)
    shutil.copy(DATA / "exercises.json", data_dir / "exercises.json")
    return create_app({"DATA_DIR": data_dir, "VIDEO_DIR": tmp_path / "videos", "TESTING": True, **extra})


def test_env_settings(monkeypatch):
    for k in ("APP_ENV", "ADMIN_USERNAMES", "ALLOW_VIDEO_UPLOAD", "SECRET_KEY", "TRUST_PROXY"):
        monkeypatch.delenv(k, raising=False)
    local = config.env_settings()
    assert not local["PRODUCTION"] and local["LOCAL_ADMIN_SIGNUP"] and local["TRUST_PROXY"] == 0
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ADMIN_USERNAMES", " Gochan , sunmin ")
    monkeypatch.setenv("ALLOW_VIDEO_UPLOAD", "yes")
    prod = config.env_settings()
    assert prod["PRODUCTION"] and not prod["LOCAL_ADMIN_SIGNUP"] and prod["REQUIRE_CONSENT"]
    assert prod["SESSION_COOKIE_SECURE"] and prod["TRUST_PROXY"] == 1
    assert prod["ADMIN_USERNAMES"] == ["gochan", "sunmin"] and prod["ALLOW_VIDEO_UPLOAD"]


def test_production_needs_secrets(tmp_path):
    with pytest.raises(SystemExit):
        make(tmp_path, PRODUCTION=True)                                        # SECRET_KEY 없음
    with pytest.raises(SystemExit):
        make(tmp_path, PRODUCTION=True, SECRET_KEY="s" * 40)                   # DATA_KEY 없음
    with pytest.raises(SystemExit):
        make(tmp_path, MONGO_CLIENT=mongomock.MongoClient())                   # Mongo인데 DATA_KEY 없음
    app = make(tmp_path, PRODUCTION=True, SECRET_KEY="s" * 40, DATA_KEY=Fernet.generate_key().decode(),
               MONGO_CLIENT=mongomock.MongoClient())
    assert isinstance(app.extensions["homefit_accounts"], MongoAccountStore)
    assert not (tmp_path / "data" / "account_data.key").exists()


def test_env_file_does_not_override(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("# 주석\nHOMEFIT_T1='from-file'\nHOMEFIT_T2=from-file\n", encoding="utf-8")
    monkeypatch.setenv("HOMEFIT_T2", "already")
    monkeypatch.delenv("HOMEFIT_T1", raising=False)
    config.load_env_file(env)
    import os
    assert os.environ["HOMEFIT_T1"] == "from-file" and os.environ["HOMEFIT_T2"] == "already"


# ---------- 웹: 보안 헤더, PWA, 가입 ----------

def test_security_headers_health_and_pwa(tmp_path):
    c = make(tmp_path).test_client()
    r = c.get("/healthz")
    assert r.status_code == 200 and r.json == {"ok": True}
    csp = r.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in csp and "https://cdn.jsdelivr.net" in csp and "'unsafe-eval'" not in csp
    assert "camera=(self)" in r.headers["Permissions-Policy"]
    page = c.get("/login").get_data(as_text=True)
    assert "<script>" not in page and "onsubmit" not in page                    # 인라인 스크립트 없음(CSP)
    m = c.get("/manifest.webmanifest")
    assert m.status_code == 200 and m.json["display"] == "standalone"
    for icon in m.json["icons"]:
        assert c.get(icon["src"]).status_code == 200
    for path in ("/static/js/page.js", "/static/js/pose/app.js", "/static/js/pose/counter.js"):
        assert c.get(path).mimetype == "text/javascript"                       # 윈도우에서도(nosniff)
    sw = c.get("/sw.js")
    assert sw.status_code == 200 and sw.headers["Service-Worker-Allowed"] == "/"


def test_signup_consent_rate_limit_and_admin_list(tmp_path):
    app = make(tmp_path, REQUIRE_CONSENT=True, ADMIN_USERNAMES=["boss"], LOCAL_ADMIN_SIGNUP=False)
    c = app.test_client()
    token(c, "/signup")
    assert "개인정보 처리방침" in c.get("/signup").get_data(as_text=True)
    assert c.get("/privacy").status_code == 200
    r = post(c, "/signup", {"username": "alpha", "password": PW, "confirm": PW})
    assert r.status_code != 302                                                # 동의 안 하면 가입 안 됨
    assert post(c, "/signup", {"username": "boss", "password": PW, "confirm": PW, "consent": "yes"}).status_code == 302
    s = app.extensions["homefit_accounts"]
    assert s.account(s.authenticate("boss", PW))["admin"] == 1

    for i in range(5):
        d = app.test_client(); token(d, "/signup")
        post(d, "/signup", {"username": f"user{i}", "password": PW, "confirm": PW, "consent": "yes"})
    d = app.test_client(); token(d, "/signup")
    r = post(d, "/signup", {"username": "late", "password": PW, "confirm": PW, "consent": "yes"})
    assert r.status_code == 429 and s.authenticate("late", PW) is None


def test_upload_blocked_when_disabled(tmp_path):
    app = make(tmp_path, ALLOW_VIDEO_UPLOAD=False)
    c = app.test_client(); signup(c, "alpha")                                  # 로컬 첫 가입자는 관리자
    r = post(c, "/admin/videos", {"exercise_id": "pushup"})
    assert r.status_code == 302
    assert "업로드가 꺼져" in c.get("/admin/videos").get_data(as_text=True)


# ---------- 웹: 자세 분석과 내기 ----------

def form(ex="pushup", code="", **kw):
    return {"exercise": ex, "challenge": code, **{k: str(v) for k, v in result(**kw).items()}}


def test_pose_practice(tmp_path):
    c = make(tmp_path).test_client()
    assert c.get("/pose").status_code == 302                                   # 로그인 필요
    signup(c, "alpha"); profile(c)
    page = c.get("/pose?exercise=squat").get_data(as_text=True)
    assert 'id="pose-root"' in page and 'data-exercise="squat"' in page and "js/pose/app.js" in page
    r = post(c, "/pose/result", form())
    assert r.status_code == 200 and "분석 결과" in r.get_data(as_text=True)
    assert post(c, "/pose/result", form(good=50, reps=50, duration=10)).status_code == 302
    assert "challenges" not in c.get("/account/export").json or not c.get("/account/export").json["challenges"]


def test_catalog_3d_demo_slot(tmp_path):
    """영상이 없거나 도식 영상뿐이면 3D 동작 그림 자리를 만들고, 진짜 시범 영상이 있으면 영상을 그대로 둔다."""
    app = make(tmp_path)
    c = app.test_client(); signup(c, "alpha"); profile(c)
    page = c.get("/exercises/push_up").get_data(as_text=True)                   # 도감 상세 화면
    assert 'data-demo="push_up"' in page and "js/demo/mount.js" in page
    (tmp_path / "videos" / "push_up.mp4").write_bytes(b"real video")
    assert 'data-demo="push_up"' not in c.get("/exercises/push_up").get_data(as_text=True)
    assert 'data-demo="bodyweight_squat"' in c.get("/exercises/bodyweight_squat").get_data(as_text=True)


def test_challenge_web_flow(tmp_path):
    app = make(tmp_path)
    s = app.extensions["homefit_accounts"]
    a, b, x = app.test_client(), app.test_client(), app.test_client()
    signup(a, "alpha"); profile(a); signup(b, "beta"); profile(b); signup(x, "gamma"); profile(x)
    ua, ub = s.authenticate("alpha", PW), s.authenticate("beta", PW)
    with app.app_context():
        from homefit.clock import today
        day, parts = today(), {e.id: e.part for e in app.extensions["homefit"].exercises.all}
    done = dict(id="r1", date=day.isoformat(), completed=True, minutes=10,
                items=[{"id": e, "sets_done": 3} for e in list(parts)[:4]])
    for uid in (ua, ub):
        s.record_repo(uid).append(done); s.check_habit(uid, day, "diet"); s.check_habit(uid, day, "run")
    coins = s.game(ua, day, parts)["coins"]
    assert coins >= 20 and f"{coins} C" in a.get("/challenges").get_data(as_text=True)
    r = post(a, "/challenges", {"exercise": "pushup", "stake": "20", "time_limit": "60"})
    assert r.status_code == 302 and "/pose?challenge=" in r.headers["Location"]
    code = r.headers["Location"].split("challenge=")[1]
    assert post(a, "/challenges", {"exercise": "pushup", "stake": "999", "time_limit": "60"}).status_code == 302
    assert len(s.challenges(s.authenticate("alpha", PW))) == 1                 # 없는 판돈은 거절

    assert 'data-lock-exercise="1"' in a.get(f"/pose?challenge={code}").get_data(as_text=True)
    post(a, "/pose/result", form("squat", code))                                # 다른 운동 결과는 거절
    assert s.challenge(code)["creator_result"] is None
    post(a, "/pose/result", form("pushup", code, good=11))
    assert s.challenge(code)["creator_result"]["good_reps"] == 11
    assert a.get(f"/pose?challenge={code}").status_code == 302                 # 두 번은 못 함

    detail = b.get(f"/c/{code}").get_data(as_text=True)
    assert "참가하기" in detail and ">11<" not in detail                       # 끝나기 전엔 상대 개수 비공개
    assert x.get(f"/pose?challenge={code}").status_code == 404
    assert post(b, f"/c/{code}/join").headers["Location"].endswith(f"/pose?challenge={code}")
    assert post(x, f"/c/{code}/join").status_code == 302 and s.challenge(code)["opponent_name"] == "beta"
    post(b, "/pose/result", form("pushup", code, good=8))

    assert "이겼어요" in a.get(f"/c/{code}").get_data(as_text=True)
    assert "졌어요" in b.get(f"/c/{code}").get_data(as_text=True)
    assert s.game(ua, day, parts)["coins"] == coins + 20
    assert s.game(ub, day, parts)["coins"] == coins - 20
    assert f"{coins + 20} C" in a.get("/challenges").get_data(as_text=True)
    assert b.get("/c/nope").status_code == 404


def test_home_links_to_pose(tmp_path):
    c = make(tmp_path).test_client(); signup(c, "alpha"); profile(c)
    page = c.get("/").get_data(as_text=True)
    assert "/pose" in page and "/challenges" in page
