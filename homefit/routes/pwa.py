"""홈 화면에 설치하는 웹앱(PWA): 매니페스트와 서비스 워커.

서비스 워커는 /static/ 파일만 저장해 두고, 로그인한 사람의 화면(HTML)은 저장하지 않는다(개인정보 보호).
사이트 전체에서 동작하려면 서비스 워커 파일이 사이트 맨 위 경로(/sw.js)에서 나와야 해서 라우트로 내보낸다.
"""
from flask import Blueprint, current_app, send_from_directory

bp = Blueprint("pwa", __name__)


@bp.get("/manifest.webmanifest")
def manifest():
    resp = send_from_directory(current_app.static_folder, "manifest.webmanifest", mimetype="application/manifest+json")
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@bp.get("/sw.js")
def service_worker():
    resp = send_from_directory(current_app.static_folder, "js/sw.js", mimetype="text/javascript")
    resp.headers["Cache-Control"] = "no-cache"
    resp.headers["Service-Worker-Allowed"] = "/"
    return resp
