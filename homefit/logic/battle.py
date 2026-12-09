"""실시간 랜덤 대결 규칙 (순수 함수).  담당 제안: 고의찬(영상·타이머 담당)

흐름
1) 대기열: 같은 운동을 고른 사람끼리 먼저 온 순서대로 짝을 짓는다(모르는 사람과 랜덤).
2) 준비(ready): 둘 다 카메라 위치 확인을 통과하면 서버가 시작 시각(start_at)을 정한다.
   READY_SECONDS 안에 둘 다 준비하지 않으면 대결은 취소되고 랭킹 점수도 바뀌지 않는다.
3) 카운트다운 → 실시간(live): 각자 기기에서 MediaPipe로 세고, 1초마다 개수를 서버에 보낸다.
   서버는 상대 개수를 돌려줘서 화면에 실시간으로 보인다.
4) 끝(done): 둘 다 최종 결과를 냈거나, 끝난 뒤 GRACE_SECONDS가 지났다.
   최종 결과를 못 낸 사람은 마지막으로 보낸 실시간 개수로 판정한다(연결이 끊겨도 한 만큼은 인정).
5) 정산: 그 종목의 랭킹 점수가 Elo로 바뀐다. 코인은 걸지 않는다(대결은 랭킹 점수만 오간다).
6) 랭킹: 종목별 점수와, 종목 점수로 계산한 종합 점수(overall_score) 두 가지로 보여 준다.

- 개수는 사용자 기기에서 센 값이라 조작할 수 있다. 서버는 말이 안 되는 값만 거른다.
- 시각은 모두 epoch 초(float)로 받는다. 이 파일은 현재 시각을 직접 구하지 않는다.
"""
from __future__ import annotations

from . import challenge as base

EXERCISES = base.EXERCISES
TIME_LIMIT = 30              # 대결 시간(초). 모두 같은 시간으로 해야 대기열이 갈라지지 않는다.
QUEUE_STALE = 8              # 이 시간 동안 대기열 확인이 없으면 나간 것으로 본다
READY_SECONDS = 90           # 짝이 지어진 뒤 둘 다 준비해야 하는 시간
COUNTDOWN = 5                # 둘 다 준비되면 이만큼 뒤에 동시에 시작
GRACE_SECONDS = 15           # 끝난 뒤 최종 결과를 기다리는 시간
START_RATING = 1000
ELO_K = 32

ACTIVE = ("ready", "countdown", "live", "finishing")


def phase(m: dict, now: float) -> str:
    """ready / countdown / live / finishing / done / cancelled"""
    start = m.get("start_at")
    if start is None:
        return "ready" if now < m["created"] + READY_SECONDS else "cancelled"
    end = start + m["time_limit"]
    if now < start:
        return "countdown"
    if now < end:
        return "live"
    if m.get("creator_result") and m.get("opponent_result"):
        return "done"
    return "finishing" if now < end + GRACE_SECONDS else "done"


def effective(m: dict, side: str) -> dict | None:
    """판정에 쓸 기록: 최종 결과가 있으면 그것, 없으면 마지막 실시간 개수."""
    return m.get(f"{side}_result") or m.get(f"{side}_live")


def _rank(r: dict) -> tuple[int, int]:
    return int(r.get("good_reps", 0)), int(r.get("reps", 0))


def outcome(m: dict, now: float) -> dict:
    """state: phase 값. winner: 이긴 사람 id(무승부·취소·진행 중이면 None)."""
    state = phase(m, now)
    if state != "done":
        return {"state": state, "winner": None}
    a, b = effective(m, "creator"), effective(m, "opponent")
    if a and b:
        ra, rb = _rank(a), _rank(b)
        winner = m["creator"] if ra > rb else m["opponent"] if rb > ra else None
    else:   # 한쪽만 기록이 있으면 그쪽 승리, 둘 다 없으면 무효
        winner = m["creator"] if a else m["opponent"] if b else None
    return {"state": state, "winner": winner}


