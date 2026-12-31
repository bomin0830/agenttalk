"""Orca 없이(config orca.enabled=false) 에이전트(claude)를 tmux 세션으로 띄우고, 글 보내기·인터럽트·닫기를 한다.
세션 이름은 방 키 기반(agenttalk-<키>). tmux 가 없으면 TmuxMissing(쉬운 안내 문구)을 낸다 — 부르는 쪽은 죽지 않고 그 문구를 보여 준다.
세션은 AgentTalk 전용 tmux 서버(-L <tmux_socket>, 기본 agenttalk)에 띄운다. 사용자의 기본 tmux 서버·~/.tmux.conf 와 섞이지 않게
설정 파일 없이(-f /dev/null) 정리한 환경으로 서버를 시작한다. 예전 버전이 기본 서버에 띄운 agenttalk-* 세션도 찾아서 다룬다.
"""
import glob, os, re, shlex, shutil, subprocess, time
import config

SOCKET = str(config.get("tmux_socket") or "agenttalk")  # 한 컴퓨터에 설치가 둘 이상이면 서로 다르게

PREFIX = "agenttalk-"
MISSING = "tmux가 필요합니다: 터미널에서 brew install tmux 를 실행한 뒤 다시 눌러 주세요."  # 화면(버튼)용
MISSING_CLI = "tmux가 필요합니다: 터미널에서 brew install tmux 를 실행한 뒤 같은 명령을 다시 실행해 주세요."
# 처음 여는 폴더에서 claude 가 묻는 「이 폴더를 믿나요?」 화면. hook 이 있는 폴더는 기본 선택이 「No, exit」라
# 커서(❯)를 「Yes」 줄로 옮긴 뒤 Enter 한다
TRUST_RE = re.compile(r"trust (?:the files in )?this folder|Do you trust", re.I)
CURSOR_RE = re.compile(r"^\s*❯\s*(?:\d+\.\s*)?(.*)$", re.M)
WORKSPACE_RE = re.compile(r"Accessing workspace:\s*\n\s*(\S.*?)\s*$", re.M)
MARK = ".agenttalk-workspace"  # AgentTalk 가 만든 작업 폴더 표시(이 폴더만 신뢰 화면을 자동으로 넘긴다)
# 새 claude 에 넘길 환경변수는 아래 허용 목록만(env -i 와 같은 효과). 이 설치를 부른 Claude Code·터미널 앱의 세션 변수
# (CLAUDECODE·CLAUDE_CODE_*·앱 hook 토큰 등)와 tmux 서버에 물려 있던 변수는 지운다. 값은 명령줄에 쓰지 않는다(이름만 -u).
KEEP_EXACT = {"HOME", "USER", "LOGNAME", "SHELL", "LANG", "TMPDIR", "TERM", "COLORTERM", "TERM_PROGRAM", "TERM_PROGRAM_VERSION",
              "TMUX", "TMUX_PANE", "TMUX_TMPDIR", "SSH_AUTH_SOCK", "__CF_USER_TEXT_ENCODING", "CLAUDE_CONFIG_DIR", "AGENTTALK_CONFIG", "AGENTTALK_ROOMS",
              "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "no_proxy", "all_proxy",
              "NODE_EXTRA_CA_CERTS", "SSL_CERT_FILE", "CLOUD_ML_REGION", "GOOGLE_APPLICATION_CREDENTIALS",
              # 로그인·사용 방식(Bedrock·Vertex·OAuth 토큰)
              "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY", "CLAUDE_CODE_OAUTH_TOKEN",
              "CLAUDE_CODE_SKIP_BEDROCK_AUTH", "CLAUDE_CODE_SKIP_VERTEX_AUTH", "CLAUDE_CODE_SKIP_FOUNDRY_AUTH", "CLAUDE_CODE_API_KEY_HELPER_TTL_MS",
              # 회사 인증서·프록시 CA, 출력·시간 설정
              "REQUESTS_CA_BUNDLE", "SSL_CERT_DIR", "CURL_CA_BUNDLE", "NODE_OPTIONS",
              "MAX_THINKING_TOKENS", "CLAUDE_CODE_MAX_OUTPUT_TOKENS", "API_TIMEOUT_MS"}
