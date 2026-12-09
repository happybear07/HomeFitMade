"""주간 리그(티어) 규칙.  담당 제안: 고의찬(영상·타이머 담당)

한 주(월요일 0시 ~ 일요일 24시, 한국 시간) 동안 운동해서 모은 XP로 같은 티어 사람들끼리 겨룬다.
- 그 주에 처음 XP를 얻는 순간 내 티어의 리그 방(최대 GROUP_SIZE명)에 들어간다.
- 주가 끝나면 방 안 순위로 위쪽은 한 단계 승급, 아래쪽은 한 단계 강등, 나머지는 유지한다.
- 그 주에 운동을 안 했으면 방에 들어가지 않고 티어도 그대로다(쉬었다고 떨어지지 않음).

이 파일은 순수 함수만 둔다(DB·시계를 직접 읽지 않음). 저장은 storage/accounts.py, mongo_accounts.py가 한다.
자세한 설명: docs/league.md
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import battle as battle_rules

# 티어: 낮은 것부터. color는 배지 바탕, ink는 배지 위 글자색(대비 4.5 이상).
TIERS = [
    {"key": "bronze", "name": "브론즈", "color": "#C98B5B", "ink": "#2A1608"},
    {"key": "silver", "name": "실버", "color": "#B9C2CC", "ink": "#16202A"},
    {"key": "gold", "name": "골드", "color": "#EDCC7B", "ink": "#2A1E04"},
    {"key": "platinum", "name": "플래티넘", "color": "#7FD8C8", "ink": "#06261F"},
    {"key": "diamond", "name": "다이아몬드", "color": "#8DB8F2", "ink": "#0A1A33"},
    {"key": "master", "name": "마스터", "color": "#B48CE8", "ink": "#1D0A33"},
    {"key": "champion", "name": "챔피언", "color": "#E2574C", "ink": "#FFFFFF"},
]
TOP = len(TIERS) - 1

GROUP_SIZE = 20          # 리그 방 하나의 최대 인원
PROMOTE_RATE = 0.25      # 위에서 이 비율(올림)만큼 승급
DEMOTE_RATE = 0.15       # 아래에서 이 비율(내림)만큼 강등. 6명 이하 방은 강등 없음
PROMOTE_MIN_XP = 30      # 승급권이어도 그 주 XP가 이보다 적으면 유지(혼자 있는 방에서 1XP로 오르지 않게)

# XP 규칙 (docs/league.md 2장)
BATTLE_BONUS = {"win": 20, "draw": 10, "lose": 5}   # 대결: 정자세 개수 + 결과 보너스
CHALLENGE_BONUS = 5                                  # 친구 내기 결과 제출: 정자세 개수 + 5
SET_XP, SET_XP_CAP, FINISH_XP = 3, 60, 10            # 루틴: 한 세트 3XP(최대 60) + 끝까지 하면 10
PRACTICE_DAILY_CAP = 50                              # 카메라 연습: 정자세 개수, 하루 최대 50XP


# ---------- 주(週) ----------

def week_key(ts: float, tz: str = "Asia/Seoul") -> str:
    """ts가 속한 주의 월요일 날짜 문자열(예: '2026-12-07')."""
    d = datetime.fromtimestamp(ts, ZoneInfo(tz)).date()
    return (d - timedelta(days=d.weekday())).isoformat()


def week_end(week: str, tz: str = "Asia/Seoul") -> float:
    """그 주가 끝나는 순간(다음 월요일 0시)의 timestamp."""
    monday = date.fromisoformat(week) + timedelta(days=7)
    return datetime(monday.year, monday.month, monday.day, tzinfo=ZoneInfo(tz)).timestamp()


def time_left(week: str, now: float, tz: str = "Asia/Seoul") -> str:
    """'2일 5시간', '3시간 10분'처럼 이번 주가 끝날 때까지 남은 시간."""
    sec = max(0, int(week_end(week, tz) - now))
    days, hours, minutes = sec // 86400, sec % 86400 // 3600, sec % 3600 // 60
    if days:
        return f"{days}일 {hours}시간"
    return f"{hours}시간 {minutes}분" if hours else f"{minutes}분"


# ---------- XP ----------

def battle_xp(m: dict, owner: int, now: float) -> int:
    """끝난 대결에서 owner가 받을 XP. 기록이 없거나 취소된 대결은 0."""
    side = battle_rules.side_of(m, owner)
    record = battle_rules.effective(m, side) if side else None
    res = battle_rules.outcome(m, now)
    if not record or res["state"] != "done":
        return 0
    kind = "win" if res["winner"] == owner else "lose" if res["winner"] is not None else "draw"
    return max(0, int(record.get("good_reps", 0))) + BATTLE_BONUS[kind]


def challenge_xp(result: dict) -> int:
    return max(0, int(result.get("good_reps", 0))) + CHALLENGE_BONUS


def workout_xp(record: dict) -> int:
    """루틴 기록 하나의 XP. 실제로 한 세트가 없으면 0."""
    sets = sum(max(0, int(i.get("sets_done", 0))) for i in record.get("items", []))
    if sets == 0:
        return 0
    return min(SET_XP_CAP, sets * SET_XP) + (FINISH_XP if record.get("completed") else 0)


# ---------- 순위와 승급·강등 ----------

def zones(n: int, tier: int) -> tuple[int, int]:
    """n명 방에서 (승급 인원, 강등 인원). 맨 위 티어는 승급 없음, 맨 아래 티어는 강등 없음."""
    up = 0 if tier >= TOP else min(n, math.ceil(n * PROMOTE_RATE))
    down = 0 if tier <= 0 or n <= 6 else math.floor(n * DEMOTE_RATE)
    return up, min(down, n - up)


def standings(rows: list[dict]) -> list[dict]:
    """rows: [{owner, xp, last}] → XP 높은 순. 같으면 그 XP에 먼저 도달한(last가 작은) 사람이 위."""
    return sorted(rows, key=lambda r: (-r["xp"], r["last"] or 0, r["owner"]))


def move(rank: int, n: int, tier: int, xp: int = PROMOTE_MIN_XP) -> int:
    """rank(1부터), 그 주 XP가 xp인 사람의 다음 주 티어 변화: +1 승급, -1 강등, 0 유지."""
    up, down = zones(n, tier)
    if rank <= up and xp >= PROMOTE_MIN_XP:
        return 1
    if rank > n - down:
        return -1
    return 0


def board(rows: list[dict], tier: int) -> list[dict]:
    """화면용 순위표: 각 줄에 rank와 zone('up' 승급권, 'down' 강등권, None)을 붙인다."""
    ordered = standings(rows)
    n = len(ordered)
    out = []
    for i, r in enumerate(ordered, 1):
        m = move(i, n, tier, r["xp"])
        out.append(dict(r, rank=i, zone="up" if m > 0 else "down" if m < 0 else None))
    return out


def settle(rows: list[dict], owner: int, tier: int) -> dict | None:
    """끝난 주의 방 기록으로 owner의 결과: {rank, n, tier(그 주), new_tier, move}. 방에 없으면 None."""
    ordered = standings(rows)
    for i, r in enumerate(ordered, 1):
        if r["owner"] == owner:
            m = move(i, len(ordered), tier, r["xp"])
            return {"rank": i, "n": len(ordered), "tier": tier, "new_tier": max(0, min(TOP, tier + m)), "move": m}
    return None


def tier_info(index: int) -> dict:
    index = max(0, min(TOP, int(index)))
    return dict(TIERS[index], index=index)
