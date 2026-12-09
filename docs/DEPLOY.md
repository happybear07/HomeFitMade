# 인터넷 배포 (휴대폰에서 접속)

고정 주소 **https://<아이디>.pythonanywhere.com** 으로 PythonAnywhere 무료(Beginner) 계정에 올려 둡니다.
실행할 때마다 주소가 바뀌는 터널 방식이 아니라, 서버에 코드와 데이터를 저장해 두고 계속 켜 두는 방식입니다.
계정·운동 기록·암호화 키는 서버의 `data/` 폴더에 파일(SQLite)로 남기 때문에 웹앱을 다시 시작해도 사라지지 않습니다.

> 무료 계정은 외부로 HTTP/HTTPS만 나갈 수 있어 MongoDB Atlas 같은 외부 DB에는 연결할 수 없습니다.
> 이 배포는 서버 디스크의 SQLite를 그대로 씁니다.

## 처음 한 번 설정

1. https://www.pythonanywhere.com 에서 Beginner(무료) 계정을 만듭니다.
2. **Consoles → Bash** 를 열고 실행합니다. 지금 배포용 코드는 `gochan/deploy-pythonanywhere` 브랜치에 있습니다.
   팀이 `main`으로 병합한 뒤에는 `-b main` 으로 바꿉니다.
   ```
   git clone -b gochan/deploy-pythonanywhere https://github.com/happybear07/HomeFitMade.git
   python3.11 -m venv ~/.venvs/homefit
   ~/.venvs/homefit/bin/pip install -r HomeFitMade/requirements.txt
   ```
   `requirements.txt`는 `uv.lock`과 같은 버전으로 고정되어 있습니다. 의존성을 바꿨다면 로컬에서
   `uv export --no-dev --no-hashes --no-emit-project --format requirements-txt -o requirements.txt` 로 다시 만듭니다.
3. **Web → Add a new web app → Manual configuration → Python 3.11** 을 고릅니다.
4. Web 탭에서
   - **Virtualenv**: `/home/<아이디>/.venvs/homefit`
   - **Static files**: URL `/static/` → Directory `/home/<아이디>/HomeFitMade/static`
   - **Force HTTPS**: 켜기
5. **WSGI configuration file** 링크를 열어 내용을 모두 지우고 `pythonanywhere_wsgi.py` 내용을 붙여 넣은 뒤 `USERNAME` 을 본인 아이디로 바꿉니다.
6. 초록색 **Reload** 버튼을 누르고 휴대폰에서 `https://<아이디>.pythonanywhere.com` 에 접속합니다.
7. 회원가입 → 내 정보 → 루틴 → 운동 → 기록까지 한 번 끝까지 해 보고, 운동한 날짜가 한국 날짜로 찍히는지 확인합니다.

## 코드를 고친 뒤 반영

```
cd ~/HomeFitMade && git pull
~/.venvs/homefit/bin/pip install -r requirements.txt   # requirements.txt가 바뀐 경우만
```

그다음 Web 탭에서 **Reload** 를 누릅니다.

## WSGI 진입점이 해 주는 것

- **한국 날짜:** 서버 시계는 UTC지만 앱이 `homefit/clock.py`에서 한국 날짜(Asia/Seoul)로 기록하므로 따로 설정할 것이 없습니다.
- **.env 읽기:** 프로젝트 폴더에 `.env`가 있으면 읽습니다. 예를 들어 `ADMIN_USERNAMES=내아이디`를 넣으면 그 아이디로 가입할 때 관리자가 됩니다.
- **https 쿠키:** 로그인 쿠키를 https에서만 보냅니다(`SESSION_COOKIE_SECURE`).
- **관리자 없음:** 로컬 PC에서는 127.0.0.1에서 만든 첫 계정이 영상 관리자가 되지만, 배포에서는 `LOCAL_ADMIN_SIGNUP=False`라서
  누가 먼저 가입해도 관리자가 되지 않습니다. 서버 앞단을 거치면 바깥 사용자도 127.0.0.1로 보일 수 있어서 접속 주소만으로는 믿을 수 없습니다.
  관리자 화면이 열리지 않으므로 시범 영상은 저장소의 `static/videos/` 에 있는 것을 그대로 씁니다.

## 데이터 백업 (꼭 하기)

- `data/` 의 `accounts.sqlite3`, `account_data.key`, `secret_key` 는 서버에서 처음 실행할 때 자동으로 만들어지며 Git에 올리지 않습니다.
- **`account_data.key` 를 잃으면 암호화된 신체정보·운동 기록을 다시 열 수 없습니다.** Files 탭에서 이 파일을 내려받아
  팀에서 정한 한 곳에 비공개로 보관합니다. 공개 저장소, 단톡방, 이메일에는 올리지 않습니다.
- 시연 전에 `accounts.sqlite3` 도 같이 내려받아 두면 문제가 생겼을 때 되돌릴 수 있습니다.

## 주의

- 무료 웹앱은 일정 기간이 지나면 멈추므로, Web 탭에 표시된 만료일 전에 연장 버튼(**Run until ... from today**)을 누릅니다.
- 화면이 안 뜨면 Web 탭의 **Error log** 를 먼저 봅니다.