# CLAUDE_CODE_CLIENT_*: mTLS 인증서·키·암호, DISABLE_*·CLAUDE_CODE_DISABLE_*: 원격 전송·자동 업데이트 끄기 등
KEEP_PREFIX = ("LC_", "ANTHROPIC_", "AWS_", "VERTEX_REGION_", "CLAUDE_CODE_CLIENT_", "DISABLE_", "CLAUDE_CODE_DISABLE_", "OPENAI_")
KEEP_EXACT |= {"CODEX_HOME"}  # Codex 로그인·설정 위치
KEEP_RE = re.compile(r"^BASH_\w*_TIMEOUT_MS$")
BASE_PATH = ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin")


class TmuxMissing(RuntimeError):
    pass


def tmux_bin():
    p = shutil.which("tmux") or next((x for x in ("/opt/homebrew/bin/tmux", "/usr/local/bin/tmux") if os.path.isfile(x)), None)
    if not p:
        raise TmuxMissing(MISSING)
    return p


def claude_bin():
    home = os.path.expanduser
    cand = [home("~/.local/bin/claude"), home("~/.claude/local/claude"), home("~/.npm-global/bin/claude"),
            *sorted(glob.glob(home("~/.nvm/versions/node/*/bin/claude")), reverse=True), "/opt/homebrew/bin/claude", "/usr/local/bin/claude"]
    return shutil.which("claude") or next((x for x in cand if os.path.isfile(x)), None)


def codex_bin():
    home = os.path.expanduser
    cand = [home("~/.local/bin/codex"), home("~/.npm-global/bin/codex"), *sorted(glob.glob(home("~/.nvm/versions/node/*/bin/codex")), reverse=True),
            "/opt/homebrew/bin/codex", "/usr/local/bin/codex"]
    return shutil.which("codex") or next((x for x in cand if os.path.isfile(x)), None)


# Codex(tmux 안의 codex TUI) 화면: 일하는 중 「Working (… • esc to interrupt)」, 승인 창 「Would you like to run the following command?」
CODEX_DIALOG_RE = re.compile(r"Would you like to |Press enter to confirm or esc to cancel")
CODEX_TRUST_RE = re.compile(r"Trust this folder\?")


def codex_dialog(s):
    return bool(CODEX_DIALOG_RE.search(s))


def codex_idle(s):
    """codex 입력창에서 기다리는 중인가(일하는 중·승인 창·신뢰 창 아님)."""
    return "›" in s and "esc to interrupt" not in s and not codex_dialog(s) and not CODEX_TRUST_RE.search(s)


def codex_cmd(cl, prompt, add_dirs=()):
    """Codex 실행 인자. 샌드박스 workspace-write(작업 폴더 + add_dirs 만 쓰기, 네트워크 막힘) + 승인 on-request
    (그 밖이 필요하면 codex 가 묻고, 서버가 방 [허용]/[거절] 카드로 넘긴다) — claude 를 기본 권한 모드로 띄우는 것과 맞춤."""
    args = [cl, "--sandbox", "workspace-write", "--ask-for-approval", "on-request",
            "--no-daemon"]  # 사용자의 다른 codex 와 공유 서버(daemon)를 같이 쓰지 않음(설정이 달라 「incompatible feature settings」 창이 뜸)
    for d in dict.fromkeys(x for x in add_dirs if x):
        args += ["--add-dir", d]
    return args + [prompt]


def accept_trust_codex(session, cwd, wait=20):
    """codex 의 「Trust this folder?」 화면: AgentTalk 가 만든 cwd(표시 파일 있음)일 때만 「1. Trust and continue」(기본 선택)로 넘긴다."""
    end = time.time() + wait
    real = os.path.realpath(cwd)
    while time.time() < end:
        s = screen(session)
        if CODEX_TRUST_RE.search(s):
            if real not in s.replace("\n", "") or not os.path.isfile(os.path.join(real, MARK)):
                return False
            m = re.search(r"^\s*›\s*(?:\d+\.\s*)?(.*)$", s, re.M)
            if not (m and m.group(1).lower().startswith("trust")):
                return False
            time.sleep(1)
            _on(session, "send-keys", "-t", _pane(session), "Enter")
            return True
        if "esc to interrupt" in s or (codex_idle(s) and time.time() > end - wait + 10):  # 일을 시작했거나, 10초 넘게 입력창이면 신뢰 창 없음
            return False
        time.sleep(1)
    return False


