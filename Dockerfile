# 홈핏 메이트 배포용 이미지 (Render 무료 웹 서비스에서 씀)
# 로컬 실행은 지금처럼 `uv run app.py` 하나면 되고, 이 파일은 배포 서버만 쓴다.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    APP_ENV=production \
    PORT=10000

WORKDIR /app

# 1) 의존성만 먼저 설치한다(코드만 바뀌면 이 층은 캐시를 다시 쓴다). uv.lock 버전 그대로 설치.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

# 2) 앱 코드
COPY . .

# 관리자가 아닌 사용자로 실행한다. 쓰기는 data/ 와 static/videos/ 만.
RUN useradd --create-home --uid 10001 homefit \
 && mkdir -p data static/videos \
 && chown -R homefit data static/videos
USER homefit

EXPOSE 10000
# 워커 2개 × 스레드 4개: 무료 서버 메모리(512MB) 안에서 동시 요청을 받는다.
CMD ["sh", "-c", "exec /app/.venv/bin/gunicorn app:app --bind 0.0.0.0:${PORT} --workers 2 --threads 4 --timeout 60 --access-logfile -"]
