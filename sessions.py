"""방별로 지금 실제로 켜져 있는 Claude 세션과, 세션마다 「지금 하는 일 한 줄 · 진행중 n%」 (LLM 없음).

켜짐 판단(실제 상태): `ps` 한 번으로 claude 프로세스를, `lsof -d cwd` 한 번으로 그 작업 폴더를 찾아 방에 붙인다
(room.json agent.worktree 와 같거나, 폴더 이름이 방 키).
하는 일 한 줄(이미 있는 기록만): 방 에이전트 = 그 방 마지막 보고(store.summary 의 report), master = at.py work,
티켓 폴더 세션(예: backend/T-1229-1) = events_dir/<레포>-<폴더>.log 마지막 줄(설정했을 때).
세션 목록은 SCAN_TTL 초 동안 캐시(3초마다 오는 /api/rooms 가 매번 ps 를 돌리지 않게).
"""
import os, re, subprocess, threading, time
from datetime import datetime, timedelta

import store

SCAN_TTL = 5
STALE = 6 * 3600
LOG_ALIAS = {}  # 폴더 이름 → 보고 파일에 쓰는 다른 이름(예: {"old-repo": ["new-repo"]})
_lock = threading.Lock()
_cache = {"t": 0, "v": {}}
_logs = {}  # 로그 경로 → (mtime, size, 마지막 줄)


def _procs():
    """claude 프로세스 pid 목록."""
    try:
        out = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    pids = []
    for ln in out.splitlines():
        p = ln.split(None, 1)
        if len(p) == 2 and p[0].isdigit() and re.match(r"^(?:\S*/)?claude(?: |$)", p[1]):
            pids.append(int(p[0]))
    return pids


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


