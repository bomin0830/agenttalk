"""방별로 지금 실제로 켜져 있는 Claude 세션과 그 세션이 돌리는 서브에이전트·셸 명령 (LLM 없음, 보고가 아니라 실제 상태).

읽는 것(모두 메타데이터만, 대화 내용·명령 내용은 화면에 보내지 않음):
 - `ps` 한 번: claude 프로세스(시작 시각)와 그 자식 셸(Bash 도구가 띄운 zsh -c, 실행 중인 명령 개수·경과)
 - `lsof -d cwd` 한 번: claude 프로세스의 작업 폴더 → 방(room.json agent.worktree 와 같거나, 폴더 이름이 방 키)
 - <projects>/<폴더 slug>/<세션 id>/subagents/agent-*.meta.json: 서브에이전트 설명(description)·끝남(finished) 표시
   지금 켜진 프로세스가 시작된 뒤 만들어졌고 아직 finished 가 없는 것만 「실행 중」으로 센다(죽은 세션의 남은 파일 제외)
결과는 SCAN_TTL 초 동안 캐시(3초마다 오는 /api/rooms 가 매번 ps 를 돌리지 않게).
"""
import json, os, re, subprocess, threading, time

import config, store

# Claude Code 대화 폴더(config claude_projects_dir 또는 환경변수 AGENTTALK_CLAUDE_PROJECTS, 기본 $CLAUDE_CONFIG_DIR/projects → ~/.claude/projects)
PROJECTS = os.environ.get("AGENTTALK_CLAUDE_PROJECTS") or config.path("claude_projects_dir") or os.path.join(
    os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "projects")
SCAN_TTL = 5
AGENT_STALE = 3 * 3600  # finished 가 없어도 이만큼 기록이 없으면 끝난 것으로 본다(비정상 종료 대비)
_lock = threading.Lock()
_cache = {"t": 0, "v": {}}
_meta = {}  # meta.json 경로 → (mtime, dict)
_seen = set()  # 이번 확인에서 본 meta.json(안 보인 것은 _meta 에서 지운다)


def _etime(s):
    """ps etime([[dd-]hh:]mm:ss) → 초."""
    d, _, rest = s.rpartition("-")
    p = [int(x) for x in rest.split(":")]
    while len(p) < 3:
        p.insert(0, 0)
    return (int(d) if d else 0) * 86400 + p[0] * 3600 + p[1] * 60 + p[2]


