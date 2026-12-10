from datetime import date
import pytest
from homefit.logic.personalize import personalized_routine, LOAD_REGIONS, REGIONS, item_seconds
from homefit.logic.recommend import build_routine

PW='Strong-test-password!'

@pytest.fixture
def secure_app(app):
    # The existing 89 tests use the legacy test harness; actual app default is authenticated.
    app.config['LEGACY_TEST_MODE']=False
    return app

def token(client,path='/login'):
    client.get(path)
    with client.session_transaction() as sess:return sess['_csrf']

def post(client,path,data=None):
    with client.session_transaction() as sess: csrf=sess['_csrf']
    return client.post(path,data={**(data or {}),'_csrf':csrf})

def signup(client,name):
    token(client,'/signup')
    return post(client,'/signup',{'username':name,'password':PW,'confirm':PW})

def profile(client,weight='70'):
    return post(client,'/setup',{'height':'175','weight':weight,'level':'중급','weekly_goal':'3'})

def test_auth_required_and_csrf(secure_app):
    c=secure_app.test_client()
    assert c.get('/').headers['Location'].endswith('/login')
    assert c.post('/signup',data={'username':'alpha','password':PW,'confirm':PW}).status_code==400
    assert signup(c,'alpha').status_code==302
    assert c.get('/').headers['Location'].endswith('/setup')
    assert profile(c).status_code==302
    assert c.get('/').status_code==200
    assert c.get('/').headers['Cache-Control']=='no-store'
    assert c.post('/logout').status_code==400
    post(c,'/logout');assert c.get('/records').headers['Location'].endswith('/login')

def test_separate_clients_and_admin(secure_app):
    a=secure_app.test_client();b=secure_app.test_client()
    signup(a,'alpha');profile(a,'71')
    signup(b,'beta');profile(b,'92')
    assert a.get('/account/export').json['profile']['weight_kg']==71
    assert b.get('/account/export').json['profile']['weight_kg']==92
    assert a.get('/admin/videos').status_code==200
    assert b.get('/admin/videos').status_code==403
    assert b.get('/exercises').status_code==200

def test_workout_and_shop_end_to_end(secure_app):
    c=secure_app.test_client();signup(c,'alpha');profile(c)
    page=c.get('/shop').get_data(as_text=True)
    assert '성장 미리보기' in page and '핏이 꾸미기' in page
    assert post(c,'/workout/start',{'part':'전신'}).status_code==302
    for _ in range(100):
        r=post(c,'/workout/set-done')
        if r.headers['Location'].endswith('/complete'):break
    else:pytest.fail('운동 완료 안 됨')
    assert c.get('/complete').status_code==200
    dex=c.get('/exercises').get_data(as_text=True)                          # 해 본 운동은 도감에 색이 채워진다
    assert 'class="dex-cell is-seen"' in dex and '0</b> / 26 발견' not in dex
    home=c.get('/').get_data(as_text=True)
    assert '50 XP' in home and '10 C' in home and '35 C' not in home
    for q in ('diet','run','run','balance'):                               # 식단·러닝 직접 체크(두 번 눌러도 한 번)
        assert post(c,'/quest/check',{'quest':q}).headers['Location'].endswith('/#quests')
    home=c.get('/').get_data(as_text=True)
    assert '35 C' in home and 'class="qx-btn"' not in home
    assert c.get('/account/export').json['habit_checks'][0][1]=='diet'
    assert post(c,'/shop/buy',{'sku':'mint_band'}).status_code==302
    assert post(c,'/shop/equip',{'sku':'mint_band'}).status_code==302
    assert c.get('/account/export').json['owned']==['mint_band']
    assert c.get('/account/export').json['equipped']=={'head':'mint_band'}
    post(c,'/shop/buy',{'sku':'mint_band'})
    assert c.get('/account/export').json['spent']==30
    assert c.get('/shop').status_code==200
    assert len(c.get('/account/export').json['records'])==1

def test_preference_persists_and_changes_routine(secure_app):
    c=secure_app.test_client();signup(c,'alpha');profile(c)
    assert post(c,'/exercises/preference',{'exercise_id':'push_up','value':'avoid'}).status_code==302
    assert 'push_up' in c.get('/account/export').json['profile']['avoided']
    assert c.get('/routine?mode=다양하게').status_code==200
    post(c,'/workout/start',{'part':'전신','mode':'다양하게'})
    with c.session_transaction() as sess:assert 'push_up' not in [i['id'] for i in sess['workout']['items']]
    profile(c)
    assert 'push_up' in c.get('/account/export').json['profile']['avoided']

def test_delete_requires_password_and_cascades(secure_app):
    c=secure_app.test_client();signup(c,'alpha');profile(c)
    assert post(c,'/account/delete',{'password':'incorrect-pass','confirm':'DELETE'}).status_code==302
    assert c.get('/account/export').status_code==200
    assert post(c,'/account/delete',{'password':PW,'confirm':'DELETE'}).headers['Location'].endswith('/login')
    assert c.get('/account/export').headers['Location'].endswith('/login')
    signup(c,'alpha');assert c.get('/account/export').json['profile'] is None

def test_personalized_respects_favorites_and_avoid(exercises):
    r,_=personalized_routine('중급',23,exercises,preferred=['prone_y_t_raise'],avoided=['push_up'],mode='다양하게',minutes=15)
    ids=[i.id for i in r.items]
    assert 'push_up' not in ids and 'prone_y_t_raise' in ids
    assert sum(map(item_seconds,r.items))<=900
    r,_=personalized_routine('고급',29,exercises,preferred=['clap_push_up'],mode='다양하게')
    by_id={e.id:e for e in exercises}
    assert all(not by_id[i.id].is_high_load for i in r.items)
