# 실시간 랜덤 대결과 랭킹

작성: 2026-12-09 · 담당 제안: 고의찬(영상·타이머 담당)
점수 공식을 바꾸자는 제안(개수 차이 배수 등)은 [battle-scoring.md](battle-scoring.md)에 따로 있다.

## 1. 한눈에 보기

- 모르는 사람 두 명을 **같은 운동**(푸시업 또는 스쿼트)끼리 짝지어 **30초** 동안 동시에 겨룬다.
- 개수는 각자 휴대폰에서 MediaPipe로 센다. **영상은 서버로 보내지 않고 개수(숫자)만** 오간다.
- 화면은 1초마다 서버에 내 개수를 보내고 상대 개수를 받는다(폴링). WebSocket이나 별도 서버가 없어서
  `uv run app.py`, Render(gunicorn), PythonAnywhere에서 그대로 돈다. 상태는 DB에 있어서 작업자가 여러 개여도 된다.
- **정자세 개수**(good_reps)가 많은 쪽이 이긴다.
- **코인은 걸지 않는다.** 결과는 그 종목의 랭킹 점수(Elo)에만 반영된다.
  코인을 거는 것은 예전부터 있던 친구 내기(`/challenges`, `homefit/logic/challenge.py`)뿐이다.

## 2. 대결 흐름

```
로비 ─[랜덤 상대 찾기]→ 대기열 ─짝 지어짐→ 준비(ready) ─둘 다 준비→ 카운트다운 5초 → 대결(live) 30초
                                         │                                            │
                                         └ 90초 안에 둘 다 준비 못 함 → 취소            ↓
                                                              마무리(finishing, 최대 15초) → 끝(done) → 정산
```

단계 이름은 `homefit/logic/battle.py`의 `phase()`가 돌려주는 값과 같다.

### 2-1. 짝 짓기 (대기열)

- 로비에서 운동을 고르고 [랜덤 상대 찾기]를 누르면 `POST /battle/queue`를 **1.5초마다** 다시 보낸다(`static/js/battle/lobby.js`).
- 서버는 같은 운동을 고른 사람 중 **가장 오래 기다린 사람**과 짝짓는다. 먼저 기다리던 사람이 `creator`, 나중에 온 사람이 `opponent`가 된다.
- **8초**(`QUEUE_STALE`) 동안 요청이 없으면 나간 것으로 보고 대기열에서 뺀다. 화면을 닫거나 다른 페이지로 가면 자연스럽게 빠진다.
  [그만 찾기]를 누르거나 페이지를 떠나면 `POST /battle/leave`로 바로 뺀다.
- 이미 끝나지 않은 대결이 있으면 새로 줄 서지 않고 그 대결로 돌려보낸다(`active()`).
- SQLite는 한 트랜잭션(`BEGIN IMMEDIATE`) 안에서 짝을 짓고, MongoDB는 `find_one_and_delete`로 기다리던 사람을 한 명만 데려가서
  두 사람이 같은 상대를 동시에 잡는 일을 막는다.

### 2-2. 준비 (ready)

- 대결 화면(`/battle/<id>`)에서 [카메라로 시작]을 누르고 **카메라 위치 확인**(`counter.js`의 `checkSetup`)을 통과하면 `action=ready`를 보낸다.
- 둘 다 준비되면 서버가 **시작 시각**(`start_at` = 지금 + 5초)을 정한다.
- **90초**(`READY_SECONDS`) 안에 둘 다 준비하지 않으면 대결은 **취소**된다. 랭킹 점수는 바뀌지 않는다.

### 2-3. 카운트다운과 동시 시작

- 서버는 시작 시각을 "앞으로 몇 초 뒤"(`start_in`)로 알려 준다. 화면은 요청 왕복 시간의 절반을 빼서 보정한다.
  그래서 **기기 시계가 틀려도 두 화면이 같은 순간에 시작한다**(`static/js/battle/match.js`).

### 2-4. 대결 중 실시간 동기화 (live)