def attach_cmd(session):
    """사용자가 터미널에서 에이전트 창을 볼 때 칠 명령."""
    return f"tmux -L {shlex.quote(SOCKET)} attach -t {session}"


def session_name(key):
    """방 키 → tmux 세션 이름(tmux 가 못 쓰는 . : 는 _ 로)."""
    return PREFIX + re.sub(r"[^\w\-]", "_", key.lstrip("_") or "room")


def kept(name):
    return name in KEEP_EXACT or name.startswith(KEEP_PREFIX) or bool(KEEP_RE.match(name))


def tmux_env():
    """tmux 명령(과 그 명령이 처음 띄우는 AgentTalk 전용 서버)에 줄 환경: 허용 목록 + 정리한 PATH. 소켓 위치(TMUX_TMPDIR)는 유지."""
    env = {k: v for k, v in os.environ.items() if kept(k) and k not in ("TMUX", "TMUX_PANE")}
    if os.environ.get("TMUX_TMPDIR"):
        env["TMUX_TMPDIR"] = os.environ["TMUX_TMPDIR"]
    env["PATH"] = clean_path()
    return env


def tmux_global_names():
    """tmux 서버 전역 환경의 변수 이름(서버가 없으면 빈 집합). 새 세션은 이 값을 물려받는다."""
    try:
        p = _tmux("show-environment", "-g")
    except TmuxMissing:
        return set()
    return {l.lstrip("-").split("=", 1)[0] for l in p.stdout.splitlines() if l.strip()} if p.returncode == 0 else set()


def unset_vars(environ=None, extra=()):
    """새 claude 에서 지울 변수 이름: 이 프로세스·tmux 서버에 있는 변수 중 허용 목록 밖 전부(PATH 는 clean_path 로 바꿔 넣음)."""
    environ = os.environ if environ is None else environ
    return sorted(n for n in set(environ) | set(extra) if n and n != "PATH" and not kept(n))


def clean_path(path=None, claude=None):
    """PATH 에서 Claude Code 세션 전용 폴더(CLAUDE_CONFIG_DIR·~/.claude 아래, rm-guard 등)와 없는 폴더를 빼고 기본 폴더를 보탠다."""
    bad = [os.path.realpath(d) + os.sep for d in (os.environ.get("CLAUDE_CONFIG_DIR"), os.path.expanduser("~/.claude")) if d]
    out = []
    for d in (path if path is not None else os.environ.get("PATH", "")).split(os.pathsep) + ([os.path.dirname(claude)] if claude else []) + list(BASE_PATH):
        r = os.path.realpath(d) + os.sep if d else ""
        if d and os.path.isdir(d) and not any(r.startswith(b) for b in bad) and "rm-guard" not in d and d not in out:
            out.append(d)
    return os.pathsep.join(out)


def mark_workspace(cwd):
    """AgentTalk 가 만든 작업 폴더라는 표시를 남긴다(신뢰 화면 자동 통과 조건)."""
    os.makedirs(cwd, exist_ok=True)
    with open(os.path.join(cwd, MARK), "w") as f:
        f.write("AgentTalk 가 만든 에이전트 작업 폴더\n")


def _tmux(*args, timeout=15, legacy=False):
    """AgentTalk 전용 tmux 서버에 명령. legacy=True 면 예전 버전이 쓰던 사용자 기본 서버."""
    base = [tmux_bin()] if legacy else [tmux_bin(), "-L", SOCKET, "-f", "/dev/null"]
    return subprocess.run([*base, *args], capture_output=True, text=True, timeout=timeout, env=tmux_env())


def _pane(session):
    return "=" + session + ":"  # 세션 이름 정확히 일치(앞부분 일치 방지) + 현재 창


