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
import json, os, re, shlex, signal, sys, time, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config, store, tmux_agent
from hook_chatlog import room_of

ERR = os.path.join(HERE, "hook-error.log")


# 방(파일)에 남기기 전에 가릴 비밀값: Authorization 헤더·Bearer 토큰·sk-/ghp_ 류 키·token=/password= 류 값
# 값: 따옴표로 싼 값은 닫는 따옴표까지 통째로(안의 ; | & 도 값), 따옴표 없는 값은 셸처럼 공백·; | & < > ( ) 에서 멈춘다
# — 뒤에 이어진 실제 명령은 남긴다
V = r"[^\s'\"&;|<>()]"
VAL = r"""(?:'[^']*'|"[^"]*"|""" + V + "+)"
SECRET_RES = [
    # Authorization 헤더는 보통 따옴표 안에 있어 공백·따옴표에서만 멈춘다
    (re.compile(r"(?i)(authorization\s*[:=]\s*)(?:(?:bearer|basic|token)\s+)?[^\s'\"]+"), r"\1***"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=\-]{6,}"), r"\1 ***"),
    (re.compile(r"\b(?:sk|pk|rk)-[A-Za-z0-9_\-]{6,}"), "***"),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat|xox[abposr]|glpat|AKIA)[A-Za-z0-9_\-]{6,}"), "***"),
    (re.compile(r"(?i)\b([\w\-]*(?:token|secret|passw(?:or)?d|pwd|api[_\-]?key|access[_\-]?key)[\w\-]*\s*[=:]\s*)" + VAL), r"\1***"),
    # 따옴표 JSON 키: "password": "x", "api_key": "x"
    (re.compile(r'(?i)("[\w\-]*(?:passw(?:or)?d|pwd|secret|token|api[_\-]?key|access[_\-]?key)[\w\-]*"\s*:\s*")[^"]*'), r"\1***"),
    # --password x, --token=x 등
    (re.compile(r"(?i)(--(?:password|passwd|api-key|apikey|token|secret)[= ])" + VAL), r"\1***"),
    # 접미사 환경변수: DB_PASS=x, MYSQL_PWD=x
    (re.compile(r"\b([A-Z0-9_]*_(?:PASS|PWD|PASSWORD)\s*=\s*)" + VAL), r"\1***"),
    # mysql -pPASS (붙여 쓴 암호), sshpass -p 암호
    (re.compile(r"(?i)(\b(?:mysql\w*|mariadb\w*)\b[^\n|;&]*?\s-p)(?=[^\s-])" + VAL), r"\1***"),
    (re.compile(r"(\bsshpass\s+(?:-[^p\s]\S*\s+)*-p\s*)" + VAL), r"\1***"),
    # curl -u user:pass (따옴표 안이면 닫는 따옴표 전까지)
    (re.compile(r"((?:^|\s)(?:-u|--user)\s*(['\"])[^\s:'\"]+:)[^'\"]*"), r"\1***"),
    (re.compile(r"((?:^|\s)(?:-u|--user)\s*[^\s:'\"]+:)" + V + "+"), r"\1***"),
    # URL 안 user:pass@ (비밀번호에 괄호 등이 있어도)
    (re.compile(r"(://[^\s/:@'\"]+:)[^\s/@'\"]+@"), r"\1***@"),
    # JWT
    (re.compile(r"\beyJ[A-Za-z0-9_\-]+\.eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]*"), "***"),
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


def _cut(v, n):
    """본문용: n 자까지, 잘리면 「… (N자 생략)」."""
    v = str(v or "")
    return v if len(v) <= n else v[:n] + f"… ({len(v) - n}자 생략)"


