#!/usr/bin/env python3
"""Claude Code PermissionRequest hook: 에이전트가 권한을 물으면 그 방에 [허용]/[거절] 결정 카드를 올리고,
사용자가 누른 답을 Claude Code 에 돌려준다(터미널을 안 봐도 진행).

실제 동작(claude 2.1.352, --permission-mode default 로 확인): 터미널 권한 창은 hook 을 기다리지 않고 hook 과 동시에 뜬다.
먼저 답한 쪽이 적용된다. 터미널에서 먼저 답해도 Claude Code 는 hook 을 끝내지 않으므로, 전사(transcript)에 그 도구의
결과가 생기면 카드를 「터미널에서 먼저 답함」으로 닫고 끝낸다.

- 방: 세션 cwd 로 정한다(hook_chatlog.room_of 와 같음). 방을 못 찾으면 아무것도 안 한다(터미널 창만).
- 기다리는 시간: config permission_wait_sec(기본 1800초). 지나면 카드만 닫는다(거절하지 않음). 터미널 창은 그대로 떠 있다.
- 답은 사용자(role=user)가 고른 A(허용)·B(거절)/반려만 인정한다. 같은 계정의 다른 프로그램이 방 파일에 쓸 수 있으므로 보안 경계는 아니다.
- 출력: 허용/거절이면 hookSpecificOutput JSON, 그 밖(시간 초과·터미널에서 답함·오류)은 출력 없이 exit 0.
- SIGTERM·SIGHUP·SIGINT 를 받으면 카드를 닫고 끝낸다. 오류가 나면 방에 「터미널에 권한 창이 떠 있어요」를 남긴다.
"""
import json, os, re, signal, sys, time, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config, store, tmux_agent
from hook_chatlog import room_of

ERR = os.path.join(HERE, "hook-error.log")


# 방(파일)에 남기기 전에 가릴 비밀값: Authorization 헤더·Bearer 토큰·sk-/ghp_ 류 키·token=/password= 류 값
SECRET_RES = [
    (re.compile(r"(?i)(authorization\s*[:=]\s*)(?:(?:bearer|basic|token)\s+)?[^\s'\"]+"), r"\1***"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=\-]{6,}"), r"\1 ***"),
    (re.compile(r"\b(?:sk|pk|rk)-[A-Za-z0-9_\-]{6,}"), "***"),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat|xox[abposr]|glpat|AKIA)[A-Za-z0-9_\-]{6,}"), "***"),
    (re.compile(r"(?i)\b([\w\-]*(?:token|secret|passw(?:or)?d|pwd|api[_\-]?key|access[_\-]?key)[\w\-]*\s*[=:]\s*)(['\"]?)[^\s'\"&]+"), r"\1\2***"),
]


def redact(text):
    for r, sub in SECRET_RES:
        text = r.sub(sub, text)
    return text


def describe(tool, inp):
    """권한 요청을 쉬운 말 제목(「파일 읽기: 이름」 등)과 짧은 내용으로. JSON 원문은 쓰지 않고, 비밀값은 가린다."""
    what, detail = _describe(tool, inp if isinstance(inp, dict) else {})
    return redact(what), redact(detail)


def _short(v, n=60):
    v = re.sub(r"\s+", " ", str(v or "")).strip()
    return v[:n] + ("…" if len(v) > n else "")


def _describe(tool, inp):
    path = str(inp.get("file_path") or inp.get("notebook_path") or inp.get("path") or "")
    name = os.path.basename(path.rstrip("/")) or path
    if tool == "Bash":
        cmd = str(inp.get("command", ""))
        return f"명령 실행: {_short(inp.get('description') or cmd)}", "`" + cmd[:1500] + "`"
    if tool == "Read":
        return f"파일 읽기: {name}", path
    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        return f"파일 만들기·고치기: {name}", path
    if tool in ("Glob", "Grep"):
        return f"파일 찾기: {_short(inp.get('pattern'))}", path
    if tool == "WebFetch":
        return f"인터넷 페이지 보기: {_short(inp.get('url'))}", str(inp.get("url") or "")
    if tool == "WebSearch":
        return f"인터넷 검색: {_short(inp.get('query'))}", ""
    lines = [f"- {k}: {_short(v, 120)}" for k, v in inp.items() if isinstance(v, (str, int, float, bool))][:6]
    return f"도구 사용: {tool}", "\n".join(lines)


def post_card(key, tool, inp):
    what, detail = describe(tool, inp)
    return store.post(key, {"from": store.fixed_owner(key) if key in store.FIXED else key, "role": "agent", "type": "DECISION",
                            "permReq": tool, "title": f"허락이 필요해요 — {what}",
                            "text": f"에이전트가 이 일을 하려고 허락을 구합니다.\n{detail}".strip(),
                            "options": [{"key": "A", "label": "허용", "recommended": False, "why": "이번 한 번 하게 둡니다"},
                                        {"key": "B", "label": "거절", "recommended": False, "why": "하지 않게 합니다"}]})


