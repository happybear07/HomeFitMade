# 인터넷 배포 (휴대폰에서 접속)

고정 주소 **https://<아이디>.pythonanywhere.com** 으로 PythonAnywhere 무료(Beginner) 계정에 올려 둡니다.
실행할 때마다 주소가 바뀌는 터널 방식이 아니라, 서버에 코드와 데이터를 저장해 두고 계속 켜 두는 방식입니다.
계정·운동 기록·암호화 키는 서버의 `data/` 폴더에 파일로 남기 때문에 웹앱을 다시 시작해도 사라지지 않습니다.

## 처음 한 번 설정

1. https://www.pythonanywhere.com 에서 Beginner(무료) 계정을 만듭니다.
2. **Consoles → Bash** 를 열고 실행합니다.
   ```
   git clone -b main https://github.com/happybear07/HomeFitMade.git
   python3.11 -m venv ~/.venvs/homefit
   ~/.venvs/homefit/bin/pip install -r HomeFitMade/requirements.txt
   ```
3. **Web → Add a new web app → Manual configuration → Python 3.11** 을 고릅니다.
4. Web 탭에서
   - **Virtualenv**: `/home/<아이디>/.venvs/homefit`
   - **Static files**: URL `/static/` → Directory `/home/<아이디>/HomeFitMade/static`
   - **Force HTTPS**: 켜기
5. **WSGI configuration file** 링크를 열어 내용을 모두 지우고 `pythonanywhere_wsgi.py` 내용을 붙여 넣은 뒤 `USERNAME` 을 본인 아이디로 바꿉니다.
6. 초록색 **Reload** 버튼을 누르고 휴대폰에서 `https://<아이디>.pythonanywhere.com` 에 접속합니다.

## 코드를 고친 뒤 반영

```
cd ~/HomeFitMade && git pull
```

그다음 Web 탭에서 **Reload** 를 누릅니다.

## 주의

- 무료 웹앱은 1개월마다 만료되므로 Web 탭의 **Run until 1 month from today** 버튼을 눌러 연장합니다.
- 관리자 권한은 로컬(127.0.0.1)에서 만든 첫 계정만 받으므로 인터넷 배포에서는 관리자 화면이 열리지 않습니다. 시범 영상은 저장소의 `static/videos/` 에 있는 것을 그대로 씁니다.
- `data/` 의 `accounts.sqlite3`, `account_data.key`, `secret_key` 는 서버에서 자동으로 만들어지며 Git에 올리지 않습니다.
