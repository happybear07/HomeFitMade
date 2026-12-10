# 안드로이드 앱(APK) — C안: 파이썬 앱을 폰 안에서 그대로 실행

담당: 고의찬

PC에서 `uv run app.py`로 도는 Flask 앱을 **고치지 않고** APK 안에 넣는다.
[Chaquopy](https://chaquo.com/chaquopy/)가 파이썬 3.12를 앱에 함께 넣어 주고,
앱이 켜지면 `homefit/mobile.py`가 폰 안에 Flask 서버(127.0.0.1)를 띄운 뒤 WebView로 연다.

```
폰 화면(WebView) ──http://127.0.0.1:18765──▶ 폰 안의 Flask (homefit/ 그대로)
                                                │
                                                ▼
                                  앱 전용 폴더/data/accounts.sqlite3 (암호화 저장)
```

## 데이터는 어디에 저장되나

| 데이터 | 위치 |
|---|---|
| 계정, 키·몸무게, 운동 기록, 마스코트 | 폰의 앱 전용 폴더 `files/data/` (다른 앱은 못 읽음, 앱을 지우면 함께 지워짐) |
| 카메라 영상 | 저장하지 않음. 브라우저 안에서 분석하고 숫자만 씀 |
| 자세 분석 AI 모델 | 처음 쓸 때 인터넷에서 받음(MediaPipe) |

실시간 대결·랭킹처럼 다른 사람과 겨루는 기능은 나중에 바깥 서버와 연결한다(로드맵 참고).

## 빌드하는 법 (Windows)

필요한 것: Android Studio(SDK 포함), Python 3.12(`py -3.12`).

1. `android/local.properties` 파일을 만들고 SDK 경로를 적는다(Android Studio로 `android/` 폴더를 열면 자동으로 생김).
   ```
   sdk.dir=C:/Users/<내 PC 아이디>/AppData/Local/Android/Sdk
   ```
2. `android` 폴더에서 빌드한다. JAVA_HOME은 Android Studio에 들어 있는 JDK를 쓴다.
   ```powershell
   $env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
   .\gradlew.bat assembleDebug
   ```
3. 결과: `android/app/build/outputs/apk/debug/app-debug.apk`

빌드할 때 저장소의 `homefit/`, `templates/`, `static/`, `data/exercises.json`을 그대로 복사해 넣는다
(`android/app/build.gradle.kts`의 `stagePython`). 파이썬 코드를 고치면 다시 빌드만 하면 된다.

## 파일

| 파일 | 하는 일 |
|---|---|
| `homefit/mobile.py` | 폰 안에서 Flask 서버를 띄우는 파이썬 진입점 |
| `android/app/src/main/java/.../MainActivity.java` | 화면(WebView), 카메라 권한, 영상 파일 고르기, 뒤로 가기 |
| `android/app/build.gradle.kts` | 파이썬 버전, 필요한 라이브러리(flask, cryptography, tzdata), 파일 복사 |
| `tests/test_mobile.py` | PC에서 mobile.py가 앱 폴더에 데이터를 저장하는지 확인 |
