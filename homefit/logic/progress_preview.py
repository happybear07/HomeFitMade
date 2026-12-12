"""저장된 프로필의 실제 추천 결과를 읽기 전용으로 비교한다."""
from .adjust import MIN_MULT, MAX_MULT, UP, DOWN
from .recommend import dose_for


def progress_preview(user, exercises, routine=None, reasons=()):
    result = dict(min_percent=round(MIN_MULT * 100), max_percent=round(MAX_MULT * 100),
                  up_percent=round((UP - 1) * 100), down_percent=round((1 - DOWN) * 100),
                  saved=None)
    if user is None or routine is None:
        return result
    by_id = {e.id: e for e in exercises}
    rows = []
    for item in routine.items:
        ex = by_id[item.id]
        baseline = dose_for(ex, routine.level, 1.0)
        rows.append(dict(name=ex.name, unit=item.unit, base=baseline.reps,
                         actual=item.reps, sets=item.sets, rest=item.rest_sec,
                         delta=item.reps - baseline.reps))
    result['saved'] = dict(percent=round(user.get('rep_multiplier', 1.0) * 100),
                           effective_percent=round(routine.multiplier * 100),
                           reason=user.get('adjust_reason'), level=routine.level,
                           height=user['height_cm'], weight=user['weight_kg'],
                           input_level=user['level'], rows=rows, reasons=list(reasons),
                           adaptive=bool((user.get('coach_v3') or {}).get('enabled')))
    return result