- 화면은 **1초마다** `POST /battle/<id>/sync`에 `action=tick`과 내 개수(`reps`, `good_reps`)를 보낸다.
- 응답에는 상대 개수, 단계, 남은 준비 시간이 들어 있어서 상대 개수와 막대가 실시간으로 움직인다.
- 카운트다운 중에 온 개수는 무시한다. 대결이 끝난 뒤(마무리 단계)에도 최종 결과를 내기 전까지는 받는다.

### 2-5. 끝과 마무리 (finishing / done)

- 30초가 지나면 각 화면이 **최종 결과**(`action=finish`)를 한 번 보낸다. 평균 템포와 리듬 흔들림이 들어 있다.
- 둘 다 최종 결과를 내면 바로 **끝(done)**. 한쪽이 안 내면 끝난 뒤 **15초**(`GRACE_SECONDS`)를 기다렸다가 끝낸다.
- 최종 결과는 사람마다 **한 번만** 낼 수 있다. 거절되면 다시 보내지 않고 마지막 실시간 개수로 판정한다.

### 2-6. 연결이 끊겼을 때

| 상황 | 처리 |
|---|---|
| 대결 중 잠깐 끊김 | 화면에 "다시 연결하는 중…"을 띄우고 1초 뒤 다시 보낸다. 개수는 기기에서 계속 센다 |
| 최종 결과를 못 보냄 | 마지막으로 서버에 도착한 **실시간 개수**로 판정한다(한 만큼은 인정) |
| 한쪽만 기록이 있음 | 기록이 있는 쪽이 이긴다 |
| 둘 다 기록이 없음 | 무효(취소와 같음). 랭킹 점수는 그대로 |
| 둘 다 화면을 닫음 | 다음에 로비(`/battle`)를 열 때 끝난 대결을 찾아 정산한다 |

### 2-7. 승패와 정산

- **정자세 개수**가 많은 쪽이 이긴다. 같으면 **전체 개수**, 그것도 같으면 무승부(`outcome()`).
- 정산(`battle_settle`)은 대결이 끝나거나 취소된 뒤 처음 상태를 확인한 요청이 한 번 한다.
  `settled` 표시로 두 번 반영되지 않는다(MongoDB는 `settled: false → true`를 바꾼 쪽만 반영).
- 탈퇴한 사람의 점수는 만들지 않는다. 상대는 정상적으로 반영된다.

## 3. 기기에서 보낸 값 검사

개수는 사용자 기기에서 센 값이라 조작할 수 있다. 서버는 **말이 안 되는 값만** 거른다(`homefit/logic/battle.py`).

| 함수 | 검사 |
|---|---|
| `clean_progress` (1초마다) | 정수인지, 0 ≤ 정자세 ≤ 전체 ≤ 300, **이전보다 줄지 않는지**, 흐른 시간 × 초당 1.5회 + 1보다 많지 않은지 |
| `clean_result` (최종 결과) | 친구 내기와 같은 검사(`challenge.plausible`: 자세 점수 = 정자세 비율, 제한 시간 + 5초 안), **카메라로 센 결과만**, 템포 값이 0 ~ 35초인지, 평균 템포가 0.66초보다 빠르지 않은지 |
| `finish_ok` (최종 결과) | 기록 시간이 실제로 흐른 시간 + 2초보다 길지 않은지, **실시간으로 보낸 개수보다 적지 않은지** |

## 4. 템포

- **평균 템포**(`avg_rep_sec`): 연속한 두 반복 사이 간격(초)의 평균. 한 번 하는 데 걸린 시간이다.
- **리듬 흔들림**(`tempo_sd`): 그 간격의 표준편차. 작을수록 일정한 속도로 했다는 뜻이다.
- 첫 반복은 언제 시작했는지 알 수 없어서 간격은 2회째부터 잰다. 간격이 2개 미만이면 리듬 흔들림은 비워 둔다.
- 계산: `static/js/pose/counter.js`의 `tempo()`. 결과 화면 표에 나와 상대와 비교할 수 있다. **승패에는 쓰지 않는다.**

## 5. 랭킹

### 5-1. 종목별 점수 (Elo)

