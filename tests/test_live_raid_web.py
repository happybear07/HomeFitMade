from homefit import context as ctx
from homefit.logic.live_raid import step_key


def test_live_raid_manual_set_and_stop(app,user_client):
    res=user_client.post('/workout/start',data={'raid':'1','part':'하체','minutes':'10','effort':'가볍게'})
    assert res.status_code==302
    page=user_client.get('/workout?manual=1')
    assert page.status_code==200 and 'LIVE BOSS BATTLE' in page.get_data(as_text=True)
    with user_client.session_transaction() as sess:
        state=sess['workout'];key=step_key(state)
    bad=user_client.post('/workout/set-done',data={'raid_step':'old','raid_mode':'manual'})
    assert bad.status_code==302
    with user_client.session_transaction() as sess: assert sum(sess['workout']['done'])==0
    res=user_client.post('/workout/set-done',data={'raid_step':key,'raid_mode':'manual'})
    assert res.status_code==302
    with user_client.session_transaction() as sess:
        s=sess.get('workout')
        if s: key2=step_key(s)
    if s:
        assert sum(s['done'])==1
        user_client.post('/workout/set-done',data={'raid_step':key,'raid_mode':'manual'})
        with user_client.session_transaction() as sess: assert sum(sess['workout']['done'])==1
        user_client.post('/workout/stop',data={'raid_step':key2})
    assert user_client.get('/boss/result').status_code==200
    with app.app_context():
        records=ctx.records().all()
        assert len(records)==1 and records[0]['boss_live']
        assert sum(i['sets_done'] for i in records[0]['items'])==1


def test_normal_workout_unchanged(user_client):
    user_client.post('/workout/start',data={'part':'전신'})
    page=user_client.get('/workout').get_data(as_text=True)
    assert 'LIVE BOSS BATTLE' not in page
    assert user_client.post('/workout/set-done').status_code==302


def test_camera_goal_submission_and_result(app,user_client):
    user_client.post('/workout/start',data={'raid':'1','part':'하체','minutes':'10','effort':'가볍게'})
    with user_client.session_transaction() as sess:
        s=sess['workout'];s.update(items=[dict(id='bodyweight_squat',unit='회',reps=5,sets=1,rest_sec=60)],i=0,set=1,done=[0],skipped=[])
        sess['workout']=s;key=step_key(s)
    page=user_client.get('/workout').get_data(as_text=True)
    assert 'data-raid-goal="5"' in page and 'pose-result' in page
    form=dict(raid_step=key,raid_mode='camera',exercise='squat',source='camera',reps='5',good_reps='4',partial_reps='0',form_score='80',duration_sec='15')
    user_client.post('/workout/set-done',data=form)
    with user_client.session_transaction() as sess: assert sess['workout']['done']==[0]
    res=user_client.post('/workout/set-done',data={**form,'good_reps':'5','form_score':'100'})
    assert res.headers['Location'].endswith('/boss/result')
    assert user_client.get('/boss/result').status_code==200
    with app.app_context():
        r=ctx.records().all()[0];assert r['completed'] and r['boss_live'] and r['items'][0]['sets_done']==1


def test_raid_can_start_after_150_and_rematch_is_private(app,user_client):
    from homefit.clock import today
    from homefit.logic.boss import raid_state
    day=today()
    with app.app_context():
        parts={e.id:e.part for e in ctx.exercises().all}
        def add(k):
            ctx.records().append(dict(id=f'uncapped-{k}',date=day.isoformat(),completed=True,
                boss_eligible=True,boss_live=True,minutes=5,
                items=[dict(id='bodyweight_squat',unit='회',reps=10,rest_sec=60,
                            sets_done=3,sets_planned=3,skipped=False)]))
        for k in range(6): add(k)
        raid=raid_state(ctx.records().all(),day,parts)
        assert raid['today_damage']>150 and not raid['defeated']
    assert '레이드 전투 시작' in user_client.get('/boss').get_data(as_text=True)
    user_client.post('/workout/start',data={'raid':'1','part':'하체','minutes':'10','effort':'가볍게'})
    with user_client.session_transaction() as sess:
        state=sess['workout']; assert not state['raid_practice']; key=step_key(state)
    user_client.post('/workout/stop',data={'raid_step':key})
    with app.app_context():
        for k in range(6,20): add(k)
        records=ctx.records().all()
        assert raid_state(records,day,parts)['defeated']
        before=len(records)
    assert '다시 대결하기' in user_client.get('/boss').get_data(as_text=True)
    user_client.post('/workout/start',data={'raid':'1','part':'하체','minutes':'10','effort':'가볍게'})
    with user_client.session_transaction() as sess:
        state=sess['workout']; assert state['raid_practice']; key=step_key(state)
    assert '재대결 · 기록 및 보상 없음' in user_client.get('/workout?manual=1').get_data(as_text=True)
    user_client.post('/workout/set-done',data={'raid_step':key,'raid_mode':'manual'})
    with user_client.session_transaction() as sess:
        state=sess.get('workout'); key=step_key(state) if state else None
    if key: user_client.post('/workout/stop',data={'raid_step':key})
    assert '재대결' in user_client.get('/boss/result').get_data(as_text=True)
    with app.app_context(): assert len(ctx.records().all())==before
