#!/usr/bin/env python3
"""Claude Code PermissionRequest hook: 에이전트가 권한을 물으면 그 방에 [허용]/[거절] 결정 카드를 올리고,
사용자가 누른 답을 Claude Code 에 돌려준다(터미널을 안 봐도 진행).

- 방: 세션 cwd 로 정한다(hook_chatlog.room_of 와 같음). 방을 못 찾으면 아무것도 안 하고 터미널 기본 창으로 넘긴다.
- 기다리는 시간: config permission_wait_sec(기본 1800초). 지나면 카드를 닫고 터미널 기본 창으로 넘긴다(거절하지 않음).
- 출력: 허용/거절이면 hookSpecificOutput JSON, 그 밖(시간 초과·오류)은 출력 없이 exit 0 → 터미널 기본 창.
"""
import json, os, sys, time, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config, store, tmux_agent
from hook_chatlog import room_of

ERR = os.path.join(HERE, "hook-error.log")


def describe(tool, inp):
    """권한 요청을 쉬운 말 한 줄(제목)과 자세한 내용으로."""
    inp = inp if isinstance(inp, dict) else {}
    if tool == "Bash":
        return "명령 실행", (inp.get("description") or "") + "\n\n`" + str(inp.get("command", ""))[:1500] + "`"
    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        return "파일 고치기/만들기", str(inp.get("file_path") or inp.get("notebook_path") or "")
    if tool in ("WebFetch", "WebSearch"):
        return "인터넷에서 찾아보기", str(inp.get("url") or inp.get("query") or "")
    return f"도구 사용({tool})", json.dumps(inp, ensure_ascii=False)[:1500]


def post_card(key, tool, inp):
    what, detail = describe(tool, inp)
    return store.post(key, {"from": store.fixed_owner(key) if key in store.FIXED else key, "role": "agent", "type": "DECISION",
                            "permReq": tool, "title": f"허락이 필요해요 — {what}",
                            "text": f"에이전트가 이 일을 하려고 허락을 구합니다.\n{detail}".strip(),
                            "options": [{"key": "A", "label": "허용", "recommended": False, "why": "이번 한 번 하게 둡니다"},
                                        {"key": "B", "label": "거절", "recommended": False, "why": "하지 않게 합니다"}]})


def wait_answer(key, ref, wait, step=1.0):
    """카드 답(RESOLVE)을 기다린다. 반환: "ALLOW" / "DENY" / None(시간 초과)."""
    end = time.time() + wait
    while time.time() < end:
        for m in store.messages(key):
            if m["type"] == "RESOLVE" and m.get("ref") == ref:
                if m.get("result") == "REJECTED" or m.get("choice") == "B":
                    return "DENY"
                return "ALLOW"
        time.sleep(step)
    return None


def wait_text(sec):
    return f"{sec // 60}분" if sec >= 60 else f"{sec}초"


def output(answer):
    d = {"behavior": "allow"} if answer == "ALLOW" else {"behavior": "deny", "message": "사용자가 AgentTalk 방에서 거절했습니다. 다른 방법을 찾거나 방에 물어보세요."}
    return {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": d}}


def main():
    data = json.load(sys.stdin)
    if data.get("hook_event_name") not in (None, "PermissionRequest"):
        return
    key = room_of(data.get("cwd") or os.getcwd())
    if not key:
        return
    if key in store.FIXED:
        store.ensure_room(key, store.FIXED[key])
    card = post_card(key, data.get("tool_name") or "?", data.get("tool_input"))
    ans = wait_answer(key, card["id"], config.PERM_WAIT)
    if ans:
        print(json.dumps(output(ans)))
        return
    store.post(key, {"from": "system", "role": "system", "type": "RESOLVE", "ref": card["id"], "result": "CLOSED",
                     "note": "시간이 지나 터미널 창으로 넘김"})
    store.post(key, {"from": "system", "role": "system", "type": "TEXT",
                     "text": f"권한 카드에 {wait_text(config.PERM_WAIT)} 동안 답이 없어 터미널의 기본 권한 창으로 넘겼습니다. "
                             f"터미널에서 답하려면: tmux attach -t {tmux_agent.session_name(key)}"})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        with open(ERR, "a") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + "perm_hook " + traceback.format_exc() + "\n")
    sys.exit(0)
