"""배포용 보안 설정: 프록시 헤더, 보안 헤더(CSP·HSTS), 헬스 체크, 관리자 지정 명령."""
from __future__ import annotations

import click
from flask import Flask, request
from werkzeug.middleware.proxy_fix import ProxyFix

# 자세 분석(MediaPipe)은 jsdelivr에서 스크립트·wasm을, Google 저장소에서 모델 파일을 받는다.
MEDIAPIPE_SCRIPT = "https://cdn.jsdelivr.net"
MEDIAPIPE_MODEL = "https://storage.googleapis.com"

CSP = "; ".join([
    "default-src 'self'",
    f"script-src 'self' {MEDIAPIPE_SCRIPT} 'wasm-unsafe-eval'",
    "style-src 'self' 'unsafe-inline'",          # 템플릿의 style="..." 속성 때문에 필요(스크립트와 달리 실행되지 않음)
    "img-src 'self' data: blob:",
    "media-src 'self' blob:",
    f"connect-src 'self' {MEDIAPIPE_SCRIPT} {MEDIAPIPE_MODEL}",
    "worker-src 'self' blob:",
    "font-src 'self' data:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])


def register(app: Flask) -> None:
    hops = int(app.config.get("TRUST_PROXY") or 0)
    if hops:
        # Render 같은 앞단 프록시가 붙여 주는 실제 접속 IP와 https 여부를 믿는다(그 단계 수만큼만).
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops, x_proto=hops, x_host=hops)

    @app.after_request
    def _security_headers(response):
        response.headers.setdefault("Content-Security-Policy", CSP)
        response.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(), geolocation=()")
        if app.config.get("PRODUCTION") and request.is_secure:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        return response

    @app.get("/healthz")
    def healthz():
        """배포 서비스(Render)가 앱이 살아 있는지 확인하는 주소."""
        return {"ok": True}

    @app.cli.command("grant-admin")
    @click.argument("username")
    @click.option("--revoke", is_flag=True, help="관리자 권한을 뺀다")
    def grant_admin(username, revoke):
        """아이디에 영상 관리자 권한을 준다. 예: uv run flask --app app grant-admin myid"""
        ok = app.extensions["homefit_accounts"].set_admin(username, not revoke)
        click.echo(("권한을 바꿨어요: " if ok else "그런 아이디가 없어요: ") + username)