# 조심할 명령 표지(제목 앞에 붙임). 위에서부터 처음 맞는 것 하나. 모든 경우를 잡지는 못한다(최선 노력)
B = r"(?:^|[\s;&|(`{])"  # 명령 시작 자리
DANGER = [
    (re.compile(r"\bCLAUDECODE=|\bCLAUDE_CODE_ENTRYPOINT=|\benv\b[^;&|]*\s-u\s*CLAUDE|--from\s+['\"]?(?:user|system)\b"
                r"|" + B + r"script\s|\bunbuffer\b|" + B + r"expect\s|/dev/tty|\bpty\.spawn|\bimport\s+pty\b|\bopenpty\b"), "⚠ AgentTalk 우회"),
    (re.compile(r"(?:127\.0\.0\.1|localhost):\d+/api/"), "⚠ 사용자 답 대신하기"),
    (re.compile(B + r"\\?(?:\S*/)?(?:rm|rmdir|unlink|shred|trash|dd|truncate)(?:\s|$)|\bxargs\b[^;&|]*\brm\b|\bfind\b.*\s-delete\b"
                r"|\bgit\s+(?:clean|reset\s+--hard|checkout\s+(?:\S+\s+)?--(?:\s|$)|restore|branch\s+-D|stash\s+(?:drop|clear))"
                r"|\bgh\b[^;&|]*\bdelete\b"), "⚠ 지우기"),
    (re.compile(r"\|\s*(?:sudo\s+)?(?:sh|bash|zsh|python3?|node)\b|\b(?:ba|z)?sh\s+<\(\s*(?:curl|wget)|\$\(\s*(?:curl|wget)\b"
                r"|\b(?:curl|wget)\b[^;|]*&&\s*(?:\S*/)?(?:ba|z)?sh\b|" + B + r"eval\s"), "⚠ 받은 내용 실행"),
    (re.compile(B + r"sudo\s"), "⚠ 관리자 권한"),
    (re.compile(r"\bgit\s+push\b|" + B + r"(?:scp|rsync)\s|\bnpm\s+publish\b|\bgh\b[^;&|]*\bmerge\b"), "⚠ 인터넷에 올리기"),
    (re.compile(B + r"security\s"), "⚠ 키체인·비밀번호"),
    (re.compile(B + r"osascript\s"), "⚠ 다른 앱 조종"),
    (re.compile(B + r"(?:kill|pkill|killall)\s"), "⚠ 프로그램 끄기"),
    (re.compile(B + r"(?:chmod|chown)\s"), "⚠ 권한 바꾸기"),
    (re.compile(B + r"(?:mv|cp)\s|\btee\s+(?!-a\b)\S|(?<![&>])\d?>{1,2}(?!&)\s*(?!/dev/null)[^\s>&]"), "⚠ 파일 덮어쓰기"),
]


def _first_word(cmd):
    """실제로 실행되는 첫 프로그램 이름(앞의 VAR=값·cd …&& 는 건너뜀). 셸 문법으로 못 나누면 단순 방식."""
    try:
        flat = re.sub(r"\$\([^()]*\)|`[^`]*`", "X", cmd)  # X=$(…) 같은 치환은 한 덩어리로(그 안의 명령을 제목으로 잡지 않게)
        lx = shlex.shlex(flat, posix=True, punctuation_chars=True)
        lx.whitespace_split = True
        toks, skip = list(lx), False
        for t in toks:
            if set(t) <= set("&|;()<>"):
                skip = False  # 명령 구분자 뒤는 새 명령
                continue
            if skip or re.match(r"^\w+=", t):
                continue
            if t in ("cd", "export"):
                skip = True
                continue
            return os.path.basename(t)
    except ValueError:
        pass
    for part in re.split(r"&&|\|\||;|\|", cmd):
        words = [w for w in part.strip().split() if not re.match(r"^\w+=", w)]
        if words and words[0] not in ("cd", "export"):
            return os.path.basename(words[0].strip("'\""))
    return (cmd.split() or ["?"])[0]


def _describe(tool, inp):
    path = str(inp.get("file_path") or inp.get("notebook_path") or inp.get("path") or "")
    name = os.path.basename(path.rstrip("/")) or path
    if tool == "Bash":
        cmd = str(inp.get("command", ""))
        warn = next((w for r, w in DANGER if r.search(cmd)), "")
        fw, rest = _short(_first_word(cmd), 30), _short(cmd, 50)
        title = (warn + " · " if warn else "") + f"명령 실행: {fw}" + (f" — {rest}" if rest != fw else "")
        desc = _short(inp.get("description"), 200)
        return title, (desc + "\n" if desc else "") + "`" + _cut(cmd, 1500) + "`"
    if tool == "Read":
        return f"파일 읽기: {name}", path
    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        if tool == "Write":
            body = inp.get("content")
        elif tool == "MultiEdit":
            body = "\n…\n".join(str(e.get("new_string") or "") for e in inp.get("edits") or [] if isinstance(e, dict))
        else:
            body = inp.get("new_string") if tool == "Edit" else inp.get("new_source")
        return f"파일 만들기·고치기: {name}", path + ("\n```\n" + _cut(body, 800) + "\n```" if body else "")
    if tool in ("Glob", "Grep"):
        return f"파일 찾기: {_short(inp.get('pattern'))}", path
    if tool == "WebFetch":
        return f"인터넷 페이지 보기: {_short(inp.get('url'))}", str(inp.get("url") or "")
    if tool == "WebSearch":
        return f"인터넷 검색: {_short(inp.get('query'))}", ""
    lines = [f"- {k}: {_short(v, 120)}" for k, v in inp.items() if isinstance(v, (str, int, float, bool))][:6]
    return f"도구 사용: {tool}", "\n".join(lines)


