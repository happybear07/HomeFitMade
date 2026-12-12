"""S3 루틴 추천: 기존 추천 + 시간·컨디션·부위 제외 및 운동 도감."""
from ..clock import today
from flask import Blueprint, abort, redirect, render_template, request, url_for
from .. import context as ctx
from ..logic.recommend import build_routine, estimate_minutes, explain
from ..logic.adaptive import ability
from ..logic.body import bmi as calc_bmi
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
    records, day = ctx.records().all(), today()
    # 운동별 수행 능력(최근 28일 완료율·성공률·체감 난이도, logic/adaptive.ability)
    skills = {it.id: ability(records, it.id, day) for it in routine.items}
    return render_template('routine.html', routine=routine, part=part, parts=PART_OPTIONS, by_id=by_id,
                           why=explain(routine.level, ctx.user_bmi(user), routine.multiplier), skills=skills,
                           minutes=estimate_minutes(routine.items), adjust_reason=user.get('adjust_reason'),
                           substitutions=[(by_id[a].name, by_id[b].name) for a,b in routine.substitutions],
                           opt=opt, reasons=reasons, regions=REGIONS, times=TIMES, efforts=EFFORTS, modes=MODES)


# 시연용 비교: 키·몸무게·경험이 다른 세 사람의 추천 루틴을 나란히 본다(기록은 바뀌지 않음).
COMPARE_DEFAULTS = (("마른 초보", 165, 48, "초급"), ("보통 중급", 175, 70, "중급"), ("체중 많은 중급", 170, 88, "중급"))


def _num(value, default, low, high):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    return default if not low <= v <= high else v


@bp.get('/routine/compare')
def compare():
    every = ctx.exercises().all
    by_id = ctx.exercises().by_id
    people = []
    for i, (name, h, w, lv) in enumerate(COMPARE_DEFAULTS):
        h = _num(request.args.get(f'h{i}'), h, 100, 230)
        w = _num(request.args.get(f'w{i}'), w, 25, 250)
        lv = request.args.get(f'l{i}') if request.args.get(f'l{i}') in ('초급', '중급', '고급') else lv
        b = calc_bmi(h, w)
        routine = build_routine(lv, b, every)
        people.append(dict(i=i, name=name, h=h, w=w, level=lv, bmi=b, routine=routine, why=explain(lv, b),
                           minutes=estimate_minutes(routine.items),
                           subs=[(by_id[a].name, by_id[c].name) for a, c in routine.substitutions]))
    return render_template('routine_compare.html', people=people, by_id=by_id)


@bp.get('/exercises')
def catalog():
    """운동 도감: 정사각형 칸으로 모아 보기. 한 번이라도 해 본 운동은 '발견'으로 색이 채워진다."""
    part = request.args.get('part', '전신')
    if part not in PART_OPTIONS:
        part = '전신'
    q = request.args.get('q', '').strip()[:80]
    every = ctx.exercises().all
    items = [(n, e) for n, e in enumerate(every, 1) if (part == '전신' or e.part == part)
             and (not q or q.casefold() in (e.name+' '+e.name_en).casefold())]
    return render_template('catalog.html', items=items, total=len(every), seen=discovered(), part=part,
                           parts=PART_OPTIONS, q=q, profile=ctx.users().get() or {})


def discovered() -> dict:
    """운동 id → 해 본 횟수(세트를 1개 이상 한 기록 수). 도감의 '발견' 표시에 쓴다."""
    seen = {}
    for r in ctx.records().all():
        for it in r.get('items', []):
            if it.get('sets_done', 0) > 0:
                seen[it.get('id')] = seen.get(it.get('id'), 0) + 1
    return seen


@bp.get('/exercises/<exercise_id>')
def catalog_item(exercise_id):
    every = ctx.exercises().all
    no = next((n for n, e in enumerate(every, 1) if e.id == exercise_id), None)
    if no is None:
        abort(404)
    ex = every[no - 1]
    return render_template('catalog_item.html', ex=ex, no=no, total=len(every), times=discovered().get(ex.id, 0),
                           alt=ctx.exercises().by_id.get(ex.alternative or ''),
                           video_url=ctx.video_url, video_sample=ctx.video_is_sample, profile=ctx.users().get() or {})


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
    if request.form.get('back')=='item' and exercise_id in ctx.exercises().by_id:
        return redirect(url_for('routine.catalog_item',exercise_id=exercise_id))
    return redirect(url_for('routine.catalog',part=request.form.get('part','전신'),q=request.form.get('q','')[:80]))
