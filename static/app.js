/* AgentTalk 화면. 데이터는 로컬 서버(/api)에서만. 모든 글은 이스케이프한 뒤 태그를 붙이고, md 는 DOMPurify 로 정리한다. */
'use strict';
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icon = n => `<svg class="i"><use href="#i-${n}"/></svg>`;

const reEsc = x => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const rootPfx = () => S.cfg.root ? S.cfg.root.replace(/\/?$/, '/') : '';
const S = {
  cfg: {root: '', roomsRel: 'docs/rooms/', master: 'master', jiraSite: '', jiraTargets: {}, docDirs: ['docs']}, // /api/config
  rooms: [], active: null, filter: 'ALL', q: '',
  room: null, msgs: [], typing: [], msgsSig: '', showAll: false,
  replyTo: null, pending: [], files: [], msel: {}, // msel: 중복 선택 결정 카드에서 고른 선택지 {메시지 id: Set} // 첨부 사진 [{name,data}] · 일반 파일 [{name,size,data(base64)}]
  docs: [], docIdx: 0, docText: '', docSig: '',
  repos: null,
  mq: {open: false, q: '', idx: -1}, // MD 뷰어 문서 검색: 검색어, 현재 일치 순번
  sq: {open: false, q: '', hits: [], idx: -1}, // 방 안 대화 검색: 일치 메시지 id(오래된→최신), 현재 위치
  jira: {key: null, open: false, info: null, busy: false}, // 상단 Jira 드롭다운(열 때 서버에서 지금 상태 조회)
  dcur: {}, // 결정 카드 묶음에서 지금 보이는 카드 {묶음 첫 글 id: 글 id}
  dgIds: {}, dbulk: null, // 묶음 카드 순서(파일 순서) · 「권장안으로 나머지 모두 선택」 확정 대기 {key}
};

// ---------- 방별 초안(입력 글·답장 대상·첨부 대기) ----------
const DKEY = k => 'agenttalk.draft.' + k;
const drafts = {}; // 메모리 사본(첨부가 커서 localStorage 에 못 넣는 경우 대비)
const hasDraft = d => !!(d && ((d.text || '').trim() || d.replyTo || (d.pending || []).length || (d.files || []).length));
function readDraft(k) {
  if (k in drafts) return drafts[k];
  try { return drafts[k] = JSON.parse(localStorage.getItem(DKEY(k)) || 'null'); } catch (e) { return drafts[k] = null; }
}
function draftPreview(d) {
  const t = (d.text || '').trim().replace(/\s+/g, ' ');
  const n = (d.pending || []).length + (d.files || []).length;
  return t || (n ? `첨부 ${n}개` : d.replyTo ? `@${d.replyTo.who}에게 답장` : '');
}
function saveDraft(k = S.active) {
  if (!k) return;
  const d = {text: $('chatInput').value, replyTo: S.replyTo, pending: S.pending.slice(), files: S.files.slice()};
  if (!hasDraft(d)) { drafts[k] = null; localStorage.removeItem(DKEY(k)); return; }
  drafts[k] = d;
  try { localStorage.setItem(DKEY(k), JSON.stringify(d)); }
  catch (e) { try { localStorage.setItem(DKEY(k), JSON.stringify(Object.assign({}, d, {pending: [], files: []}))); } catch (e2) { /* 저장 공간 부족: 메모리에만 */ } }
}
function loadDraft(k) {
  const d = readDraft(k) || {};
  $('chatInput').value = d.text || '';
  S.replyTo = d.replyTo || null; S.pending = (d.pending || []).slice(); S.files = (d.files || []).slice();
  renderImgs(); renderReply();
}
function clearDraft(k) { drafts[k] = null; localStorage.removeItem(DKEY(k)); }

// ---------- 서버 ----------
async function api(path, body) {
  const opt = body === undefined ? {cache: 'no-store'} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)};
  const r = await fetch(path, opt);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) { const e = new Error(j.code || ('http_' + r.status)); e.detail = j.detail; throw e; }
  return j;
}
const enc = k => encodeURIComponent(k);
const tmuxMode = () => S.cfg.mode === 'tmux'; // Orca 없이 tmux 로 에이전트를 띄우는 설치
const launching = a => !!a.launchingAt && Date.now() / 1000 - a.launchingAt < 60; // 띄우기 시작 뒤 60초(서버 LAUNCH_GRACE)
// 세션이 죽었는데 상태만 남은 방. requested 는 실제로 띄우기를 시작한 방(launchingAt)만 — request-agent 요청만 있는 방은 아님
const stalled = room => { const a = room.agent || {}; return tmuxMode() && !room.fixed && room.sessionAlive === false && !launching(a) && (a.state === 'running' || (a.state === 'requested' && !!a.launchingAt)); };
const errText = e => e.message === 'tmux_missing' ? e.detail : '실패: ' + e.message;