# 화면 English 모드용: 제목 앞머리(조심 표지 · 할 일)만 영어로. 뒤의 파일 이름·명령은 그대로
WHAT_EN = {"⚠ AgentTalk 우회": "⚠ AgentTalk bypass", "⚠ 사용자 답 대신하기": "⚠ Answering for the user", "⚠ 지우기": "⚠ Delete",
           "⚠ 받은 내용 실행": "⚠ Run downloaded code", "⚠ 관리자 권한": "⚠ Admin rights", "⚠ 인터넷에 올리기": "⚠ Upload to the internet",
           "⚠ 키체인·비밀번호": "⚠ Keychain/passwords", "⚠ 다른 앱 조종": "⚠ Control other apps", "⚠ 프로그램 끄기": "⚠ Kill programs",
           "⚠ 권한 바꾸기": "⚠ Change permissions", "⚠ 파일 덮어쓰기": "⚠ Overwrite files",
           "명령 실행: ": "Run command: ", "파일 읽기: ": "Read file: ", "파일 만들기·고치기: ": "Create/edit file: ", "파일 찾기: ": "Find files: ",
           "인터넷 페이지 보기: ": "Open web page: ", "인터넷 검색: ": "Web search: ", "도구 사용: ": "Use tool: "}


def what_en(what):
    head = ""
    for ko, en in WHAT_EN.items():  # 조심 표지(「⚠ … · 」)
        if ko.startswith("⚠") and what.startswith(ko + " · "):
            head, what = en + " · ", what[len(ko) + 3:]
            break
    for ko, en in WHAT_EN.items():  # 할 일
        if what.startswith(ko):
            what = en + what[len(ko):]
            break
    return head + what


def post_card(key, tool, inp):
    what, detail = describe(tool, inp)
    return store.post(key, {"from": store.fixed_owner(key) if key in store.FIXED else key, "role": "agent", "type": "DECISION",
                            "permReq": tool, "title": f"허락이 필요해요 — {what}",
                            "text": f"에이전트가 이 일을 하려고 허락을 구합니다.\n{detail}".strip(),
                            "options": [{"key": "A", "label": "허용", "recommended": False, "why": "이번 한 번 하게 둡니다"},
                                        {"key": "B", "label": "거절", "recommended": False, "why": "하지 않게 합니다"}],
                            "en": {"title": f"Permission needed — {what_en(what)}",
                                   "text": f"The agent is asking permission to do this.\n{detail}".strip(),
                                   "options": [{"key": "A", "label": "Allow", "recommended": False, "why": "Let it do this once"},
                                               {"key": "B", "label": "Deny", "recommended": False, "why": "Do not let it do this"}]}})


def answer_of(m, ref):
    """RESOLVE 글 → "ALLOW"(사용자가 A 허용) / "DENY"(사용자가 B 거절·반려) / None(그 밖: 이 카드가 아니거나 사용자 답이 아님, CLOSED 등)."""
    if m.get("type") != "RESOLVE" or m.get("ref") != ref or m.get("role") != "user":
        return None
    if m.get("result") == "REJECTED" or (m.get("result") == "APPROVED" and m.get("choice") == "B"):
        return "DENY"
    if m.get("result") == "APPROVED" and m.get("choice") == "A":
        return "ALLOW"
    return None


class TranscriptWatch:
    """전사(jsonl)를 보며 이 권한 요청의 도구 호출에 결과(tool_result)가 생겼는지 본다 — 터미널 권한 창에서 먼저 답했다는 뜻.
    시작할 때 한 번 끝까지 읽어 이미 있던 tool_use id 와 결과를 기억하고, 그 뒤로는 늘어난 부분만 이어 읽는다.
    이번 요청: 시작 때 결과가 없는(대기 중인) 같은 도구·입력의 tool_use, 없으면 그 뒤에 새로 생긴 것(이미 끝난 옛 호출과 헷갈리지 않게)."""

    def __init__(self, path, tool, inp):
        self.path, self.tool, self.inp, self.off = path, tool, inp, 0
        self.seen, self.results, self.uid = set(), set(), None
        self._read(first=True)
        if not self.uid:
            pending = [u for u in self._matches if u not in self.results]
            self.uid = pending[-1] if pending else None

    def _read(self, first=False):
        self._matches = []
        try:
            with open(self.path, "rb") as f:
                f.seek(self.off)
                data = f.read()
        except (OSError, TypeError):
            return
        end = data.rfind(b"\n") + 1  # 다 쓰인 줄까지만(마지막 반쪽 줄은 다음에)
        self.off += end
        for line in data[:end].splitlines():
            try:
                c = (json.loads(line).get("message") or {}).get("content")
            except (ValueError, AttributeError):
                continue
            for b in c if isinstance(c, list) else []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use":
                    new = b.get("id") not in self.seen
                    self.seen.add(b.get("id"))
                    if b.get("name") == self.tool and b.get("input") == self.inp:
                        if first:
                            self._matches.append(b.get("id"))
                        elif new and not self.uid:
                            self.uid = b.get("id")
                elif b.get("type") == "tool_result":
                    self.results.add(b.get("tool_use_id"))

    def answered(self):
        if not self.uid or self.uid not in self.results:
            self._read()
        return bool(self.uid) and self.uid in self.results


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


