"""S2 홈 (E-2, E-3, F-1~F-4)"""

from ..clock import today as clock_today
from flask import Blueprint, current_app, g, redirect, render_template, request, url_for
from werkzeug.exceptions import HTTPException

from .. import context as ctx
from ..logic.recommend import estimate_minutes
from .routine import current_routine
from ..logic.motivation import motivation
from ..logic import league as league_rules
from ..logic import battle as battle_rules
from ..logic import mascot as mascots
from ..logic.streak import (BEAR_LEVELS, BEAR_TEXT, BEAR_THRESHOLDS, bear_level, days_to_next_level)
from ..logic.streak import MOOD, STAGES, completed_dates, gap_days, gap_stage, goal_left, streak_days, week_marks
from ..logic.game import SHIELD_PRICE, shield_offer

bp = Blueprint("home", __name__)



def app_icon() -> dict | None:
    """모든 화면의 마스코트·탭 아이콘·앱 아이콘 배지에 쓸 값: {mascot, mood, badge}.
    mascot = 내가 고른 핏이(곰·토끼·강아지·고양이), mood = 운동을 쉰 날짜에 따른 표정,
    badge = 운동을 쉰 날짜(핏이 알림과 같은 숫자), goal_left = 이번 주 목표까지 남은 운동 일수. 로그인 전이거나 내 정보가 없으면 None(기본 곰, 배지 없음)."""
    if "app_icon" in g:
        return g.app_icon
    icon = None
    try:
        if g.get("account") or current_app.config.get("LEGACY_TEST_MODE"):
            user = ctx.users().get()
            if user:
                records, today = ctx.records().all(), clock_today()
                gap = gap_days(records, today, ctx.shields())
                # 앱 아이콘 빨간 숫자 = 운동을 쉰 날짜(핏이 알림과 같은 숫자). 이번 주 목표까지 남은 일수는 goal_left로 따로 둔다.
                icon = {"mascot": mascots.pick(user.get("mascot")), "mood": MOOD[gap_stage(gap)],
                        "badge": gap, "goal_left": goal_left(records, today, user.get("weekly_goal", 3))}
    except HTTPException:
        icon = None
    g.app_icon = icon
    return icon


def register(app) -> None:
    def _mascot():
        icon = app_icon()
        animal = icon["mascot"] if icon else mascots.DEFAULT
        # 템플릿에서: mascot_img('happy') → 내 핏이의 웃는 그림 경로, mascot_name → '곰' 등
        return {"app_icon": icon, "mascot": animal, "mascot_name": mascots.MASCOTS[animal],
                "mascot_img": lambda pose: mascots.image(animal, pose),
                "mascot_favicon": lambda mood: mascots.favicon(animal, mood),
                "mascot_level": lambda level: mascots.level_image(animal, level),
                "mascot_body": mascots.body_colors(animal), "mascot_head": mascots.head_place(animal)}
    app.context_processor(_mascot)


@bp.get("/")
def index():
    user = ctx.users().get()
    if user is None:
        return redirect(url_for("setup.edit"))   # 처음 사용자(A-4)

    today = clock_today()
    records = ctx.records().all()
    shields = ctx.shields()
    gap, streak = gap_days(records, today, shields), streak_days(records, today, shields)
    # 연속 기록 보호권 제안(어제가 비었거나 오늘 쉬는 날): 기록이 있을 때만
    shield = shield_offer(today, shields, completed_dates(records)) if records and ctx.account_store() else None
    stage = gap_stage(gap)
    # 발표 시연용: /?stage=g2 처럼 붙이면 그 단계 화면을 미리 본다(기록은 바뀌지 않음)
    if request.args.get("stage") in STAGES:
        stage = request.args["stage"]
        gap = {"g0": gap, "g1": max(gap, 3), "g2": max(gap, 7), "g3": max(gap, 14)}[stage]
    # 발표 시연용: /?bear=0~10 으로 핏이 단계를 미리 본다(기록은 바뀌지 않음)
    demo = request.args.get("bear", "")
    if demo.isdigit() and int(demo) < BEAR_LEVELS:
        gap = 0 if int(demo) == 0 else BEAR_THRESHOLDS[int(demo) - 1]
        stage = gap_stage(gap)
    level = bear_level(gap)

    routine = current_routine(user, "전신")
    # 주간 리그 카드: 지금 티어와 이번 주 XP (계정 저장소가 없는 예전 테스트 모드에서는 숨김)
    store, account = ctx.account_store(), g.get("account")
    league = rank = None
    if store:
        data = store.league(account["id"])
        league = dict(tier=league_rules.tier_info(data["tier"]), xp=data["xp"], joined=data["joined"])
        # 대결 종합 랭크 엠블럼: 배치 판을 마친 종목이 있어야 등급, 없으면 배치 중(?)
        placed = any(battle_rules.counted(store.rating(account["id"], key)) for key in battle_rules.EXERCISES)
        rank = battle_rules.grade(store.rating(account["id"])["rating"], placed)
    week = week_marks(records, today, shields)
    return render_template(
        "home.html", stage=stage, mood=MOOD[stage], gap=gap, streak=streak,
        bear=level, bear_alt=BEAR_TEXT[level][0], bear_title=BEAR_TEXT[level][1], bear_msg=BEAR_TEXT[level][2],
        bear_next=days_to_next_level(gap),
        has_records=bool(records), done_today=any(d == today and m == "done" for d, m in week),
        week=week, today=today, user=user, shield=shield, shield_price=SHIELD_PRICE,
        coach=motivation(records, today, user.get('weekly_goal', 3)),
        routine=routine, minutes=estimate_minutes(routine.items), by_id=ctx.exercises().by_id, league=league, rank=rank,
    )
