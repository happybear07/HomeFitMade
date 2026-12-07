"""Quests and cosmetic items, scoped to the signed-in account."""
from datetime import date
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
        data=store().game(account['id'],date.today(),part_map())
        colors={slot:ITEMS[sku]['color'] for slot,sku in data['equipped'].items() if sku in ITEMS}
        return {'game':data,'item_catalog':ITEMS,'equipped_colors':colors}

@bp.get('/shop')
def shop(): return render_template('game_shop.html',preview_levels=[growth(i) for i in (1,3,6,10,15,20)])

@bp.post('/shop/buy')
def buy():
    error=store().buy(g.account['id'],request.form.get('sku',''),date.today(),part_map())
    flash(error or '아이템을 구매했어요! 착용해 보세요.','error' if error else 'ok')
    return redirect(url_for('game.shop'))

@bp.post('/shop/equip')
def equip():
    error=store().equip(g.account['id'],request.form.get('sku',''))
    flash(error or '핏이의 꾸미기를 변경했어요.','error' if error else 'ok')
    return redirect(url_for('game.shop'))
