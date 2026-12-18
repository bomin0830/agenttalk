/* AgentTalk 화면. 데이터는 로컬 서버(/api)에서만. 모든 글은 이스케이프한 뒤 태그를 붙이고, md 는 DOMPurify 로 정리한다. */
'use strict';
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icon = n => `<svg class="i"><use href="#i-${n}"/></svg>`;

// ---------- 화면 언어(한글 / English) ----------
// 문구표 EN: 화면 한글 문구 → 영어. {이름} 자리는 tr(문구, {이름: 값}) 로 채운다. 표에 없거나 한글 모드면 한글 그대로
const LKEY = 'agenttalk.lang';
const LANG = (() => { try { return localStorage.getItem(LKEY); } catch (e) { return null; } })() || (/^ko\b/i.test(navigator.language || '') ? 'ko' : 'en');
const ENG = LANG === 'en';
const EN = {
  // index.html
  '진행중인 Task 열기': 'Open active tasks', '진행중인 Task 창 다시 열기': 'Reopen the active tasks panel', '진행중인 Task': 'Active tasks',
  '새 결정·질문·완료·답장을 이 기기 알림으로 받기': 'Get alerts on this device for new decisions, questions, completions and replies', '알림 켜기': 'Notify',
  '추가': 'Add', '진행중인 Task 창 닫기': 'Close the active tasks panel', 'Task 키, 작업 제목, 에이전트 검색...': 'Search task key, title, agent...',
  '전체': 'All', '결정필요': 'Needs decision', '진행중': 'In progress', '결정필요 티켓 최상단 고정': 'Rooms needing a decision stay on top', '최신 메시지순': 'Newest first',
  '드래그하여 티켓 목록 넓이 조절': 'Drag to resize the task list', '이 방 대화 검색 (본문·인용·첨부 파일명)': 'Search this room (text, quotes, file names)',
  '이전 결과(위) · Enter': 'Previous result (up) · Enter', '다음 결과(아래) · Shift+Enter': 'Next result (down) · Shift+Enter', '검색 닫기 (ESC)': 'Close search (ESC)',
  '이전 결과(위) · Shift+Enter': 'Previous result (up) · Shift+Enter', '다음 결과(아래) · Enter': 'Next result (down) · Enter',
  '결정 필요': 'Decision needed', '바로가기': 'Go to it', '답장 취소 (ESC)': 'Cancel reply (ESC)',
  '이미지 파일 선택': 'Choose image files', '사진 첨부': 'Attach photo', '모든 종류의 파일 선택(20MB까지)': 'Choose any file (up to 20MB)', '파일 첨부': 'Attach file',
  '맥 스크린샷 폴더의 가장 최근 캡처 첨부': 'Attach the latest capture from the Mac screenshot folder', '최근 캡처 첨부': 'Attach latest capture',
  '스킬 골라 입력창 앞에 /스킬이름 넣기': 'Pick a skill to put /skill-name at the start of the input', '스킬': 'Skills',
  '에이전트에게 지시사항, 질문 답변을 입력하세요... (Enter 전송, Shift+Enter 줄바꿈)': 'Write instructions or answers for the agent... (Enter to send, Shift+Enter for a new line)',
  '전송': 'Send', '드래그하여 MD 뷰어 넓이 조절': 'Drag to resize the MD viewer', '채팅으로': 'To chat', '생성된 Markdown 산출물': 'Generated Markdown files',
  '문서 없음': 'No documents', '마크다운 원문 복사': 'Copy the Markdown source', '복사': 'Copy', 'MD 뷰어 창 닫기': 'Close the MD viewer', '이 문서에서 검색': 'Search this document',
  '채팅방 창 다시 열기': 'Reopen the chat panel', '채팅 열기': 'Open chat', 'MD 뷰어 창 다시 열기': 'Reopen the MD viewer', 'MD뷰어 열기': 'Open MD viewer',
  'Task 목록': 'Tasks', '채팅방': 'Chat', '문서': 'Docs',
  '새 Task 추가 및 에이전트 방 개설': 'Add a task and open an agent room', '등록 즉시 전용 티켓 에이전트 방과 task-plan.md가 생성됩니다.': 'A dedicated ticket agent room and task-plan.md are created right away.',
  'Task / 티켓 키': 'Task / ticket key', '예: PROJ-123': 'e.g. PROJ-123', '비우면 방을 만들지 않고 master 방에서 먼저 논의합니다.': 'If empty, no room is created; it is discussed in the master room first.',
  '작업 제목': 'Task title', '예: 로그인 화면 문구 수정': 'e.g. Fix the login screen text', '다룰 레포(티켓 에이전트가 지시할 곳)': 'Repos to work on (where the ticket agent sends work)',
  '취소': 'Cancel', 'Task 생성 및 입장': 'Create task and enter', '채팅방 나가기 및 에이전트 정리': 'Leave the room and clean up the agent',
  '채팅방을 나가면 아래가 정리됩니다:': 'Leaving the room cleans up the following:', '티켓 에이전트 터미널·세션': 'Ticket agent terminal and session:', '즉시 종료': 'stopped immediately',
  '에이전트 작업 공간(워크트리)': 'Agent workspace (worktree):', '삭제': 'deleted', '— 레포 작업 워크트리는 그대로': '— repo work worktrees stay',
  '대화 내역과': 'Chat history and', '산출물': 'files:', '보관함으로 이동': 'moved to the archive', '나가기 및 에이전트 종료': 'Leave and stop the agent',
  'Jira 완료 — 터미널까지 제거할까요?': 'Jira done — remove the terminal too?', '「예」를 누르면 「채팅방 나가기」와 같이 정리됩니다:': '"Yes" cleans up the same way as "Leave room":',
  '종료': 'stopped', ', 에이전트 워크트리': ', agent worktree', '「아니요」는 Jira 상태만 바꾸고 방·터미널은 그대로 둡니다.': '"No" only changes the Jira status and keeps the room and terminal.',
  '아니요': 'No', '예, 터미널까지 제거': 'Yes, remove the terminal too', '이 작업을 중단할까요?': 'Stop this task?', '작성 중인 답변 작업을 멈춥니다.': 'Stops the reply being written.',
  '중단': 'Stop', '스킬 선택': 'Choose a skill', '닫기 (ESC)': 'Close (ESC)', '스킬 이름·설명 검색': 'Search skill name or description',
  '고르면 입력창 맨 앞에 /스킬이름 이 들어갑니다. 보내기는 직접 하세요.': 'Picking one puts /skill-name at the start of the input. Send it yourself.',
  '화면 언어 바꾸기 (English)': 'Change screen language (한국어)',
  // app.js
  '첨부 {n}개': '{n} attachments', '@{who}에게 답장': 'Reply to @{who}', '{who}에게 답장': 'Reply to {who}', '나': 'me', '실패: ': 'Failed: ',
  'tmux가 필요합니다: 터미널에서 brew install tmux 를 실행한 뒤 다시 눌러 주세요.': 'tmux is required: run brew install tmux in a terminal, then try again.',
  '[결정요청] {t}': '[Decision] {t}', '[임시]': '[Draft]', '{who} 입력중…': '{who} is typing…', '에이전트 있음': 'Agent on', '에이전트 없음': 'No agent',
  '[고정]': '[Pinned]', '고정': 'Pin', '고정 해제': 'Unpin', '고정 방으로 고정': 'Pin to pinned rooms', '에이전트 대기': 'Waiting for agent', '고정 방': 'Pinned rooms',
  '조건에 맞는 Task 채팅방이 없습니다.': 'No task rooms match.',
  '총괄 비서({m}) — 여기에 쓰면 {m}가 답하고, 필요하면 담당 에이전트를 만들어 줍니다': 'Lead assistant ({m}) — write here and {m} answers, creating a dedicated agent if needed',
  '에이전트 멈춤 — [다시 띄우기]를 눌러 주세요': 'Agent stopped — press [Restart]', '티켓 에이전트 감시 중': 'Ticket agent watching',
  '티켓 에이전트 실행됨(감시 대기)': 'Ticket agent running (waiting to watch)', '나가는 중…': 'Leaving…', '담당 에이전트를 띄우는 중…': 'Starting the agent…',
  '에이전트 생성 대기({m}가 규칙 확인 뒤 띄움)': 'Waiting for an agent ({m} starts it after checking the rules)',
  '기록 없음': 'no record', '마지막 확인 {n}분 전': 'last check {n} min ago', '● {m} 감시: 꺼짐 — {list}': '● {m} watch: off — {list}', '● {m} 감시: 켜짐 ({a})': '● {m} watch: on ({a})',
  '감시 켜기': 'Turn on watch', '사용자 글 감시': 'User message watch', '보고 로그 감시': 'Report log watch',
  '선택된 Task 채팅방이 없습니다.': 'No task room selected.', '좌측 목록에서 진행중인 Task를 선택하거나 [+ 추가]를 눌러주세요.': 'Pick an active task on the left or press [+ Add].',
  '목록으로': 'To list', ' · 참여: ': ' · Members: ', ' · 레포: ': ' · Repos: ', '문서 보기': 'View docs', '이 방 대화 검색': 'Search this room', '검색': 'Search',
  '왼쪽 목록 「고정 방」에 고정하거나 해제': 'Pin to or unpin from "Pinned rooms" on the left',
  '에이전트 창이 꺼져 있습니다. 같은 폴더에서 다시 띄웁니다': 'The agent window is off. Restart it in the same folder', '멈춤 — 다시 띄우기': 'Stopped — Restart',
  '이 방 전용 담당 에이전트를 바로 띄웁니다': 'Start a dedicated agent for this room now', '에이전트 만들기': 'Create agent',
  'master 방에 생성 요청을 올립니다({m}가 규칙 확인 뒤 띄움)': 'Post a request in the master room ({m} starts it after checking the rules)', '에이전트 생성 요청': 'Request agent',
  '채팅방 나가기 및 에이전트 세션 정리': 'Leave the room and clean up the agent session', '채팅방 나가기': 'Leave room', '채팅방 창 닫기': 'Close the chat panel',
  '({n}건) ': '({n}) ', '이전 메시지 {n}개 더 보기': 'Show {n} earlier messages',
  '상태 불러오는 중…': 'Loading status…', '상태를 불러오지 못했습니다': 'Could not load status', 'Jira 토큰 필요 — 상태 바꾸기 불가': 'Jira token needed — cannot change status',
  '지금 상태: ': 'Current status: ', 'Jira로 가기': 'Open in Jira', 'Jira로 가기·상태 바꾸기': 'Open in Jira / change status',
  'Jira 토큰 필요 — ~/.config/agenttalk/jira.env 에 토큰을 넣어 주세요.': 'Jira token needed — put a token in ~/.config/agenttalk/jira.env.',
  '[{k}] (시험) {s} 로 바꿀 수 있습니다 — 실제로 바꾸지 않음': '[{k}] (test) Can change to {s} — not actually changed', '[{k}] Jira 상태를 {s}(으)로 바꿨습니다.': '[{k}] Changed Jira status to {s}.',
  '[{k}] 지금 상태에서 {s}(으)로 바꿀 수 없습니다.': '[{k}] Cannot change to {s} from the current status.', 'Jira 상태 바꾸기 실패: ': 'Jira status change failed: ',
  ' · MD 뷰어에서 열기': ' · open in MD viewer', '문서 칸에서 열기': 'Open in the docs panel', ' · 누르면 웹뷰': ' · click for web view', ' · 누르면 MD 뷰어': ' · click for MD viewer',
  '새 탭에서 열기': 'Open in a new tab', '열기': 'Open', '내려받기': 'Download', '첨부 이미지': 'Attached image', '클릭하여 원본 메시지로 이동': 'Click to go to the original message',
  '보고': 'Report', '질문': 'Question', '결정 요청': 'Decision request', '중단됨': 'Stopped', '이 메시지에 답장하기': 'Reply to this message', '답장': 'Reply',
  '할 것': 'To do', '확인 요청': 'Check request', '완료': 'Done', '답장 입력중': 'typing a reply', '답변을 작성하고 있습니다…': 'Writing a reply…', '이 답변 작업 중단': 'Stop this reply',
  ' · 답함 {n}': ' · answered {n}', '이전 결정 (←)': 'Previous decision (←)', '이전 결정': 'Previous decision', '다음 결정 (→)': 'Next decision (→)', '다음 결정': 'Next decision',
  ' (답함)': ' (answered)', '{n}장 권장안으로 선택 — 한 번 더 누르면 확정': 'Pick recommended for {n} — click again to confirm', '권장안으로 나머지 모두 선택': 'Pick recommended for all the rest',
  '다음 안건 →': 'Next item →', '[{k}] 권장안으로 {n}장 결정 완료': '[{k}] Decided {n} with the recommended option', ' · 실패 {n}장': ' · {n} failed', ' — 권장안 없는 {n}장은 남겨 둠': ' — left {n} without a recommendation',
  '승인됨': 'Approved', '반려됨': 'Rejected', '삭제됨': 'Deleted', '닫힘': 'Closed', '권장': 'Recommended', '메모(선택) — 반려 사유 등': 'Note (optional) — e.g. reason for rejection',
  '제출': 'Submit', '승인': 'Approve', '고칠 곳 있음': 'Needs changes', '반려': 'Reject', '확인 요청 · 대기': 'Check request · waiting', '결정 요청 · 대기': 'Decision request · waiting',
  ' · 여러 개 선택 가능': ' · multiple choice', '메모: ': 'Note: ', '[{k}] 결정 완료': '[{k}] Decided', '[{k}] 반려를 보냈습니다': '[{k}] Rejection sent',
  ' — 남은 결정 {n}건': ' — {n} decisions left', ' — 목록 상단 고정이 해제되었습니다.': ' — no longer pinned to the top of the list.', '이미 처리된 결정입니다.': 'This decision was already handled.',
  '처리 실패: ': 'Action failed: ', '원본 메시지를 찾을 수 없습니다.': 'Could not find the original message.', '📷 첨부 이미지': '📷 Attached image',
  '사진 {n}장': '{n} photos', '파일 {n}개': '{n} files', '이 사진 빼기': 'Remove this photo', '이 파일 빼기': 'Remove this file', ' · 전송 시 에이전트에게 함께 전달됩니다.': ' · sent to the agent with your message.',
  '20MB가 넘어 첨부할 수 없습니다: {name} ({size})': 'Over 20MB, cannot attach: {name} ({size})', '파일은 한 번에 6개까지입니다.': 'Up to 6 files at a time.',
  'png·jpg·gif·webp 사진만 첨부할 수 있습니다.': 'Only png, jpg, gif or webp photos can be attached.', '사진 한 장은 10MB까지입니다.': 'Each photo can be up to 10MB.', '사진은 한 번에 6장까지입니다.': 'Up to 6 photos at a time.',
  '바탕화면에 스크린샷이 없습니다.': 'No screenshot on the desktop.', '최근 캡처': 'Latest capture', '최근 캡처를 첨부했습니다.': 'Attached the latest capture.', '캡처를 가져오지 못했습니다.': 'Could not get the capture.',
  '전송 실패: ': 'Send failed: ', '20MB가 넘는 파일이 있습니다.': 'A file is over 20MB.', '파일을 읽지 못했습니다.': 'Could not read a file.', '첨부 전체 크기가 너무 큽니다.': 'Attachments are too large in total.',
  '「/todo 내용」처럼 내용을 함께 적어 주세요.': 'Write the content too, like "/todo something".', '오늘 TODO({d})에 추가했습니다.': "Added to today's TODO ({d}).", 'TODO 추가 실패: ': 'Adding TODO failed: ',
  '이 Task에서 생성된 .md 파일이 아직 없습니다.': 'No .md files from this task yet.', ' · 고정': ' · pinned', '맨 왼쪽에 고정': 'Pin to the far left', ' · {t} 수정': ' · modified {t}',
  '오늘 TODO가 아직 없습니다.<br>입력창에 <b>/todo 내용</b>을 보내면 여기에 추가됩니다.': 'No TODO for today yet.<br>Send <b>/todo something</b> in the input to add one here.',
  '문서를 열 수 없습니다: {p}': 'Cannot open the document: {p}', '문서가 바뀌어 다시 불러옵니다.': 'The document changed; reloading.', '체크 저장 실패: ': 'Saving the checkbox failed: ',
  '새 일 추가': 'Add a task', '일 이름을 적으면 방이 열리고 담당 에이전트가 바로 일을 시작합니다.': 'Write a task name; a room opens and its agent starts right away.',
  '일 이름': 'Task name', '예: 가족 여행 일정 짜기': 'e.g. Plan a family trip', ' 만들고 들어가기': ' Create and enter', ' Task 생성 및 입장': ' Create task and enter',
  '일 이름을 입력해 주세요.': 'Enter a task name.', '작업 제목을 입력해 주세요.': 'Enter a task title.', '티켓 키 형식이 아닙니다(예: PROJ-123).': 'Not a ticket key (e.g. PROJ-123).',
  '티켓이 없어 master 방에서 먼저 논의합니다.': 'No ticket, so it is discussed in the master room first.', '[{k}] 이미 있는 방으로 이동했습니다.': '[{k}] Moved to the existing room.',
  '[{k}] 방을 열고 담당 에이전트를 띄우는 중입니다(10~20초).': '[{k}] Room opened; starting its agent (10-20 s).', '[{k}] 방을 열었습니다. 에이전트 생성 요청을 master 방에 올렸습니다.': '[{k}] Room opened. Posted an agent request in the master room.',
  '추가 실패: ': 'Add failed: ', '에이전트 작업 폴더는 <b>남겨 둠</b> — 만든 파일은 그대로': 'Agent work folder is <b>kept</b> — the files it made stay',
  '[{k}] 에이전트 종료와 보관을 진행합니다.': '[{k}] Stopping the agent and archiving.', '나가기 실패: ': 'Leave failed: ', '최소 1개의 작업 창은 열려 있어야 합니다.': 'At least one panel must stay open.',
  '「{t}」을 고정 방에 고정했습니다.': 'Pinned "{t}" to pinned rooms.', '「{t}」 고정을 해제했습니다.': 'Unpinned "{t}".', '에이전트': 'Agent', '새 글': 'New message',
  '🔴 결정 필요': '🔴 Decision needed', '❓ 질문': '❓ Question', '✅ 완료': '✅ Done', '💬 답장': '💬 Reply', '이 채팅방으로 이동': 'Go to this room', '지금': 'now', '알림 닫기': 'Close notification',
  '불러오는 중…': 'Loading…', '최근 · ': 'Recent · ', '프로젝트': 'Project', '사용자': 'User', '오늘 TODO에 추가 — /todo 내용': "Add to today's TODO — /todo something",
  '맞는 스킬이 없습니다.': 'No matching skills.', '목록을 못 불러왔습니다: {e}': 'Could not load the list: {e}', '목록을 못 불러왔습니다.': 'Could not load the list.', '맞는 스킬 없음': 'No matching skills',
  '중단했습니다.': 'Stopped.', '문서 원문을 복사했습니다.': 'Copied the document source.', '복사하지 못했습니다.': 'Could not copy.', '복사할 문서가 없습니다.': 'No document to copy.',
  '{m}에게 감시 켜기를 보냈습니다(꺼져 있었으면 새로 띄움).': 'Sent "turn on watch" to {m} (started anew if it was off).', '{m} 터미널에 감시 켜기를 보냈습니다.': 'Sent "turn on watch" to the {m} terminal.',
  '이미 켜져 있습니다.': 'Already on.', '1분 안에 이미 보냈습니다.': 'Already sent within the last minute.', '{m} 터미널을 찾지 못했습니다.': 'Could not find the {m} terminal.',
  '담당 에이전트를 띄우는 중입니다(10~20초).': 'Starting the agent (10-20 s).', 'master 방에 에이전트 생성 요청을 올렸습니다.': 'Posted an agent request in the master room.',
  '이미 에이전트가 떠 있습니다.': 'The agent is already running.', '이미 띄우는 중입니다. 1분쯤 기다려 주세요.': 'Already starting. Please wait about a minute.',
  '붙여넣은 이미지.png': 'pasted-image.png', '클립보드 이미지가 첨부되었습니다.': 'Clipboard image attached.', '클립보드 파일이 첨부되었습니다.': 'Clipboard file attached.',
  '끌어온 이미지를 파일로 받지 못했습니다. 저장 후 끌어다 놓거나 복사해서 Ctrl+V 해 주세요.': 'Could not get the dragged image as a file. Save it and drag it in, or copy it and press Ctrl+V.',
  '먼저 채팅방을 선택해 주세요.': 'Select a chat room first.',
};
const hasEn = k => Object.hasOwn(EN, k); // 'toString'·'constructor' 같은 글이 Object 기본 속성에 걸리지 않게
const tr = (s, v) => (ENG && hasEn(s) ? EN[s] : s).replace(/\{(\w+)\}/g, (m, k) => v && k in v ? v[k] : m);
// 서버가 만든 글은 en(영어판)을 함께 가진다 → English 모드면 덮어 보여 준다. 사람·에이전트가 쓴 글은 그대로
const pvEn = s => ENG && s ? s.replace(/^\[결정요청\] /, '[Decision] ').replace(/^📷 사진$/, '📷 Photo') : s;
function loc(m) {
  if (!ENG || !m) return m;
  const x = Object.assign({}, m, m.en || {});
  if (m.resolution && m.resolution.en) x.resolution = Object.assign({}, m.resolution, m.resolution.en);
  if (m.quote) x.quote = Object.assign({}, m.quote, {text: pvEn(m.quote.textEn || m.quote.text)});
  return x;
}
const locRoom = r => !ENG || !r ? r : Object.assign({}, r, {title: r.titleEn || r.title, preview: pvEn(r.previewEn || r.preview),
  pending: (r.pending || []).map(p => Object.assign({}, p, {title: p.titleEn || p.title}))});
