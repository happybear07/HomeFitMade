"""Private camera assessment, ghost replay and explicit consent for saving."""
import secrets
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from .. import context as ctx
from ..clock import today
from ..logic import camera_coach as rules
from ..logic.challenge import EXERCISES

bp = Blueprint('camera_coach', __name__)

@bp.get('/camera-coach')
def index():
    user = ctx.users().get()
    if user is None: return redirect(url_for('setup.edit'))
    profile = user.get('camera_coach',{})
    rows = [(k,label,rules.history(profile,k)[-5:][::-1]) for k,label in EXERCISES.items()]
    return render_template('camera_coach.html',rows=rows,profile=profile)

@bp.post('/camera-coach/settings')
def settings():
    user = ctx.users().get()
    if user is None: return redirect(url_for('setup.edit'))
    profile = dict(user.get('camera_coach',{}))
    if request.form.get('clear')=='yes':
        profile = {'enabled':False,'history':[]}
        session.pop('camera_attempt',None)
    else: profile['enabled'] = request.form.get('enabled')=='yes'
    ctx.users().save({**user,'camera_coach':profile})
    return redirect(url_for('camera_coach.index'))

@bp.get('/camera-coach/start/<exercise>')
def start(exercise):
    user = ctx.users().get()
    if user is None: return redirect(url_for('setup.edit'))
    if exercise not in EXERCISES: return redirect(url_for('camera_coach.index'))
    rows = rules.history(user.get('camera_coach',{}),exercise)
    ghost = rows[-1] if rows and request.args.get('ghost')=='1' else None
    token = secrets.token_urlsafe(24)
    session['camera_attempt'] = {'token':token,'exercise':exercise,'ghost_id':ghost['id'] if ghost else None}
    return render_template('pose.html',ch=None,exercise=exercise,exercises=EXERCISES,time_limit=rules.WINDOW,
                           camera_coach=True,attempt_token=token,ghost=ghost)

@bp.post('/camera-coach/result')
def result():
    user = ctx.users().get()
    if user is None: return redirect(url_for('setup.edit'))
    attempt = session.get('camera_attempt') or {}
    if not attempt or request.form.get('attempt_token')!=attempt.get('token'):
        flash('측정이 만료됐어요. 다시 시작해 주세요.','error')
        return redirect(url_for('camera_coach.index'))
    try: row = rules.clean_result(request.form,attempt['exercise'])
    except (ValueError,TypeError,OverflowError) as exc:
        flash(str(exc),'error'); return redirect(url_for('camera_coach.index'))
    session.pop('camera_attempt',None)
    row.update(id=attempt['token'],date=today().isoformat())
    profile = user.get('camera_coach',{})
    ghost = next((r for r in rules.history(profile,row['exercise']) if r['id']==attempt['ghost_id']),None)
    ctx.users().save({**user,'camera_coach':rules.add_result(profile,row)})
    return render_template('camera_coach_result.html',row=row,ghost=ghost,label=EXERCISES[row['exercise']],
                           comparison=rules.comparison(row,ghost))
