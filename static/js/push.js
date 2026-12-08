/* 홈핏 메이트: 서비스 워커 등록, 아이콘 배지, 알림 설정 화면 */
(function () {
  const supported = 'serviceWorker' in navigator;
  const reg = supported ? navigator.serviceWorker.register('/static/sw.js', { scope: '/' }).catch(() => null) : Promise.resolve(null);

  // 홈 화면 아이콘의 빨간 숫자 = 쉰 날짜 (body 의 data-badge 로 받는다)
  const badge = Number(document.body.dataset.badge || 'NaN');
  if (!Number.isNaN(badge) && 'setAppBadge' in navigator) {
    (badge > 0 ? navigator.setAppBadge(badge) : navigator.clearAppBadge()).catch(() => {});
  }

  const box = document.getElementById("push");
  if (!box) return;
  const csrf = box.dataset.csrf;
  const status = box.querySelector('[data-push-status]');
  const hourSel = box.querySelector('select[name=hour]');
  const say = (msg) => { status.textContent = msg; };
  const post = (url, data) => fetch(url, { method: 'POST', body: new URLSearchParams({ _csrf: csrf, ...data }) }).then((r) => r.json());
  const standalone = window.matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  const isIOS = /iP(hone|ad|od)/.test(navigator.userAgent);

  if (!supported || !('PushManager' in window) || !('Notification' in window)) {
    say(isIOS && !standalone
      ? '아이폰은 Safari 공유 버튼 → "홈 화면에 추가"로 설치한 앱에서만 알림을 켤 수 있어요.'
      : '이 브라우저는 알림을 지원하지 않아요.');
    box.querySelectorAll('button').forEach((b) => { b.disabled = true; });
    return;
  }

  const b64ToBytes = (s) => {
    const pad = '='.repeat((4 - (s.length % 4)) % 4);
    const raw = atob((s + pad).replace(/-/g, '+').replace(/_/g, '/'));
    return Uint8Array.from(raw, (c) => c.charCodeAt(0));
  };

  async function enable() {
    say('알림 권한을 요청하는 중…');
    const perm = await Notification.requestPermission();
    if (perm !== 'granted') { say('알림이 허용되지 않았어요. 휴대폰 설정 → 알림에서 홈핏 메이트를 허용해 주세요.'); return; }
    const r = await reg; if (!r) { say('알림 준비에 실패했어요. 잠시 후 다시 시도해 주세요.'); return; }
    const { key } = await fetch('/push/key').then((x) => x.json());
    let sub = await r.pushManager.getSubscription();
    if (!sub) sub = await r.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(key) });
    const res = await post('/push/subscribe', { subscription: JSON.stringify(sub), hour: hourSel.value });
    if (res.ok) { box.classList.add('on'); say(`매일 ${hourSel.value}시에 핏이 알림을 보내 드릴게요.`); }
    else say(res.error || '알림 등록에 실패했어요.');
  }

  async function disable() {
    const r = await reg; const sub = r && await r.pushManager.getSubscription();
    if (sub) await sub.unsubscribe();
    await post('/push/unsubscribe', { endpoint: sub ? sub.endpoint : '' });
    box.classList.remove('on'); say('알림을 껐어요.');
    if ('clearAppBadge' in navigator) navigator.clearAppBadge().catch(() => {});
  }

  box.querySelector('[data-push-on]').addEventListener('click', () => enable().catch((e) => say('알림을 켜지 못했어요: ' + e.message)));
  box.querySelector('[data-push-off]').addEventListener('click', () => disable().catch(() => say('알림을 끄지 못했어요.')));
  hourSel.addEventListener('change', async () => {
    if (!box.classList.contains('on')) return;
    await post('/push/hour', { hour: hourSel.value }); say(`알림 시각을 매일 ${hourSel.value}시로 바꿨어요.`);
  });
  box.querySelector('[data-push-test]').addEventListener('click', async () => {
    const res = await post('/push/test', {});
    say(res.sent ? '테스트 알림을 보냈어요. 잠시 후 도착해요.' : '먼저 알림을 켜 주세요.');
  });
})();
