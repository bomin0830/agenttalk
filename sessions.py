"""방별로 지금 실제로 켜져 있는 Claude 세션과, 방 카드 한 장 「지금 하는 일 한 줄 · 진행중 n%」 (LLM 없음).

켜짐 판단(실제 상태): `ps` 한 번으로 claude 프로세스를, `lsof -d cwd` 한 번으로 그 작업 폴더를 찾아 방에 붙인다
(room.json agent.worktree 와 같거나, 폴더 이름이 방 키).
방마다 카드 한 장(card): 방 에이전트 마지막 보고와 티켓 폴더 세션(예: backend/T-1229-1)의
events_dir/<레포>-<폴더>.log 마지막 줄(설정했을 때). 한 줄 = 에이전트가 at.py now 로 적은 「지금 하는 일」, 없으면 진행 보고 주제 + 「중」.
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
    b = os.path.basename(cwd.rstrip("/\\"))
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


TOPIC_MAX = 40


def topic(s, n=TOPIC_MAX):
    """보고 글 → 「지금 하는 일」 주제: 첫 줄에서 머리(「[…] 워크스페이스 —」·날짜 「[12-29 …]」)를 빼고,
    「[제목]」·「「제목」」 으로 시작하면 그 제목, 아니면 「—」 앞만(없으면 첫 문장), n 자.
    「이어서 ○○ 시작」 은 「○○」 만. 대화·답장 꼬리는 쓰지 않는다."""
    s = next((l.strip() for l in str(s or "").splitlines() if l.strip()), "")
    if s.startswith("[") and " — " in s and "]" in s.split(" — ", 1)[0]:
        head, rest = s.split(" — ", 1)
        if re.match(r"^\[[^\]]*\]\s*[\w.\-]+(?:\s*/\s*[\w.\-]+)*$", head):  # 「[12-29 KST] backend/PROJ-1 — …」 머리
            s = rest
    s = re.sub(r"^(?:\[\s*\d{1,2}-\d{1,2}\b[^\]]*\]\s*)+", "", s)  # 「[12-29 추가 반영]」 날짜 머리
    m = re.match(r"^(?:\[([^\]]+)\]|「([^」]+)」)\s*", s)  # 「[알림 안 온 원인] 환경 탓 — …」 → 괄호 안 제목
    if m:
        g = (m.group(1) or m.group(2)).strip()
        tag = " " not in g or re.match(r"^(?:[A-Z][A-Z0-9]*-\d+|PR\s*#?\d+)\b", g)  # 「[PROJ-12]」「[PR #12]」「[완료]」 꼬리표 → 떼고 본문
        if not tag:
            s = g
        elif s.startswith("["):
            s = s[m.end():]
    s = re.split(r"\s*—\s*", s, 1)[0]
    s = re.split(r"(?<=[.!?。])\s|[.!?。]$", s, 1)[0]
    s = re.sub(r"\s*\(\d{1,3}%\)", "", s).strip().rstrip(":：,·.!?。").strip()
    s = re.sub(r"^이어서\s+", "", s)
    s = re.sub(r"(?:\s+|\s*(?:을|를)\s*)시작(?:합니다|했습니다|함)?$", "", s).strip()
    return s[:n].rstrip() + ("…" if len(s) > n else "")


# 하는 일이 아니라 결과·판정인 주제(「환경 탓」「테스트 통과」「… 원인」) — 「중」 을 붙이지 않는다
VERDICT = re.compile(r"(?:끝|끝남|끝냄|완료|탓|통과|실패|원인|결과|성공|막힘|없음|아님|있음|맞음|됨|함|켬|"
                     r"했습니다|됐습니다|었습니다|았습니다|합니다|입니다|습니다|했음|됐음)$")


def _doing(t):
    """주제 → 「… 중」(이미 「중」 으로 끝나면 그대로). 결과·판정 말(「환경 탓」「… 원인」)이면 하는 일이 아니므로 「진행 중」."""
    t = (t or "").rstrip()
    if not t or t.endswith("중"):
        return t
    return "진행 중" if VERDICT.search(re.sub(r"\s*\([^()]*\)$", "", t.rstrip("…"))) else t + " 중"


def _activity(top, reps, t0):
    """보고 대신 쓰는 한 줄 = 하는 일. 보고 단계(진행·완료 빼고)가 있으면 「<단계> 중」 — 보고 내용(발견·결과)은 쓰지 않는다.
    단계가 테스트이고 6시간 안 테스트 보고가 실기기(device-test 세션·「실기기」)면 「실기기 테스트 중」. 단계가 없으면 주제 + 「중」."""
    st = top.get("stage") or ""
    if st and st not in ("진행", "완료"):
        if st == "테스트" and any(x["stage"] == "테스트" and t0 - x["ts"] <= STALE and ("device-test" in str(x["from"]) or "실기기" in x["text"])
                                for x in reps) or (st == "테스트" and "device-test" in str(top.get("from"))):
            return "실기기 테스트 중"
        return st + " 중"
    return _doing(top["text"])


def _log_now(label, d):
    """티켓 폴더 세션의 board-events 마지막 줄 → {from, text(주제만), pct, done, cand, ts}. 로그 이름은 <저장소>-<폴더> 또는 <저장소>_<폴더>."""
    if not store.EVENTS_DIR:
        return None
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
        done = "완료" in (p[1], p[3])
        return {"from": os.path.basename(path)[:-4], "text": topic(body), "stage": p[3] if p[3] != "-" else "", "pct": min(100, int(m.group(1))) if m else None,
                "done": done, "cand": p[1] == "진행" and not done, "ts": _log_ts(p[0])}
    return None


def _cand(rp):
    """방 보고 중 「지금 하는 일」 로 쓸 수 있는 것: 끝나지 않았고, 「--stage 진행」 이거나 %가 있는 비답장 보고.
    사용자 글에 답한 보고(단계 없음·기획 등)는 대화라 쓰지 않는다."""
    return not rp["done"] and (rp["stage"] == "진행" or (rp["pct"] is not None and not rp["reply"]))


def card(r, sess):
    """방 카드 하나 {text, pct, st: run|idle, ts, alive, src}. r = store.summary 결과, sess = 그 방의 켜진 세션 목록.
    1) 에이전트가 적은 now.json(at.py now) — STALE 초 안이고, 그 뒤 같은 이름의 완료 보고가 없을 때.
    2) 없으면 보내는 이마다 마지막 「진행」/「완료」 보고를 보고, 아직 진행인 것 중 가장 최근(STALE 초 안) 보고의 주제 + 「중」.
       레포 세션 board-events 마지막 줄도 같은 방식(주제만). % = 그 보고의 %, 없으면 STALE 안 (끝나지 않은 이의) 마지막 %.
    진행중 = 켜진 세션이 있고 한 줄이 있을 때. 그 밖엔 대기 중(한 줄·% 없음)."""
    t0 = time.time()
    reps = [dict(x, ts=_epoch(x["ts"])) for x in (r.get("reports") or [])]
    reps = [x for x in reps if x["ts"]]
    last = max((x["ts"] for x in reps), default=None)
    out = {"text": "", "pct": None, "st": "idle", "ts": last, "alive": len(sess), "src": ""}
    if not sess:
        return out
    nw = r.get("now")
    if nw:
        ts = _epoch(nw.get("ts"))
        later_done = any(x["done"] and x["from"] == nw.get("from") and x["ts"] > (ts or 0) for x in reps)
        if ts and 0 <= t0 - ts + 60 <= STALE + 60 and not later_done:
            return dict(out, text=(lambda t: t if t.endswith("중") else t + " 중")(str(nw["text"])[:store.NOW_MAX].rstrip()), pct=store._pct(nw.get("pct")), st="run", ts=ts, src="now")
    per = {}  # 보내는 이 → 마지막 진행·완료 기록
    for x in reps:
        if x["done"] or _cand(x):
            per[x["from"]] = {"from": x["from"], "text": topic(x["text"]), "stage": x["stage"], "done": x["done"], "ts": x["ts"], "pct": x["pct"]}
    for s in sess:
        if not s["main"]:
            w = _log_now(s["label"], s["dir"])
            if w and w["ts"] and (w["done"] or w["cand"]) and (w["from"] not in per or per[w["from"]]["ts"] <= w["ts"]):
                per[w["from"]] = {"from": w["from"], "text": w["text"], "stage": w["stage"], "done": w["done"], "ts": w["ts"], "pct": w["pct"]}
    live = [v for v in per.values() if not v["done"] and v["text"] and -60 <= t0 - v["ts"] <= STALE]
    if not live:
        return out
    top = max(live, key=lambda v: v["ts"])
    pct = top["pct"] if top["pct"] is not None else next(  # 한 줄을 준 보고의 %, 없으면 6시간 안 마지막 %(그 뒤 같은 이의 완료가 없는 것)
        (x["pct"] for x in reversed(reps) if not x["done"] and x["pct"] is not None and t0 - x["ts"] <= STALE
         and not (per.get(x["from"], {}).get("done") and per[x["from"]]["ts"] >= x["ts"])), None)
    return dict(out, text=_activity(top, reps, t0), pct=pct, st="run", ts=top["ts"], src="report")


def _scan():
    pids = _procs()
    cwds = _cwds(pids)
    try:  # stream runner 에이전트(창 없이 뜬 claude)는 상태 파일로도 더한다(Windows 처럼 ps·lsof 가 없어도 보이게)
        import stream_agent
        for i, cwd in enumerate(stream_agent.running().values()):
            if cwd not in cwds.values():
                pids.append(-1 - i)
                cwds[-1 - i] = cwd
    except Exception:
        pass
    wt, keys = _room_map()
    seen = set()
    rooms = {}
    for pid in pids:
        cwd = cwds.get(pid)
        k = _room_of(cwd, wt, keys) if cwd else None
        if not k or (k, cwd) in seen:  # 같은 폴더에 Claude 가 여럿이어도 세션 한 줄
            continue
        seen.add((k, cwd))
        b = os.path.basename(cwd.rstrip("/\\"))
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
