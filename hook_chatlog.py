#!/usr/bin/env python3
"""Stop hook: 터미널에 사람이 직접 친 질문과 그 턴의 마지막 답을 AgentTalk 방에 TEXT 로 남긴다 (chat-log 대체).

방: 세션 cwd 로 정한다 — 고정 방 worktree(config fixed_rooms, _master 는 기본 root) → 그 방, <workspaces_dir>/<키> → <키>.
알림·Monitor·자동 프롬프트·Orca 자동화·대화 압축 요약으로 시작한 턴은 적지 않는다(에이전트가 at.py post 로 직접 쓰므로 중복 방지).
세션별 상태(state/<session>.json)에 마지막으로 적은 질문 uuid 를 두고, 같은 세션을 여러 hook 이 불러도 한 번만 적는다(파일 잠금).
항상 exit 0, 출력 없음. 오류는 hook-error.log 에만.
"""
import fcntl, json, os, re, sqlite3, sys, time, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config, store

STATE = os.environ.get("AGENTTALK_HOOK_STATE", os.path.join(HERE, "state"))
ERR = os.path.join(HERE, "hook-error.log")
WORKSPACES = config.path("workspaces_dir")
IGNORE = ("Another Claude session sent a message", "<task-notification>", "<system-reminder>", "<agent-message",
          "<bash-input>", "<bash-stdout>", "<bash-stderr>", "<command-name>", "<local-command", "[Request interrupted",
          "[AgentTalk ", "AgentTalk 방 ", "<monitor", "Caveat:")
# Orca 자동화가 보낸 프롬프트: 출처 = Orca 에 등록된 자동화 prompt(읽기 전용). DB 를 못 읽을 때만 문구로 거른다.
ORCA_DB = config.path("orca_profile_db", "~/Library/Application Support/orca/profiles/local-default/profile-state.db")
AUTO_PREFIX = tuple(config.get("hook_skip_prefixes", []))  # 이 말로 시작하는 프롬프트(자동 실행 등)는 방에 적지 않음
COMPACT = "This session is being continued from a previous conversation"
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_auto_cache = None


def _norm(s):
    return _DATE.sub("<어제>", " ".join(s.split()))


def automation_prompts():
    global _auto_cache
    if _auto_cache is None:
        _auto_cache = []
        try:
            c = sqlite3.connect(f"file:{ORCA_DB}?mode=ro", uri=True, timeout=2)
            row = c.execute("select payload from profile_state_documents where domain='automations'").fetchone()
            c.close()
            _auto_cache = [_norm(a["prompt"]) for a in json.loads(row[0]) if a.get("prompt")] if row else []
        except Exception:
            pass
    return _auto_cache


def is_automation(s):
    """Orca 자동화 prompt 그 자체, 또는 자동화 prompt 안에 적힌 요청문(자동화가 다른 세션에 보내는 글)."""
    if AUTO_PREFIX and s.startswith(AUTO_PREFIX):
        return True
    n = _norm(s)
    return len(n) >= 20 and any(n == p or n in p for p in automation_prompts())


def is_human(d, s):
    """전사 user 줄 d(텍스트 s)가 사람이 직접 친 프롬프트인지."""
    if not s or d.get("isCompactSummary") or s.startswith(COMPACT):
        return False  # Claude 대화 압축 요약
    origin = d.get("origin")
    if isinstance(origin, dict) and origin.get("kind") not in (None, "human"):
        return False  # task-notification 등 시스템 주입
    if s.startswith(IGNORE) or (s.startswith(store.MASTER + ": 사용자가 ") and "답변을 중단함" in s):  # at.py interrupt_agent 재개 안내
        return False
    return not is_automation(s)
MAX_USER, MAX_ANS = 1500, 3500


def room_of(cwd):
    cwd = os.path.realpath(cwd or "")
    if WORKSPACES and cwd.startswith(WORKSPACES + "/"):  # 티켓 에이전트 워크트리
        name = cwd[len(WORKSPACES) + 1:].split("/")[0]
        if store.KEY_RE.match(name) and not name.startswith("_") and os.path.isdir(os.path.join(store.ROOMS, name)):
            return name
    for k, wt in sorted(store.FIXED_WT.items(), key=lambda x: -len(x[1] or "")):  # 고정 방 폴더(깊은 폴더 먼저)
        if wt and (cwd == wt or cwd.startswith(wt + "/")):
            return k
    return None


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return None
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return None


def turns(path):
    """[(uuid, ts, 사람 질문 or None(자동), 마지막 답)]"""
    out, cur = [], None
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("isSidechain") or d.get("isMeta"):
                continue
            t, msg = d.get("type"), d.get("message") or {}
            if t == "user":
                txt = text_of(msg.get("content"))
                if txt is None:
                    continue  # 도구 결과
                s = txt.strip()
                human = is_human(d, s)
                cur = [d.get("uuid"), d.get("timestamp"), s if human else None, ""]
                out.append(cur)
            elif t == "assistant" and cur is not None:
                txt = text_of(msg.get("content"))
                if txt and txt.strip():
                    cur[3] = txt.strip()
    return out


def clip(s, n, key, kind):
    if len(s) <= n:
        return s, None
    p = os.path.join(store.room_dir(key), time.strftime(f"chat-%m%d-%H%M%S-{kind}.md"))
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)
    return s[:600] + " … (전문: 문서)", os.path.relpath(p, store.ROOT)


def main():
    data = json.load(sys.stdin)
    if data.get("hook_event_name") not in (None, "Stop"):
        return
    key = room_of(data.get("cwd") or os.getcwd())
    tp, sid = data.get("transcript_path"), data.get("session_id") or "x"
    if not key or not tp or not os.path.isfile(tp):
        return
    if key in store.FIXED:
        store.ensure_room(key, store.FIXED[key])
    os.makedirs(STATE, exist_ok=True)
    sp = os.path.join(STATE, sid + ".json")
    with open(sp + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        st = store.read_json(sp, {}) or {}
        done = set(st.get("done", []))
        first = not st
        ts = turns(tp)
        for i, (uid, when, q, ans) in enumerate(ts):
            if not uid or uid in done:
                continue
            last = i == len(ts) - 1
            if first and not last:  # 처음 보는 세션: 지난 턴은 옛 chat-log 에 있으므로 이번 턴부터
                done.add(uid)
                continue
            if q is not None:
                qt, qd = clip(q, MAX_USER, key, "q")
                m = {"from": "user", "role": "user", "type": "TEXT", "text": qt, "via": "terminal"}
                if qd:
                    m["docs"] = [qd]
                um = store.post(key, m)
                if ans:
                    at, ad = clip(ans, MAX_ANS, key, "a")
                    a = {"from": store.fixed_owner(key) if key in store.FIXED else key, "role": "agent",
                         "type": "TEXT", "text": at, "replyTo": um["id"], "via": "terminal"}
                    if ad:
                        a["docs"] = [ad]
                    store.post(key, a)
            done.add(uid)
        st["done"] = list(done)[-3000:]
        store.write_json(sp, st)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        with open(ERR, "a") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + traceback.format_exc() + "\n")
    sys.exit(0)
