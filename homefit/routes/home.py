"""S2 홈 (E-2, E-3, F-1~F-4)"""

from ..clock import today as clock_today
from flask import Blueprint, current_app, g, redirect, render_template, request, url_for
from werkzeug.exceptions import HTTPException

from .. import context as ctx
from ..logic.recommend import estimate_minutes
from .routine import current_routine
from ..logic.motivation import motivation
from ..logic import league as league_rules
from ..logic.streak import MOOD, STAGES, gap_days, gap_stage, goal_left, streak_days, week_marks

bp = Blueprint("home", __name__)



def app_icon() -> dict | None:
    """모든 화면의 탭 아이콘과 앱 아이콘 배지에 쓸 값: {mood, badge}.
    mood = 운동을 쉰 날짜에 따른 곰 표정, badge = 이번 주 목표까지 남은 운동 일수.
    로그인 전이거나 내 정보가 없으면 None(기본 곰 아이콘, 배지 없음)."""
    if "app_icon" in g:
        return g.app_icon
    icon = None
    try:
        if g.get("account") or current_app.config.get("LEGACY_TEST_MODE"):
            user = ctx.users().get()
            if user:
                records, today = ctx.records().all(), clock_today()
                icon = {"mood": MOOD[gap_stage(gap_days(records, today))],
                        "badge": goal_left(records, today, user.get("weekly_goal", 3))}
    except HTTPException:
        icon = None
    g.app_icon = icon
    return icon


def register(app) -> None:
    app.context_processor(lambda: {"app_icon": app_icon()})


@bp.get("/")
def index():
    user = ctx.users().get()
    if user is None:
        return redirect(url_for("setup.edit"))   # 처음 사용자(A-4)

    today = clock_today()
    records = ctx.records().all()
    gap, streak = gap_days(records, today), streak_days(records, today)
    stage = gap_stage(gap)
    # 발표 시연용: /?stage=g2 처럼 붙이면 그 단계 화면을 미리 본다(기록은 바뀌지 않음)
    if request.args.get("stage") in STAGES:
        stage = request.args["stage"]
        gap = {"g0": gap, "g1": max(gap, 3), "g2": max(gap, 7), "g3": max(gap, 14)}[stage]

    routine = current_routine(user, "전신")
    # 주간 리그 카드: 지금 티어와 이번 주 XP (계정 저장소가 없는 예전 테스트 모드에서는 숨김)
    store, account = current_app.extensions.get("homefit_accounts"), g.get("account")
    league = None
    if store is not None and account and not current_app.config.get("LEGACY_TEST_MODE"):
        data = store.league(account["id"])
        league = dict(tier=league_rules.tier_info(data["tier"]), xp=data["xp"], joined=data["joined"])
    return render_template(
        "home.html", stage=stage, mood=MOOD[stage], gap=gap, streak=streak,
        has_records=bool(records), done_today=any(d == today and m == "done" for d, m in week_marks(records, today)),
        week=week_marks(records, today), today=today, user=user,
        coach=motivation(records, today, user.get('weekly_goal', 3)),
        routine=routine, minutes=estimate_minutes(routine.items), by_id=ctx.exercises().by_id, league=league,
    )