def active(matches: list[dict], now: float) -> dict | None:
    """아직 끝나지 않은 내 대결(있으면 새로 줄 서지 않고 그 대결로 돌아간다)."""
    return next((m for m in matches if phase(m, now) in ACTIVE), None)


# ---------- 랭킹 (Elo) ----------

def expected(ra: int, rb: int) -> float:
    return 1 / (1 + 10 ** ((rb - ra) / 400))


def elo(ra: int, rb: int, score_a: float, k: int = ELO_K) -> int:
    """A의 점수 변화(B는 같은 크기만큼 반대로). score_a: 이기면 1, 비기면 0.5, 지면 0."""
    return round(k * (score_a - expected(ra, rb)))


def rating_change(m: dict, ra: int, rb: int, now: float) -> tuple[int, int] | None:
    """끝난 대결의 (A 변화, B 변화). 둘 다 기록이 없거나 취소된 대결은 랭킹에 넣지 않는다(None)."""
    res = outcome(m, now)
    if res["state"] != "done" or not (effective(m, "creator") or effective(m, "opponent")):
        return None
    score = 1.0 if res["winner"] == m["creator"] else 0.0 if res["winner"] == m["opponent"] else 0.5
    d = elo(ra, rb, score)
    return d, -d


def tally(winner: int | None, who: int) -> tuple[int, int, int]:
    """한 판이 (승, 패, 무) 중 무엇으로 쌓이는지."""
    return int(winner == who), int(winner is not None and winner != who), int(winner is None)


# ---------- 종목별 랭킹과 종합 점수 (docs/battle-scoring.md 5장) ----------
# 대결은 같은 종목끼리만 붙으므로 점수도 종목마다 따로 둔다. 종합 점수는 종목 점수에서 계산한다.

# 종합 랭킹 반영 비율 w = 난이도 × 판정 신뢰도 (docs/battle-scoring.md 5장)
WEIGHTS = {"pushup": 1.0, "squat": 0.8, "leg_raise": 0.81, "knee_pushup": 0.54, "bridge": 0.54}
PLACEMENT_GAMES = 3                         # 한 종목에서 이만큼 해야 종합 점수에 넣는다(배치 판)


def counted(r: dict) -> bool:
    """이 종목 점수가 종합 점수에 들어가는지."""
    return r.get("games", r.get("wins", 0) + r.get("losses", 0) + r.get("draws", 0)) >= PLACEMENT_GAMES


# 대결 등급 표식(v1.3.0). 주간 리그(브론즈~챔피언, XP 기준)와 헷갈리지 않게 글자 등급을 쓴다.
# (최소 점수, 글자, 이름, 배지 색, 글자 색) 높은 등급부터. 처음 1000점은 C.
GRADES = [
    (1400, "SS", "레전드", "#E2574C", "#FFFFFF"),
    (1250, "S", "에이스", "#EDCC7B", "#2A1E04"),
    (1150, "A", "고수", "#8DB8F2", "#0A1A33"),
    (1050, "B", "실력자", "#7FD8C8", "#06261F"),
    (950, "C", "도전자", "#D1A08A", "#2A1608"),
    (0, "D", "새내기", "#C9CDD2", "#1B2230"),
]


def grade(rating: int, placed: bool = True) -> dict:
    """점수 → 등급 표식 {letter, name, color, ink, image, next_letter, to_next}.
    image는 static 기준 표식 그림(v1.4.0, static/img/rank/<글자>.webp).
    배치 판(PLACEMENT_GAMES)을 다 치르지 않았으면 '?' 배치 중으로 보여 준다."""
    if not placed:
        return {"letter": "?", "name": "배치 중", "color": "#E3DDDB", "ink": "#3B3533",
                "image": "img/rank/placement.webp", "next_letter": None, "to_next": None}
    rating = int(rating)
    for i, (low, letter, name, color, ink) in enumerate(GRADES):
        if rating >= low:
            up = GRADES[i - 1] if i else None
            return {"letter": letter, "name": name, "color": color, "ink": ink,
                    "image": f"img/rank/{letter.lower()}.webp",
                    "next_letter": up[1] if up else None, "to_next": up[0] - rating if up else None}
    raise AssertionError("GRADES의 마지막 최소 점수는 0이어야 한다")


