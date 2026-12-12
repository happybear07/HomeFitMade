"""정보 입력 화면용 읽기 전용 기본 추천 범위."""
from ..models import LEVELS, LEVEL_RANK
from .body import OBESE_BMI
from .recommend import build_routine, dose_for


def preview_groups(exercises):
    """실제 기본 엔진과 같은 두 BMI 구간 및 모든 사용자 난이도.
    개인 기록, 카메라 평가, 선호도 및 운동 배율은 적용하지 않는다.
    """
    by_id = {e.id: e for e in exercises}
    result = []
    for key, value in (("normal", OBESE_BMI - 1), ("high", OBESE_BMI)):
        chosen = {lv: {it.id: it for it in build_routine(lv, value, exercises).items}
                  for lv in LEVELS}
        rows = []
        for e in exercises:
            cells = []
            for lv in LEVELS:
                if e.id in chosen[lv]:
                    state, item = "selected", chosen[lv][e.id]
                elif LEVEL_RANK[e.level] > LEVEL_RANK[lv]:
                    state, item = "excluded", None
                elif value >= OBESE_BMI and e.is_high_load and e.alternative in by_id:
                    cells.append(dict(state="replace", label=by_id[e.alternative].name, dose=None))
                    continue
                else:
                    state, item = "candidate", dose_for(e, lv, 1.0)
                cells.append(dict(state=state, label={"selected": "기본 루틴", "candidate": "후보", "excluded": "난이도 제외"}[state],
                                  dose=f"{item.reps}{item.unit} × {item.sets}세트 · 휴식 {item.rest_sec}초" if item else None))
            rows.append(dict(id=e.id, name=e.name, part=e.part, level=e.level,
                             joint_load=e.joint_load, cells=cells))
        result.append(dict(key=key, rows=rows, counts=[len(chosen[lv]) for lv in LEVELS]))
    return result