// ---------- 시각 ----------
function hm(ts) {
  if (!ts) return '';
  const d = new Date(ts), n = new Date();
  const same = d.toDateString() === n.toDateString();
  const t = d.toLocaleTimeString('ko-KR', {hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Seoul'});
  return same ? t : `${d.getMonth() + 1}/${d.getDate()} ${t}`;
}

// ---------- 목록 ----------
const isDec = r => r.pending.length > 0;
function filtered() {
  const q = S.q.trim().toLowerCase();
  return S.rooms.filter(r => {
    if (S.filter === 'DECISION' && !isDec(r)) return false;
    if (S.filter === 'WORKING' && isDec(r)) return false;
    if (!q) return true;
    return r.key.toLowerCase().includes(q) || r.title.toLowerCase().includes(q) || r.agents.some(a => a.toLowerCase().includes(q));
  }).sort((a, b) => (isDec(b) - isDec(a)) || (b.lastId || b.lastTs).localeCompare(a.lastId || a.lastTs));
}
const avImg = r => r && r.avatar ? `<img class="avimg" src="/avatar/${enc(r.avatar)}" alt="">` : '';
function avText(r) { return r.fixed ? r.title.slice(0, 2) : r.key.replace(/^[A-Z][A-Z0-9]+-(?=\d)/, '').replace(/^T-/, 'T'); }
function roomHtml(r) {
  const d = isDec(r), act = r.key === S.active;
  const typ = !d && r.typing && r.typing.length;
  const dr = !act && readDraft(r.key);
  const prev = d ? esc(czMask(`[결정요청] ${r.pending[r.pending.length - 1].title}`)) : hasDraft(dr) ? `<span class="dr">[임시]</span> ${esc(czMask(draftPreview(dr)))}` : esc(typ ? `${r.typing[0]} 입력중…` : czMask(r.preview));
  const live = r.agentState === 'running' || r.fixed;
  return `<div class="room ${act ? 'active' : ''} ${d ? 'isdec' : ''}" data-act="select" data-k="${esc(r.key)}">
   <div class="wrap"><div class="av ${d ? 'dec' : ''} ${r.avatar ? 'hasimg' : ''}">${r.avatar ? avImg(r) : esc(avText(r))}${d ? '<span class="pulse" title="결정 필요"></span>' : `<span class="dot ${live ? 'live' : ''}" title="${live ? '에이전트 있음' : '에이전트 없음'}"></span>`}</div>
   <div class="info"><div class="l1"><span class="row" style="min-width:0;gap:5px">${d ? `<span class="acc-t">${icon('pin')}</span>` : ''}<span class="k">[${esc(r.fixed ? '고정' : r.key)}]</span><h3>${esc(r.title)}</h3></span><span class="row" style="gap:2px;flex-shrink:0">${r.fixed ? '' : `<button class="pinb ${r.pinned ? 'on' : ''}" data-act="pin" data-k="${esc(r.key)}" title="${r.pinned ? '고정 해제' : '고정 방으로 고정'}">${icon('pin')}</button>`}<span class="tm">${esc(hm(r.lastTs))}</span></span></div>
   <div class="l2"><span class="ag">${esc(r.agents.slice(0, 4).join(', ') || '에이전트 대기')}</span><span class="st ${d ? 'dec' : ''}">${d ? '결정필요' : '진행중'}</span></div>
   <div class="l3"><span class="pv ${typ && !hasDraft(dr) ? 'typing' : ''}">${prev}</span>${r.unread > 0 && !act ? `<span class="badge">${r.unread > 99 ? '99+' : r.unread}</span>` : ''}</div></div></div></div>`;
}
function renderList() {
  $('c-ALL').textContent = S.rooms.length;
  $('c-DECISION').textContent = S.rooms.filter(isDec).length;
  $('c-WORKING').textContent = S.rooms.filter(r => !isDec(r)).length;
  const un = S.rooms.reduce((n, r) => n + (r.key !== S.active && r.unread > 0 ? r.unread : 0), 0); // 폰 하단 탭 「목록」 안 읽은 수
  $('mnavBadge').textContent = un > 99 ? '99+' : un; $('mnavBadge').classList.toggle('hidden', !un);
  const list = filtered();
  // 기본 고정 방(master 맨 위)은 pinned 값과 관계없이 고정 영역, 사용자가 핀한 방은 그 아래
  const fx = r => r.key === '_master' ? 0 : r.fixed ? 1 : 2;
  const fixed = list.filter(r => r.fixed || r.pinned).sort((a, b) => fx(a) - fx(b)), rest = list.filter(r => !r.fixed && !r.pinned);
  $('roomList').innerHTML = list.length ? (fixed.length ? '<div class="sec">고정 방</div>' + fixed.map(roomHtml).join('') + '<div class="sec">Task</div>' : '') + rest.map(roomHtml).join('')
    : `<div class="empty">조건에 맞는 Task 채팅방이 없습니다.</div>`;
}

async function loadRooms() {
  try {
    const j = await api('/api/rooms');
    S.rooms = j.rooms; if (j.nowTs) S.tsOff = j.nowTs - Date.now() / 1e3;
    notifyNew(j.rooms);
    renderWorkBtn(); renderWork(false);
    if (!S.active || !S.rooms.some(r => r.key === S.active)) {
      const first = filtered()[0];
      if (S.active && !S.rooms.some(r => r.key === S.active)) S.active = null;
      if (!S.active && first) return selectRoom(first.key);
    }
    renderList();
  } catch (e) { /* 서버 재시작 중 */ }
}

// ---------- 방 ----------
async function selectRoom(key) {
  if (S.active !== key) {
    clearTimeout(draftTimer); saveDraft(S.active); closeSearch(false); closeArts();  // 앞 방 Artifact 목록이 새 방에 남지 않게
    S.extra = null; S.msgsSig = ''; S.showAll = false; S.docSig = ''; S.docIdx = 0;
    S.jira.open = false;
    CZ.seen = null; CZ.q = []; CZ.anim.clear();
    S.active = key; loadDraft(key);
    state.md.open = key in mdByRoom ? mdByRoom[key] : mdDefault; // MD 칸 열림·닫힘은 방마다 따로
    syncPanels(); renderWorkBtn(); renderWork(false);
  }
  if (!state.chat.open) { state.chat.open = true; syncPanels(); }
  renderList();
  await loadMsgs(true);
  loadDocs();
}
async function loadMsgs(scroll) {
  if (!S.active) return renderChat(false);
  let j; const key = S.active;
  try { j = await api(`/api/rooms/${enc(key)}/messages`); } catch (e) { return; }
  if (key !== S.active) return; // 기다리는 사이 다른 방으로 옮김: 이전 방 글·공지를 그리지 않음
  const sig = JSON.stringify([j.messages.length, j.messages.at(-1)?.id, j.messages.filter(m => m.type === 'DECISION' && m.status !== 'PENDING').length, j.room.alive, j.room.sessionAlive, j.room.agent && j.room.agent.state, j.room.notice && j.room.notice.id + j.room.notice.ts, (j.room.watchers || []).map(w => w.on + w.last + w.ago), (j.typing || []).map(t => t.id)]);
  if (sig === S.msgsSig) return;
  const box = $('msgs');
  const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
  S.msgsSig = sig; S.room = j.room; S.msgs = j.messages; S.typing = j.typing || [];
  if (S.sq.open) findHits(true);
  renderChat(scroll || atBottom);
  const r = S.rooms.find(x => x.key === S.active);
  if (r && r.unread) { r.unread = 0; renderList(); }
  api(`/api/rooms/${enc(S.active)}/read`, {}).catch(() => {});
}
function agentLabel(room) {
  const a = room.agent || {};
  if (room.key === '_master' && tmuxMode()) return `총괄 비서(${S.cfg.master}) — 여기에 쓰면 ${S.cfg.master}가 답하고, 필요하면 담당 에이전트를 만들어 줍니다`;
  if (room.fixed) return '고정 방';
  if (stalled(room)) return '에이전트 멈춤 — [다시 띄우기]를 눌러 주세요';
  if (a.state === 'running') return room.alive ? '티켓 에이전트 감시 중' : '티켓 에이전트 실행됨(감시 대기)';
  if (a.state === 'leaving') return '나가는 중…';
  if (a.state === 'requested') return tmuxMode() && a.launchingAt ? '담당 에이전트를 띄우는 중…' : `에이전트 생성 대기(${S.cfg.master}가 규칙 확인 뒤 띄움)`;
  return '에이전트 없음';
}
// _master 방 위 master 감시 상태 한 줄. 둘 중 하나라도 꺼지면 꺼짐 + [감시 켜기]
function renderWatch(ws) {
  const el = $('mwatch');
  if (!ws) { el.className = 'hidden'; return; }
  const ago = w => w.ago == null ? '기록 없음' : `마지막 확인 ${w.ago}분 전`;
  const off = ws.filter(w => !w.on);
  el.className = off.length ? 'off' : 'on';
  el.innerHTML = off.length
    ? `<p>● ${esc(S.cfg.master)} 감시: 꺼짐 — ${off.map(w => `${esc(w.label)}(${ago(w)})`).join(', ')}</p><button data-act="rewatch">감시 켜기</button>`
    : `<p>● ${esc(S.cfg.master)} 감시: 켜짐 (${ago(ws.reduce((a, w) => (w.ago > a.ago ? w : a)))})</p>`;
}
function renderChat(scroll) {
  const head = $('chatHeader'), box = $('msgs'), ban = $('banner');
  if (!S.active || !S.room) {
    head.innerHTML = `<span style="font-size:13px;font-weight:600;color:var(--muted)">선택된 Task 채팅방이 없습니다.</span>`;
    box.innerHTML = `<div class="empty" style="margin:auto">좌측 목록에서 진행중인 Task를 선택하거나 [+ 추가]를 눌러주세요.</div>`;
    ban.classList.add('hidden'); renderWatch(null); renderNotice(); closeWork(); return;
  }
  const room = S.room, r = S.rooms.find(x => x.key === S.active) || {pending: [], agents: []};
  const pend = S.msgs.filter(m => m.type === 'DECISION' && m.status === 'PENDING');
  const agents = [...new Set(S.msgs.filter(m => m.role === 'agent').map(m => m.from))];
  head.innerHTML = `<div class="ch-l"><button class="ghost mob" data-act="mback" title="목록으로">←</button><div class="ch-av ${pend.length ? 'dec' : ''} ${r.avatar ? 'hasimg' : ''}">${r.avatar ? avImg(r) : esc(avText(Object.assign({}, r, {title: room.title, key: room.key, fixed: room.fixed})))}</div>
   <div class="ch-t"><h2>${room.fixed ? '' : `<span class="acc-t">[${esc(room.key)}]</span> `}${esc(room.title)}</h2><p>● ${esc(agentLabel(room))}${agents.length ? ' · 참여: ' + esc(agents.slice(-5).join(', ')) : ''}${room.repos && room.repos.length ? ' · 레포: ' + esc(room.repos.join(', ')) : ''}</p></div></div>
   <div class="ch-r"><button id="workChip" class="${$('workPop').classList.contains('hidden') ? '' : 'open'}" data-act="toggleWork" title="지금 하는 일">${chipHtml()}</button><button class="ghost mob" data-act="mdocs" title="문서 보기">${icon('file')}</button><button class="ghost ${S.sq.open ? 'on' : ''}" data-act="openSearch" title="이 방 대화 검색">${icon('search')}<span>검색</span></button>
   ${room.fixed ? '' : `<button class="ghost" data-act="pin" data-k="${esc(room.key)}" title="왼쪽 목록 「고정 방」에 고정하거나 해제">${icon('pin')}<span>${r.pinned ? '고정 해제' : '고정'}</span></button>`}
   ${room.jira && S.cfg.jiraSite ? jiraHtml(room.jira) : ''}
   ${stalled(room) ? `<button class="ghost" data-act="launch" title="에이전트 창이 꺼져 있습니다. 같은 폴더에서 다시 띄웁니다">${icon('play')}<span>멈춤 — 다시 띄우기</span></button>` : ''}
   ${!room.fixed && room.source !== 'example' && !['running', 'leaving', 'requested'].includes((room.agent || {}).state) ? (tmuxMode()
     ? `<button class="ghost" data-act="launch" title="이 방 전용 담당 에이전트를 바로 띄웁니다">${icon('play')}<span>에이전트 만들기</span></button>`
     : `<button class="ghost" data-act="launch" title="master 방에 생성 요청을 올립니다(${esc(S.cfg.master)}가 규칙 확인 뒤 띄움)">${icon('play')}<span>에이전트 생성 요청</span></button>`) : ''}
   ${!room.fixed ? `<button class="ghost" data-act="openLeave" title="채팅방 나가기 및 에이전트 세션 정리">${icon('power')}<span>채팅방 나가기</span></button>` : ''}
   <button class="x" data-act="toggle" data-p="chat" title="채팅방 창 닫기">${icon('x')}</button></div>`;
  renderWatch(room.watchers);
  renderNotice();
  if (!$('workPop').classList.contains('hidden')) placeWork(); // 헤더 버튼이 바뀌어 칩이 움직여도 따라가게
  if (pend.length) {
    ban.classList.remove('hidden');
    $('bannerText').textContent = (pend.length > 1 ? `(${pend.length}건) ` : '') + (pend[0].title || pend[0].text || '').slice(0, 140);
  } else ban.classList.add('hidden');
  const LIMIT = 300;
  const list = S.showAll ? S.msgs : S.msgs.slice(-LIMIT);
  const more = S.msgs.length - list.length;
  const dg = decGroups(), byId = Object.fromEntries(S.msgs.map(m => [m.id, m]));
  const ordered = list.map(m => byId[dg.slot[m.id]] || m); // 묶음 안은 올린 순서(파일 순서)로
  box.innerHTML = (more > 0 ? `<button class="more" data-act="showAll">이전 메시지 ${more}개 더 보기</button>` : '') + ordered.map(m => msgHtml(m, dg.of[m.id])).join('') + S.typing.map(typingHtml).join('');
  renderReply();
  czRender();
  markHits();
  if (scroll) {
    box.scrollTop = box.scrollHeight;
    box.querySelectorAll('img').forEach(im => im.complete || im.addEventListener('load', () => { box.scrollTop = box.scrollHeight; }, {once: true}));
  }
}

// ---------- 방 공지(카카오톡처럼 방마다 1개): 서버 notice.json 을 3초 폴링으로 모든 탭에 반영 ----------
// 접기는 방마다 localStorage 에 「접은 공지 id+고정 시각」으로 저장 → 새로 고정되면(같은 글을 다시 고정해도) 다시 펼쳐 보인다
const NFKEY = 'agenttalk.noticeFold';
let noticeFold = {};
try { noticeFold = JSON.parse(localStorage.getItem(NFKEY) || '{}') || {}; } catch (e) { /* 저장값 깨짐: 기본값 */ }
const isNotice = id => !!(S.room && S.room.notice && S.room.notice.id === id);
function foldNotice(on) {
  const n = S.room && S.room.notice; if (!n) return;
  if (on) noticeFold[S.active] = n.id + '@' + n.ts; else delete noticeFold[S.active];
  try { localStorage.setItem(NFKEY, JSON.stringify(noticeFold)); } catch (e) { /* 무시 */ }
  renderNotice();
}
function renderNotice() {
  const el = $('noticeBar'), n = S.active && S.room && S.room.notice;
  $('msgs').classList.toggle('ntfold', !!n && noticeFold[S.active] === n.id + '@' + n.ts);
  if (!n) { el.className = 'hidden'; el.innerHTML = ''; return; }
  if (noticeFold[S.active] === n.id + '@' + n.ts) {
    el.className = 'fold';
    el.innerHTML = `<button class="nt-open" data-act="noticeUnfold" title="공지 펼치기" aria-label="공지 펼치기"><span aria-hidden="true">📢</span></button>`;
    return;
  }
  const who = n.role === 'user' ? '나' : n.from || '?', by = n.by === 'user' ? '내가' : `${n.by}님이`;
  el.className = ''; el.setAttribute('role', 'region'); el.setAttribute('aria-label', '방 공지');
  el.innerHTML = `<span class="nt-ic" aria-hidden="true">📢</span><button class="nt-b" data-act="jump" data-id="${esc(n.id)}" title="눌러서 원본 메시지로 이동"><span class="nt-t">${esc(czMask(n.text))}</span><span class="nt-m">${esc(who)}의 글 · ${esc(by)} 고정 · ${esc(hm(n.ts))}</span></button>`
    + `<span class="nt-act"><button class="x" data-act="noticeFold" title="공지 접기" aria-label="공지 접기">${icon('up')}</button><button class="nt-un" data-act="noticeClear" title="공지 해제">해제</button></span>`;
}
async function setNotice(id) { // 지금 공지인 글이면 해제, 아니면 그 글로 고정(있던 공지는 바뀜)
  const key = S.active, cur = S.room && S.room.notice, off = !id || (cur && cur.id === id);
  try {
    await api(`/api/rooms/${enc(key)}/notice`, off ? {clear: true, id: cur ? cur.id : ''} : {id});
    toast(off ? '공지를 해제했습니다.' : cur ? '공지를 바꿨습니다.' : '공지로 고정했습니다.');
  } catch (e) { toast('공지 실패: ' + ({bad_notice: '공지로 고정할 수 없는 글입니다.', notice_changed: '그 사이 공지가 바뀌었습니다. 새 공지를 확인해 주세요.'}[e.message] || e.message)); }
  if (S.active === key) { S.msgsSig = ''; loadMsgs(false); }
}

// ---------- 상단 Jira 드롭다운: Jira로 가기 · 상태 바꾸기(서버가 Jira REST transitions 호출) ----------
const JIRA_ITEMS = () => [['inprogress', 'In Progress'], ['done', 'Done'], ['pending', 'Pending']].filter(([v]) => S.cfg.jiraTargets[v]).map(([v, n]) => [v, n, S.cfg.jiraTargets[v]]); // [값, 이름, 목표 상태 id(config jira.transitions)]
function jiraHtml(key) {
  const J = S.jira.key === key ? S.jira : {open: false}, inf = J.info;
  const st = inf && inf.status;
  const head = !inf ? '상태 불러오는 중…' : inf.error ? '상태를 불러오지 못했습니다' : !inf.configured ? 'Jira 토큰 필요 — 상태 바꾸기 불가' : '지금 상태: ' + st.name;
  const menu = J.open ? `<div class="jmenu">
    <div class="jm-h">${esc(head)}</div>
    ${S.cfg.jiraSite ? `<a class="jm-i" href="${esc(S.cfg.jiraSite)}/browse/${esc(key)}" target="_blank" rel="noopener" data-act="jiraClose">${icon('file')}Jira로 가기</a>` : ''}
    <div class="jm-sep"></div>
    ${JIRA_ITEMS().map(([v, n, id]) => { const cur = st && st.id === id;
      return `<button class="jm-i ${cur ? 'cur' : ''}" data-act="jiraSet" data-to="${v}" ${J.busy || cur ? 'disabled' : ''}>${cur ? icon('check') : '<i class="jm-sp"></i>'}${n}</button>`; }).join('')}
  </div>` : '';
  return `<div class="jwrap"><button class="ghost ${J.open ? 'on' : ''}" data-act="jiraMenu" title="Jira로 가기·상태 바꾸기">Jira${st ? ' · ' + esc(st.name) : ''} ▾</button>${menu}</div>`;
}
async function jiraMenu() {
  const key = S.room && S.room.jira; if (!key) return;
  if (S.jira.key === key && S.jira.open) { S.jira.open = false; return renderChat(false); }
  S.jira = {key, open: true, info: S.jira.key === key ? S.jira.info : null, busy: false};
  renderChat(false);
  try { S.jira.info = await api(`/api/jira/${enc(key)}`); } catch (e) { S.jira.info = {error: e.message}; }
  if (S.jira.key === key) renderChat(false);
}
async function jiraSet(to) {
  const key = S.jira.key, name = (JIRA_ITEMS().find(x => x[0] === to) || [])[1];
  if (S.jira.info && S.jira.info.configured === false) return toast('Jira 토큰 필요 — ~/.config/agenttalk/jira.env 에 토큰을 넣어 주세요.');
  S.jira.busy = true; renderChat(false);
  try {
    const j = await api(`/api/jira/${enc(key)}/transition`, {to});
    if (j.dryRun) toast(`[${key}] (시험) ${j.transition.name} 로 바꿀 수 있습니다 — 실제로 바꾸지 않음`);
    else { S.jira.info = Object.assign({}, S.jira.info, {status: j.status}); toast(`[${key}] Jira 상태를 ${j.status.name}(으)로 바꿨습니다.`); }
    if (to === 'done' && !j.dryRun && S.room && !S.room.fixed && S.active === key) { $('doneTitle').textContent = `[${key}] ${S.room.title}`; $('doneModal').classList.remove('hidden'); }
    S.jira.open = false;
  } catch (e) {
    toast(e.message === 'jira_token_missing' ? 'Jira 토큰 필요 — ~/.config/agenttalk/jira.env 에 토큰을 넣어 주세요.'
      : e.message === 'no_transition' ? `[${key}] 지금 상태에서 ${name}(으)로 바꿀 수 없습니다.` : 'Jira 상태 바꾸기 실패: ' + e.message);
  }
  S.jira.busy = false; renderChat(false);
}

// 욕설 지우개 목록(CZ_RE)·czMask 는 static/czmask.js(서비스 워커 푸시 알림과 같이 씀)
const CZ = {seen: null, anim: new Set(), q: [], busy: false}; // seen: 이 방에서 이미 보여 준 글 id(처음 그릴 때 전부 넣어 애니메이션 없이 가림)
// 말풍선 글자 중 욕설을 <span class="cz"> 로 감싼다. 새로 나타난 글만 지우개 애니메이션 대기열에 넣고, 나머지는 바로 가린 상태(on)
function czRender() {
  const box = $('msgs');
  const first = !CZ.seen;
  if (first) CZ.seen = new Set();
  for (const m of S.msgs) {
    if (CZ.seen.has(m.id)) continue;
    CZ.seen.add(m.id);
    if (!first && $('msg-' + m.id)) CZ.anim.add(m.id), CZ.q.push({key: S.active, id: m.id});
  }
  box.querySelectorAll('.bubble, .dcard .db, .dcard .dtabs').forEach(root => { // 결정 카드 본문도 가림(묶음에서 숨은 카드는 화면 밖이라 애니메이션 없이 바로 가림)
    const host = root.closest('.msg'), id = host && host.id.startsWith('msg-') ? host.id.slice(4) : null;
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), nodes = [];
    while (w.nextNode()) nodes.push(w.currentNode);
    let hit = false;
    for (const n of nodes) {
      const t = n.nodeValue; CZ_RE.lastIndex = 0;
      if (!CZ_RE.test(t)) continue;
      hit = true; CZ_RE.lastIndex = 0;
      const f = document.createDocumentFragment(); let p = 0, mt;
      while ((mt = CZ_RE.exec(t))) {
        f.append(t.slice(p, mt.index));
        const sp = document.createElement('span'); sp.className = 'cz' + (id && CZ.anim.has(id) ? '' : ' on'); sp.dataset.act = 'cz'; sp.textContent = mt[0]; f.append(sp);
        p = mt.index + mt[0].length;
      }
      f.append(t.slice(p)); n.replaceWith(f);
    }
    if (!hit && id && CZ.anim.has(id) && !$('msg-' + id).querySelector('.cz')) CZ.anim.delete(id);
  });
  CZ.q = CZ.q.filter(x => CZ.anim.has(x.id));
  czRun();
}
const czSleep = ms => new Promise(r => setTimeout(r, ms));
const czOn = id => { const el = $('msg-' + id); if (el) el.querySelectorAll('.cz').forEach(s => s.classList.add('on')); };
async function czRun() {
  if (CZ.busy) return;
  CZ.busy = true;
  while (CZ.q.length) {
    const {key, id} = CZ.q.shift();
    try { if (key === S.active) await czErase(key, id); } catch (e) { /* 다시 그려져 대상이 사라짐 */ }
    CZ.anim.delete(id); czOn(id);
  }
  CZ.busy = false;
}
// 시안의 지우개: 톡 튀어나와 욕설마다 옮겨 다니며 3번 쓱싹(0.16초씩) 문지르고 지우개 가루를 날린 뒤, 그 글자를 흐리게(blur) 바꾼다
async function czErase(key, id) {
  const spans = () => { const el = $('msg-' + id); return el ? [...el.querySelectorAll('.cz')] : []; };
  const box = $('msgs').getBoundingClientRect(), r0 = spans()[0]?.getBoundingClientRect();
  if (!r0 || document.hidden || r0.bottom < box.top || r0.top > box.bottom) return; // 화면 밖이면 바로 가림
  const er = czActor();
  er.classList.remove('hidden', 'pop-in'); void er.offsetWidth; er.classList.add('pop-in');
  er.firstChild.classList.add('scrub');
  const n = spans().length;
  for (let i = 0; i < n; i++) {
    for (let k = 0; k < 3; k++) {
      if (key !== S.active) break;
      const sp = spans()[i]; if (!sp) break;
      const r = sp.getBoundingClientRect();
      er.style.left = `${r.left + r.width / 2 - 24}px`; er.style.top = `${r.top - 30}px`;
      czDust(r.left + r.width / 2, r.top + r.height / 2, 8);
      await czSleep(160);
    }
    const sp = spans()[i]; if (sp) sp.classList.add('on');
  }
  await czSleep(250);
  er.firstChild.classList.remove('scrub'); er.classList.add('hidden'); er.classList.remove('pop-in');
}
function czActor() {
  let er = $('czEraser');
  if (er) return er;
  er = document.createElement('div'); er.id = 'czEraser'; er.className = 'hidden';
  er.innerHTML = `<div class="czi"><svg viewBox="0 0 100 100" fill="none"><g transform="rotate(-20 50 50)"><rect x="20" y="25" width="60" height="50" rx="10" fill="#F8FAFC" stroke="#334155" stroke-width="4"/><rect x="20" y="38" width="60" height="26" fill="var(--accent)"/><rect x="20" y="38" width="60" height="6" fill="var(--sender-bg)"/><circle cx="42" cy="51" r="3" fill="white"/><circle cx="58" cy="51" r="3" fill="white"/><path d="M47 54 Q50 58 53 54" stroke="white" stroke-width="2.5" stroke-linecap="round"/><ellipse cx="36" cy="54" rx="3" ry="1.5" fill="#F472B6"/><ellipse cx="64" cy="54" rx="3" ry="1.5" fill="#F472B6"/></g></svg></div>`;
  document.body.appendChild(er);
  return er;
}
// 지우개 가루(시안 EraserDust 그대로): 화면 전체 캔버스, 가루가 있을 때만 그린다
const czP = [];
function czDust(x, y, count) {
  let cv = $('czDust');
  if (!cv) { cv = document.createElement('canvas'); cv.id = 'czDust'; document.body.appendChild(cv); }
  const colors = ['#cbd5e1', '#e2e8f0', '#d8b4fe', '#94a3b8'];
  for (let i = 0; i < count; i++) czP.push({x: x + (Math.random() - .5) * 30, y: y + (Math.random() - .5) * 15, vx: (Math.random() - .5) * 4, vy: -Math.random() * 2.5 - .5,
    size: Math.random() * 4 + 2, rot: Math.random() * Math.PI * 2, vRot: (Math.random() - .5) * .2, alpha: 1, color: colors[Math.floor(Math.random() * colors.length)]});
  if (czP.length === count) requestAnimationFrame(czFrame);
}
function czFrame() {
  const cv = $('czDust'), ctx = cv.getContext('2d');
  if (cv.width !== innerWidth || cv.height !== innerHeight) { cv.width = innerWidth; cv.height = innerHeight; }
  ctx.clearRect(0, 0, cv.width, cv.height);
  for (let i = czP.length - 1; i >= 0; i--) {
    const d = czP[i];
    d.x += d.vx; d.y += d.vy; d.vy += .18; d.rot += d.vRot; d.alpha -= .018;
    if (d.alpha <= 0) { czP.splice(i, 1); continue; }
    ctx.save(); ctx.globalAlpha = d.alpha; ctx.translate(d.x, d.y); ctx.rotate(d.rot); ctx.fillStyle = d.color;
    ctx.beginPath(); ctx.roundRect(-d.size, -d.size / 2, d.size * 2, d.size, 2); ctx.fill(); ctx.restore();
  }
  if (czP.length) requestAnimationFrame(czFrame);
}

// ---------- 방 안 대화 검색(본문·제목·인용·첨부 파일명) ----------
const msgHay = m => [m.text, m.title, m.quote && m.quote.text, ...(m.files || []).map(f => f.name)].filter(Boolean).join('\n').toLowerCase();
function findHits(keep) {
  const q = S.sq.q.toLowerCase(), cur = S.sq.hits[S.sq.idx];
  S.sq.hits = q ? S.msgs.filter(m => m.kind !== 'stop' && msgHay(m).includes(q)).map(m => m.id) : [];
  const i = keep && cur ? S.sq.hits.indexOf(cur) : -1;
  S.sq.idx = i >= 0 ? i : S.sq.hits.length - 1; // 처음엔 가장 최근 일치
  $('sCount').textContent = S.sq.hits.length ? `${S.sq.idx + 1}/${S.sq.hits.length}` : (q ? '0/0' : '');
}
// 일치 메시지 안의 글자 조각을 <mark> 로 감싼다(시간·이름·버튼은 제외하고 말풍선·결정 카드·시스템 줄만)
function markHits() {
  if (!S.sq.open || !S.sq.q) return;
  const q = S.sq.q.toLowerCase(), cur = S.sq.hits[S.sq.idx];
  for (const id of S.sq.hits) {
    const el = $('msg-' + id); if (!el) continue;
    const roots = el.classList.contains('sys') ? [el] : [...el.querySelectorAll('.bubble, .db')];
    for (const root of roots) {
      const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), nodes = [];
      while (w.nextNode()) nodes.push(w.currentNode);
      for (const n of nodes) {
        const t = n.nodeValue, lt = t.toLowerCase();
        let at = lt.indexOf(q); if (at < 0) continue;
        const f = document.createDocumentFragment(); let p = 0;
        while (at >= 0) {
          f.append(t.slice(p, at));
          const mk = document.createElement('mark'); mk.className = 'hl' + (id === cur ? ' cur' : ''); mk.textContent = t.slice(at, at + q.length); f.append(mk);
          p = at + q.length; at = lt.indexOf(q, p);
        }
        f.append(t.slice(p)); n.replaceWith(f);
      }
    }
  }
}
function showHit() {
  const id = S.sq.hits[S.sq.idx]; if (!id) return;
  dgShow(id);
  if (!$('msg-' + id) && !S.showAll) S.showAll = true;
  renderChat(false);
  const el = $('msg-' + id); if (!el) return;
  (el.querySelector('mark.cur') || el).scrollIntoView({block: 'center'});
}
function openSearch() {
  if (!S.active) return;
  S.sq.open = true; $('searchBar').classList.remove('hidden'); renderChat(false);
  const i = $('msgSearch'); i.focus(); i.select();
}
function closeSearch(rerender) {
  if (!S.sq.open) return;
  S.sq = {open: false, q: '', hits: [], idx: -1};
  $('msgSearch').value = ''; $('sCount').textContent = ''; $('searchBar').classList.add('hidden');
  if (rerender) renderChat(false);
}
function stepHit(d) {
  const n = S.sq.hits.length; if (!n) return;
  S.sq.idx = (S.sq.idx + d + n) % n;
  $('sCount').textContent = `${S.sq.idx + 1}/${n}`;
  showHit();
}

