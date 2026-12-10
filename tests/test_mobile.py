"""APK 안에서 쓰는 진입점(homefit/mobile.py)을 PC에서 확인한다."""
import json
import urllib.request

from homefit import mobile


def test_mobile_server_keeps_data_in_app_folder(tmp_path):
    port = mobile.start(str(tmp_path), port=0)
    try:
        assert mobile.start(str(tmp_path), port=0) == port            # 두 번 불러도 서버는 하나
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=5) as r:
            assert json.loads(r.read()) == {"ok": True}
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/static/img/exercise/push_up.webp", timeout=5) as r:
            assert r.headers["Content-Type"] == "image/webp"
        data = tmp_path / "data"
        assert (data / "exercises.json").exists()                     # 운동 데이터 복사본
        assert (data / "accounts.sqlite3").exists()                   # 계정 DB도 앱 폴더 안에
    finally:
        mobile.stop()


def test_login_page_says_data_stays_on_phone(tmp_path):
    from homefit import create_app
    import shutil
    shutil.copy("data/exercises.json", tmp_path)
    phone = create_app({"DATA_DIR": tmp_path, "TESTING": True, "MOBILE_APP": True}).test_client()
    assert "이 폰 안에만 저장돼요" in phone.get("/login").get_data(as_text=True)
    pc = create_app({"DATA_DIR": tmp_path, "TESTING": True}).test_client()
    assert "이 PC의 로컬 데이터베이스에 저장돼요" in pc.get("/login").get_data(as_text=True)
