"""안드로이드 앱(APK) 안에서 Flask를 띄우는 진입점.  담당: 고의찬

PC에서 `uv run app.py`로 돌던 그 앱을 폰 안에서 그대로 돌린다(C안: Chaquopy).
android/ 앱이 켜질 때 start(files_dir)를 부르고, 돌려받은 포트를 화면(WebView)으로 연다.

- 데이터(계정 DB, 운동 기록, 암호화 키)는 폰 안 앱 전용 폴더(files_dir/data)에만 저장된다.
  앱 전용 폴더라 다른 앱은 읽을 수 없고, 앱을 지우면 함께 지워진다.
- 서버는 127.0.0.1에만 열어서 폰 바깥(와이파이 등)에서는 접속할 수 없다.
- 화면 파일(templates, static)과 운동 데이터는 빌드할 때 homefit_web 패키지로 묶여 들어온다
  (android/app/build.gradle.kts의 stagePython). PC에서 테스트할 때는 저장소 폴더를 그대로 쓴다.
"""
from __future__ import annotations

import shutil
import threading
from pathlib import Path

from werkzeug.serving import make_server

from . import config, create_app

PORT = 18765          # 고정 포트: 껐다 켜도 같은 주소라 로그인 쿠키와 오프라인 저장본이 그대로 남는다
_server = None
_lock = threading.Lock()


def web_root() -> Path:
    """templates·static·data/exercises.json이 있는 폴더."""
    try:
        import homefit_web          # APK 안에서만 있는 패키지
        return Path(homefit_web.__file__).resolve().parent
    except ImportError:
        return config.ROOT


def _bind(app, port: int):
    try:
        return make_server("127.0.0.1", port, app, threaded=True)
    except OSError:                 # 다른 앱이 그 포트를 쓰고 있으면 빈 포트 아무거나
        return make_server("127.0.0.1", 0, app, threaded=True)


def start(files_dir: str, port: int = PORT) -> int:
    """서버를 한 번만 띄우고 포트 번호를 돌려준다. 이미 떠 있으면 그 포트를 돌려준다."""
    global _server
    with _lock:
        if _server is not None:
            return _server.server_port
        root = web_root()
        data_dir = Path(files_dir) / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        # 운동 데이터는 읽기 전용이라 켤 때마다 앱에 든 최신본으로 바꿔 둔다(앱 업데이트 반영)
        shutil.copyfile(root / "data" / config.EXERCISE_FILE, data_dir / config.EXERCISE_FILE)

        config.TEMPLATE_DIR = root / "templates"
        config.STATIC_DIR = root / "static"
        app = create_app({"DATA_DIR": data_dir, "VIDEO_DIR": root / "static" / "videos",
                          "MOBILE_APP": True})
        _server = _bind(app, port)
        threading.Thread(target=_server.serve_forever, name="homefit-server", daemon=True).start()
        return _server.server_port


def stop() -> None:
    """테스트용: 서버를 끈다."""
    global _server
    with _lock:
        if _server is not None:
            _server.shutdown()
            _server.server_close()
            _server = None
