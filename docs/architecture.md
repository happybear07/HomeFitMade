# 홈핏 메이트 아키텍처 · 구현 구조 (v1.9.0)

- 고친 날: 2026-12-10 (처음 설계 v0.1: 2026-11-23)
- 기준 코드: `gochan/v1.9.0` 브랜치 (팀 `main` PR #5까지 + 강군호 `feature/recommend-preview` + 의찬의 스타일 점검·리팩터링)
- 기준 문서: 기능명세서 v0.1(`docs/홈핏메이트_기능명세서_v0.1.docx`), 운동 데이터(`data/exercises.json` 26개, `routines.json`, `SOURCES.md`, 검증 보고서 `research/data_verification.md`)
- 읽는 사람: 팀원 3명. 기능 ID(A-1, C-3 등)는 기능명세서와 같다.
- 버전별 변경은 [CHANGELOG.md](CHANGELOG.md)에 있다.

---

## 0. 한 장 요약

| 결정 | 내용 | 이유 |
|---|---|---|
| 실행 | `uv run app.py` 한 줄. 의존성은 `pyproject.toml` 하나에 선언 | 교수님 조건 |
| 구조 | **routes(화면 전환) → logic(순수 함수) / storage(저장)** 3층 | 핵심 로직 위치를 누구나 설명할 수 있게 |
| 핵심 로직 | `homefit/logic/` 아래 20개 파일(+ 반올림 도우미 `util.py`). Flask·파일·오늘 날짜를 쓰지 않는 순수 함수 | 테스트가 쉽고, "추천은 어디 있어?"에 파일 하나로 답할 수 있음 |
| 계정 | 여러 사람이 각자 계정으로 씀. 비밀번호는 scrypt 해시, 신체정보·기록은 Fernet 암호화 | 건강 정보라서 |
| 저장 | 기본은 SQLite(`data/accounts.sqlite3`). `MONGODB_URI`가 있으면 MongoDB. 두 저장소는 같은 함수 이름을 가짐 | 로컬은 설치 없이, 배포는 서버 DB로 |
| 운동 데이터 | `exercises.json`은 읽기 전용 | 정리한 운동 데이터를 앱이 망가뜨리지 않게 |
| 진행 상태 | 운동 중 상태(몇 번째 운동, 몇 세트)는 Flask `session`에 저장 | 새로고침에도 유지 |
| 알림 | 핏이 알림은 웹 푸시(`homefit/push.py`). GitHub Actions가 15분마다 `/push/tick`을 불러 보낼 사람을 고름 | 서버에 따로 예약 작업을 두지 않아도 되게 |
| 돌아가는 곳 | PC(`uv run app.py`), 배포 서버(PythonAnywhere·Render), 안드로이드 앱(Chaquopy) 모두 **같은 파이썬 코드** | 한 번 고치면 셋 다 반영 |
| 검증 | 파이썬 테스트 291개, 자바스크립트 테스트 144개. `routines.json` 15개 정답 재현 포함 | 추천 알고리즘이 문서와 같은지 자동 확인 |

---

## 1. 전제와 제약

- 여러 사용자, 각자 회원가입·로그인. 로컬 PC 실행이 기본이고 배포·APK도 지원한다.
- Python 3.11 이상(APK는 3.12), Flask 3.x, cryptography(암호화), pymongo(배포 DB), tzdata(한국 시간).
- 교수님 조건: `uv run app.py` 한 줄로 실행, 팀이 핵심 로직의 위치를 직접 설명할 수 있어야 함, 가능한 한 파이썬으로.
- 화면은 서버 렌더링(Jinja2). 브라우저 JavaScript는 타이머, 카메라 자세 분석(MediaPipe), 실시간 대결 동기화, 3D 동작 그림에만 쓴다.
- 카메라 영상은 서버로 보내지 않는다. 브라우저 안에서 개수·점수만 계산해 보낸다.
- 코인은 운동으로만 생긴다. 결제·뽑기가 없고, 대결·리그 순위에 영향을 주지 않는다.

---

## 2. 전체 구조

```
브라우저 ──HTTP──▶ routes/      화면 전환만 한다 (요청 읽기 → 함수 호출 → 템플릿)
 (PC·휴대폰·          │   │
  APK WebView)       │   └──▶ context.py ──▶ storage/   계정 저장소(SQLite 또는 MongoDB), 운동 데이터
                     ▼
                  logic/        계산만 한다 (추천, BMI, 칼로리, 연속·공백, 퀘스트, 보스, 대결, 리그, 코치 …)
                     ▲
                  models.py     데이터 모양(dataclass)
```

**지켜야 할 규칙 3개**

- `logic/`의 파일은 `flask`, `open()`, `datetime.now()`를 쓰지 않는다. 필요한 값(오늘 날짜, 운동 목록, 기록)은 전부 인자로 받는다.
- `routes/`의 함수는 짧게 유지한다. 계산이 들어가기 시작하면 `logic/`으로 옮긴다.
- 저장하고 읽는 코드는 `storage/`에만 있다. routes는 `context.py`의 함수(`ctx.account_store()`, `ctx.records()` 등)로만 저장소를 만난다.

이렇게 하면 "추천 규칙은 `logic/recommend.py`의 `build_routine()`"처럼 기능 하나가 파일 하나, 함수 하나로 대응한다.

---

## 3. 폴더 구조와 담당

```
HomeFitMade/
├─ pyproject.toml           의존성 (flask, cryptography, pymongo, tzdata, pywebpush / 개발용 pytest, mongomock)
├─ app.py                   실행 진입점: uv run app.py (.env 읽기 → create_app)
├─ homefit/
│  ├─ __init__.py           create_app(): 설정, 운동 데이터 검사, 보안, 블루프린트 등록
│  ├─ config.py             경로·상수, 환경변수 → Flask 설정
│  ├─ clock.py              한국 날짜(Asia/Seoul)
│  ├─ context.py            routes가 함께 쓰는 짧은 함수(계정 저장소, 기록, 운동 목록, 영상 경로, 보호권)
│  ├─ security.py           보안 헤더(CSP·HSTS), 프록시, 헬스 체크
│  ├─ views.py              화면 표시 도우미(날짜 글자, 숫자 모양, Jinja 전역)
│  ├─ mobile.py             안드로이드 앱 안에서 Flask를 띄우는 진입점
│  ├─ push.py               핏이 알림: 구독 저장(PushStore), 알림 문구, /push/* 주소 (5-7)
│  ├─ models.py             Exercise, RoutineItem, Routine (dataclass)
│  ├─ validate.py           exercises.json 검사                            B-2, B-3
│  ├─ logic/                ★ 핵심 로직 (순수 함수, 5장)
│  ├─ storage/
│  │  ├─ accounts.py        SQLite 계정 저장소(AccountStore), 암호화
│  │  ├─ mongo_accounts.py  MongoDB 계정 저장소(MongoAccountStore), 같은 함수 이름
│  │  ├─ jsonfile.py        JSON 원자적 저장, 손상 복구                     NFR-3
│  │  └─ repos.py           ExerciseRepo(운동 데이터)
│  └─ routes/               화면 전환 (7장)
├─ templates/               base.html, 화면별 html, boss_art/(보스 그림)
├─ static/
│  ├─ css/tokens.css        디자인 토큰 (8장)
│  ├─ js/                   timer.js, page.js, push.js(알림 켜기), pose/(자세 분석), battle/, raid/, demo/(3D 동작 그림), sw.js
│  ├─ img/                  핏이 4종(곰·토끼·강아지·고양이, 동물마다 11단계 그림 level0~10), 보스, 랭크 표식, 운동 그림
│  ├─ icons/                홈 화면 앱 아이콘(반짝이는 핏이)
│  └─ videos/               시범 영상 {exercise_id}.mp4 26개 (9장)
├─ data/                    exercises.json(Git) / accounts.sqlite3, push.sqlite3, account_data.key, vapid_private.pem, secret_key(실행 중 생성, Git 제외)
├─ android/                 안드로이드 앱 프로젝트 (docs/android.md)
├─ tests/                   pytest, tests/js/(node 테스트)
└─ .github/workflows/push.yml  15분마다 배포 서버의 /push/tick 호출
```

| 담당 | 맡은 부분 | 주요 파일 |
|---|---|---|
| 고의찬 | 앱 뼈대, 루틴 추천·BMI·칼로리·연속 일수·난이도 조정, 운동·휴식·완료·기록 화면, 운동 데이터, 관리자, 실시간 대결·리그·자세 분석 내기, 핏이 고르기, 보호권·보스 전리품, MongoDB 저장소, 보안, PWA, 안드로이드 앱 | `logic/body·recommend·calorie·streak·adjust·mascot·battle·challenge·league.py`, `routes/home·setup·routine·workout·records·admin·pose·battle·league·pwa.py`, `storage/mongo_accounts.py`, `security.py`, `mobile.py`, `android/` |
| 강군호 | 회원가입·암호화 계정(v2), 퀘스트·레벨·상점, 맞춤 코치, 카메라 능력 평가·카메라 연구소(고스트), 주간 보스 레이드·라이브 레이드 | `logic/game·motivation·personalize·preferences·adaptive·assessment·camera_coach·boss·live_raid.py`, `routes/account·game·coach·camera_coach·boss.py`, `storage/accounts.py` |
| 장선민 | 인터넷 배포(PythonAnywhere), 3D 마네킹 시범 영상 26개(자동 반복 재생), 핏이 알림(웹 푸시), 핏이 11단계, 홈 화면 앱 아이콘, 로그인 1년 유지 | `push.py`, `static/js/push.js`, `.github/workflows/push.yml`, `logic/streak.py`의 `bear_level()`, `static/css/bear-levels.css`, `design/scripts/make_mascot_levels.py`, `pythonanywhere_wsgi.py`, `docs/DEPLOY.md`, `static/videos/*.mp4` |

담당은 Git 기록(처음 만든 사람) 기준이다. 여러 사람이 함께 고친 파일은 처음 만든 사람으로 적고, 한 파일 안에 다른 사람이 더한 함수는 함수 이름으로 따로 적었다(예: `streak.py`의 `bear_level()`은 장선민).

---

## 4. 데이터 설계

### 4-1. `exercises.json` (읽기 전용, 26개)

이미 정리한 파일을 그대로 쓴다. 앱은 이 파일을 **절대 쓰지 않는다**.

| 필드 | 예 | 쓰는 곳 |
|---|---|---|
| `id` | `push_up` | 모든 참조 키, 영상 파일 이름 |
| `name`, `name_en` | 푸시업 | 화면 표시 |
| `part` | 상체/하체/코어 | 추천 개수 배분, 부위 선택, 도넛 |
| `level` | 초급/중급/고급 | 후보 필터, 정렬 |
| `unit` | 회/초 | 횟수형/시간형 구분, 타이머 |
| `reps`, `sets`, `rest_sec` | 15, 3, 45 | 기본값 표시용. **루틴의 실제 값은 사용자 난이도로 정한다**(5-2) |
| `joint_load` | 낮음/보통/높음 | BMI 25 이상 제외 규칙 |
| `alternative` | `push_up` | `높음` 운동의 대체 운동 id |
| `met` | 3.8 | 칼로리 |
| `description`, `cautions` | | 운동 화면, 도감 |
| `video` | `static/videos/push_up.mp4` | 참고용. 실제 존재 여부는 파일로 확인(9장) |
| `met_source`, `sources` | | 출처 추적. 앱에서는 쓰지 않음 |

현재 데이터: 26개(상체 7, 하체 10, 코어 9). `높음` 3개(clap_push_up → push_up, jump_squat → bodyweight_squat, split_squat_jump → reverse_lunge). 검증 결과는 `research/data_verification.md`에 있다. 이전 20개 버전은 `exercises_v1.json`.

### 4-2. 계정 저장소 (SQLite `data/accounts.sqlite3`)

| 테이블 | 담는 것 | 암호화 |
|---|---|---|
| `accounts` | 아이디, scrypt 비밀번호 해시, 관리자 여부, 가입일 | – |
| `profiles` | 키·몸무게·난이도·배율·핏이·주간 목표 | ✅ |
| `workouts` | 운동 기록(4-3 모양) | ✅ |
| `purchases`, `equipment` | 상점에서 산 아이템, 착용 중인 아이템 | – |
| `streak_shields` | 연속 기록 보호권을 쓴 날짜와 가격 (v1.8.0) | – |
| `habit_checks` | 오늘의 퀘스트 체크(식단·러닝 등) | – |
| `challenges` | 푸시업·스쿼트 내기 | – |
| `battles`, `battle_queue` | 실시간 대결과 대기열, 레이팅 | – |
| `league_xp`, `league_members` | 주간 리그 경험치와 조 편성 | – |
| `login_limits`, `auth_sessions` | 로그인 시도 제한, 로그인 세션 | – |
| `meta` | 암호화 키 지문 등 | – |

- 암호화 키는 `data/account_data.key`(로컬) 또는 환경변수 `DATA_KEY`(배포). 다른 키로 켜지면 데이터를 망가뜨리지 않도록 시작을 멈춘다.
- `MONGODB_URI`가 있으면 같은 내용을 MongoDB 컬렉션에 둔다(`storage/mongo_accounts.py`). routes는 어느 쪽인지 모른다.
- 코인은 따로 저장하지 않고 **매번 계산한다**: 퀘스트로 번 코인 − 산 아이템 − 쓴 보호권 ± 내기 결과. 그래서 숫자가 어긋날 일이 없다.

### 4-3. 운동 기록 한 건의 모양

```json
{
  "id": "…",
  "date": "2026-11-21",
  "started_at": "2026-11-21T19:02:11",
  "completed": true,
  "level": "중급",
  "items": [
    {"id": "push_up", "unit": "회", "reps": 17, "sets_planned": 3, "sets_done": 3, "skipped": false}
  ],
  "minutes": 23.4,
  "calories": 49,
  "feedback": "적당해요"
}
```

- `completed`: 완료 화면까지 갔으면 `true`(중간에 건너뛴 운동이 있어도), [그만하기]를 누르면 `false`.
- `minutes`, `calories`: 실제 수행한 세트로 다시 계산한 값.
- `feedback`: 완료 화면의 체감(I-3). 운동별 체감은 `items[].effort`.
- 하루에 기록이 여러 건이어도 된다. 연속·공백 계산은 **완료한 날짜의 집합**으로 한다.
- 보스 레이드 중에 한 운동은 `boss_live`가 붙는다.

### 4-4. 진행 중 운동 상태 (Flask `session`)

```python
session["workout"] = {
    "items": [{"id": "push_up", "unit": "회", "reps": 17, "sets": 3, "rest_sec": 45}, ...],
    "i": 0,            # 현재 운동 순서
    "set": 2,          # 현재 세트(1부터)
    "done": [3, 0, 0, 0, 0],   # 운동별 완료 세트 수
    "skipped": [],
    "started_at": "2026-11-23T19:02:11",
}
```

쿠키 한도(4KB)를 넘지 않도록 운동 설명은 넣지 않고 id만 넣는다. 화면에 필요한 이름·설명은 `ExerciseRepo`에서 찾는다.

### 4-5. 날짜 규칙

- 날짜는 `YYYY-MM-DD` 문자열이고, **한국 날짜**(`homefit/clock.py`, Asia/Seoul)를 쓴다. 배포 서버 시계가 UTC여도 날짜가 밀리지 않는다.
- `clock.today()`는 **routes에서만** 호출하고, logic에는 `today` 인자로 넘긴다. 그래야 "14일 쉰 상태" 같은 테스트를 날짜 조작 없이 할 수 있다.

---

## 5. 핵심 로직 설계

모든 함수는 순수 함수다. 숫자 기준은 `SOURCES.md` 2장 규칙에서 가져왔다. 5-1~5-5는 처음 설계(v0.1) 그대로 구현되어 있고, 5-6에 그 뒤에 더한 로직을 모았다.

### 5-1. `logic/body.py` — BMI (A-3)

```python
def bmi(height_cm: float, weight_kg: float) -> float: ...
def bmi_category(bmi: float) -> str: ...
```

| BMI | 분류 | 비고 |
|---|---|---|
| < 18.5 | 저체중 | |
| 18.5 ≤ BMI < 23 | 정상 | 지침 표기 18.5–22.9 |
| 23 ≤ BMI < 25 | 비만 전단계(과체중) | |
| 25 ≤ BMI < 30 | 1단계 비만 | 관절 부담 규칙 적용 시작 |
| ≥ 30 | 2단계 이상 비만 | |

경계는 "이상/미만"으로 처리한다. 22.95는 정상, 25.0은 1단계 비만이다. 화면에는 소수 첫째 자리까지 표시하되, **분류는 반올림 전 값으로** 한다. 예를 들어 24.96은 화면에 25.0으로 보이지만 분류는 비만 전단계이고, 관절 부담 규칙도 적용되지 않는다. 숫자만 보고 헷갈리지 않게 화면에는 분류명을 항상 같이 보여 준다.

### 5-2. `logic/recommend.py` — 루틴 추천 (C-1~C-5, C-7)

```python
def build_routine(level: str, bmi: float, exercises: list[Exercise],
                  part: str | None = None, multiplier: float = 1.0) -> Routine: ...
def estimate_minutes(items: list[RoutineItem], exercises_by_id: dict) -> float: ...
```

**① 후보 고르기**
- 운동 난이도가 사용자 난이도 **이하**인 것만 후보다(초급=1, 중급=2, 고급=3).

**② 부위별 개수**

| 사용자 난이도 | 상체 | 하체 | 코어 | 합계 |
|---|---|---|---|---|
| 초급 | 1 | 2 | 1 | 4 |
| 중급 | 2 | 2 | 1 | 5 |
| 고급 | 2 | 2 | 2 | 6 |

**③ 부위 안 정렬** (위에서부터 개수만큼 뽑는다)

```python
cands.sort(key=lambda e: (
    e.level != user_level,      # 1) 사용자 난이도와 같은 운동 먼저
    -LEVEL_RANK[e.level],       # 2) 그다음 난이도 높은 순
    -e.met,                     # 3) MET 높은 순
    file_order[e.id],           # 4) 파일 순서 (동점 처리, 결과가 항상 같게)
))
```

**④ 관절 부담 대체** (BMI ≥ 25)
- 뽑힌 운동이 `joint_load == "높음"`이면 그 자리에 `alternative`를 넣는다.
- 대체 운동이 이미 뽑혀 있으면 넣지 않고 다음 후보로 넘어간다(중복 방지).
- 대체가 일어나면 `Routine.substitutions`에 `(원래 id, 대체 id)`를 남겨서 화면에 이유를 보여 준다.

**⑤ 횟수·세트·휴식** — 운동의 기본값이 아니라 **사용자 난이도**로 정한다.

| 사용자 난이도 | 횟수형 | 시간형 | 세트 | 휴식 |
|---|---|---|---|---|
| 초급 | 10회 | 20초 | 2 | 60초 |
| 중급 | 15회 | 30초 | 3 | 45초 |
| 고급 | 20회 | 45초 | 3 | 60초 |
| `높음`(점프) 운동 | 6회 | – | 3 | 90초 |

**⑥ 난이도 배율** (H-1)
- `multiplier`를 횟수형·시간형에 곱하고 **반올림(round_half_up)** 한다. 1보다 크면 최소 +1.
- `높음`(점프) 운동은 배율을 적용하지 않는다(파워 운동은 3–6회 유지, ACSM 2009).
- 예: 중급 15회 × 1.1 = 16.5 → **17회**. 파이썬 `round(16.5)`는 16이므로 쓰면 안 된다.

**⑦ 예상 시간** (C-5)

```
세트 작업시간 = reps × 3초 (횟수형)  또는  reps초 (시간형)
운동별 시간   = sets × (세트 작업시간 + rest_sec)
예상 분       = 합계 ÷ 60  (소수 첫째 자리)
```

**⑧ 부위 선택 모드** (C-7, `part="하체"`)
- 그 부위 후보만 쓰고, 개수는 `min(난이도별 합계, 후보 수)`.
- 예: 초급 + 하체는 후보가 2개뿐이라 2개짜리 루틴이 된다. 화면에 짧은 루틴인 이유를 알려 준다.

**검증 결과**: 위 ①~⑤, ⑦ 규칙으로 `routines.json` 15개(BMI 5구간 × 난이도 3)와 비교하면 **운동 목록, 횟수·세트·휴식, 예상 시간, kg당 칼로리가 15개 모두 일치**한다. 대표 BMI는 17.5 / 21 / 24 / 27.5 / 32를 쓴다.

로그인한 사용자에게는 이 기본 추천 위에 선호도(`preferences.py`)와 맞춤 조정(`personalize.py`, 강군호)이 덧붙는다. 기본 규칙은 바뀌지 않는다.

### 5-3. `logic/calorie.py` — 칼로리 (E-4)

```python
def kcal_for_items(items, exercises_by_id, weight_kg) -> float:
    # Σ  MET × 3.5 × 체중 ÷ 200 × (완료 세트 × 세트 작업시간 ÷ 60)
```

- 휴식 시간은 넣지 않는다(SOURCES.md 규칙 6, 보수적 추정).
- 완료 화면에는 정수로 표시하고 "추정치"라고 적는다.
- 예: 중급 정상 루틴은 kg당 0.705 → 70kg이면 약 49kcal.

### 5-4. `logic/streak.py` — 공백·연속 일수 (E-2, E-3, F-1)

```python
def completed_dates(records) -> set[date]: ...
def gap_days(records, today: date, shields=()) -> int: ...       # 기록 없으면 0
def streak_days(records, today: date, shields=()) -> int: ...
def gap_stage(gap: int) -> str: ...                               # "g0" | "g1" | "g2" | "g3"
def week_marks(records, today, shields=()) / month_marks(...)    # 달력 칸 표시
```

- `gap_days` = 오늘 − 마지막으로 완료한 날짜. 완료 기록이 없으면 0(첫 사용자는 기본 화면, E-3).
- `streak_days`: 오늘 완료했으면 오늘부터, 아니면 어제부터 거꾸로 이어진 완료 날짜 수. 어제도 비어 있으면 0.
- `gap_stage`: 0~2일 → g0, 3~6일 → g1, 7~13일 → g2, 14일 이상 → g3. 화면 색(g3이면 흑백)과 탭 아이콘 표정이 이 단계를 따른다. 홈의 핏이 그림은 더 잘게 나눈 11단계(5-7)를, 앱 아이콘 숫자는 쉰 날짜 그대로를 쓴다.
- **보호권(v1.8.0)**: `shields`에 든 날은 연속 기록을 끊지 않고 이어 준다. 운동한 날로 세지는 않는다(연속 일수가 늘지 않음). 달력에는 `shield` 표시가 붙는다. 표시 이름은 `MARK_LABEL`에 모았다.

| 테스트 예 (오늘 11-21) | 완료 날짜 | gap | streak | stage |
|---|---|---|---|---|
| 오늘까지 매일 | 17,18,19,20,21 | 0 | 5 | g0 |
| 어제까지 | 17,18,19,20 | 1 | 4 | g0 |
| 3일 쉼 | 18 | 3 | 0 | g1 |
| 기록 없음 | – | 0 | 0 | g0 |
| 2주 쉼 | 11-07 | 14 | 0 | g3 |

### 5-5. `logic/adjust.py` — 난이도 자동 조정 (H-1~H-3)

```python
def next_multiplier(records, current: float) -> tuple[float, str | None]:
    # 반환: (새 배율, 화면에 보여 줄 이유 또는 None)
```

| 조건 (지금 배율로 한 기록 중 최근 기준) | 결과 | 근거 |
|---|---|---|
| 최근 2건이 모두 `completed` | ×1.1 | ACSM 2009: 2회 연속 목표 초과 시 2–10% 증가 |
| 최근 3건 중 2건 이상 중단 | ×0.9 | 기능명세서 H-2 |
| 그 외 | 유지 | |

- 범위는 0.7~1.3으로 묶는다(1.3 상한은 팀 판단).
- 조정은 **기록이 저장될 때 한 번만** 실행한다. 홈 화면을 열 때마다 계산하면 배율이 계속 올라간다.

### 5-6. 그 뒤에 더한 로직 (v2 ~ v1.9.0)

| 파일 | 하는 일 | 대표 함수 | 담당 |
|---|---|---|---|
| `game.py` | 오늘의 퀘스트, 경험치·레벨(200XP마다 1레벨), 상점 구매 가능 여부, 보호권 규칙, 화면용 요약 | `quest_state()`, `level_of()`, `buy_error()`, `shield_error()`, `shield_offer()`, `game_view()` | 강군호·고의찬 |
| `boss.py` | 주간 보스 레이드. 이번 주 기록으로 보스 체력을 깎고, 쓰러뜨린 보스 목록을 냄(보스 전리품 잠금 해제에 씀) | `raid_state()`, `boss_for()` | 강군호 |
| `live_raid.py` | 라이브 레이드 한 세트의 피해 미리보기·검증 | `preview()`, `validate_set()` | 강군호 |
| `adaptive.py` | 맞춤 코치: 체성분 추세, 주간 계획, 보고서 | `weekly_plan()`, `report()` | 강군호 |
| `assessment.py` | 카메라 능력 평가 3종으로 시작 난이도 추천 | `summarize()`, `effective_level()` | 강군호 |
| `camera_coach.py` | 카메라 기록 비교(고스트), 운동량 상한 | `comparison()`, `dose_cap()` | 강군호 |
| `recommend_preview.py` | 정보 입력 화면의 추천 범위표: BMI 25 미만·이상 × 초급·중급·고급마다 기본 루틴·후보·대체·제외 | `preview_groups()` | 강군호 |
| `progress_preview.py` | 점진적 과부하 안내: 배율 규칙(`adjust.py`의 상수)과 내 실제 운동량을 기본량과 비교 | `progress_preview()` | 강군호 |
| `personalize.py`, `preferences.py` | 사용자 선택에 따른 루틴 조정, 선호도 순위 | `personalized_routine()`, `rank_score()` | 강군호 |
| `motivation.py` | 주간 목표와 오늘의 문구 | `motivation()` | 강군호 |
| `mascot.py` | 핏이 동물 고르기, 성장 단계 그림, 탭 아이콘 / 11단계 그림 경로 | `pick()`, `body_stage()`, `favicon()` / `level_image()`, `level_png()` | 고의찬 / 장선민 |
| `streak.py`(추가분) | 핏이 11단계, 다음 단계까지 남은 날 | `bear_level()`, `days_to_next_level()`, `BEAR_TEXT` | 장선민 |
| `battle.py` | 실시간 대결 진행 단계, 승패, Elo 레이팅, 종합 랭크 | `outcome()`, `rating_change()`, `overall_score()` | 고의찬 |
| `challenge.py` | 푸시업·스쿼트 내기(코인), 말이 안 되는 기록 거르기 | `outcome()`, `plausible()`, `coin_delta()` | 고의찬 |
| `league.py` | 주간 리그 경험치, 조 순위, 승급·강등 | `standings()`, `settle()`, `tier_info()` | 고의찬 |

**보호권 규칙** (`game.shield_error`, 코인은 저장소의 `use_shield()`에서 확인, v1.8.0)

| 조건 | 결과 |
|---|---|
| 오늘이나 어제가 아님 | 쓸 수 없음 |
| 그날 이미 운동함 | 쓸 수 없음 |
| 그날 이미 보호권을 씀 | 쓸 수 없음 |
| 이번 주(월~일)에 이미 씀 | 다음 주 월요일까지 기다림 |
| 코인 50 미만 | 쓸 수 없음 |

**상점 구매 확인 순서** (`game.buy_error`): 있는 상품인가 → 이미 샀나 → 레벨이 되나 → (보스 전리품이면) 그 보스를 쓰러뜨렸나 → 코인이 되나.

### 5-7. 핏이 11단계와 핏이 알림 (장선민)

```python
BEAR_THRESHOLDS = (1, 2, 4, 8, 16, 32, 64, 128, 256, 512)   # 쉰 날짜(등비수열)
def bear_level(gap: int) -> int: ...            # 0(1일 미만) ~ 10(512일 이상)
def days_to_next_level(gap: int) -> int | None: ...   # 마지막 단계면 None
def message_for(records, today) -> dict | None: ...   # push.py: 오늘 운동했으면 None
```

| 쉰 날짜 | 0 | 1 | 2~3 | 4~7 | 8~15 | 16~31 | 32~63 | 64~127 | 128~255 | 256~511 | 512+ |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 단계 | 0 신남 | 1 기다림 | 2 시무룩 | 3 눈물 | 4 엉엉 | 5 화남 | 6 늘어짐 | 7 먼지 | 8 짐 쌈 | 9 떠남 | 10 쪽지 |

- 홈의 핏이 그림과 말풍선 카드(`bear-talk`)가 이 단계를 따른다. 그림은 `static/img/mascot/<동물>/level0~10.webp`, 알림용 큰 그림은 `png/level0~10.png`.
- 화면 색(흑백으로 바래는 g0~g3, 5-4)과 핏이 단계는 따로 계산한다. 둘 다 같은 `gap_days()` 값을 쓴다.
- 알림 흐름: `/account`에서 알림 켜기 → 브라우저 구독을 `/push/subscribe`로 저장(`data/push.sqlite3`) → GitHub Actions가 15분마다 `/push/tick` → 받을 시각이 지났고 오늘 아직 안 보낸 구독(`PushStore.due()`) 중 오늘 운동하지 않은 사람에게 단계 문구를 보냄 → 하루에 한 번만.
- 홈 화면 앱 아이콘의 빨간 숫자는 쉰 날짜다(`page.js`가 `data-badge`로, 알림을 받을 때는 `sw.js`가 맞춤).
- 실제 전송은 `pywebpush`가 한다(`pyproject.toml`과 `requirements.txt` 둘 다에 있어서 `uv run app.py`에서도 됨). 안드로이드 앱처럼 없으면 알림만 안 가고 앱은 그대로 돈다. 테스트는 `PUSH_SENDER` 설정으로 가짜 전송 함수를 넣는다.

---

## 6. 저장소 (storage)

- `AccountStore`(SQLite)와 `MongoAccountStore`(MongoDB)는 **같은 함수 이름**을 가진다: `register()`, `authenticate()`, `user_repo()`·`record_repo()`(계정별 프로필·기록), `inventory()`, `game()`, `buy()`, `equip()`, `shields()`, `use_shield()`, `check_habit()`, `battle_*()`, `league()`, `export()`, `delete()` 등. 새 기능을 넣을 때는 두 파일을 함께 고치고, `mongomock`으로 같은 결과가 나오는지 테스트한다.
- 로그인한 사용자의 저장소는 `context.account_store()`로 얻는다. 로그인 안 했거나 저장소가 없으면 `None`.
- `jsonfile.py`의 원자적 저장은 운동 데이터 읽기와 예전 1인용 모드(테스트)에 남아 있다.

```python
def save_json(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)          # 같은 디스크 안에서는 한 번에 바뀐다(중간에 꺼져도 반쪽 파일 없음)
```

- `ExerciseRepo`는 시작할 때 한 번 읽고 메모리에 둔다(`by_id` 딕셔너리 포함).

---

## 7. 라우트와 화면 흐름

| 블루프린트 | 주소 | 하는 일 |
|---|---|---|
| `account` | `/signup`, `/login`, `/logout`, `/account`, `/account/export`, `/account/delete`, `/privacy` | 회원가입·로그인, 내 데이터 내보내기, 탈퇴 |
| `setup` | `/setup` | 키·몸무게·난이도·핏이·주간 목표 입력 (S1), 추천 운동 범위표·점진적 과부하 안내(펼쳐 보기, 저장 안 함) |
| `home` | `/` | 공백 단계, 연속 일수, 주간 달력, 오늘 루틴 미리보기, 퀘스트, 보호권 카드 (S2) |
| `routine` | `/routine`, `/exercises`, `/exercises/<id>`, `/exercises/preference` | 오늘 루틴(S3), 운동 도감, 선호도 |
| `workout` | `/workout/start`, `/workout`, `/workout/set-done`, `/workout/skip`, `/workout/stop`, `/rest`, `/complete`, `/complete/feedback`, `/complete/item-feedback` | 운동·휴식(S4), 완료(S5), 체감 |
| `records` | `/records?month=…&day=…` | 기록 달력, 날짜별 운동 기록, 부위별 도넛 (S6) |
| `game` | `/shop`, `/shop/buy`, `/shop/equip`, `/shield`, `/quest/check` | 핏이 꾸미기, 보스 전리품, 보호권, 퀘스트 체크 |
| `coach` | `/coach` | 맞춤 코치 |
| `camera_coach` | `/assessment`, `/camera-coach`, `/camera-coach/start/<운동>`, `/camera-coach/result` | 카메라 능력 평가, 카메라 연구소(고스트) |
| `boss` | `/boss`, `/boss/result` | 주간 보스 레이드 |
| `pose` | `/pose`, `/pose/result`, `/challenges`, `/c/<code>` | 자세 분석 카운터, 내기 |
| `battle` | `/battle`, `/battle/queue`, `/battle/<id>`, `/battle/<id>/sync`, `/ranking` | 실시간 랜덤 대결, 랭킹 |
| `league` | `/league` | 주간 리그 |
| `admin` | `/admin/videos`, `/videos/<id>.mp4` | 시범 영상 관리 (S7) |
| `pwa` | `/manifest.webmanifest`, `/sw.js` | 홈 화면 설치 |
| `push` | `/push/key`, `/push/subscribe`, `/push/hour`, `/push/unsubscribe`, `/push/test`, `/push/tick` | 핏이 알림 켜기·끄기·시각 바꾸기·시험 발송, 예약 발송(tick은 로그인 없이 열림) |
| `healthz` | `/healthz` | 배포 서버 상태 확인 |

**운동 진행 상태 전이** (기능명세서 3장 표와 같다)

```
/routine ──start──▶ /workout ──set-done(세트 남음)──▶ /rest ──타이머 끝/건너뛰기──▶ /workout
                       │  └─set-done(마지막 세트)──▶ 다음 운동 /workout
                       │  └─set-done(루틴 끝)────▶ 기록 저장 ──▶ /complete
                       └─stop──▶ 기록 저장(completed=false) ──▶ /
```

- 모든 POST는 처리 후 **리다이렉트**한다(새로고침으로 세트가 두 번 올라가는 것 방지, PRG 패턴). 모든 폼에 CSRF 토큰이 있다.
- 기록 저장은 `/complete`를 여는 GET이 아니라 **마지막 `set-done` POST에서 한 번만** 한다. 저장 후 `session["workout"]`을 지우고 `session["last_record_id"]`만 남긴다.
- 시간형 운동(플랭크 등)은 `timer.js`가 0초가 되면 `set-done` 폼을 자동 제출한다(D-5).
- 기록 달력(v1.8.1): 오늘까지의 날짜 칸은 `/records?day=YYYY-MM-DD#cal` 링크다. 날짜를 고르지 않으면 그달의 마지막 운동한 날을 보여 준다.

---

## 8. 화면 구현 (템플릿, 디자인 토큰)

- `base.html`: 공통 머리말, 하단 탭, 의학 안내 문구(SR-1). `<body class="stage-{{ stage }}">`로 공백 단계를 넘긴다.
- 인라인 스크립트는 쓰지 않는다(CSP). 화면별 스크립트는 `static/js/`에 둔다.
- 핏이는 곰·토끼·강아지·고양이 4종이고, 기분(공백 단계)과 성장 단계에 따라 그림이 바뀐다. 보스는 `templates/boss_art/`의 SVG다.
- 공백 단계 테마(F-3)는 CSS만으로 처리한다.

```css
/* static/css/tokens.css  (디자인 시스템 v0.6, 팔레트 03 민트 클레이) */
:root {
  --bg: #F0EBEA;          /* 뼈색 바탕 */
  --card: #FFFFFF;
  --text: #111111;        /* 팔레트에 글자색이 없어 추가한 중립색 */
  --text-sub: #5F5856;    /* 흰 카드 6.9, 뼈색 5.8 */
  --brand: #32B291;       /* 틸: 홈 헤더, 휴식 화면. 위 글자는 #111 */
  --cta: #4DFFCF;         /* 네온 민트: 주요 버튼, 재생 버튼. 위 글자는 #111 */
  --mint: #4BE1BB;
  --accent-text: #1C7460; /* 진한 틸: 강조 숫자, 링크 (파생색) */
  --mint-soft: #D8F7EE;   /* 연한 민트 칩 (파생색) */
  --clay: #D1A08A;        /* 클레이: 상체 표시, 장식 */
  --danger: #B42318;
}
body.stage-g1 .app { filter: saturate(.55); }
body.stage-g3 .app { filter: grayscale(1); }
```

- **흰 글자를 민트·틸 위에 쓰지 않는다**(대비 2.6).

---

## 9. 시범 영상 (G-1~G-3)

- 영상 경로는 **규칙(`static/videos/{id}.mp4`)으로 계산**하고, 있는지는 파일로 확인한다(`context.video_path()`, `video_url()`). `exercises.json`은 고치지 않는다.
- 지금 들어 있는 영상: 장선민이 만든 **3D 마네킹 시범 영상 26개**(854×480, 4초). Git에 함께 올라가 있어서 배포·APK에도 그대로 들어간다.
- 운동 화면·운동 도감·보스 전투의 영상은 `autoplay muted loop playsinline`으로 소리 없이 자동 반복한다(휴대폰은 소리 없는 영상만 자동 재생을 허용).
- 예전 막대 인형 도식 영상은 `static/videos/.homefit_samples.json`에 크기·해시가 적혀 있다. 파일이 그 값과 같을 때만 "도식 시연용 영상" 안내와 3D 동작 그림을 대신 보여 준다. 실제 영상으로 바꾸면 안내가 저절로 사라진다.
- 관리자 화면(`/admin/videos`)에서 운동별 mp4를 바꿀 수 있다. 로컬에서는 127.0.0.1에서 만든 첫 계정이, 배포에서는 `ADMIN_USERNAMES`에 적은 아이디가 관리자다. 배포 서버에서는 업로드가 꺼져 있다.

```python
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024     # 넘으면 Flask가 413을 낸다
if not file.filename.lower().endswith(".mp4"): ...       # 확장자 + 파일 앞의 ftyp 시그니처 확인
file.save(VIDEO_DIR / f"{exercise_id}.mp4")             # 파일 이름은 사용자 입력이 아니라 id로 정한다
```

---

## 10. 예외 처리 (NFR-3, NFR-4)

| 상황 | 동작 | 위치 |
|---|---|---|
| 로그인 안 함 | `/login`으로 이동 | routes/account |
| 프로필 없음(처음 가입) | `/setup`으로 이동 | routes/home |
| exercises.json 손상·규칙 위반 | **서버 시작 시 중단**하고 무엇이 틀렸는지 출력 | validate.py (create_app) |
| 다른 암호화 키로 시작 | 데이터를 망가뜨리지 않도록 시작 중단 | storage/accounts |
| 배포 모드에 `SECRET_KEY` 없음 | 시작 중단, 안내 문서 경로 출력 | create_app |
| 키·몸무게 숫자 아님, 범위 밖 | 저장하지 않고 폼에 오류 표시(키 100~250, 몸무게 20~300) | routes/setup |
| 영상 파일 없음 | 3D 동작 그림 + 동작 설명 | templates/workout |
| 업로드 형식·용량 오류 | 저장하지 않고 이유 표시 | routes/admin |
| session에 운동 상태 없이 `/workout` 접근 | `/routine`으로 이동 | routes/workout |
| 코인 부족, 보스를 아직 안 쓰러뜨림, 보호권 조건 안 맞음 | 이유를 알려 주고 아무것도 바꾸지 않음 | logic/game |
| 알림 보내기 실패, 만료된 구독(404·410) | 만료된 구독은 지우고, 다른 실패는 다음 tick에 다시 시도 | push.py |
| `pywebpush` 없음(안드로이드 앱) | 알림 전송만 안 되고(실패로 셈) 나머지는 그대로 | push.py |
| 서버에 연결 안 됨(휴대폰) | 서비스 워커가 "인터넷에 연결되어 있지 않아요" 화면 | static/js/sw.js |
| 없는 주소 | 404 "페이지를 찾을 수 없어요" | create_app |
| 알 수 없는 오류 | 500 "문제가 생겼어요" 화면, 서버 로그 | create_app |

---

## 11. 테스트

실행: `uv run pytest` (파이썬 291개), `node --test tests/js/*.mjs` (자바스크립트 144개)

| 파일 | 확인할 것 |
|---|---|
| `test_logic_body.py` | 경계값 18.49 / 18.5 / 22.99 / 23 / 24.99 / 25 / 29.99 / 30 |
| `test_logic_recommend.py` | `routines.json` 15개 정답과 일치, 대체 중복 방지, 부위 선택 모드, 배율 1.1 → 15회가 17회 |
| `test_logic_calorie.py`, `test_logic_streak.py`, `test_logic_adjust.py` | 칼로리, 공백·연속 일수, 배율 조정 |
| `test_coin_uses.py` | 보호권 규칙, 보스 전리품 잠금, 코인 계산, SQLite·MongoDB 같은 결과 (v1.8.0) |
| `test_records_day.py` | 기록 달력 날짜 고르기, 쉰 날·보호권 날 안내 (v1.8.1) |
| `test_mobile.py` | 안드로이드 진입점이 앱 폴더에 데이터를 저장하는지 |
| `test_bear_levels.py`, `test_push.py`, `test_app_icon.py` | 핏이 11단계 경계값, 알림 구독·시각·하루 한 번 발송, 앱 아이콘 배지 = 쉰 날짜 |
| `test_recommend_preview.py`, `test_progress_preview.py` | 추천 범위표가 실제 추천 엔진과 같은지, 운동량 비교 (강군호) |
| `test_v190_cleanup.py` | MongoDB에서도 로그인 1년 유지, 알림 숫자에 보호권 반영·한국 날짜 기준, 알림 실패가 500이 되지 않음, pywebpush가 uv 의존성인지, 403·400 오류 화면, 부위 글자색 대비 (v1.9.0) |
| `test_v2_web.py`, `test_team_ui.py` 등 | 계정·상점·코치·카메라·보스 화면 흐름 |
| `tests/js/*.mjs` | 자세 카운터, 고스트 비교, 라이브 레이드, 3D 동작 그림 |

```python
# tests/test_logic_recommend.py 의 핵심
REP_BMI = {"저체중": 17.5, "정상": 21.0, "비만 전단계(과체중)": 24.0, "1단계 비만": 27.5, "2단계 이상 비만": 32.0}

@pytest.mark.parametrize("fx", load_fixtures(), ids=lambda f: f"{f['bmi_category']}-{f['level']}")
def test_matches_reference(fx, exercises):
    routine = build_routine(fx["level"], REP_BMI[fx["bmi_category"]], exercises)
    assert [i.as_dict() for i in routine.items] == fx["exercises"]
    assert estimate_minutes(routine.items, by_id(exercises)) == fx["estimated_minutes"]
```

---

## 12. 실행과 의존성

```toml
# pyproject.toml
[project]
name = "homefit-mate"
requires-python = ">=3.11"
dependencies = ["flask>=3.0", "cryptography>=42", "pymongo>=4.6", "tzdata>=2024.1", "pywebpush>=2.0",
                "gunicorn>=22 ; sys_platform != 'win32'"]

[dependency-groups]
dev = ["mongomock>=4.1", "pytest>=8"]
```

```python
# app.py
from homefit import config, create_app

config.load_env_file()   # .env 파일이 있으면 환경 변수로 읽는다
app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
```

- `uv run app.py`가 처음 실행될 때 uv가 가상환경과 라이브러리를 자동으로 설치한다. 다른 설치 단계는 없다.
- `create_app()`이 하는 일: 설정 읽기 → `secret_key` 준비 → exercises.json 검사 → 보안 헤더 → 블루프린트 등록 → 오류 화면 등록.
- 바꿀 수 있는 환경변수: `APP_ENV`, `SECRET_KEY`, `DATA_KEY`, `MONGODB_URI`, `MONGODB_DB`, `ADMIN_USERNAMES`, `ALLOW_VIDEO_UPLOAD`, `REQUIRE_CONSENT`, `SESSION_COOKIE_SECURE`, `TRUST_PROXY`, `APP_TIMEZONE`. 없으면 로컬 PC 기본값으로 돈다.
- 배포: [DEPLOY.md](DEPLOY.md)(PythonAnywhere), [DEPLOY-render.md](DEPLOY-render.md)(Render + Atlas). 안드로이드 앱: [android.md](android.md).

---

## 13. 함정 체크리스트

- **반올림**: `round(16.5) == 16`(은행가 반올림). 횟수 계산은 `math.floor(x + 0.5)`로 만든 `round_half_up()`을 쓴다.
- **오늘 날짜**: logic 안에서 날짜를 직접 부르면 테스트가 날마다 결과가 달라진다. 인자로 받는다.
- **JSON 한글**: `json.dumps(..., ensure_ascii=False)`, 파일은 `encoding="utf-8"`. 윈도우 기본 인코딩(cp949)에 기대지 않는다.
- **리로더**: `use_reloader=False`. 켜면 첫 실행 파일(`secret_key`)을 두 번 만들려 한다.
- **템플릿 고친 뒤**: `debug=False`라서 서버를 다시 켜야 화면이 바뀐다.
- **두 저장소**: SQLite와 MongoDB 저장소를 함께 고친다. 한쪽만 고치면 배포에서만 깨진다.
- **로그인 유지**: 로그인은 1년 유지되고 앱을 열 때마다 늘어난다(`account.keep_login`). 남은 기한이 360일보다 짧을 때만 DB에 쓴다.
- **세션 크기**: 쿠키는 4KB. 운동 설명을 세션에 넣지 않는다.
- **새로고침 중복 처리**: POST 뒤에는 항상 리다이렉트.
- **경로**: `pathlib.Path`로만 다룬다. 윈도우 `\`와 맥 `/`를 섞지 않는다.
- **표시 숫자**: BMI는 소수 첫째 자리, 칼로리는 정수, 분은 소수 첫째 자리. 계산은 반올림 전 값으로.

---

## 14. 처음 설계(v0.1) 때 열어 둔 결정, 지금 상태

| 항목 | 정한 것 |
|---|---|
| 난이도 배율 상한 | 0.7~1.3 |
| 영상 경로 | 규칙 `static/videos/{id}.mp4`로 계산, exercises.json은 안 씀 |
| 부위 선택 시 개수 | `min(난이도별 합계, 후보 수)` + 안내 문구 |
| 같은 날 여러 번 완료 | 기록 여러 건으로 둠. 연속·공백은 날짜 집합으로 계산 |
| 체감 피드백(I-3) | 넣음. 완료 화면 전체 체감 + 운동별 체감 |
| 부위별 도넛(기록 화면) | 넣음 |
| 건너뛴 운동이 있는 완료 | `completed=true`, 건너뛴 운동은 `skipped` |
| 데이터 저장 | JSON 파일 1인용 → 계정별 암호화 SQLite(v2), 배포용 MongoDB(v1.0.0) |