def _last_line(path):
    """파일 마지막 줄(끝 8KB만 읽고, 바뀌지 않았으면 캐시)."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    c = _logs.get(path)
    if c and c[0] == st.st_mtime and c[1] == st.st_size:
        return c[2]
    try:
        with open(path, "rb") as f:
            f.seek(max(0, st.st_size - 8192))
            lines = [l for l in f.read().decode("utf-8", "replace").splitlines() if l.strip()]
    except OSError:
        return None
    _logs[path] = (st.st_mtime, st.st_size, lines[-1] if lines else "")
    return _logs[path][2]


def one_line(s, n=60):
    """보고 글 → 한 줄: 첫 줄, 앞의 「[MM-DD …] 워크스페이스 —」 머리 빼고, 「(80%)」 빼고, n 자.
    「주제 — 내용」 은 자르지 않는다(주제만으로는 「I4」「끝」처럼 무슨 일인지 모르는 때가 많음)."""
    s = next((l.strip() for l in str(s or "").splitlines() if l.strip()), "")
    if s.startswith("[") and " — " in s:
        s = s.split(" — ", 1)[1]
    s = re.sub(r"\s*\(\d{1,3}%\)", "", s).strip()
    return s[:n] + ("…" if len(s) > n else "")


def _epoch(iso):
    try:
        return int(datetime.fromisoformat(iso).timestamp())
    except (TypeError, ValueError):
        return None


def _log_ts(mmdd_hm):
    """board-events 「MM-DD HH:mm」(KST, 연도 없음) → epoch. 미래가 되면 작년으로."""
    try:
        now = datetime.now(store.KST)
        t = datetime.strptime(f"{now.year}-{mmdd_hm}", "%Y-%m-%d %H:%M").replace(tzinfo=store.KST)
        return int((t.replace(year=now.year - 1) if t > now + timedelta(days=1) else t).timestamp())
    except ValueError:
        return None


def _log_now(label, d):
    """티켓 폴더 세션의 board-events 마지막 줄 → {text, pct, st, ts, stage}. 로그 이름은 <저장소>-<폴더> 또는 <저장소>_<폴더>."""
    if not store.EVENTS_DIR:
        return {"text": "", "pct": None, "st": "run", "ts": None, "stage": ""}
    paths = [os.path.join(store.EVENTS_DIR, f"{n}{sep}{d}.log") for n in [label] + LOG_ALIAS.get(label, []) for sep in "-_"]
    paths = sorted((p for p in paths if os.path.isfile(p)), key=os.path.getmtime, reverse=True)[:1]  # 여럿이면 가장 최근에 쓴 것
    for path in paths:
        ln = _last_line(path)
        if ln is None:
            continue
        p = [x.strip() for x in ln.rstrip().rstrip("|").split(" | ")]
        if len(p) < 5:
            break
        body = " | ".join(p[4:-1]) if len(p) > 5 else p[4]
        m = re.search(r"\((\d{1,3})%\)", body)
        return {"text": one_line(body), "pct": min(100, int(m.group(1))) if m else None,
                "st": "done" if "완료" in (p[1], p[3]) else "run", "ts": _log_ts(p[0]), "stage": p[3]}
    return {"text": "", "pct": None, "st": "run", "ts": None, "stage": ""}


def doing(r, s):
    """세션 하나의 「지금 하는 일」 {text, pct, st: run|done|idle, ts, stage, src}. r = store.summary 결과.
    진행 기록이 STALE 초 넘게 새로 없으면 세션은 켜져 있어도 「대기 중」으로 본다(예: 11일 전 줄을 「실행 중」으로 보이지 않게)."""
    w = _doing(r, s)
    if w["st"] == "run" and w["ts"] and time.time() - w["ts"] > STALE:
        w["st"] = "idle"
    return w


def _doing(r, s):
    if not s["main"]:
        return dict(_log_now(s["label"], s["dir"]), src="board-events")
    if r["key"] == "_master":
        w = (r.get("work") or [])[-1:]  # 가장 최근에 등록한 일
        return {"text": one_line(w[0]["title"]), "pct": w[0].get("pct"), "st": "run", "ts": _epoch(w[0]["ts"]), "stage": "", "src": "at.py work"} if w \
            else {"text": "", "pct": None, "st": "idle", "ts": None, "stage": "", "src": "at.py work"}
    rep = r.get("report")
    if not rep:
        return {"text": "", "pct": None, "st": "idle", "ts": None, "stage": "", "src": "방 보고"}
    if rep["done"]:  # 마지막 보고가 완료면 대기 중(그 보고 시각부터)
        return {"text": "", "pct": None, "st": "idle", "ts": _epoch(rep["ts"]), "stage": "", "src": "방 보고"}
    return {"text": one_line(rep["text"]), "pct": rep.get("pct"), "st": "run", "ts": _epoch(rep["ts"]), "stage": rep.get("stage") or "", "src": "방 보고"}


def _scan():
    pids = _procs()
    cwds = _cwds(pids)
    wt, keys = _room_map()
    seen = set()
    rooms = {}
    for pid in pids:
        cwd = cwds.get(pid)
        k = _room_of(cwd, wt, keys) if cwd else None
        if not k or (k, cwd) in seen:  # 같은 폴더에 Claude 가 여럿이어도 세션 한 줄
            continue
        seen.add((k, cwd))
        b = os.path.basename(cwd.rstrip("/"))
        label = "master" if store.FIXED_WT.get("_master") and os.path.realpath(cwd) == os.path.realpath(store.FIXED_WT["_master"]) else (
            os.path.basename(os.path.dirname(cwd)) if b == k or b.startswith(k + "-") else b)
        rooms.setdefault(k, []).append({"label": label, "dir": b, "main": os.path.realpath(cwd) in wt})
    for v in rooms.values():
        v.sort(key=lambda s: (not s["main"], s["label"], s["dir"]))
    return rooms


_scan_lock = threading.Lock()


def room_sessions():
    """{방 키: [{label, dir, main}]} (SCAN_TTL 초 캐시). 확인은 한 번에 하나만, 그동안 다른 요청은 지난 값을 바로 받는다."""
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
    import json
    print(json.dumps(room_sessions(), ensure_ascii=False, indent=1))
