"""S3 루틴 추천: 기존 추천 + 시간·컨디션·부위 제외 및 운동 도감."""
from ..clock import today
from flask import Blueprint, redirect, render_template, request, url_for
from .. import context as ctx
from ..logic.recommend import estimate_minutes
from ..logic.assessment import effective_level
from ..logic.personalize import EFFORTS, REGIONS, TIMES, options, personalized_routine
from ..models import PARTS
from ..logic.preferences import MODES, preference_inputs

bp = Blueprint('routine', __name__)
PART_OPTIONS = ('전신',) + PARTS


def read_options(values):
    return options(values.get('minutes', 0), values.get('effort', '보통'), values.getlist('excluded'), values.get('mode','기본'))


def recommend_for_user(user, part, **opt):
    records = ctx.records().all()
    day = today()
    level = effective_level(user, part)
    routine, reasons = personalized_routine(level, ctx.user_bmi(user), ctx.exercises().all,
                                part=part, multiplier=min(user.get('rep_multiplier', 1.0),1.0) if level != user['level'] else user.get('rep_multiplier', 1.0), **opt,
                                **preference_inputs(user,records,day),
                                coach_profile=user.get('coach_v3', {}), history=records, today=day,
                                camera_profile=user.get('camera_coach', {}))
    if user.get('camera_coach', {}).get('assessment', {}).get('applied'):
        reasons.insert(0, f'카메라 초기 평가와 운동 경험을 참고한 {part} 추천 단계: {level}')
    return routine, reasons


def current_routine(user, part, **opt):
    return recommend_for_user(user, part, **opt)[0]


@bp.get('/routine')
def show():
    user = ctx.users().get()
    if user is None:
        return redirect(url_for('setup.edit'))
    part = request.args.get('part', '전신')
    if part not in PART_OPTIONS:
        part = '전신'
    opt = read_options(request.args)
    routine, reasons = recommend_for_user(user, part, **opt)
    by_id = ctx.exercises().by_id
    return render_template('routine.html', routine=routine, part=part, parts=PART_OPTIONS, by_id=by_id,
                           minutes=estimate_minutes(routine.items), adjust_reason=user.get('adjust_reason'),
                           substitutions=[(by_id[a].name, by_id[b].name) for a,b in routine.substitutions],
                           opt=opt, reasons=reasons, regions=REGIONS, times=TIMES, efforts=EFFORTS, modes=MODES)


@bp.get('/exercises')
def catalog():
    part = request.args.get('part', '전신')
    if part not in PART_OPTIONS:
        part = '전신'
    q = request.args.get('q', '').strip()[:80]
    items = [e for e in ctx.exercises().all if (part == '전신' or e.part == part)
             and (not q or q.casefold() in (e.name+' '+e.name_en).casefold())]
    return render_template('catalog.html', items=items, part=part, parts=PART_OPTIONS, q=q, video_url=ctx.video_url, video_sample=ctx.video_is_sample, profile=ctx.users().get() or {})


@bp.post('/exercises/preference')
def preference():
    user=ctx.users().get()
    if user is None: return redirect(url_for('setup.edit'))
    exercise_id=request.form.get('exercise_id','')
    value=request.form.get('value','')
    if exercise_id in ctx.exercises().by_id and value in ('favorite','avoid','clear'):
        favorites=set(user.get('favorites',[])); avoided=set(user.get('avoided',[]))
        favorites.discard(exercise_id); avoided.discard(exercise_id)
        if value=='favorite': favorites.add(exercise_id)
        if value=='avoid': avoided.add(exercise_id)
        ctx.users().save({**user,'favorites':sorted(favorites),'avoided':sorted(avoided)})
    return redirect(url_for('routine.catalog',part=request.form.get('part','전신'),q=request.form.get('q','')[:80]))
