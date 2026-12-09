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
  '/static/img/bear/happy.webp',
  '/static/img/bear/happy.svg', // 성장 화면(fit_growth)의 몸 그림이 아직 옛 곰 머리를 쓴다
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
