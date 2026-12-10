// 모든 화면에서 쓰는 작은 동작 모음.
// 보안 정책(CSP) 때문에 HTML 안에 <script>나 onsubmit=... 를 쓰지 않고 여기서 연결한다.
(function () {
  'use strict';

  // 1) data-confirm이 붙은 폼은 제출 전에 한 번 묻는다 (그만하기, 계정 삭제)
  document.querySelectorAll('form[data-confirm]').forEach(function (form) {
    form.addEventListener('submit', function (e) {
      if (!window.confirm(form.dataset.confirm)) e.preventDefault();
    });
  });

  // 1-1) data-autosubmit 스위치는 바꾸는 즉시 저장한다 (카메라 성장 연구소 설정)
  document.querySelectorAll('input[data-autosubmit]').forEach(function (input) {
    input.addEventListener('change', function () { input.form.requestSubmit(); });
  });

  // 2) 관리자 화면: 고른 영상 파일 이름을 보여 준다
  var file = document.getElementById('file');
  var fileName = document.getElementById('file-name');
  if (file && fileName) {
    file.addEventListener('change', function (e) {
      var f = e.target.files[0];
      fileName.textContent = f ? f.name : '영상 파일 선택';
    });
  }

  // 3) 내 정보 화면: 고른 난이도의 설명으로 바꿔 보여 준다
  var hint = document.getElementById('level-hint');
  if (hint && hint.dataset.hints) {
    var hints = JSON.parse(hint.dataset.hints);
    document.querySelectorAll('input[name="level"]').forEach(function (r) {
      r.addEventListener('change', function () { hint.textContent = hints[r.value] || ''; });
    });
  }

  // 4) 운동·휴식 타이머 (timer.js가 먼저 실려 있을 때만)
  if (window.HomefitTimer) {
    var count = document.getElementById('count');
    var btn = document.getElementById('timer-btn');
    if (count && btn) {
      HomefitTimer.workTimer({
        seconds: Number(count.dataset.timerSeconds),
        display: count,
        button: btn,
        form: document.getElementById('set-done'),
      });
    }
    var rest = document.getElementById('rest-time');
    if (rest) {
      var ring = document.getElementById('ring');
      HomefitTimer.restTimer({
        seconds: Number(rest.dataset.seconds),
        display: rest,
        ring: ring,
        circumference: ring ? 2 * Math.PI * Number(ring.getAttribute('r')) : 0,
        nextUrl: document.getElementById('next').href,
      });
    }
  }

  // 5) 앱 아이콘 숫자 배지: 운동을 쉰 날짜(핏이 알림과 같은 숫자) (서버가 body의 data-badge에 넣어 준다)
  //    홈 화면에 설치한 앱에서만 보인다(크롬·엣지 PC, 아이폰 홈 화면 앱). 지원하지 않으면 아무 일도 없다.
  //    로그인 전 화면(data-badge 비어 있음)이나 목표를 채우면(0) 배지를 지운다.
  if ('setAppBadge' in navigator && document.body.dataset.badge !== undefined) {
    var left = Number(document.body.dataset.badge || 0);
    var done = left > 0 ? navigator.setAppBadge(left) : navigator.clearAppBadge();
    if (done && done.catch) done.catch(function () { /* 권한이 없거나 설치 전이면 무시 */ });
  }

  // 6) PWA: 홈 화면에 설치할 수 있도록 서비스 워커 등록 (https 또는 localhost에서만 동작)
  var me = document.currentScript;
  if ('serviceWorker' in navigator && me && me.dataset.sw) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register(me.dataset.sw).catch(function () { /* 설치 기능만 빠지고 앱은 그대로 동작 */ });
    });
  }
})();
