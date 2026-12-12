# 홈핏 메이트 (HomeFit Mate)

공학컴퓨터프로그래밍 기말 프로젝트 · 조: 간장고장고장장 (고의찬, 강군호, 장선민)

키·몸무게(BMI)와 운동 경험으로 집에서 할 맨몸운동 루틴을 추천하는 Flask 웹앱입니다.
마스코트 **핏이**가 운동을 쉰 날이 길어질수록 11단계로 바뀌고 알림으로 찾아오며, 퀘스트·코인·보스 레이드·실시간 대결로 꾸준히 운동하게 돕습니다.
PC 브라우저, 휴대폰 웹(배포), 안드로이드 앱(APK)에서 같은 파이썬 코드가 돕니다.

## 🌐 웹앱 주소 (호스팅)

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

설치 순서는 [`docs/DEPLOY.md`](docs/DEPLOY.md)에 있습니다. 로컬에서 실행하려면 아래 "실행"을 따르면 됩니다. 버전별 변경은 [docs/CHANGELOG.md](docs/CHANGELOG.md)에 있습니다.

## 🚀 실행 (로컬)

[uv](https://docs.astral.sh/uv/)만 있으면 됩니다. 처음 실행할 때 uv가 가상환경과 라이브러리(Flask, cryptography 등)를 알아서 설치합니다.

```
uv run app.py
```

브라우저에서 http://127.0.0.1:5000 을 열고 **새 계정 만들기**로 시작합니다.

- 🔒 이 PC에서만 열립니다(127.0.0.1). 휴대폰에서 쓰려면 아래 **휴대폰에서 쓰기**를 봅니다.
- 👑 이 PC에서 처음 만든 계정이 시범 영상 관리자가 됩니다.

테스트:

```
uv run pytest
node --test tests/js/*.mjs
```

파이썬 테스트 291개, 자바스크립트 테스트 144개(자세 카운터·고스트·라이브 레이드·3D 동작 그림)가 있습니다.

## ✨ 기능 한눈에

| 기능 | 화면 주소 | 담당 |
|---|---|---|
| 🔐 회원가입·로그인, 내 데이터 내보내기·탈퇴 | `/signup`, `/login`, `/account` | 강군호 |
| 📝 키·몸무게·난이도·핏이 고르기 | `/setup` | 고의찬 |
| 🔍 추천 운동 범위표, 점진적 과부하(운동량이 오르내리는 규칙과 내 실제 운동량) | `/setup`의 **추천운동종목 보기**, **점진적 과부하 보기** | 강군호 |
| 🏠 홈: 쉰 날 단계, 연속 기록, 주간 달력, 오늘의 퀘스트 | `/` | 고의찬 |
| 🐻 핏이 11단계(쉰 날짜 1·2·4…512일마다 그림·문구가 바뀜) | `/` | 장선민 |
| 🔔 핏이 알림(정한 시각에 웹 푸시, 홈 화면 아이콘에 쉰 날짜 숫자) | `/account`의 알림 칸 | 장선민 |
| 📋 오늘 루틴 추천, 운동 도감 | `/routine`, `/exercises` | 고의찬 |
| ⏱ 운동·휴식 타이머, 완료·피드백 | `/workout`, `/rest`, `/complete` | 고의찬 |
| 📅 기록 달력(날짜를 누르면 그날 기록) | `/records` | 고의찬 |
| 🛍 핏이 꾸미기 상점, 🛡 연속 기록 보호권, 보스 전리품 | `/shop` | 강군호·고의찬 |
| 🧭 맞춤 코치(체성분·주간 계획) | `/coach` | 강군호 |
| 📷 카메라 능력 평가·카메라 연구소(고스트 대결) | `/assessment`, `/camera-coach` | 강군호 |
| ⚔️ 주간 보스 레이드(라이브 공격·필살기) | `/boss` | 강군호 |
| 🤸 자세 분석 카운터, 푸시업·스쿼트 내기 | `/pose`, `/challenges` | 고의찬 |
| 🥊 실시간 랜덤 대결, 랭킹 | `/battle`, `/ranking` | 고의찬 |
| 🏆 주간 리그(티어) | `/league` | 고의찬 |
| 🎬 운동 시범 영상(3D 마네킹 26개, 소리 없이 자동 반복) | 운동 화면·도감·보스 | 장선민 |
| 🌐 인터넷 배포(PythonAnywhere) | — | 장선민 |
| 📱 안드로이드 앱(APK), 홈 화면 설치(PWA) | — | 고의찬 |
| 🖼 홈 화면 앱 아이콘(반짝이는 핏이), 로그인 1년 유지 | — | 장선민 |

## 🧠 핵심 로직은 어디에 있나

`homefit/logic/`의 파일은 Flask, 파일 입출력, 오늘 날짜를 쓰지 않는 **순수 함수**입니다. 화면(routes)은 요청을 읽어 이 함수를 부르고 결과를 템플릿에 넘기기만 합니다.

| 기능 | 파일 · 함수 | 담당 |
|---|---|---|
| BMI 계산·분류 (A-3) | `logic/body.py` · `bmi()`, `bmi_category()` | 고의찬 |
| 루틴 추천·예상 시간 (C-1~C-7) | `logic/recommend.py` · `build_routine()`, `estimate_minutes()` | 고의찬 |
| 칼로리 (E-4) | `logic/calorie.py` · `kcal_for_items()` | 고의찬 |
| 공백 일수·연속 일수·공백 단계·달력 표시 (E-2, E-3, F-1) | `logic/streak.py` · `gap_days()`, `streak_days()`, `gap_stage()`, `month_marks()` | 고의찬 |
| 난이도 자동 조정 (H-1~H-3) | `logic/adjust.py` · `next_multiplier()` | 고의찬 |
| 핏이 고르기·성장 그림 | `logic/mascot.py` · `pick()`, `body_stage()` | 고의찬 |
| 핏이 11단계·다음 단계까지 남은 날 | `logic/streak.py` · `bear_level()`, `days_to_next_level()`, `logic/mascot.py` · `level_image()` | 장선민 |
| 알림 문구·보낼 사람 고르기 | `push.py` · `message_for()`, `PushStore.due()` | 장선민 |
| 실시간 대결 판정·레이팅 | `logic/battle.py` · `outcome()`, `rating_change()`, `overall_score()` | 고의찬 |
| 푸시업·스쿼트 내기 | `logic/challenge.py` · `outcome()`, `coin_delta()` | 고의찬 |
| 주간 리그 승강 | `logic/league.py` · `standings()`, `settle()` | 고의찬 |
| 퀘스트·레벨·상점·보호권 | `logic/game.py` · `quest_state()`, `buy_error()`, `shield_error()`, `game_view()` | 강군호·고의찬 |
| 주간 보스 레이드 | `logic/boss.py` · `raid_state()` | 강군호 |
| 라이브 레이드 미리보기 | `logic/live_raid.py` · `preview()`, `validate_set()` | 강군호 |
| 맞춤 코치(추세·주간 계획) | `logic/adaptive.py` · `weekly_plan()`, `report()` | 강군호 |
| 카메라 능력 평가 | `logic/assessment.py` · `summarize()`, `effective_level()` | 강군호 |
| 카메라 기록 비교·운동량 상한 | `logic/camera_coach.py` · `comparison()`, `dose_cap()` | 강군호 |
| 추천 범위 미리보기·운동량 비교 | `logic/recommend_preview.py` · `preview_groups()`, `logic/progress_preview.py` · `progress_preview()` | 강군호 |
| 개인 맞춤 루틴·선호도 | `logic/personalize.py` · `personalized_routine()`, `logic/preferences.py` · `rank_score()` | 강군호 |
| 오늘의 동기 문구 | `logic/motivation.py` · `motivation()` | 강군호 |

추천 규칙은 `data/routines.json`의 정답 루틴 15개로 테스트합니다(`tests/test_logic_recommend.py`).

## 🗂 폴더

```
app.py                 실행 진입점 (uv run app.py)
homefit/
  logic/               ★ 핵심 로직(순수 함수)
  storage/             계정 저장소: SQLite(기본) 또는 MongoDB, 신체정보·기록 암호화
  routes/              화면 전환(홈, 루틴, 운동, 기록, 상점, 코치, 카메라, 보스, 대결, 리그, 계정, 관리자)
  context.py           routes가 공통으로 쓰는 짧은 함수(로그인한 계정 저장소, 운동 목록 등)
  config.py            환경변수 → Flask 설정
  security.py          보안 헤더(CSP), 프록시 설정
  mobile.py            안드로이드 앱 안에서 Flask를 띄우는 진입점
  push.py              핏이 알림(웹 푸시): 구독 저장, 알림 문구, /push/tick
templates/, static/    화면(디자인 토큰은 static/css/tokens.css), 시범 영상은 static/videos/
data/                  운동 데이터 26개와 출처(SOURCES.md). 계정 DB와 암호화 키는 실행 중 생김(Git에 안 올림)
android/               안드로이드 앱(APK) 프로젝트
docs/                  설계 문서, 배포·APK 안내, 기능명세서, 버전 기록
design/                화면 설계 HTML, 핏이·보스 그림 원본
research/              운동 데이터 조사·검증 자료
tests/                 pytest, tests/js/ 는 node 테스트
.github/workflows/     push.yml: 15분마다 배포 서버의 /push/tick을 불러 알림을 보냄
```

자세한 구조는 [docs/architecture.md](docs/architecture.md)에 있습니다.

## 💾 데이터는 어디에 저장되나

| 데이터 | 위치 |
|---|---|
| 계정, 키·몸무게, 운동 기록, 코인·아이템 | `data/accounts.sqlite3` (신체정보·기록은 `data/account_data.key`로 암호화) |
| 같은 데이터를 서버 DB에 둘 때 | 환경변수 `MONGODB_URI`가 있으면 MongoDB(Atlas) 사용 |
| 핏이 알림 구독·받을 시각 | `data/push.sqlite3`, 알림 서명 키 `data/vapid_private.pem` (처음 실행할 때 생김) |
| 운동 데이터 | `data/exercises.json` (읽기 전용) |
| 카메라 영상 | 저장하지 않음. 브라우저 안에서 분석하고 숫자만 저장 |

`data/accounts.sqlite3`, `push.sqlite3`, `account_data.key`, `vapid_private.pem`, `secret_key`는 Git에 올리지 않습니다. 키 파일을 잃으면 암호화된 기록을 다시 열 수 없습니다.

## 📱 휴대폰에서 쓰기

| 방법 | 안내 |
|---|---|
| 📦 안드로이드 앱(APK, v1.8.2) — 폰 안에서 파이썬 앱이 그대로 돎, 인터넷 없이도 됨 | [docs/android.md](docs/android.md) |
| 🌐 PythonAnywhere에 올려 고정 주소로 접속 | [docs/DEPLOY.md](docs/DEPLOY.md) |
| ☁️ Render + MongoDB Atlas | [docs/DEPLOY-render.md](docs/DEPLOY-render.md) |

## 🎬 시연 팁

- 📋 **루틴 추천:** 오늘의 루틴(`/routine`) 맨 위 **왜 이 루틴인가요?** 카드에 BMI·운동 경험·횟수 조절 근거가 나오고, 운동마다 최근 28일 **능력 점수**가 붙습니다. **`/routine/compare`** 에서 키·몸무게·경험이 다른 세 사람의 추천 루틴을 나란히 비교할 수 있습니다(값을 바꿔 [다시 추천], 기록은 바뀌지 않음).
- 🐻 운동을 며칠 쉬었다가 끝내면 완료 화면에 **핏이가 다시 웃는 모습**(운동 전 단계 → 0단계)이 나옵니다.
- 🐻 홈 주소 뒤에 `?bear=0`~`10`을 붙이면 핏이 11단계를, `?stage=g1`, `g2`, `g3`를 붙이면 화면 색 단계를 미리 볼 수 있습니다(기록은 바뀌지 않음).
- 🔔 알림은 `/account`에서 켜고 **테스트 알림 보내기**로 바로 확인합니다(`uv run app.py`에서도 됨). 정해진 시각 알림은 GitHub Actions가 배포 서버를 부를 때만 옵니다.
- 📅 기록 달력에서 날짜를 누르면 그날 한 운동·세트·시간이 아래에 나옵니다.
- 🛡 어제 운동을 못 했으면 홈에 뜨는 보호권 카드로 연속 기록을 지킬 수 있습니다(코인 50, 한 주에 한 번).
- 🎬 시범 영상은 장선민이 만든 3D 마네킹 영상 26개가 저장소에 들어 있습니다. 관리자 화면(`/admin/videos`)에서 운동별 mp4로 바꿀 수 있습니다.
- 🔒 코인은 운동해서만 생기고, 결제·뽑기는 없으며, 대결·리그 순위에는 영향을 주지 않습니다.

## 🔕 알림 자동 실행 끄기 (시연이 끝난 뒤)

`.github/workflows/push.yml`이 15분마다 배포 서버의 `/push/tick`을 불러 알림을 보냅니다. 시연이 끝나면 아래 중 하나로 끕니다.

1. **GitHub 화면에서 끄기(권장, 언제든 다시 켤 수 있음):** 저장소 **Actions** 탭 → 왼쪽 **핏이 알림 보내기** → 오른쪽 위 **⋯** → **Disable workflow**. 다시 켤 때는 같은 자리에서 **Enable workflow**.
2. **파일로 끄기:** `.github/workflows/push.yml`에서 `schedule:`과 그 아래 `- cron: ...` 두 줄을 지우고 main에 합칩니다. 수동 실행(`workflow_dispatch`)만 남습니다.

참고: GitHub은 저장소에 60일 동안 활동이 없으면 예약 실행을 저절로 멈춥니다. 서버(PythonAnywhere) 쪽 알림을 완전히 멈추려면 각자 `/account`에서 **알림 끄기**를 누르면 됩니다.
