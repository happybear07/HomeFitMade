"""공백 일수, 연속 일수, 공백 단계 (E-2, E-3, F-1).

연속·공백 계산은 "완료한 날짜의 집합"으로 한다. 하루에 기록이 여러 건이어도 하루로 센다.
"""
from __future__ import annotations

import calendar
from datetime import date, timedelta

STAGES = ("g0", "g1", "g2", "g3")
# 공백 단계별 마스코트 표정. 홈 화면 곰과 브라우저 탭 아이콘(favicon-<표정>.png)이 같이 바뀐다.
MOOD = {"g0": "happy", "g1": "sad", "g2": "angry", "g3": "fallen"}
# 주간 칸·달력 날짜 표시(_mark)의 이름. 홈과 기록 화면이 같이 쓴다.
MARK_LABEL = {"done": "완료", "shield": "보호권", "stopped": "중단", "today": "오늘", "later": "", "empty": "쉰 날"}


def completed_dates(records: list[dict]) -> set[date]:
    return {date.fromisoformat(r["date"]) for r in records if r.get("completed")}


def stopped_dates(records: list[dict]) -> set[date]:
    """중단 기록만 있고 완료 기록은 없는 날짜."""
    stopped = {date.fromisoformat(r["date"]) for r in records if not r.get("completed")}
    return stopped - completed_dates(records)


def gap_days(records: list[dict], today: date, shields=()) -> int:
    """오늘 − 마지막으로 완료한(또는 보호권으로 지킨) 날짜. 완료 기록이 없으면 0(첫 사용자는 기본 화면, E-3)."""
    done = completed_dates(records)
    if not done:
        return 0
    kept = done | {d for d in shields if d <= today}
    return max(0, (today - max(kept)).days)


def streak_days(records: list[dict], today: date, shields=()) -> int:
    """오늘 완료했으면 오늘부터, 아니면 어제부터 거꾸로 이어진 완료 날짜 수.
    보호권을 쓴 날(shields)은 세지 않고 다리처럼 건너뛴다(연속이 끊기지 않음)."""
    done, kept = completed_dates(records), set(shields)
    day = today if (today in done or today in kept) else today - timedelta(days=1)
    count = 0
    while day in done or day in kept:
        count += day in done
        day -= timedelta(days=1)
    return count


def gap_stage(gap: int) -> str:
    """0~2일 g0(기본), 3~6일 g1(시무룩), 7~13일 g2(화남), 14일 이상 g3(쓰러짐)."""
    if gap <= 2:
        return "g0"
    if gap <= 6:
        return "g1"
    if gap <= 13:
        return "g2"
    return "g3"


def _mark(day: date, today: date, done: set[date], stopped: set[date], shields=()) -> str:
    if day in done:
        return "done"
    if day in shields:
        return "shield"
    if day == today:
        return "today"
    if day > today:
        return "later"
    if day in stopped:
        return "stopped"
    return "empty"


def week_marks(records: list[dict], today: date, shields=()) -> list[tuple[date, str]]:
    """홈 헤더의 이번 주(월~일) 7칸: done / shield / stopped / today / later / empty."""
    done, stopped, kept = completed_dates(records), stopped_dates(records), set(shields)
    monday = today - timedelta(days=today.weekday())
    return [(d, _mark(d, today, done, stopped, kept)) for d in (monday + timedelta(days=i) for i in range(7))]


def goal_left(records: list[dict], today: date, weekly_goal: int) -> int:
    """이번 주(월~일) 목표 일수까지 남은 운동 일수. 0이면 목표 달성.
    설치한 앱 아이콘의 숫자 배지에 쓴다(static/js/page.js)."""
    done = sum(1 for _, mark in week_marks(records, today) if mark == "done")
    try:
        goal = int(weekly_goal)
    except (TypeError, ValueError):
        goal = 3
    return max(0, goal - done)


def month_marks(records: list[dict], year: int, month: int, today: date, shields=()) -> list[tuple[date, str]]:
    """기록 화면 달력: 그 달 1일~말일의 표시 상태."""
    done, stopped, kept = completed_dates(records), stopped_dates(records), set(shields)
    last = calendar.monthrange(year, month)[1]
    return [(d, _mark(d, today, done, stopped, kept)) for d in (date(year, month, n) for n in range(1, last + 1))]
