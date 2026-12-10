// 홈핏 메이트 서비스 워커.
// - /static/ 파일(CSS·JS·그림·시범 영상)은 늘 서버에서 새로 받고, 받은 것을 저장해 둔다.
//   인터넷이 끊겼을 때만 저장본을 쓴다(네트워크 우선). 그래서 배포 후 옛 JS가 남는 일이 없다.
// - 화면(HTML)과 POST 요청은 항상 서버로 보낸다. 로그인한 사람의 정보가 기기에 남지 않게 하려는 것.
// 저장 방식을 바꿀 때만 VERSION을 올린다(파일 내용이 바뀌는 것은 상관없음).
const VERSION = 'homefit-static-v2';
const PRECACHE = [
  '/static/css/tokens.css',
  '/static/css/app.css',
  '/static/css/coach-v2.css',
  '/static/css/pose.css',
  '/static/js/page.js',
  '/static/img/mascot/bear/happy.webp',
  '/static/img/icon-192.png',
];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(VERSION).then((c) => c.addAll(PRECACHE)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  const url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== self.location.origin) return;

  if (url.pathname.startsWith('/static/')) {
    // 정적 파일: 서버에서 받아 저장해 두고, 받지 못하면(오프라인) 저장본
    event.respondWith(
      caches.open(VERSION).then((cache) =>
        fetch(req)
          .then((res) => {
            if (res.ok && res.type === 'basic' && !req.headers.has('range')) cache.put(req, res.clone());
            return res;
          })
          .catch(() => cache.match(req).then((hit) => hit || Response.error()))
      )
    );
    return;
  }

  if (req.mode === 'navigate') {
    // 화면: 항상 서버에서. 인터넷이 끊겼을 때만 안내 문구
    event.respondWith(fetch(req).catch(() => new Response(
      '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">' +
      '<title>홈핏 메이트</title><body style="font-family:sans-serif;padding:24px;background:#F0EBEA">' +
      '<h1>인터넷에 연결되어 있지 않아요</h1><p>연결된 뒤 다시 열어 주세요. 기록은 서버에 안전하게 있어요.</p>',
      { headers: { 'Content-Type': 'text/html; charset=utf-8' } }
    )));
  }
});

// ---------- 핏이 알림: 푸시를 받아 알림을 띄우고, 홈 화면 아이콘의 빨간 숫자(쉰 날짜)를 맞춘다 ----------
self.addEventListener('push', (event) => {
  let data = {};
  try { data = event.data ? event.data.json() : {}; } catch (e) { data = { title: '홈핏 메이트', body: event.data && event.data.text() }; }
  const title = data.title || '핏이가 기다려요';
  const options = {
    body: data.body || '',
    icon: data.icon || '/static/icons/icon-192.png',
    image: data.image,                 // 안드로이드: 단계별 핏이 그림을 크게 보여 준다
    tag: 'homefit-daily',              // 하루 알림이 쌓이지 않고 하나로 바뀐다
    renotify: true,
    data: { url: data.url || '/' },
  };
  const badge = Number(data.badge) || 0;
  const setBadge = ('setAppBadge' in self.navigator)
    ? (badge > 0 ? self.navigator.setAppBadge(badge) : self.navigator.clearAppBadge()).catch(() => {})
    : Promise.resolve();
  event.waitUntil(Promise.all([self.registration.showNotification(title, options), setBadge]));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || '/';
  event.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((list) => {
    for (const c of list) { if ('focus' in c) { c.navigate(url); return c.focus(); } }
    return self.clients.openWindow(url);
  }));
});
