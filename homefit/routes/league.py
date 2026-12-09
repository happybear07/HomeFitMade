"""주간 리그(티어) 화면과 XP 주기.  담당 제안: 고의찬(영상·타이머 담당)

- 규칙(티어, 승급·강등, XP 계산)은 homefit/logic/league.py의 순수 함수에 있다.
- 대결·친구 내기 XP는 저장소(battle_settle, submit_challenge)가 정산할 때 같이 준다.
- 루틴 운동과 카메라 연습 XP는 아래 award()를 routes에서 부른다.
"""
from __future__ import annotations

import time

from flask import Blueprint, current_app, g, render_template

from ..logic import battle as battle_rules
from ..logic import league as rules

bp = Blueprint("league", __name__)


def _store():
    return current_app.extensions.get("homefit_accounts")


def award(key: str, xp: int, cap: int | None = None) -> int:
    """로그인한 사람에게 XP를 준다. 같은 key는 한 번만(cap이 있으면 cap까지 누적). 준 XP를 돌려준다."""
    account = g.get("account")
    store = _store()
    if not account or store is None or current_app.config.get("LEGACY_TEST_MODE"):
        return 0
    return store.league_award(account["id"], key, xp, cap=cap)


@bp.get("/league")
def page():
    me = g.account["id"]
    now = time.time()
    data = _store().league(me, now)
    rows = [dict(r, name=battle_rules.public_name(r["username"]), me=r["owner"] == me)
            for r in rules.board(data["rows"], data["tier"])]
    up, down = rules.zones(len(rows), data["tier"])
    last = data["last"]
    return render_template(
        "league.html", tier=rules.tier_info(data["tier"]), tiers=[rules.tier_info(i) for i in range(len(rules.TIERS))],
        joined=data["joined"], xp=data["xp"], rows=rows, up=up, down=down, left=rules.time_left(data["week"], now),
        last=dict(last, old=rules.tier_info(last["tier"]), new=rules.tier_info(last["new_tier"])) if last["week"] else None,
        my_rank=next((r["rank"] for r in rows if r["me"]), None), group_size=rules.GROUP_SIZE,
        bonus=rules.BATTLE_BONUS, xp_rules=rules)
