"""v1.7.2: 팀원이 만든 화면(맞춤 코치·카메라 연구소·능력 평가·완료)이 앱 디자인 부품을 쓰는지 확인."""


def test_coach_page_uses_app_controls(user_client):
    page = user_client.get('/coach').get_data(as_text=True)
    assert 'css/coach.css' in page and 'class="cx-switch"' in page and 'class="cx-week"' in page
    assert '<select' not in page                      # 기본 선택 상자 대신 알약 버튼
    assert 'name="goal" value="근력 향상"' in page and 'name="minutes" value="20"' in page
    assert '맞춤 코치 3.0' not in page


def test_camera_lab_switch_saves_without_inline_script(user_client):
    page = user_client.get('/camera-coach').get_data(as_text=True)
    assert 'data-autosubmit' in page and 'onchange=' not in page   # CSP: 인라인 스크립트 금지
    assert page.count('img/setup/') == 5


def test_assessment_steps_have_pictures_not_numbers(user_client):
    page = user_client.get('/assessment').get_data(as_text=True)
    import re
    assert len(re.findall(r'class="cx-step[ "]', page)) == 3 and '1. 푸시업' not in page


def test_home_coach_entry_is_a_row(user_client):
    page = user_client.get('/').get_data(as_text=True)
    assert 'class="card cx-entry"' in page and 'hf-link' not in page
