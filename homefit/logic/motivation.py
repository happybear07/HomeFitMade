"""기존 기록으로부터 동기부여 지표를 계산하는 순수 함수."""
from datetime import date, timedelta
from .game import XP_PER_LEVEL, level_of


def goal_value(value, default=3):
    try:
        n = int(value)
        return n if 1 <= n <= 7 else default
    except (TypeError, ValueError):
        return default


def motivation(records, today, goal=3):
    goal = goal_value(goal)
    days = set()
    for record in records:
        if record.get('completed'):
            try:
                d = date.fromisoformat(record['date'])
                if d <= today:
                    days.add(d)
            except (ValueError, TypeError, KeyError):
                continue
    monday = today - timedelta(days=today.weekday())
    weekly = sum(d >= monday for d in days)
    xp = len(days) * 50
    returning = bool(days) and (today - max(days)).days >= 7
    if weekly >= goal:
        mission = '이번 주 목표 달성! 충분히 쉬고 다음 주에도 이어가요.'
    elif today in days:
        mission = '오늘 미션 완료! 휴식도 운동의 일부예요.'
    elif returning:
        mission = '복귀 미션: 오늘은 5분만 가볍게 시작해요.'
    elif not days:
        mission = '첫 운동 미션: 짧은 루틴 하나를 끝내 봐요.'
    else:
        mission = '오늘 나에게 맞는 루틴을 하나 완료해 봐요.'
    return dict(goal=goal, weekly=weekly, percent=min(100, weekly*100//goal),
                xp=xp, level=level_of(xp), level_xp=xp % XP_PER_LEVEL, days=len(days),
                mission=mission, done_today=today in days, returning=returning,
                badges=[label for n,label in [(1,'첫 운동'),(3,'꾸준한 시작'),(7,'7일 도전'),(14,'2주 성장'),(30,'30일 습관')] if len(days)>=n])
