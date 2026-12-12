"""선택형 조건을 기존 추천 엔진에 적용한다. 의학적 안전을 보장하지 않는다."""
from dataclasses import replace
from ..models import LEVELS, LEVEL_RANK
from .recommend import build_routine, work_seconds, dose_for
from .preferences import MODES, rank_score
from .adaptive import adapt_item, focus, goal_score
from .camera_coach import dose_cap
from datetime import date

REGIONS = ('팔·어깨·손목', '다리·무릎·발목', '허리·몸통')
TIMES = (0, 5, 10, 15, 20, 30)
EFFORTS = ('보통', '가볍게')
ARM, LEG, TRUNK = REGIONS
ALL = frozenset(REGIONS)
# 부담·지지 부위를 보수적으로 분류한 팀 규칙. 새 운동은 제외 설정 시 기본 제외.
LOAD_REGIONS = {
    'wall_push_up': ALL, 'knee_push_up': ALL, 'push_up': ALL,
    'chair_dip': ALL, 'pike_push_up': ALL, 'clap_push_up': ALL,
    'prone_y_t_raise': {ARM, TRUNK}, 'bodyweight_squat': {LEG, TRUNK},
    'glute_bridge': {LEG, TRUNK}, 'reverse_lunge': {LEG, TRUNK}, 'wall_sit': {LEG, TRUNK},
    'jump_squat': ALL, 'bulgarian_split_squat': {LEG, TRUNK}, 'split_squat_jump': ALL,
    'wall_calf_raise': ALL, 'single_leg_glute_bridge': {LEG, TRUNK}, 'single_leg_rdl': ALL,
    'dead_bug': ALL, 'crunch': {LEG, TRUNK}, 'plank': ALL, 'side_plank': ALL,
    'bird_dog': ALL, 'mountain_climber': ALL, 'v_up': ALL, 'prone_arm_leg_raise': ALL,
    'lying_leg_raise': {LEG, TRUNK},
}


def options(minutes=0, effort='보통', excluded=(), mode='기본'):
    try:
        minutes = int(minutes)
    except (TypeError, ValueError):
        minutes = 0
    return dict(minutes=minutes if minutes in TIMES else 0,
                effort=effort if effort in EFFORTS else '보통',
                excluded=tuple(r for r in REGIONS if r in excluded),
                mode=mode if mode in MODES else '기본')


def item_seconds(item):
    return item.sets * (work_seconds(item.unit, item.reps) + item.rest_sec)


def personalized_routine(level, bmi, exercises, part='전신', multiplier=1.0,
                         minutes=0, effort='보통', excluded=(), mode='기본', preferred=(), avoided=(), recent=None,
                         coach_profile=None, history=(), today=None, camera_profile=None):
    opt = options(minutes, effort, excluded, mode)
    recent = recent or {}
    coach_profile = coach_profile or {}
    adaptive = bool(coach_profile.get('enabled'))
    today = today or date.today()
    excluded = set(opt['excluded'])
    light = opt['effort'] == '가볍게'
    if light:
        level = LEVELS[max(0, LEVEL_RANK[level]-2)]
    candidates = [e for e in exercises if not excluded.intersection(LOAD_REGIONS.get(e.id, ALL))
                  and e.id not in avoided
                  and not (e.is_high_load and (light or excluded))]
    if bmi >= 25 and (excluded or avoided or preferred or opt['mode'] != '기본' or adaptive):
        candidates = [e for e in candidates if not e.is_high_load]
    result = build_routine(level, bmi, candidates, part=part,
                           multiplier=min(multiplier, 1.0) if light else multiplier)
    reasons = []
    if avoided:
        reasons.append('비선호 운동을 후보에서 제외했어요.')
    if preferred or opt['mode'] == '다양하게' or adaptive:
        by_id = {e.id:e for e in candidates}
        used = set()
        items = []
        for item in result.items:
            base = by_id[item.id]
            pool = [e for e in candidates if e.part==base.part and e.id not in used
                    and LEVEL_RANK[e.level] <= LEVEL_RANK[level]
                    and not (bmi>=25 and e.is_high_load)]
            if not pool: continue
            best = max(pool, key=lambda e: (rank_score(e,level,base.id,preferred,recent,opt['mode']) + (goal_score(e,coach_profile) if adaptive else 0),e.id==base.id))
            used.add(best.id)
            items.append(dose_for(best,level,result.multiplier))
        ids = {it.id for it in items}
        result = replace(result,items=items,short=result.short or len(items)<len(result.items),
                         substitutions=[(a,b) for a,b in result.substitutions if b in ids])
        if preferred or opt['mode']=='다양하게':
            reasons.append('즐겨찾기와 최근 14일 운동 이력을 반영한 적합도 점수로 같은 부위 안에서 추천했어요.' if opt['mode']=='다양하게' else '즐겨찾기 운동에 우선 점수를 주었어요.')
    if adaptive:
        reasons.append(focus(coach_profile)[2])
        adjusted = []
        lookup = {e.id:e for e in candidates}
        for item in result.items:
            changed, why = adapt_item(item, lookup[item.id], history, today, light=light or bool(excluded) or bool(opt['minutes']))
            adjusted.append(changed)
            if why:
                reasons.append(why)
        result = replace(result, items=adjusted)
    if excluded:
        reasons.append('선택한 부위와 부담·지지 영역이 겹치는 운동을 제외했어요.')
    if light:
        reasons.append('가벼운 모드: 난이도를 낮추고 관절 부담이 높은 운동을 제외했어요.')
    if camera_profile and camera_profile.get('enabled'):
        adjusted = []
        for item in result.items:
            reps, why = dose_cap(item, camera_profile, today)
            adjusted.append(replace(item, reps=reps))
            if why: reasons.append(f'{next(e.name for e in candidates if e.id == item.id)}: {why}')
        result = replace(result, items=adjusted)
    if opt['minutes']:
        remaining = opt['minutes']*60
        chosen = []
        original = {it.id: it for it in result.items}
        for it in result.items:
            single = replace(it, sets=1)
            cost = item_seconds(single)
            if cost <= remaining:
                chosen.append(single)
                remaining -= cost
        while chosen:
            added = False
            for i,it in enumerate(chosen):
                cost = item_seconds(replace(it, sets=1))
                if it.sets < original[it.id].sets and cost <= remaining:
                    chosen[i] = replace(it, sets=it.sets+1)
                    remaining -= cost
                    added = True
            if not added:
                break
        ids = {it.id for it in chosen}
        result = replace(result, items=chosen, short=result.short or len(chosen)<len(original),
                         substitutions=[(a,b) for a,b in result.substitutions if b in ids])
        reasons.append(f"예상 운동·휴식 시간을 {opt['minutes']}분 이내로 조절했어요.")
    if not result.items:
        reasons.append('조건에 맞는 운동이 없어요. 통증이 있다면 쉬고 전문가와 상담하세요.')
    return result, reasons
