"""오늘 날짜와 현재 시각을 한 곳에서 정한다.

서버 시계는 보통 UTC라서 date.today()를 그대로 쓰면 한국 시간 0~9시에 한 운동이 전날로 기록된다.
routes에서는 date.today()/datetime.now() 대신 이 파일의 today()/now()를 쓴다.
logic/ 폴더는 날짜를 직접 구하지 않고 today를 인자로 받는다(순수 함수 규칙 그대로).
"""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from flask import current_app, has_app_context

from .config import TIMEZONE


def zone() -> ZoneInfo:
    name = current_app.config.get("TIMEZONE", TIMEZONE) if has_app_context() else TIMEZONE
    return ZoneInfo(name)


def now() -> datetime:
    return datetime.now(zone())


def today() -> date:
    return now().date()
