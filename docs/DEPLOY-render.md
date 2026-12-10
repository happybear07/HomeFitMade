# Render + MongoDB Atlas 배포 가이드

로컬에서는 지금처럼 `uv run app.py` 한 줄로 돌아갑니다(SQLite, `data/` 폴더). 이 문서는 인터넷 주소로 서비스하고, 휴대폰에 앱처럼 설치하는 방법입니다.

| 구성 | 쓰는 것 | 무료 한도에서 알아 둘 점 |
|---|---|---|
| 웹 서버 | Render 무료 웹 서비스 (Docker) | 15분 동안 접속이 없으면 잠들고, 다음 접속 때 깨어나는 데 1분쯤 걸려요. 서버 디스크는 재시작하면 지워져요. |
| DB | MongoDB Atlas 무료(M0) | 512MB, 초당 100회 작업 정도. 수업 시연에는 충분해요. |
| 앱 설치 | PWA (홈 화면에 추가) | 스토어 등록 없이 휴대폰 홈 화면에 아이콘으로 설치돼요. |

> PythonAnywhere 무료 계정은 외부 DB(Atlas)에 접속할 수 없어서, Atlas를 쓰려면 Render 쪽을 씁니다. PythonAnywhere 방식은 [DEPLOY.md](DEPLOY.md)에 그대로 있어요.

계정 만들기(Render, Atlas)와 비밀번호 입력은 각자 직접 합니다.

## 1. MongoDB Atlas 준비

1. Atlas에서 **무료(M0) 클러스터**를 만들어요. 지역은 Render와 가까운 **Seoul(ap-northeast-2)** 또는 **Singapore(ap-southeast-1)**.
2. **Database Access** → DB 사용자 추가. 아이디/비밀번호는 비밀번호 관리자에 저장하고, 권한은 `readWrite` (DB 이름 `homefit`)만 줘요.
3. **Network Access** → `0.0.0.0/0` 허용. Render 무료 서버는 나가는 IP가 고정이 아니라서 이렇게 해야 해요. 대신 DB 비밀번호를 길고 무작위로 만들어요.
4. **Connect → Drivers** 에서 `mongodb+srv://...` 주소를 복사해요. 이게 `MONGODB_URI`예요.

## 2. 비밀 키 두 개 만들기

```powershell
uv run python -c "import secrets; print(secrets.token_hex(32))"
```
```powershell
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

- 첫 번째는 `SECRET_KEY`(로그인 쿠키 서명). render.yaml을 쓰면 Render가 대신 만들어 주니 생략해도 돼요.
- 두 번째는 `DATA_KEY`(키·몸무게·기록 암호화). **잃어버리면 DB의 개인정보를 영영 못 읽어요.** 팀 비밀번호 관리자 같은 안전한 곳에 백업해요. 채팅방, 깃허브, 문서에 붙여 넣지 않아요.
- 앱은 처음 실행할 때 키의 지문을 DB에 적어 두고, 다른 키로 켜지면 데이터를 망가뜨리지 않도록 시작을 멈춰요.

## 3. Render 서비스 만들기

1. Render → **New → Blueprint** → 이 GitHub 저장소를 골라요. `render.yaml`대로 서비스가 만들어져요.
   (배포할 브랜치는 Blueprint 설정에서 고릅니다. 팀이 합친 브랜치를 고르세요.)
2. `sync: false` 값들을 넣어요.
   - `DATA_KEY`: 2단계 두 번째 값
   - `MONGODB_URI`: 1단계 주소
   - `ADMIN_USERNAMES`: 영상 관리자가 될 아이디(예: `gochan`). 이 아이디로 **가입하는 순간** 관리자가 돼요. 아무나 먼저 그 아이디로 가입하지 못하게, 배포하자마자 바로 가입해 두세요.
3. 배포가 끝나면 `https://homefit-mate-xxxx.onrender.com/healthz` 가 `{"ok": true}`를 보여 주는지 확인해요.

이미 가입한 아이디에 관리자 권한을 주려면 Render의 **Shell** 탭에서:

```powershell
/app/.venv/bin/flask --app app grant-admin 아이디
```

