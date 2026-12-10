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


# 핏이 단계: 쉰 날짜가 1·2·4·8·…·512일을 넘을 때마다 한 단계씩 바뀐다(등비수열, 11단계).
BEAR_THRESHOLDS = (1, 2, 4, 8, 16, 32, 64, 128, 256, 512)
BEAR_LEVELS = len(BEAR_THRESHOLDS) + 1

BEAR_TEXT = (
    ("반짝반짝 신난 곰", "핏이가 신났어요", "오늘도 함께해서 핏이가 반짝반짝해요"),
    ("두리번거리며 기다리는 곰", "핏이가 기다리고 있어요", "오늘은 운동 안 해요? 핏이가 문 쪽만 보고 있어요"),
    ("시무룩한 곰", "핏이가 조금 서운해요", "며칠째 소식이 없어서 핏이가 시무룩해졌어요"),
    ("눈물이 맺힌 곰", "핏이 눈에 눈물이 맺혔어요", "벌써 일주일이 다 되어 가요. 핏이가 울기 직전이에요"),
    ("엉엉 우는 곰", "핏이가 엉엉 울고 있어요", "눈물이 웅덩이가 됐어요. 5분만 같이 움직여 줄래요?"),
    ("김이 날 만큼 화난 곰", "핏이가 단단히 화났어요", "보름 넘게 혼자 기다렸대요. 지금 운동하면 화가 풀려요"),
    ("축 늘어져 조는 곰", "핏이도 같이 게을러졌어요", "한 달 넘게 쉬었더니 핏이가 과자만 먹고 누워 있어요"),
    ("먼지와 거미줄이 쌓인 회색 곰", "핏이에게 먼지가 쌓였어요", "두 달 넘게 아무도 안 찾아와서 핏이 색이 바랬어요"),
    ("캐리어를 들고 문 앞에 선 곰", "\"나 진짜 간다?\"", "핏이가 짐을 다 쌌어요. 붙잡으려면 지금이에요"),
    ("뒤돌아 떠나는 곰", "핏이가 떠나고 있어요", "아직 보이는 거리예요. 운동 한 번이면 돌아와요"),
    ("쪽지와 발자국만 남은 빈자리", "핏이가 쪽지를 남겼어요", "\"기다리고 있어\" 운동 한 번이면 핏이가 돌아와요"),
)


def bear_level(gap: int) -> int:
    """0(1일 미만) ~ 10(512일 이상). 운동을 한 번 끝내면 gap이 0이 되어 0단계로 돌아온다."""
    return sum(1 for t in BEAR_THRESHOLDS if gap >= t)


def days_to_next_level(gap: int) -> int | None:
    """지금처럼 쉬면 며칠 뒤 다음 단계로 바뀌는지. 마지막 단계면 None."""
    level = bear_level(gap)
    return None if level >= len(BEAR_THRESHOLDS) else BEAR_THRESHOLDS[level] - gap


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
