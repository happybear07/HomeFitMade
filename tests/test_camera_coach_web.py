"""Integration tests run on the actual app fixture, not a live account."""
from homefit.routes import camera_coach


def test_private_measurement_and_ghost(user_client):
    c=user_client
    assert c.get('/camera-coach').status_code==200
    assert c.get('/camera-coach/start/pushup').status_code==200
    with c.session_transaction() as s:
        token=s['camera_attempt']['token']
    data={'attempt_token':token,'exercise':'pushup','source':'camera','reps':'5','good_reps':'4',
          'partial_reps':'0','form_score':'80','duration_sec':'30','finish_reason':'timeout',
          'trace_ms':'[3000,7000,12000,22000]'}
    assert c.post('/camera-coach/result',data=data).status_code==200
    assert c.post('/camera-coach/result',data=data).status_code==302
    assert '정자세 4회' in c.get('/camera-coach').get_data(as_text=True)
    page=c.get('/camera-coach/start/pushup?ghost=1').get_data(as_text=True)
    assert 'data-ghost="1"' in page and '22000' in page
    c.post('/setup',data={'height':'176','weight':'70','level':'중급'})
    assert '정자세 4회' in c.get('/camera-coach').get_data(as_text=True)
    c.post('/camera-coach/settings',data={'clear':'yes'})
    assert '정자세 4회' not in c.get('/camera-coach').get_data(as_text=True)


def test_no_profile(client):
    assert client.get('/camera-coach').status_code==302