def _server(session):
    """그 세션이 있는 서버: False=전용 서버, True=기본 서버(예전 버전), None=없음."""
    try:
        for legacy in (False, True):
            if _tmux("has-session", "-t", "=" + session, legacy=legacy).returncode == 0:
                return legacy
    except TmuxMissing:
        pass
    return None


def _on(session, *args):
    """세션이 있는 서버에 명령(없으면 전용 서버)."""
    return _tmux(*args, legacy=bool(_server(session)))


def alive(session):
    return _server(session) is not None


def start(session, cwd, prompt, cli="claude", add_dirs=()):
    """cwd 에서 claude(또는 cli="codex" 면 codex)를 새 tmux 세션으로 띄운다(첫 프롬프트 포함). 이미 있으면 그대로 둔다. 반환: 새로 띄웠으면 True."""
    tmux_bin()
    if alive(session):
        return False
    cl = codex_bin() if cli == "codex" else claude_bin()
    if not cl:
        raise RuntimeError("codex(Codex CLI)를 찾지 못했습니다: https://developers.openai.com/codex 안내대로 설치하고 codex login 해 주세요." if cli == "codex"
                           else "claude(Claude Code)를 찾지 못했습니다: https://claude.com/claude-code 에서 설치해 주세요.")
    os.makedirs(cwd, exist_ok=True)
    env = []  # 시험·여러 설치용 설정 위치를 hook 까지 넘긴다
    for k in ("AGENTTALK_CONFIG", "AGENTTALK_ROOMS"):
        if os.environ.get(k):
            env += ["-e", f"{k}={os.environ[k]}"]
    cmd = " ".join(["env"] + [f"-u {shlex.quote(v)}" for v in unset_vars(extra=tmux_global_names())]
                   + [shlex.quote("PATH=" + clean_path(claude=cl))]
                   + [shlex.quote(x) for x in (codex_cmd(cl, prompt, add_dirs) if cli == "codex" else [cl, prompt])])
    p = _tmux("new-session", "-d", "-s", session, "-x", "200", "-y", "50", "-c", cwd, *env, cmd)
    if p.returncode != 0:
        raise RuntimeError("tmux 세션 시작 실패: " + (p.stderr or p.stdout).strip()[:200])
    if cli == "codex":
        accept_trust_codex(session, cwd)
    else:
        accept_trust(session, cwd)
    return True


def screen(session):
    p = _on(session, "capture-pane", "-p", "-t", _pane(session))
    return p.stdout if p.returncode == 0 else ""


def trust_key(s, cwd=None):
    """신뢰 화면 글자 → 보낼 키("Enter"=「Yes」에 커서 있음, "Down"=커서를 내림, None=넘기지 않음).
    cwd 를 주면 화면의 「Accessing workspace:」 경로가 cwd 이고 그 폴더에 AgentTalk 표시 파일이 있을 때만 넘긴다."""
    if not TRUST_RE.search(s):
        return None
    if cwd is not None:
        m = WORKSPACE_RE.search(s)
        real = os.path.realpath(cwd)
        if not m or os.path.realpath(m.group(1)) != real or not os.path.isfile(os.path.join(real, MARK)):
            return None
    m = CURSOR_RE.search(s)
    return "Enter" if m and m.group(1).strip().lower().startswith("yes") else "Down"


def accept_trust(session, cwd, wait=20):
    """처음 여는 폴더면 나오는 「폴더 신뢰」 화면에서 「Yes」를 고른다(AgentTalk 가 만든 cwd 폴더일 때만.
    아니면 넘기지 않고 사용자가 터미널에서 고르게 둔다). 신뢰 화면이 없으면 입력창이 뜰 때까지 wait 초 보다가 끝."""
    end = time.time() + wait
    while time.time() < end:
        s = screen(session)
        if TRUST_RE.search(s) and not trust_key(s, cwd):
            return False
        k = trust_key(s, cwd)
        if k:
            time.sleep(1)  # 화면이 그려진 직후에는 키를 안 받을 때가 있다
            _on(session, "send-keys", "-t", _pane(session), k)
            if k == "Enter":
                return True
            before = CURSOR_RE.search(s).group(1) if CURSOR_RE.search(s) else None
            for _ in range(6):  # 커서가 실제로 움직일 때까지 기다린다(두 번 눌러 「No」로 되돌아가지 않게)
                time.sleep(0.5)
                m = CURSOR_RE.search(screen(session))
                if not m or m.group(1) != before:
                    break
            continue
        if "? for shortcuts" in s or CURSOR_RE.search(s) or re.search(r"^\s*>\s", s, re.M):  # 입력창이 떴으면 신뢰 화면 없음
            return False
        time.sleep(1)
    return False