def _procs():
    """claude 프로세스 {pid: {start, sid?, shells:[시작 시각], watch}}."""
    try:
        out = subprocess.run(["ps", "-axo", "pid=,ppid=,etime=,command="], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    now, rows = time.time(), []
    for ln in out.splitlines():
        p = ln.split(None, 3)
        if len(p) < 4:
            continue
        try:
            rows.append((int(p[0]), int(p[1]), now - _etime(p[2]), p[3]))
        except ValueError:
            continue
    cl = {}
    for pid, _, st, cmd in rows:
        if re.match(r"^(?:\S*/)?claude(?: |$)", cmd):
            m = re.search(r"--resume[ =]([0-9a-f-]{36})", cmd)
            cl[pid] = {"start": st, "sid": m.group(1) if m else None, "shells": [], "watch": 0}
    for pid, ppid, st, cmd in rows:  # Bash 도구가 띄운 셸: claude 의 직계 자식 zsh -c (셸 스냅샷을 읽는 것)
        if ppid in cl and "shell-snapshots/snapshot-" in cmd:
            cl[ppid]["shells"].append(st)
            if "at.py watch" in cmd:  # 내용은 보내지 않고 감시인지만 센다
                cl[ppid]["watch"] += 1
    return cl


def _cwds(pids):
    if not pids:
        return {}
    try:
        out = subprocess.run(["lsof", "-a", "-d", "cwd", "-p", ",".join(map(str, pids)), "-Fpn"],
                             capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    res, cur = {}, None
    for ln in out.splitlines():
        if ln.startswith("p"):
            cur = int(ln[1:])
        elif ln.startswith("n") and cur is not None:
            res[cur] = ln[1:]
    return res


def _room_map():
    """작업 폴더 → 방 키(room.json agent.worktree), 그리고 방 키 목록."""
    wt, keys = {os.path.realpath(v): k for k, v in store.FIXED_WT.items() if v}, set()  # 고정 방(config fixed_rooms worktree)
    if not os.path.isdir(store.ROOMS):
        return wt, keys
    for k in os.listdir(store.ROOMS):
        if k.startswith(".") or k == "_archive" or not store.KEY_RE.match(k) or not os.path.isdir(store.room_dir(k)):
            continue
        keys.add(k)
        w = ((store.room_info(k) or {}).get("agent") or {}).get("worktree")
        if w:
            wt[os.path.realpath(w)] = k
    return wt, keys


def _room_of(cwd, wt, keys):
    if os.path.realpath(cwd) in wt:
        return wt[os.path.realpath(cwd)]
    b = os.path.basename(cwd.rstrip("/"))
    if store.KEY_RE.match(b):  # 폴더 이름이 방 키 모양이면 그 방만(T-1204-3 을 T-1204 로 잘못 붙이지 않게)
        b = store.resolve(b)
        return b if b in keys else None
    hit = [k for k in keys if b.startswith(k + "-")]  # 예: WPN-5557-pit → WPN-5557
    return store.resolve(max(hit, key=len)) if hit else None


def _sessions_for(cwd, procs):
    """그 폴더의 프로세스별 지금 세션 [(세션 id, 프로세스 시작, 마지막 기록)]. 최근 켜진 프로세스부터, 자기 시작 뒤 기록된
    jsonl 중 아직 안 정한 가장 최근 것. --resume 으로 띄운 것은 그 id 가 시작 뒤 기록됐을 때만 그대로 쓴다(/clear 하면 새 파일)."""
    d = os.path.join(PROJECTS, re.sub(r"[^A-Za-z0-9]", "-", cwd))
    files = {}
    if os.path.isdir(d):
        for e in os.scandir(d):
            if e.name.endswith(".jsonl"):
                try:
                    files[e.name[:-6]] = e.stat().st_mtime
                except OSError:
                    pass
    out, used = [], set()
    for p in sorted(procs, key=lambda p: -p["start"]):
        since = p["start"] - 60
        sid = p["sid"] if p["sid"] in files and files[p["sid"]] >= since and p["sid"] not in used else None
        if not sid:
            cand = [(mt, s) for s, mt in files.items() if mt >= since and s not in used]
            sid = max(cand)[1] if cand else None
        if sid:
            used.add(sid)
            out.append((sid, p["start"], files[sid]))
    return d, out


def _read_meta(path, mt):
    c = _meta.get(path)
    if c and c[0] == mt:
        return c[1]
    try:
        with open(path) as f:
            v = json.load(f)
    except (OSError, ValueError):
        v = {}
    _meta[path] = (mt, v if isinstance(v, dict) else {})
    return _meta[path][1]


def _agents(sdir, since):
    """세션 폴더의 실행 중인 서브에이전트 [{desc, type, model, start, last, depth}]."""
    out, now = [], time.time()
    if not os.path.isdir(sdir):
        return out
    for e in os.scandir(sdir):
        if not e.name.endswith(".meta.json"):
            continue
        _seen.add(e.path)
        try:
            st = e.stat()
        except OSError:
            continue
        born = getattr(st, "st_birthtime", st.st_ctime)
        m = _read_meta(e.path, st.st_mtime)
        if m.get("finished"):
            continue
        try:  # 시작 시각은 대화 파일(jsonl, 덧붙이기만 함)이 생긴 때. meta.json 은 끝날 때 새로 써서 생성 시각이 바뀐다
            js = os.stat(e.path[:-len(".meta.json")] + ".jsonl")
            born, last = min(born, getattr(js, "st_birthtime", born)), js.st_mtime
        except OSError:
            last = st.st_mtime
        if born < since or now - last > AGENT_STALE:  # 지금 프로세스가 켜지기 전 것(죽은 세션의 남은 파일)·오래 멈춘 것
            continue
        out.append({"desc": str(m.get("description") or m.get("agentType") or "서브에이전트")[:120],
                    "type": str(m.get("agentType") or ""), "model": str(m.get("model") or ""),
                    "bg": m.get("requestShape") != "foreground", "depth": int(m.get("spawnDepth") or 1),
                    "start": int(born), "last": int(last)})
    return sorted(out, key=lambda a: a["start"])


def _scan():
    _seen.clear()
    procs = _procs()
    cwds = _cwds(list(procs))
    wt, keys = _room_map()
    groups = {}  # (방, 폴더) → [프로세스]
    for pid, p in procs.items():
        cwd = cwds.get(pid)
        if not cwd:
            continue
        k = _room_of(cwd, wt, keys)
        if k:
            groups.setdefault((k, cwd), []).append(p)
    rooms = {}
    for (k, cwd), ps in groups.items():
        d, sids = _sessions_for(cwd, ps)
        agents = []
        for s, st, _ in sids:
            agents += _agents(os.path.join(d, s, "subagents"), st - 5)
        shells = sorted(t for p in ps for t in p["shells"])
        lasts = [l for _, _, l in sids if l]
        label = "master" if store.FIXED_WT.get("_master") and os.path.realpath(cwd) == os.path.realpath(store.FIXED_WT["_master"]) else (
            os.path.basename(os.path.dirname(cwd)) if os.path.basename(cwd) == k or os.path.basename(cwd).startswith(k + "-") else os.path.basename(cwd))
        rooms.setdefault(k, []).append({
            "label": label, "dir": os.path.basename(cwd), "main": os.path.realpath(cwd) in wt,
            "procs": len(ps), "last": int(max(lasts)) if lasts else None,
            "start": int(min(p["start"] for p in ps)) // 60 * 60,  # 분 단위(ps 경과로 계산해 매번 1초씩 흔들리지 않게)
            "agents": sorted(agents, key=lambda a: a["start"]),
            "shells": {"n": len(shells), "watch": sum(p["watch"] for p in ps), "oldest": int(shells[0]) // 60 * 60 if shells else None}})
    for v in rooms.values():
        v.sort(key=lambda s: (not s["main"], s["label"]))
    for k in [k for k in _meta if k not in _seen]:
        del _meta[k]
    return rooms


_scan_lock = threading.Lock()


def room_sessions():
    """{방 키: [세션 묶음]} (SCAN_TTL 초 캐시). 확인은 한 번에 하나만, 그동안 다른 요청은 지난 값을 바로 받는다."""
    with _lock:
        if time.time() - _cache["t"] < SCAN_TTL:
            return _cache["v"]
    if not _scan_lock.acquire(blocking=False):
        return _cache["v"]
    try:
        v = _scan()
        with _lock:
            _cache["v"] = v
    except Exception as e:  # 감시 정보가 깨져도 방 목록은 살아 있게
        print("sessions scan error:", e, flush=True)
    finally:
        with _lock:
            _cache["t"] = time.time()
        _scan_lock.release()
    return _cache["v"]


if __name__ == "__main__":
    print(json.dumps(room_sessions(), ensure_ascii=False, indent=1))
