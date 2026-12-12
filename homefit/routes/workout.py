"""S4 운동 진행·휴식, S5 완료 (D-1~D-5, E-1, E-4, H-1~H-3)

진행 상태는 session["workout"]에 둔다. 모든 POST는 처리 후 리다이렉트한다(새로고침 중복 방지).
기록은 마지막 세트를 끝낸 POST(또는 그만하기)에서 한 번만 저장한다.
"""
import uuid

from ..clock import now, today
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from .. import context as ctx
from ..logic.adjust import next_multiplier
from ..logic.boss import camera_bonus_ids, raid_state
from ..logic.live_raid import preview as raid_preview, validate_set, step_key, virtual_record
from ..logic.calorie import kcal_for_items
from ..logic.recommend import performed_minutes
from ..logic.streak import BEAR_TEXT, bear_level, gap_days, streak_days
from .routine import PART_OPTIONS, current_routine, read_options
from ..logic.motivation import motivation
from ..logic import league as league_rules
from . import league

bp = Blueprint("workout", __name__)

FEEDBACK = ("쉬웠어요", "적당해요", "힘들었어요")


def _state():
    return session.get("workout")


def _raid_preview(state):
    return raid_preview(ctx.records().all(),state,ctx.users().get() or {},today(),
                        ctx.part_map())


def _save(state: dict, completed: bool) -> None:
    """기록 저장 → 난이도 배율 조정 → 세션 정리."""
    user = ctx.users().get()
    if state.get('raid_practice'):
        day=today()
        result=raid_state([virtual_record(state,user,day)],day,ctx.part_map())
        session['raid_practice_result']={'raid':result,'sets':sum(state['done'])}
        session.pop('workout',None)
        return
    items = [
        {**it, "sets_planned": it["sets"], "sets_done": state["done"][k], "skipped": k in state["skipped"]}
        for k, it in enumerate(state["items"])
    ]
    for it in items:
        it.pop("sets")
    rid = state.get('workout_id')
    if rid and ctx.records().get(rid):
        session.pop('workout', None)
        session['last_record_id'] = rid
        return
    record = ctx.records().append({
        **({'id':rid} if rid else {}),
        "date": today().isoformat(),
        "started_at": state["started_at"],
        "completed": completed,
        "level": state.get("level", user["level"]),
        "part": state["part"],
        "multiplier": state["multiplier"],
        "items": items,
        "minutes": performed_minutes(items),
        "calories": round(kcal_for_items(items, ctx.exercises().by_id, user["weight_kg"])),
        "feedback": None,
        "boss_eligible": True,
        "boss_live": bool(state.get("raid")),
        "boss_camera_ids": camera_bonus_ids(user, items, today()) if completed or state.get("raid") else [],
        "personalized": state.get("personalized", False),
    })
    # 짧은/제외 루틴은 일반 루틴의 난이도 증가 근거에서 제외한다.
    eligible = [r for r in ctx.records().all() if not r.get("personalized")]
    new_mult, reason = next_multiplier(eligible, user.get("rep_multiplier", 1.0)) if not state.get("personalized") else (user.get("rep_multiplier", 1.0), None)
    if reason:
        ctx.users().save({**user, "rep_multiplier": new_mult, "adjust_reason": reason})
    session.pop("workout", None)
    session["last_record_id"] = record["id"]
    league.award(f"workout:{record['id']}", league_rules.workout_xp(record))   # 주간 리그 XP


def _advance(state: dict) -> str:
    """다음 운동으로 넘어간다. 루틴이 끝났으면 저장하고 완료 화면 주소를 돌려준다."""
    state["i"] += 1
    state["set"] = 1
    if state["i"] >= len(state["items"]):
        if not any(state["done"]):          # 전부 건너뛰었으면 기록하지 않는다
            session.pop("workout", None)
            return url_for("boss.page" if state.get("raid") else "home.index")
        _save(state, completed=True)        # 건너뛴 운동이 있어도 끝까지 왔으면 완료(skipped에 남김)
        return url_for("boss.result" if state.get("raid") else "workout.complete")
    session["workout"] = state
    return url_for("workout.rest")


@bp.post("/workout/start")
def start():
    user = ctx.users().get()
    if user is None:
        return redirect(url_for("setup.edit"))
    raid = request.form.get('raid') == '1'
    practice=False
    if (_state() or {}).get('raid'):
        return redirect(url_for('workout.show'))
    if raid:
        if _state():
            flash('진행 중인 운동을 먼저 마무리해 주세요.','error')
            return redirect(url_for('workout.show'))
        current = raid_state(ctx.records().all(),today(),ctx.part_map())
        practice=bool(current['defeated'])
    part = request.form.get("part", "전신")
    part = part if part in PART_OPTIONS else "전신"
    opt = read_options(request.form)
    routine = current_routine(user, part, **opt)
    if not routine.items:
        return redirect(url_for("routine.show", part=part, **opt))
    session.pop('raid_practice_result',None)
    session["workout"] = {
        "items": [it.to_session() for it in routine.items],
        "workout_id": uuid.uuid4().hex,
        "raid": raid,
        "raid_practice": practice,
        "i": 0, "set": 1, "done": [0] * len(routine.items), "skipped": [],
        "part": routine.part, "level": routine.level, "multiplier": routine.multiplier, "personalized": bool(opt["minutes"] or opt["excluded"] or opt["effort"] != "보통" or opt.get("mode") != "기본" or user.get("favorites") or user.get("avoided") or user.get('coach_v3', {}).get('enabled') or user.get('camera_coach', {}).get('enabled') or user.get('camera_coach', {}).get('assessment', {}).get('applied')),
        "started_at": now().isoformat(timespec="seconds"),
        "rest_sec": 0,
    }
    return redirect(url_for("workout.show"))


