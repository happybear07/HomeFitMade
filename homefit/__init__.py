"""앱 조립: 설정 → 데이터 검사 → 저장소 준비 → 블루프린트 등록."""
from __future__ import annotations

import mimetypes
import secrets
from pathlib import Path
from types import SimpleNamespace

from flask import Flask, flash, render_template

from . import config, views
from .storage import ExerciseRepo, RecordRepo, UserRepo, load_json
from .storage import jsonfile
from .validate import validate_exercises


# 윈도우는 레지스트리 설정에 따라 .js를 text/plain으로 보내는 경우가 있다. 그러면 nosniff 헤더 때문에
# 브라우저가 스크립트(타이머, 자세 분석)를 실행하지 않으므로 형식을 직접 정해 둔다.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("image/webp", ".webp")   # 안드로이드(APK) 안의 파이썬은 webp 형식을 모를 수 있다


def _secret_key(data_dir: Path) -> str:
    path = data_dir / config.SECRET_FILE
    if not path.exists():
        data_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip()


def create_app(overrides: dict | None = None) -> Flask:
    """overrides: 테스트에서 DATA_DIR, VIDEO_DIR 등을 임시 폴더로 바꿀 때 쓴다."""
    settings = {"DATA_DIR": config.DATA_DIR, "VIDEO_DIR": config.VIDEO_DIR,
                **config.env_settings(), **(overrides or {})}
    data_dir, video_dir = Path(settings["DATA_DIR"]), Path(settings["VIDEO_DIR"])

    app = Flask(__name__, template_folder=str(config.TEMPLATE_DIR), static_folder=str(config.STATIC_DIR))
    app.config.update(settings)
    app.config["MAX_CONTENT_LENGTH"] = config.MAX_UPLOAD_MB * 1024 * 1024   # 넘으면 Flask가 413을 낸다
    if settings.get("SECRET_KEY"):
        app.secret_key = settings["SECRET_KEY"]
    elif settings.get("PRODUCTION"):
        raise SystemExit("배포 환경에는 SECRET_KEY 환경 변수가 필요해요(docs/DEPLOY-render.md 참고).")
    else:
        app.secret_key = _secret_key(data_dir)

    # 운동 데이터가 틀리면 여기서 멈춘다(NFR-4)
    raw = load_json(data_dir / config.EXERCISE_FILE, None)
    errors = validate_exercises(raw)
    if errors:
        raise SystemExit("exercises.json 검사 실패:\n  - " + "\n  - ".join(errors))

    video_dir.mkdir(parents=True, exist_ok=True)
    app.extensions["homefit"] = SimpleNamespace(
        exercises=ExerciseRepo(raw),
        users=UserRepo(data_dir / config.USER_FILE),
        records=RecordRepo(data_dir / config.RECORD_FILE),
        video_dir=video_dir,
    )

    from . import security
    security.register(app)

    from .routes import account, game
    from . import push
    account.register(app)
    push.register(app)
    game.register(app)
    views.register(app)

    from .routes import admin, battle, home, league, pose, pwa, records, routine, setup, workout, coach, camera_coach, boss
    for bp in (home.bp, setup.bp, routine.bp, workout.bp, records.bp, admin.bp, pose.bp, battle.bp, league.bp, pwa.bp, coach.bp, camera_coach.bp, boss.bp):
        app.register_blueprint(bp)
    home.register(app)   # 탭 아이콘 표정과 앱 아이콘 배지(모든 화면)

    @app.before_request
    def _notice_recovered_files():
        while jsonfile.recovered:
            broken = jsonfile.recovered.pop()
            flash(f"저장 파일이 손상돼 새로 시작했어요. 원래 파일은 {broken.name}로 옮겨 두었어요.", "error")

    # 브라우저 기본 오류 글자 대신 앱 화면으로 보여 준다(413은 routes/admin이 따로 처리)
    error_pages = {
        400: ("요청을 처리하지 못했어요", "화면을 새로고침한 뒤 다시 시도해 주세요."),
        403: ("이 화면은 열 수 없어요", "관리자만 쓸 수 있는 화면이에요."),
        404: ("페이지를 찾을 수 없어요", "주소를 다시 확인해 주세요."),
        405: ("이 방법으로는 열 수 없어요", "홈에서 다시 시작해 주세요."),
    }

    def _error_page(e):
        title, body = error_pages[e.code]
        return render_template("message.html", title=title, body=body), e.code

    for code in error_pages:
        app.register_error_handler(code, _error_page)

    @app.errorhandler(500)
    def _server_error(e):
        app.logger.exception("처리하지 못한 오류")
        return render_template("message.html", title="문제가 생겼어요",
                               body="잠시 후 다시 시도해 주세요. 기록은 지워지지 않았어요."), 500

    return app
