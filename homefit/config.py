"""경로와 상수, 그리고 배포 환경변수. 숫자를 바꿀 일이 있으면 여기만 고친다."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = ROOT / "data"
VIDEO_DIR = ROOT / "static" / "videos"
TEMPLATE_DIR = ROOT / "templates"
STATIC_DIR = ROOT / "static"

EXERCISE_FILE = "exercises.json"   # 읽기 전용
USER_FILE = "user.json"
RECORD_FILE = "records.json"
SECRET_FILE = "secret_key"

MAX_UPLOAD_MB = 50

# 정보 입력 허용 범위 (A-2)
HEIGHT_RANGE = (100, 250)
WEIGHT_RANGE = (20, 300)

TIMEZONE = "Asia/Seoul"   # 운동 날짜·연속 일수는 한국 날짜 기준


def load_env_file(path: Path = ROOT / ".env") -> None:
    """KEY=VALUE 형식의 .env 파일을 읽어 아직 없는 환경변수만 채운다. 파일이 없으면 아무것도 안 한다.

    app.py와 wsgi.py(실행 진입점)에서만 부른다. 테스트는 개발자 PC의 .env에 영향받지 않는다.
    """
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _flag(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def env_settings() -> dict:
    """환경변수 → Flask 설정. 값이 없으면 로컬 PC 기본값(uv run app.py 그대로 동작)."""
    production = os.environ.get("APP_ENV", "local").strip().lower() == "production"
    settings = {
        "APP_ENV": "production" if production else "local",
        "PRODUCTION": production,
        "TIMEZONE": os.environ.get("APP_TIMEZONE") or TIMEZONE,
        # 로컬: 127.0.0.1에서 만든 첫 계정이 영상 관리자. 배포: 관리자는 ADMIN_USERNAMES로만.
        "LOCAL_ADMIN_SIGNUP": _flag("LOCAL_ADMIN_SIGNUP", not production),
        "ADMIN_USERNAMES": [n.strip().lower() for n in os.environ.get("ADMIN_USERNAMES", "").split(",") if n.strip()],
        # 배포 서버의 디스크는 재시작 때 지워질 수 있어 기본으로 업로드를 막는다.
        "ALLOW_VIDEO_UPLOAD": _flag("ALLOW_VIDEO_UPLOAD", not production),
        "REQUIRE_CONSENT": _flag("REQUIRE_CONSENT", production),
        "SESSION_COOKIE_SECURE": _flag("SESSION_COOKIE_SECURE", production),
        # 앞단 프록시(Render 등) 몇 단계의 X-Forwarded-* 헤더를 믿을지. 0이면 믿지 않는다.
        "TRUST_PROXY": int(os.environ.get("TRUST_PROXY") or (1 if production else 0)),
    }
    for key in ("SECRET_KEY", "DATA_KEY", "MONGODB_URI", "MONGODB_DB"):
        if os.environ.get(key):
            settings[key] = os.environ[key]
    return settings
