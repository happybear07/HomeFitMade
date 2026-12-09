"""자세 분석 카운터와 푸시업·스쿼트 내기.  담당 제안: 고의찬(영상·타이머 담당)

- 영상 분석은 사용자 브라우저 안에서만 한다(static/js/pose/). 서버는 영상을 받지 않고 개수·점수 숫자만 받는다.
- 내기 규칙(승패, 코인 정산, 결과 검증)은 homefit/logic/challenge.py의 순수 함수에 있다.
"""
from __future__ import annotations

import time

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .. import context as ctx
from ..clock import today
from ..logic import challenge as rules
from .account import store
from . import league
from ..logic import league as league_rules

bp = Blueprint("pose", __name__)


def _parts():
    return {e.id: e.part for e in ctx.exercises().all}


def _view(ch: dict) -> dict:
    """화면에 보여 줄 모양: 내 역할, 상태, 내 코인 변화, 내 결과·상대 결과."""
    me = g.account["id"]
    now = time.time()
    res = rules.outcome(ch, now)
    mine_key = "creator_result" if rules.role(ch, me) == "creator" else "opponent_result"
    other_key = "opponent_result" if mine_key == "creator_result" else "creator_result"
    other_name = ch.get("opponent_name") if mine_key == "creator_result" else ch.get("creator_name")
    return dict(ch, role=rules.role(ch, me), state=res["state"], winner=res["winner"],
                delta=rules.coin_delta(ch, me, now), mine=ch.get(mine_key), other=ch.get(other_key),
                other_name=other_name or ("상대를 기다리는 중" if ch.get("opponent") is None else "탈퇴한 사용자"),
                label=rules.EXERCISES.get(ch["exercise"], ch["exercise"]),
                hours_left=max(0, int((ch["expires"] - now) // 3600)))


def _tempo(form) -> dict:
    """연습 결과 화면에 보여 줄 평균 템포(초/회)와 리듬 흔들림(표준편차). 없거나 이상하면 None."""
    out = {}
    for key, name in (("avg", "avg_rep_sec"), ("sd", "tempo_sd")):
        try:
            value = float(form.get(name) or "")
            out[key] = value if 0 <= value <= 3600 else None
        except ValueError:
            out[key] = None
    return out


@bp.get("/pose")
def page():
    code = request.args.get("challenge")
    ch = None
    if code:
        ch = store().challenge(code)
        if not ch or rules.role(ch, g.account["id"]) is None:
            abort(404)
        mine = ch["creator_result"] if rules.role(ch, g.account["id"]) == "creator" else ch["opponent_result"]
        if mine or ch["expires"] <= time.time():
            flash("이 내기는 이미 도전했거나 기한이 지났어요.", "error")
            return redirect(url_for("pose.detail", code=code))
    exercise = ch["exercise"] if ch else request.args.get("exercise", "pushup")
    if exercise not in rules.EXERCISES:
        exercise = "pushup"
    return render_template("pose.html", ch=ch, exercise=exercise, exercises=rules.EXERCISES,
                           time_limit=ch["time_limit"] if ch else 0)


@bp.post("/pose/result")
def result():
    form = request.form
    data = {k: form.get(k) for k in ("reps", "good_reps", "partial_reps", "form_score", "duration_sec", "source")}
    code = form.get("challenge") or ""
    if not code:
        # 연습 모드: 저장하지 않고 결과만 보여 준다
        error = rules.plausible(data, 3600, form.get("exercise"))
        if error:
            flash(error, "error")
            return redirect(url_for("pose.page"))
        # 주간 리그 XP: 정자세 개수, 하루 최대 PRACTICE_DAILY_CAP (같은 날 여러 번 해도 합쳐서 상한)
        gained = league.award(f"practice:{today().isoformat()}", int(float(data["good_reps"] or 0)),
                              cap=league_rules.PRACTICE_DAILY_CAP)
        return render_template("pose_result.html", result=data, tempo=_tempo(form), league_xp=gained,
                               label=rules.EXERCISES.get(form.get("exercise"), "운동"))
    ch = store().challenge(code)
    if not ch or rules.role(ch, g.account["id"]) is None:
        abort(404)
    error = rules.plausible(data, ch["time_limit"], ch["exercise"])
    if error is None and form.get("exercise") != ch["exercise"]:
        error = "내기와 다른 운동 결과예요."
    if error is None:
        clean = {k: (int(float(data[k])) if k != "source" else data[k]) for k in data}
        clean["submitted_at"] = time.time()
        error = store().submit_challenge(code, g.account["id"], clean)
    flash(error or "결과를 냈어요!", "error" if error else "ok")
    return redirect(url_for("pose.detail", code=code))


@bp.get("/challenges")
def challenges():
    mine = [_view(ch) for ch in store().challenges(g.account["id"])]
    game = store().game(g.account["id"], today(), _parts())
    return render_template("challenges.html", items=mine, coins=game["coins"], exercises=rules.EXERCISES,
                           stakes=rules.STAKES, limits=rules.TIME_LIMITS)


@bp.post("/challenges")
def create():
    exercise = request.form.get("exercise", "")
    try:
        stake, limit = int(request.form.get("stake", "")), int(request.form.get("time_limit", ""))
    except ValueError:
        stake, limit = -1, -1
    if exercise not in rules.EXERCISES or stake not in rules.STAKES or limit not in rules.TIME_LIMITS:
        flash("운동, 코인, 제한 시간을 다시 골라 주세요.", "error")
        return redirect(url_for("pose.challenges"))
    code, error = store().create_challenge(g.account["id"], exercise, stake, limit, today(), _parts())
    if error:
        flash(error, "error")
        return redirect(url_for("pose.challenges"))
    flash("내기를 만들었어요. 먼저 도전한 뒤 링크를 친구에게 보내세요.", "ok")
    return redirect(url_for("pose.page", challenge=code))


@bp.post("/challenges/join")
def join_by_code():
    code = (request.form.get("code") or "").strip()
    return redirect(url_for("pose.detail", code=code)) if code else redirect(url_for("pose.challenges"))


@bp.get("/c/<code>")
def detail(code):
    ch = store().challenge(code)
    if not ch:
        abort(404)
    view = _view(ch)
    can_join = view["role"] is None and ch["opponent"] is None and view["state"] == "open"
    can_play = view["role"] is not None and not view["mine"] and view["state"] in ("open", "playing")
    return render_template("challenge_detail.html", ch=view, can_join=can_join, can_play=can_play,
                           share_url=url_for("pose.detail", code=code, _external=True))


@bp.post("/c/<code>/join")
def join(code):
    error = store().join_challenge(code, g.account["id"], today(), _parts())
    if error:
        flash(error, "error")
        return redirect(url_for("pose.detail", code=code))
    return redirect(url_for("pose.page", challenge=code))
