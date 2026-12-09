import json


def measure(c, exercise, count):
    page=c.get(f'/camera-coach/start/{exercise}?assessment=1')
    assert page.status_code==200
    with c.session_transaction() as s: token=s['camera_attempt']['token']
    return c.post('/camera-coach/result', data=dict(attempt_token=token, exercise=exercise,
        source='camera', reps=str(count), good_reps=str(count), partial_reps='0',
        form_score='100', duration_sec='30', finish_reason='timeout',
        trace_ms=json.dumps([1500*(i+1) for i in range(count)])))


def test_first_setup_and_optional_skip(client):
    res=client.post('/setup',data={'height':'175','weight':'70','level':'중급'})
    assert res.headers['Location'].endswith('/assessment')
    assert client.get('/assessment').status_code==200
    assert client.post('/assessment',data={'action':'skip'}).headers['Location'].endswith('/')
    assert client.get('/').status_code==200


def test_sequence_and_routine_integration(user_client):
    c=user_client
    assert c.post('/assessment',data={'action':'begin'}).status_code==302
    assert c.get('/camera-coach/start/squat?assessment=1').status_code==302
    assert c.post('/assessment',data={'action':'apply'}).headers['Location'].endswith('/assessment')
    for exercise,count in [('pushup',7),('squat',16),('leg_raise',3)]:
        assert measure(c,exercise,count).headers['Location'].endswith('/assessment')
    page=c.get('/assessment').get_data(as_text=True)
    assert '종합 권장 단계: 초급' in page
    assert c.post('/assessment',data={'action':'apply'}).headers['Location'].endswith('/')
    page=c.get('/routine',query_string={'part':'코어'}).get_data(as_text=True)
    assert '카메라 초기 평가와 운동 경험을 참고한 코어 추천 단계: 초급' in page
    c.post('/workout/start',data={'part':'코어'})
    with c.session_transaction() as s:
        assert s['workout']['level']=='초급' and s['workout']['personalized']
    c.post('/assessment',data={'action':'disable'})
    assert '카메라 초기 평가와 운동 경험' not in c.get('/routine').get_data(as_text=True)
    c.post('/camera-coach/settings',data={'clear':'yes'})
    assert '저장된 평가 결과' not in c.get('/assessment').get_data(as_text=True)
