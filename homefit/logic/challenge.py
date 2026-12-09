"""푸시업·스쿼트 내기 규칙 (순수 함수).

- 두 사람이 같은 운동을 같은 제한 시간 안에 하고, '정자세 개수'(good_reps)가 많은 쪽이 이긴다.
  같으면 전체 개수, 그래도 같으면 자세 점수로 가리고, 모두 같으면 무승부.
- 거는 것은 앱 안의 코인뿐이다. 코인은 운동 기록으로만 얻고 돈으로 살 수 없으며, 현금으로 바꿀 수도 없다.
- 개수는 사용자 기기에서 영상으로 센 값이라 조작할 수 있다. 서버는 말이 안 되는 값만 거른다(plausible).
- 시각은 모두 epoch 초(float)로 받는다. 이 파일은 현재 시각을 직접 구하지 않는다.
"""
from __future__ import annotations

# 카메라로 셀 수 있는 운동. 키는 static/js/pose/counter.js의 RULES와 같아야 한다.
# 고른 이유와 판정 각도는 docs/battle-scoring.md 2~3장.
EXERCISES = {"pushup": "푸시업", "knee_pushup": "무릎 푸시업", "squat": "스쿼트",
             "bridge": "글루트 브릿지", "leg_raise": "레그 레이즈"}
# 사람이 정자세로 1회 하는 데 걸리는 최소 시간(초). 이보다 빠른 기록은 거절한다. counter.js의 minRepMs와 같다.
MIN_REP_SEC = {"pushup": 0.6, "knee_pushup": 0.5, "squat": 0.7, "bridge": 0.7, "leg_raise": 1.0}
STAKES = (0, 10, 20, 30, 50)
TIME_LIMITS = (30, 60)
EXPIRE_SECONDS = 48 * 3600
MAX_REPS_PER_SEC = 1.5      # 운동을 모를 때 쓰는 기본값(사람이 정자세로 낼 수 있는 속도보다 넉넉하게)
MAX_REPS = 300


def max_rate(exercise: str | None) -> float:
    """1초에 할 수 있는 최대 횟수."""
    return 1 / MIN_REP_SEC[exercise] if exercise in MIN_REP_SEC else MAX_REPS_PER_SEC


def plausible(result: dict, time_limit: int, exercise: str | None = None) -> str | None:
    """기기에서 보낸 결과가 말이 되는지 본다. 문제가 있으면 이유를, 없으면 None."""
    try:
        reps, good = int(result["reps"]), int(result["good_reps"])
        partial, score = int(result.get("partial_reps", 0)), int(result["form_score"])
        duration = float(result["duration_sec"])
    except (KeyError, TypeError, ValueError):
        return "결과 형식이 올바르지 않아요."
    if not (0 <= good <= reps <= MAX_REPS) or partial < 0 or not 0 <= score <= 100:
        return "개수나 자세 점수가 올바르지 않아요."
    if abs(score - (100 * good / reps if reps else 0)) > 1:    # 자세 점수 = 정자세 비율(%)
        return "자세 점수가 개수와 맞지 않아요."
    if duration <= 0 or duration > time_limit + 5:
        return f"제한 시간 {time_limit}초 안에 한 결과만 인정돼요."
    if reps > max(1.0, duration) * max_rate(exercise):
        return "너무 빨라서 인정할 수 없는 기록이에요."
    if result.get("source") not in ("camera", "file"):
        return "결과 형식이 올바르지 않아요."
    return None


def _rank(result: dict) -> tuple[int, int, int]:
    return int(result["good_reps"]), int(result["reps"]), int(result["form_score"])


def outcome(ch: dict, now: float) -> dict:
    """state: open(상대 기다림) / playing(둘 다 참가, 결과 대기) / done / expired.
    winner: 이긴 사람 id. 무승부·환불이면 None."""
    a, b = ch.get("creator_result"), ch.get("opponent_result")
    expired = now >= ch["expires"]
    if a and b:
        ra, rb = _rank(a), _rank(b)
        winner = ch["creator"] if ra > rb else ch["opponent"] if rb > ra else None
        return {"state": "done", "winner": winner}
    if not expired:
        return {"state": "open" if ch.get("opponent") is None else "playing", "winner": None}
    # 기한이 지났다: 결과를 낸 사람만 있으면 그 사람이 이기고, 아무도 없으면 환불
    if ch.get("opponent") is None:
        return {"state": "expired", "winner": None}
    winner = ch["creator"] if a and not b else ch["opponent"] if b and not a else None
    return {"state": "expired", "winner": winner}


def coin_delta(ch: dict, owner: int, now: float) -> int:
    """이 내기로 owner의 코인이 얼마나 바뀌는지. 진행 중에는 건 코인만큼 묶어 둔다(-stake)."""
    stake = int(ch["stake"])
    if owner not in (ch["creator"], ch.get("opponent")) or stake == 0:
        return 0
    res = outcome(ch, now)
    if res["state"] in ("open", "playing"):
        return -stake
    if res["winner"] is None:
        return 0
    return stake if res["winner"] == owner else -stake


def net(challenges: list[dict], owner: int, now: float) -> int:
    return sum(coin_delta(ch, owner, now) for ch in challenges)


def role(ch: dict, owner: int) -> str | None:
    if owner == ch["creator"]:
        return "creator"
    if owner == ch.get("opponent"):
        return "opponent"
    return None
