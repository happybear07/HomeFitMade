"""PythonAnywhere 배포 설정 검사: WSGI 진입점이 넘기는 설정과 인터넷 배포의 관리자 규칙."""
from pathlib import Path

import pytest

import homefit

ROOT = Path(__file__).resolve().parent.parent
PW = 'Strong-test-password!'


def signup(client, name):
    client.get('/signup')
    with client.session_transaction() as sess:
        csrf = sess['_csrf']
    return client.post('/signup', data={'username': name, 'password': PW, 'confirm': PW, '_csrf': csrf})


def test_wsgi_entry_sets_production_options(monkeypatch):
    seen = {}
    monkeypatch.setattr(homefit, 'create_app', lambda overrides=None: seen.update(overrides or {}) or 'APP')
    scope = {'__name__': 'pythonanywhere_wsgi'}
    exec(compile((ROOT / 'pythonanywhere_wsgi.py').read_text(encoding='utf-8'), 'pythonanywhere_wsgi.py', 'exec'), scope)
    assert scope['application'] == 'APP'
    assert seen == {'SESSION_COOKIE_SECURE': True, 'LOCAL_ADMIN_SIGNUP': False}


@pytest.mark.parametrize('local_admin, expected', [(True, 1), (False, 0)])
def test_first_local_signup_admin_only_when_allowed(app, local_admin, expected):
    app.config.update(LEGACY_TEST_MODE=False, LOCAL_ADMIN_SIGNUP=local_admin)
    client = app.test_client()          # 테스트 클라이언트의 접속 주소는 127.0.0.1
    assert signup(client, 'first').status_code == 302
    account = app.extensions['homefit_accounts'].account(1)
    assert account['admin'] == expected
    assert client.get('/admin/videos').status_code == (200 if expected else 403)


@pytest.mark.parametrize('local_admin, shown, hidden', [
    (True, '이 PC의 로컬 데이터베이스', '웹사이트의 서버'),
    (False, '웹사이트의 서버', '이 PC의 로컬 데이터베이스'),
])
def test_auth_notice_matches_deployment(app, local_admin, shown, hidden):
    app.config.update(LEGACY_TEST_MODE=False, LOCAL_ADMIN_SIGNUP=local_admin)
    page = app.test_client().get('/signup').get_data(as_text=True)
    assert shown in page and hidden not in page
    assert ('관리자 권한' in page) is local_admin
