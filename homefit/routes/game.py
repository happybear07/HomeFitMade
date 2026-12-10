"""Quests and cosmetic items, scoped to the signed-in account."""
from ..clock import today
from flask import Blueprint, g, render_template, request, redirect, url_for, flash
from .account import store
from .. import context as ctx
from ..logic.game import ITEMS, growth

bp=Blueprint('game',__name__)

def part_map(): return {e.id:e.part for e in ctx.exercises().all}

def register(app):
    app.register_blueprint(bp)
    @app.context_processor
    def game_data():
        # Only compute on pages which use the game, not on each timer or video request.
        account=g.get('account')
        if not account or request.endpoint not in ('home.index','workout.complete','game.shop'):
            return {}
        data=store().game(account['id'],today(),part_map())
        colors={slot:ITEMS[sku]['color'] for slot,sku in data['equipped'].items() if sku in ITEMS}
        return {'game':data,'item_catalog':ITEMS,'equipped_colors':colors}

@bp.get('/shop')
def shop():
    from datetime import timedelta
    from ..logic.game import SHIELD_PRICE, shield_error
    from ..logic.streak import completed_dates
    t=today(); used=store().shields(g.account['id']); done=completed_dates(ctx.records().all())
    # 보호권: 어제·오늘 중 쓸 수 있는 날과 이번 주에 이미 쓴 날
    options=[dict(day=d,label=label,error=shield_error(d,t,used,done)) for d,label in ((t-timedelta(days=1),'어제'),(t,'오늘'))]
    monday=t-timedelta(days=t.weekday())
    return render_template('game_shop.html',preview_levels=[growth(i) for i in (1,3,6,10,15,20)],
                           shield_options=options,shield_price=SHIELD_PRICE,
                           shield_used=sorted(d for d in used if d>=monday))

@bp.post('/shop/buy')
def buy():
    error=store().buy(g.account['id'],request.form.get('sku',''),today(),part_map())
    flash(error or '아이템을 구매했어요! 착용해 보세요.','error' if error else 'ok')
    return redirect(url_for('game.shop'))

@bp.post('/shop/equip')
def equip():
    error=store().equip(g.account['id'],request.form.get('sku',''))
    flash(error or '핏이의 꾸미기를 변경했어요.','error' if error else 'ok')
    return redirect(url_for('game.shop'))

@bp.post('/shield')
def use_shield():
    """연속 기록 보호권: 코인 50C로 오늘이나 어제 하루를 지킨다(한 주에 한 번)."""
    from datetime import date
    try: day=date.fromisoformat(request.form.get('day',''))
    except ValueError: day=None
    error=store().use_shield(g.account['id'],day,today(),part_map()) if day else '날짜를 알 수 없어요.'
    flash(error or '🛡 보호권을 썼어요. 연속 기록이 이어져요!','error' if error else 'ok')
    nxt=request.form.get('next')
    return redirect(url_for('game.shop') if nxt=='shop' else url_for('home.index'))

@bp.post('/quest/check')
def check_quest():
    """식단·러닝처럼 기록으로 알 수 없는 퀘스트를 오늘 완료로 체크한다(하루 한 번, 되돌리기 없음)."""
    if store().check_habit(g.account['id'],today(),request.form.get('quest','')):
        flash('퀘스트 완료! 코인을 받았어요.','ok')
    return redirect(url_for('home.index')+'#quests')
