"""실시간 랜덤 대결과 랭킹.  담당 제안: 고의찬(영상·타이머 담당)

- 규칙(단계, 승패, Elo, 값 검사)은 homefit/logic/battle.py의 순수 함수에 있다.
- 실시간 연결은 WebSocket 대신 1초 간격 짧은 요청(폴링)으로 한다. 추가 서버나 라이브러리 없이
  `uv run app.py`, Render(gunicorn), PythonAnywhere에서 모두 그대로 돈다. 상태는 DB에 있어서 작업자가 여러 개여도 된다.
- 영상은 서버로 보내지 않는다. 각자 기기에서 센 개수(숫자)만 오간다.
- 코인은 걸지 않는다. 대결 결과는 그 종목의 랭킹 점수에만 반영된다.
- 랭킹은 종목별 점수와 종합 점수(logic.battle.overall_score) 두 가지다. /ranking?exercise=pushup 처럼 고른다.
"""
from __future__ import annotations

import time

from flask import Blueprint, abort, g, jsonify, render_template, request, url_for

from ..logic import battle as rules
from .account import store

bp = Blueprint("battle", __name__)


def _my_ratings(s, me: int) -> list[dict]:
    """종목마다 내 점수·순위·전적과 종합 점수에 들어가는지(배치 판 PLACEMENT_GAMES판)."""
    out = []
    for key, label in rules.EXERCISES.items():
        r = s.rating(me, key)
        counted = rules.counted(r)
        out.append(dict(r, key=key, label=label, weight=rules.WEIGHTS[key], counted=counted,
                        grade=rules.grade(r["rating"], counted)))
    return out


def _summary(m: dict, me: int, now: float) -> dict:
    """목록·결과 화면용: 내 관점의 승패와 랭킹 점수 변화."""
    side = rules.side_of(m, me)
    other = "opponent" if side == "creator" else "creator"
    res = rules.outcome(m, now)
    result = ("win" if res["winner"] == me else "lose" if res["winner"] else
              "cancelled" if res["state"] == "cancelled" or not (rules.effective(m, side) or rules.effective(m, other))
              else "draw")
    return dict(id=m["id"], label=rules.EXERCISES.get(m["exercise"], m["exercise"]),
                state=res["state"], result=result if res["state"] in ("done", "cancelled") else None,
                rating=m.get(f"{side}_delta"),
                other_name=rules.public_name(m.get(f"{other}_name")))


@bp.get("/battle")
def lobby():
    me = g.account["id"]
    now = time.time()
    s = store()
    mine = s.battles(me)
    for m in mine[:3]:                     # 정산이 안 된 지난 대결이 있으면 여기서 마무리
        if not m["settled"] and rules.phase(m, now) in ("done", "cancelled"):
            s.battle_settle(m["id"], now)
    mine = s.battles(me)
    current = rules.active(mine, now)
    by_exercise = _my_ratings(s, me)
    overall = s.rating(me)
    # 종합 등급: 배치 판을 마친 종목이 하나라도 있어야 매긴다(종합 점수도 그 종목들로만 계산된다)
    overall["grade"] = rules.grade(overall["rating"], any(r["counted"] for r in by_exercise))
    return render_template("battle_lobby.html", overall=overall, by_exercise=by_exercise,
                           placement=rules.PLACEMENT_GAMES,
                           exercises=rules.EXERCISES, time_limit=rules.TIME_LIMIT,
                           current=current, history=[_summary(m, me, now) for m in mine[:10]])


@bp.post("/battle/queue")
def queue():
    """줄 서기. 대기 중에는 화면이 1.5초마다 다시 부른다."""
    exercise = request.form.get("exercise", "")
    if exercise not in rules.EXERCISES:
        return jsonify(status="error", message="운동을 다시 골라 주세요."), 400
    bid, error = store().battle_queue(g.account["id"], exercise)
    if error:
        return jsonify(status="error", message=error)
    if bid:
        return jsonify(status="matched", url=url_for("battle.room", bid=bid))
    return jsonify(status="waiting")


@bp.post("/battle/leave")
def leave():
    store().battle_leave(g.account["id"])
    return jsonify(status="left")


def _mine(bid: str) -> tuple[dict, str]:
    m = store().battle(bid)
    side = rules.side_of(m, g.account["id"])
    if side is None:
        abort(404)
    return m, side


@bp.get("/battle/<bid>")
def room(bid):
    m, side = _mine(bid)
    other = "opponent" if side == "creator" else "creator"
    ex, s = m["exercise"], store()
    return render_template("battle.html", m=m, exercise=ex, label=rules.EXERCISES[ex],
                           other_name=rules.public_name(m.get(f"{other}_name")),
                           other_rating=s.rating(m[other], ex)["rating"], my_rating=s.rating(g.account["id"], ex)["rating"])


def _side_view(m: dict, side: str) -> dict:
    live = rules.effective(m, side) or {}
    final = m.get(f"{side}_result") or {}
    return {"reps": live.get("reps", 0), "good_reps": live.get("good_reps", 0), "ready": m.get(f"{side}_ready") is not None,
            "final": bool(final), "avg_rep_sec": final.get("avg_rep_sec"), "tempo_sd": final.get("tempo_sd"),
            "form_score": final.get("form_score")}


@bp.post("/battle/<bid>/sync")
def sync(bid):
    """대결 화면이 1초마다 부른다. action: ready(준비 완료) / tick(내 개수) / finish(최종 결과) / 빈 값(상태만).
    응답에는 상대 개수와 서버 기준 남은 시간이 들어 있어서 두 화면이 같은 시각에 시작·종료한다."""
    m, side = _mine(bid)
    me = g.account["id"]
    s = store()
    action, form = request.form.get("action", ""), request.form
    error = None
    if action == "ready":
        error = s.battle_ready(bid, me)
    elif action == "tick":
        error = s.battle_progress(bid, me, {"reps": form.get("reps"), "good_reps": form.get("good_reps")})
    elif action == "finish":
        keys = ("reps", "good_reps", "partial_reps", "form_score", "duration_sec", "source", "avg_rep_sec", "tempo_sd")
        error = s.battle_finish(bid, me, {k: form.get(k) for k in keys})
    now = time.time()
    m = s.battle(bid)
    state = rules.phase(m, now)
    if state in ("done", "cancelled") and not m["settled"]:
        s.battle_settle(bid, now)
        m = s.battle(bid)
    other = "opponent" if side == "creator" else "creator"
    body = {"phase": state, "error": error, "time_limit": m["time_limit"],
            "start_in": None if m["start_at"] is None else round(m["start_at"] - now, 3),
            "ready_left": max(0, round(m["created"] + rules.READY_SECONDS - now)),
            "me": _side_view(m, side), "other": _side_view(m, other)}
    if state in ("done", "cancelled"):
        body["result"] = _summary(m, me, now)
    return jsonify(body)


@bp.get("/ranking")
def ranking():
    """종합(기본) 또는 ?exercise=pushup|squat 종목별 상위 50명. 이름은 가리고 내 줄은 표시한다."""
    me = g.account["id"]
    s = store()
    view = request.args.get("exercise") or None
    if view not in rules.EXERCISES:
        view = None
    rows = [dict(r, name=rules.public_name(r["username"]), me=r["owner"] == me) for r in s.leaderboard(50, view)]
    return render_template("ranking.html", rows=rows, mine=s.rating(me, view), view=view,
                           exercises=rules.EXERCISES, by_exercise=_my_ratings(s, me),
                           placement=rules.PLACEMENT_GAMES)
