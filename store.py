"""AgentTalk 저장소: docs/rooms/<키>/messages.jsonl(덧붙이기만) 읽기·쓰기·접기. LLM 없음."""
import hashlib, json, os, random, re, shutil
from datetime import datetime, timedelta, timezone
import config

ROOT = config.ROOT  # 문서 상대 경로의 기준 폴더(config root)
ROOMS = os.environ.get("AGENTTALK_ROOMS") or config.path("rooms_dir", "docs/rooms")
EVENTS_DIR = os.environ.get("AGENTTALK_EVENTS") or config.path("events_dir")  # 선택: 옛 board-events 로그 폴더(없으면 다리 끔)
BRIDGE = bool(EVENTS_DIR) and os.environ.get("BRIDGE_TO_EVENTS", "1") == "1"  # 방 글을 옛 board-events 형식으로도 씀
KST = timezone(timedelta(hours=config.get("utc_offset_hours", 9)))
FIXED = {k: v.get("title", k) for k, v in config.FIXED_ROOMS.items()}
FIXED_WT = {k: config.abspath(v.get("worktree")) for k, v in config.FIXED_ROOMS.items()}
KEY_RE = re.compile(r"^(?:[A-Z][A-Z0-9]+-\d+|T-\d{4}(?:-\d+)?" + "".join("|" + re.escape(k) for k in FIXED) + r")$")
TYPES = ("REPORT", "QUESTION", "DECISION", "TEXT", "RESOLVE")
MASTER = config.MASTER
OWN_WATCH = {k for k, v in config.FIXED_ROOMS.items() if v.get("own_watch")}  # 자기 에이전트가 따로 감시하는 고정 방(watch --all 에서 뺌)


def fixed_owner(key):
    """고정 방·에이전트 없는 방의 글에 답하는 에이전트 이름."""
    return (config.FIXED_ROOMS.get(key) or {}).get("owner") or MASTER


def now():
    return datetime.now(KST)


def new_id(t=None):
    t = t or now()
    return "m-" + t.strftime("%Y%m%dT%H%M%S") + "-%06d%02x" % (t.microsecond, random.randrange(256))


# 티켓 1개 = 방 1개. 합친 방의 옛 키 → 새 키(post·watch·화면 주소 모두 새 방으로)
ALIASES = os.path.join(ROOMS, ".aliases.json")
# 워크스페이스 이름 → 방 키(레포 워크스페이스는 방을 따로 갖지 않고 티켓 방에 보고)
WS_ROOMS = os.path.join(ROOMS, ".ws-rooms.json")


def aliases():
    return read_json(ALIASES, {}) or {}


def resolve(key):
    seen = set()
    al = aliases()
    while key in al and key not in seen:
        seen.add(key)
        key = al[key]
    return key


def room_dir(key):
    if not KEY_RE.match(key or ""):
        raise ValueError("bad key")
    return os.path.join(ROOMS, resolve(key))


def append_line(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)


def write_json(path, obj):
    tmp = path + ".tmp%d" % os.getpid()
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


# 제목 끝의 레포 꼬리(「 서버」「(앱)」 등)를 떼어 같은 작업을 한 방으로 모은다
REPO_TAIL = re.compile(r"\s*(?:\((?:앱|웹|서버|어드민|API|api|admin|app|web)\)|\s(?:앱|웹|서버|어드민))\s*$")


def base_title(title):
    t = re.sub(r"\s+", " ", title or "").strip()
    return REPO_TAIL.sub("", t).strip() or t


def room_info(key):
    info = read_json(os.path.join(room_dir(key), "room.json"), None)
    if info is None and key in FIXED:
        info = {"key": key, "title": FIXED[key], "fixed": True, "repos": [], "agent": {"worktree": FIXED_WT[key], "state": "fixed"}}
    return info


