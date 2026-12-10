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


def test_boss_art_is_emoticon_svg(app, user_client):
    page = user_client.get('/boss').get_data(as_text=True)
    assert 'class="boss-art"' in page and 'data-boss-poke' in page and 'css/boss.css' in page
    from homefit.logic.boss import BOSSES
    with app.test_request_context():
        tpl = app.jinja_env.from_string("{% from '_boss.html' import boss_stage %}{{ boss_stage(b, ko) }}")
        for key, name, *_ in BOSSES:
            html = tpl.render(b={'key': key, 'name': name}, ko=False)
            # 평소·맞을 때·쓰러졌을 때 표정이 모두 들어 있다
            assert f'boss-{key}' in html and 'f-idle' in html and 'f-hurt' in html and 'f-ko' in html
            assert 'is-ko' in tpl.render(b={'key': key, 'name': name}, ko=True)


def test_boss_page_explains_camera_and_manual(user_client):
    page = user_client.get('/boss').get_data(as_text=True)
    assert '카메라로 세요' in page and '직접 기록해요' in page
    assert '푸시업' in page and '스쿼트' in page and '수동 기록으로 바꿀 수 있어요' in page
