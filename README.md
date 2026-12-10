# 홈핏 메이트 (HomeFit Mate)

공학컴퓨터프로그래밍 기말 프로젝트 · 조: 간장고장고장장 (고의찬, 강군호, 장선민)

키·몸무게(BMI)와 운동 경험으로 집에서 할 맨몸운동 루틴을 추천하고, 운동을 쉰 날이 길어질수록 곰 마스코트와 화면이 바뀌는 로컬 웹앱입니다.

## 웹앱 주소 (호스팅)

**https://nimini.pythonanywhere.com** — 휴대폰·PC 브라우저에서 바로 쓸 수 있습니다(회원가입 후 사용).

어떻게 호스팅되어 있나:

| 항목 | 내용 |
|---|---|
| 서버 | [PythonAnywhere](https://www.pythonanywhere.com) 무료 계정 `nimini`의 웹앱 (Python 3, WSGI) |
| 코드 | 서버의 `~/HomeFitMade` 에 이 저장소 **main 브랜치**를 `git clone`, 업데이트는 `git pull origin main` 후 Web 탭의 **Reload** |
| 진입점 | `pythonanywhere_wsgi.py` (서버의 WSGI 설정 파일에 그대로 복사, `USERNAME`만 `nimini`로) |
| 패키지 | 가상환경 `~/.venvs/homefit` 에 `pip install -r requirements.txt` |
| 정적 파일 | Web 탭 Static files: `/static/` → `/home/nimini/HomeFitMade/static` |
| 데이터 저장 | 서버 디스크의 `data/` 폴더(SQLite 계정 DB, 암호화된 프로필·운동 기록). 다시 시작해도 유지되며 Git에는 올라가지 않음 |
| 보안 | HTTPS 강제, 로그인 쿠키는 HTTPS 전용, 비밀번호는 해시, 개인 기록은 Fernet 암호화 |
| 알림 | 웹 푸시(VAPID 키는 서버 `data/`에 자동 생성). GitHub Actions(`.github/workflows/push.yml`)가 15분마다 `/push/tick`을 불러 정한 시각에 알림을 보냄 |
| 홈 화면 앱 | `manifest.webmanifest`와 서비스 워커(`/sw.js`)로 휴대폰 홈 화면에 앱처럼 설치 가능(아이폰은 Safari → 공유 → 홈 화면에 추가) |

설치 순서는 [`docs/DEPLOY.md`](docs/DEPLOY.md)에 있습니다. 로컬에서 실행하려면 아래 "실행"을 따르면 됩니다.

## 실행 (로컬)

[uv](https://docs.astral.sh/uv/)만 있으면 됩니다. 처음 실행할 때 uv가 가상환경과 Flask를 알아서 설치합니다.

```
uv run app.py
```

브라우저에서 http://127.0.0.1:5000 을 엽니다.

테스트:

```
uv run pytest
```

## 핵심 로직은 어디에 있나

| 기능 | 파일 · 함수 |
|---|---|
| BMI 계산·분류 (A-3) | `homefit/logic/body.py` · `bmi()`, `bmi_category()` |
| 루틴 추천·예상 시간 (C-1~C-7) | `homefit/logic/recommend.py` · `build_routine()`, `estimate_minutes()` |
| 칼로리 (E-4) | `homefit/logic/calorie.py` · `kcal_for_items()` |
| 공백 일수·연속 일수·공백 단계 (E-2, E-3, F-1) | `homefit/logic/streak.py` · `gap_days()`, `streak_days()`, `gap_stage()` |
| 난이도 자동 조정 (H-1~H-3) | `homefit/logic/adjust.py` · `next_multiplier()` |

`homefit/logic/`의 파일은 Flask, 파일 입출력, 오늘 날짜를 쓰지 않는 순수 함수입니다. 추천 규칙은 `data/routines.json`의 정답 루틴 15개로 테스트합니다(`tests/test_logic_recommend.py`).

## 폴더

```
app.py                 실행 진입점
homefit/
  logic/               ★ 핵심 로직(순수 함수)
  storage/             JSON 읽기·쓰기(원자적 저장, 손상 파일 복구)
  routes/              화면 전환(홈, 정보 입력, 루틴, 운동·휴식·완료, 기록, 관리자)
  validate.py          시작할 때 exercises.json 검사
templates/, static/    화면(디자인 토큰은 static/css/tokens.css)
data/                  운동 데이터 26개와 출처(SOURCES.md). user.json·records.json은 실행 중 생김
docs/                  아키텍처 설계, 기능명세서
design/                화면 설계 HTML(design/index.html)
research/              운동 데이터 조사·검증 자료
tests/                 pytest
```

자세한 설계는 `docs/architecture.md`에 있습니다.

## 시연 팁

- 홈 주소 뒤에 `?stage=g1`, `g2`, `g3`를 붙이면 운동을 쉰 단계별 화면을 미리 볼 수 있습니다(기록은 바뀌지 않음).
- 홈 주소 뒤에 `?bear=0`~`10`을 붙이면 핏이 11단계(쉰 날짜 1·2·4·…·512일) 그림을 미리 볼 수 있습니다.
- 시범 영상은 정보 입력 화면 오른쪽 위 **관리자**에서 운동별 mp4(50MB 이하)로 올립니다. 영상은 `static/videos/`에 저장되고 Git에는 올라가지 않습니다.

## 계정·성장 확장 2.0

`uv sync` 후 `uv run app.py`. 새 계정에 개인 프로필과 기록을 암호화 저장합니다. 로컬 PC용이며 외부 배포 전 추가 보안 검토가 필요합니다. 홈에서 핏이 성장·퀘스트·코인, 상점에서 꾸미기, 운동 도감에서 선호도 설정을 할 수 있습니다. [설계 및 한계](docs/coach-v2.md).