def ensure_room(key, title, source="manual", repos=None, jira=None):
    d = room_dir(key)
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "room.json")
    info = read_json(p)
    if info is None:
        info = {"key": key, "title": title or key, "jira": jira, "fixed": key in FIXED, "repos": repos or [],
                "agent": {"worktree": FIXED_WT.get(key), "state": "fixed" if key in FIXED else "none"},
                "createdAt": now().isoformat(timespec="seconds"), "source": source}
        write_json(p, info)
    return info


def update_room(key, **kw):
    p = os.path.join(room_dir(key), "room.json")
    info = read_json(p) or room_info(key) or {"key": key}
    for k, v in kw.items():
        if isinstance(v, dict) and isinstance(info.get(k), dict):
            info[k].update(v)
        else:
            info[k] = v
    write_json(p, info)
    return info


_cache = {}
_seq = {}


def messages(key):
    p = os.path.join(room_dir(key), "messages.jsonl")
    try:
        st = os.stat(p)
    except OSError:
        return []
    sig = (st.st_mtime_ns, st.st_size)
    hit = _cache.get(p)
    if hit and hit[0] == sig:
        return hit[1]
    out = []
    with open(p, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if isinstance(m, dict) and m.get("id") and m.get("type") in TYPES:
                out.append(m)
    _seq[p] = {m["id"]: i for i, m in enumerate(out)}  # 파일에 적힌 순서(같은 초에 올라온 글은 id 순서가 올린 순서와 다를 수 있음)
    out.sort(key=lambda m: m["id"])
    _cache[p] = (sig, out)
    return out


def file_order(key):
    """{글 id: 파일 줄 순번}. messages() 를 먼저 불러 캐시를 채운다."""
    messages(key)
    return _seq.get(os.path.join(room_dir(key), "messages.jsonl"), {})


def post(key, msg):
    """한 줄 덧붙이고 저장한 메시지를 돌려준다. msg 에 id·ts 가 없으면 채운다."""
    t = now()
    m = dict(msg)
    m.setdefault("id", new_id(t))
    m.setdefault("ts", t.isoformat(timespec="seconds"))
    if m.get("type") not in TYPES:
        raise ValueError("bad type")
    append_line(os.path.join(room_dir(key), "messages.jsonl"), m)
    return m


def resolves(r, d):
    """RESOLVE 글 r 이 결정 카드 d 를 닫는 것으로 인정되나. 에이전트(role=agent)가 쓴 것은 무시.
    권한 카드(permReq)는 사용자 답(role=user)과 hook 이 닫은 것(role=system, CLOSED)만."""
    if r.get("type") != "RESOLVE" or r.get("role") == "agent":
        return False
    if (d or {}).get("permReq"):
        return r.get("role") == "user" or (r.get("role") == "system" and r.get("result") == "CLOSED")
    return True


def fold(key):
    """화면용: 결정 상태·인용 글을 붙인 메시지 목록."""
    ms = messages(key)
    seq = file_order(key)
    by = {m["id"]: m for m in ms}
    res = {}
    for m in ms:
        if m["type"] == "RESOLVE" and m.get("ref") and resolves(m, by.get(m["ref"])):
            res.setdefault(m["ref"], m)
    out = []
    for m in ms:
        if m["type"] == "RESOLVE" or m.get("toAgent"):  # toAgent 글은 방 에이전트에게만(12-10 티켓 방 1:1)
            continue
        x = dict(m)
        x["seq"] = seq.get(m["id"], 0)
        if m["type"] == "DECISION":
            r = res.get(m["id"])
            x["status"] = r["result"] if r else "PENDING"
            if r:
                x["resolution"] = {k: r.get(k) for k in ("result", "choice", "choices", "note", "ts", "from")}
        if m.get("replyTo") and m["replyTo"] in by:
            o = by[m["replyTo"]]
            x["quote"] = {"id": o["id"], "from": o.get("from"), "role": o.get("role"),
                          "text": snippet(o), "image": (o.get("images") or [None])[0]}
        out.append(x)
    return out


# ---- 방 공지(카카오톡처럼 방마다 1개) ----------------------------------------------
# docs/rooms/<키>/notice.json = {id, from, role, text, by, ts}. 새로 고정하면 바꿔 쓰고, 해제하면 지운다.
# 원래 글 내용을 복사해 두므로 원래 글이 없어져도 공지 줄은 그대로 보인다. messages.jsonl 에 쓰지 않아 Web Push·watch 대상이 아니다.
NOTICE_MAX = 2000


def _notice_path(key):
    return os.path.join(room_dir(key), "notice.json")


def notice(key):
    n = read_json(_notice_path(key), None)
    return n if isinstance(n, dict) and n.get("id") else None


def notice_text(m):
    if m.get("type") == "DECISION":
        s = "[결정요청] " + "\n".join(x for x in (m.get("title"), m.get("text")) if x)
    else:
        s = m.get("text") or ("📷 사진" if m.get("images") else "📎 " + ", ".join(f["name"] for f in m["files"]) if m.get("files") else "")
    return s.strip()[:NOTICE_MAX]


def set_notice(key, mid, by):
    """mid 글을 이 방 공지로(있던 공지는 바뀜). 없는 글·결정 처리 줄·에이전트 전용 글·시스템 줄·중단 줄이면 ValueError."""
    m = next((x for x in messages(key) if x["id"] == mid), None)
    if not m or m["type"] == "RESOLVE" or m.get("toAgent") or m.get("role") == "system" or m.get("kind") == "stop":
        raise ValueError("bad_notice")
    n = {"id": mid, "from": m.get("from") or "", "role": m.get("role") or "", "text": notice_text(m),
         "by": re.sub(r"[\x00-\x1f\x7f]", " ", str(by or "user"))[:60], "ts": now().isoformat(timespec="seconds")}
    write_json(_notice_path(key), n)
    return n


def clear_notice(key, mid=None):
    """mid 를 주면 지금 공지가 그 글일 때만 지운다(다른 곳에서 막 바꾼 새 공지를 옛 화면이 지우지 않게). 지금 공지가 다르면 ValueError(notice_changed)."""
    if mid:
        cur = notice(key)
        if cur and cur["id"] != mid:
            raise ValueError("notice_changed")
    try:
        os.remove(_notice_path(key))
        return True
    except FileNotFoundError:
        return False


# ---- 답장 입력중 표시 ----------------------------------------------------------
# docs/rooms/<키>/.typing.json = {사용자 글 id: {"agent": 이름, "ts": iso}}. watch 가 글을 내보낼 때 기록,
# 같은 방에 에이전트가 post 하면 해제(--reply 면 그 글만, 아니면 전부), TYPING_TTL 넘으면 자동 해제.
TYPING_TTL = 600


def _typing_path(key):
    return os.path.join(room_dir(key), ".typing.json")


def typing(key):
    """살아 있는 입력중 목록 [{id, agent, ts}] (오래된 것은 뺌)."""
    d = read_json(_typing_path(key), {}) or {}
    cut = now() - timedelta(seconds=TYPING_TTL)
    out = []
    for mid, v in d.items():
        try:
            if datetime.fromisoformat(v["ts"]) >= cut:
                out.append({"id": mid, "agent": v.get("agent") or "agent", "ts": v["ts"]})
        except (KeyError, TypeError, ValueError):
            pass
    return sorted(out, key=lambda x: x["id"])


def set_typing(key, ids, agent):
    if not ids:
        return
    d = {x["id"]: {"agent": x["agent"], "ts": x["ts"]} for x in typing(key)}
    t = now().isoformat(timespec="seconds")
    for mid in ids:
        d[mid] = {"agent": agent, "ts": t}
    write_json(_typing_path(key), d)


def clear_typing(key, mid=None):
    """mid 가 있으면 그 글만, 없으면 방 전체 해제."""
    p = _typing_path(key)
    if not os.path.exists(p):
        return
    d = {x["id"]: {"agent": x["agent"], "ts": x["ts"]} for x in typing(key)}
    if mid:
        d.pop(mid, None)
    else:
        d = {}
    write_json(p, d)


# ---- at.py work 로 등록한 백그라운드 일(화면 「진행」 창의 master 한 줄) ---------------------------------
# 실제 켜진 세션은 sessions.py 가 ps·lsof 로 본다. 여기는 master 가 지금 하는 일을 at.py work 로 등록한 것:
# docs/rooms/.work.json, 24시간 지나면 빠짐
LIVE_MAX = 24 * 3600
WORK = os.path.join(ROOMS, ".work.json")


def _age(ts):
    try:
        return (now() - datetime.fromisoformat(ts)).total_seconds()
    except (TypeError, ValueError):
        return LIVE_MAX + 1


def first_line(s, n=80):
    s = (str(s or "").strip().split("\n") or [""])[0].strip()
    return s[:n] + ("…" if len(s) > n else "")


def work_items():
    """등록된 백그라운드 일 중 24시간 안의 것 {id: {...}}."""
    d = read_json(WORK, {})
    if not isinstance(d, dict):  # 깨진 파일이면 비운 것으로 본다(목록·감시가 죽지 않게)
        d = {}
    out = {k: v for k, v in d.items() if isinstance(v, dict) and _age(v.get("ts")) < LIVE_MAX}
    if out and os.path.exists(ALIASES):  # 방을 합쳤으면 옛 키로 등록한 일도 새 방으로
        for v in out.values():
            v["room"] = resolve(str(v.get("room") or ""))
    return out


def _work_edit(fn):
    """.work.json 을 잠그고 고친다(여러 서브에이전트가 동시에 써도 안 겹치게). 지난 것은 이때 지운다."""
    import fcntl
    os.makedirs(ROOMS, exist_ok=True)
    with open(WORK + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = work_items()
        r = fn(d)
        write_json(WORK, d)
        return r


def work_start(key, sender, title, reply=None):
    t = now()
    wid = "w" + t.strftime("%m%d%H%M%S") + "%04x" % random.randrange(65536)
    item = {"room": key, "from": sender, "title": first_line(title, 120), "ts": t.isoformat(timespec="seconds")}
    if reply:
        item["reply"] = reply

    def f(d):
        d[wid] = item
    _work_edit(f)
    return wid


def work_progress(wid, pct):
    def f(d):
        if wid not in d:
            return False
        d[wid]["pct"] = max(0, min(100, int(pct)))
        return True
    return _work_edit(f)


def work_done(wid):
    return _work_edit(lambda d: d.pop(wid, None) is not None)


# ---- 방 「지금 하는 일」(at.py now) ---------------------------------------------------
# docs/rooms/<키>/now.json = {text, pct?, from, ts}. 에이전트가 일을 시작·단계가 바뀔 때 직접 적고, 끝나면 지운다(--clear).
# 진행 칩 방 카드의 첫째 출처(sessions.card). 없거나 오래됐으면 보고 주제로 대신한다.
NOW_MAX = 40


def _now_path(key):
    return os.path.join(room_dir(key), "now.json")


def room_now(key):
    d = read_json(_now_path(key), None)
    return d if isinstance(d, dict) and str(d.get("text") or "").strip() else None


def set_now(key, sender, text, pct=None):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if not text:
        raise ValueError("empty")
    text = re.sub(r"\s+중$", "", text)[:NOW_MAX]  # 화면이 「… 중」 을 붙이므로 끝 「중」 은 뺀다
    d = {"text": text, "from": sender, "ts": now().isoformat(timespec="seconds")}
    if _pct(pct) is not None:
        d["pct"] = _pct(pct)
    write_json(_now_path(key), d)
    return d


def clear_now(key):
    try:
        os.remove(_now_path(key))
        return True
    except FileNotFoundError:
        return False


def _pct(v):
    """0~100 정수, 숫자가 아니면(NaN 등 포함) None."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (float("inf"), float("-inf")):
        return None
    return max(0, min(100, int(v)))


def room_work(key, ms, works=None):
    """방 하나에 등록된 백그라운드 일 [{id, from, title, ts, pct?, msg?}] (오래된 것부터). 사용자가 관련 글을 중단했으면 뺀다."""
    by = {m["id"] for m in ms}
    stopped = {m.get("stopRef") for m in ms if m.get("kind") == "stop"}
    out = []
    for wid, w in (work_items() if works is None else works).items():
        if w.get("room") != key or (w.get("reply") and w["reply"] in stopped):
            continue
        x = {"id": wid, "from": w.get("from") or "agent", "title": w.get("title") or "작업", "ts": w["ts"]}
        if w.get("reply") in by:
            x["msg"] = w["reply"]
        if _pct(w.get("pct")) is not None:
            x["pct"] = _pct(w.get("pct"))
        out.append(x)
    return sorted(out, key=lambda x: x["ts"])


def safe_name(name):
    """첨부 파일명 정리: 경로·제어문자 제거, 앞 점 제거, 길이 제한."""
    n = os.path.basename(str(name or "").replace("\\", "/"))
    n = re.sub(r'[\x00-\x1f\x7f/:*?"<>|]', "_", n).strip().lstrip(".").strip()
    if len(n) > 120:
        b, e = os.path.splitext(n)
        n = b[:120 - len(e[:20])] + e[:20]
    return n or "file"


def save_file(key, raw, name, i=0):
    """방 폴더 files/ 에 저장하고 메시지에 넣을 {name,path,size,mime} 를 돌려준다."""
    import mimetypes
    name = safe_name(name)
    fdir = os.path.join(room_dir(key), "files")
    os.makedirs(fdir, exist_ok=True)
    t = now()
    fname = t.strftime("%Y%m%d-%H%M%S") + f"-{i}{t.microsecond:06d}-" + name
    with open(os.path.join(fdir, fname), "xb") as f:
        f.write(raw)
    return {"name": name, "path": "files/" + fname, "size": len(raw), "mime": mimetypes.guess_type(name)[0] or "application/octet-stream"}


def snippet(m, n=80):
    if m.get("type") == "DECISION":
        s = "[결정요청] " + (m.get("title") or m.get("text") or "")
    else:
        s = m.get("text") or ("📷 사진" if m.get("images") else "📎 " + ", ".join(f["name"] for f in m["files"]) if m.get("files") else "")
    s = re.sub(r"\s+", " ", s)
    return s[:n] + ("…" if len(s) > n else "")


def summary(key, works=None):
    info = room_info(key) or {"key": key, "title": key}
    ms = fold(key)
    read = (read_json(os.path.join(room_dir(key), "read.json"), {}) or {}).get("lastRead", "")
    pending = [m for m in ms if m["type"] == "DECISION" and m["status"] == "PENDING"]
    last = ms[-1] if ms else None
    unread = sum(1 for m in ms if m["id"] > read and m.get("role") != "user")
    me = {key, os.path.basename(str((info.get("agent") or {}).get("worktree") or "").rstrip("/"))}  # 방 에이전트 이름(방 키 또는 작업 폴더 이름)
    rep = next((m for m in reversed(ms) if m["type"] == "REPORT" and m.get("role") == "agent" and m.get("from") in me), None)
    return {"key": key, "title": info.get("title", key), "fixed": bool(info.get("fixed")),
            "pinned": key in FIXED or bool(info.get("pinned")), "repos": info.get("repos", []),
            "jira": info.get("jira"), "agentState": (info.get("agent") or {}).get("state", "none"),
            "lastTs": last["ts"] if last else info.get("createdAt", ""), "lastId": last["id"] if last else "",
            "lastRole": last.get("role", "") if last else "", "lastFrom": last.get("from", "") if last else "",
            "lastType": last.get("type", "") if last else "",
            "preview": snippet(last) if last else "새 채팅방이 개설되었습니다.",
            "unread": unread, "pending": [{"id": m["id"], "title": re.sub(r"\s+", " ", m.get("title") or m.get("text") or "")[:80]} for m in pending],
            "agents": sorted({m.get("from") for m in ms if m.get("role") == "agent" and m.get("from")}),
            "typing": [x["agent"] for x in typing(key)], "work": room_work(key, ms, works),
            "report": {"text": first_line(rep.get("text"), 300), "pct": _pct(rep.get("progress")),
                       "done": bool(rep.get("done")) or rep.get("stage") == "완료", "ts": rep["ts"], "stage": rep.get("stage") or ""} if rep else None,  # 방 에이전트 마지막 보고
            "reports": [{"from": m.get("from"), "text": first_line(m.get("text"), 300), "pct": _pct(m.get("progress")), "stage": m.get("stage") or "",
                         "done": bool(m.get("done")) or m.get("stage") == "완료", "reply": bool(m.get("replyTo")), "ts": m["ts"]}
                        for m in ms if m["type"] == "REPORT" and m.get("role") == "agent"][-40:],  # 진행 칩 대신 쓰기(sessions.card), 화면엔 안 보냄
            "now": room_now(key)}


def list_rooms():
    out = []
    if not os.path.isdir(ROOMS):
        return out
    works = work_items()
    for k in sorted(os.listdir(ROOMS)):
        if k.startswith(".") or k == "_archive" or not KEY_RE.match(k):
            continue
        if os.path.isdir(os.path.join(ROOMS, k)):
            out.append(summary(k, works))
    return out


def mark_read(key):
    ms = messages(key)
    if ms:
        write_json(os.path.join(room_dir(key), "read.json"), {"lastRead": ms[-1]["id"]})


def archive(key):
    d = room_dir(key)
    dst = os.path.join(ROOMS, "_archive", key + "-" + now().strftime("%Y%m%d-%H%M"))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.move(d, dst)
    return dst


# ---- 옛 board-events 형식 다리 -------------------------------------------------
BRIDGED = os.path.join(ROOMS, ".bridged")


def target_of(key):
    if key.startswith("_"):
        return "티켓 외: " + FIXED.get(key, key)
    if key.startswith("T-"):
        info = room_info(key) or {}
        return "티켓 외: " + info.get("title", key)
    return key


def old_line(key, m):
    t = datetime.fromisoformat(m["ts"]).astimezone(KST)
    typ, badge = m["type"], m.get("badge")
    kind = {"REPORT": "완료" if m.get("done") else "진행", "QUESTION": "할 것" if badge == "todo" else "질문",
            "DECISION": "확인할 것" if badge == "check" else "결정 필요", "TEXT": "진행"}.get(typ, "진행")
    text = m.get("text", "")
    if typ == "DECISION":
        text = (m.get("title") + " — " if m.get("title") else "") + text
        opts = m.get("options") or []
        if opts and badge != "check":
            text += (" — 선택지(중복 선택 가능): " if m.get("multi") else " — 선택지: ") + "; ".join(
                f"{o.get('key', '')}{'(권장)' if o.get('recommended') else ''} {o.get('label', '')}" + (f" — {o['why']}" if o.get("why") else "")
                for o in opts)
    if m.get("progress") is not None:
        text += f" ({m['progress']}%)"
    text = re.sub(r"\s+", " ", text).replace(" | ", " ／ ").strip()
    doc = (m.get("docs") or ["-"])[0]
    return " | ".join([t.strftime("%m-%d %H:%M"), kind, target_of(key), m.get("stage") or "-", text, doc])


def bridge_out(key, m, fname=None):
    """방 글 → <events_dir>/<from>.log (master 감시가 그대로 알리게). 들여오기에서 다시 안 들어오게 해시를 남긴다."""
    if not BRIDGE or m.get("role") == "system":
        return
    line = old_line(key, m)
    name = fname or (re.sub(r"[^\w.\-가-힣 ]", "_", m.get("from") or "agenttalk") + ".log")
    with open(BRIDGED, "a", encoding="utf-8") as f:
        f.write(hashlib.sha1(line.encode()).hexdigest() + "\n")
    fd = os.open(os.path.join(EVENTS_DIR, name), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        os.write(fd, (line + "\n").encode("utf-8"))
    finally:
        os.close(fd)


def bridged_set():
    try:
        with open(BRIDGED, encoding="utf-8") as f:
            return {l.strip() for l in f if l.strip()}
    except OSError:
        return set()
