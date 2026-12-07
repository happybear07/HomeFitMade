"""PythonAnywhere용 WSGI 진입점.

PythonAnywhere의 Web 탭 → "WSGI configuration file" 링크를 열고,
안의 내용을 모두 지운 뒤 이 파일 내용을 붙여 넣는다.
USERNAME 을 본인 PythonAnywhere 아이디로 바꾼다.

데이터(계정 DB, 운동 기록, 암호화 키)는 서버의 PROJECT_DIR/data/ 에 파일로 저장되므로
웹앱을 다시 시작(Reload)해도 사라지지 않는다.
"""
import sys

USERNAME = "your-username"   # ← 본인 PythonAnywhere 아이디로 바꾸기
PROJECT_DIR = f"/home/{USERNAME}/HomeFitMade"

if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from homefit import create_app  # noqa: E402

application = create_app()
# PythonAnywhere는 https 로 서비스되므로 로그인 쿠키를 https 에서만 보내게 한다.
application.config["SESSION_COOKIE_SECURE"] = True