const docName = n => ENG ? n.replace(/^오늘 TODO /, 'Today TODO ').replace(/^지난 대화 /, 'Past chat ') : n;
const skSrc = s => ENG ? tr(s).replace(/^플러그인 /, 'Plugin ') : s;
// index.html 의 글자·title·placeholder·alt 를 문구표로 바꾼다(English 모드에서 처음 한 번)
function trDom(root) {
  document.documentElement.lang = ENG ? 'en' : 'ko';
  if (!ENG) return;
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let n; (n = w.nextNode());) { const k = n.nodeValue.trim(); if (k && hasEn(k)) n.nodeValue = n.nodeValue.replace(k, () => EN[k]); }
  root.querySelectorAll('[title],[placeholder],[alt]').forEach(el => ['title', 'placeholder', 'alt'].forEach(a => { const v = el.getAttribute(a); if (v && hasEn(v)) el.setAttribute(a, EN[v]); }));
}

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
  return t || (n ? tr('첨부 {n}개', {n}) : d.replyTo ? tr('@{who}에게 답장', {who: d.replyTo.who}) : '');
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
const errText = e => e.message === 'tmux_missing' ? tr(e.detail) : tr('실패: ') + e.message;

// ---------- 시각 ----------
function hm(ts) {
  if (!ts) return '';
  const d = new Date(ts), n = new Date();
  const same = d.toDateString() === n.toDateString();
  const t = d.toLocaleTimeString(ENG ? 'en-US' : 'ko-KR', {hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Seoul'});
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
  const prev = d ? esc(czMask(tr('[결정요청] {t}', {t: r.pending[r.pending.length - 1].title}))) : hasDraft(dr) ? `<span class="dr">${tr('[임시]')}</span> ${esc(czMask(draftPreview(dr)))}` : esc(typ ? tr('{who} 입력중…', {who: r.typing[0]}) : czMask(r.preview));
  const live = r.agentState === 'running' || r.fixed;
  return `<div class="room ${act ? 'active' : ''} ${d ? 'isdec' : ''}" data-act="select" data-k="${esc(r.key)}">
   <div class="wrap"><div class="av ${d ? 'dec' : ''} ${r.avatar ? 'hasimg' : ''}">${r.avatar ? avImg(r) : esc(avText(r))}${d ? `<span class="pulse" title="${tr('결정 필요')}"></span>` : `<span class="dot ${live ? 'live' : ''}" title="${tr(live ? '에이전트 있음' : '에이전트 없음')}"></span>`}</div>
   <div class="info"><div class="l1"><span class="row" style="min-width:0;gap:5px">${d ? `<span class="acc-t">${icon('pin')}</span>` : ''}<span class="k">${esc(r.fixed ? tr('[고정]') : `[${r.key}]`)}</span><h3>${esc(r.title)}</h3></span><span class="row" style="gap:2px;flex-shrink:0">${r.fixed ? '' : `<button class="pinb ${r.pinned ? 'on' : ''}" data-act="pin" data-k="${esc(r.key)}" title="${tr(r.pinned ? '고정 해제' : '고정 방으로 고정')}">${icon('pin')}</button>`}<span class="tm">${esc(hm(r.lastTs))}</span></span></div>
   <div class="l2"><span class="ag">${esc(r.agents.slice(0, 4).join(', ') || tr('에이전트 대기'))}</span><span class="st ${d ? 'dec' : ''}">${tr(d ? '결정필요' : '진행중')}</span></div>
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
  $('roomList').innerHTML = list.length ? (fixed.length ? `<div class="sec">${tr('고정 방')}</div>` + fixed.map(roomHtml).join('') + '<div class="sec">Task</div>' : '') + rest.map(roomHtml).join('')
    : `<div class="empty">${tr('조건에 맞는 Task 채팅방이 없습니다.')}</div>`;
}

async function loadRooms() {
  try {
    const j = await api('/api/rooms');
    S.rooms = j.rooms.map(locRoom);
    notifyNew(S.rooms);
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
    clearTimeout(draftTimer); saveDraft(S.active); closeSearch(false);
    S.extra = null; S.msgsSig = ''; S.showAll = false; S.docSig = ''; S.docIdx = 0;
    S.jira.open = false;
    CZ.seen = null; CZ.q = []; CZ.anim.clear();
    S.active = key; loadDraft(key);
    state.md.open = key in mdByRoom ? mdByRoom[key] : mdDefault; // MD 칸 열림·닫힘은 방마다 따로
    syncPanels();
  }
  if (!state.chat.open) { state.chat.open = true; syncPanels(); }
  renderList();
  await loadMsgs(true);
  loadDocs();
}
async function loadMsgs(scroll) {
  if (!S.active) return renderChat(false);
  let j;
  try { j = await api(`/api/rooms/${enc(S.active)}/messages`); } catch (e) { return; }
  const sig = JSON.stringify([j.messages.length, j.messages.at(-1)?.id, j.messages.filter(m => m.type === 'DECISION' && m.status !== 'PENDING').length, j.room.alive, j.room.sessionAlive, j.room.agent && j.room.agent.state, (j.room.watchers || []).map(w => w.on + w.last + w.ago), (j.typing || []).map(t => t.id)]);
  if (sig === S.msgsSig) return;
  const box = $('msgs');
  const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
  S.msgsSig = sig; S.room = locRoom(j.room); S.msgs = j.messages.map(loc); S.typing = j.typing || [];
  if (S.sq.open) findHits(true);
  renderChat(scroll || atBottom);
  const r = S.rooms.find(x => x.key === S.active);
  if (r && r.unread) { r.unread = 0; renderList(); }
  api(`/api/rooms/${enc(S.active)}/read`, {}).catch(() => {});
}
function agentLabel(room) {
  const a = room.agent || {};
  if (room.key === '_master' && tmuxMode()) return tr('총괄 비서({m}) — 여기에 쓰면 {m}가 답하고, 필요하면 담당 에이전트를 만들어 줍니다', {m: S.cfg.master});
  if (room.fixed) return tr('고정 방');
  if (stalled(room)) return tr('에이전트 멈춤 — [다시 띄우기]를 눌러 주세요');
  if (a.state === 'running') return tr(room.alive ? '티켓 에이전트 감시 중' : '티켓 에이전트 실행됨(감시 대기)');
  if (a.state === 'leaving') return tr('나가는 중…');
  if (a.state === 'requested') return tmuxMode() && a.launchingAt ? tr('담당 에이전트를 띄우는 중…') : tr('에이전트 생성 대기({m}가 규칙 확인 뒤 띄움)', {m: S.cfg.master});
  return tr('에이전트 없음');
}
// _master 방 위 master 감시 상태 한 줄. 둘 중 하나라도 꺼지면 꺼짐 + [감시 켜기]
function renderWatch(ws) {
  const el = $('mwatch');
  if (!ws) { el.className = 'hidden'; return; }
  const ago = w => w.ago == null ? tr('기록 없음') : tr('마지막 확인 {n}분 전', {n: w.ago});
  const off = ws.filter(w => !w.on);
  el.className = off.length ? 'off' : 'on';
  el.innerHTML = off.length
    ? `<p>${tr('● {m} 감시: 꺼짐 — {list}', {m: esc(S.cfg.master), list: off.map(w => `${esc(tr(w.label))}(${ago(w)})`).join(', ')})}</p><button data-act="rewatch">${tr('감시 켜기')}</button>`
    : `<p>${tr('● {m} 감시: 켜짐 ({a})', {m: esc(S.cfg.master), a: ago(ws.reduce((a, w) => (w.ago > a.ago ? w : a)))})}</p>`;
}
function renderChat(scroll) {
  const head = $('chatHeader'), box = $('msgs'), ban = $('banner');
  if (!S.active || !S.room) {
    head.innerHTML = `<span style="font-size:13px;font-weight:600;color:var(--muted)">${tr('선택된 Task 채팅방이 없습니다.')}</span>`;
    box.innerHTML = `<div class="empty" style="margin:auto">${tr('좌측 목록에서 진행중인 Task를 선택하거나 [+ 추가]를 눌러주세요.')}</div>`;
    ban.classList.add('hidden'); renderWatch(null); return;
  }
  const room = S.room, r = S.rooms.find(x => x.key === S.active) || {pending: [], agents: []};
  const pend = S.msgs.filter(m => m.type === 'DECISION' && m.status === 'PENDING');
  const agents = [...new Set(S.msgs.filter(m => m.role === 'agent').map(m => m.from))];
  head.innerHTML = `<div class="ch-l"><button class="ghost mob" data-act="mback" title="${tr('목록으로')}">←</button><div class="ch-av ${pend.length ? 'dec' : ''} ${r.avatar ? 'hasimg' : ''}">${r.avatar ? avImg(r) : esc(avText(Object.assign({}, r, {title: room.title, key: room.key, fixed: room.fixed})))}</div>
   <div class="ch-t"><h2>${room.fixed ? '' : `<span class="acc-t">[${esc(room.key)}]</span> `}${esc(room.title)}</h2><p>● ${esc(agentLabel(room))}${agents.length ? tr(' · 참여: ') + esc(agents.slice(-5).join(', ')) : ''}${room.repos && room.repos.length ? tr(' · 레포: ') + esc(room.repos.join(', ')) : ''}</p></div></div>
   <div class="ch-r"><button class="ghost mob" data-act="mdocs" title="${tr('문서 보기')}">${icon('file')}</button><button class="ghost ${S.sq.open ? 'on' : ''}" data-act="openSearch" title="${tr('이 방 대화 검색')}">${icon('search')}<span>${tr('검색')}</span></button>
   ${room.fixed ? '' : `<button class="ghost" data-act="pin" data-k="${esc(room.key)}" title="${tr('왼쪽 목록 「고정 방」에 고정하거나 해제')}">${icon('pin')}<span>${tr(r.pinned ? '고정 해제' : '고정')}</span></button>`}
   ${room.jira && S.cfg.jiraSite ? jiraHtml(room.jira) : ''}
   ${stalled(room) ? `<button class="ghost" data-act="launch" title="${tr('에이전트 창이 꺼져 있습니다. 같은 폴더에서 다시 띄웁니다')}">${icon('play')}<span>${tr('멈춤 — 다시 띄우기')}</span></button>` : ''}
   ${!room.fixed && room.source !== 'example' && !['running', 'leaving', 'requested'].includes((room.agent || {}).state) ? (tmuxMode()
     ? `<button class="ghost" data-act="launch" title="${tr('이 방 전용 담당 에이전트를 바로 띄웁니다')}">${icon('play')}<span>${tr('에이전트 만들기')}</span></button>`
     : `<button class="ghost" data-act="launch" title="${tr('master 방에 생성 요청을 올립니다({m}가 규칙 확인 뒤 띄움)', {m: esc(S.cfg.master)})}">${icon('play')}<span>${tr('에이전트 생성 요청')}</span></button>`) : ''}
   ${!room.fixed ? `<button class="ghost" data-act="openLeave" title="${tr('채팅방 나가기 및 에이전트 세션 정리')}">${icon('power')}<span>${tr('채팅방 나가기')}</span></button>` : ''}
   <button class="x" data-act="toggle" data-p="chat" title="${tr('채팅방 창 닫기')}">${icon('x')}</button></div>`;
  renderWatch(room.watchers);
  if (pend.length) {
    ban.classList.remove('hidden');
    $('bannerText').textContent = (pend.length > 1 ? tr('({n}건) ', {n: pend.length}) : '') + (pend[0].title || pend[0].text || '').slice(0, 140);
  } else ban.classList.add('hidden');
  const LIMIT = 300;
  const list = S.showAll ? S.msgs : S.msgs.slice(-LIMIT);
  const more = S.msgs.length - list.length;
  const dg = decGroups(), byId = Object.fromEntries(S.msgs.map(m => [m.id, m]));
  const ordered = list.map(m => byId[dg.slot[m.id]] || m); // 묶음 안은 올린 순서(파일 순서)로
  box.innerHTML = (more > 0 ? `<button class="more" data-act="showAll">${tr('이전 메시지 {n}개 더 보기', {n: more})}</button>` : '') + ordered.map(m => msgHtml(m, dg.of[m.id])).join('') + S.typing.map(typingHtml).join('');
  renderReply();
  czRender();
  markHits();
  if (scroll) {
    box.scrollTop = box.scrollHeight;
    box.querySelectorAll('img').forEach(im => im.complete || im.addEventListener('load', () => { box.scrollTop = box.scrollHeight; }, {once: true}));
  }
}

// ---------- 상단 Jira 드롭다운: Jira로 가기 · 상태 바꾸기(서버가 Jira REST transitions 호출) ----------
const JIRA_ITEMS = () => [['inprogress', 'In Progress'], ['done', 'Done'], ['pending', 'Pending']].filter(([v]) => S.cfg.jiraTargets[v]).map(([v, n]) => [v, n, S.cfg.jiraTargets[v]]); // [값, 이름, 목표 상태 id(config jira.transitions)]
function jiraHtml(key) {
  const J = S.jira.key === key ? S.jira : {open: false}, inf = J.info;
  const st = inf && inf.status;
  const head = !inf ? tr('상태 불러오는 중…') : inf.error ? tr('상태를 불러오지 못했습니다') : !inf.configured ? tr('Jira 토큰 필요 — 상태 바꾸기 불가') : tr('지금 상태: ') + st.name;
  const menu = J.open ? `<div class="jmenu">
    <div class="jm-h">${esc(head)}</div>
    ${S.cfg.jiraSite ? `<a class="jm-i" href="${esc(S.cfg.jiraSite)}/browse/${esc(key)}" target="_blank" rel="noopener" data-act="jiraClose">${icon('file')}${tr('Jira로 가기')}</a>` : ''}
    <div class="jm-sep"></div>
    ${JIRA_ITEMS().map(([v, n, id]) => { const cur = st && st.id === id;
      return `<button class="jm-i ${cur ? 'cur' : ''}" data-act="jiraSet" data-to="${v}" ${J.busy || cur ? 'disabled' : ''}>${cur ? icon('check') : '<i class="jm-sp"></i>'}${n}</button>`; }).join('')}
  </div>` : '';
  return `<div class="jwrap"><button class="ghost ${J.open ? 'on' : ''}" data-act="jiraMenu" title="${tr('Jira로 가기·상태 바꾸기')}">Jira${st ? ' · ' + esc(st.name) : ''} ▾</button>${menu}</div>`;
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
  if (S.jira.info && S.jira.info.configured === false) return toast(tr('Jira 토큰 필요 — ~/.config/agenttalk/jira.env 에 토큰을 넣어 주세요.'));
  S.jira.busy = true; renderChat(false);
  try {
    const j = await api(`/api/jira/${enc(key)}/transition`, {to});
    if (j.dryRun) toast(tr('[{k}] (시험) {s} 로 바꿀 수 있습니다 — 실제로 바꾸지 않음', {k: key, s: j.transition.name}));
    else { S.jira.info = Object.assign({}, S.jira.info, {status: j.status}); toast(tr('[{k}] Jira 상태를 {s}(으)로 바꿨습니다.', {k: key, s: j.status.name})); }
    if (to === 'done' && !j.dryRun && S.room && !S.room.fixed && S.active === key) { $('doneTitle').textContent = `[${key}] ${S.room.title}`; $('doneModal').classList.remove('hidden'); }
    S.jira.open = false;
  } catch (e) {
    toast(e.message === 'jira_token_missing' ? tr('Jira 토큰 필요 — ~/.config/agenttalk/jira.env 에 토큰을 넣어 주세요.')
      : e.message === 'no_transition' ? tr('[{k}] 지금 상태에서 {s}(으)로 바꿀 수 없습니다.', {k: key, s: name}) : tr('Jira 상태 바꾸기 실패: ') + e.message);
  }
  S.jira.busy = false; renderChat(false);
}

// ---------- 욕설 지우개: 말풍선에 보일 때만 가린다(저장 원문·watch 로 가는 글은 그대로) ----------
// 목록은 이 한 곳에서 관리한다(시안 목록 + 일반 단어 오탐 예외). 예외: 시발점·시발역, 수박씨 발라, 새끼손가락, 미친 듯이, 닥쳐오다, "전원이 꺼져 있다"
// 변형도 잡는다: 글자 반복(씨이이 X, 씨씨발 O)과 글자 사이에 끼운 ~ ! . 숫자·특수문자(개~~새끼, 씨1발). 공백을 끼운 것은 초성(ㅅ ㅂ)과 「개 새끼」만(아저씨 발, 고시 발표 같은 오탐 때문)
const CZ_SEP = '[~!.,_\\-*^@#$%&+=\'"`|/\\\\:;?ㆍ·0-9]*', CZ_SEPS = '[\\s~!.,_\\-*^@#$%&+=\'"`|/\\\\:;?ㆍ·0-9]*';
const czW = (w, sp) => [...w].map(c => c + '+').join(sp ? CZ_SEPS : CZ_SEP);
const CZ_RE = new RegExp([
  '(?<!수박)' + czW('씨발') + '(?!라)', czW('시발') + '(?![점역])', czW('ㅅㅂ', 1), czW('ㅆㅂ', 1), czW('개새끼', 1), czW('새끼') + '(?!손|발가락|줄)', czW('병신'), czW('ㅂㅅ', 1), czW('존나'), czW('ㅈㄴ', 1),
  czW('미친놈'), czW('미친') + '(?!\\s?듯)', czW('지랄'), czW('ㅈㄹ', 1), czW('닥쳐') + '(?![오와온올])', '(?<![가-힣])(?<![이가은는]\\s)' + czW('꺼져') + '(?![가-힣]|\\s*있)', czW('염병'), '좆+', czW('뻐큐'),
  // 12-15 보강. 예외: 5개년·몇 개년, 등신대, 씹다·씹어(먹는 뜻), 새 키우기, 호로록. 애미·애비는 욕으로 쓰인 꼴(니애미, 애미 없는 등)만
  czW('개놈', 1), '(?<![0-9일이삼사오육칠팔구십백몇여]\\s?)' + czW('개년', 1), czW('개자식', 1), czW('개소리', 1), czW('개같', 1), '썅+', czW('쌍놈'), czW('쌍년'),
  czW('새꺄'), czW('새키') + '(?![우워])', czW('색히'), '씹+(?![다어었는고을기히혀으겠지네])', '(?<![가-힣])(?<![이가은는]\\s)' + czW('꺼지라'), czW('등신') + '(?!대)',
  czW('호로') + CZ_SEP + '(?:새끼|자식|놈|년)', '(?<![가-힣])' + czW('니미'), czW('느금'), '(?:니|느그|너희?)\\s?(?:애미|애비)', '(?:애미|애비)\\s?(?:뒤진|없는|애비|애미)',
  // 12-17 보강: 씨발 모음 변형(씨~벌·씨빨·씨팔·쒸발·시벌·쉬팔 등). 예외: 벌써·벌레·벌금·벌점·벌칙, 시팔·시벌은 앞에 한글이 붙으면 제외(십시팔 등)
  '(?<!수박)[씨쒸]+' + CZ_SEP + '[벌빨팔뻘]+(?![써레금점칙])', '(?<![가-힣])[시쉬]+' + CZ_SEP + '[벌빨팔뻘]+(?![써레금점칙])',
  // 띄어 쓴 꼴(씨 발, 시 ~ 벌)은 앞뒤가 떨어진 한 단어일 때만(아저씨 발, 김 씨 발표, 이 씨~ 벌써, 3시 발 열차 제외). 「시 팔」은 신체 팔과 겹쳐 씨·쒸만
  '(?<![가-힣0-9])(?:[씨쒸]+' + CZ_SEPS + '[발벌빨팔뻘]+|[시쉬]+' + CZ_SEPS + '[발벌빨뻘]+)(?![가-힣])',
].join('|'), 'g');
const czMask = t => String(t ?? '').replace(CZ_RE, w => '●'.repeat(w.length)); // 목록 미리보기·알림 카드·브라우저 알림용(애니메이션 없이 ●●)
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
  return (m.docs || []).map(p => `<div class="doc" data-act="openDoc" data-path="${esc(p)}"><span class="di">${icon('file')}</span><span style="min-width:0"><b>${esc(p.split('/').pop())}</b><span>${esc(p)}${tr(' · MD 뷰어에서 열기')}</span></span></div>`).join('')
    + (m.link ? `<div class="doc"><span class="di">${icon('file')}</span><a class="lnk" href="${esc(m.link)}" target="_blank" rel="noopener" style="font-size:11px;word-break:break-all">${esc(m.link)}</a></div>` : '');
}
const fsize = n => n < 1024 ? n + 'B' : n < 1048576 ? (n / 1024).toFixed(1) + 'KB' : (n / 1048576).toFixed(1) + 'MB';
function filesHtml(m) {
  const dir = S.room && S.room.dir;
  return (m.files || []).map(f => {
    const url = `/att/${enc(S.active)}/files/${enc(f.path.slice(6))}`;
    const md = (/\.md$/i.test(f.name) || isHtml(f.name)) && dir;
    return `<div class="doc fcard" ${md ? `data-act="openDoc" data-path="${esc(dir + '/' + f.path)}" title="${tr('문서 칸에서 열기')}"` : ''}><span class="di">${icon('clip')}</span>
     <span style="min-width:0;flex:1"><b>${esc(f.name)}</b><span>${esc(fsize(f.size || 0))}${md ? tr(isHtml(f.name) ? ' · 누르면 웹뷰' : ' · 누르면 MD 뷰어') : ''}</span></span>
     <span class="fact">${md ? '' : `<a href="${url}" target="_blank" rel="noopener" title="${tr('새 탭에서 열기')}">${tr('열기')}</a>`}<a href="${url}?dl=1" download="${esc(f.name)}" title="${tr('내려받기')}">${icon('down')}</a></span></div>`;
  }).join('');
}
function imgsHtml(m) {
  const all = (m.images || []).map(p => imgSrc(m, p)).concat(m.imageUrls || []);
  return all.length ? `<div class="imgs">${all.map(s => `<img src="${esc(s)}" alt="${tr('첨부 이미지')}" data-act="zoom">`).join('')}</div>` : '';
}
function quoteHtml(m) {
  if (!m.quote) return '';
  const q = m.quote;
  return `<div class="quote" data-act="jump" data-id="${esc(q.id)}" title="${tr('클릭하여 원본 메시지로 이동')}">${q.image ? `<img src="${esc(imgSrc(m, q.image))}" alt="">` : ''}<div style="min-width:0"><div class="qn">${icon('reply')} ${tr('{who}에게 답장', {who: esc(q.role === 'user' ? tr('나') : q.from)})}</div><div class="qt">${esc(q.text)}</div></div></div>`;
}
const TYPE_LABEL = {REPORT: '보고', QUESTION: '질문', DECISION: '결정 요청', TEXT: ''};
function msgHtml(m, g) {
  const id = esc(m.id);
  if (m.kind === 'stop') return `<div class="sys stopped" id="msg-${id}" data-act="jump" data-id="${esc(m.stopRef || '')}" title="${tr('클릭하여 원본 메시지로 이동')}">${icon('x')} ${tr('중단됨')} · ${esc(hm(m.ts))}</div>`;
  if (m.role === 'system') return `<div class="sys" id="msg-${id}">${esc(m.text)}${docCards(m)}</div>`;
  const repBtn = `<button class="rep" data-act="reply" data-id="${id}" title="${tr('이 메시지에 답장하기')}">${icon('reply')}${tr('답장')}</button>`;
  const time = `<span class="time">${esc(hm(m.ts))}</span>`;
  if (m.role === 'user') {
    return `<div class="msg me" id="msg-${id}"><div class="col"><div class="tline">${'<div class="bubble b-user">' + quoteHtml(m) + richText(m.text) + imgsHtml(m) + filesHtml(m) + docCards(m) + '</div>'}<span style="display:flex;flex-direction:column;align-items:flex-end;gap:2px">${repBtn}${time}</span></div></div></div>`;
  }
  const lbl = tr(m.type === 'QUESTION' && m.badge === 'todo' ? '할 것' : m.type === 'DECISION' && m.badge === 'check' ? '확인 요청' : TYPE_LABEL[m.type] || '');
  const nm = `<div class="nm">${esc(m.from)}${lbl ? `<span class="typ ${m.type === 'QUESTION' ? 'q' : ''}">${lbl}</span>` : ''}${m.stage ? `<span class="stage">${esc(m.stage)}</span>` : ''}${m.done ? `<span class="stage">${tr('완료')}</span>` : ''}</div>`;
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
  const q = `<div class="quote" data-act="jump" data-id="${esc(t.id)}" title="${tr('클릭하여 원본 메시지로 이동')}">${t.image ? `<img src="${esc(imgSrc(t, t.image))}" alt="">` : ''}<div style="min-width:0"><div class="qn">${icon('reply')} ${tr('{who}에게 답장', {who: tr('나')})}</div><div class="qt">${esc(t.text)}</div></div></div>`;
  return `<div class="msg typing-msg" id="typing-${esc(t.id)}"><div class="who">${esc((t.agent || '?').replace(/^[A-Z][A-Z0-9]+-(?=\d)/, '').slice(0, 4))}</div><div class="col">
   <div class="nm">@${esc(t.agent)}<span class="tyl">${icon('reply')} ${tr('답장 입력중')}</span></div>
   <div class="tline"><div class="bubble b-agent b-typing">${q}<div class="tydots"><i></i><i></i><i></i><span>${tr('답변을 작성하고 있습니다…')}</span></div></div><button class="ty-stop" data-act="stopTyping" data-id="${esc(t.id)}" title="${tr('이 답변 작업 중단')}">${icon('x')}</button></div></div></div>`;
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
  return `<span class="dn-t">${i + 1} / ${n}${g.done ? tr(' · 답함 {n}', {n: g.done}) : ''}</span><span class="dnav"><button data-act="dpage" data-g="${k}" data-d="-1" title="${tr('이전 결정 (←)')}" aria-label="${tr('이전 결정')}">‹</button><button data-act="dpage" data-g="${k}" data-d="1" title="${tr('다음 결정 (→)')}" aria-label="${tr('다음 결정')}">›</button></span>`;
}
// 시안의 번호 탭: 답한 카드 = 번호+✓(연한 색), 지금 카드 = 번호. 제목(진한 색), 안 답한 카드 = 번호(회색)
function dgTabsHtml(g, id) {
  return `<div class="dtabs">${g.msgs.map((m, i) => {
    const cur = m.id === id, done = m.status !== 'PENDING';
    const t = cur ? `${i + 1}. ${esc((m.title || m.text || '').split('\n')[0])}` : `${i + 1}${done ? ` ${icon('check')}` : ''}`;
    return `<button class="dtab ${cur ? 'cur' : ''} ${done ? 'done' : ''}" data-act="dgo" data-g="${esc(g.key)}" data-id="${esc(m.id)}" title="${esc(m.title || '')}${done ? tr(' (답함)') : ''}">${t}${cur && done ? ` ${icon('check')}` : ''}</button>`;
  }).join('')}</div>`;
}
// 시안 아래 줄: 「권장안으로 나머지 모두 선택」(두 번 눌러 확정) · 「다음 안건 →」
function dgFootHtml(g) {
  const k = esc(g.key), n = g.bulk.length, arm = S.dbulk && S.dbulk.key === g.key;
  return `<div class="dfoot">${n ? `<button class="dbulk ${arm ? 'arm' : ''}" data-act="dbulk" data-g="${k}">${arm ? tr('{n}장 권장안으로 선택 — 한 번 더 누르면 확정', {n}) : tr('권장안으로 나머지 모두 선택')}</button>` : '<span></span>'}
    <button class="btn acc dnext" data-act="dpage" data-g="${k}" data-d="1">${tr('다음 안건 →')}</button></div>`;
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
  toast(tr('[{k}] 권장안으로 {n}장 결정 완료', {k: S.active, n: ok}) + (fail ? tr(' · 실패 {n}장', {n: fail}) : '') + (left.length ? tr(' — 권장안 없는 {n}장은 남겨 둠', {n: left.length}) : ''));
  S.msgsSig = ''; await loadMsgs(false); loadRooms();
}
function dgBulkLabel(key, n) {
  const arm = S.dbulk && S.dbulk.key === key;
  document.querySelectorAll(`#msgs .dgm[data-g="${CSS.escape(key)}"] .dbulk`).forEach(b => { b.classList.toggle('arm', !!arm); b.textContent = arm ? tr('{n}장 권장안으로 선택 — 한 번 더 누르면 확정', {n}) : tr('권장안으로 나머지 모두 선택'); });
}
function decisionHtml(m, g) {
  const pend = m.status === 'PENDING';
  const res = m.resolution || {};
  const resTxt = tr({APPROVED: '승인됨', REJECTED: '반려됨', DISMISSED: '삭제됨', CLOSED: '닫힘'}[m.status] || '');
  const opts = m.options || [];
  const multi = !!m.multi && opts.length > 0;
  const sel = S.msel[m.id] || new Set();
  const optHtml = opts.map(o => {
    const chosen = res.choices ? res.choices.includes(o.key) : res.choice && res.choice === o.key;
    const on = pend && multi && sel.has(o.key);
    const same = !o.label || o.label.trim() === String(o.key).trim();  // 라벨만 준 선택지: 한 번만 표시
    const act = !pend ? 'disabled' : multi ? `data-act="toggleOpt" data-id="${esc(m.id)}" data-c="${esc(o.key)}" aria-pressed="${on}"` : `data-act="choose" data-id="${esc(m.id)}" data-c="${esc(o.key)}"`;
    return `<button class="opt ${o.recommended ? 'rec' : ''} ${on ? 'on' : ''}" ${act} style="${chosen ? 'border-color:var(--accent);background:var(--accent-soft)' : ''}">
      ${multi && pend ? `<span class="cb">${on ? icon('check') : ''}</span>` : ''}${same ? (chosen ? `<span class="ok">${icon('check')}</span>` : '') : `<span class="ok">${chosen ? icon('check') : esc(o.key)}</span>`}<span class="ob">${same ? `<span class="okt">${esc(o.key)}</span>` : `<span>${esc(o.label)}</span>`}${o.recommended ? `<span class="rb">${tr('권장')}</span>` : ''}${o.why ? `<span class="why">${esc(o.why)}</span>` : ''}</span></button>`;
  }).join('');
  const actions = pend ? `<div class="dact"><input type="text" placeholder="${tr('메모(선택) — 반려 사유 등')}" data-note="${esc(m.id)}">
     ${multi ? `<button class="btn acc" data-act="submitMulti" data-id="${esc(m.id)}" ${sel.size ? '' : 'disabled'}>${icon('check')}${tr('제출')}</button>` : opts.length ? '' : `<button class="btn acc" data-act="approve" data-id="${esc(m.id)}">${icon('check')}${tr('승인')}</button>`}
     <button class="btn line" data-act="reject" data-id="${esc(m.id)}">${tr(m.badge === 'check' ? '고칠 곳 있음' : '반려')}</button></div>` : '';
  return `<div class="dcard ${pend ? '' : 'done'}">
    <div class="dh">${icon(pend ? 'alert' : 'check')} <span class="dh-t">${pend ? tr(m.badge === 'check' ? '확인 요청 · 대기' : '결정 요청 · 대기') + (multi ? tr(' · 여러 개 선택 가능') : '') : esc(resTxt) + (res.ts ? ' · ' + esc(hm(res.ts)) : '')}</span>${g ? dgNavHtml(g, m.id) : ''}</div>
    ${g ? dgTabsHtml(g, m.id) : ''}
    <div class="db">${quoteHtml(m)}${m.title ? `<h4>${esc(m.title)}</h4>` : ''}${m.text ? `<p>${richText(m.text)}</p>` : ''}${imgsHtml(m)}${filesHtml(m)}${docCards(m)}</div>
    ${opts.length ? `<div class="opts">${optHtml}</div>` : ''}${actions}
    ${!pend && res.note ? `<div class="dres">${tr('메모: ')}${esc(res.note)}</div>` : ''}${g ? dgFootHtml(g) : ''}</div>`;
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
    toast(tr(result === 'APPROVED' ? '[{k}] 결정 완료' : '[{k}] 반려를 보냈습니다', {k: S.active}) + (left ? tr(' — 남은 결정 {n}건', {n: left}) : tr(' — 목록 상단 고정이 해제되었습니다.')));
  } catch (e) { toast(e.message === 'already_resolved' ? tr('이미 처리된 결정입니다.') : tr('처리 실패: ') + e.message); }
  S.msgsSig = ''; await loadMsgs(false); loadRooms();
}

function jump(id) {
  const g = decGroups().of[id];
  if (g && S.dcur[g.key] !== id) { S.dcur[g.key] = id; renderChat(false); }
  let el = $('msg-' + id);
  if (!el && !S.showAll) { S.showAll = true; renderChat(false); el = $('msg-' + id); }
  if (!el) return toast(tr('원본 메시지를 찾을 수 없습니다.'));
  el.scrollIntoView({behavior: 'smooth', block: 'center'});
  el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash');
}

// ---------- 답장·첨부·전송 ----------
function startReply(id) {
  const m = S.msgs.find(x => x.id === id);
  if (!m) return;
  S.replyTo = {id, who: m.role === 'user' ? tr('나') : m.from, text: m.type === 'DECISION' ? tr('[결정요청] {t}', {t: m.title || m.text}) : (m.text || (m.images && m.images.length ? tr('📷 첨부 이미지') : '📎 ' + (m.files || []).map(f => f.name).join(', '))), image: (m.images || [])[0] ? imgSrc(m, m.images[0]) : null};
  renderReply(); saveDraft(); $('chatInput').focus();
}
function renderReply() {
  const b = $('replyBar');
  if (!S.replyTo) return b.classList.add('hidden');
  b.classList.remove('hidden');
  $('replyWho').textContent = tr('@{who}에게 답장', {who: S.replyTo.who});
  $('replyText').textContent = S.replyTo.text.slice(0, 200);
  const t = $('replyThumb');
  if (S.replyTo.image) { t.src = S.replyTo.image; t.classList.remove('hidden'); } else t.classList.add('hidden');
}
function renderImgs() {
  const b = $('imgBar');
  if (!S.pending.length && !S.files.length) return b.classList.add('hidden');
  b.classList.remove('hidden');
  const n = [S.pending.length ? tr('사진 {n}장', {n: S.pending.length}) : '', S.files.length ? tr('파일 {n}개', {n: S.files.length}) : ''].filter(Boolean).join(' · ');
  b.innerHTML = S.pending.map((p, i) => `<div class="thumb"><img src="${p.data}" alt="${esc(p.name)}" title="${esc(p.name)}"><button data-act="rmImg" data-i="${i}" title="${tr('이 사진 빼기')}">×</button></div>`).join('')
    + S.files.map((f, i) => `<div class="fchip" title="${esc(f.name)}">${icon('clip')}<span class="fn">${esc(f.name)}</span><span class="fs">${esc(fsize(f.size))}</span><button data-act="rmFile" data-i="${i}" title="${tr('이 파일 빼기')}">×</button></div>`).join('')
    + `<span class="hint">${n}${tr(' · 전송 시 에이전트에게 함께 전달됩니다.')}</span>`;
}
// 사진(png·jpg·gif·webp, 10MB 이하)은 사진으로, 나머지는 일반 파일로 첨부
function addAny(file, name) {
  if (/^image\/(png|jpeg|gif|webp)$/.test(file.type) && file.size <= 10 * 1024 * 1024) return addFile(file, name);
  name = name || file.name || 'file';
  if (file.size > 20 * 1024 * 1024) return toast(tr('20MB가 넘어 첨부할 수 없습니다: {name} ({size})', {name, size: fsize(file.size)}));
  if (S.files.length >= 6) return toast(tr('파일은 한 번에 6개까지입니다.'));
  const rd = new FileReader();
  rd.onload = () => { S.files.push({name, size: file.size, data: String(rd.result).split(',')[1] || ''}); renderImgs(); saveDraft(); };
  rd.readAsDataURL(file);
}
function addFile(file, name) {
  if (!/^image\/(png|jpeg|gif|webp)$/.test(file.type)) return toast(tr('png·jpg·gif·webp 사진만 첨부할 수 있습니다.'));
  if (file.size > 10 * 1024 * 1024) return toast(tr('사진 한 장은 10MB까지입니다.'));
  if (S.pending.length >= 6) return toast(tr('사진은 한 번에 6장까지입니다.'));
  const rd = new FileReader();
  rd.onload = () => { S.pending.push({name: name || file.name || 'image.png', data: rd.result}); renderImgs(); saveDraft(); };
  rd.readAsDataURL(file);
}
async function latestShot() {
  try {
    const r = await fetch('/api/capture/latest', {cache: 'no-store'});
    if (!r.ok) return toast(tr('바탕화면에 스크린샷이 없습니다.'));
    addFile(await r.blob(), tr('최근 캡처'));
    toast(tr('최근 캡처를 첨부했습니다.'));
  } catch (e) { toast(tr('캡처를 가져오지 못했습니다.')); }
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
  } catch (e) { const em = {file_too_big: '20MB가 넘는 파일이 있습니다.', bad_file: '파일을 읽지 못했습니다.', bad_size: '첨부 전체 크기가 너무 큽니다.', image_too_big: '사진 한 장은 10MB까지입니다.'}[e.message]; toast(tr('전송 실패: ') + (em ? tr(em) : e.message)); }
  sending = false;
}