def answer_of(m, ref):
    """RESOLVE 글 → "ALLOW"(사용자가 A 허용) / "DENY"(사용자가 B 거절·반려) / None(그 밖: 이 카드가 아니거나 사용자 답이 아님, CLOSED 등)."""
    if m.get("type") != "RESOLVE" or m.get("ref") != ref or m.get("role") != "user":
        return None
    if m.get("result") == "REJECTED" or (m.get("result") == "APPROVED" and m.get("choice") == "B"):
        return "DENY"
    if m.get("result") == "APPROVED" and m.get("choice") == "A":
        return "ALLOW"
    return None


def tool_state(transcript, tool, inp):
    """전사(jsonl)에서 이 권한 요청의 도구 호출 상태: (tool_use id 또는 None, 결과가 이미 있나).
    권한 창은 hook 과 동시에 터미널에도 떠 있어, 사용자가 터미널에서 먼저 답하면 전사에 tool_result 가 생긴다."""
    uid, done = None, set()
    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    c = (json.loads(line).get("message") or {}).get("content")
                except ValueError:
                    continue
                for b in c if isinstance(c, list) else []:
                    if not isinstance(b, dict):
                        continue
                    if b.get("type") == "tool_use" and b.get("name") == tool and b.get("input") == inp:
                        uid = b.get("id")
                    elif b.get("type") == "tool_result":
                        done.add(b.get("tool_use_id"))
    except (OSError, TypeError):
        return None, False
    return uid, bool(uid) and uid in done


def wait_answer(key, ref, wait, step=1.0, answered_elsewhere=None):
    """카드 답을 기다린다. 반환: "ALLOW" / "DENY" / "TERMINAL"(터미널에서 먼저 답함) / None(시간 초과)."""
    end = time.time() + wait
    while time.time() < end:
        for m in store.messages(key):
            a = answer_of(m, ref)
            if a:
                return a
        if answered_elsewhere and answered_elsewhere():
            return "TERMINAL"
        time.sleep(step)
    return None


def wait_text(sec):
    return f"{sec // 60}분" if sec >= 60 else f"{sec}초"


def output(answer):
    d = {"behavior": "allow"} if answer == "ALLOW" else {"behavior": "deny", "message": "사용자가 AgentTalk 방에서 거절했습니다. 다른 방법을 찾거나 방에 물어보세요."}
    return {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": d}}


STATE = {"key": None, "card": None}  # 신호·오류 때 정리할 방·카드


def attach_hint(key):
    return f"tmux attach -t {tmux_agent.session_name(key)} (나올 때 Ctrl-b d)"


def close_card(note):
    """열린 카드를 닫는다(사용자 답이 아직 없을 때만)."""
    key, card = STATE["key"], STATE["card"]
    if not (key and card) or any(m["type"] == "RESOLVE" and m.get("ref") == card for m in store.messages(key)):
        return False
    store.post(key, {"from": "system", "role": "system", "type": "RESOLVE", "ref": card, "result": "CLOSED", "note": note})
    return True


def on_signal(signum, frame):
    """Claude Code 가 hook 을 끝낼 때(터미널 창에서 먼저 답함·세션 종료·중단): 카드를 닫고 끝낸다."""
    try:
        close_card("터미널에서 먼저 답했거나 에이전트가 멈춰 닫힘")
    finally:
        os._exit(0)


def main():
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, on_signal)
    data = json.load(sys.stdin)
    if data.get("hook_event_name") not in (None, "PermissionRequest"):
        return
    key = room_of(data.get("cwd") or os.getcwd())
    if not key:
        return
    STATE["key"] = key
    if key in store.FIXED:
        store.ensure_room(key, store.FIXED[key])
    card = post_card(key, data.get("tool_name") or "?", data.get("tool_input"))
    STATE["card"] = card["id"]
    tp, tool, inp = data.get("transcript_path"), data.get("tool_name"), data.get("tool_input")
    ans = wait_answer(key, card["id"], config.PERM_WAIT, answered_elsewhere=(lambda: tool_state(tp, tool, inp)[1]) if tp else None)
    if ans == "TERMINAL":
        close_card("터미널 권한 창에서 먼저 답함")
        return
    if ans:
        print(json.dumps(output(ans)))
        return
    close_card("시간이 지나 닫힘 — 터미널 창에서 답해야 함")
    store.post(key, {"from": "system", "role": "system", "type": "TEXT",
                     "text": f"권한 카드에 {wait_text(config.PERM_WAIT)} 동안 답이 없어 카드를 닫았습니다. "
                             f"에이전트 터미널의 권한 창은 그대로 떠 있어 거기서 답해야 이어집니다: {attach_hint(key)}"})


def report_error():
    """hook 오류: 방을 알면 「터미널에 권한 창이 떠 있어요」를 남긴다(카드가 있으면 닫음)."""
    key = STATE["key"]
    if not key:
        return
    close_card("오류로 닫힘 — 터미널 창에서 답해야 함")
    store.post(key, {"from": "system", "role": "system", "type": "TEXT",
                     "text": f"권한 카드를 올리다 오류가 났습니다. 터미널에 권한 창이 떠 있어요: {attach_hint(key)}"})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        with open(ERR, "a") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + "perm_hook " + traceback.format_exc() + "\n")
        try:
            report_error()
        except Exception:
            pass
    sys.exit(0)