def overall_score(by_exercise: dict[str, dict]) -> int:
    """종합 점수 = 1000 + Σ w × max(0, 종목 점수 − 1000). 배치 판을 마친 종목만 넣는다.
    by_exercise: {운동: {"rating": 점수, "games": 판 수}}. 1000점보다 낮은 종목은 0으로 쳐서
    새 종목에 도전했다가 종합 점수가 떨어지는 일이 없다."""
    extra = sum(WEIGHTS.get(ex, 0.0) * max(0, r["rating"] - START_RATING)
                for ex, r in by_exercise.items() if counted(r))
    return round(START_RATING + extra)


def overall_board(rows: list[dict]) -> list[dict]:
    """종목별 점수 행(owner, username, exercise, rating, wins, losses, draws)을 사람별 종합 행으로 묶는다.
    순서: 종합 점수 높은 순 → 승 많은 순 → 먼저 가입한 순. 승·패·무는 모든 종목을 더한 값."""
    people: dict[int, dict] = {}
    for r in rows:
        p = people.setdefault(r["owner"], {"owner": r["owner"], "username": r.get("username"),
                                           "wins": 0, "losses": 0, "draws": 0, "by": {}})
        for k in ("wins", "losses", "draws"):
            p[k] += r[k]
        p["by"][r["exercise"]] = {"rating": r["rating"], "games": r["wins"] + r["losses"] + r["draws"]}
    board = [{"owner": p["owner"], "username": p["username"], "rating": overall_score(p["by"]),
              "wins": p["wins"], "losses": p["losses"], "draws": p["draws"]} for p in people.values()]
    return sorted(board, key=lambda b: (-b["rating"], -b["wins"], b["owner"]))


def standing(board: list[dict], owner: int) -> dict:
    """정렬된 랭킹(overall_board 결과 등)에서 내 점수·전적·순위. 대결 기록이 없으면 1000점, 순위 None.
    순위는 나보다 점수가 높은 사람 수 + 1(같은 점수는 같은 순위)."""
    mine = next((b for b in board if b["owner"] == owner), None)
    if mine is None:
        return {"rating": START_RATING, "wins": 0, "losses": 0, "draws": 0, "games": 0, "rank": None}
    d = {k: mine[k] for k in ("rating", "wins", "losses", "draws")}
    d["games"] = d["wins"] + d["losses"] + d["draws"]
    d["rank"] = sum(1 for b in board if b["rating"] > d["rating"]) + 1
    return d


def replay(battles: list[dict]) -> dict[tuple[int, str], dict]:
    """정산된 대결을 오래된 순서로 다시 계산해 {(owner, 운동): rating, wins, losses, draws}를 만든다.
    예전처럼 점수가 하나뿐이던 DB를 종목별 점수로 옮길 때 한 번 쓴다.
    정산된 대결은 이미 끝났으므로 현재 시각 대신 각 대결이 확실히 끝난 시각으로 판정한다."""
    table: dict[tuple[int, str], dict] = {}
    for m in sorted(battles, key=lambda m: m["created"]):
        if not m.get("settled"):
            continue
        a, b = (table.setdefault((who, m["exercise"]), {"rating": START_RATING, "wins": 0, "losses": 0, "draws": 0})
                for who in (m["creator"], m["opponent"]))
        now = (m.get("start_at") or m["created"]) + m["time_limit"] + GRACE_SECONDS + READY_SECONDS
        change = rating_change(m, a["rating"], b["rating"], now)
        if not change:
            continue
        winner = outcome(m, now)["winner"]
        for rec, who, d in ((a, m["creator"], change[0]), (b, m["opponent"], change[1])):
            w, l, dr = tally(winner, who)
            rec["rating"] += d
            rec["wins"] += w
            rec["losses"] += l
            rec["draws"] += dr
    return {k: v for k, v in table.items() if v["wins"] + v["losses"] + v["draws"]}