// 글 속 docs/…md 경로·URL 을 링크로
function richText(t) {
  const dirs = (S.cfg.docDirs || []).map(reEsc).join('|');
  const s = esc(t).replace(/(https?:\/\/[^\s<]+)/g, '<a class="lnk" href="$1" target="_blank" rel="noopener">$1</a>');
  return !dirs ? s : s
    .replace(new RegExp('(^|[\\s(（])((?:' + reEsc(rootPfx()) + ')?((?:' + dirs + ')\\/[^\\s<|,()]+?\\.(?:md|html?)))\\b', 'g'), (m, a, full, rel) => isHtml(rel) && !rel.startsWith(S.cfg.roomsRel) ? m : `${a}<a class="lnk" href="#" data-act="openDoc" data-path="${rel}">${full}</a>`);
}
const isHtml = p => /\.html?$/i.test(p); // html 은 문서 칸에서 sandbox iframe(웹뷰)으로 연다(방 폴더 안만)
function imgSrc(m, p) { return p.startsWith('att/') ? `/att/${enc(S.active)}/${p}` : p; }
function docCards(m) {
  return (m.docs || []).map(p => `<div class="doc" data-act="openDoc" data-path="${esc(p)}"><span class="di">${icon('file')}</span><span style="min-width:0"><b>${esc(p.split('/').pop())}</b><span>${esc(p)} · MD 뷰어에서 열기</span></span></div>`).join('')
    + (m.link ? `<div class="doc"><span class="di">${icon('file')}</span><a class="lnk" href="${esc(m.link)}" target="_blank" rel="noopener" style="font-size:11px;word-break:break-all">${esc(m.link)}</a></div>` : '');
}
const fsize = n => n < 1024 ? n + 'B' : n < 1048576 ? (n / 1024).toFixed(1) + 'KB' : (n / 1048576).toFixed(1) + 'MB';
function filesHtml(m) {
  const dir = S.room && S.room.dir;
  return (m.files || []).map(f => {
    const url = `/att/${enc(S.active)}/files/${enc(f.path.slice(6))}`;
    const md = (/\.md$/i.test(f.name) || isHtml(f.name)) && dir;
    return `<div class="doc fcard" ${md ? `data-act="openDoc" data-path="${esc(dir + '/' + f.path)}" title="문서 칸에서 열기"` : ''}><span class="di">${icon('clip')}</span>
     <span style="min-width:0;flex:1"><b>${esc(f.name)}</b><span>${esc(fsize(f.size || 0))}${md ? (isHtml(f.name) ? ' · 누르면 웹뷰' : ' · 누르면 MD 뷰어') : ''}</span></span>
     <span class="fact">${md ? '' : `<a href="${url}" target="_blank" rel="noopener" title="새 탭에서 열기">열기</a>`}<a href="${url}?dl=1" download="${esc(f.name)}" title="내려받기">${icon('down')}</a></span></div>`;
  }).join('');
}
function imgsHtml(m) {
  const all = (m.images || []).map(p => imgSrc(m, p)).concat(m.imageUrls || []);
  return all.length ? `<div class="imgs">${all.map(s => `<img src="${esc(s)}" alt="첨부 이미지" data-act="zoom">`).join('')}</div>` : '';
}
function quoteHtml(m) {
  if (!m.quote) return '';
  const q = m.quote;
  return `<div class="quote" data-act="jump" data-id="${esc(q.id)}" title="클릭하여 원본 메시지로 이동">${q.image ? `<img src="${esc(imgSrc(m, q.image))}" alt="">` : ''}<div style="min-width:0"><div class="qn">${icon('reply')} ${esc(q.role === 'user' ? '나' : q.from)}에게 답장</div><div class="qt">${esc(q.text)}</div></div></div>`;
}
// ---------- 헤더 「● 진행 중」 칩 → 방 카드 팝오버: 방마다 카드 한 장 「지금 하는 일 한 줄 · 진행중 n%」 ----------
// 데이터는 /api/rooms 의 방별 card(서버가 ps 로 켜진 세션을 5초마다 확인, 한 줄은 에이전트가 at.py now 로 적은 것, 없으면 진행 보고 주제 + 「중」)
function elapsed(ms) {
  const min = Math.floor(Math.max(0, Date.now() - ms) / 60e3);
  if (min < 1) return '방금';
  if (min < 60) return `${min}분`;
  const h = Math.floor(min / 60);
  return h < 24 ? `${h}시간${min % 60 ? ` ${min % 60}분` : ''}` : `${Math.floor(h / 24)}일${h % 24 ? ` ${h % 24}시간` : ''}`;
}
const tAgo = (t, run) => { const e = elapsed((t - (S.tsOff || 0)) * 1e3); return e === '방금' ? '방금' : e + (run ? '째' : ' 전'); }; // 서버 초 기준(폰 시계가 달라도 맞게)
const curRoom = () => S.rooms.find(r => r.key === S.active);
const runRooms = () => S.rooms.filter(r => r.key !== '_master' && r.card && r.card.st === 'run');
function chipHtml() {
  const r = curRoom(), car = `<span class="car">${$('workPop').classList.contains('hidden') ? '▼' : '▲'}</span>`;
  if (r && r.key === '_master') { const n = runRooms().length + (r.work || []).length; return `<span class="wdot ${n ? '' : 'off'}"></span><span class="lb">진행 중</span> ${n}${car}`; }
  const on = !!(r && r.card && r.card.st === 'run');
  return `<span class="wdot ${on ? '' : 'off'}"></span>${on ? '진행 중' : '대기 중'}${car}`;
}
function renderWorkBtn() { const c = $('workChip'); if (c) { c.innerHTML = chipHtml(); c.classList.toggle('open', !$('workPop').classList.contains('hidden')); } }
function wpCard(name, w, k) { // 방 카드 한 장: 이름 · N분째 / 「○○ 중 · n%」(서버가 「중」까지 붙임, % 모르면 없음). 한 줄이 없으면 「진행중」/「대기 중」
  const run = w.st === 'run', pct = run && w.pct != null ? `${Math.max(0, Math.min(100, +w.pct))}%` : '';
  const t = run && w.text ? esc(czMask(w.text)) : '';
  const time = w.ts ? `<span class="wp-t" data-t="${w.ts}" data-run="${run ? 1 : ''}">${tAgo(w.ts, run)}</span>` : '';
  const body = t ? `${t}${pct ? ` · <span class="pct">${pct}</span>` : ''}` : `<span class="pct">${run ? `진행중${pct ? ' ' + pct : ''}` : '대기 중'}</span>`;
  return `<div class="wp-c${k ? ' go' : ''}"${k ? ` data-act="wpOpen" data-k="${esc(k)}" title="이 방 열기"` : ''}><div class="wp-r"><span class="wdot ${run ? '' : 'off'}"></span><span class="wp-n">${esc(name)}</span>${time}</div>
    <div class="wp-d${t ? '' : ' none'}">${body}</div></div>`;
}
function renderWork(force) {
  if ($('workPop').classList.contains('hidden')) return;
  const r = curRoom(), master = r && r.key === '_master', rr = master ? runRooms() : [];
  const sig = JSON.stringify(master ? [S.active, rr.map(x => [x.key, x.card]), r.work] : [S.active, r && r.card]);
  if (!force && sig === WK_SIG) return;
  WK_SIG = sig;
  $('workTitle').textContent = !r ? '진행 상황' : master ? `진행 중 (${rr.length + (r.work || []).length})` : `${r.fixed ? r.title : r.key} — 진행 상황`;
  if (!r) { $('workList').innerHTML = ''; return; }
  if (!master) { $('workList').innerHTML = wpCard(r.fixed ? r.title : r.key, r.card || {st: 'idle'}); return; }
  const works = (r.work || []).map(x => wpCard(`${x.from} · at.py work`, {st: 'run', ts: Math.floor(new Date(x.ts) / 1e3), text: x.title, pct: x.pct}));
  $('workList').innerHTML = rr.map(x => wpCard(x.fixed ? x.title : x.key, x.card, x.key)).join('') + works.join('')
    || '<div class="wp-d none">지금 진행 중인 방이 없어요</div>';
}
let WK_SIG = '';
function placeWork() { // 칩 바로 아래(오른쪽 끝 맞춤). 좁으면 화면 폭에 맞춘 시트처럼
  const c = $('workChip'), p = $('workPop'); if (!c) return closeWork();
  const b = c.getBoundingClientRect(), w = p.offsetWidth;
  p.style.top = `${b.bottom + 6}px`;
  p.style.left = `${Math.max(8, Math.min(b.right - w, innerWidth - w - 8))}px`;
}
function openWork() { $('workPop').classList.remove('hidden'); renderWork(true); placeWork(); renderWorkBtn(); loadRooms(); }
function closeWork() { $('workPop').classList.add('hidden'); renderWorkBtn(); }
const toggleWork = () => $('workPop').classList.contains('hidden') ? openWork() : closeWork();
function tickLive() { document.querySelectorAll('#workList [data-t]').forEach(el => { el.textContent = tAgo(+el.dataset.t, !!el.dataset.run); }); }
const TYPE_LABEL = {REPORT: '보고', QUESTION: '질문', DECISION: '결정 요청', TEXT: ''};
function msgHtml(m, g) {
  const id = esc(m.id);
  if (m.kind === 'stop') return `<div class="sys stopped" id="msg-${id}" data-act="jump" data-id="${esc(m.stopRef || '')}" title="클릭하여 원본 메시지로 이동">${icon('x')} 중단됨 · ${esc(hm(m.ts))}</div>`;
  if (m.role === 'system') return `<div class="sys" id="msg-${id}">${esc(m.text)}${docCards(m)}</div>`;
  const repBtn = `<span class="reps"><button class="rep" data-act="reply" data-id="${id}" title="이 메시지에 답장하기">${icon('reply')}답장</button>${isNotice(m.id) ? `<button class="rep on" data-act="notice" data-id="${id}" title="이 방 공지에서 내리기">${icon('pin')}공지 해제</button>` : `<button class="rep" data-act="notice" data-id="${id}" title="이 메시지를 방 공지로 고정(있던 공지는 바뀜)">${icon('pin')}공지</button>`}</span>`;
  const time = `<span class="time">${esc(hm(m.ts))}</span>`;
  if (m.role === 'user') {
    return `<div class="msg me" id="msg-${id}"><div class="col"><div class="tline">${'<div class="bubble b-user">' + quoteHtml(m) + richText(m.text) + imgsHtml(m) + filesHtml(m) + docCards(m) + '</div>'}<span style="display:flex;flex-direction:column;align-items:flex-end;gap:2px">${repBtn}${time}</span></div></div></div>`;
  }
  const lbl = m.type === 'QUESTION' && m.badge === 'todo' ? '할 것' : m.type === 'DECISION' && m.badge === 'check' ? '확인 요청' : TYPE_LABEL[m.type];
  const stage = m.stage && m.stage !== '진행' ? `<span class="stage">${esc(m.stage)}</span>` : ''; // 「진행」 경과 시간은 전송 위 「진행」 모달에서만 보인다
  const nm = `<div class="nm">${esc(m.from)}${lbl ? `<span class="typ ${m.type === 'QUESTION' ? 'q' : ''}">${lbl}</span>` : ''}${stage}${m.done ? '<span class="stage">완료</span>' : ''}</div>`;
  let body;
  if (m.type === 'DECISION') body = decisionHtml(m, g);
  else {
    const prog = m.progress != null ? `<div class="prog"><span class="bar"><i style="width:${Math.max(0, Math.min(100, +m.progress))}%"></i></span>${+m.progress}%</div>` : '';
    body = `<div class="bubble b-agent ${m.type === 'QUESTION' ? 'b-q' : ''}">${quoteHtml(m)}${richText(m.text)}${prog}${imgsHtml(m)}${filesHtml(m)}${docCards(m)}</div>`;
  }
  return `<div class="msg${g ? ' dgm' + (g.cur === m.id ? '' : ' dg-hide') : ''}" id="msg-${id}" ${g ? `data-g="${esc(g.key)}"` : ''}><div class="who">${esc((m.from || '?').replace(/^[A-Z][A-Z0-9]+-(?=\d)/, '').slice(0, 4))}</div><div class="col">${nm}<div class="tline">${body}<span style="display:flex;flex-direction:column;gap:2px">${repBtn}${time}</span></div></div></div>`;
}
// 에이전트가 사용자 글을 받아 답을 쓰는 동안(watch 가 기록, 답 post 시 해제) 보이는 자리 말풍선
function typingHtml(t) {
  const q = `<div class="quote" data-act="jump" data-id="${esc(t.id)}" title="클릭하여 원본 메시지로 이동">${t.image ? `<img src="${esc(imgSrc(t, t.image))}" alt="">` : ''}<div style="min-width:0"><div class="qn">${icon('reply')} 나에게 답장</div><div class="qt">${esc(t.text)}</div></div></div>`;
  return `<div class="msg typing-msg" id="typing-${esc(t.id)}"><div class="who">${esc((t.agent || '?').replace(/^[A-Z][A-Z0-9]+-(?=\d)/, '').slice(0, 4))}</div><div class="col">
   <div class="nm">@${esc(t.agent)}<span class="tyl">${icon('reply')} 답장 입력중</span></div>
   <div class="tline"><div class="bubble b-agent b-typing">${q}<div class="tydots"><i></i><i></i><i></i><span>답변을 작성하고 있습니다…</span></div></div><button class="ty-stop" data-act="stopTyping" data-id="${esc(t.id)}" title="이 답변 작업 중단">${icon('x')}</button></div></div></div>`;
}
// ---------- 결정 카드 묶음: 같은 보낸 사람이 2분 안에 연달아 올린 결정 카드는 한 장 크기로 1/N 넘겨 보기 ----------
const DG_GAP = 120e3;
function decGroups() {
  const of = {}, slot = {}, groups = [];
  let g = null, prev = null;
  for (const m of S.msgs) {
    const ok = m.type === 'DECISION' && m.role === 'agent' && m.kind !== 'stop';
    if (ok && g && prev.from === m.from && new Date(m.ts) - new Date(prev.ts) <= DG_GAP) g.push(m);
    else { g = ok ? [m] : null; if (g) groups.push(g); }
    prev = m;
  }
  for (const ms of groups) {
    if (ms.length < 2) continue;
    const key = ms[0].id, sorted = ms.slice().sort((a, b) => (a.seq ?? 0) - (b.seq ?? 0)), ids = sorted.map(m => m.id);
    ms.forEach((m, i) => { slot[m.id] = ids[i]; }); // id 순서 자리에 파일 순서 글을 넣는다
    S.dgIds[key] = ids;
    let cur = S.dcur[key];
    if (!ids.includes(cur)) cur = (sorted.find(m => m.status === 'PENDING') || sorted[0]).id; // 처음: 미답 중 첫 카드, 다 답했으면 1번
    const bulk = sorted.filter(m => m.status === 'PENDING' && recKeys(m).length).map(m => m.id);
    const info = {key, ids, cur, msgs: sorted, bulk, done: sorted.filter(m => m.status !== 'PENDING').length};
    for (const id of ids) of[id] = info;
  }
  return {of, slot};
}
const recKeys = m => (m.options || []).filter(o => o.recommended).map(o => o.key).slice(0, m.multi ? undefined : 1);
// 숨은 카드를 보여야 할 때(검색·답장 인용·대기 결정 이동) 그 카드 페이지로 바꾼다
function dgShow(id) {
  const g = decGroups().of[id]; if (g) S.dcur[g.key] = id;
}
// 화살표·번호 탭: 다시 그리지 않고 보이는 카드만 바꾼다(메모 입력·검색 강조 유지)
function dgGo(key, id) {
  const els = document.querySelectorAll(`#msgs .dgm[data-g="${CSS.escape(key)}"]`); if (!els.length) return;
  els.forEach(el => el.classList.toggle('dg-hide', el.id !== 'msg-' + id));
  S.dcur[key] = id;
}
function dgPage(key, d) {
  const ids = S.dgIds[key]; if (!ids) return;
  const vis = document.querySelector(`#msgs .dgm[data-g="${CSS.escape(key)}"]:not(.dg-hide)`);
  const i = Math.max(0, ids.indexOf(vis ? vis.id.slice(4) : S.dcur[key]));
  dgGo(key, ids[(i + d + ids.length) % ids.length]);
}
function dgNavHtml(g, id) {
  const i = g.ids.indexOf(id), n = g.ids.length, k = esc(g.key);
  return `<span class="dn-t">${i + 1} / ${n}${g.done ? ` · 답함 ${g.done}` : ''}</span><span class="dnav"><button data-act="dpage" data-g="${k}" data-d="-1" title="이전 결정 (←)" aria-label="이전 결정">‹</button><button data-act="dpage" data-g="${k}" data-d="1" title="다음 결정 (→)" aria-label="다음 결정">›</button></span>`;
}
// 시안의 번호 탭: 답한 카드 = 번호+✓(연한 색), 지금 카드 = 번호. 제목(진한 색), 안 답한 카드 = 번호(회색)
function dgTabsHtml(g, id) {
  return `<div class="dtabs">${g.msgs.map((m, i) => {
    const cur = m.id === id, done = m.status !== 'PENDING';
    const t = cur ? `${i + 1}. ${esc((m.title || m.text || '').split('\n')[0])}` : `${i + 1}${done ? ` ${icon('check')}` : ''}`;
    return `<button class="dtab ${cur ? 'cur' : ''} ${done ? 'done' : ''}" data-act="dgo" data-g="${esc(g.key)}" data-id="${esc(m.id)}" title="${esc(m.title || '')}${done ? ' (답함)' : ''}">${t}${cur && done ? ` ${icon('check')}` : ''}</button>`;
  }).join('')}</div>`;
}
// 시안 아래 줄: 「권장안으로 나머지 모두 선택」(두 번 눌러 확정) · 「다음 안건 →」
function dgFootHtml(g) {
  const k = esc(g.key), n = g.bulk.length, arm = S.dbulk && S.dbulk.key === g.key;
  return `<div class="dfoot">${n ? `<button class="dbulk ${arm ? 'arm' : ''}" data-act="dbulk" data-g="${k}">${arm ? `${n}장 권장안으로 선택 — 한 번 더 누르면 확정` : '권장안으로 나머지 모두 선택'}</button>` : '<span></span>'}
    <button class="btn acc dnext" data-act="dpage" data-g="${k}" data-d="1">다음 안건 →</button></div>`;
}
// 1번째 클릭: 확정 대기(8초), 2번째 클릭: 권장안이 있는 미답 카드만 한 장씩 기존 resolve API 로 승인
let dbulkTimer;
async function dgBulk(key) {
  const g = decGroups().of[key]; if (!g || !g.bulk.length) return;
  if (!S.dbulk || S.dbulk.key !== key) {
    S.dbulk = {key}; dgBulkLabel(key, g.bulk.length);
    clearTimeout(dbulkTimer); dbulkTimer = setTimeout(() => { if (S.dbulk && S.dbulk.key === key) { S.dbulk = null; dgBulkLabel(key, g.bulk.length); } }, 8000);
    return;
  }
  clearTimeout(dbulkTimer); S.dbulk = null;
  let ok = 0, fail = 0;
  for (const id of g.bulk) {
    const m = S.msgs.find(x => x.id === id), keys = recKeys(m);
    const body = {ref: id, result: 'APPROVED', choice: m.multi ? '' : keys[0], note: ''};
    if (m.multi) body.choices = keys;
    try { await api(`/api/rooms/${enc(S.active)}/resolve`, body); ok++; delete S.msel[id]; } catch (e) { fail++; }
  }
  const left = g.msgs.filter(m => m.status === 'PENDING' && !g.bulk.includes(m.id));
  S.dcur[key] = left.length ? left[0].id : S.dcur[key];
  toast(`[${S.active}] 권장안으로 ${ok}장 결정 완료` + (fail ? ` · 실패 ${fail}장` : '') + (left.length ? ` — 권장안 없는 ${left.length}장은 남겨 둠` : ''));
  S.msgsSig = ''; await loadMsgs(false); loadRooms();
}
function dgBulkLabel(key, n) {
  const arm = S.dbulk && S.dbulk.key === key;
  document.querySelectorAll(`#msgs .dgm[data-g="${CSS.escape(key)}"] .dbulk`).forEach(b => { b.classList.toggle('arm', !!arm); b.textContent = arm ? `${n}장 권장안으로 선택 — 한 번 더 누르면 확정` : '권장안으로 나머지 모두 선택'; });
}
function decisionHtml(m, g) {
  const pend = m.status === 'PENDING';
  const res = m.resolution || {};
  const resTxt = {APPROVED: '승인됨', REJECTED: '반려됨', DISMISSED: '삭제됨', CLOSED: '닫힘'}[m.status] || '';
  const opts = m.options || [];
  const multi = !!m.multi && opts.length > 0;
  const sel = S.msel[m.id] || new Set();
  const optHtml = opts.map(o => {
    const chosen = res.choices ? res.choices.includes(o.key) : res.choice && res.choice === o.key;
    const on = pend && multi && sel.has(o.key);
    const same = !o.label || o.label.trim() === String(o.key).trim();  // 라벨만 준 선택지: 한 번만 표시
    const act = !pend ? 'disabled' : multi ? `data-act="toggleOpt" data-id="${esc(m.id)}" data-c="${esc(o.key)}" aria-pressed="${on}"` : `data-act="choose" data-id="${esc(m.id)}" data-c="${esc(o.key)}"`;
    return `<button class="opt ${o.recommended ? 'rec' : ''} ${on ? 'on' : ''}" ${act} style="${chosen ? 'border-color:var(--accent);background:var(--accent-soft)' : ''}">
      ${multi && pend ? `<span class="cb">${on ? icon('check') : ''}</span>` : ''}${same ? (chosen ? `<span class="ok">${icon('check')}</span>` : '') : `<span class="ok">${chosen ? icon('check') : esc(o.key)}</span>`}<span class="ob">${same ? `<span class="okt">${esc(o.key)}</span>` : `<span>${esc(o.label)}</span>`}${o.recommended ? '<span class="rb">권장</span>' : ''}${o.why ? `<span class="why">${esc(o.why)}</span>` : ''}</span></button>`;
  }).join('');
  const actions = pend ? `<div class="dact"><input type="text" placeholder="메모(선택) — 반려 사유 등" data-note="${esc(m.id)}">
     ${multi ? `<button class="btn acc" data-act="submitMulti" data-id="${esc(m.id)}" ${sel.size ? '' : 'disabled'}>${icon('check')}제출</button>` : opts.length ? '' : `<button class="btn acc" data-act="approve" data-id="${esc(m.id)}">${icon('check')}승인</button>`}
     <button class="btn line" data-act="reject" data-id="${esc(m.id)}">${m.badge === 'check' ? '고칠 곳 있음' : '반려'}</button></div>` : '';
  return `<div class="dcard ${pend ? '' : 'done'}">
    <div class="dh">${icon(pend ? 'alert' : 'check')} <span class="dh-t">${pend ? (m.badge === 'check' ? '확인 요청 · 대기' : '결정 요청 · 대기') + (multi ? ' · 여러 개 선택 가능' : '') : esc(resTxt) + (res.ts ? ' · ' + esc(hm(res.ts)) : '')}</span>${g ? dgNavHtml(g, m.id) : ''}</div>
    ${g ? dgTabsHtml(g, m.id) : ''}
    <div class="db">${quoteHtml(m)}${m.title ? `<h4>${esc(m.title)}</h4>` : ''}${m.text ? `<p>${richText(m.text)}</p>` : ''}${imgsHtml(m)}${filesHtml(m)}${docCards(m)}</div>
    ${opts.length ? `<div class="opts">${optHtml}</div>` : ''}${actions}
    ${!pend && res.note ? `<div class="dres">메모: ${esc(res.note)}</div>` : ''}${g ? dgFootHtml(g) : ''}</div>`;
}