@bp.get("/workout")
def show():
    state = _state()
    if not state:
        return redirect(url_for("routine.show"))
    item = state["items"][state["i"]]
    ex = ctx.exercises().by_id[item["id"]]
    if state.get('raid'):
        battle=_raid_preview(state)
        return render_template('boss_battle.html',state=state,item=item,ex=ex,battle=battle,
                               camera=bool(battle['pose']) and request.args.get('manual')!='1',
                               video=ctx.video_url(ex.id),sample_video=ctx.video_is_sample(ex.id))
    return render_template("workout.html", state=state, item=item, ex=ex, video=ctx.video_url(ex.id), sample_video=ctx.video_is_sample(ex.id))


@bp.post("/workout/set-done")
def set_done():
    state = _state()
    if not state:
        return redirect(url_for("routine.show"))
    i = state["i"]
    item = state["items"][i]
    if state.get('raid'):
        error=validate_set(state,request.form)
        if error:
            flash(error,'error')
            return redirect(url_for('workout.show'))
    state["done"][i] = min(item["sets"], state["done"][i] + 1)
    if state.get('raid'):
        reached=_raid_preview(state)['raid']
        if reached['defeated']:
            finished=i==len(state['items'])-1 and state['done'][i]>=item['sets']
            _save(state,completed=finished)
            return redirect(url_for('boss.result'))
    state["rest_sec"] = item["rest_sec"]
    if state["done"][i] < item["sets"]:
        state["set"] += 1
        session["workout"] = state
        return redirect(url_for("workout.rest"))
    return redirect(_advance(state))


@bp.post("/workout/skip")
def skip():
    state = _state()
    if not state:
        return redirect(url_for("routine.show"))
    if state.get('raid') and request.form.get('raid_step')!=step_key(state):
        return redirect(url_for('workout.show'))
    state["skipped"].append(state["i"])
    state["rest_sec"] = 0
    return redirect(_advance(state))


@bp.post("/workout/stop")
def stop():
    state = _state()
    if state and state.get('raid'):
        if request.form.get('raid_step')!=step_key(state):
            return redirect(url_for('workout.show'))
        if any(state['done']):
            _save(state,completed=False)
            return redirect(url_for('boss.result'))
        session.pop('workout',None)
        return redirect(url_for('boss.page'))
    if state and any(state["done"]):
        _save(state, completed=False)
        session.pop("last_record_id", None)
    session.pop("workout", None)
    return redirect(url_for("home.index"))


@bp.get("/rest")
def rest():
    state = _state()
    if not state:
        return redirect(url_for("routine.show"))
    if not state.get("rest_sec"):
        return redirect(url_for("workout.show"))
    item = state["items"][state["i"]]
    if state.get('raid'):
        return render_template('boss_rest.html',state=state,item=item,ex=ctx.exercises().by_id[item['id']],
                               battle=_raid_preview(state),rest_sec=state['rest_sec'])
    return render_template("rest.html", state=state, item=item, ex=ctx.exercises().by_id[item["id"]],
                           rest_sec=state["rest_sec"])


@bp.get("/complete")
def complete():
    record = ctx.records().get(session.get("last_record_id", ""))
    if record is None:
        return redirect(url_for("home.index"))
    by_id = ctx.exercises().by_id
    done_items = [it for it in record["items"] if it["sets_done"] > 0]
    parts = {}
    for it in done_items:
        part = by_id[it["id"]].part if it["id"] in by_id else "기타"
        parts[part] = parts.get(part, 0) + 1
    # 동기부여: 이번 운동 전 핏이 단계(쉰 날짜 기준) → 운동으로 0단계로 회복한 모습을 보여 준다
    others = [r for r in ctx.records().all() if r.get("id") != record.get("id")]
    revived = bear_level(gap_days(others, today(), ctx.shields())) if others else 0
    return render_template("complete.html", record=record, parts=parts, count=len(done_items),
                           revived=revived, revived_title=BEAR_TEXT[revived][1],
                           streak=streak_days(ctx.records().all(), today(), ctx.shields()), feedback=FEEDBACK,
                           coach_names={eid:ex.name for eid,ex in by_id.items()},
                           coach=motivation(ctx.records().all(), today(), (ctx.users().get() or {}).get("weekly_goal", 3)))


@bp.post("/complete/item-feedback")
def item_feedback():
    rid = session.get("last_record_id", "")
    record = ctx.records().get(rid)
    if record and record.get('completed'):
        items = []
        for item in record['items']:
            item = dict(item)
            if item.get('sets_done',0)>0 and not item.get('skipped'):
                value = request.form.get('effort_'+item['id'])
                if value in FEEDBACK:
                    item['effort'] = value
                elif value == '':
                    item.pop('effort', None)
            items.append(item)
        ctx.records().update(rid, items=items)
    return redirect(url_for('workout.complete'))


@bp.post("/complete/feedback")
def feedback():
    rid = session.get("last_record_id")
    value = request.form.get("feedback")
    if rid and value in FEEDBACK:
        ctx.records().update(rid, feedback=value)
    return redirect(url_for("workout.complete"))