# ---------- 기기에서 보낸 값 검사 ----------

def _int(v) -> int:
    return int(float(v))


def clean_progress(data: dict, prev: dict | None, elapsed: float,
                   exercise: str | None = None) -> tuple[dict | None, str | None]:
    """실시간 개수(1초마다). 줄어들거나 너무 빠르면 거절."""
    try:
        reps, good = _int(data["reps"]), _int(data["good_reps"])
    except (KeyError, TypeError, ValueError):
        return None, "개수 형식이 올바르지 않아요."
    if not 0 <= good <= reps <= base.MAX_REPS:
        return None, "개수가 올바르지 않아요."
    if prev and (reps < prev["reps"] or good < prev["good_reps"]):
        return None, "개수는 줄어들 수 없어요."
    if reps > max(1.0, elapsed) * base.max_rate(exercise) + 1:
        return None, "너무 빨라서 인정할 수 없는 기록이에요."
    return {"reps": reps, "good_reps": good}, None


def clean_result(data: dict, time_limit: int, exercise: str | None = None) -> tuple[dict | None, str | None]:
    """최종 결과. 내기 규칙(challenge.plausible)에 평균 템포 검사를 더한다."""
    error = base.plausible(data, time_limit, exercise)
    if error:
        return None, error
    if data.get("source") != "camera":
        return None, "실시간 대결은 카메라로만 할 수 있어요."
    out = {k: _int(data[k]) for k in ("reps", "good_reps", "partial_reps", "form_score", "duration_sec")}
    out["source"] = "camera"
    for key in ("avg_rep_sec", "tempo_sd"):
        raw = data.get(key)
        if raw in (None, ""):
            out[key] = None
            continue
        try:
            value = round(float(raw), 2)
        except (TypeError, ValueError):
            return None, "템포 형식이 올바르지 않아요."
        if not 0 <= value <= time_limit + 5:
            return None, "템포 값이 올바르지 않아요."
        out[key] = value
    if out["avg_rep_sec"] is not None and out["avg_rep_sec"] < 1 / base.max_rate(exercise) - 0.01:
        return None, "너무 빨라서 인정할 수 없는 기록이에요."
    return out, None


def finish_ok(m: dict, side: str, data: dict, now: float) -> tuple[dict | None, str | None]:
    """최종 결과가 이 대결에서 말이 되는지: 형식·속도 + 실제 흐른 시간 + 실시간으로 보낸 개수와 일치."""
    res, error = clean_result(data, m["time_limit"], m.get("exercise"))
    if error:
        return None, error
    if res["duration_sec"] > now - m["start_at"] + 2:
        return None, "대결 시간보다 긴 기록이에요."
    live = m.get(f"{side}_live")
    if live and (res["reps"] < live["reps"] or res["good_reps"] < live["good_reps"]):
        return None, "실시간으로 보낸 개수와 최종 결과가 맞지 않아요."
    return res, None


def side_of(m: dict | None, owner: int) -> str | None:
    """대결에서 내 자리('creator' 또는 'opponent'). 참가자가 아니면 None."""
    if not m:
        return None
    return "creator" if owner == m["creator"] else "opponent" if owner == m["opponent"] else None


def public_name(username: str | None) -> str:
    """모르는 사람에게는 아이디를 다 보여 주지 않는다(로그인 아이디가 그대로 드러나지 않게)."""
    if not username:
        return "탈퇴한 사용자"
    return username[:2] + "***"