function toggleOpt(id, key) {
  const sel = S.msel[id] || (S.msel[id] = new Set());
  sel.has(key) ? sel.delete(key) : sel.add(key);
  const b = document.querySelector(`[data-act="toggleOpt"][data-id="${CSS.escape(id)}"][data-c="${CSS.escape(key)}"]`);
  if (b) { const on = sel.has(key); b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); b.querySelector('.cb').innerHTML = on ? icon('check') : ''; }
  const sub = document.querySelector(`[data-act="submitMulti"][data-id="${CSS.escape(id)}"]`);
  if (sub) sub.disabled = !sel.size;
}

async function resolve(id, result, choice, choices) {
  const inp = document.querySelector(`[data-note="${CSS.escape(id)}"]`);
  const note = inp ? inp.value.trim() : '';
  try {
    const body = {ref: id, result, choice: choice || '', note};
    if (choices) body.choices = choices;
    await api(`/api/rooms/${enc(S.active)}/resolve`, body);
    delete S.msel[id];
    const g = decGroups().of[id];
    if (g) { // 답한 뒤 다음 미답 카드로(뒤쪽 먼저, 없으면 앞쪽), 다 답했으면 그대로
      const i = g.ids.indexOf(id), pend = new Set(S.msgs.filter(m => m.status === 'PENDING' && m.id !== id).map(m => m.id));
      const nx = [...g.ids.slice(i + 1), ...g.ids.slice(0, i)].find(x => pend.has(x));
      S.dcur[g.key] = nx || id;
    }
    const left = S.msgs.filter(m => m.type === 'DECISION' && m.status === 'PENDING' && m.id !== id).length;
    toast((result === 'APPROVED' ? `[${S.active}] 결정 완료` : `[${S.active}] 반려를 보냈습니다`) + (left ? ` — 남은 결정 ${left}건` : ' — 목록 상단 고정이 해제되었습니다.'));
  } catch (e) { toast(e.message === 'already_resolved' ? '이미 처리된 결정입니다.' : '처리 실패: ' + e.message); }
  S.msgsSig = ''; await loadMsgs(false); loadRooms();
}

function jump(id) {
  const g = decGroups().of[id];
  if (g && S.dcur[g.key] !== id) { S.dcur[g.key] = id; renderChat(false); }
  let el = $('msg-' + id);
  if (!el && !S.showAll) { S.showAll = true; renderChat(false); el = $('msg-' + id); }
  if (!el) return toast('원본 메시지를 찾을 수 없습니다.');
  el.scrollIntoView({behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'center'});
  el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash');
}

