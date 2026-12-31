"""AgentTalk 설정: config.json(없으면 기본값)을 읽는다. 경로 값은 ~ 를 풀고, 상대 경로는 root 기준.
설정 파일 위치는 환경변수 AGENTTALK_CONFIG 로 바꿀 수 있다. 항목 설명은 config.example.json·README.md.
"""
import json, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.environ.get("AGENTTALK_CONFIG", os.path.join(HERE, "config.json"))
try:
    with open(PATH, encoding="utf-8") as _f:
        C = json.load(_f)
except OSError:
    C = {}
except ValueError as e:
    sys.exit(f"config.json 문법 오류: {e}")


def get(key, default=None):
    v = C.get(key)
    return default if v is None else v


def _abs(p, base):
    p = os.path.expanduser(p)
    return os.path.realpath(p if os.path.isabs(p) else os.path.join(base, p))


ROOT = _abs(get("root", "."), HERE)  # 문서 상대 경로(docs/…)의 기준 폴더


def abspath(p):
    """경로 값 → 절대 경로(root 기준). 빈 값이면 None."""
    return _abs(p, ROOT) if p else None


def path(key, default=None):
    """경로 설정값(없으면 default). root 기준 상대 경로 허용. 둘 다 없으면 None."""
    return abspath(get(key, default))


MASTER = get("master_name", "master")  # 티켓 에이전트가 없는 방의 글을 받는 총괄 에이전트 이름
# 고정 방: {키: {"title", "owner"(답하는 에이전트 이름), "worktree"(그 에이전트 폴더), "own_watch"(true 면 watch --all 에서 뺌)}}
FIXED_ROOMS = get("fixed_rooms", {"_master": {"title": "master", "owner": MASTER, "worktree": "."}})
FIXED_ROOMS.setdefault("_master", {"title": "master", "owner": MASTER, "worktree": "."})  # master 방은 항상 있음

ORCA = get("orca", {})
ORCA_ON = bool(ORCA.get("enabled", False))
ORCA_BIN = ORCA.get("bin") or shutil.which("orca") or "/Applications/Orca.app/Contents/Resources/bin/orca"  # 서버가 PATH 없이 떠도 찾게
# 에이전트 작업 폴더(<폴더>/<키>). Orca 를 쓰면 설정값만(없으면 None), Orca 없이(tmux) 쓰면 기본 ~/agenttalk-work
WORKSPACES = path("workspaces_dir") or (None if ORCA_ON else abspath("~/agenttalk-work"))
if not ORCA_ON and not ((C.get("fixed_rooms") or {}).get("_master") or {}).get("worktree"):
    FIXED_ROOMS["_master"]["worktree"] = os.path.join(WORKSPACES, "master")  # Orca 없이: master 폴더가 이 레포 자신(.)이 되지 않게
PERM_WAIT = int(get("permission_wait_sec", 1800))  # 권한 카드 답을 기다리는 시간(초). 지나면 터미널 기본 창으로 넘김

JIRA = get("jira", {})
JIRA_SITE = (JIRA.get("site") or "").rstrip("/")
JIRA_TARGETS = JIRA.get("transitions") or {}

WIN = os.name == "nt"
# 에이전트를 띄우는 방식: auto(tmux 가 있으면 tmux, 없으면 stream) / tmux / stream. Orca 를 켜면 쓰지 않음. 고르는 곳은 runner.py
RUNNER = str(get("runner", "auto")).lower()


def fwd(p):
    """에이전트에게 주는 명령 속 경로: Windows 는 \\ 를 / 로(Git Bash·PowerShell 모두 받음). 그 밖은 그대로."""
    return p.replace("\\", "/") if WIN and p else p


def rule_path(p):
    """Claude Code 권한 규칙의 절대 경로(//로 시작). 맥·리눅스 //Users/…, Windows //c/Users/…(드라이브 소문자, / 로)."""
    r = os.path.realpath(p)
    if WIN:
        drive, rest = os.path.splitdrive(r)
        return "//" + drive.rstrip(":").lower() + rest.replace("\\", "/")
    return "/" + r
# 에이전트로 띄울 CLI: auto(claude 가 있으면 claude, 없고 codex 가 있으면 codex) / claude / codex. codex 는 tmux runner 로만 뜬다
AGENT_CLI = str(get("agent_cli", "auto")).lower()
