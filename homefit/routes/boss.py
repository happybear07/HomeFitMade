"""Private weekly raid; progress and rewards are calculated from existing records."""
from flask import Blueprint, redirect, render_template, session, url_for
from .. import context as ctx
from ..clock import today
from ..logic.boss import CAMERA_IDS, raid_state

bp = Blueprint('boss', __name__)

@bp.get('/boss')
def page():
    user = ctx.users().get()
    if user is None: return redirect(url_for('setup.edit'))
    state = raid_state(ctx.records().all(), today(), {e.id:e.part for e in ctx.exercises().all})
    by_id = ctx.exercises().by_id
    camera_names = [by_id[i].name for i in CAMERA_IDS.values() if i in by_id]
    return render_template('boss.html',raid=state,today_idx=today().weekday(),camera_names=camera_names)

@bp.get('/boss/result')
def result():
    practice=session.get('raid_practice_result')
    if practice:
        state=practice['raid']
        return render_template('boss_result.html',raid=state,record={},damage=state['damage'],
                               sets=practice['sets'],practice=True)
    record = ctx.records().get(session.get('last_record_id',''))
    if not record or not record.get('boss_live'):
        return redirect(url_for('boss.page'))
    records=ctx.records().all(); day=today(); parts={e.id:e.part for e in ctx.exercises().all}
    state=raid_state(records,day,parts)
    without=raid_state([r for r in records if r.get('id')!=record['id']],day,parts)
    damage=max(0,without['remaining']-state['remaining'])
    return render_template('boss_result.html',raid=state,record=record,damage=damage,
                           sets=sum(i.get('sets_done',0) for i in record.get('items',[])))