- 대결은 같은 종목끼리만 붙으므로 **종목마다 점수를 따로** 둔다. 처음 점수는 1000점.
- 한 판이 끝나면 `Δ = round(32 × (S − E))`만큼 바뀐다. S는 이김 1 / 비김 0.5 / 짐 0,
  E = 1 / (1 + 10^((상대 점수 − 내 점수) / 400)). 상대는 −Δ. 같은 점수끼리 이기면 +16 / −16.
- 강한 상대를 이길수록 많이 오르고, 약한 상대에게 지면 많이 내려간다.
- 승패만 반영한다. 개수 차이 배수(M), 강자 보정(C), 노력 보너스(B)는 아직 **제안**이다([battle-scoring.md](battle-scoring.md) 4장).

### 5-2. 종합 점수

```
종합 점수 = 1000 + Σ w × max(0, 종목 점수 − 1000)
```

| 종목 | 반영 비율 w |
|---|---|
| 푸시업 | 1.0 |
| 스쿼트 | 0.8 |

- 1000점보다 낮은 종목은 0으로 친다. 새 종목에 도전했다가 종합 점수가 떨어지는 일이 없다.
- 한 종목에서 **3판**(`PLACEMENT_GAMES`)을 하기 전까지는 그 종목을 종합 점수에 넣지 않는다(배치 판).
- 예: 푸시업 1080(5판), 스쿼트 1040(3판) → 1000 + 1.0×80 + 0.8×40 = **1112**.
- 종합 랭킹의 승·패·무는 모든 종목을 더한 값이다. 순서는 종합 점수 → 승 수 → 먼저 가입한 순.
- 계산: `homefit/logic/battle.py`의 `overall_score()`, `overall_board()`, `standing()` (순수 함수, 테스트 있음).

### 5-3. 랭킹 화면 (`/ranking`)

- 위쪽 탭에서 **종합 / 푸시업 / 스쿼트**를 고른다(`/ranking`, `/ranking?exercise=pushup`, `/ranking?exercise=squat`).
  모르는 값이 오면 종합을 보여 준다.
- 각 탭은 상위 50명을 보여 준다. 전적(승·패·무)과 점수가 나오고, **내 줄은 민트색으로 표시**한다.
- 맨 위 카드에는 그 탭의 내 점수·순위·전적이, 그 아래 표에는 **종목별 내 점수·순위·전적과 종합 반영 여부**(배치 n/3 또는 × w)가 나온다.
- 다른 사람 이름은 `public_name()`으로 **아이디 앞 두 글자 + `***`** 만 보여 준다. 로그인 아이디가 드러나지 않는다.
- 순위는 "나보다 점수가 높은 사람 수 + 1"이다. 같은 점수는 같은 순위. 대결 기록이 없으면 순위는 "–".
- 로비에는 종목별 점수·순위와 종합 점수가, 대결 화면에는 **그 종목의** 내 점수와 상대 점수가 나온다.

## 6. 주소 (endpoints)

로그인해야 쓸 수 있다. POST는 모두 CSRF 토큰(`_csrf`)이 필요하다.

| 주소 | 방식 | 하는 일 | 응답 |
|---|---|---|---|
| `/battle` | GET | 로비. 종목별·종합 점수, 진행 중인 대결, 최근 대결 10개. 끝났는데 정산이 안 된 대결이 있으면 여기서 정산 | HTML |
| `/battle/queue` | POST `exercise` | 줄 서기(1.5초마다). 짝이 지어지면 대결 화면 주소를 준다 | `{"status": "waiting"}` / `{"status": "matched", "url"}` / `{"status": "error", "message"}` (모르는 운동은 400) |
| `/battle/leave` | POST | 대기열에서 나가기 | `{"status": "left"}` |
| `/battle/<id>` | GET | 대결 화면. 참가자가 아니면 404 | HTML |
| `/battle/<id>/sync` | POST `action` | `ready`(준비 완료) / `tick`(`reps`, `good_reps`) / `finish`(최종 결과 8개 값) / 빈 값(상태만). 1초마다 부른다 | `phase`, `error`, `time_limit`, `start_in`, `ready_left`, `me`, `other`(개수·준비·템포), 끝나면 `result`(승패, 점수 변화) |
| `/ranking` | GET `exercise`(선택) | 종합 또는 종목별 랭킹 상위 50명 | HTML |