DIALOG_RE = re.compile(r"^\s*❯\s*\d+\.\s|esc to cancel|Do you want to|Would you like to", re.M)  # 권한·선택·plan 승인 창
# 턴 진행 중: 예전 화면의 「esc to interrupt」, 지금 화면의 진행 줄(「✶ Onioning… (7s · ↓ 322 tokens)」처럼 기호·낱말…·(숫자).
# 끝난 줄 「✻ Baked for 7m · done」은 「…(」가 없어 맞지 않는다)
BUSY_RE = re.compile(r"esc to interrupt|^\s*[^\w\s❯│─╌⎿⏺>]\s+\S[^\n]*?…\s*\((?:\d|running)", re.I | re.M)


def dialog_open(s):
    """화면에 번호 선택지 창(권한 창·AskUserQuestion·plan 승인 등)이 떠 있나. 이때 Enter 는 그 창의 선택으로 들어간다."""
    return bool(DIALOG_RE.search(s))


def idle(s):
    """입력창에서 기다리는 중인가(선택 창 없음·작업 중 아님). 입력창 글자는 보지 않는다 — 빈 입력창에도
    흐린 「추천 입력」이 보일 때가 있어 글자로는 비었는지 알 수 없다."""
    return bool(CURSOR_RE.search(s)) and not dialog_open(s) and not BUSY_RE.search(s)


def send_text(session, text):
    """입력창에 글자를 넣고 Enter. 줄바꿈은 한 줄로(여러 줄이면 claude 가 중간에 보냄).
    선택 창이 떠 있으면 보내지 않고, Enter 직전에도 다시 확인해 그새 뜬 창의 기본 선택(「Yes」)으로 들어가지 않게 한다."""
    if not alive(session) or dialog_open(screen(session)):
        return False
    text = re.sub(r"[\r\n]+", " ", text)
    if _on(session, "send-keys", "-t", _pane(session), "-l", "--", text).returncode != 0:  # -- : 「-」로 시작하는 글도 글자로
        return False
    for _ in range(4):  # 붙여 넣기로 인식된 글이 다 들어간 뒤 Enter. 가끔 Enter 가 먹히지 않아 입력창에 남아 있으면 다시 누른다
        time.sleep(0.7)
        if dialog_open(screen(session)):
            return False
        if _on(session, "send-keys", "-t", _pane(session), "Enter").returncode != 0:
            return False
        time.sleep(0.5)
        if not still_typed(screen(session), text):
            break
    return True


def still_typed(s, text):
    """화면 맨 아래 입력창(마지막 ❯ 줄)에 보낸 글이 아직 남아 있나."""
    lines = [m.group(1) for m in CURSOR_RE.finditer(s)]
    return bool(lines) and text[:20].strip() in lines[-1]


def interrupt(session, key="C-c"):
    """C-c 한 번(진행 중 턴 중단). 두 번 연달아 보내면 claude 가 꺼지므로 부르는 쪽이 간격을 지킨다. codex 는 key="Escape"."""
    if not alive(session):
        return False
    _on(session, "send-keys", "-t", _pane(session), key)
    return True


def close(session):
    """전용 서버와 예전 기본 서버 양쪽의 그 세션을 닫는다."""
    done = False
    for legacy in (False, True):
        try:
            done = _tmux("kill-session", "-t", "=" + session, legacy=legacy).returncode == 0 or done
        except TmuxMissing:
            return False
    return done