def wait_text_en(sec):
    return f"{sec // 60} min" if sec >= 60 else f"{sec} sec"


def output(answer):
    d = {"behavior": "allow"} if answer == "ALLOW" else {"behavior": "deny", "message": "사용자가 AgentTalk 방에서 거절했습니다. 다른 방법을 찾거나 방에 물어보세요."}
    return {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": d}}


STATE = {"key": None, "card": None}  # 신호·오류 때 정리할 방·카드


def attach_hint(key, en=False):
    return f"{tmux_agent.attach_cmd(tmux_agent.session_name(key))} " + ("(press Ctrl-b d to leave)" if en else "(나올 때 Ctrl-b d)")


def close_card(note, note_en=""):
    """열린 카드를 닫는다(사용자 답이 아직 없을 때만)."""
    key, card = STATE["key"], STATE["card"]
    ms = store.messages(key) if key and card else []
    d = next((m for m in ms if m["id"] == card), None)
    if not (key and card) or any(m.get("ref") == card and store.resolves(m, d) for m in ms):
        return False
    store.post(key, {"from": "system", "role": "system", "type": "RESOLVE", "ref": card, "result": "CLOSED", "note": note,
                     "en": {"note": note_en or note}})
    return True


def on_signal(signum, frame):
    """Claude Code 가 hook 을 끝낼 때(터미널 창에서 먼저 답함·세션 종료·중단): 카드를 닫고 끝낸다."""
    try:
        close_card("터미널에서 먼저 답했거나 에이전트가 멈춰 닫힘", "Closed: answered in the terminal first, or the agent stopped")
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
    tp = data.get("transcript_path")
    tw = TranscriptWatch(tp, data.get("tool_name"), data.get("tool_input")) if tp else None  # 시작 시점 전사부터 기억
    card = post_card(key, data.get("tool_name") or "?", data.get("tool_input"))
    STATE["card"] = card["id"]
    ans = wait_answer(key, card["id"], config.PERM_WAIT, answered_elsewhere=tw.answered if tw else None)
    if ans == "TERMINAL":
        close_card("터미널 권한 창에서 먼저 답함", "Answered first in the terminal permission prompt")
        return
    if ans:
        print(json.dumps(output(ans)))
        return
    close_card("시간이 지나 닫힘 — 터미널 창에서 답해야 함", "Closed after timeout — answer in the terminal")
    store.post(key, {"from": "system", "role": "system", "type": "TEXT",
                     "text": f"권한 카드에 {wait_text(config.PERM_WAIT)} 동안 답이 없어 카드를 닫았습니다. "
                             f"에이전트 터미널의 권한 창은 그대로 떠 있어 거기서 답해야 이어집니다: {attach_hint(key)}",
                     "en": {"text": f"No answer to the permission card for {wait_text_en(config.PERM_WAIT)}, so the card was closed. "
                                    f"The permission prompt is still open in the agent terminal; answer there to continue: {attach_hint(key, True)}"}})


def report_error():
    """hook 오류: 방을 알면 「터미널에 권한 창이 떠 있어요」를 남긴다(카드가 있으면 닫음)."""
    key = STATE["key"]
    if not key:
        return
    close_card("오류로 닫힘 — 터미널 창에서 답해야 함", "Closed by an error — answer in the terminal")
    store.post(key, {"from": "system", "role": "system", "type": "TEXT",
                     "text": f"권한 카드를 올리다 오류가 났습니다. 터미널에 권한 창이 떠 있어요: {attach_hint(key)}",
                     "en": {"text": f"An error occurred while posting the permission card. The permission prompt is open in the terminal: {attach_hint(key, True)}"}})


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
