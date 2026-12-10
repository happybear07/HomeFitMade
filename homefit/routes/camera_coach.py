"""Private camera assessment, ghost replay and explicit consent for saving."""
import secrets
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from .. import context as ctx
from ..clock import today
from ..logic import camera_coach as rules
from ..logic import assessment as assessment_rules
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

@bp.get('/assessment')
def assessment():
    user = ctx.users().get()
    if user is None: return redirect(url_for('setup.edit'))
    profile = user.get('camera_coach', {})
    draft = profile.get('assessment_draft') or {}
    return render_template('assessment.html', draft=draft, steps=assessment_rules.STEPS,
                           next_step=assessment_rules.next_step(draft),
                           summary=assessment_rules.summarize(draft),
                           previous=profile.get('assessment'), user=user,
                           effective=assessment_rules.effective_level)

@bp.post('/assessment')
def assessment_action():
    user = ctx.users().get()
    if user is None: return redirect(url_for('setup.edit'))
    profile = dict(user.get('camera_coach', {}))
    action = request.form.get('action')
    if action == 'begin':
        profile['assessment_draft'] = {'id':secrets.token_urlsafe(16), 'steps':{}}
    elif action in ('apply', 'save'):
        summary = assessment_rules.summarize(profile.get('assessment_draft') or {})
        if summary is None:
            flash('세 종목의 유효한 측정을 먼저 완료해 주세요.', 'error')
            return redirect(url_for('camera_coach.assessment'))
        profile['assessment'] = {**summary, 'date':today().isoformat(), 'applied':action=='apply'}
        profile.pop('assessment_draft', None)
    elif action == 'skip':
        profile.pop('assessment_draft', None)
    elif action == 'disable':
        if profile.get('assessment'):
            profile['assessment'] = {**profile['assessment'], 'applied':False}
    elif action == 'enable':
        if profile.get('assessment'):
            profile['assessment'] = {**profile['assessment'], 'applied':True}
    else:
        return redirect(url_for('camera_coach.assessment'))
    session.pop('camera_attempt', None)
    ctx.users().save({**user, 'camera_coach':profile})
    return redirect(url_for('camera_coach.assessment' if action in ('begin','disable','enable') else 'home.index'))

@bp.get('/camera-coach/start/<exercise>')
def start(exercise):
    user = ctx.users().get()
    if user is None: return redirect(url_for('setup.edit'))
    if exercise not in EXERCISES: return redirect(url_for('camera_coach.index'))
    profile = user.get('camera_coach', {})
    draft = profile.get('assessment_draft') or {}
    assessing = request.args.get('assessment') == '1'
    if assessing:
        step = assessment_rules.next_step(draft)
        if not draft.get('id') or not step or exercise != step[0]:
            return redirect(url_for('camera_coach.assessment'))
    rows = rules.history(profile,exercise)
    ghost = rows[-1] if rows and not assessing and request.args.get('ghost')=='1' else None
    token = secrets.token_urlsafe(24)
    session['camera_attempt'] = {'token':token,'exercise':exercise,'ghost_id':ghost['id'] if ghost else None,
                                 'assessment_id':draft.get('id') if assessing else None}
    return render_template('pose.html',ch=None,exercise=exercise,exercises=EXERCISES,time_limit=rules.WINDOW,
                           camera_coach=True,attempt_token=token,ghost=ghost,assessing=assessing)

@bp.post('/camera-coach/result')
def result():
    user = ctx.users().get()
    if user is None: return redirect(url_for('setup.edit'))
    attempt = session.get('camera_attempt') or {}
    if not attempt or request.form.get('attempt_token')!=attempt.get('token'):
        flash('측정이 만료됐어요. 다시 시작해 주세요.','error')
        return redirect(url_for('camera_coach.index'))
    return_endpoint = 'camera_coach.assessment' if attempt.get('assessment_id') else 'camera_coach.index'
    try: row = rules.clean_result(request.form,attempt['exercise'])
    except (ValueError,TypeError,OverflowError) as exc:
        flash(str(exc),'error'); return redirect(url_for(return_endpoint))
    session.pop('camera_attempt',None)
    row.update(id=attempt['token'],date=today().isoformat())
    profile = user.get('camera_coach',{})
    ghost = next((r for r in rules.history(profile,row['exercise']) if r['id']==attempt['ghost_id']),None)
    if attempt.get('assessment_id'):
        draft = profile.get('assessment_draft') or {}
        step = assessment_rules.next_step(draft)
        if draft.get('id') != attempt['assessment_id'] or not step or step[0] != row['exercise']:
            flash('평가 단계가 바뀌었어요. 다시 확인해 주세요.', 'error')
            return redirect(url_for('camera_coach.assessment'))
        if row['good_reps'] <= 0:
            flash('정자세 성공 기록이 없어 평가할 수 없어요. 촬영 위치를 확인하거나 평가를 건너뛰세요.', 'error')
            return redirect(url_for('camera_coach.assessment'))
        updated = rules.add_result(profile, row)
        updated['assessment_draft'] = {**draft, 'steps':{**draft['steps'], row['exercise']:row}}
        ctx.users().save({**user, 'camera_coach':updated})
        return redirect(url_for('camera_coach.assessment'))
    ctx.users().save({**user,'camera_coach':rules.add_result(profile,row)})
    return render_template('camera_coach_result.html',row=row,ghost=ghost,label=EXERCISES[row['exercise']],
                           comparison=rules.comparison(row,ghost))
