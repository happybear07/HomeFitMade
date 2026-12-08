/* 핏이 알림 서비스 워커: 푸시를 받아 알림을 띄우고, 홈 화면 아이콘의 빨간 숫자(쉰 날짜)를 맞춘다. */
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()));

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