async function addTodo(key, text) {
  if (!text) return toast(tr('「/todo 내용」처럼 내용을 함께 적어 주세요.'));
  sending = true;
  try {
    const r = await api('/api/todo', {text, room: key}); // 티켓 방이면 서버가 「[키] 」를 앞에 붙임
    if (S.active === key) { $('chatInput').value = ''; slashClose(); saveDraft(key); }
    toast(tr('오늘 TODO({d})에 추가했습니다.', {d: r.date}));
    loadDocs();
  } catch (e) { toast(tr('TODO 추가 실패: ') + e.message); }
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
    tabs.innerHTML = ''; $('mdMeta').textContent = tr('문서 없음'); S.docText = ''; S.docSig = ''; body.classList.remove('hview');
    body.innerHTML = `<div class="empty">${tr('이 Task에서 생성된 .md 파일이 아직 없습니다.')}</div>`; return;
  }
  const tab = (d, i) => `<button class="${i === S.docIdx ? 'on' : ''}${d.pin ? ' pin' : ''}${d.upin ? ' upin' : ''}" data-act="docTab" data-i="${i}" title="${esc(d.path)}${d.pin ? tr(' · 고정') : ''}">${d.pin ? icon('pin') : `<span class="dpin" data-act="docPin" data-path="${esc(d.path)}" title="${tr(d.upin ? '고정 해제' : '맨 왼쪽에 고정')}">${icon('pin')}</span>`}<span class="dn">${esc(docName(d.name))}</span></button>`;
  const np = S.docs.filter(d => d.pin || d.upin).length;
  tabs.innerHTML = (np ? `<div class="pins">${S.docs.slice(0, np).map(tab).join('')}</div>` : '') + S.docs.slice(np).map((d, i) => tab(d, i + np)).join('');
  const d = S.docs[S.docIdx];
  const sig = d.path + ':' + d.mtime + (d.missing ? ':none' : '');
  $('mdMeta').textContent = d.path + (d.mtime ? tr(' · {t} 수정', {t: hm(new Date(d.mtime * 1000).toISOString())}) : '');
  if (sig === S.docSig) return;
  S.docSig = sig;
  if (d.missing) { // 오늘 TODO 파일이 아직 없음
    S.docText = ''; body.classList.remove('hview');
    body.innerHTML = `<div class="empty">${tr('오늘 TODO가 아직 없습니다.<br>입력창에 <b>/todo 내용</b>을 보내면 여기에 추가됩니다.')}</div>`;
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
  }).catch(() => { body.innerHTML = `<div class="empty">${tr('문서를 열 수 없습니다: {p}', {p: esc(d.path)})}</div>`; });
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
        if (e.message === 'conflict') { toast(tr('문서가 바뀌어 다시 불러옵니다.')); S.docSig = ''; renderDocs(); }
        else toast(tr('체크 저장 실패: ') + e.message);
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
  m.querySelector('.mhead h3').textContent = tr(t ? '새 일 추가' : '새 Task 추가 및 에이전트 방 개설');
  m.querySelector('.mhead .sub').textContent = tr(t ? '일 이름을 적으면 방이 열리고 담당 에이전트가 바로 일을 시작합니다.' : '등록 즉시 전용 티켓 에이전트 방과 task-plan.md가 생성됩니다.');
  $('newTitle').previousElementSibling.innerHTML = tr(t ? '일 이름' : '작업 제목') + ' <span class="acc-t">*</span>';
  $('newTitle').placeholder = tr(t ? '예: 가족 여행 일정 짜기' : '예: 로그인 화면 문구 수정');
  $('newKey').closest('.fld').classList.toggle('hidden', t);
  $('newRepos').closest('.fld').classList.toggle('hidden', t);
  m.querySelector('[data-act=confirmAdd]').lastChild.textContent = tr(t ? ' 만들고 들어가기' : ' Task 생성 및 입장');
  m.classList.remove('hidden');
  setTimeout(() => $(t ? 'newTitle' : 'newKey').focus(), 50);
  if (!S.repos) { try { S.repos = (await api('/api/repos')).repos; } catch (e) { S.repos = []; } }
  $('newRepos').innerHTML = S.repos.map(r => `<label><input type="checkbox" value="${esc(r)}">${esc(r)}</label>`).join('');
}
async function confirmAdd() {
  const key = $('newKey').value.trim().toUpperCase(), title = $('newTitle').value.trim();
  if (!title) { toast(tr(tmuxMode() ? '일 이름을 입력해 주세요.' : '작업 제목을 입력해 주세요.')); return $('newTitle').focus(); }
  if (key && !/^[A-Z][A-Z0-9]+-\d+$/.test(key)) return toast(tr('티켓 키 형식이 아닙니다(예: PROJ-123).'));
  const repos = [...document.querySelectorAll('#newRepos input:checked')].map(e => e.value);
  try {
    const j = await api('/api/rooms', {key, title, repos});
    $('addModal').classList.add('hidden');
    await loadRooms();
    if (j.redirect) { await selectRoom(j.redirect); toast(tr('티켓이 없어 master 방에서 먼저 논의합니다.')); }
    else { await selectRoom(j.key); toast(tr(j.existed ? '[{k}] 이미 있는 방으로 이동했습니다.' : j.launched ? '[{k}] 방을 열고 담당 에이전트를 띄우는 중입니다(10~20초).' : '[{k}] 방을 열었습니다. 에이전트 생성 요청을 master 방에 올렸습니다.', {k: j.key})); }
  } catch (e) { toast(e.message === 'tmux_missing' ? tr(e.detail) : tr('추가 실패: ') + e.message); }
}
function openLeave() {
  if (!S.room || S.room.fixed) return;
  $('leaveTitle').textContent = `[${S.room.key}] ${S.room.title}`;
  if (tmuxMode()) $('leaveModal').querySelectorAll('.lv > div')[1].lastElementChild.innerHTML = tr('에이전트 작업 폴더는 <b>남겨 둠</b> — 만든 파일은 그대로');
  $('leaveModal').classList.remove('hidden');
}
async function confirmLeave() {
  const key = S.active;
  $('leaveModal').classList.add('hidden');
  try {
    await api(`/api/rooms/${enc(key)}/leave`, {});
    toast(tr('[{k}] 에이전트 종료와 보관을 진행합니다.', {k: key}));
  } catch (e) { toast(tr('나가기 실패: ') + e.message); }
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
  if (t.open && Object.values(state).filter(p => p.open).length <= 1) return toast(tr('최소 1개의 작업 창은 열려 있어야 합니다.'));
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
    toast(tr(r.pinned ? '「{t}」을 고정 방에 고정했습니다.' : '「{t}」 고정을 해제했습니다.', {t: r.title}));
  } catch (e) { toast(tr('실패: ') + e.message); }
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
    pushNotif({k: r.key, tag: r.fixed ? r.title : r.key, sender: r.lastFrom || tr('에이전트'), label: tr(dec ? '결정 요청' : (r.lastType === 'QUESTION' ? '질문' : '새 글')), msg: czMask(r.preview), dec});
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
async function notifOn() { try { await Notification.requestPermission(); } catch (e) { /* 막힌 브라우저 */ } renderNotifBtn(); }
async function sysNotify(r, prevId) {
  if (!canNotify() || Notification.permission !== 'granted') return;
  if (document.visibilityState === 'visible' && document.hasFocus() && S.active === r.key) return; // 지금 보고 있는 방
  let j; try { j = await api(`/api/rooms/${enc(r.key)}/messages`); } catch (e) { return; }
  const reg = await swReg;
  for (const m of j.messages.map(loc)) {
    if (m.id <= prevId || notified.has(m.id) || !notifWorthy(m)) continue;
    notified.add(m.id);
    const label = tr(m.type === 'DECISION' ? '🔴 결정 필요' : m.type === 'QUESTION' ? '❓ 질문' : m.done ? '✅ 완료' : '💬 답장');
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
  $('notifStack').innerHTML = notifs.map(n => `<div class="nb ${n.dec ? 'dec' : ''}" id="${n.id}" data-act="openNotif" data-id="${n.id}" data-k="${esc(n.k)}" title="${tr('이 채팅방으로 이동')}">
   <div class="nb-ic">${icon(n.dec ? 'alert' : 'chat')}</div>
   <div class="nb-b"><div class="nb-h"><span class="row" style="min-width:0;gap:6px"><span class="nb-k">[${esc(n.tag)}]</span><span class="nb-s">${esc(n.sender)}</span></span>
    <span class="row" style="gap:6px;flex-shrink:0"><span class="nb-t">${tr('지금')}</span><button class="nb-x" data-act="closeNotif" data-id="${n.id}" title="${tr('알림 닫기')}">${icon('x')}</button></span></div>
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
  if (!S.skills) { box.innerHTML = `<div class="empty">${tr('불러오는 중…')}</div>`; return; }
  const list = skFiltered(), rec = skRecent();
  box.innerHTML = list.length ? list.map((x, i) => `<button class="sk ${i === 0 ? 'on' : ''}" data-act="pickSkill" data-n="${esc(x.name)}" title="${esc(tr(x.desc))}"><b>/${esc(x.name)}</b><span class="src">${rec.includes(x.name) ? tr('최근 · ') : ''}${esc(skSrc(x.src))}</span><p>${esc(tr(x.desc))}</p></button>`).join('')
    : `<div class="empty">${tr('맞는 스킬이 없습니다.')}</div>`;
}
async function openSkills() {
  $('skillQ').value = ''; $('skillModal').classList.remove('hidden'); renderSkills();
  if (!matchMedia('(max-width:768px)').matches) $('skillQ').focus(); // 폰은 키보드가 목록을 가리지 않게 자동 포커스 안 함
  if (!S.skills) {
    try { S.skills = (await api('/api/skills')).skills || []; } catch (e) { S.skills = null; $('skillList').innerHTML = `<div class="empty">${tr('목록을 못 불러왔습니다: {e}', {e: esc(e.message)})}</div>`; return; }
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
  if (!S.skills) { box.innerHTML = `<div class="empty">${tr(SL.loading ? '불러오는 중…' : '목록을 못 불러왔습니다.')}</div>`; return; }
  const list = slashList(), rec = skRecent();
  if (SL.idx >= list.length) SL.idx = Math.max(0, list.length - 1);
  box.innerHTML = list.length ? list.map((x, i) => `<button class="sk ${i === SL.idx ? 'on' : ''}" data-act="slashPick" data-n="${esc(x.name)}" title="${esc(tr(x.desc))}"><b>/${esc(x.name)}</b><span class="src">${rec.includes(x.name) ? tr('최근 · ') : ''}${esc(skSrc(x.src))}</span><p>${esc(tr(x.desc))}</p></button>`).join('')
    : `<div class="empty">${tr('맞는 스킬 없음')}</div>`;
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

function toast(t) {
  const d = document.createElement('div'); d.className = 'toast'; d.textContent = t; $('toasts').appendChild(d);
  setTimeout(() => d.remove(), 2600);
}
// 「답변 작성 중」 X → 중단 확인 창(stopModal)의 「중단」
async function confirmStop() {
  $('stopModal').classList.add('hidden');
  try { await api(`/api/rooms/${enc(S.active)}/stop`, {id: S.stopId}); await loadMsgs(true); toast(tr('중단했습니다.')); } catch (e) { toast(tr('실패: ') + e.message); }
}
document.addEventListener('click', e => {
  if (S.jira.open && !e.target.closest('.jwrap')) { S.jira.open = false; renderChat(false); } // 바깥 누르면 Jira 메뉴 닫기
  const el = e.target.closest('[data-act]'); if (!el) return;
  const a = el.dataset.act;
  if (el.tagName === 'A' && a === 'openDoc') e.preventDefault();
  ({
    toggle: () => { const opening = el.dataset.p === 'md' && !state.md.open; togglePanel(el.dataset.p); if (opening && state.md.open) showPinnedTodo(); },
    filter: () => { S.filter = el.dataset.f; document.querySelectorAll('.tabs button').forEach(b => b.classList.toggle('on', b === el)); renderList(); },
    select: () => { setMv('chat'); selectRoom(el.dataset.k); },
    notifOn: () => notifOn(),
    openNotif: () => { closeNotif(el.dataset.id); setMv('chat'); selectRoom(el.dataset.k); },
    mback: () => mvBack('list'), mchat: () => mvBack('chat'), mdocs: () => setMv('md'), mtab: () => setMv(el.dataset.v),
    closeNotif: () => closeNotif(el.dataset.id),
    reply: () => startReply(el.dataset.id),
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
    copyMd: () => S.docText ? navigator.clipboard.writeText(S.docText).then(() => toast(tr('문서 원문을 복사했습니다.')), () => toast(tr('복사하지 못했습니다.'))) : toast(tr('복사할 문서가 없습니다.')),
    lang: () => { saveDraft(); try { localStorage.setItem(LKEY, ENG ? 'ko' : 'en'); } catch (e) { /* 무시 */ } location.reload(); },
    rmImg: () => { S.pending.splice(+el.dataset.i, 1); renderImgs(); saveDraft(); },
    rmFile: () => { S.files.splice(+el.dataset.i, 1); renderImgs(); saveDraft(); },
    openSearch, closeSearch: () => closeSearch(true), sPrev: () => stepHit(-1), sNext: () => stepHit(1),
    closeMdSearch, mPrev: () => mdStep(-1), mNext: () => mdStep(1),
    latestShot, send,
    openSkills, closeSkills, pickSkill: () => pickSkill(el.dataset.n), slashPick: () => slashPick(el.dataset.n),
    closeSkillsBg: () => { if (e.target === el) closeSkills(); },
    showAll: () => { S.showAll = true; renderChat(false); },
    zoom: () => { const z = document.createElement('div'); z.id = 'zoom'; z.innerHTML = `<img src="${esc(el.src)}" alt="">`; z.onclick = () => z.remove(); document.body.appendChild(z); },
    openAdd, closeAdd: () => $('addModal').classList.add('hidden'), confirmAdd,
    openLeave, closeLeave: () => $('leaveModal').classList.add('hidden'), confirmLeave,
    closeDone: () => $('doneModal').classList.add('hidden'), confirmDone: () => { $('doneModal').classList.add('hidden'); confirmLeave(); }, // 「예」= 채팅방 나가기와 같은 정리
    pin: () => togglePin(el.dataset.k),
    jiraMenu, jiraSet: () => jiraSet(el.dataset.to), jiraClose: () => { S.jira.open = false; setTimeout(() => renderChat(false)); },
    stopTyping: () => { S.stopId = el.dataset.id; $('stopModal').classList.remove('hidden'); },
    closeStop: () => $('stopModal').classList.add('hidden'), confirmStop,
    rewatch: async () => { try { await api('/api/master/rewatch', {}); toast(tr(tmuxMode() ? '{m}에게 감시 켜기를 보냈습니다(꺼져 있었으면 새로 띄움).' : '{m} 터미널에 감시 켜기를 보냈습니다.', {m: S.cfg.master})); }
      catch (e) { const em = {already_on: '이미 켜져 있습니다.', too_soon: '1분 안에 이미 보냈습니다.', no_master_terminal: '{m} 터미널을 찾지 못했습니다.'}[e.message]; toast(em ? tr(em, {m: S.cfg.master}) : errText(e)); } },
    launch: async () => { try { await api(`/api/rooms/${enc(S.active)}/launch`, {}); toast(tr(tmuxMode() ? '담당 에이전트를 띄우는 중입니다(10~20초).' : 'master 방에 에이전트 생성 요청을 올렸습니다.')); S.msgsSig = ''; loadMsgs(false); } catch (e) { const em = {already_running: '이미 에이전트가 떠 있습니다.', already_launching: '이미 띄우는 중입니다. 1분쯤 기다려 주세요.'}[e.message]; toast(em ? tr(em) : errText(e)); } },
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
  files.forEach(f => addAny(f, f.type.startsWith('image/') && !f.name ? tr('붙여넣은 이미지.png') : f.name));
  toast(tr(files.every(f => f.type.startsWith('image/')) ? '클립보드 이미지가 첨부되었습니다.' : '클립보드 파일이 첨부되었습니다.'));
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
    if (e.dataTransfer?.types.includes('text/uri-list')) { e.preventDefault(); toast(tr('끌어온 이미지를 파일로 받지 못했습니다. 저장 후 끌어다 놓거나 복사해서 Ctrl+V 해 주세요.')); }
    return;
  }
  e.preventDefault();
  if (!S.active) return toast(tr('먼저 채팅방을 선택해 주세요.'));
  fs.forEach(f => addAny(f));
});

// 폰(좁은 화면): 한 칸씩 보기. 칸을 옮길 때 history 에 쌓아 안드로이드 뒤로 버튼으로 돌아가게
const isMob = () => matchMedia('(max-width:768px)').matches;
function setMv(v) { if (!isMob() || document.body.dataset.mv === v) return; document.body.dataset.mv = v; history.pushState({mv: v}, ''); if (v === 'md') showPinnedTodo(); }
function mvBack(to) { if (history.state && history.state.mv) history.back(); else document.body.dataset.mv = to; }
window.addEventListener('popstate', e => { document.body.dataset.mv = (e.state && e.state.mv) || 'list'; });
if (/[?&]t=/.test(location.search)) history.replaceState(null, '', location.pathname); // 토큰은 쿠키로 받았으니 주소창·기록에서 지움

if (!isMob() && innerWidth < 1100) state.md.open = mdDefault = false; // 태블릿 폭: 처음엔 목록+채팅 두 칸(문서는 오른쪽 도크·문서 링크로 열림)
trDom(document.body); $('langBtn').textContent = ENG ? 'KO' : 'EN';
initResizers(); syncPanels(); renderChat(false); renderDocs(); renderNotifBtn();
{ const k = (location.hash.match(/^#room=(.+)$/) || [])[1]; if (k) { history.replaceState(null, '', location.pathname); setMv('chat'); selectRoom(decodeURIComponent(k)); } } // 알림을 눌러 새 창으로 열림
window.addEventListener('resize', syncPanels);
api('/api/config').then(c => { S.cfg = Object.assign(S.cfg, c); loadRooms(); if (S.room) renderChat(false); }).catch(() => {}); // 설정(mode 등)보다 방이 먼저 열렸으면 머리줄 다시 그림
loadRooms();
setInterval(() => { loadRooms(); loadMsgs(false); }, 3000);
setInterval(() => { if (S.active) loadDocs(); }, 10000);