// ---------- 답장·첨부·전송 ----------
function startReply(id) {
  const m = S.msgs.find(x => x.id === id);
  if (!m) return;
  S.replyTo = {id, who: m.role === 'user' ? '나' : m.from, text: m.type === 'DECISION' ? '[결정요청] ' + (m.title || m.text) : (m.text || (m.images && m.images.length ? '📷 첨부 이미지' : '📎 ' + (m.files || []).map(f => f.name).join(', '))), image: (m.images || [])[0] ? imgSrc(m, m.images[0]) : null};
  renderReply(); saveDraft(); $('chatInput').focus();
}
function renderReply() {
  const b = $('replyBar');
  if (!S.replyTo) return b.classList.add('hidden');
  b.classList.remove('hidden');
  $('replyWho').textContent = `@${S.replyTo.who}에게 답장`;
  $('replyText').textContent = S.replyTo.text.slice(0, 200);
  const t = $('replyThumb');
  if (S.replyTo.image) { t.src = S.replyTo.image; t.classList.remove('hidden'); } else t.classList.add('hidden');
}
function renderImgs() {
  const b = $('imgBar');
  if (!S.pending.length && !S.files.length) return b.classList.add('hidden');
  b.classList.remove('hidden');
  const n = [S.pending.length ? `사진 ${S.pending.length}장` : '', S.files.length ? `파일 ${S.files.length}개` : ''].filter(Boolean).join(' · ');
  b.innerHTML = S.pending.map((p, i) => `<div class="thumb"><img src="${p.data}" alt="${esc(p.name)}" title="${esc(p.name)}"><button data-act="rmImg" data-i="${i}" title="이 사진 빼기">×</button></div>`).join('')
    + S.files.map((f, i) => `<div class="fchip" title="${esc(f.name)}">${icon('clip')}<span class="fn">${esc(f.name)}</span><span class="fs">${esc(fsize(f.size))}</span><button data-act="rmFile" data-i="${i}" title="이 파일 빼기">×</button></div>`).join('')
    + `<span class="hint">${n} · 전송 시 에이전트에게 함께 전달됩니다.</span>`;
}
// 사진(png·jpg·gif·webp, 10MB 이하)은 사진으로, 나머지는 일반 파일로 첨부
function addAny(file, name) {
  if (/^image\/(png|jpeg|gif|webp)$/.test(file.type) && file.size <= 10 * 1024 * 1024) return addFile(file, name);
  name = name || file.name || 'file';
  if (file.size > 20 * 1024 * 1024) return toast(`20MB가 넘어 첨부할 수 없습니다: ${name} (${fsize(file.size)})`);
  if (S.files.length >= 6) return toast('파일은 한 번에 6개까지입니다.');
  const rd = new FileReader();
  rd.onload = () => { S.files.push({name, size: file.size, data: String(rd.result).split(',')[1] || ''}); renderImgs(); saveDraft(); };
  rd.readAsDataURL(file);
}
function addFile(file, name) {
  if (!/^image\/(png|jpeg|gif|webp)$/.test(file.type)) return toast('png·jpg·gif·webp 사진만 첨부할 수 있습니다.');
  if (file.size > 10 * 1024 * 1024) return toast('사진 한 장은 10MB까지입니다.');
  if (S.pending.length >= 6) return toast('사진은 한 번에 6장까지입니다.');
  const rd = new FileReader();
  rd.onload = () => { S.pending.push({name: name || file.name || 'image.png', data: rd.result}); renderImgs(); saveDraft(); };
  rd.readAsDataURL(file);
}
async function latestShot() {
  try {
    const r = await fetch('/api/capture/latest', {cache: 'no-store'});
    if (!r.ok) return toast('바탕화면에 스크린샷이 없습니다.');
    addFile(await r.blob(), '최근 캡처');
    toast('최근 캡처를 첨부했습니다.');
  } catch (e) { toast('캡처를 가져오지 못했습니다.'); }
}
let sending = false;
async function send() {
  if (!S.active || sending) return;
  const key = S.active, inp = $('chatInput'), text = inp.value.trim();
  if (!text && !S.pending.length && !S.files.length) return;
  const todo = text.match(/^\/todo(?:\s+([\s\S]*))?$/); // /todo 내용 → 방 글로 보내지 않고 오늘 TODO md 에 한 줄
  if (todo) return addTodo(key, (todo[1] || '').trim());
  sending = true;
  try {
    await api(`/api/rooms/${enc(key)}/messages`, {text, replyTo: S.replyTo ? S.replyTo.id : '', images: S.pending.map(p => ({name: p.name, data: p.data})),
      files: S.files.map(f => ({name: f.name, data: f.data}))});
    clearTimeout(draftTimer); clearDraft(key);
    if (S.active === key) { inp.value = ''; S.pending = []; S.files = []; S.replyTo = null; renderImgs(); renderReply(); S.msgsSig = ''; await loadMsgs(true); }
    loadRooms();
  } catch (e) { toast('전송 실패: ' + ({file_too_big: '20MB가 넘는 파일이 있습니다.', bad_file: '파일을 읽지 못했습니다.', bad_size: '첨부 전체 크기가 너무 큽니다.', image_too_big: '사진 한 장은 10MB까지입니다.'}[e.message] || e.message)); }
  sending = false;
}

// ---------- 음성 입력: 누르면 녹음, 다시 누르면 멈춤 → 맥(/api/transcribe)에서 받아쓰기 → 입력창 커서 자리에 넣기(자동 전송 없음) ----------
const REC = {mr: null, chunks: [], t0: 0, timer: null, busy: false, starting: false};
const REC_MAX = 5 * 60 * 1000; // 5분 넘으면 저절로 멈춤
function micUi() {
  const b = $('micBtn'), rec = !!REC.mr;
  b.classList.toggle('rec', rec); b.classList.toggle('busy', REC.busy);
  const s = Math.floor((Date.now() - REC.t0) / 1000);
  $('micLabel').textContent = rec ? `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')} 멈춤` : REC.busy ? '변환 중…' : '음성';
  if (rec && Date.now() - REC.t0 > REC_MAX) REC.mr.stop();
}
async function toggleMic() {
  if (REC.busy || REC.starting) return; // 권한 창 뜬 사이 연타해도 녹음기는 하나만
  if (REC.mr) return REC.mr.stop();
  if (!window.isSecureContext) return toast('이 주소(http)에서는 폰 마이크를 쓸 수 없어요. https 주소로 열어 주세요.');
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.MediaRecorder) return toast('이 브라우저는 녹음을 지원하지 않아요.');
  let stream;
  REC.starting = true;
  try { stream = await navigator.mediaDevices.getUserMedia({audio: true}); }
  catch (e) { REC.starting = false; return toast({NotAllowedError: '마이크 권한이 필요해요. 브라우저 설정에서 마이크를 허용해 주세요.', SecurityError: '마이크 권한이 필요해요. 브라우저 설정에서 마이크를 허용해 주세요.', NotFoundError: '마이크를 찾지 못했어요.'}[e.name] || '마이크를 켜지 못했어요: ' + e.name); }
  const mime = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/webm'].find(t => MediaRecorder.isTypeSupported(t)) || '';
  let mr;
  try { mr = new MediaRecorder(stream, mime ? {mimeType: mime} : undefined); }
  catch (e) { REC.starting = false; stream.getTracks().forEach(t => t.stop()); return toast('녹음을 시작하지 못했어요.'); }
  REC.starting = false; REC.mr = mr; REC.chunks = []; REC.t0 = Date.now(); REC.key = S.active; // 글은 녹음을 시작한 방에 넣음
  mr.ondataavailable = e => { if (e.data && e.data.size) REC.chunks.push(e.data); };
  mr.onstop = () => {
    stream.getTracks().forEach(t => t.stop()); clearInterval(REC.timer); REC.mr = null;
    transcribeBlob(new Blob(REC.chunks, {type: mr.mimeType || mime || 'audio/webm'}), REC.key);
  };
  mr.start(1000);
  REC.timer = setInterval(micUi, 250); micUi();
}
async function transcribeBlob(blob, key) {
  if (!blob.size) { micUi(); return toast('녹음된 소리가 없어요.'); }
  REC.busy = true; micUi();
  try {
    const data = await new Promise((ok, no) => { const rd = new FileReader(); rd.onload = () => ok(String(rd.result).split(',')[1] || ''); rd.onerror = no; rd.readAsDataURL(blob); });
    const j = await api('/api/transcribe', {audio: data, mime: blob.type});
    if (S.active !== key) { // 녹음·변환하는 사이 방을 옮겼으면 녹음한 방의 초안에 넣음
      const d = readDraft(key) || {};
      drafts[key] = Object.assign({}, d, {text: (d.text ? d.text.replace(/\s*$/, ' ') : '') + j.text});
      try { localStorage.setItem(DKEY(key), JSON.stringify(drafts[key])); } catch (e2) { /* 저장 공간 부족: 메모리에만 */ }
      toast('받아쓴 글을 녹음한 방의 입력창에 넣어 두었어요.');
    } else {
      const inp = $('chatInput'), a = inp.selectionStart ?? inp.value.length, b = inp.selectionEnd ?? a;
      const pre = inp.value.slice(0, a), ins = (pre && !/\s$/.test(pre) ? ' ' : '') + j.text;
      inp.value = pre + ins + inp.value.slice(b);
      inp.focus(); inp.setSelectionRange(a + ins.length, a + ins.length);
      saveDraft();
    }
  } catch (e) {
    toast({no_speech: '말소리를 알아듣지 못했어요. 다시 말해 주세요.', bad_audio: '녹음 파일을 읽지 못했어요.', audio_too_big: '녹음이 너무 길어요(25MB까지).',
      stt_unavailable: '맥에 받아쓰기 엔진(whisper)이 준비되지 않았어요.', stt_busy: '다른 받아쓰기가 끝나길 기다리다 멈췄어요. 다시 눌러 주세요.', bad_size: '녹음이 너무 길어요.'}[e.message] || '받아쓰기 실패: ' + e.message);
  }
  REC.busy = false; micUi();
}

async function addTodo(key, text) {
  if (!text) return toast('「/todo 내용」처럼 내용을 함께 적어 주세요.');
  sending = true;
  try {
    const r = await api('/api/todo', {text, room: key}); // 티켓 방이면 서버가 「[키] 」를 앞에 붙임
    if (S.active === key) { $('chatInput').value = ''; slashClose(); saveDraft(key); }
    toast(`오늘 TODO(${r.date})에 추가했습니다.`);
    loadDocs();
  } catch (e) { toast('TODO 추가 실패: ' + e.message); }
  sending = false;
}

