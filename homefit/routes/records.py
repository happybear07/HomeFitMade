"""S6 운동 기록 (E-5)"""
import math
from datetime import date

from ..clock import today as clock_today
from flask import Blueprint, render_template, request

from .. import context as ctx
from ..logic.streak import month_marks, streak_days
from ..models import PARTS

bp = Blueprint("records", __name__)

DONUT_COLOR = {"상체": "#D1A08A", "하체": "#1C7460", "코어": "#111111"}
R = 56
CIRC = 2 * math.pi * R


def _month(arg: str | None, today: date) -> tuple[int, int]:
    try:
        y, m = (int(x) for x in (arg or "").split("-"))
        date(y, m, 1)
        return y, m
    except ValueError:
        return today.year, today.month


def _donut(sets: dict[str, int]) -> list[dict]:
    """도넛 조각(stroke-dasharray). 조각 사이에 3px 틈을 둔다."""
    total = sum(sets.values())
    out, offset = [], 0.0
    for part in PARTS:
        if not total or not sets[part]:
            continue
        length = CIRC * sets[part] / total
        out.append({"color": DONUT_COLOR[part], "dash": f"{max(length - 3, 0.1):.1f} {CIRC:.1f}", "offset": f"{-offset:.1f}"})
        offset += length
    return out


def _day(arg: str | None, today: date) -> date | None:
    """?day=2026-12-09 → 그 날짜(미래는 없음). 잘못된 값이면 None."""
    try:
        d = date.fromisoformat(arg or "")
    except ValueError:
        return None
    return d if d <= today else None


def day_detail(records: list[dict], day: date, by_id: dict, mark: str) -> dict:
    """달력에서 고른 날의 기록 카드: 그날 기록들과 운동별 세트."""
    rows = []
    for r in records:
        if r.get("date") != day.isoformat():
            continue
        items = []
        for it in r.get("items", []):
            ex = by_id.get(it.get("id"))
            items.append({**it, "name": ex.name if ex else it.get("id", "운동"),
                          "part": ex.part if ex else "코어", "known": bool(ex)})
        started = str(r.get("started_at") or "")
        rows.append({**r, "items": items, "time": started[11:16] if len(started) >= 16 else "",
                     "done_n": sum(1 for it in items if it.get("sets_done", 0) > 0),
                     "sets_n": sum(it.get("sets_done", 0) for it in items)})
    rows.sort(key=lambda r: r["time"])
    return {"day": day, "mark": mark, "records": rows,
            "minutes": sum(float(r.get("minutes") or 0) for r in rows),
            "calories": sum(int(r.get("calories") or 0) for r in rows)}


@bp.get("/records")
def show():
    today = clock_today()
    picked = _day(request.args.get("day"), today)
    year, month = (picked.year, picked.month) if picked else _month(request.args.get("month"), today)
    all_records = ctx.records().all()
    in_month = [r for r in all_records if r["date"].startswith(f"{year:04d}-{month:02d}")]
    marks = month_marks(all_records, year, month, today, ctx.shields())
    # 고른 날이 없으면 그 달에서 가장 최근에 운동한 날을 먼저 보여 준다
    if picked is None:
        past = [date.fromisoformat(r["date"]) for r in in_month if r["date"] <= today.isoformat()]
        picked = max(past) if past else None

    by_id = ctx.exercises().by_id
    sets = {p: 0 for p in PARTS}
    for r in in_month:
        for it in r["items"]:
            if it["id"] in by_id:
                sets[by_id[it["id"]].part] += it["sets_done"]
    weakest = min(PARTS, key=lambda p: sets[p]) if sum(sets.values()) else None

    prev_m = (year - 1, 12) if month == 1 else (year, month - 1)
    next_m = (year + 1, 1) if month == 12 else (year, month + 1)
    return render_template(
        "records.html", year=year, month=month, marks=marks,
        lead=(date(year, month, 1).weekday() + 1) % 7,   # 일요일 시작 달력의 앞 빈칸 수
        done_days=sum(1 for _, m in marks if m == "done"),
        stopped=sum(1 for r in in_month if not r.get("completed")),
        streak=streak_days(all_records, today, ctx.shields()),
        sets=sets, total_sets=sum(sets.values()), donut=_donut(sets), circ=CIRC, weakest=weakest,
        recent=list(reversed(all_records))[:5], picked=picked,
        detail=day_detail(all_records, picked, by_id, dict(marks).get(picked, "empty")) if picked else None,
        prev=f"{prev_m[0]:04d}-{prev_m[1]:02d}", next=f"{next_m[0]:04d}-{next_m[1]:02d}",
    )
