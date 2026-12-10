"""퀘스트·코인·상점(꾸미기, 보스 전리품, 연속 기록 보호권). 로그인한 계정 기준."""
from datetime import date, timedelta

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from .. import context as ctx
from ..clock import today
from ..logic.game import ITEMS, SHIELD_PRICE, growth, shield_error
from ..logic.streak import completed_dates
from .account import store

bp = Blueprint('game', __name__)

# 게임 정보(코인·퀘스트·꾸미기)를 쓰는 화면. 타이머·영상 같은 다른 요청에서는 계산하지 않는다.
GAME_PAGES = ('home.index', 'workout.complete', 'game.shop')
PREVIEW_LEVELS = (1, 3, 6, 10, 15, 20)


def register(app):
    app.register_blueprint(bp)

    @app.context_processor
    def game_data():
        account = g.get('account')
        if not account or request.endpoint not in GAME_PAGES:
            return {}
        data = store().game(account['id'], today(), ctx.part_map())
        colors = {slot: ITEMS[sku]['color'] for slot, sku in data['equipped'].items() if sku in ITEMS}
        return {'game': data, 'item_catalog': ITEMS, 'equipped_colors': colors}


def _result(error, ok_message):
    """저장소가 돌려준 결과(None이면 성공, 문자열이면 실패 이유)를 안내 문구로 띄운다."""
    flash(error or ok_message, 'error' if error else 'ok')


@bp.get('/shop')
def shop():
    t = today()
    used = store().shields(g.account['id'])
    done = completed_dates(ctx.records().all())
    # 보호권: 어제·오늘 각각 쓸 수 있는지(안 되면 이유)와 이번 주에 이미 쓴 날
    options = [dict(day=d, label=label, error=shield_error(d, t, used, done))
               for d, label in ((t - timedelta(days=1), '어제'), (t, '오늘'))]
    monday = t - timedelta(days=t.weekday())
    return render_template('game_shop.html', preview_levels=[growth(i) for i in PREVIEW_LEVELS],
                           shield_options=options, shield_price=SHIELD_PRICE,
                           shield_used=sorted(d for d in used if d >= monday))


@bp.post('/shop/buy')
def buy():
    _result(store().buy(g.account['id'], request.form.get('sku', ''), today(), ctx.part_map()),
            '아이템을 구매했어요! 착용해 보세요.')
    return redirect(url_for('game.shop'))


@bp.post('/shop/equip')
def equip():
    _result(store().equip(g.account['id'], request.form.get('sku', '')), '핏이의 꾸미기를 변경했어요.')
    return redirect(url_for('game.shop'))


@bp.post('/shield')
def use_shield():
    """연속 기록 보호권: 코인 50C로 오늘이나 어제 하루를 지킨다(한 주에 한 번)."""
    try:
        day = date.fromisoformat(request.form.get('day', ''))
    except ValueError:
        day = None
    error = store().use_shield(g.account['id'], day, today(), ctx.part_map()) if day else '날짜를 알 수 없어요.'
    _result(error, '🛡 보호권을 썼어요. 연속 기록이 이어져요!')
    return redirect(url_for('game.shop') if request.form.get('next') == 'shop' else url_for('home.index'))


@bp.post('/quest/check')
def check_quest():
    """식단·러닝처럼 기록으로 알 수 없는 퀘스트를 오늘 완료로 체크한다(하루 한 번, 되돌리기 없음)."""
    if store().check_habit(g.account['id'], today(), request.form.get('quest', '')):
        flash('퀘스트 완료! 코인을 받았어요.', 'ok')
    return redirect(url_for('home.index') + '#quests')
