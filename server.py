#!/usr/bin/env python3
"""AgentTalk 로컬 서버 (LLM 없음. 0.0.0.0 바인드지만 loopback·Tailscale 만 허용, Tailscale·터널은 토큰 필요). 원본은 docs/rooms/<키>/messages.jsonl.
설정: config.json(README.md 참고). 환경변수: AGENTTALK_PORT(config port 보다 우선), AGENTTALK_ROOMS(시험용 방 폴더), AGENTTALK_CONFIG(설정 파일 경로), AGENTTALK_TODO_DIR(시험용 TODO 폴더)
"""
import base64, glob, hmac, ipaddress, json, mimetypes, os, re, secrets, shutil, subprocess, sys, threading, time, urllib.parse, urllib.request
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config, store, at, runner, tmux_agent, welcome, webpush, sessions

PORT = int(os.environ.get("AGENTTALK_PORT") or config.get("port", 4900))
TLS_PORT = int(os.environ.get("AGENTTALK_TLS_PORT", str(PORT + 1)))  # https(브라우저 알림용). 같은 핸들러·같은 _gate
EXTRA_HOSTS = config.get("extra_hosts", [])  # 폰 등 다른 기기(VPN)에서 접속할 때 쓰는 IP·호스트 이름
_hosts = lambda p: {f"127.0.0.1:{p}", f"localhost:{p}", f"[::1]:{p}"} | {f"{h}:{p}" for h in EXTRA_HOSTS}
HOSTS, TLS_HOSTS = _hosts(PORT), _hosts(TLS_PORT)
# https 인증서: mkcert(CAROOT=state/ca)로 만든 것. 루트 공개 인증서(rootCA.pem)만 /ca.pem 으로 내려준다(rootCA-key.pem 은 절대 안 내보냄)
TLS_CERT, TLS_KEY = os.path.join(HERE, "state", "tls", "cert.pem"), os.path.join(HERE, "state", "tls", "key.pem")
CA_PEM = os.path.join(HERE, "state", "ca", "rootCA.pem")
# 폰 접속: loopback 은 바로 통과, remote_network 대역(예: <내 VPN 대역>, 기본 꺼짐)은 토큰 쿠키 필요, 그 밖(같은 Wi-Fi 등)은 403
TAILNET = ipaddress.ip_network(config.get("remote_network")) if config.get("remote_network") else None
# 터널(ngrok·cloudflared 등): 터널 프로그램이 이 컴퓨터 안에서 붙으므로 loopback 으로 보인다. 아래 헤더가 하나라도 있으면 터널로 보고 토큰을 요구한다
PROXY_HEADERS = ("x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "x-forwarded-port", "x-forwarded-server", "forwarded",
                 "x-real-ip", "true-client-ip", "x-original-host", "via", "cdn-loop")
PROXY_PREFIXES = ("cf-", "ngrok-", "x-ngrok", "tailscale-")
# tunnel_hosts: 허용할 터널 호스트 이름 접미사(예 ".ngrok-free.app", ".ngrok-free.dev"). 기본 [](꺼짐) → 터널 주소 Host 는 403. 이름 칸 둘 이상인 접미사만 받는다(".app" 같은 건 무시)
TUNNEL_SUFFIXES = [s for s in ("." + str(s).strip().lower().lstrip(".") for s in config.get("tunnel_hosts", []))
                   if re.fullmatch(r"(\.[a-z0-9-]+){2,}", s)]
_HOST_RE = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)+")  # 소문자·숫자·-·점만(포트·@·대문자·끝 점·빈 이름 칸이면 불일치)


def tunnel_host(host):
    """Host(또는 Origin 의 netloc)가 설정한 터널 접미사로 끝나는 호스트 이름이면 True. 포트·사용자정보·대문자 섞임은 거부."""
    return bool(TUNNEL_SUFFIXES) and bool(_HOST_RE.fullmatch(host or "")) and any(host.endswith(s) for s in TUNNEL_SUFFIXES)


TOKEN_FILE = os.path.join(HERE, "state", "phone-token")
COOKIE = "at_t"
FILE_ROOTS = [config.abspath(d) for d in config.get("doc_dirs", ["docs"])] + [os.path.realpath(store.ROOMS)]  # 화면에서 열 수 있는 문서 폴더
IMG_ROOTS = FILE_ROOTS + [config.abspath(d) for d in config.get("extra_image_dirs", [])]  # md 안 절대 경로 이미지를 허용할 폴더
IMG_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data: blob:; connect-src 'self'; frame-src 'self'; form-action 'self'; frame-ancestors 'none'")
# 문서 칸 HTML 웹뷰(/view/): sandbox(allow-scripts만, same-origin 없음)라 AgentTalk 쿠키·API 에 닿지 못함. 같은 화면 iframe 에만 넣을 수 있음
VIEW_CSP = ("sandbox allow-scripts; default-src * data: blob: 'unsafe-inline' 'unsafe-eval'; "
            "form-action 'none'; frame-ancestors 'self'")
HTML_EXT = (".html", ".htm")
STATIC = {"/": "static/index.html", "/app.js": "static/app.js", "/app.css": "static/app.css",
          "/favicon.png": "static/favicon.png", "/apple-touch-icon.png": "static/apple-touch-icon.png",
          "/vendor/marked.min.js": "vendor/marked.min.js", "/vendor/purify.min.js": "vendor/purify.min.js",
          "/manifest.webmanifest": "static/manifest.webmanifest", "/icon-192.png": "static/icon-192.png", "/icon-512.png": "static/icon-512.png",
          "/sw.js": "static/sw.js", "/czmask.js": "static/czmask.js"}
PUBLIC = {"/favicon.png", "/apple-touch-icon.png", "/manifest.webmanifest", "/icon-192.png", "/icon-512.png", "/ca.pem"}  # 토큰 없이 받는 것(ca.pem 은 공개 루트 인증서)
CHATLOG_DIRS = {k: config.abspath(v) for k, v in config.get("chatlog_dirs", {}).items()}  # 선택: 방별 지난 대화 md 폴더
SHOT_DIR = config.path("capture_dir")  # [최근 캡처 첨부]가 읽는 폴더(비우면 꺼짐)
TODO_DIR = os.environ.get("AGENTTALK_TODO_DIR") or config.path("todo_dir", "docs/todo")  # 입력창 /todo 로 쌓는 날짜별 TODO md. master 방 MD 뷰어 맨 앞에 고정
FILE_ROOTS.append(os.path.realpath(TODO_DIR))  # 다른 폴더로 바꿔도 화면에서 열리게
OPEN_URL_RE = re.compile(r"^https://claude\.ai/[A-Za-z0-9._~/?#=&%+:@!$'()*,;-]*$")  # /api/open-url 허용 주소(공백·제어문자 없음)
MAX_BODY = 200 * 1024 * 1024
# 업데이트 확인: 서버가 켜질 때와 하루에 한 번 GitHub 최신 Release 만 본다(보내는 정보 없음). 오프라인·Release 없음(404)이면 조용히 넘어감
UPDATE_API = os.environ.get("AGENTTALK_UPDATE_API", "https://api.github.com/repos/bomin0830/agenttalk/releases/latest")
UPDATE = {"latest": None}  # 지금 버전보다 새 버전이 있으면 "0.2.0" 같은 값


