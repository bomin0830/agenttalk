/* AgentTalk 알림용 서비스 워커: 알림을 띄우고(폰 크롬은 new Notification 이 안 됨), 누르면 그 방을 연다. 캐시·푸시 없음. */
'use strict';
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const key = (e.notification.data || {}).key || '';
  e.waitUntil(self.clients.matchAll({type: 'window', includeUncontrolled: true}).then(cs => {
    const c = cs[0];
    if (c) { c.postMessage({openRoom: key}); return c.focus(); }
    return self.clients.openWindow('/#room=' + encodeURIComponent(key));
  }));
});
