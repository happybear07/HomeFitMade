"""routes에서 저장소를 꺼내 쓰는 짧은 함수들."""
from __future__ import annotations

from pathlib import Path

from flask import current_app, url_for, g, abort

from .logic.body import bmi
from .storage import ExerciseRepo, RecordRepo, UserRepo


def _h():
    return current_app.extensions["homefit"]


def exercises() -> ExerciseRepo:
    return _h().exercises


def users() -> UserRepo:
    if current_app.testing and current_app.config.get('LEGACY_TEST_MODE'):
        return _h().users
    account = g.get('account')
    if not account: abort(401)
    return current_app.extensions['homefit_accounts'].user_repo(account['id'])


def records() -> RecordRepo:
    if current_app.testing and current_app.config.get('LEGACY_TEST_MODE'):
        return _h().records
    account = g.get('account')
    if not account: abort(401)
    return current_app.extensions['homefit_accounts'].record_repo(account['id'])


def part_map() -> dict[str, str]:
    """운동 id → 부위(상체·하체·코어). 퀘스트·보스·코인 계산이 같이 쓴다."""
    return {e.id: e.part for e in exercises().all}


def account_store():
    """로그인한 계정 저장소(SQLite 또는 MongoDB). 로그인 전이거나 예전 테스트 모드면 None.
    리그·랭크·보호권처럼 계정에만 있는 기능은 이 값이 있을 때만 쓴다."""
    store = current_app.extensions.get('homefit_accounts')
    if not g.get('account') or store is None or current_app.config.get('LEGACY_TEST_MODE'):
        return None
    return store


def shields() -> set:
    """연속 기록 보호권을 쓴 날짜(v1.8.0). 계정 저장소가 없으면 빈 집합."""
    store = account_store()
    return store.shields(g.account['id']) if store else set()


def video_path(exercise_id: str) -> Path:
    """시범 영상 경로는 규칙으로 정한다: static/videos/{운동 id}.mp4 (exercises.json은 고치지 않는다)."""
    return _h().video_dir / f"{exercise_id}.mp4"


def video_url(exercise_id: str) -> str | None:
    if not video_path(exercise_id).exists():
        return None
    return url_for("admin.video_file", exercise_id=exercise_id)


def user_bmi(user: dict) -> float:
    return bmi(user["height_cm"], user["weight_kg"])


def video_is_sample(exercise_id: str) -> bool:
    import hashlib, json
    path=video_path(exercise_id)
    manifest=path.parent / '.homefit_samples.json'
    try:
        meta=json.loads(manifest.read_text(encoding='utf-8')).get(exercise_id,{})
        return path.stat().st_size==meta.get('size') and hashlib.sha256(path.read_bytes()).hexdigest()==meta.get('sha256')
    except (OSError, ValueError, AttributeError):
        return False
