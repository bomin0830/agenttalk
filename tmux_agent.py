"""Orca 없이(config orca.enabled=false) 에이전트(claude)를 tmux 세션으로 띄우고, 글 보내기·인터럽트·닫기를 한다.
세션 이름은 방 키 기반(agenttalk-<키>). tmux 가 없으면 TmuxMissing(쉬운 안내 문구)을 낸다 — 부르는 쪽은 죽지 않고 그 문구를 보여 준다.
"""
import os, re, shlex, shutil, subprocess, time

PREFIX = "agenttalk-"
MISSING = "tmux가 필요합니다: 터미널에서 brew install tmux 를 실행한 뒤 다시 눌러 주세요."
# 처음 여는 폴더에서 claude 가 묻는 「이 폴더를 믿나요?」 화면. hook 이 있는 폴더는 기본 선택이 「No, exit」라
# 커서(❯)를 「Yes」 줄로 옮긴 뒤 Enter 한다
TRUST_RE = re.compile(r"trust (?:the files in )?this folder|Do you trust", re.I)
CURSOR_RE = re.compile(r"^\s*❯\s*(?:\d+\.\s*)?(.*)$", re.M)


class TmuxMissing(RuntimeError):
    pass


def tmux_bin():
    p = shutil.which("tmux") or next((x for x in ("/opt/homebrew/bin/tmux", "/usr/local/bin/tmux") if os.path.isfile(x)), None)
    if not p:
        raise TmuxMissing(MISSING)
    return p


def claude_bin():
    return shutil.which("claude") or next((x for x in (os.path.expanduser("~/.local/bin/claude"), os.path.expanduser("~/.claude/local/claude"),
                                                       "/opt/homebrew/bin/claude", "/usr/local/bin/claude") if os.path.isfile(x)), None)


def session_name(key):
    """방 키 → tmux 세션 이름(tmux 가 못 쓰는 . : 는 _ 로)."""
    return PREFIX + re.sub(r"[^\w\-]", "_", key.lstrip("_") or "room")


def _tmux(*args, timeout=15):
    return subprocess.run([tmux_bin(), *args], capture_output=True, text=True, timeout=timeout)


def _pane(session):
    return "=" + session + ":"  # 세션 이름 정확히 일치(앞부분 일치 방지) + 현재 창


def alive(session):
    try:
        return _tmux("has-session", "-t", "=" + session).returncode == 0
    except TmuxMissing:
        return False


def start(session, cwd, prompt):
    """cwd 에서 claude 를 새 tmux 세션으로 띄운다(첫 프롬프트 포함). 이미 있으면 그대로 둔다. 반환: 새로 띄웠으면 True."""
    tmux_bin()
    if alive(session):
        return False
    cl = claude_bin()
    if not cl:
        raise RuntimeError("claude(Claude Code)를 찾지 못했습니다: https://claude.com/claude-code 에서 설치해 주세요.")
    os.makedirs(cwd, exist_ok=True)
    env = []  # 시험·여러 설치용 설정 위치를 hook 까지 넘긴다
    for k in ("AGENTTALK_CONFIG", "AGENTTALK_ROOMS"):
        if os.environ.get(k):
            env += ["-e", f"{k}={os.environ[k]}"]
    p = _tmux("new-session", "-d", "-s", session, "-x", "200", "-y", "50", "-c", cwd, *env, f"{shlex.quote(cl)} {shlex.quote(prompt)}")
    if p.returncode != 0:
        raise RuntimeError("tmux 세션 시작 실패: " + (p.stderr or p.stdout).strip()[:200])
    accept_trust(session)
    return True


def screen(session):
    p = _tmux("capture-pane", "-p", "-t", _pane(session))
    return p.stdout if p.returncode == 0 else ""


def trust_key(s):
    """신뢰 화면 글자 → 보낼 키("Enter"=「Yes」에 커서 있음, "Down"=커서를 내림, None=신뢰 화면 아님)."""
    if not TRUST_RE.search(s):
        return None
    m = CURSOR_RE.search(s)
    return "Enter" if m and m.group(1).strip().lower().startswith("yes") else "Down"


def accept_trust(session, wait=20):
    """처음 여는 폴더면 나오는 「폴더 신뢰」 화면에서 「Yes」를 고른다(없으면 입력창이 뜰 때까지 wait 초 보다가 끝)."""
    end = time.time() + wait
    while time.time() < end:
        s = screen(session)
        k = trust_key(s)
        if k:
            time.sleep(1)  # 화면이 그려진 직후에는 키를 안 받을 때가 있다
            _tmux("send-keys", "-t", _pane(session), k)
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


def send_text(session, text):
    """입력창에 글자를 넣고 Enter. 줄바꿈은 한 줄로(여러 줄이면 claude 가 중간에 보냄)."""
    if not alive(session):
        return False
    text = re.sub(r"[\r\n]+", " ", text)
    _tmux("send-keys", "-t", _pane(session), "-l", text)
    for _ in range(4):  # 붙여 넣기로 인식된 글이 다 들어간 뒤 Enter. 가끔 Enter 가 먹히지 않아 입력창에 남아 있으면 다시 누른다
        time.sleep(0.7)
        _tmux("send-keys", "-t", _pane(session), "Enter")
        time.sleep(0.5)
        if not still_typed(screen(session), text):
            break
    return True


def still_typed(s, text):
    """화면 맨 아래 입력창(마지막 ❯ 줄)에 보낸 글이 아직 남아 있나."""
    lines = [m.group(1) for m in CURSOR_RE.finditer(s)]
    return bool(lines) and text[:20].strip() in lines[-1]


def interrupt(session):
    """C-c 한 번(진행 중 턴 중단). 두 번 연달아 보내면 claude 가 꺼지므로 부르는 쪽이 간격을 지킨다."""
    if not alive(session):
        return False
    _tmux("send-keys", "-t", _pane(session), "C-c")
    return True


def close(session):
    if not alive(session):
        return False
    _tmux("kill-session", "-t", "=" + session)
    return True
