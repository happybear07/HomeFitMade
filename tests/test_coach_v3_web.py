"""Integration tests to run in the real repo with its existing pytest fixtures."""

def test_coach_page_and_profile_persistence(user_client):
    c=user_client
    assert c.get('/coach').status_code==200
    response=c.post('/coach',data={'enabled':'yes','goal':'근력 향상','minutes':'15','weight':'70','muscle':'30','fat':'20'},follow_redirects=True)
    assert response.status_code==200
    assert '30.0kg' in response.get_data(as_text=True)
    assert c.get('/routine').status_code==200
    c.post('/setup', data={'height':'176','weight':'70','level':'중급'})
    assert '30.0kg' in c.get('/coach').get_data(as_text=True)
    c.post('/coach',data={'goal':'건강 유지','minutes':'15','clear_measurements':'yes'})
    assert '30.0kg' not in c.get('/coach').get_data(as_text=True)


def test_coach_requires_profile(client):
    assert client.get('/coach').status_code==302
