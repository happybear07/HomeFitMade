from homefit import context as ctx
from homefit.clock import today


def test_boss_visible_and_private_profile(user_client):
    page=user_client.get('/boss')
    assert page.status_code==200 and '주간 보스 레이드' in page.get_data(as_text=True)
    assert '주간 보스 레이드' in user_client.get('/').get_data(as_text=True)


def test_raid_record_visible(app,user_client):
    with app.app_context():
        ctx.records().append({'id':'raid-test','date':today().isoformat(),'completed':True,'boss_eligible':True,
                              'items':[{'id':'bodyweight_squat','sets_done':1,'sets_planned':1,'skipped':False,
                                        'unit':'회','reps':10,'rest_sec':60}], 'minutes':1.5})
    page=user_client.get('/boss').get_data(as_text=True)
    assert '오늘 피해량' in page


def test_boss_art_assets(user_client):
    page = user_client.get('/boss').get_data(as_text=True)
    assert '/static/img/boss/' in page
    for name in ('golem', 'dragon', 'slime', 'fire'):
        res = user_client.get(f'/static/img/boss/{name}.webp')
        assert res.status_code == 200
        assert res.data[:4] == b'RIFF' and res.data[8:12] == b'WEBP'