## 4. 휴대폰에 앱으로 설치 (PWA)

- **안드로이드(Chrome):** 사이트 접속 → 메뉴 → **앱 설치** / **홈 화면에 추가**
- **아이폰(Safari):** 공유 버튼 → **홈 화면에 추가**

https 주소여야 설치와 카메라(자세 분석)가 돼요. Render 주소는 기본으로 https예요.

## 배포 모드에서 바뀌는 것 (`APP_ENV=production`)

| 항목 | 로컬 | 배포 |
|---|---|---|
| 저장소 | SQLite (`data/`) | MongoDB Atlas (`MONGODB_URI`가 있으면) |
| 키 | `data/`의 파일 | 환경 변수 `SECRET_KEY`, `DATA_KEY` (없으면 앱이 켜지지 않음) |
| 첫 가입자 관리자 | 127.0.0.1에서 만든 첫 계정 | 없음. `ADMIN_USERNAMES`로만 |
| 시범 영상 업로드 | 됨 | 꺼짐(서버 디스크가 재시작 때 지워짐) |
| 가입 동의 체크 | 없음 | 건강 정보 수집 동의 + 개인정보 처리방침 링크 |
| 쿠키 | http 허용 | https 전용 + HSTS |
| 접속 IP | 그대로 | Render 프록시의 `X-Forwarded-For` 한 단계만 믿음 |

모든 모드에서 공통: CSP(외부 스크립트는 MediaPipe용 jsdelivr만), 로그인 IP 제한(10분 30회)과 아이디 제한(5회), 가입 IP 제한(1시간 5회), CSRF 토큰, 비밀번호 scrypt 해시.

## 시범 영상

배포 서버에서는 업로드가 꺼져 있어요. 지금 저장소에 들어 있는 26개(`static/videos/*.mp4`, 장선민이 만든 시범 영상, v1.8.3)는 이미 Git에 올라가 있어서 그대로 함께 배포돼요. `.gitignore`의 `static/videos/*.mp4` 줄은 **새로** 넣는 파일만 막아요. 영상을 바꾸거나 더하려면 용량이 작은 mp4(각 10MB 이하 권장)를 `static/videos/운동id.mp4`로 넣고 `git add -f static/videos/운동id.mp4`로 커밋하세요. 도식 영상을 실제 시범 영상으로 바꾸면 `.homefit_samples.json`의 크기·해시와 달라지므로 "검증 안 된 도식" 안내 문구가 저절로 사라져요. 영상이 없는 운동은 그림 설명만 보여 줘요.

## 자세 분석과 내기

- 카메라 영상은 **브라우저 안에서만** 분석해요(MediaPipe Pose, jsdelivr에서 받아요). 서버로는 개수·점수 숫자만 가요.
- 내기는 앱 코인만 걸 수 있어요. 코인은 운동으로만 얻고, 돈으로 사거나 바꿀 수 없어요.
- 개수는 사용자 기기에서 센 값이라 조작할 수 있어요. 서버는 시간 대비 말이 안 되는 값만 걸러요(`homefit/logic/challenge.py`의 `plausible`).

## 로컬에서 배포 모드 미리 해 보기

`.env.example`을 `.env`로 복사해 값을 넣고 `uv run app.py`. `APP_ENV=production`이면 https 전용 쿠키라서 http://127.0.0.1 에서는 로그인이 안 되니, 로컬 확인 때는 `SESSION_COOKIE_SECURE=false`도 넣어요.

## 문제가 생기면

- **앱이 안 켜지고 로그에 `SECRET_KEY`/`DATA_KEY`가 보임:** 환경 변수가 빠졌어요.
- **`RuntimeError`(키 지문 불일치):** DB를 만들 때와 다른 `DATA_KEY`를 넣었어요. 백업한 원래 키를 넣으세요.
- **MongoDB 접속 시간 초과:** Atlas Network Access에 `0.0.0.0/0`이 있는지, URI의 비밀번호에 특수문자가 있으면 URL 인코딩했는지 확인해요.
- **첫 접속이 느림:** 무료 서버가 잠들었다 깨는 중이에요(1분쯤).