## 7. 파일별 역할

| 파일 | 내용 |
|---|---|
| `homefit/logic/battle.py` | **핵심 규칙(순수 함수)**: 단계(`phase`), 승패(`outcome`), Elo(`elo`, `rating_change`), 값 검사(`clean_progress`, `clean_result`, `finish_ok`), 이름 가리기(`public_name`), 종목별 반영 비율 `WEIGHTS`와 종합 점수(`overall_score`, `overall_board`, `standing`), 예전 DB 옮기기(`replay`) |
| `homefit/logic/challenge.py` | 대결 종목 목록(`EXERCISES`), 공통 결과 검사(`plausible`). 친구 코인 내기 규칙도 여기 있다(대결과 별개) |
| `homefit/routes/battle.py` | 주소 6개. 요청을 받아 저장소와 규칙을 부르고 화면이나 JSON을 돌려준다 |
| `homefit/storage/accounts.py` | SQLite 저장: `battles`, `battle_queue`, `ratings` 표 |
| `homefit/storage/mongo_accounts.py` | MongoDB 저장. 함수 이름과 반환 모양이 SQLite와 같다 |
| `static/js/battle/lobby.js` | 대기열 화면: 1.5초마다 줄 서기, 짝이 지어지면 이동 |
| `static/js/battle/match.js` | 대결 화면: 1초마다 동기화, 동시 시작, 결과 표 |
| `static/js/pose/app.js`, `counter.js` | 카메라와 MediaPipe로 개수 세기, 위치 확인, 템포 계산 |
| `templates/battle_lobby.html`, `battle.html`, `ranking.html` | 로비, 대결, 랭킹 화면 |
| `tests/test_battle.py` | 규칙, 두 저장소(SQLite·MongoDB를 같은 테스트로), 웹 흐름, 랭킹 화면 |

## 8. 저장 구조

**SQLite**

```
battles(id, exercise, time_limit, creator, opponent, created, creator_ready, opponent_ready, start_at,
        creator_live, opponent_live, creator_result, opponent_result, settled, creator_delta, opponent_delta)
battle_queue(owner PK, exercise, joined, seen)
ratings(owner, exercise, rating, wins, losses, draws, PRIMARY KEY(owner, exercise))
```

**MongoDB**: 같은 이름의 컬렉션. `ratings`는 `{owner, exercise, delta, wins, losses, draws}` 문서이고
(점수 = 1000 + delta, `$inc` 한 번으로 갱신하려고), `(owner, exercise)`에 유일 인덱스가 있다.

- 종합 점수는 따로 저장하지 않는다. 볼 때마다 종목 점수에서 계산한다(`overall_board`).
- 예전 DB처럼 점수가 사람마다 하나뿐이면, 앱을 켤 때 **정산된 대결을 오래된 순서로 다시 계산**해 종목별 점수로 옮긴다(`replay`).
  MongoDB는 `meta`에 표시를 먼저 넣은 작업자 한 곳만 옮긴다.
- 계정을 지우면 그 사람의 점수와 대기열도 지운다. 대결 기록에는 상대 쪽 기록이 남고 이름은 "탈퇴한 사용자"로 보인다.

## 9. 테스트

```
uv run pytest -q tests/test_battle.py
```

- 규칙: 단계, 승패, Elo, 값 검사, 종합 점수(배치 판, 1000 미만 종목, 반올림), 종합 랭킹 묶기와 순위, 옛 기록 다시 계산.
- 저장소: SQLite와 MongoDB(mongomock)를 **같은 테스트**로 돌려 두 저장소가 똑같이 동작하는지 본다.
  짝 짓기, 준비, 실시간 개수, 최종 결과, 두 번 정산 방지, 종목별 점수, 종합 랭킹, 예전 DB 옮기기, 탈퇴.
- 웹: 두 사람이 실제로 줄 서고 대결해서 결과와 랭킹 탭(종합·푸시업·스쿼트), 이름 가리기, 내 줄 표시를 확인한다.
