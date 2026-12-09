"""Private weekly raid; progress and rewards are calculated from existing records."""
from flask import Blueprint, redirect, render_template, url_for
from .. import context as ctx
from ..clock import today
from ..logic.boss import raid_state

bp = Blueprint('boss', __name__)

@bp.get('/boss')
def page():
    user = ctx.users().get()
    if user is None: return redirect(url_for('setup.edit'))
    state = raid_state(ctx.records().all(), today(), {e.id:e.part for e in ctx.exercises().all})
    return render_template('boss.html',raid=state)
