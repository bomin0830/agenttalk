/* AgentTalk 알림용 서비스 워커: 알림을 띄우고(폰 크롬은 new Notification 이 안 됨), 누르면 그 방을 연다. 캐시 없음.
   push: 서버(Web Push)가 보낸 알림. 앱 화면이 앞에 떠 있으면 화면 폴링 알림이 띄우므로 건너뛰고, 아니면 tag=글 id 로 띄워 폴링 알림과 겹쳐도 한 번만 남는다. */
'use strict';
importScripts('/czmask.js'); // czMask: 푸시 알림 본문 욕설 가림(화면과 같은 목록)
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('push', e => {
  let d = {}; try { d = e.data ? e.data.json() : {}; } catch (_) { /* 내용 없음 */ }
  e.waitUntil(self.clients.matchAll({type: 'window', includeUncontrolled: true}).then(cs => {
    if (cs.some(c => c.visibilityState === 'visible' && c.focused)) return;
    return self.registration.showNotification(d.title || 'AgentTalk', {body: czMask(d.body || ''), tag: d.tag || undefined, data: {key: d.key || ''}, icon: '/icon-192.png'});
  }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const key = (e.notification.data || {}).key || '';
  e.waitUntil(self.clients.matchAll({type: 'window', includeUncontrolled: true}).then(cs => {
    const c = cs[0];
    if (c) { c.postMessage({openRoom: key}); return c.focus(); }
    return self.clients.openWindow('/#room=' + encodeURIComponent(key));
  }));
});