// ---------- MD 뷰어 ----------
async function loadDocs(forcePath) {
  if (!S.active) { S.docs = []; return renderDocs(); }
  let j; try { j = await api(`/api/rooms/${enc(S.active)}/docs`); } catch (e) { return; }
  const cur = S.docs[S.docIdx] && S.docs[S.docIdx].path;
  if (forcePath) S.extra = forcePath;
  S.docsRaw = j.docs.slice();
  if (S.extra && !S.docsRaw.some(d => d.path === S.extra)) S.docsRaw.unshift({path: S.extra, name: S.extra.split('/').pop(), mtime: 0});
  S.docs = orderDocs(S.docsRaw);
  const want = forcePath || cur;
  const i = want ? S.docs.findIndex(d => d.path === want) : -1;
  S.docIdx = i >= 0 ? i : 0;
  renderDocs();
}
// 문서 고정(방마다 localStorage). 고정 문서는 목록 맨 왼쪽(오늘 TODO 다음, 고정한 순서) + 가로 스크롤해도 왼쪽에 붙어 있음
const DPKEY = 'agenttalk.mdPinsByRoom';
let docPins = {};
try { docPins = JSON.parse(localStorage.getItem(DPKEY) || '{}') || {}; } catch (e) { /* 저장값 깨짐: 기본값 */ }
const roomPins = () => docPins[S.active] || [];
function orderDocs(raw) { // 서버 고정(오늘 TODO) → 사용자 고정(고정한 순서) → 나머지(원래 순서)
  const pins = roomPins(), by = new Map(raw.map(d => [d.path, d]));
  const up = pins.filter(p => by.has(p)).map(p => Object.assign({}, by.get(p), {upin: true}));
  return [...raw.filter(d => d.pin), ...up, ...raw.filter(d => !d.pin && !pins.includes(d.path))];
}
function toggleDocPin(path) {
  const cur = S.docs[S.docIdx] && S.docs[S.docIdx].path, pins = roomPins();
  docPins[S.active] = pins.includes(path) ? pins.filter(p => p !== path) : [...pins, path];
  if (!docPins[S.active].length) delete docPins[S.active];
  try { localStorage.setItem(DPKEY, JSON.stringify(docPins)); } catch (e) { /* 무시 */ }
  S.docs = orderDocs(S.docsRaw || S.docs);
  S.docIdx = Math.max(0, S.docs.findIndex(d => d.path === cur));
  renderDocs();
}
function renderDocs() {
  const tabs = $('mdTabs'), body = $('mdBody');
  if (!S.docs.length) {
    tabs.innerHTML = ''; $('mdMeta').textContent = '문서 없음'; S.docText = ''; S.docSig = ''; body.classList.remove('hview');
    body.innerHTML = `<div class="empty">이 Task에서 생성된 .md 파일이 아직 없습니다.</div>`; return;
  }
  const tab = (d, i) => `<button class="${i === S.docIdx ? 'on' : ''}${d.pin ? ' pin' : ''}${d.upin ? ' upin' : ''}" data-act="docTab" data-i="${i}" title="${esc(d.path)}${d.pin ? ' · 고정' : ''}">${d.pin ? icon('pin') : `<span class="dpin" data-act="docPin" data-path="${esc(d.path)}" title="${d.upin ? '고정 해제' : '맨 왼쪽에 고정'}">${icon('pin')}</span>`}<span class="dn">${esc(d.name)}</span></button>`;
  const np = S.docs.filter(d => d.pin || d.upin).length;
  tabs.innerHTML = (np ? `<div class="pins">${S.docs.slice(0, np).map(tab).join('')}</div>` : '') + S.docs.slice(np).map((d, i) => tab(d, i + np)).join('');
  const d = S.docs[S.docIdx];
  const sig = d.path + ':' + d.mtime + (d.missing ? ':none' : '');
  $('mdMeta').textContent = d.path + (d.mtime ? ' · ' + hm(new Date(d.mtime * 1000).toISOString()) + ' 수정' : '');
  if (sig === S.docSig) return;
  S.docSig = sig;
  if (d.missing) { // 오늘 TODO 파일이 아직 없음
    S.docText = ''; body.classList.remove('hview');
    body.innerHTML = `<div class="empty">오늘 TODO가 아직 없습니다.<br>입력창에 <b>/todo 내용</b>을 보내면 여기에 추가됩니다.</div>`;
    if (S.mq.open) mdFind(false);
    return;
  }
  const fileUrl = '/file/' + d.path.split('/').map(encodeURIComponent).join('/');
  body.classList.toggle('hview', isHtml(d.path));
  if (isHtml(d.path)) { // 웹뷰: allow-scripts 만(같은 출처 아님 → AgentTalk 쿠키·API 못 씀). 복사용 원문은 따로 받음
    S.docText = '';
    body.innerHTML = `<iframe sandbox="allow-scripts" referrerpolicy="no-referrer" title="${esc(d.name)}" src="/view/${d.path.split('/').map(encodeURIComponent).join('/')}"></iframe>`;
    if (S.mq.open) mdFind(false); // 웹뷰(iframe) 안은 검색 못 함 → 0/0
    fetch(fileUrl, {cache: 'no-store'}).then(r => r.ok ? r.text() : '').then(t => { if (S.docSig === sig) S.docText = t; }).catch(() => {});
    return;
  }
  fetch(fileUrl, {cache: 'no-store'}).then(r => r.ok ? r.text() : Promise.reject()).then(t => {
    S.docText = t;
    body.innerHTML = DOMPurify.sanitize(marked.parse(t, {gfm: true}));
    const dir = d.path.split('/').slice(0, -1).join('/');
    body.querySelectorAll('img[src],a[href]').forEach(el => {
      const attr = el.tagName === 'IMG' ? 'src' : 'href', v = el.getAttribute(attr);
      if (!v || /^(https?:|data:|#|mailto:)/i.test(v)) { if (el.tagName === 'A') { el.target = '_blank'; el.rel = 'noopener'; } return; }
      const rp = rootPfx(); let p = rp && v.startsWith(rp) ? v.slice(rp.length) : v.startsWith('/') ? null : new URL(v, 'http://x/' + dir + '/').pathname.slice(1);
      if (!p) { if (el.tagName === 'IMG') el.src = '/img?p=' + encodeURIComponent(v); return; }
      if (el.tagName === 'A' && (p.endsWith('.md') || (isHtml(p) && p.startsWith(S.cfg.roomsRel)))) { el.href = '#'; el.dataset.act = 'openDoc'; el.dataset.path = decodeURIComponent(p); }
      else el.setAttribute(attr, '/file/' + p);
    });
    setupTasks(body, t, d);
    body.scrollTop = 0;
    if (S.mq.open) mdFind(false);
  }).catch(() => { body.innerHTML = `<div class="empty">문서를 열 수 없습니다: ${esc(d.path)}</div>`; });
}
// MD 체크박스: 누르면 md 의 [ ]↔[x] 저장(/api/doc/toggle). 줄 찾기는 server.py task_lines 와 같은 규칙(코드 블록 안 제외)
const TASK_RE = /^((?:\s*>)*\s*(?:[-*+]|\d+[.)])\s+\[)([ xX])(\](?:\s|$))/, FENCE_RE = /^(?:\s*>)*\s{0,3}(```|~~~)/;
function taskLines(lines) {
  const out = []; let fence = null;
  lines.forEach((ln, i) => {
    const f = ln.match(FENCE_RE);
    if (f) { fence = fence === f[1] ? null : (fence || f[1]); return; }
    if (!fence && TASK_RE.test(ln)) out.push(i);
  });
  return out;
}
function markTask(li, on) { // 체크된 li 자신의 글만 취소선(중첩 목록 앞까지 .tk 로 감쌈)
  let tk = li.querySelector(':scope > .tk');
  if (!tk) {
    tk = document.createElement('div'); tk.className = 'tk';
    const own = []; for (const n of li.childNodes) { if (n.nodeName === 'UL' || n.nodeName === 'OL') break; own.push(n); }
    li.insertBefore(tk, own[0] || null); tk.append(...own);
  }
  li.classList.toggle('done', on);
}
function setupTasks(body, text, d) {
  const boxes = [...body.querySelectorAll('li input[type=checkbox]')];
  boxes.forEach(b => { const li = b.closest('li'); if (li) markTask(li, b.checked); });
  const lines = text.split('\n').map(l => l.replace(/\r$/, '')), tl = taskLines(lines);
  if (boxes.length !== tl.length) return; // 줄과 맞출 수 없으면 읽기 전용(disabled 그대로)
  boxes.forEach((b, i) => {
    b.disabled = false;
    b.addEventListener('change', async () => {
      const on = b.checked, li = b.closest('li');
      b.disabled = true;
      try {
        const r = await api('/api/doc/toggle', {path: d.path, idx: i, checked: on, line: lines[tl[i]]});
        lines[tl[i]] = r.line; S.docText = lines.join('\n');
        if (li) markTask(li, on);
        if (d.mtime) { // 목록 새로고침 때 다시 그려 스크롤이 맨 위로 가지 않게
          d.mtime = r.mtime; const raw = (S.docsRaw || []).find(x => x.path === d.path); if (raw) raw.mtime = r.mtime;
          if (S.docSig.startsWith(d.path + ':')) S.docSig = d.path + ':' + r.mtime;
        }
        b.disabled = false;
      } catch (e) {
        b.checked = !on; b.disabled = false;
        if (e.message === 'conflict') { toast('문서가 바뀌어 다시 불러옵니다.'); S.docSig = ''; renderDocs(); }
        else toast('체크 저장 실패: ' + e.message);
      }
    });
  });
}
// MD 뷰어 문서 검색: 방 대화 검색과 같은 모양. 본문 글자 조각을 <mark class="hl"> 로 감싸고 Enter=다음, Shift+Enter=이전
function mdUnmark() {
  $('mdBody').querySelectorAll('mark.hl').forEach(m => { const p = m.parentNode; m.replaceWith(m.textContent); p.normalize(); });
}
function mdFind(scroll) {
  mdUnmark();
  const q = S.mq.q.toLowerCase(), body = $('mdBody');
  if (q) {
    const w = document.createTreeWalker(body, NodeFilter.SHOW_TEXT), nodes = [];
    while (w.nextNode()) nodes.push(w.currentNode);
    for (const n of nodes) {
      const t = n.nodeValue, lt = t.toLowerCase();
      let at = lt.indexOf(q); if (at < 0) continue;
      const f = document.createDocumentFragment(); let p = 0;
      while (at >= 0) {
        f.append(t.slice(p, at));
        const mk = document.createElement('mark'); mk.className = 'hl'; mk.textContent = t.slice(at, at + q.length); f.append(mk);
        p = at + q.length; at = lt.indexOf(q, p);
      }
      f.append(t.slice(p)); n.replaceWith(f);
    }
  }
  const n = body.querySelectorAll('mark.hl').length;
  S.mq.idx = n ? Math.min(Math.max(S.mq.idx, 0), n - 1) : -1;
  mdShowHit(scroll);
}
function mdShowHit(scroll) {
  const ms = $('mdBody').querySelectorAll('mark.hl'), n = ms.length;
  ms.forEach((m, i) => m.classList.toggle('cur', i === S.mq.idx));
  $('mdCount').textContent = n ? `${S.mq.idx + 1}/${n}` : (S.mq.q ? '0/0' : '');
  if (scroll && ms[S.mq.idx]) ms[S.mq.idx].scrollIntoView({block: 'center'});
}
function mdStep(d) {
  const n = $('mdBody').querySelectorAll('mark.hl').length; if (!n) return;
  S.mq.idx = (S.mq.idx + d + n) % n; mdShowHit(true);
}
function openMdSearch() {
  if (!state.md.open) { state.md.open = true; syncPanels(); saveMdOpen(); }
  S.mq.open = true; $('mdSearchBar').classList.remove('hidden');
  const i = $('mdSearch'); i.focus(); i.select();
}
function closeMdSearch() {
  if (!S.mq.open) return;
  S.mq = {open: false, q: '', idx: -1};
  $('mdSearch').value = ''; $('mdCount').textContent = ''; $('mdSearchBar').classList.add('hidden');
  mdUnmark();
}
// master 방에서 MD 뷰어를 열면 고정된 오늘 TODO 탭을 보여 준다(다른 방은 그대로)
function showPinnedTodo() {
  if (S.active !== '_master') return;
  const i = S.docs.findIndex(d => d.pin);
  if (i >= 0) { S.docIdx = i; renderDocs(); }
  loadDocs(); // 열자마자 최신 내용
}
function openDoc(path) {
  if (!state.md.open) { state.md.open = true; syncPanels(); saveMdOpen(); }
  const i = S.docs.findIndex(d => d.path === path);
  if (i >= 0) { S.docIdx = i; renderDocs(); } else loadDocs(path);
}

// ---------- 방 추가·나가기 ----------
async function openAdd() {
  $('newKey').value = ''; $('newTitle').value = '';
  const m = $('addModal'), t = tmuxMode();  // Orca 없이: 쉬운 말, 생략 가능한 칸(키·레포)은 숨김
  m.querySelector('.mhead h3').textContent = t ? '새 일 추가' : '새 Task 추가 및 에이전트 방 개설';
  m.querySelector('.mhead .sub').textContent = t ? '일 이름을 적으면 방이 열리고 담당 에이전트가 바로 일을 시작합니다.' : '등록 즉시 전용 티켓 에이전트 방과 task-plan.md가 생성됩니다.';
  $('newTitle').previousElementSibling.innerHTML = (t ? '일 이름' : '작업 제목') + ' <span class="acc-t">*</span>';
  $('newTitle').placeholder = t ? '예: 가족 여행 일정 짜기' : '예: 로그인 화면 문구 수정';
  $('newKey').closest('.fld').classList.toggle('hidden', t);
  $('newRepos').closest('.fld').classList.toggle('hidden', t);
  m.querySelector('[data-act=confirmAdd]').lastChild.textContent = t ? ' 만들고 들어가기' : ' Task 생성 및 입장';
  m.classList.remove('hidden');
  setTimeout(() => $(t ? 'newTitle' : 'newKey').focus(), 50);
  if (!S.repos) { try { S.repos = (await api('/api/repos')).repos; } catch (e) { S.repos = []; } }
  $('newRepos').innerHTML = S.repos.map(r => `<label><input type="checkbox" value="${esc(r)}">${esc(r)}</label>`).join('');
}
async function confirmAdd() {
  const key = $('newKey').value.trim().toUpperCase(), title = $('newTitle').value.trim();
  if (!title) { toast(tmuxMode() ? '일 이름을 입력해 주세요.' : '작업 제목을 입력해 주세요.'); return $('newTitle').focus(); }
  if (key && !/^[A-Z][A-Z0-9]+-\d+$/.test(key)) return toast('티켓 키 형식이 아닙니다(예: PROJ-123).');
  const repos = [...document.querySelectorAll('#newRepos input:checked')].map(e => e.value);
  try {
    const j = await api('/api/rooms', {key, title, repos});
    $('addModal').classList.add('hidden');
    await loadRooms();
    if (j.redirect) { await selectRoom(j.redirect); toast('티켓이 없어 master 방에서 먼저 논의합니다.'); }
    else { await selectRoom(j.key); toast(j.existed ? `[${j.key}] 이미 있는 방으로 이동했습니다.` : j.launched ? `[${j.key}] 방을 열고 담당 에이전트를 띄우는 중입니다(10~20초).` : `[${j.key}] 방을 열었습니다. 에이전트 생성 요청을 master 방에 올렸습니다.`); }
  } catch (e) { toast(e.message === 'tmux_missing' ? e.detail : '추가 실패: ' + e.message); }
}
function openLeave() {
  if (!S.room || S.room.fixed) return;
  $('leaveTitle').textContent = `[${S.room.key}] ${S.room.title}`;
  if (tmuxMode()) $('leaveModal').querySelectorAll('.lv > div')[1].lastElementChild.innerHTML = '에이전트 작업 폴더는 <b>남겨 둠</b> — 만든 파일은 그대로';
  $('leaveModal').classList.remove('hidden');
}
async function confirmLeave() {
  const key = S.active;
  $('leaveModal').classList.add('hidden');
  try {
    await api(`/api/rooms/${enc(key)}/leave`, {});
    toast(`[${key}] 에이전트 종료와 보관을 진행합니다.`);
  } catch (e) { toast('나가기 실패: ' + e.message); }
  S.msgsSig = ''; loadMsgs(false);
}

// ---------- 패널 ----------
const state = {
  rooms: {open: true, width: 310, min: 220, max: 560, el: 'roomsPanel'},
  chat: {open: true, width: null, min: 300, max: 1400, el: 'chatPanel'},
  md: {open: true, width: 360, min: 240, max: Infinity, el: 'mdPanel'}, // 최대 폭 고정 없음(끌 때 창 폭까지만)
};
// 채팅 목록·MD 뷰어 폭(채팅방은 남는 폭)을 localStorage 에 저장해 새로고침해도 유지
const WKEY = 'agenttalk.panelWidths';
try { const w = JSON.parse(localStorage.getItem(WKEY) || '{}'); for (const k of ['rooms', 'md']) if (+w[k]) state[k].width = Math.max(state[k].min, Math.min(state[k].max, +w[k])); } catch (e) { /* 저장값 깨짐: 기본값 */ }
// MD 칸 열림·닫힘은 방(key)마다 저장. 저장값이 없는 방은 mdDefault(열림, 태블릿 폭은 닫힘)
const MKEY = 'agenttalk.mdOpenByRoom';
let mdByRoom = {}, mdDefault = true;
try { mdByRoom = JSON.parse(localStorage.getItem(MKEY) || '{}') || {}; } catch (e) { /* 저장값 깨짐: 기본값 */ }
const saveMdOpen = () => { if (!S.active) return; mdByRoom[S.active] = state.md.open; try { localStorage.setItem(MKEY, JSON.stringify(mdByRoom)); } catch (e) { /* 무시 */ } };
const saveWidths = () => { try { localStorage.setItem(WKEY, JSON.stringify({rooms: state.rooms.width, md: state.md.width})); } catch (e) { /* 무시 */ } };
// 창이 좁아 저장 폭이 화면을 넘으면 보여 줄 폭만 줄인다(저장값은 그대로 → 창을 다시 키우면 복원). MD 뷰어부터 최소 폭까지 줄임
function fitWidths() {
  const w = {rooms: state.rooms.width, md: state.md.width};
  let over = (state.rooms.open ? w.rooms : 0) + (state.md.open ? w.md : 0) + (state.chat.open ? state.chat.min : 0) + 10 - window.innerWidth;
  for (const k of ['md', 'rooms']) {
    if (over <= 0 || !state[k].open) continue;
    const cut = Math.min(over, w[k] - state[k].min); w[k] -= cut; over -= cut;
  }
  return w;
}
function togglePanel(k) {
  const t = state[k];
  if (t.open && Object.values(state).filter(p => p.open).length <= 1) return toast('최소 1개의 작업 창은 열려 있어야 합니다.');
  t.open = !t.open; syncPanels();
  if (k === 'md') saveMdOpen();
}
function syncPanels() {
  const fit = fitWidths();
  for (const [k, c] of Object.entries(state)) {
    const el = $(c.el);
    el.classList.toggle('hidden', !c.open);
    if (c.open && c.width) el.style.width = (fit[k] || c.width) + 'px';
  }
  $('dockLeft').classList.toggle('hidden', state.rooms.open);
  const anyR = !state.chat.open || !state.md.open;
  $('dockRight').classList.toggle('hidden', !anyR);
  for (const k of ['chat', 'md']) $('db-' + k).classList.toggle('hidden', state[k].open);
  $('rz-rooms').classList.toggle('hidden', !(state.rooms.open && (state.chat.open || state.md.open)));
  $('rz-md').classList.toggle('hidden', !(state.md.open && (state.rooms.open || state.chat.open)));
  const md = $('mdPanel'), rooms = $('roomsPanel');
  [md, rooms].forEach(e => e.classList.remove('grow'));
  if (!state.chat.open) {
    const g = state.md.open ? md : rooms;
    g.classList.add('grow'); g.style.width = '';
  }
}
function initResizers() {
  document.querySelectorAll('.resizer').forEach(rz => rz.addEventListener('mousedown', e => {
    e.preventDefault();
    const el = $(rz.dataset.target), edge = rz.dataset.edge;
    const k = Object.keys(state).find(x => state[x].el === rz.dataset.target), c = state[k];
    const x0 = e.clientX, w0 = el.getBoundingClientRect().width;
    rz.classList.add('resizing'); document.body.classList.add('is-resizing');
    // MD 뷰어는 상한 대신 그 순간 창 폭에서 방 목록·채팅 최소 폭을 뺀 만큼까지만(fitWidths 와 같은 계산)
    const lim = k === 'md' ? Math.max(c.min, window.innerWidth - (state.rooms.open ? $('roomsPanel').getBoundingClientRect().width : 0) - (state.chat.open ? state.chat.min : 0) - 10) : c.max;
    const mv = ev => { const d = ev.clientX - x0; c.width = Math.max(c.min, Math.min(c.max, lim, edge === 'right' ? w0 + d : w0 - d)); el.style.width = c.width + 'px'; };
    const up = () => { rz.classList.remove('resizing'); document.body.classList.remove('is-resizing'); document.removeEventListener('mousemove', mv); document.removeEventListener('mouseup', up); saveWidths(); };
    document.addEventListener('mousemove', mv); document.addEventListener('mouseup', up);
  }));
}

async function togglePin(key) {
  const r = S.rooms.find(x => x.key === key); if (!r) return;
  try {
    await api(`/api/rooms/${enc(key)}/pin`, {pinned: !r.pinned});
    r.pinned = !r.pinned; renderList(); if (key === S.active) renderChat(false);
    toast(r.pinned ? `「${r.title}」을 고정 방에 고정했습니다.` : `「${r.title}」 고정을 해제했습니다.`);
  } catch (e) { toast('실패: ' + e.message); }
}

// ---------- 오른쪽 상단 새 글 알림 (지금 보고 있지 않은 방의 에이전트 글, 최대 3개, 6초 뒤 닫힘) ----------
let lastSeen = null; // 방 key → 마지막으로 본 lastId. 첫 로드는 기준만 잡고 띄우지 않는다.
let notifs = [];
function notifyNew(rooms) {
  const first = !lastSeen; const prev = lastSeen || {};
  lastSeen = {};
  for (const r of rooms) {
    lastSeen[r.key] = r.lastId;
    if (!first && r.lastId && prev[r.key] && r.lastId > prev[r.key]) sysNotify(r, prev[r.key]);
    if (first || !r.lastId || r.lastId === prev[r.key] || r.key === S.active || r.lastRole !== 'agent') continue;
    const dec = r.lastType === 'DECISION';
    pushNotif({k: r.key, tag: r.fixed ? r.title : r.key, sender: r.lastFrom || '에이전트', label: dec ? '결정 요청' : (r.lastType === 'QUESTION' ? '질문' : '새 글'), msg: czMask(r.preview), dec});
  }
}

// ---------- 브라우저(OS) 알림: 에이전트의 결정·질문 카드, 완료 줄, 사용자 글에 대한 답만. 첫 로드 기준 이후 새 글만, id 당 한 번 ----------
const notified = new Set();
const canNotify = () => 'Notification' in window && window.isSecureContext;
const swReg = canNotify() && 'serviceWorker' in navigator ? navigator.serviceWorker.register('/sw.js').catch(() => null) : Promise.resolve(null);
if ('serviceWorker' in navigator) navigator.serviceWorker.addEventListener('message', e => { const k = e.data && e.data.openRoom; if (k) { setMv('chat'); selectRoom(k); } });
function notifWorthy(m) {
  if (m.role !== 'agent' || m.toAgent) return false;
  return m.type === 'DECISION' || m.type === 'QUESTION' || !!m.done || !!(m.quote && m.quote.role === 'user');
}
function renderNotifBtn() { $('notifBtn').classList.toggle('hidden', !canNotify() || Notification.permission !== 'default'); }
async function notifOn() { try { await Notification.requestPermission(); } catch (e) { /* 막힌 브라우저 */ } renderNotifBtn(); pushSub(); }
// Web Push: 알림이 허용된 기기는 접속할 때마다 구독을 서버에 저장(앱을 닫아도 서버가 보냄). 서버 키가 바뀌었으면 다시 구독
async function pushSub() {
  if (!canNotify() || Notification.permission !== 'granted' || !('PushManager' in window)) return;
  try {
    const reg = await swReg; if (!reg) return;
    await navigator.serviceWorker.ready;
    const key = Uint8Array.from(atob((await api('/api/push/key')).key.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
    let sub = await reg.pushManager.getSubscription();
    const old = sub && sub.options.applicationServerKey && new Uint8Array(sub.options.applicationServerKey);
    if (sub && (!old || old.length !== key.length || old.some((b, i) => b !== key[i]))) { await sub.unsubscribe(); sub = null; }
    if (!sub) sub = await reg.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: key});
    await api('/api/push/subscribe', {sub: sub.toJSON()});
  } catch (e) { /* 푸시 미지원·차단: 폴링 알림만 */ }
}
async function sysNotify(r, prevId) {
  if (!canNotify() || Notification.permission !== 'granted') return;
  if (document.visibilityState === 'visible' && document.hasFocus() && S.active === r.key) return; // 지금 보고 있는 방
  let j; try { j = await api(`/api/rooms/${enc(r.key)}/messages`); } catch (e) { return; }
  const reg = await swReg;
  for (const m of j.messages) {
    if (m.id <= prevId || notified.has(m.id) || !notifWorthy(m)) continue;
    notified.add(m.id);
    const label = m.type === 'DECISION' ? '🔴 결정 필요' : m.type === 'QUESTION' ? '❓ 질문' : m.done ? '✅ 완료' : '💬 답장';
    const title = `${label} · ${r.fixed ? r.title : r.key}`;
    const first = ((m.type === 'DECISION' ? (m.title || m.text) : m.text) || '').split('\n').map(x => x.trim()).find(Boolean) || '';
    const opt = {body: czMask(first).slice(0, 120), tag: m.id, data: {key: r.key}, icon: '/icon-192.png'};
    if (reg) { reg.showNotification(title, opt).catch(() => {}); continue; }
    try { const n = new Notification(title, opt); n.onclick = () => { window.focus(); setMv('chat'); selectRoom(r.key); n.close(); }; } catch (e) { /* 폰 크롬 등 */ }
  }
}
function pushNotif(n) {
  n.id = 'nb-' + Date.now() + '-' + Math.random().toString(36).slice(2, 6);
  notifs = [n, ...notifs.filter(x => x.k !== n.k)].slice(0, 3);
  renderNotifs();
  setTimeout(() => closeNotif(n.id), 12000);
}
function closeNotif(id) {
  if (swipe && swipe.id === id) { swipe.expired = true; return; } // 미는 중이면 다 민 뒤에 닫는다
  const el = document.getElementById(id);
  const done = () => { notifs = notifs.filter(n => n.id !== id); renderNotifs(); };
  if (el) { el.classList.add('closing'); setTimeout(done, 200); } else done();
}
// 오른쪽으로 밀어서 닫기(맥 알림처럼): 마우스 드래그·트랙패드 가로 스크롤. 폭의 35% 넘게 밀면 닫고, 덜 밀면 제자리.
let swipe = null, noClickUntil = 0;
function swipeMove(dx) {
  const el = document.getElementById(swipe.id); if (!el) return;
  swipe.dx = Math.max(0, dx);
  el.style.animation = 'none'; el.style.transition = 'none';
  el.style.transform = `translateX(${swipe.dx}px)`; el.style.opacity = Math.max(0.3, 1 - swipe.dx / (el.offsetWidth * 1.2));
}
function swipeEnd() {
  const s = swipe; swipe = null; if (!s) return;
  if (s.dx > 5) noClickUntil = Date.now() + 300; // 밀었으면 뒤따르는 클릭(방 이동)은 무시
  const el = document.getElementById(s.id); if (!el) return;
  el.style.transition = 'transform .2s ease-out, opacity .2s ease-out';
  if (s.dx > el.offsetWidth * 0.35) {
    el.style.transform = `translateX(${el.offsetWidth + 40}px)`; el.style.opacity = 0;
    setTimeout(() => { notifs = notifs.filter(n => n.id !== s.id); renderNotifs(); }, 200);
  } else {
    el.style.transform = ''; el.style.opacity = '';
    if (s.expired) setTimeout(() => closeNotif(s.id), 200);
  }
}
$('notifStack').addEventListener('pointerdown', e => {
  const el = e.target.closest('.nb'); if (!el || e.button !== 0 || swipe) return;
  swipe = {id: el.id, x0: e.clientX, dx: 0};
  el.setPointerCapture(e.pointerId);
});
$('notifStack').addEventListener('pointermove', e => { if (swipe && swipe.x0 != null) swipeMove(e.clientX - swipe.x0); });
$('notifStack').addEventListener('pointerup', swipeEnd);
$('notifStack').addEventListener('pointercancel', swipeEnd);
$('notifStack').addEventListener('wheel', e => {
  const el = e.target.closest('.nb'); if (!el || Math.abs(e.deltaX) <= Math.abs(e.deltaY)) return;
  e.preventDefault();
  if (!swipe) swipe = {id: el.id, x0: null, dx: 0};
  if (swipe.x0 != null) return; // 마우스로 미는 중
  swipeMove(swipe.dx - e.deltaX); // 맥 기본(자연스러운 스크롤): 두 손가락을 오른쪽으로 밀면 deltaX < 0
  clearTimeout(swipe.t); swipe.t = setTimeout(swipeEnd, 150);
}, {passive: false});
$('notifStack').addEventListener('click', e => { if (Date.now() < noClickUntil) e.stopPropagation(); }, true);
function renderNotifs() {
  $('notifStack').innerHTML = notifs.map(n => `<div class="nb ${n.dec ? 'dec' : ''}" id="${n.id}" data-act="openNotif" data-id="${n.id}" data-k="${esc(n.k)}" title="이 채팅방으로 이동">
   <div class="nb-ic">${icon(n.dec ? 'alert' : 'chat')}</div>
   <div class="nb-b"><div class="nb-h"><span class="row" style="min-width:0;gap:6px"><span class="nb-k">[${esc(n.tag)}]</span><span class="nb-s">${esc(n.sender)}</span></span>
    <span class="row" style="gap:6px;flex-shrink:0"><span class="nb-t">지금</span><button class="nb-x" data-act="closeNotif" data-id="${n.id}" title="알림 닫기">${icon('x')}</button></span></div>
    <div class="nb-l">${esc(n.label)}</div><p class="nb-m">${esc(n.msg)}</p></div></div>`).join('');
}

// ---------- 공통 ----------
// ---------- 스킬 선택: 고르면 입력창 맨 앞에 「/스킬이름 」(보내기는 사용자가) ----------
const SKKEY = 'agenttalk.skillRecent';
const skRecent = () => { try { return JSON.parse(localStorage.getItem(SKKEY) || '[]'); } catch (e) { return []; } };
function skFiltered(q = $('skillQ').value.trim().toLowerCase()) {
  const rec = skRecent();
  const rank = n => { const i = rec.indexOf(n); return i < 0 ? 1e9 : i; };
  const pre = n => !q ? 0 : n.toLowerCase() === q ? 0 : n.toLowerCase().startsWith(q) ? 1 : 2; // 이름이 검색어와 같거나 검색어로 시작하면 위로(/to → /todo)
  return (S.skills || []).filter(x => !q || (x.name + ' ' + x.desc).toLowerCase().includes(q))
    .sort((a, b) => pre(a.name) - pre(b.name) || rank(a.name) - rank(b.name) || a.name.localeCompare(b.name));
}
function renderSkills() {
  const box = $('skillList');
  if (!S.skills) { box.innerHTML = '<div class="empty">불러오는 중…</div>'; return; }
  const list = skFiltered(), rec = skRecent();
  box.innerHTML = list.length ? list.map((x, i) => `<button class="sk ${i === 0 ? 'on' : ''}" data-act="pickSkill" data-n="${esc(x.name)}" title="${esc(x.desc)}"><b>/${esc(x.name)}</b><span class="src">${rec.includes(x.name) ? '최근 · ' : ''}${esc(x.src)}</span><p>${esc(x.desc)}</p></button>`).join('')
    : '<div class="empty">맞는 스킬이 없습니다.</div>';
}
async function openSkills() {
  $('skillQ').value = ''; $('skillModal').classList.remove('hidden'); renderSkills();
  if (!matchMedia('(max-width:768px)').matches) $('skillQ').focus(); // 폰은 키보드가 목록을 가리지 않게 자동 포커스 안 함
  if (!S.skills) {
    try { S.skills = (await api('/api/skills')).skills || []; } catch (e) { S.skills = null; $('skillList').innerHTML = `<div class="empty">목록을 못 불러왔습니다: ${esc(e.message)}</div>`; return; }
    renderSkills();
  }
}
// ---------- 입력창 「/」 자동완성: 줄 맨 앞·공백 뒤 「/글자」 → 입력창 위 팝업, 고르면 스킬 버튼과 같은 결과 ----------
const SL = { open: false, start: -1, q: '', idx: 0, off: -1, loading: false }; // off = Esc로 닫은 「/」 위치(같은 토큰엔 다시 안 뜸)
function slashCheck() {
  const inp = $('chatInput'), pos = inp.selectionStart;
  const m = inp.selectionEnd === pos && inp.value.slice(0, pos).match(/(^|\s)\/([^\s/]*)$/);
  if (!m) { SL.off = -1; return slashClose(); }
  const start = pos - m[2].length - 1;
  if (start === SL.off) return slashClose();
  if (!SL.open || SL.start !== start || SL.q !== m[2]) SL.idx = 0;
  Object.assign(SL, { open: true, start, q: m[2] });
  renderSlash();
  if (!S.skills && !SL.loading) {
    SL.loading = true;
    api('/api/skills').then(r => { S.skills = r.skills || []; }, () => {}).finally(() => { SL.loading = false; if (SL.open) renderSlash(); });
  }
}
function slashList() { return S.skills ? skFiltered(SL.q.toLowerCase()) : []; }
function renderSlash() {
  const box = $('slashPop'); box.classList.remove('hidden');
  if (!S.skills) { box.innerHTML = `<div class="empty">${SL.loading ? '불러오는 중…' : '목록을 못 불러왔습니다.'}</div>`; return; }
  const list = slashList(), rec = skRecent();
  if (SL.idx >= list.length) SL.idx = Math.max(0, list.length - 1);
  box.innerHTML = list.length ? list.map((x, i) => `<button class="sk ${i === SL.idx ? 'on' : ''}" data-act="slashPick" data-n="${esc(x.name)}" title="${esc(x.desc)}"><b>/${esc(x.name)}</b><span class="src">${rec.includes(x.name) ? '최근 · ' : ''}${esc(x.src)}</span><p>${esc(x.desc)}</p></button>`).join('')
    : '<div class="empty">맞는 스킬 없음</div>';
  box.querySelector('.sk.on')?.scrollIntoView({ block: 'nearest' });
}
function slashClose() { SL.open = false; $('slashPop').classList.add('hidden'); }
function slashPick(name) {
  const inp = $('chatInput'), end = SL.start + 1 + SL.q.length;
  inp.value = inp.value.slice(0, SL.start) + inp.value.slice(end).replace(/^ /, ''); // 친 「/글자」를 지우고
  slashClose(); SL.off = -1;
  pickSkill(name); // 스킬 버튼으로 고를 때와 같은 결과(맨 앞 「/스킬이름 」)
}
function slashKey(e) { // 팝업이 열려 있으면 처리하고 true
  if (!SL.open) return false;
  const list = slashList();
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault(); if (list.length) { SL.idx = (SL.idx + (e.key === 'ArrowDown' ? 1 : -1) + list.length) % list.length; renderSlash(); } return true;
  }
  if (e.key === 'Enter' || e.key === 'Tab') {
    if (e.isComposing) return true; // 한글 조합 중 Enter 는 무시
    e.preventDefault(); if (list[SL.idx]) slashPick(list[SL.idx].name); return true;
  }
  if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); SL.off = SL.start; slashClose(); return true; }
  return false;
}
const closeSkills = () => $('skillModal').classList.add('hidden');
function pickSkill(name) {
  closeSkills();
  try { localStorage.setItem(SKKEY, JSON.stringify([name, ...skRecent().filter(n => n !== name)].slice(0, 30))); } catch (e) { /* 무시 */ }
  const inp = $('chatInput'), pre = `/${name} `;
  inp.value = pre + inp.value.replace(/^\/[\w.:-]+(?:\s+|$)/, ''); // 앞에 다른 /스킬이 있으면 바꿈
  inp.focus(); inp.setSelectionRange(pre.length, pre.length);
  saveDraft();
}

// ---------- Artifact 목록: 지금 방이 만든 claude.ai/artifact 링크(방 메시지·방 폴더 문서), 누르면(제목·「Chrome에서 열기」) 서버 맥의 Chrome으로 바로 열기 ----------
function artFiltered() {
  const qs = $('artQ').value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  return (S.arts || []).filter(x => { const h = (x.title + ' ' + x.ctx + ' ' + x.src + ' ' + x.id).toLowerCase(); return qs.every(q => h.includes(q)); });
}
function renderArts() {
  const box = $('artList');
  if (!S.arts) { box.innerHTML = '<div class="empty">불러오는 중…</div>'; return; }
  const list = artFiltered();
  box.innerHTML = list.length ? list.map((x, i) => `<div class="sk ska ${i === 0 ? 'on' : ''}"><a class="skm" href="${esc(x.url)}" target="_blank" rel="noopener" data-act="openArt" data-u="${esc(x.url)}" title="Chrome에서 열기: ${esc(x.url)}"><b>${esc(x.title)}</b><span class="src">${esc(x.when)} · ${esc(x.src)}</span><p>${esc(x.ctx)}</p></a><button class="skins" data-act="openArt" data-u="${esc(x.url)}" title="Chrome에서 열기">Chrome에서 열기</button></div>`).join('')
    : `<div class="empty">${S.arts.length ? '맞는 Artifact가 없습니다.' : '이 방에서 만든 Artifact가 없습니다.'}</div>`;
}
async function openArts() {
  const room = S.active;
  if (S.artRoom !== room) S.arts = null;  // 다른 방 목록은 보이지 않게
  S.artRoom = room;
  $('artQ').value = ''; $('artModal').classList.remove('hidden'); renderArts();
  if (!matchMedia('(max-width:768px)').matches) $('artQ').focus();
  try { const r = (await api('/api/artifacts?room=' + enc(room))).artifacts || []; if (S.artRoom !== room) return; S.arts = r; } catch (e) { if (S.artRoom !== room) return; if (!S.arts) { $('artList').innerHTML = `<div class="empty">목록을 못 불러왔습니다: ${esc(e.message)}</div>`; return; } }
  if (!$('artModal').classList.contains('hidden')) renderArts();
}
const closeArts = () => $('artModal').classList.add('hidden');
async function openChrome(url) {  // 서버(맥)가 open -a "Google Chrome" 으로 연다 — 맥이 아니거나 실패하면 이 브라우저 새 탭으로
  closeArts();
  try { await api('/api/open-url', {url}); toast('Chrome에서 열었습니다.'); }
  catch (e) { toast('Chrome으로 열지 못해 새 탭으로 엽니다: ' + e.message); window.open(url, '_blank', 'noopener'); }
}

function toast(t) {
  const d = document.createElement('div'); d.className = 'toast'; d.textContent = t; $('toasts').appendChild(d);
  setTimeout(() => d.remove(), 2600);
}
// 「답변 작성 중」 X → 중단 확인 창(stopModal)의 「중단」
async function confirmStop() {
  $('stopModal').classList.add('hidden');
  try { await api(`/api/rooms/${enc(S.active)}/stop`, {id: S.stopId}); await loadMsgs(true); toast('중단했습니다.'); } catch (e) { toast('실패: ' + e.message); }
}
document.addEventListener('click', e => {
  if (S.jira.open && !e.target.closest('.jwrap')) { S.jira.open = false; renderChat(false); } // 바깥 누르면 Jira 메뉴 닫기
  if (!$('workPop').classList.contains('hidden') && !e.target.closest('#workPop,#workChip')) closeWork(); // 바깥 누르면 세션 팝오버 닫기
  const el = e.target.closest('[data-act]'); if (!el) return;
  const a = el.dataset.act;
  if (el.tagName === 'A' && (a === 'openDoc' || a === 'openArt')) e.preventDefault();
  ({
    toggle: () => { const opening = el.dataset.p === 'md' && !state.md.open; togglePanel(el.dataset.p); if (opening && state.md.open) showPinnedTodo(); },
    filter: () => { S.filter = el.dataset.f; document.querySelectorAll('.tabs button').forEach(b => b.classList.toggle('on', b === el)); renderList(); },
    select: () => { setMv('chat'); selectRoom(el.dataset.k); },
    wpOpen: () => { closeWork(); setMv('chat'); selectRoom(el.dataset.k); },
    notifOn: () => notifOn(),
    openNotif: () => { closeNotif(el.dataset.id); setMv('chat'); selectRoom(el.dataset.k); },
    mback: () => mvBack('list'), mchat: () => mvBack('chat'), mdocs: () => setMv('md'), mtab: () => setMv(el.dataset.v),
    closeNotif: () => closeNotif(el.dataset.id),
    reply: () => startReply(el.dataset.id),
    notice: () => setNotice(el.dataset.id), noticeClear: () => setNotice(null), noticeFold: () => foldNotice(true), noticeUnfold: () => foldNotice(false),
    cancelReply: () => { S.replyTo = null; renderReply(); saveDraft(); },
    jump: () => jump(el.dataset.id),
    dpage: () => dgPage(el.dataset.g, +el.dataset.d),
    dgo: () => dgGo(el.dataset.g, el.dataset.id),
    dbulk: () => dgBulk(el.dataset.g),
    cz: () => el.classList.toggle('rv'), // 가린 글자 누르면 원문 보기(시안 그대로)
    gotoPending: () => { const p = S.msgs.filter(m => m.type === 'DECISION' && m.status === 'PENDING')[0]; if (p) jump(p.id); },
    choose: () => resolve(el.dataset.id, 'APPROVED', el.dataset.c),
    toggleOpt: () => toggleOpt(el.dataset.id, el.dataset.c),
    submitMulti: () => { const sel = S.msel[el.dataset.id]; if (sel && sel.size) resolve(el.dataset.id, 'APPROVED', '', [...sel]); },
    approve: () => resolve(el.dataset.id, 'APPROVED'),
    reject: () => resolve(el.dataset.id, 'REJECTED'),
    openDoc: () => { setMv('md'); openDoc(el.dataset.path); },
    docTab: () => { S.docIdx = +el.dataset.i; renderDocs(); },
    docPin: () => toggleDocPin(el.dataset.path),
    copyMd: () => S.docText ? navigator.clipboard.writeText(S.docText).then(() => toast('문서 원문을 복사했습니다.'), () => toast('복사하지 못했습니다.')) : toast('복사할 문서가 없습니다.'),
    rmImg: () => { S.pending.splice(+el.dataset.i, 1); renderImgs(); saveDraft(); },
    rmFile: () => { S.files.splice(+el.dataset.i, 1); renderImgs(); saveDraft(); },
    openSearch, closeSearch: () => closeSearch(true), sPrev: () => stepHit(-1), sNext: () => stepHit(1),
    closeMdSearch, mPrev: () => mdStep(-1), mNext: () => mdStep(1),
    latestShot, send, mic: toggleMic,
    openSkills, closeSkills, pickSkill: () => pickSkill(el.dataset.n), slashPick: () => slashPick(el.dataset.n),
    closeSkillsBg: () => { if (e.target === el) closeSkills(); },
    toggleWork, closeWork,
    openArts, closeArts, openArt: () => openChrome(el.dataset.u), closeArtsBg: () => { if (e.target === el) closeArts(); },
    showAll: () => { S.showAll = true; renderChat(false); },
    zoom: () => { const z = document.createElement('div'); z.id = 'zoom'; z.innerHTML = `<img src="${esc(el.src)}" alt="">`; z.onclick = () => z.remove(); document.body.appendChild(z); },
    openAdd, closeAdd: () => $('addModal').classList.add('hidden'), confirmAdd,
    openLeave, closeLeave: () => $('leaveModal').classList.add('hidden'), confirmLeave,
    closeDone: () => $('doneModal').classList.add('hidden'), confirmDone: () => { $('doneModal').classList.add('hidden'); confirmLeave(); }, // 「예」= 채팅방 나가기와 같은 정리
    pin: () => togglePin(el.dataset.k),
    jiraMenu, jiraSet: () => jiraSet(el.dataset.to), jiraClose: () => { S.jira.open = false; setTimeout(() => renderChat(false)); },
    stopTyping: () => { S.stopId = el.dataset.id; $('stopModal').classList.remove('hidden'); },
    closeStop: () => $('stopModal').classList.add('hidden'), confirmStop,
    rewatch: async () => { try { await api('/api/master/rewatch', {}); toast(tmuxMode() ? `${S.cfg.master}에게 감시 켜기를 보냈습니다(꺼져 있었으면 새로 띄움).` : `${S.cfg.master} 터미널에 감시 켜기를 보냈습니다.`); }
      catch (e) { toast({already_on: '이미 켜져 있습니다.', too_soon: '1분 안에 이미 보냈습니다.', no_master_terminal: `${S.cfg.master} 터미널을 찾지 못했습니다.`}[e.message] || errText(e)); } },
    launch: async () => { try { await api(`/api/rooms/${enc(S.active)}/launch`, {}); toast(tmuxMode() ? '담당 에이전트를 띄우는 중입니다(10~20초).' : 'master 방에 에이전트 생성 요청을 올렸습니다.'); S.msgsSig = ''; loadMsgs(false); } catch (e) { toast({already_running: '이미 에이전트가 떠 있습니다.', already_launching: '이미 띄우는 중입니다. 1분쯤 기다려 주세요.'}[e.message] || errText(e)); } },
  })[a]?.();
});
window.addEventListener('keydown', e => { // 중단 확인 창: Enter=중단(capture라 입력창 Enter 전송보다 먼저)
  if (e.key === 'Enter' && !e.isComposing && !$('stopModal').classList.contains('hidden')) { e.preventDefault(); e.stopPropagation(); confirmStop(); }
}, true);
// 마지막으로 누른 곳이 MD 뷰어면(폰은 문서 탭) Cmd+F 는 대화 검색 대신 문서 검색을 여닫는다
let inMd = false;
document.addEventListener('pointerdown', e => { inMd = !!e.target.closest?.('#mdPanel'); }, true);
const mdFocused = () => isMob() ? document.body.dataset.mv === 'md' : inMd;
document.addEventListener('keydown', e => {
  if ((e.metaKey || e.ctrlKey) && !e.altKey && !e.shiftKey && (e.key === 'f' || e.key === 'F' || e.code === 'KeyF') && S.active) {
    e.preventDefault(); // 브라우저 기본 찾기 대신 방 안 대화 검색(또는 문서 검색)을 여닫는다
    if (mdFocused()) return S.mq.open ? closeMdSearch() : openMdSearch();
    return S.sq.open ? closeSearch(true) : openSearch();
  }
  if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight') && !e.metaKey && !e.ctrlKey && !e.altKey && !e.shiftKey && S.active) {
    const ae = document.activeElement;
    if (ae && (ae.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(ae.tagName))) return; // 입력창에 포커스가 있으면 글자 이동 그대로
    if (document.querySelector('.modal:not(.hidden)') || $('zoom')) return;
    const box = $('msgs').getBoundingClientRect();
    const vis = [...document.querySelectorAll('#msgs .dgm:not(.dg-hide)')].filter(el => { const r = el.getBoundingClientRect(); return r.bottom > box.top && r.top < box.bottom; });
    const el = vis.at(-1); if (!el) return; // 화면에 보이는 묶음 중 가장 아래 것
    e.preventDefault(); dgPage(el.dataset.g, e.key === 'ArrowLeft' ? -1 : 1);
    return;
  }
  if (e.key === 'Escape') {
    if ($('zoom')) return $('zoom').remove();
    if (!$('skillModal').classList.contains('hidden')) return closeSkills();
    if (!$('artModal').classList.contains('hidden')) return closeArts();
    if (!$('workPop').classList.contains('hidden')) return closeWork();
    if (S.jira.open) { S.jira.open = false; return renderChat(false); }
    if (!$('addModal').classList.contains('hidden')) return $('addModal').classList.add('hidden');
    if (!$('leaveModal').classList.contains('hidden')) return $('leaveModal').classList.add('hidden');
    if (!$('doneModal').classList.contains('hidden')) return $('doneModal').classList.add('hidden');
    if (!$('stopModal').classList.contains('hidden')) return $('stopModal').classList.add('hidden');
    if (S.mq.open && (mdFocused() || document.activeElement === $('mdSearch'))) return closeMdSearch();
    if (S.sq.open) return closeSearch(true);
    if (S.replyTo) { S.replyTo = null; renderReply(); saveDraft(); }
  }
});
let draftTimer;
$('chatInput').addEventListener('input', () => { clearTimeout(draftTimer); const k = S.active; draftTimer = setTimeout(() => { if (S.active === k) saveDraft(k); }, 300); });
let sqTimer;
$('msgSearch').addEventListener('input', e => {
  clearTimeout(sqTimer);
  sqTimer = setTimeout(() => { S.sq.q = e.target.value.trim(); findHits(false); if (S.sq.hits.length) showHit(); else renderChat(false); }, 150);
});
// Enter = 이전(위·더 오래된) 결과, Shift+Enter = 다음(아래) 결과
$('skillQ').addEventListener('input', renderSkills);
$('skillQ').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); const f = skFiltered()[0]; if (f) pickSkill(f.name); } });
$('artQ').addEventListener('input', renderArts);
$('artQ').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); const f = artFiltered()[0]; if (f) openChrome(f.url); } });
let mqTimer;
$('mdSearch').addEventListener('input', e => {
  clearTimeout(mqTimer);
  mqTimer = setTimeout(() => { S.mq.q = e.target.value.trim(); S.mq.idx = 0; mdFind(true); }, 150);
});
$('mdSearch').addEventListener('keydown', e => {
  if (e.key !== 'Enter' || e.isComposing) return;
  e.preventDefault();
  if (e.target.value.trim() !== S.mq.q) { clearTimeout(mqTimer); S.mq.q = e.target.value.trim(); S.mq.idx = 0; return mdFind(true); }
  mdStep(e.shiftKey ? -1 : 1);
});
$('msgSearch').addEventListener('keydown', e => {
  if (e.key !== 'Enter' || e.isComposing) return;
  e.preventDefault();
  if (e.target.value.trim() !== S.sq.q) { clearTimeout(sqTimer); S.sq.q = e.target.value.trim(); findHits(false); return S.sq.hits.length ? showHit() : renderChat(false); }
  stepHit(e.shiftKey ? 1 : -1);
});
$('chatInput').addEventListener('keydown', e => { if (slashKey(e)) return; if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } });
$('chatInput').addEventListener('input', slashCheck);
$('chatInput').addEventListener('click', slashCheck);
$('chatInput').addEventListener('blur', () => setTimeout(() => { if (document.activeElement !== $('chatInput')) slashClose(); }, 150));
$('slashPop').addEventListener('mousedown', e => e.preventDefault()); // 목록을 눌러도 입력창 포커스 유지
document.addEventListener('pointerdown', e => { if (SL.open && !e.target.closest?.('#slashPop, #chatInput')) slashClose(); }, true);
$('newTitle').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.isComposing) confirmAdd(); });
$('search').addEventListener('input', e => { S.q = e.target.value; renderList(); });
$('fileInput').addEventListener('change', e => { [...e.target.files].forEach(f => addFile(f)); e.target.value = ''; });
$('anyFileInput').addEventListener('change', e => { [...e.target.files].forEach(f => addAny(f)); e.target.value = ''; });
document.addEventListener('paste', e => {
  const files = [...(e.clipboardData?.items || [])].filter(i => i.kind === 'file').map(i => i.getAsFile()).filter(Boolean);
  if (!files.length) return;
  e.preventDefault();
  files.forEach(f => addAny(f, f.type.startsWith('image/') && !f.name ? '붙여넣은 이미지.png' : f.name));
  toast(files.every(f => f.type.startsWith('image/')) ? '클립보드 이미지가 첨부되었습니다.' : '클립보드 파일이 첨부되었습니다.');
});
// 채팅 창에 끌어다 놓기
const cp = $('chatPanel');
let dragN = 0;
cp.addEventListener('dragenter', e => { if (e.dataTransfer?.types.includes('Files')) { e.preventDefault(); dragN++; cp.classList.add('dropping'); } });
cp.addEventListener('dragover', e => { if (e.dataTransfer?.types.includes('Files')) e.preventDefault(); });
cp.addEventListener('dragleave', () => { if (--dragN <= 0) { dragN = 0; cp.classList.remove('dropping'); } });
cp.addEventListener('drop', e => {
  dragN = 0; cp.classList.remove('dropping');
  const fs = [...(e.dataTransfer?.files || [])];
  if (!fs.length) {
    if (e.dataTransfer?.types.includes('text/uri-list')) { e.preventDefault(); toast('끌어온 이미지를 파일로 받지 못했습니다. 저장 후 끌어다 놓거나 복사해서 Ctrl+V 해 주세요.'); }
    return;
  }
  e.preventDefault();
  if (!S.active) return toast('먼저 채팅방을 선택해 주세요.');
  fs.forEach(f => addAny(f));
});

// 폰(좁은 화면): 한 칸씩 보기. 칸을 옮길 때 history 에 쌓아 안드로이드 뒤로 버튼으로 돌아가게
const isMob = () => matchMedia('(max-width:768px)').matches;
function setMv(v) { if (!isMob() || document.body.dataset.mv === v) return; document.body.dataset.mv = v; history.pushState({mv: v}, ''); if (v === 'md') showPinnedTodo(); }
function mvBack(to) { if (history.state && history.state.mv) history.back(); else document.body.dataset.mv = to; }
window.addEventListener('popstate', e => { document.body.dataset.mv = (e.state && e.state.mv) || 'list'; });
if (/[?&]t=/.test(location.search)) history.replaceState(null, '', location.pathname); // 토큰은 쿠키로 받았으니 주소창·기록에서 지움

if (!isMob() && innerWidth < 1100) state.md.open = mdDefault = false; // 태블릿 폭: 처음엔 목록+채팅 두 칸(문서는 오른쪽 도크·문서 링크로 열림)
initResizers(); syncPanels(); renderChat(false); renderDocs(); renderNotifBtn(); pushSub();
{ const k = (location.hash.match(/^#room=(.+)$/) || [])[1]; if (k) { history.replaceState(null, '', location.pathname); setMv('chat'); selectRoom(decodeURIComponent(k)); } } // 알림을 눌러 새 창으로 열림
window.addEventListener('resize', syncPanels);
api('/api/config').then(c => { S.cfg = Object.assign(S.cfg, c); if (c.voice === false) $('micBtn').hidden = true; loadRooms(); if (S.room) renderChat(false); renderUpd(); }).catch(() => {}); // 설정(mode 등)보다 방이 먼저 열렸으면 머리줄 다시 그림
// 새 Release 가 있으면 방 목록 위에 한 줄(서버가 켜질 때·하루 한 번 확인). 한 시간마다 다시 물어봄
function renderUpd() { const u = S.cfg.update, el = $('updNote'); el.classList.toggle('hidden', !u); if (u) { el.textContent = `업데이트 있음 v${u} — ${(S.cfg.updateCmd || 'update.sh').split(/[\\/]/).pop()} 실행`; el.title = `터미널에서: ${S.cfg.updateCmd || 'update.sh'} (지금 v${S.cfg.version})`; } }
setInterval(() => api('/api/config').then(c => { S.cfg = Object.assign(S.cfg, c); renderUpd(); }).catch(() => {}), 3600e3);
loadRooms();
setInterval(() => { loadRooms(); loadMsgs(false); }, 3000);
setInterval(() => { if (S.active) loadDocs(); }, 10000);
setInterval(tickLive, 15000);
addEventListener('resize', () => { if (!$('workPop').classList.contains('hidden')) placeWork(); });
