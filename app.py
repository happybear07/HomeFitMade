"""홈핏 메이트 실행 진입점.

실행: uv run app.py  → 브라우저에서 http://127.0.0.1:5000
"""
from homefit import config, create_app

config.load_env_file()   # .env 파일이 있으면 환경 변수로 읽는다(이미 있는 값은 그대로)

app = create_app()

if __name__ == "__main__":
    # use_reloader=False: 리로더가 코드를 두 번 실행해 첫 실행 파일(secret_key)을 두 번 만드는 것을 막는다.
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