def _semver(v):
    return tuple(int(x) for x in re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", v.strip()).groups())


def update_loop():
    while True:
        try:
            req = urllib.request.Request(UPDATE_API, headers={"Accept": "application/vnd.github+json", "User-Agent": "agenttalk"})
            with urllib.request.urlopen(req, timeout=10) as r:
                tag = json.load(r).get("tag_name") or ""
            UPDATE["latest"] = tag.lstrip("v") if _semver(tag) > _semver(at.VERSION) else None
        except Exception:
            pass
        time.sleep(86400)
MAX_IMG, MAX_IMGS = 10 * 1024 * 1024, 6
MAX_FILE, MAX_FILES = 20 * 1024 * 1024, 6
# 첨부 파일: 글·pdf 만 브라우저에서 바로 열고(글은 text/plain), 나머지는 내려받기(같은 출처 html·js 실행 방지)
INLINE_TYPES = {".pdf": "application/pdf", ".md": "text/plain; charset=utf-8", ".txt": "text/plain; charset=utf-8",
                ".log": "text/plain; charset=utf-8", ".csv": "text/plain; charset=utf-8", ".json": "text/plain; charset=utf-8"}
JIRA_JQL = config.JIRA.get("jql") or 'assignee = currentUser() AND statusCategory = "In Progress" ORDER BY updated DESC'
ANSWERS = os.path.join(store.EVENTS_DIR, "answers.log") if store.EVENTS_DIR else None
# Jira 상태 바꾸기: 토큰은 ~/.config/agenttalk/jira.env(권한 600, JIRA_EMAIL·JIRA_API_TOKEN[·JIRA_SITE]) 또는 같은 이름 환경변수
JIRA_ENV = os.path.expanduser(os.environ.get("AGENTTALK_JIRA_ENV", "~/.config/agenttalk/jira.env"))
JIRA_SITE = config.JIRA_SITE  # 예: https://<사이트>.atlassian.net (jira.env 의 JIRA_SITE 가 우선)
# 화면 항목 → Jira 워크플로 목표 상태 id(config jira.transitions, 빈 값이면 그 항목 끔)
JIRA_TARGETS = {k: str(v) for k, v in config.JIRA_TARGETS.items() if v}
JIRA_KEY_RE = re.compile(r"^[A-Z][A-Z0-9]+-\d+$")
# 음성 입력(/api/transcribe): 맥 안에서만 받아쓰기(whisper.cpp, Metal). 소리는 맥 밖으로 나가지 않음. 모델은 models/(gitignore)
# 설치: brew install whisper-cpp ffmpeg, 모델은 huggingface ggerganov/whisper.cpp 의 ggml-large-v3-turbo-q5_0.bin 을 models/ 에
# 모델을 띄워 둔 whisper-server(127.0.0.1 전용)를 처음 쓸 때 켜고, 30분 안 쓰면 끈다(켜 두면 약 740MB). 매번 새로 띄우면 가끔 20초 걸림
WHISPER_BIN = os.environ.get("AGENTTALK_WHISPER_BIN") or shutil.which("whisper-server") or "/opt/homebrew/bin/whisper-server"
FFMPEG_BIN = os.environ.get("AGENTTALK_FFMPEG_BIN") or shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
WHISPER_MODEL = os.environ.get("AGENTTALK_WHISPER_MODEL", os.path.join(HERE, "models", "ggml-large-v3-turbo-q5_0.bin"))
WHISPER_PROMPT = config.get("whisper_prompt", "PR, 머지, develop, main")  # 업무 낱말을 먼저 알려 줘 알아듣기 좋게(config.json 의 whisper_prompt)
STT_PORT, STT_IDLE = PORT + 19, 30 * 60
MAX_AUDIO = 25 * 1024 * 1024
_stt = {"p": None, "last": 0.0}
_stt_lock = threading.Lock()  # GPU 를 한 번에 하나만 씀(whisper-server 켜고 끄기도 이 잠금 안에서)


def _stt_post(wav):
    """켜진 whisper-server 에 wav 를 보내 글을 받음. (상태, 글): 연결 거부면 상태 0(아직 안 켜짐), 그 밖의 curl 실패는 -1, 글은 실패면 None."""
    r = subprocess.run([shutil.which("curl") or "/usr/bin/curl", "-s", "--max-time", "300", "-o", "-", "-w", "\n%{http_code}", f"http://127.0.0.1:{STT_PORT}/inference",
                        "-F", f"file=@{wav}", "-F", "language=ko", "-F", "response_format=json", "--form-string", f"prompt={WHISPER_PROMPT}"],
                       capture_output=True, text=True, timeout=310)
    out, _, code = r.stdout.rpartition("\n")
    code = (int(code) if code.isdigit() else -1) if r.returncode == 0 else 0 if r.returncode == 7 else -1  # 7 = 연결 거부(안 켜짐), -1 = 그 밖의 실패
    if code != 200:
        return code, None
    try:
        return code, str(json.loads(out).get("text") or "")
    except ValueError:
        return code, None


def _stt_idle_loop():
    while True:
        time.sleep(60)
        with _stt_lock:
            p = _stt["p"]
            if p and p.poll() is None and time.time() - _stt["last"] > STT_IDLE:
                p.terminate()
                _stt["p"] = None


def transcribe(data):
    """녹음(webm·mp4 등 아무 형식) → 한국어 글. 실패하면 ValueError(code)."""
    import tempfile
    if not (os.path.isfile(WHISPER_BIN) and os.path.isfile(FFMPEG_BIN) and os.path.isfile(WHISPER_MODEL)):
        raise ValueError("stt_unavailable")
    with tempfile.TemporaryDirectory(prefix="agenttalk-stt-") as d:
        src, wav = os.path.join(d, "in.audio"), os.path.join(d, "in.wav")
        with open(src, "wb") as f:
            f.write(data)
        r = subprocess.run([FFMPEG_BIN, "-nostdin", "-loglevel", "error", "-protocol_whitelist", "file", "-i", src, "-t", "600", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", wav],
                           capture_output=True, timeout=60)
        if r.returncode != 0 or not os.path.isfile(wav) or os.path.getsize(wav) < 1000:
            raise ValueError("bad_audio")
        if not _stt_lock.acquire(timeout=120):
            raise ValueError("stt_busy")
        try:
            _stt["last"] = time.time()
            code, text = _stt_post(wav)  # 이미 켜져 있으면(이 서버가 켠 것 또는 남은 것) 바로
            if code in (0, 503):  # 안 켜졌거나 모델을 올리는 중일 때만 켜고 기다림(그 밖의 HTTP 오류는 다시 보내지 않음)
                if not (_stt["p"] and _stt["p"].poll() is None):
                    _stt["p"] = subprocess.Popen([WHISPER_BIN, "-m", WHISPER_MODEL, "-l", "ko", "--host", "127.0.0.1", "--port", str(STT_PORT)],
                                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    if not any(t.name == "stt-idle" for t in threading.enumerate()):
                        threading.Thread(target=_stt_idle_loop, name="stt-idle", daemon=True).start()
                for _ in range(120):  # 모델 올리는 동안 기다림(보통 몇 초)
                    time.sleep(0.5)
                    if _stt["p"].poll() is not None:
                        break
                    code, text = _stt_post(wav)
                    if code not in (0, 503):
                        break
            _stt["last"] = time.time()
        finally:
            _stt_lock.release()
        if text is None:
            raise ValueError("stt_failed")
        text = " ".join(l.strip() for l in text.splitlines() if l.strip())
        if not text:
            raise ValueError("no_speech")
        return text


def phone_token():
    """처음 실행 때 만들어 state/phone-token(권한 600)에 저장. 값은 로그·화면에 쓰지 않는다."""
    try:
        with open(TOKEN_FILE, encoding="utf-8") as f:
            t = f.read().strip()
        if t:
            return t
    except OSError:
        pass
    os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
    t = secrets.token_urlsafe(24)
    fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, (t + "\n").encode())
    finally:
        os.close(fd)
    os.chmod(TOKEN_FILE, 0o600)
    return t


TOKEN = phone_token()

# 손으로 칠 수 있는 6자리 1회용 코드(at.py pair-code 로 만듦, 10분·5회 틀리면 폐기, 한 번 쓰면 폐기). 새 기기 쿠키 받기용
PAIR_FILE = os.path.join(HERE, "state", "pair-code")
_pair_lock = threading.Lock()
def pair_code_ok(t):
    with _pair_lock:
        try:
            code, exp, tries = open(PAIR_FILE, encoding="utf-8").read().split()
        except (OSError, ValueError):
            return False
        if time.time() > float(exp) or int(tries) >= 5:
            os.remove(PAIR_FILE); return False
        if hmac.compare_digest(t, code):
            os.remove(PAIR_FILE); return True
        with open(PAIR_FILE, "w", encoding="utf-8") as f:
            f.write(f"{code} {exp} {int(tries) + 1}")
        return False


def jira_conf():
    c = {}
    try:
        with open(JIRA_ENV, encoding="utf-8") as f:
            for line in f:
                k, sep, v = line.strip().partition("=")
                if sep and not k.startswith("#"):
                    c[k.strip()] = v.strip().strip('"\'')
    except OSError:
        pass
    for k in ("JIRA_EMAIL", "JIRA_API_TOKEN", "JIRA_SITE"):
        if os.environ.get(k):
            c[k] = os.environ[k]
    c["JIRA_SITE"] = (c.get("JIRA_SITE") or JIRA_SITE).rstrip("/")
    if not (c.get("JIRA_EMAIL") and c.get("JIRA_API_TOKEN") and c["JIRA_SITE"]):
        return None
    return c


def jira_call(c, method, path, body=None):
    import urllib.request
    auth = base64.b64encode(f"{c['JIRA_EMAIL']}:{c['JIRA_API_TOKEN']}".encode()).decode()
    req = urllib.request.Request(c["JIRA_SITE"] + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Basic " + auth, "Accept": "application/json", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def jira_status(c, key):
    st = jira_call(c, "GET", f"/rest/api/3/issue/{key}?fields=status")["fields"]["status"]
    return {"name": st["name"], "id": st["id"]}


def jira_transition(c, key, target, dry=False):
    """목표 상태로 가는 transition 을 조회(GET)해서 실행(POST). dry 면 POST 없이 찾은 transition 만 돌려준다."""
    ts = jira_call(c, "GET", f"/rest/api/3/issue/{key}/transitions")["transitions"]
    t = next((t for t in ts if t["to"]["id"] == JIRA_TARGETS[target]), None)
    if not t:
        raise ValueError("no_transition")
    if dry:
        return {"dryRun": True, "transition": {"id": t["id"], "name": t["name"], "to": t["to"]["name"]}}
    jira_call(c, "POST", f"/rest/api/3/issue/{key}/transitions", {"transition": {"id": t["id"]}})
    return {"status": jira_status(c, key)}
AVATAR_DIR = os.environ.get("AGENTTALK_AVATARS") or config.path("avatar_dir")  # 선택: 방 아바타 이미지 폴더(읽기만 함)


def avatar_files():
    if not AVATAR_DIR:
        return []
    try:
        return sorted(n for n in os.listdir(AVATAR_DIR) if os.path.splitext(n)[1].lower() in IMG_TYPES and not n.startswith("."))
    except OSError:
        return []


def with_avatars(rooms):
    """방마다 아바타 이미지를 무작위로 한 번 정해 room.json 에 저장(이후 고정). 덜 쓰인 이미지부터 고른다. 폴더·이미지 없으면 None."""
    import random
    imgs = avatar_files()
    if not imgs:
        return rooms
    used = {}
    infos = {r["key"]: store.room_info(r["key"]) or {} for r in rooms}
    for i in infos.values():
        if i.get("avatar") in imgs:
            used[i["avatar"]] = used.get(i["avatar"], 0) + 1
    for r in rooms:
        a = infos[r["key"]].get("avatar")
        if a not in imgs:
            low = min(used.get(n, 0) for n in imgs)
            a = random.choice([n for n in imgs if used.get(n, 0) == low])
            used[a] = used.get(a, 0) + 1
            store.update_room(r["key"], avatar=a)
        r["avatar"] = a
    return rooms


def agent_alive(key, within=30):
    try:
        return time.time() - int(open(os.path.join(store.room_dir(key), ".watch-agent")).read().strip()) < within
    except (OSError, ValueError):
        return False


def master_watchers(within=90):
    """master 감시(events_dir 가 있으면 두 개)의 심장박동(초 단위 시각 파일). within 초 넘게 끊기면 꺼짐."""
    out = []
    beats = [("사용자 글 감시", os.path.join(store.ROOMS, f".watch-{store.MASTER}-all"))]
    if store.EVENTS_DIR:
        beats.append(("보고 로그 감시", os.path.join(store.EVENTS_DIR, ".watch-alive")))
    for label, p in beats:
        try:
            t = int(open(p).read().strip())
        except (OSError, ValueError):
            t = 0
        out.append({"label": label, "on": time.time() - t < within, "ago": int((time.time() - t) // 60) if t else None,
                    "last": datetime.fromtimestamp(t, store.KST).strftime("%H:%M") if t else ""})
    return out


_launch_guard = threading.Lock()
_launch_locks = {}
LAUNCH_GRACE = 60  # 초: 띄우기 시작 뒤 이 시간 안에는 다시 띄우지 않고, 화면도 「멈춤」으로 보지 않는다


def start_launch(key):
    """(tmux 설치) 방 에이전트 띄우기를 한 번만 시작한다. 반환: 시작했으면 None, 아니면 409 code."""
    with _launch_guard:
        lock = _launch_locks.setdefault(key, threading.Lock())
    with lock:
        info = store.room_info(key) or {}
        a = info.get("agent") or {}
        if time.time() - float(a.get("launchingAt") or 0) < LAUNCH_GRACE:
            return "already_launching"
        if a.get("state") in ("requested", "running") and session_alive(key, info):
            return "already_running"
        store.update_room(key, agent={"state": "requested", "launchingAt": time.time()})
    bg(lambda: at.launch(key), key, "에이전트 만들기")
    return None


# (tmux) 감시가 꺼진 채 사용자 글이 오면 에이전트 창에 한 줄 보내 다시 켜게 한다.
# 글은 「[AgentTalk 」로 시작한다(hook_chatlog 가 사용자 글로 방에 적지 않는 표시).
# 터미널 권한 창에서 Esc 를 누르면 진행 중 턴과 함께 백그라운드 watch 도 멈춰, 그대로면 글이 전달되지 않는다.
NUDGE_STALE = 90      # 초: 감시 갱신이 이보다 오래되면 꺼진 것으로 본다(watch 는 2초마다 갱신)
NUDGE_AFTER = 30      # 초: 글이 올라오고 이만큼 지나도 안 받아 갔을 때만
NUDGE_COOLDOWN = 180  # 초: 같은 세션에 다시 보내기까지
NUDGE_TEXT = ("[AgentTalk 감시 켜기] 새 글이 있어요. 사용자 글 감시(at.py watch … --until-event)가 꺼져 있으면 규칙대로 Bash 백그라운드로 다시 켜고 "
              "새 글을 처리해 주세요(이미 켜져 있으면 새로 켜지 말 것).")
_nudged = {}
_nudge_lock = threading.Lock()


def _age(p):
    try:
        return time.time() - int(open(p).read().strip())
    except (OSError, ValueError):
        return float("inf")


def watch_target(key):
    """그 방 사용자 글을 받는 쪽: (tmux 세션, 감시 심장박동 파일, 커서 파일, 권한 카드가 뜨는 방)."""
    info = store.room_info(key) or {}
    if not key.startswith("_") and at.has_agent(key):
        d = store.room_dir(key)
        return (info.get("agent") or {}).get("tmux") or runner.session_name(key), os.path.join(d, ".watch-agent"), os.path.join(d, ".cursor-agent"), key
    return (runner.session_name("_master"), os.path.join(store.ROOMS, f".watch-{store.MASTER}-all"),
            os.path.join(store.room_dir(key), f".cursor-{store.MASTER}-all"), "_master")


def perm_pending(room):
    ms = store.messages(room)
    by = {m["id"]: m for m in ms}
    done = {m.get("ref") for m in ms if m["type"] == "RESOLVE" and store.resolves(m, by.get(m.get("ref")))}
    return any(m.get("permReq") and m["id"] not in done for m in ms)


def nudge_watch(key, mid, limit=600, step=5):
    """사용자 글 mid 를 담당이 받아 갈 때까지 지켜보다, 감시가 꺼져 있고 세션은 살아 있으면 한 번 「감시 다시 켜기」를 보낸다."""
    t0 = time.time()
    while time.time() - t0 < limit:
        time.sleep(step)
        try:
            sess, hb, cur_p, perm_room = watch_target(key)
            try:
                if open(cur_p).read().strip() >= mid:
                    return  # 받아 감
            except OSError:
                pass
            if time.time() - t0 < NUDGE_AFTER or _age(hb) < NUDGE_STALE:
                continue
            if not runner.alive(sess):
                return  # 세션이 없으면 화면의 「멈춤 — 다시 띄우기」에 맡김
            if perm_pending(perm_room) or not runner.idle(runner.screen(sess)):
                continue  # 빈 입력창에서 쉬고 있을 때만(작업 중·권한 창·선택 창이면 글자가 그 창으로 들어간다)
            with _nudge_lock:
                if time.time() - _nudged.get(sess, 0) < NUDGE_COOLDOWN:
                    return
                _nudged[sess] = time.time()
            runner.send_text(sess, NUDGE_TEXT)
            return
        except Exception:
            return


# ---- Codex(tmux) 에이전트 다리 -------------------------------------------------------
# codex 에는 claude 의 백그라운드 watch·권한 hook 이 없다. 그래서 서버가 CODEX_POLL 초마다
# ① 입력창에서 쉬고 있으면 at.py watch --once 로 새 글을 받아 입력창에 「[AgentTalk 새 글] …」로 넣고
# ② 승인 창(「Would you like to run the following command?」)이 뜨면 그 방에 [허용]/[거절] 카드를 올려 답을 키(y / Esc)로 보낸다.
CODEX_POLL = 3
_cx_cards = {}  # 세션 → (방, 카드 id)
_cx_denied = set()  # 거절한 세션(다음에 쉴 때 거절됐다고 알림)
CX_CMD_RE = re.compile(r"^\s*\$\s+(.+)$", re.M)
CX_REASON_RE = re.compile(r"Reason:\s*(.+)")
CX_ASK_RE = re.compile(r"(Would you like to [^\n?]*\?)")


def codex_targets():
    """(방, tmux 세션, watch --once 인자): codex 로 띄운 방 에이전트들 + master."""
    out = []
    for r in store.list_rooms():
        k = r["key"]
        a = ((store.room_info(k) or {}).get("agent") or {}) if not k.startswith("_") else {}
        if a.get("state") == "running" and a.get("cli") == "codex":
            out.append((k, a.get("tmux") or runner.session_name(k), ["watch", "--room", k, "--name", "agent", "--once"]))
    if runner.CODEX:  # master 도 codex 로 띄우는 설치
        out.append(("_master", runner.session_name("_master"), ["watch", "--all", "--name", store.MASTER, "--once"]))
    return out


def codex_step(key, sess, watch_args):
    import perm_hook
    if not runner.alive(sess):
        return
    s = runner.screen(sess)
    pend = _cx_cards.get(sess)
    if tmux_agent.codex_dialog(s):
        if not pend:
            cmd, why, ask = CX_CMD_RE.findall(s), CX_REASON_RE.search(s), CX_ASK_RE.search(s)
            inp = {"command": cmd[-1].strip() if cmd else (ask.group(1) if ask else "승인 요청"),
                   "description": why.group(1).strip() if why else (ask.group(1) if ask else "")}
            _cx_cards[sess] = (key, perm_hook.post_card(key, "Bash", inp)["id"])
            return
        room, cid = pend
        ans = next((a for a in (perm_hook.answer_of(m, cid) for m in store.messages(room)) if a), None)
        if ans:
            tmux_agent._on(sess, "send-keys", "-t", tmux_agent._pane(sess), "y" if ans == "ALLOW" else "Escape")
            _cx_cards.pop(sess, None)
            if ans == "DENY":
                _cx_denied.add(sess)
        return
    if pend:  # 승인 창이 닫힘(터미널에서 먼저 답함·중단): 카드만 닫는다
        room, cid = _cx_cards.pop(sess)
        ms = store.messages(room)
        d = next((m for m in ms if m["id"] == cid), None)
        if not any(m.get("ref") == cid and store.resolves(m, d) for m in ms):
            store.post(room, {"from": "system", "role": "system", "type": "RESOLVE", "ref": cid, "result": "CLOSED", "note": "터미널에서 먼저 답함"})
    if not tmux_agent.codex_idle(s):
        return
    if sess in _cx_denied:
        _cx_denied.discard(sess)
        runner.send_text(sess, "[AgentTalk] 사용자가 방에서 그 명령을 거절했습니다. 다른 방법을 찾거나 at.py post 로 방에 물어보세요.")
        return
    out = subprocess.run([sys.executable, os.path.join(HERE, "at.py"), *watch_args], capture_output=True, text=True, timeout=30).stdout.strip()
    if out:
        runner.send_text(sess, "[AgentTalk 새 글] " + out + " — 규칙대로 처리하고 답은 at.py post 로 올릴 것.")


def codex_loop():
    while True:
        time.sleep(CODEX_POLL)
        try:
            targets = codex_targets()
        except OSError:
            continue
        for key, sess, args in targets:
            try:
                codex_step(key, sess, args)
            except Exception as e:
                print(f"codex 다리 오류({key}): {type(e).__name__} {e}", flush=True)


def session_alive(key, info):
    """(tmux 설치) 그 방 에이전트 tmux 세션이 살아 있나. Orca·고정 방은 None(화면에서 쓰지 않음)."""
    if config.ORCA_ON or key.startswith("_"):
        return None
    return runner.alive((info.get("agent") or {}).get("tmux") or runner.session_name(key))


def owner(key):
    """그 방 사용자 글에 답할 담당: 티켓 에이전트가 받으면 그 방 키, 고정 방은 config owner, 나머지는 master."""
    info = store.room_info(key) or {}
    if not key.startswith("_") and (agent_alive(key) or (info.get("agent") or {}).get("state") == "running"):
        return key
    return store.fixed_owner(key)


def clean(s, n=1500):
    s = re.sub(r"[\x00-\x1f\x7f]", " ", str(s or "")).replace("|", "／")
    return re.sub(r"\s+", " ", s).strip()[:n]


def bridge_user(key, m, by):
    """에이전트가 감시하지 않는 방의 사용자 글·결정 → answers.log 옛 형식(master 감시가 [사용자 질문]/[답변]으로 알림)."""
    info = store.room_info(key) or {}
    if not store.BRIDGE or agent_alive(key) or (not key.startswith("_") and (info.get("agent") or {}).get("state") == "running"):
        return  # 티켓 에이전트가 받으므로 master 쪽으로 보내지 않음
    to = store.fixed_owner(key)
    tgt = clean(store.target_of(key), 120)
    t = datetime.now().strftime("%m-%d %H:%M")
    if m["type"] == "RESOLVE":
        d = by.get(m["ref"], {})
        chs = m.get("choices") or ([m["choice"]] if m.get("choice") else [])
        lab = {o.get("key"): o.get("label") for o in d.get("options") or []}
        label = ", ".join(lab.get(c) or c for c in chs) or {"APPROVED": "처리완료", "REJECTED": "다시 해올 것"}.get(m["result"], m["result"])
        body = clean(label + (f" — 메모: {m['note']}" if m.get("note") else ""), 1200)
        src = d.get("src")
        if src:
            line = " | ".join([t, "답변", tgt, d.get("stage") or "-", f"{body} (re: {src['tstr']} {src['ws']} #{src['card']})", "-"])
        else:
            line = " | ".join([t, "질문(사용자)", tgt, "-", f"결정 「{clean(d.get('title') or d.get('text'), 120)}」 → {body} (to: {to})", "-"])
    else:
        q = by.get(m.get("replyTo")) if m.get("replyTo") else None
        quote = f"「{clean(store.snippet(q, 120), 300)}」 " if q else ""
        card = f" #{q['src']['card']}" if q and q.get("src") else ""
        imgs = " 사진: " + ", ".join(os.path.join(store.room_dir(key), p) for p in m.get("images") or []) if m.get("images") else ""
        files = " 파일: " + ", ".join(os.path.join(store.room_dir(key), f["path"]) for f in m.get("files") or []) if m.get("files") else ""
        line = " | ".join([t, "질문(사용자)", tgt, "-", f"{quote}{clean(m.get('text'))}{imgs}{files} (to: {to}{card})", "-"])
    import hashlib
    with open(store.BRIDGED, "a", encoding="utf-8") as f:  # 옛 로그 따라 읽기에서 다시 안 들어오게
        f.write(hashlib.sha1(line.encode()).hexdigest() + "\n")
    fd = os.open(ANSWERS, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        os.write(fd, (line + "\n").encode("utf-8"))
    finally:
        os.close(fd)


TODO_LOCK = threading.Lock()


def todo_path(t=None):
    return os.path.join(TODO_DIR, (t or store.now()).strftime("%Y-%m-%d") + ".md")


def add_todo(text, key=""):
    """오늘(utc_offset_hours 기준) TODO md 에 「- [ ] 내용 (HH:mm)」 한 줄 덧붙인다. 티켓 방(키가 _ 로 시작하지 않음)이면 「[키] 내용」. 파일이 없으면 제목 줄과 함께 만든다."""
    text = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", " ", str(text or ""))).strip()[:500]
    if not text:
        raise ValueError("todo_empty")
    key = str(key or "")
    if key and not key.startswith("_") and store.KEY_RE.match(key):
        text = f"[{key}] {text}"
    t = store.now()
    p = todo_path(t)
    with TODO_LOCK:
        os.makedirs(TODO_DIR, exist_ok=True)
        head = "" if os.path.isfile(p) and os.path.getsize(p) else f"# TODO {t:%Y-%m-%d}\n\n"
        if not head:
            with open(p, "rb") as f:
                f.seek(-1, os.SEEK_END)
                if f.read(1) != b"\n":
                    head = "\n"
        with open(p, "a", encoding="utf-8") as f:
            f.write(f"{head}- [ ] {text} ({t:%H:%M})\n")
    return {"path": os.path.relpath(p, store.ROOT), "date": f"{t:%Y-%m-%d}"}


TASK_RE = re.compile(r"^((?:\s*>)*\s*(?:[-*+]|\d+[.)])\s+\[)([ xX])(\](?:\s|$))")
FENCE_RE = re.compile(r"^(?:\s*>)*\s{0,3}(```|~~~)")


def task_lines(lines):
    """md 안 체크박스 줄 번호(코드 블록 안 제외). 화면(app.js taskLines)과 같은 규칙으로 센다."""
    out, fence = [], None
    for i, ln in enumerate(lines):
        f = FENCE_RE.match(ln)
        if f:
            fence = None if fence == f.group(1) else (fence or f.group(1))
            continue
        if not fence and TASK_RE.match(ln):
            out.append(i)
    return out


def toggle_task(rel, idx, checked, line):
    """MD 뷰어 체크박스: 허용 폴더(FILE_ROOTS) 안 .md 의 idx 번째 체크박스 줄만 [ ]↔[x]. 줄 내용이 화면과 다르면 ValueError(conflict)."""
    p = os.path.realpath(os.path.join(store.ROOT, str(rel or "")))
    if not p.endswith(".md") or not any(p.startswith(r + os.sep) for r in FILE_ROOTS) or not os.path.isfile(p):
        raise LookupError("not_found")
    if not isinstance(idx, int) or isinstance(idx, bool) or not isinstance(line, str):
        raise ValueError("bad_request")
    with TODO_LOCK:
        with open(p, encoding="utf-8", newline="") as f:
            lines = f.read().split("\n")
        tl = task_lines(lines)
        if idx < 0 or idx >= len(tl) or lines[tl[idx]].rstrip("\r") != line:
            raise ValueError("conflict")
        i = tl[idx]
        lines[i] = TASK_RE.sub(lambda m: m.group(1) + ("x" if checked else " ") + m.group(3), lines[i], count=1)
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write("\n".join(lines))
    return {"mtime": int(os.stat(p).st_mtime), "line": lines[i].rstrip("\r")}


def room_docs(key):
    d = store.room_dir(key)
    seen, out = set(), []
    if key == "_master":  # 오늘 TODO: 파일이 없어도 맨 앞 탭으로 고정(화면이 빈 상태 안내)
        p = todo_path()
        rel = os.path.relpath(p, store.ROOT)
        seen.add(rel)
        out.append({"path": rel, "name": "오늘 TODO " + os.path.basename(p)[5:-3], "mtime": int(os.stat(p).st_mtime) if os.path.isfile(p) else 0,
                    "pin": True, "missing": not os.path.isfile(p)})

    def add(rel, label=None):
        p = os.path.realpath(os.path.join(store.ROOT, rel))
        html = p.lower().endswith(HTML_EXT) and p.startswith(os.path.realpath(store.ROOMS) + os.sep)  # html 은 방 폴더 안만(웹뷰)
        if rel in seen or not (p.endswith(".md") or html) or not os.path.isfile(p) or not any(p.startswith(r + os.sep) for r in FILE_ROOTS):
            return
        seen.add(rel)
        out.append({"path": rel, "name": label or os.path.basename(rel), "mtime": int(os.stat(p).st_mtime)})

    for p in sorted(glob.glob(os.path.join(d, "*.md")) + glob.glob(os.path.join(d, "*.html")), key=os.path.getmtime, reverse=True):
        add(os.path.relpath(p, store.ROOT))
    for m in reversed(store.messages(key)):  # 최근 메시지에 링크된 문서·첨부 md 부터
        for rel in m.get("docs") or []:
            add(rel)
        for f in m.get("files") or []:
            add(os.path.relpath(os.path.join(d, f["path"]), store.ROOT), f.get("name"))
        if len(out) >= 30:
            break
    cl = CHATLOG_DIRS.get(key)
    if cl and os.path.isdir(cl):  # 결정 D8: 지난 대화(옛 chat-log md)
        for p in sorted(glob.glob(os.path.join(cl, "*.md")), key=os.path.getmtime, reverse=True)[:7]:
            add(os.path.relpath(p, store.ROOT), "지난 대화 " + os.path.basename(p))
    return out


def latest_shot():
    if not SHOT_DIR:
        return None
    files = [p for p in glob.glob(os.path.join(SHOT_DIR, "*")) if os.path.splitext(p)[1].lower() in IMG_TYPES]
    return max(files, key=os.path.getmtime) if files else None


def save_images(key, items):
    out = []
    att = os.path.join(store.room_dir(key), "att")
    if not isinstance(items, list) or not all(isinstance(it, dict) for it in items):
        raise ValueError("bad_image")
    for i, it in enumerate(items[:MAX_IMGS]):
        m = re.match(r"^data:image/(png|jpeg|gif|webp);base64,(.+)$", str(it.get("data", "")), re.S)
        if not m:
            raise ValueError("bad_image")
        raw = base64.b64decode(m.group(2))
        if len(raw) > MAX_IMG:
            raise ValueError("image_too_big")
        os.makedirs(att, exist_ok=True)
        name = time.strftime("%Y%m%d-%H%M%S") + f"-{i}." + {"jpeg": "jpg"}.get(m.group(1), m.group(1))
        with open(os.path.join(att, name), "wb") as f:
            f.write(raw)
        out.append("att/" + name)
    return out


def save_files(key, items):
    out = []
    for i, it in enumerate(items[:MAX_FILES]):
        try:
            raw = base64.b64decode(str(it.get("data", "")), validate=True)
        except Exception:
            raise ValueError("bad_file")
        if len(raw) > MAX_FILE:
            raise ValueError("file_too_big")
        out.append(store.save_file(key, raw, it.get("name"), i))
    return out


def bg(fn, key, what):
    def run():
        try:
            fn()
        except Exception as e:
            try:
                store.post(key, {"from": "system", "role": "system", "type": "TEXT", "text": f"{what} 실패: {str(e)[:300]}"})
            except Exception:
                pass
    threading.Thread(target=run, daemon=True).start()


SKILL_HOME = os.path.expanduser("~/.claude")
SKILL_NAME_RE = re.compile(r"^[\w.:\-]{1,80}$")


def _front(p):
    """SKILL.md·명령 md 머리말(---)에서 name·description 첫 줄만 읽는다. 머리말이 없으면 첫 글 줄을 설명으로."""
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            text = f.read(20000)
    except OSError:
        return {}
    lines, out = text.splitlines(), {}
    if lines and lines[0].strip() == "---":
        body = []
        for ln in lines[1:]:
            if ln.strip() == "---":
                break
            body.append(ln)
        for i, ln in enumerate(body):
            m = re.match(r"^(name|description):\s*(.*)$", ln)
            if not m:
                continue
            v = m.group(2).strip()
            if v in ("|", ">", "|-", ">-", ""):  # 여러 줄 값: 다음 들여쓴 줄
                v = next((x.strip() for x in body[i + 1:] if x.strip()), "")
            out[m.group(1)] = v.strip("'\"")
    else:
        out["description"] = next((x.strip("# ").strip() for x in lines if x.strip()), "")
    if "description" in out:
        out["description"] = out["description"].splitlines()[0][:200] if out["description"] else ""
    return out


def list_skills():
    """쓸 수 있는 스킬: ~/.claude/skills, 설치된 플러그인(skills·commands), <root>/.claude/skills. 이름·설명·출처 이름만 돌려준다(경로 없음)."""
    found = {}

    def add(name, desc, src):
        if name and SKILL_NAME_RE.match(name) and name not in found:
            found[name] = {"name": name, "desc": desc or "", "src": src}

    add("todo", "오늘 TODO에 추가 — /todo 내용", "AgentTalk")  # 화면 자체 명령(보내면 방 글 대신 오늘 TODO md 에 한 줄)

    for base, src in ((os.path.join(store.ROOT, ".claude", "skills"), "프로젝트"), (os.path.join(SKILL_HOME, "skills"), "사용자")):
        for p in sorted(glob.glob(os.path.join(base, "*", "SKILL.md"))):
            f = _front(p)
            add(f.get("name") or os.path.basename(os.path.dirname(p)), f.get("description"), src)
    try:
        with open(os.path.join(SKILL_HOME, "plugins", "installed_plugins.json"), encoding="utf-8") as f:
            plugins = json.load(f).get("plugins", {})
    except (OSError, ValueError):
        plugins = {}
    for pid, entries in sorted(plugins.items()):
        plug = pid.split("@")[0]
        for e in entries[:1]:
            root = e.get("installPath") or ""
            if not os.path.isdir(root):
                continue
            for p in sorted(glob.glob(os.path.join(root, "skills", "*", "SKILL.md"))):
                f = _front(p)
                n = f.get("name") or os.path.basename(os.path.dirname(p))
                add(n if n == plug else f"{plug}:{n}", f.get("description"), "플러그인 " + plug)
            for p in sorted(glob.glob(os.path.join(root, "commands", "*.md"))):
                f = _front(p)
                n = os.path.splitext(os.path.basename(p))[0]
                add(n if n == plug else f"{plug}:{n}", f.get("description"), "플러그인 " + plug)
    return sorted(found.values(), key=lambda x: x["name"])


ART_RE = re.compile(r"https?://claude\.ai/artifact/([A-Za-z0-9_-]{6,64})")
ART_LOCK = threading.Lock()


ART_GENERIC = re.compile(r"^(?:(?:결과|캡처|외부용|정리|QA|최종|상세)\s*)?(?:artifact|아티팩트|캡처|링크|문서|비교|참고|보기|결과|대상 문서|캔버스|입니다|보기|여기|here|link|v\d+|\d{2}-\d{2})?\s*(?:→|=)?$", re.I)
ART_KEY = re.compile(r"\b[A-Z][A-Z0-9]+-\d{1,6}\b")  # 티켓 키(ABC-123 꼴)
ART_LINE_DT = re.compile(r"^\s*(?:[-*>]+\s*|\d+[.)]\s*)?\[?(?:(20\d{2})-)?(\d{2})-(\d{2})(?: (\d{2}):(\d{2}))?\b")  # 줄 맨 앞 날짜(·시각)
ART_PATH_DT = re.compile(r"(20\d{2})-(\d{2})-(\d{2})")  # 파일·폴더 이름 날짜(daily/2026-12-10.md 등)


def _art_label(line, s, e):
    """링크 앞뒤 글에서 제목을 뽑는다. 돌려주는 값: (제목, 링크 글자인지).
    마크다운 [글자](링크)·<a href="링크">글자</a> → 글자. 아니면 링크 바로 앞 구절(괄호 안은 뺌)을 쓰고,
    「결과」「Artifact」처럼 너무 일반적이면 줄 앞부분을 쓴다. 줄에 티켓 키가 있으면 앞에 붙인다."""
    m = re.search(r"\[([^\[\]]{1,120})\]\(\s*<?\s*$", line[:s]) or re.match(r"""["']\s*[^>]*>([^<]{1,120})</a>""", line[e:])
    if m and m.group(1).strip() and "claude.ai/" not in m.group(1) and not ART_GENERIC.match(m.group(1).strip()):
        return m.group(1).strip(), True
    pre = re.sub(r"\[[^\[\]]*\]\(\s*<?\s*$", " ", line[:s])  # 「링크」「Artifact」 같은 일반 링크 글자는 버림
    pre = ([c for c in ART_RE.sub(" ", pre).split("|") if c.strip()] or [""])[-1]  # 표 행이면 내용 있는 마지막 칸
    pre = re.sub(r"<[^>]*$|<[^>]+>", " ", pre)  # 링크를 감싼 HTML 태그
    pre = re.sub(r"^\s*(?:[-*>#]+|\d+[.)])\s*", "", pre)  # 글머리
    pre = re.sub(r"^\s*\[?\d{2}-\d{2}(?: \d{2}:\d{2})?(?: KST)?\]?\s*", "", pre)  # 앞머리 날짜·시각
    pre = re.sub(r"\([^()]*\)", "", re.sub(r"[\s(（]+$", "", pre))  # 괄호 묶음은 뺌
    clean = lambda x: re.sub(r"^[\s:=\-—–·,(（]+|[\s:=\-—–·,<\[]+$", "", x).strip(" `*\"'")
    parts = [clean(x) for x in re.split(r"[.。;!?]\s|[,·—–|]|\s-\s|:\s|：", pre)]
    label = next((x for x in reversed(parts) if x), "")
    if ART_GENERIC.match(label) or len(label) < 3:
        head = clean(pre)
        label = head if len(head) <= 40 else head[:40].rsplit(" ", 1)[0] + "…"
        if ART_GENERIC.match(label) or len(label) < 3:
            post = re.sub(r"<[^>]+>", " ", ART_RE.sub(" ", line[e:]))
            post = clean(re.split(r"[.。;|]\s", re.sub(r"^[\s)\]>`*:—–\-·,\"']+", "", post))[0])
            label = post if len(post) <= 40 else post[:40].rsplit(" ", 1)[0] + "…"
            if ART_GENERIC.match(label) or len(label) < 3:
                label = ""
    elif len(label) > 40:
        label = "…" + clean(label[-40:].split(" ", 1)[-1])
    keys = ART_KEY.findall(line[:s])  # 링크에 가장 가까운(앞쪽 마지막) 티켓 키
    if label and keys and not ART_KEY.search(label):
        label = keys[-1] + " " + label
    return label, False


ART_QUOTE = re.compile(r"「([^「」\n]{2,60})」|『([^『』\n]{2,60})』|“([^“”\n]{2,60})”|\"([^\"\n]{2,60})\"|\*\*([^*\n]{2,60})\*\*")
ART_QUOTE_TAIL = re.compile(r"\s*(?:링크|Artifact|아티팩트|문서|페이지)?(?:입니다|이에요|예요|요)?\s*(?:[:：→=.]|$)", re.I)
ART_NOUN = re.compile(r"([^.。!?:\n]{2,40}?)\s*(?:Artifact|아티팩트)(?:를|을)\s*(?:새로\s*)?(?:만들|작성|올렸|올립|열었)"
                      r"|([^.。!?:\n]{2,40}?)(?:을|를)\s*(?:새\s*)?(?:Artifact|아티팩트)로", re.I)
ART_TITLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state", "artifact-titles.json")


def _art_strong(text, near_end=False):
    """「이름」·『이름』·"이름"·**이름** 으로 감싼 이름이나 「<이름> Artifact를 만들었습니다」「<이름>을 새 아티팩트로」 꼴에서 제목을 뽑는다.
    near_end=True(링크 바로 앞 글)면 맨 끝 따옴표 이름도 받고, 아니면 뒤에 「링크」「입니다」「:」 같은 말이 붙은 것만 받는다."""
    text = re.sub(r"\([^()]*\)", "", ART_RE.sub(" ", text))
    for m in reversed(list(ART_QUOTE.finditer(text))):
        name = next(g for g in m.groups() if g).strip()
        if ART_GENERIC.match(name) or len(name) < 2:
            continue
        if ART_QUOTE_TAIL.match(text[m.end():]) or (near_end and not text[m.end():].strip(" :：→=-—")):
            return name
    m = None
    for m in ART_NOUN.finditer(text):
        pass
    if m:
        name = re.sub(r"^.*(?:[,·]|\s-\s)\s*", "", (m.group(1) or m.group(2))).strip(" `*\"'")
        name = re.sub(r"^(?:새|이|그|최신)\s+", "", name)
        if len(name) >= 2 and not ART_GENERIC.match(name):
            return name
    return ""


def _art_with_prev(lines, getline=lambda x: x):
    """링크가 든 줄마다 (줄, 바로 앞의 빈 줄 아닌 줄) — 링크만 따로 한 줄에 둔 글에서 앞 줄의 제목을 쓰려고."""
    prev = ""
    for x in lines:
        ln = getline(x)
        if "claude.ai/artifact/" in ln:
            yield x, prev
        if ln.strip():
            prev = ln


def _art_title_cache():
    """claude-artifacts 에서 가져온 실제 제목 {id: 제목}(state/ 라 git 에 안 올라감). 없거나 깨졌으면 빈 dict."""
    try:
        with open(ART_TITLES, encoding="utf-8") as f:
            d = json.load(f)
        return {k: v for k, v in d.items() if isinstance(v, str) and v.strip()} if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


ART_ARCH = re.compile(r"^(.+?)-(?:\d{8}-\d{4}|import)$")  # 보관 폴더 이름 → 방 키(키-날짜-시각, import_events 의 키-import)


def _art_msg_lines(o):
    """방 메시지 한 줄(dict)에서 링크를 찾을 글: 본문 줄들 + link 필드(import_events 가 만든 보고 링크)."""
    return [x for x in str(o.get("text") or "").splitlines() + [str(o.get("link") or "")] if "claude.ai/artifact/" in x]


def art_first_rooms():
    """모든 방(살아 있는 방 + _archive)의 사용자 글이 아닌 메시지에서 Artifact 마다 처음 언급한 방 키. 처음 올린 방 = 만든 방."""
    first = {}  # id → (시각, 방 키)
    arch = os.path.join(store.ROOMS, "_archive")
    tops = []
    for base, isarch in ((store.ROOMS, False), (arch, True)):
        try:
            names = os.listdir(base)
        except OSError:
            continue
        for d in names:
            if d.startswith(".") or d == "_archive":
                continue
            m = ART_ARCH.match(d) if isarch else None
            tops.append((os.path.join(base, d), store.resolve(m.group(1) if m else d)))
    for top, key in tops:
        for dp, dns, fns in os.walk(top):
            dns[:] = [x for x in dns if not x.startswith(".") and x not in ("captures", "files", "att")]
            if "messages.jsonl" not in fns:
                continue
            try:
                with open(os.path.join(dp, "messages.jsonl"), encoding="utf-8", errors="replace") as f:
                    lines = [ln for ln in f if "claude.ai/artifact/" in ln]
            except OSError:
                continue
            for ln in lines:
                try:
                    o = json.loads(ln)
                    t = datetime.fromisoformat(o["ts"]).timestamp()
                except (ValueError, KeyError, TypeError):
                    continue
                if o.get("role") == "user" or o.get("from") == "user":
                    continue
                for x in _art_msg_lines(o):
                    for m in ART_RE.finditer(x):
                        if m.group(1) not in first or t < first[m.group(1)][0]:
                            first[m.group(1)] = (t, key)
    return {k: v[1] for k, v in first.items()}


def room_art_files(key):
    """방이 만든 Artifact 를 찾을 파일: 그 방(합쳐진 옛 키 포함)과 같은 키의 보관(_archive) 폴더의 messages.jsonl·md·log·txt.
    사용자가 올린 파일(files/·att/)·캡처·백업·chat-*-q.md(다른 대화 요약)는 뺀다."""
    key = store.resolve(key)
    names = {key} | {k for k in store.aliases() if store.resolve(k) == key}
    arch = os.path.join(store.ROOMS, "_archive")
    dirs = [os.path.join(store.ROOMS, n) for n in names]
    try:
        dirs += [os.path.join(arch, d) for d in os.listdir(arch)
                 if (m := ART_ARCH.match(d)) and m.group(1) in names]
    except OSError:
        pass
    out = []
    for top in dirs:
        for dp, dns, fns in os.walk(top):
            dns[:] = [x for x in dns if not x.startswith(".") and x not in ("captures", "files", "att") and "backup" not in x]
            out += [os.path.join(dp, f) for f in fns if (f == "messages.jsonl" or f.endswith((".md", ".log", ".txt")))
                    and "backup" not in f and not re.match(r"chat-.*-q\.md$", f)]
    return out


def scan_artifacts(key):
    """그 방이 만든 claude.ai/artifact 링크: 방 메시지 중 사용자 글이 아닌 것(에이전트·master·시스템)과 방 폴더 문서.
    다른 방 메시지에서 먼저 나온 링크(참고·안내로 다시 붙인 것)는 뺀다. 중복 제거, 최근 언급 순."""
    found = {}
    key = store.resolve(key)
    first = art_first_rooms()
    roots = room_art_files(key)
    nowdt = store.now()

    def when(y, mo, d, h=0, mi=0):
        """날짜 조각 → 시각. 연도가 없으면 올해(미래면 작년). 잘못된 값이면 None."""
        try:
            dt = datetime(int(y or nowdt.year), int(mo), int(d), int(h or 0), int(mi or 0), tzinfo=store.KST)
        except ValueError:
            return None
        return dt.replace(year=dt.year - 1) if not y and dt > nowdt else dt
    for p in roots:
        try:
            if os.path.getsize(p) > 20_000_000:
                continue
            mtime = os.path.getmtime(p)
            with open(p, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        if "claude.ai/artifact/" not in text:
            continue
        rel = os.path.relpath(p, store.ROOMS)
        rm = os.path.basename(p) == "messages.jsonl"
        pm = ART_PATH_DT.search(rel)
        base_t = (when(*pm.groups()) or datetime.fromtimestamp(mtime, store.KST)).timestamp() if pm else mtime
        rel = "방 메시지" if rm else re.sub(r"^(?:_archive/)?[^/]+/", "", rel)
        items = []  # (시각, 줄)
        if rm:
            for ln in text.splitlines():
                if "claude.ai/artifact/" not in ln:
                    continue
                try:
                    o = json.loads(ln)
                    t = datetime.fromisoformat(o["ts"]).timestamp()
                except (ValueError, KeyError, TypeError):
                    continue
                if o.get("role") == "user" or o.get("from") == "user":  # 사용자가 붙여 넣은 링크는 방이 만든 것이 아님
                    continue
                body = str(o.get("text") or "").splitlines() + [str(o.get("link") or "")]
                items += [(t, x, pv) for x, pv in _art_with_prev(body)]
        else:
            for ln, pv in _art_with_prev(text.splitlines()):
                # 언급 시각: 줄 맨 앞 날짜 → 파일 이름 날짜 → 파일 수정 시각
                m = ART_LINE_DT.match(ln)
                dt = when(*m.groups()) if m else None
                items.append((dt.timestamp() if dt else base_t, ln, pv))
        for t, ln, pv in items:
            for m in ART_RE.finditer(ln):
                if first.get(m.group(1), key) != key:  # 다른 방이 먼저 올린 것
                    continue
                aid, (label, ismd) = m.group(1), _art_label(ln, m.start(), m.end())
                # 순위: 3 = 링크 글자·따옴표 이름·「<이름> Artifact를 만들었습니다」(링크 줄 → 앞 줄), 0 = 앞뒤 구절
                strong = _art_strong(ln[:m.start()], near_end=True) or _art_strong(pv, near_end=not ln[:m.start()].strip())
                if ismd:
                    prio = 3
                elif strong:
                    label, prio = strong, 3
                else:
                    prio = 0
                a = found.setdefault(aid, {"id": aid, "url": "https://claude.ai/artifact/" + aid, "labels": {},
                                           "t": 0, "src": "", "ctx": "", "n": 0})
                a["n"] += 1
                if t >= a["t"]:
                    a.update(t=t, src=rel, ctx=re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", ln)).strip()[:160])
                if label:  # 제목 후보: [순위, 나온 횟수, 마지막 시각]
                    c = a["labels"].setdefault(label, [prio, 0, t])
                    c[0], c[1], c[2] = max(c[0], prio), c[1] + 1, max(c[2], t)
    out = sorted(found.values(), key=lambda a: -a["t"])
    cache = _art_title_cache()
    for a in out:
        a["when"] = datetime.fromtimestamp(a.pop("t"), store.KST).strftime("%m-%d %H:%M")
        labels = a.pop("labels")
        # 제목: 실제 Artifact 제목(캐시) → 순위 높은 것(링크 글자·따옴표 이름) → 많이 나온 것 → 최근 것
        a["title"] = cache.get(a["id"]) or (max(labels, key=lambda k: tuple(labels[k])) if labels else a["id"])
    return out


def list_artifacts(key):
    """버튼 누를 때마다 스캔(방금 올라온 링크도 바로 보이게 캐시 없음)."""
    with ART_LOCK:
        return scan_artifacts(key)


class H(BaseHTTPRequestHandler):
    ALLOWED = HOSTS  # Host 검사 목록. https 쪽(HS)은 TLS_HOSTS
    TLS = False

    def _gate(self, path, q):
        """접속 허용 검사. 막으면 응답을 보내고 False. loopback 은 토큰 없이, Tailscale·터널은 토큰(?t= 또는 쿠키), 나머지 403."""
        self._cookie = None
        try:
            ip = ipaddress.ip_address(self.client_address[0])
        except ValueError:
            ip = None
        tunnel = self._via_tunnel()
        if ip is not None and ip.is_loopback and not tunnel:
            return True
        if ip is None or not (ip.is_loopback or (TAILNET is not None and ip in TAILNET)):
            self._send(403, "forbidden", "text/plain")
            return False
        if path in PUBLIC and not tunnel:  # 홈 화면 아이콘·manifest: 폰 OS 가 쿠키 없이 가져갈 수 있음(터널은 예외 없음)
            return True
        jar = {}
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            jar[k] = v
        if hmac.compare_digest(jar.get(COOKIE, "").encode(), TOKEN.encode()):  # 바이트 비교: 비ASCII 값도 예외 없이 거부
            return True
        t = (q.get("t") or [""])[0]
        if hmac.compare_digest(t.encode(), TOKEN.encode()) or (t and pair_code_ok(t)):
            https = self.TLS or tunnel  # 터널 요청이면 바깥 프로토콜 헤더와 상관없이 항상 Secure
            self._cookie = f"{COOKIE}={TOKEN}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax" + ("; Secure" if https else "")
            return True
        self._send(401, "unauthorized", "text/plain")
        return False

    def _via_tunnel(self):
        """터널·프록시를 거친 요청이면 True: 프록시 헤더가 하나라도 있거나 Host 가 터널 주소."""
        names = {k.lower() for k in self.headers.keys()}
        return (any(h in names for h in PROXY_HEADERS) or any(n.startswith(PROXY_PREFIXES) for n in names)
                or tunnel_host(self.headers.get("Host", "")))

    def _host_ok(self):
        h = self.headers.get("Host", "")
        return h in self.ALLOWED or tunnel_host(h)

    def _send(self, code, body, ctype="text/html; charset=utf-8", headers=None, csp=CSP):
        b = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        if getattr(self, "_cookie", None):
            self.send_header("Set-Cookie", self._cookie)
        self.send_header("Content-Type", ctype)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", csp)
        self.end_headers()
        self.wfile.write(b)

    def _json(self, code, obj):
        return self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

    def _file(self, p, ctype=None):
        with open(p, "rb") as f:
            return self._send(200, f.read(), ctype or mimetypes.guess_type(p)[0] or "application/octet-stream")

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, "forbidden", "text/plain")
        u = urllib.parse.urlsplit(self.path)
        path, q = u.path, urllib.parse.parse_qs(u.query)
        if not self._gate(path, q):
            return
        if path in STATIC:
            p = os.path.join(HERE, STATIC[path])
            ct = {"js": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8", "html": "text/html; charset=utf-8", "png": "image/png",
                  "webmanifest": "application/manifest+json; charset=utf-8"}[p.rsplit(".", 1)[1]]
            return self._file(p, ct)
        if path == "/ca.pem":  # 다른 기기에 설치할 루트 인증서(공개용)
            if not os.path.isfile(CA_PEM):
                return self._send(404, "not found", "text/plain")
            return self._file(CA_PEM, "application/x-x509-ca-cert")
        if path == "/api/config":  # 화면이 쓰는 설정(비밀값 없음)
            return self._json(200, {"root": store.ROOT, "roomsRel": os.path.relpath(store.ROOMS, store.ROOT) + "/",
                                    "master": store.MASTER, "mode": "orca" if config.ORCA_ON else "tmux", "jiraSite": JIRA_SITE, "jiraTargets": JIRA_TARGETS,
                                    "docDirs": [d for d in (os.path.relpath(p, store.ROOT) for p in FILE_ROOTS) if not d.startswith(".")],  # 글 속 경로 링크 대상
                                    "version": at.VERSION, "update": UPDATE["latest"], "updateCmd": os.path.join(HERE, "update.ps1" if config.WIN else "update.sh"),
                                    "voice": sys.platform == "darwin", "runner": runner.NAME})  # 음성 입력은 맥에서만(whisper Metal)
        if path == "/api/rooms":
            rooms, sess = with_avatars(store.list_rooms()), sessions.room_sessions()  # sess: 그 방의 실제 켜진 세션(5초 캐시)
            for r in rooms:
                r["card"] = sessions.card(r, sess.get(r["key"], []))  # 방 카드 한 장: 지금 하는 일 한 줄 · 진행중 n%
                r.pop("reports", None), r.pop("now", None)  # 카드 계산용(화면엔 안 보냄)
            return self._json(200, {"rooms": rooms, "now": store.now().isoformat(timespec="seconds"), "nowTs": int(time.time())})
        m = re.match(r"^/api/rooms/([^/]+)/(messages|docs)$", path)
        if m:
            key = urllib.parse.unquote(m.group(1))
            if not store.KEY_RE.match(key) or not os.path.isdir(store.room_dir(key)):
                return self._json(404, {"code": "no_room"})
            if m.group(2) == "docs":
                return self._json(200, {"docs": room_docs(key)})
            info = store.room_info(key) or {}
            by = {x["id"]: x for x in store.messages(key)}
            typing = [dict(t, text=store.snippet(by[t["id"]], 120), image=(by[t["id"]].get("images") or [None])[0])
                      for t in store.typing(key) if t["id"] in by]
            if key == "_master":
                info = dict(info, watchers=master_watchers())
            return self._json(200, {"room": dict(info, alive=agent_alive(key), sessionAlive=session_alive(key, info), dir=os.path.relpath(store.room_dir(key), store.ROOT), notice=store.notice(key)),
                                    "messages": store.fold(key), "typing": typing})
        if path == "/api/push/key":  # Web Push: 브라우저 구독용 VAPID 공개키
            try:
                return self._json(200, {"key": webpush.public_key()})
            except Exception:
                return self._json(503, {"code": "push_off"})
        if path == "/api/skills":
            return self._json(200, {"skills": list_skills()})
        if path == "/api/artifacts":
            key = (q.get("room") or [""])[0]
            if not store.KEY_RE.match(key):
                return self._json(400, {"error": "room 키가 필요합니다"})
            return self._json(200, {"artifacts": list_artifacts(key)})
        if path == "/api/repos":
            try:
                if not config.ORCA_ON:
                    raise RuntimeError("orca off")
                out = subprocess.run([config.ORCA_BIN, "repo", "list", "--json"], capture_output=True, text=True, timeout=20).stdout
                names = [r["displayName"] if "displayName" in r else r.get("name") for r in json.loads(out)["result"]["repos"]]
            except Exception:
                names = config.get("repos", [])  # Orca 가 없을 때 [+ 추가] 화면의 레포 목록
            return self._json(200, {"repos": [n for n in names if n and n != os.path.basename(store.ROOT)]})
        m = re.match(r"^/api/jira/([^/]+)$", path)
        if m:
            key, c = m.group(1), jira_conf()
            if not JIRA_KEY_RE.match(key):
                return self._json(400, {"code": "bad_key"})
            if not c:
                return self._json(200, {"configured": False, "url": f"{JIRA_SITE}/browse/{key}" if JIRA_SITE else None})
            try:
                return self._json(200, {"configured": True, "url": f"{c['JIRA_SITE']}/browse/{key}", "status": jira_status(c, key)})
            except Exception as e:
                return self._json(502, {"code": "jira_error", "detail": str(e)[:200]})
        if path == "/api/capture/latest":
            p = latest_shot()
            if not p:
                return self._json(404, {"code": "no_capture"})
            return self._file(p, IMG_TYPES[os.path.splitext(p)[1].lower()])
        m = re.match(r"^/att/([^/]+)/att/([\w.\-]+)$", path)
        if m and store.KEY_RE.match(m.group(1)):
            p = os.path.join(store.room_dir(m.group(1)), "att", m.group(2))
            ext = os.path.splitext(p)[1].lower()
            if ext in IMG_TYPES and os.path.isfile(p):
                return self._file(p, IMG_TYPES[ext])
            return self._send(404, "not found", "text/plain")
        m = re.match(r"^/att/([^/]+)/files/([^/]+)$", path)
        if m and store.KEY_RE.match(m.group(1)):
            name = urllib.parse.unquote(m.group(2))
            fdir = os.path.realpath(os.path.join(store.room_dir(m.group(1)), "files"))
            p = os.path.realpath(os.path.join(fdir, name))
            if os.path.dirname(p) != fdir or not os.path.isfile(p):
                return self._send(404, "not found", "text/plain")
            ext = os.path.splitext(p)[1].lower()
            dl = q.get("dl", ["0"])[0] == "1" or ext not in INLINE_TYPES
            shown = re.sub(r"^\d{8}-\d{6}-\d+-", "", name)
            disp = ("attachment" if dl else "inline") + "; filename*=UTF-8''" + urllib.parse.quote(shown)
            with open(p, "rb") as f:
                return self._send(200, f.read(), "application/octet-stream" if dl else INLINE_TYPES[ext], {"Content-Disposition": disp})
        m = re.match(r"^/avatar/([^/]+)$", path)
        if m:
            name = urllib.parse.unquote(m.group(1))
            if name in avatar_files():
                return self._file(os.path.join(AVATAR_DIR, name), IMG_TYPES[os.path.splitext(name)[1].lower()])
            return self._send(404, "not found", "text/plain")
        if path.startswith("/file/"):
            p = os.path.realpath(os.path.join(store.ROOT, urllib.parse.unquote(path[6:])))
            if not any(p.startswith(r + os.sep) for r in FILE_ROOTS) or not os.path.isfile(p):
                return self._send(404, "not found", "text/plain")
            ext = os.path.splitext(p)[1].lower()
            return self._file(p, IMG_TYPES.get(ext) or "text/plain; charset=utf-8")
        if path.startswith("/view/"):  # 문서 칸 HTML 웹뷰: 방 폴더 안 .html 만
            p = os.path.realpath(os.path.join(store.ROOT, urllib.parse.unquote(path[6:])))
            if not p.startswith(os.path.realpath(store.ROOMS) + os.sep) or not p.lower().endswith(HTML_EXT) or not os.path.isfile(p):
                return self._send(404, "not found", "text/plain")
            with open(p, "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8", csp=VIEW_CSP)
        if path == "/img":
            p = os.path.realpath(q.get("p", [""])[0])
            ext = os.path.splitext(p)[1].lower()
            if ext in IMG_TYPES and any(p.startswith(r + os.sep) for r in IMG_ROOTS) and os.path.isfile(p):
                return self._file(p, IMG_TYPES[ext])
            return self._send(404, "not found", "text/plain")
        return self._send(404, "not found", "text/plain")

    def do_POST(self):
        if not self._host_ok():
            return self._json(403, {"code": "forbidden"})
        if not self._gate(None, {}):  # POST 는 ?t= 로 쿠키를 받지 않음(쿠키만)
            return
        origin = self.headers.get("Origin")
        o = urllib.parse.urlsplit(origin).netloc if origin else None
        if self._via_tunnel():  # 터널 요청은 Origin 필수, 그리고 Host 와 같아야 함(Origin 없는 POST 로 카드 허용 차단)
            if not o or o != self.headers.get("Host", ""):
                return self._json(403, {"code": "forbidden_origin"})
        elif origin and o not in self.ALLOWED:
            return self._json(403, {"code": "forbidden_origin"})
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return self._json(415, {"code": "json_only"})
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > MAX_BODY:
            return self._json(400, {"code": "bad_size"})
        try:
            body = json.loads(self.rfile.read(n).decode("utf-8"))
            assert isinstance(body, dict)
        except Exception:
            return self._json(400, {"code": "bad_json"})
        path = urllib.parse.urlsplit(self.path).path
        try:
            return self.route(path, body)
        except ValueError as e:
            return self._json(400, {"code": str(e)})

    def tmux_missing(self):
        """Orca 없이 쓰는데 tmux 가 없으면 쉬운 안내(409)를 보내고 True."""
        try:
            runner.check()
            return False
        except runner.Missing as e:
            self._json(409, {"code": "tmux_missing", "detail": str(e)})
            return True

    def route(self, path, body):
        if path == "/api/push/subscribe":
            webpush.add_sub(body.get("sub"))
            return self._json(200, {"ok": True})
        if path == "/api/rooms":
            title = clean(body.get("title"), 120)
            key = clean(body.get("key"), 30).upper()
            repos = [clean(r, 60) for r in body.get("repos") or [] if isinstance(r, str)][:10]
            if not title:
                return self._json(400, {"code": "title_required"})
            if not config.ORCA_ON:  # Orca 없이: 키가 없어도 방을 만들고 담당 에이전트를 바로 띄운다(tmux)
                if key and not re.match(r"^[A-Z][A-Z0-9]+-\d+$", key):
                    return self._json(400, {"code": "bad_key"})
                if key and os.path.isdir(store.room_dir(key)):
                    return self._json(200, {"ok": True, "key": key, "existed": True})
                if self.tmux_missing():
                    return
                key, made = at.create_room(title, key or None, repos, agent=False)
                if made:
                    start_launch(key)
                return self._json(200, {"ok": True, "key": key, "existed": not made, "launched": made})
            if not key:  # 티켓 없음 → master 방에서 먼저 논의(사용자 결정)
                m = store.post("_master", {"from": "user", "role": "user", "type": "TEXT",
                                           "text": f"새 작업 논의 요청 — 「{title}」(티켓 없음, 레포: {', '.join(repos) or '-'}). 방을 만들기 전에 범위를 같이 정해 줘. 정해지면 at.py create 로 방을 만들 것.", "kind": "new-task"})
                bridge_user("_master", m, {})
                return self._json(200, {"ok": True, "redirect": "_master"})
            if not re.match(r"^[A-Z][A-Z0-9]+-\d+$", key):
                return self._json(400, {"code": "bad_key"})
            if os.path.isdir(store.room_dir(key)):
                return self._json(200, {"ok": True, "key": key, "existed": True})
            at.create_room(title, key, repos, agent="request")  # 에이전트는 master 가 at.py launch 로(화면은 요청만)
            return self._json(200, {"ok": True, "key": key, "requested": True})
        if path == "/api/transcribe":  # 음성 입력: {audio: base64} → {text}. 글은 화면이 입력창에 넣기만 함(자동 전송 없음)
            try:
                data = base64.b64decode(body.get("audio") or "", validate=True)
            except Exception:
                return self._json(400, {"code": "bad_audio"})
            if not data:
                return self._json(400, {"code": "bad_audio"})
            if len(data) > MAX_AUDIO:
                return self._json(400, {"code": "audio_too_big"})
            try:
                return self._json(200, {"ok": True, "text": transcribe(data)})
            except subprocess.TimeoutExpired:
                return self._json(500, {"code": "stt_failed"})
            except ValueError as e:
                return self._json({"stt_unavailable": 503, "stt_busy": 503, "stt_failed": 500}.get(str(e), 400), {"code": str(e)})
        if path == "/api/open-url":  # Artifact 목록 「Chrome에서 열기」: 서버가 도는 맥의 Chrome으로 연다 — claude.ai 주소만, 셸 없이 인자 목록으로
            url = body.get("url")
            if not isinstance(url, str) or len(url) > 500 or not OPEN_URL_RE.fullmatch(url):
                return self._json(400, {"code": "bad_url"})
            u = urllib.parse.urlsplit(url)
            if u.scheme != "https" or u.netloc != "claude.ai":
                return self._json(400, {"code": "bad_url"})
            opener = os.environ.get("AGENTTALK_OPEN_BIN") or ("/usr/bin/open" if sys.platform == "darwin" else "")
            if not opener:  # 맥이 아니면 기본 브라우저(webbrowser), 그것도 안 되면 화면이 새 탭으로 연다
                import webbrowser
                return self._json(200, {"ok": True}) if webbrowser.open(url) else self._json(501, {"code": "no_opener"})
            if not os.path.exists(opener):
                return self._json(501, {"code": "no_opener"})
            try:
                r = subprocess.run([opener, "-a", "Google Chrome", url], capture_output=True, text=True, timeout=15)
            except (OSError, subprocess.TimeoutExpired):
                return self._json(500, {"code": "open_failed"})
            if r.returncode != 0:
                return self._json(500, {"code": "open_failed"})
            return self._json(200, {"ok": True})
        if path == "/api/todo":
            return self._json(200, dict(ok=True, **add_todo(body.get("text"), body.get("room"))))
        if path == "/api/doc/toggle":
            try:
                return self._json(200, dict(ok=True, **toggle_task(body.get("path"), body.get("idx"), bool(body.get("checked")), body.get("line"))))
            except LookupError:
                return self._json(404, {"code": "not_found"})
            except ValueError as e:
                return self._json(409 if str(e) == "conflict" else 400, {"code": str(e)})
        m = re.match(r"^/api/jira/([^/]+)/transition$", path)
        if m:
            key, target, c = m.group(1), body.get("to"), jira_conf()
            if not JIRA_KEY_RE.match(key) or target not in JIRA_TARGETS:
                return self._json(400, {"code": "bad_request"})
            if not c:
                return self._json(409, {"code": "jira_token_missing"})
            try:
                dry = os.environ.get("AGENTTALK_JIRA_DRYRUN") == "1"  # 시험용: POST 없이 transition 조회까지만
                return self._json(200, dict(ok=True, **jira_transition(c, key, target, dry)))
            except ValueError as e:
                return self._json(409, {"code": str(e)})
            except Exception as e:
                return self._json(502, {"code": "jira_error", "detail": str(e)[:200]})
        if path == "/api/master/rewatch":  # [감시 켜기]: 두 감시가 다 켜져 있으면 보내지 않음, 1분 연타 방지는 at.master_rewatch
            if all(w["on"] for w in master_watchers()):
                return self._json(409, {"code": "already_on"})
            try:
                h = at.master_rewatch()
            except runner.Missing as e:
                return self._json(409, {"code": "tmux_missing", "detail": str(e)})
            except (RuntimeError, subprocess.TimeoutExpired) as e:
                return self._json(502, {"code": "send_failed", "detail": str(e)[:200]})
            if h == "skip":
                return self._json(429, {"code": "too_soon"})
            if not h:
                return self._json(404, {"code": "no_master_terminal"})
            return self._json(200, {"ok": True})
        m = re.match(r"^/api/rooms/([^/]+)/(messages|resolve|read|leave|launch|pin|stop|notice)$", path)
        if not m:
            return self._json(404, {"code": "not_found"})
        key, act = urllib.parse.unquote(m.group(1)), m.group(2)
        if not store.KEY_RE.match(key) or not os.path.isdir(store.room_dir(key)):
            return self._json(404, {"code": "no_room"})
        if act == "read":
            store.mark_read(key)
            return self._json(200, {"ok": True})
        if act == "pin":
            if key in store.FIXED:
                return self._json(403, {"code": "fixed_room"})
            store.update_room(key, pinned=bool(body.get("pinned")))
            return self._json(200, {"ok": True})
        if act == "notice":  # 방 공지: {"id": 글 id} 고정(있던 공지는 바뀜), {"clear": true, "id": 지금 공지 id} 해제. 화면에서 고정한 사람은 사용자
            if body.get("clear"):
                try:
                    return self._json(200, {"ok": True, "cleared": store.clear_notice(key, str(body.get("id") or ""))})
                except ValueError as e:
                    return self._json(409, {"code": str(e)})
            return self._json(200, {"ok": True, "notice": store.set_notice(key, str(body.get("id") or ""), "user")})
        if act == "leave":
            if key in store.FIXED:
                return self._json(403, {"code": "fixed_room"})
            store.update_room(key, agent={"state": "leaving"})
            bg(lambda: at.leave(key), key, "방 나가기")
            return self._json(200, {"ok": True})
        if act == "launch":  # 바로 띄우지 않고 _master 방에 생성 요청 한 줄만(실제 launch 는 master 전용)
            if key in store.FIXED:
                return self._json(403, {"code": "fixed_room"})
            if not config.ORCA_ON:  # Orca 없이: [에이전트 만들기]가 tmux 로 바로 띄운다
                if self.tmux_missing():
                    return
                code = start_launch(key)
                if code:
                    return self._json(409, {"code": code})
                return self._json(200, {"ok": True, "launched": True})
            return self._json(200, {"ok": True, "requested": at.request_agent(key, "화면 [에이전트 생성 요청]")})
        ms = store.messages(key)
        by = {x["id"]: x for x in ms}
        if act == "stop":  # 「답장 입력중」 X: 입력중 해제 + 중단 글(watch 에 [중단 요청]) + 티켓 에이전트면 터미널 인터럽트
            ref = str(body.get("id") or "")
            if ref not in {t["id"] for t in store.typing(key)}:
                return self._json(409, {"code": "not_typing"})
            who = owner(key)
            store.clear_typing(key, ref)
            saved = store.post(key, {"from": "user", "role": "user", "type": "TEXT", "kind": "stop", "stopRef": ref, "replyTo": ref,
                                     "text": f"사용자가 이 답변 작업을 중단함 (re: {ref})"})
            bridge_user(key, saved, by)
            if who == key:  # 티켓 에이전트(그 방 전용 세션)만 실제로 끊는다. master·고정 방 담당은 글로만
                def intr():
                    if at.interrupt_agent(key, ref) is None:
                        store.post(key, {"from": "system", "role": "system", "type": "TEXT", "text": "중단: 에이전트 터미널을 못 찾아 중단 글만 남김"})
                bg(intr, key, "에이전트 중단")
            return self._json(200, {"ok": True, "id": saved["id"], "interrupt": who == key})
        if act == "messages":
            text = str(body.get("text") or "").strip()[:20000]
            imgs = body.get("images") or []
            files = body.get("files") or []
            if not text and not imgs and not files:
                return self._json(400, {"code": "empty"})
            msg = {"from": "user", "role": "user", "type": "TEXT", "text": text}
            rt = str(body.get("replyTo") or "")
            if rt:
                if rt not in by:
                    return self._json(400, {"code": "bad_reply"})
                msg["replyTo"] = rt
            if imgs:
                msg["images"] = save_images(key, imgs)
            if files:
                msg["files"] = save_files(key, files)
            saved = store.post(key, msg)
            try:  # 글이 올라오는 순간 담당 이름으로 「답장 입력중」(담당이 post 하면 해제, 10분 지나면 자동 해제)
                store.set_typing(key, [saved["id"]], owner(key))
            except OSError:
                pass
            bridge_user(key, saved, by)
            if not config.ORCA_ON and ((store.room_info(key) or {}).get("agent") or {}).get("cli", runner.CLI) != "codex":  # codex 는 codex_loop 가 넣어 준다
                threading.Thread(target=nudge_watch, args=(key, saved["id"]), daemon=True).start()
            info = store.room_info(key) or {}
            if not key.startswith("_") and (info.get("agent") or {}).get("state") in ("none", None) and info.get("source") == "jira":
                at.request_agent(key, "Jira 자동 개설 방 첫 글")  # 바로 띄우지 않고 master 방에 생성 요청
            return self._json(200, {"ok": True, "id": saved["id"]})
        if act == "resolve":
            ref = str(body.get("ref") or "")
            d = by.get(ref)
            if not d or d["type"] != "DECISION":
                return self._json(404, {"code": "no_decision"})
            if any(x["type"] == "RESOLVE" and x.get("ref") == ref and store.resolves(x, d) for x in ms):
                return self._json(409, {"code": "already_resolved"})
            result = body.get("result")
            if result not in ("APPROVED", "REJECTED"):
                return self._json(400, {"code": "bad_result"})
            r = {"from": "user", "role": "user", "type": "RESOLVE", "ref": ref, "result": result}
            keys = [o.get("key") for o in d.get("options") or []]
            chs = body.get("choices")
            if d.get("multi") and result == "APPROVED" and chs is not None:  # 중복 선택 결정: 고른 것 모두
                if not isinstance(chs, list) or not chs or any(str(c) not in keys for c in chs):
                    return self._json(400, {"code": "bad_choice"})
                r["choices"] = [k for k in keys if k in {str(c) for c in chs}]  # 선택지 순서대로
            ch = str(body.get("choice") or "")
            if ch and not r.get("choices"):
                if ch not in [o.get("key") for o in d.get("options") or []]:
                    return self._json(400, {"code": "bad_choice"})
                r["choice"] = ch
            if body.get("note"):
                r["note"] = str(body["note"])[:2000]
            saved = store.post(key, r)
            bridge_user(key, saved, by)
            return self._json(200, {"ok": True, "id": saved["id"]})

    def log_message(self, fmt, *args):
        if os.environ.get("AGENTTALK_QUIET") != "1":
            sys.stderr.write("%s %s\n" % (datetime.now().strftime("%m-%d %H:%M:%S"), re.sub(r"([?&]t=)[^&\s\"]+", r"\1***", fmt % args)))


def push_worthy(m):
    """화면 app.js notifWorthy 와 같은 조건(fold 결과 기준: toAgent 글은 이미 빠짐, quote 붙음)."""
    if m.get("role") != "agent" or m.get("toAgent"):
        return False
    return m.get("type") in ("DECISION", "QUESTION") or bool(m.get("done")) or (m.get("quote") or {}).get("role") == "user"


def push_payload(key, info, m):
    """화면 sysNotify 와 같은 제목·본문."""
    label = {"DECISION": "🔴 결정 필요", "QUESTION": "❓ 질문"}.get(m["type"]) or ("✅ 완료" if m.get("done") else "💬 답장")
    title = f"{label} · {info.get('title', key) if info.get('fixed') else key}"
    text = (m.get("title") or m.get("text")) if m["type"] == "DECISION" else m.get("text")
    first = next((x.strip() for x in (text or "").split("\n") if x.strip()), "")
    return {"title": title, "body": first[:120], "tag": m["id"], "key": key}


def push_loop():
    """방 messages.jsonl 이 바뀌면(at.py 등 다른 프로세스가 쓴 글 포함) 새 알림 대상 글을 Web Push 로 보낸다.
    글 저장과 따로 도는 스레드라 전송이 느리거나 실패해도 글 저장은 막히지 않는다. 시작 때 있던 글은 보내지 않는다."""
    seen, sig = {}, {}
    sent = set()  # 방과 무관한 보낸 글 id(합치기로 다른 방에 다시 들어와도 한 번만). 10분 지난 id 는 어차피 안 보내므로 그때 지움
    start = None  # 서버 시작 때 있던 방: 처음 읽을 때(실패하면 다음 성공 때) 기준만 잡는다
    while True:
        try:
            keys = os.listdir(store.ROOMS) if os.path.isdir(store.ROOMS) else []
        except OSError:
            keys = []
        if start is None:
            start = set(keys)
        fresh = store.new_id(store.now() - timedelta(minutes=10))  # 이보다 오래된 id 는 합치기·이전·백업 복원으로 다시 들어온 옛 글
        sent = {i for i in sent if i > fresh}
        for k in keys:
            if not store.KEY_RE.match(k):
                continue
            try:  # 한 방 오류가 다른 방·첫 기준 잡기를 망치지 않게 방마다
                p = os.path.join(store.ROOMS, k, "messages.jsonl")
                try:
                    st = os.stat(p)
                except OSError:  # 글 파일이 아직 없는 방: 시작 때 있던 방이면 빈 기준을 잡아 첫 글부터 보냄
                    if k in start and k not in seen:
                        seen[k] = set()
                    continue
                s = (st.st_mtime_ns, st.st_size)
                if sig.get(k) == s:
                    continue
                ms = store.fold(k)
                sig[k] = s
                base = k not in seen and k in start  # 시작 때 있던 방의 첫 읽기: 기준만(새로 생긴 방은 글 전부가 새 글)
                old = seen.get(k, set())  # 본 글 id 집합(같은 초에 올라온 글은 id 순서가 올린 순서와 다를 수 있어 최댓값 비교를 쓰지 않음)
                seen[k] = {m["id"] for m in ms}
                if base:
                    continue
                new = [m for m in ms if m["id"] not in old and m["id"] not in sent and m["id"] > fresh and push_worthy(m)]
                sent.update(m["id"] for m in new)
                if new:
                    info = store.room_info(k) or {}
                    data = [push_payload(k, info, m) for m in new]
                    threading.Thread(target=lambda d=data: [webpush.send_all(x) for x in d], daemon=True).start()
            except Exception as e:
                sys.stderr.write(f"push 오류({k}): {e}\n")
        time.sleep(2)


def jira_loop():
    """Orca Jira 연결이 있으면 5분마다 내 진행 중 티켓(jira.jql)으로 방(에이전트 없이) 만들기."""
    while True:
        try:
            c = subprocess.run([config.ORCA_BIN, "jira", "connection", "--json"], capture_output=True, text=True, timeout=30)
            conns = (json.loads(c.stdout or "{}").get("result") or {}).get("connections") or []
            if conns:
                r = subprocess.run([config.ORCA_BIN, "jira", "search", JIRA_JQL, "--limit", "50", "--json"], capture_output=True, text=True, timeout=60)
                for it in (json.loads(r.stdout or "{}").get("result") or {}).get("issues") or []:
                    k, title = it.get("key"), (it.get("fields") or {}).get("summary") or it.get("summary") or it.get("key")
                    if k and re.match(r"^[A-Z][A-Z0-9]+-\d+$", k) and not os.path.isdir(store.room_dir(k)):
                        at.create_room(title, k, [], source="jira", agent="request")
        except Exception as e:
            sys.stderr.write(f"jira 오류: {e}\n")
        time.sleep(300)


if __name__ == "__main__":
    # 실제 포트(config port)는 config 의 방·보고 폴더로만 켠다. 시험 셸의 AGENTTALK_ROOMS 등을 물려받으면 빈 시험 폴더를 보여 주고 사용자 글이 거기로 샌다
    rp = lambda p: os.path.realpath(p) if p else ""
    real = {"방": (store.ROOMS, config.path("rooms_dir", "docs/rooms")), "보고": (store.EVENTS_DIR, config.path("events_dir"))}
    bad = [f"{n} 폴더 {got}" for n, (got, want) in real.items() if rp(got) != rp(want)]
    if PORT == int(config.get("port", 4900)) and bad:
        sys.exit("AgentTalk 시작 거부: 실제 포트는 config 폴더로만 켭니다 — " + ", ".join(bad) + ". 시험은 다른 AGENTTALK_PORT 로 띄우세요.")
    import signal

    def _bye(*_):  # stop.sh(SIGTERM) 때 띄워 둔 whisper-server 도 같이 끔(남으면 약 740MB 차지)
        _stt_lock.acquire(timeout=1)  # 막 띄우는 중이면 잠깐 기다렸다 같이 끔
        if _stt["p"] and _stt["p"].poll() is None:
            _stt["p"].terminate()
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, _bye)
    os.makedirs(store.ROOMS, exist_ok=True)
    for k, t in store.FIXED.items():
        store.ensure_room(k, t)
    if not config.ORCA_ON:
        welcome.seed()  # 처음 뜰 때(방이 비어 있을 때만) master 방 환영 글·예시 방(Orca 없이 쓰는 설치만)
    try:
        webpush.vapid()  # 처음 실행 때 VAPID 키 생성(state/vapid.json)
        threading.Thread(target=push_loop, daemon=True).start()
    except Exception as e:  # 키 파일이 깨졌으면 푸시만 끄고 서버는 켠다
        print(f"Web Push 끔: state/vapid.json 읽기 실패({type(e).__name__})", flush=True)
    if config.ORCA_ON and config.JIRA.get("auto_rooms") and os.environ.get("AGENTTALK_JIRA", "1") == "1":
        threading.Thread(target=jira_loop, daemon=True).start()
    threading.Thread(target=update_loop, daemon=True).start()
    if not config.ORCA_ON and runner.NAME == "tmux" and (runner.CODEX or tmux_agent.codex_bin()):  # codex 방(설정값 또는 at.py launch --cli codex)
        threading.Thread(target=codex_loop, daemon=True).start()
    print(f"AgentTalk v{at.VERSION}: http://localhost:{PORT}  방: {store.ROOMS}", flush=True)
    import socket, ssl

    class H6(ThreadingHTTPServer):
        address_family = socket.AF_INET6

    class HS(H):
        ALLOWED, TLS = TLS_HOSTS, True

    def serve(cls, addr, handler, ctx=None):
        srv = cls(addr, handler)
        if ctx:  # 핸드셰이크는 요청 스레드에서(느린 접속이 accept 를 막지 않게)
            srv.socket = ctx.wrap_socket(srv.socket, server_side=True, do_handshake_on_connect=False)
        threading.Thread(target=srv.serve_forever, daemon=True).start()

    try:
        serve(H6, ("::1", PORT), H)
    except OSError:
        pass
    if os.path.isfile(TLS_CERT) and os.path.isfile(TLS_KEY):
        ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        ctx.load_cert_chain(TLS_CERT, TLS_KEY)
        try:
            serve(H6, ("::1", TLS_PORT), HS, ctx)
        except OSError:
            pass
        serve(ThreadingHTTPServer, ("0.0.0.0", TLS_PORT), HS, ctx)
        print(f"AgentTalk https: https://{(EXTRA_HOSTS or ['localhost'])[0]}:{TLS_PORT}", flush=True)
    else:
        print("https 끔: state/tls/cert.pem·key.pem 없음", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()  # 폰(VPN) 접속용. 허용 대역은 H._gate 가 거른다
