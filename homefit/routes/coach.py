"""Authenticated coaching page; uses the existing encrypted profile repository."""
from ..clock import today as local_today
from flask import Blueprint, flash, redirect, render_template, request, url_for
from .. import context as ctx
from ..logic.adaptive import GOALS, ability, focus, measurement, save_measurement, weekly_plan, report

bp = Blueprint('coach', __name__)


@bp.route('/coach', methods=['GET', 'POST'])
def index():
    user = ctx.users().get()
    if user is None:
        return redirect(url_for('setup.edit'))
    today = local_today()
    profile = user.get('coach_v3', {})
    if request.method == 'POST':
        try:
            goal = request.form.get('goal', GOALS[0])
            minutes = int(request.form.get('minutes', 15))
            if goal not in GOALS or minutes not in (5,10,15,20,30):
                raise ValueError('목표와 운동 시간을 확인하세요.')
            entry = measurement(request.form.get('weight'), request.form.get('muscle'), request.form.get('fat'), today)
            history = save_measurement(profile.get('measurements', []), entry)
            if request.form.get('clear_measurements') == 'yes':
                history = []
            profile = dict(enabled=request.form.get('enabled')=='yes', goal=goal, minutes=minutes, measurements=history)
            ctx.users().save({**user, 'coach_v3':profile})
        except (ValueError, TypeError, OverflowError) as exc:
            flash(str(exc), 'error')
        else:
            flash('맞춤 코치 설정을 저장했어요.', 'ok')
        return redirect(url_for('coach.index'))
    records, by_id = ctx.records().all(), ctx.exercises().by_id
    data = report(records, by_id, today, profile.get('measurements', []))
    skills = [dict(name=e.name, **ability(records, e.id, today)) for e in by_id.values()]
    skills = sorted((s for s in skills if s['count']), key=lambda s:(-s['count'],s['name']))
    plan = weekly_plan(records, by_id, today, user.get('weekly_goal',3), profile.get('minutes',15))
    return render_template('coach_v3.html', profile=profile, goals=GOALS, plan=plan, data=data, skills=skills, focus=focus(profile)[2], today=today)
