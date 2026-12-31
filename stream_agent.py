#!/usr/bin/env python3
"""stream runner: 터미널(tmux) 없이 Claude Code 에이전트를 띄운다(모든 OS, Windows 기본). tmux_agent.py 와 같은 함수를 둔다.

에이전트마다 따로 뜬 호스트 프로세스(python stream_agent.py host <세션>)가
`claude -p --input-format stream-json --output-format stream-json --verbose --permission-prompt-tool stdio` 하나를 붙잡고 있다.
서버·at.py 와 호스트는 state/agents/<세션>/ 의 파일로 주고받는다(서버를 껐다 켜도 에이전트는 계속 돈다).
  meta.json      띄울 때 정보(cwd)
  inbox.jsonl    보낼 것(덧붙이기만): {"type":"text","text":…} / {"type":"interrupt"} / {"type":"stop"}
  status.json    호스트·claude pid, 상태(starting/busy/idle/exited), 시각
  activity.log   사람이 읽는 활동 기록(터미널 화면 대신)
권한: claude 가 묻는 것(control_request can_use_tool)은 그 방에 [허용]/[거절] 카드로 올리고 답을 돌려준다(perm_hook 의 카드 함수).
"""
import json, os, re, shlex, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config, procs, tmux_agent

PREFIX = tmux_agent.PREFIX
BASE = os.path.join(HERE, "state", "agents")
MISSING = ("Claude Code(claude)를 찾지 못했습니다: https://claude.com/claude-code 안내대로 설치하고 한 번 실행해 로그인한 뒤 다시 눌러 주세요."
           + (" 다른 에이전트 CLI 를 쓰려면 WSL2(Ubuntu) 안에 설치하세요(install.ps1 끝의 안내)." if config.WIN else ""))
MISSING_CLI = MISSING.replace("다시 눌러 주세요", "같은 명령을 다시 실행해 주세요")
# Windows 에서 새 claude 에 넘길 시스템 변수(이것이 없으면 프로그램이 제대로 안 뜬다)
WIN_KEEP = {"SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES",
            "PROGRAMFILES(X86)", "PROGRAMW6432", "COMMONPROGRAMFILES", "COMMONPROGRAMFILES(X86)", "TEMP", "TMP", "COMSPEC", "PATHEXT",
            "HOMEDRIVE", "HOMEPATH", "USERNAME", "USERDOMAIN", "COMPUTERNAME", "OS", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS",
            "PSMODULEPATH", "CLAUDE_CODE_GIT_BASH_PATH"}
LOG_MAX = 400_000  # activity.log 이 이보다 커지면 뒤쪽 절반만 남김


class ClaudeMissing(RuntimeError):
    pass


def session_name(key):
    return tmux_agent.session_name(key)


def mark_workspace(cwd):
    tmux_agent.mark_workspace(cwd)


def claude_bin():
    p = tmux_agent.claude_bin()
    if p:
        return p
    if config.WIN:
        for c in (os.path.expanduser(r"~\.local\bin\claude.exe"), os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "claude", "claude.exe")):
            if os.path.isfile(c):
                return c
    return None


def check():
    """claude 가 있어야 띄울 수 있다. 없으면 ClaudeMissing(쉬운 안내)."""
    if not claude_bin():
        raise ClaudeMissing(MISSING)
    return True


def _dir(session):
    return os.path.join(BASE, re.sub(r"[^\w\-]", "_", session))


def _read(session, name, default=None):
    try:
        with open(os.path.join(_dir(session), name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, path)


def status(session):
    return _read(session, "status.json", {}) or {}


def alive(session):
    st = status(session)
    return st.get("state") != "exited" and procs.alive(st.get("host"))


def _put(session, item):
    d = _dir(session)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "inbox.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")


def activity_path(session):
    return os.path.join(_dir(session), "activity.log")


def attach_cmd(session):
    """사용자가 에이전트가 하는 일을 볼 곳(터미널 화면 대신 활동 기록 파일)."""
    return f"활동 기록 {activity_path(session)}"


def child_env(cl=None):
    """새 claude 에 줄 환경: tmux runner 와 같은 허용 목록(+ Windows 시스템 변수) + 정리한 PATH(이 python 폴더를 맨 앞에)."""
    env = {k: v for k, v in os.environ.items() if tmux_agent.kept(k) or (config.WIN and k.upper() in WIN_KEEP)}
    env.pop("TMUX", None)
    env.pop("TMUX_PANE", None)
    path = tmux_agent.clean_path(claude=cl)
    py = os.path.dirname(sys.executable)
    env["PATH"] = os.pathsep.join([py] + [p for p in path.split(os.pathsep) if p and p != py])
    env["PYTHONIOENCODING"] = "utf-8"
    if os.environ.get("AGENTTALK_CLAUDE_ARGS"):  # 시험용 claude 추가 인자(호스트가 읽음)
        env["AGENTTALK_CLAUDE_ARGS"] = os.environ["AGENTTALK_CLAUDE_ARGS"]
    return env


def start(session, cwd, prompt):
    """cwd 에서 claude 를 띄운다(첫 프롬프트 포함). 이미 살아 있으면 그대로. 반환: 새로 띄웠으면 True."""
    if alive(session):
        return False
    cl = claude_bin()
    if not cl:
        raise ClaudeMissing(MISSING)
    os.makedirs(cwd, exist_ok=True)
    d = _dir(session)
    os.makedirs(d, exist_ok=True)
    for n in ("inbox.jsonl", "status.json"):  # 지난 세션 것은 지운다(지난 명령이 다시 실행되지 않게)
        try:
            os.remove(os.path.join(d, n))
        except OSError:
            pass
    _write(os.path.join(d, "meta.json"), {"cwd": os.path.realpath(cwd), "claude": cl, "ts": time.time()})
    _write(os.path.join(d, "status.json"), {"state": "starting", "ts": time.time()})
    _put(session, {"type": "text", "text": prompt})
    p = procs.spawn_detached([sys.executable, os.path.abspath(__file__), "host", session], cwd=cwd,
                             log=os.path.join(d, "host.log"), env=child_env(cl))
    st = {}
    for _ in range(60):  # 호스트가 claude 를 띄울 때까지 잠깐 기다림(호스트가 status.json 에 자기·claude pid 를 씀)
        st = status(session)
        if st.get("claude") or st.get("state") == "exited" or p.poll() is not None:
            break
        time.sleep(0.25)
    if st.get("state") == "exited" or p.poll() is not None:
        raise RuntimeError("에이전트 시작 실패: " + (st.get("error") or "claude 가 바로 끝남") + f" (기록: {os.path.join(d, 'host.log')})")
    return True


def screen(session):
    """화면 대신: 첫 줄 「상태: …」 + 활동 기록 끝 40줄."""
    st = status(session)
    try:
        with open(activity_path(session), encoding="utf-8", errors="replace") as f:
            tail = f.read()[-6000:].splitlines()[-40:]
    except OSError:
        tail = []
    return "\n".join([f"상태: {st.get('state', 'none') if alive(session) else 'exited'}"] + tail)


def dialog_open(s):
    return s.startswith("상태: perm")


def idle(s):
    return s.startswith("상태: idle")


def send_text(session, text):
    """글 보내기(일하는 중이면 claude 가 그 턴 뒤에 받는다). 에이전트가 없으면 False."""
    if not alive(session):
        return False
    _put(session, {"type": "text", "text": text})
    return True


def interrupt(session):
    if not alive(session):
        return False
    _put(session, {"type": "interrupt"})
    return True


def close(session, wait=10):
    st = status(session)
    if not alive(session):
        return False
    _put(session, {"type": "stop"})
    end = time.time() + wait
    while time.time() < end and procs.alive(st.get("host")):
        time.sleep(0.25)
    for pid in (st.get("claude"), st.get("host")):  # 안 끝났으면 끈다
        if procs.alive(pid):
            procs.stop(pid, tree=True, force=True)
    return True


def running():
    """{세션: cwd} 지금 살아 있는 stream 에이전트(sessions.py 의 켜짐 판단용)."""
    out = {}
    try:
        names = os.listdir(BASE)
    except OSError:
        return out
    for n in names:
        if alive(n):
            cwd = (_read(n, "meta.json", {}) or {}).get("cwd")
            if cwd:
                out[n] = cwd
    return out


# ---- 호스트(에이전트마다 따로 뜬 프로세스) ------------------------------------------
class Host:
    def __init__(self, session):
        self.session, self.d = session, _dir(session)
        self.meta = _read(session, "meta.json", {}) or {}
        self.cwd = self.meta.get("cwd") or os.getcwd()
        self.st = {"state": "starting", "host": os.getpid(), "cwd": self.cwd}
        self.lock = threading.Lock()  # claude 표준 입력·상태 파일 쓰기
        self.perms = {}  # request_id → 취소됐나(threading.Event)
        self.n = 0
        self.p = None

    def set(self, **kw):
        with self.lock:
            self.st.update(kw, ts=time.time())
            _write(os.path.join(self.d, "status.json"), self.st)

    def log(self, line):
        p = activity_path(self.session)
        line = time.strftime("%H:%M:%S ") + re.sub(r"\s+", " ", str(line)).strip()[:500]
        try:
            if os.path.getsize(p) > LOG_MAX:
                with open(p, encoding="utf-8", errors="replace") as f:
                    keep = f.read()[-LOG_MAX // 2:]
                with open(p, "w", encoding="utf-8") as f:
                    f.write(keep)
        except OSError:
            pass
        with open(p, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def send(self, obj):
        with self.lock:
            self.p.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
            self.p.stdin.flush()

    def cmd(self):
        cl = self.meta.get("claude") or claude_bin()
        extra = shlex.split(os.environ.get("AGENTTALK_CLAUDE_ARGS", ""))  # 시험용(예: --setting-sources project,local)
        return [cl, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                "--permission-prompt-tool", "stdio", *extra]

    def run(self):
        import subprocess
        self.set()
        try:
            self.p = subprocess.Popen(self.cmd(), cwd=self.cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=open(os.path.join(self.d, "claude-stderr.log"), "ab"),
                                      text=True, encoding="utf-8", errors="replace", bufsize=1,
                                      **({"creationflags": procs.NO_WINDOW} if config.WIN else {}))
        except OSError as e:
            self.set(state="exited", error=str(e))
            return
        self.set(state="busy", claude=self.p.pid)
        self.log(f"에이전트 시작 (claude pid {self.p.pid}, 폴더 {self.cwd})")
        threading.Thread(target=self.inbox_loop, daemon=True).start()
        for line in self.p.stdout:
            try:
                self.on(json.loads(line))
            except ValueError:
                continue
            except Exception as e:
                self.log(f"오류: {type(e).__name__} {e}")
        self.p.wait()
        self.set(state="exited", code=self.p.returncode)
        self.log(f"에이전트 끝남 (코드 {self.p.returncode})")

    def inbox_loop(self):
        path, off = os.path.join(self.d, "inbox.jsonl"), 0
        while self.p.poll() is None:
            try:
                with open(path, "rb") as f:
                    f.seek(off)
                    data = f.read()
            except OSError:
                data = b""
            end = data.rfind(b"\n") + 1
            off += end
            for ln in data[:end].splitlines():
                try:
                    self.do(json.loads(ln))
                except (ValueError, OSError) as e:
                    self.log(f"보내기 실패: {e}")
            time.sleep(0.3)

    def do(self, item):
        t = item.get("type")
        if t == "text":
            self.log("받은 글: " + item.get("text", "")[:200])
            self.set(state="busy")
            self.send({"type": "user", "message": {"role": "user", "content": item.get("text", "")}})
        elif t == "interrupt":
            self.n += 1
            self.log("중단 요청")
            self.send({"type": "control_request", "request_id": f"int-{self.n}", "request": {"subtype": "interrupt"}})
        elif t == "stop":
            self.log("종료 요청")
            for ev in self.perms.values():
                ev.set()
            with self.lock:
                try:
                    self.p.stdin.close()
                except OSError:
                    pass
            try:
                self.p.wait(timeout=8)
            except Exception:
                procs.stop(self.p.pid, tree=True, force=True)

    def on(self, o):
        t = o.get("type")
        if t == "assistant":
            if self.st.get("state") != "perm":
                self.set(state="busy")
            for b in (o.get("message") or {}).get("content") or []:
                if b.get("type") == "text" and b.get("text", "").strip():
                    self.log("답: " + b["text"])
                elif b.get("type") == "tool_use":
                    inp = b.get("input") or {}
                    what = inp.get("description") or inp.get("command") or inp.get("file_path") or inp.get("pattern") or ""
                    self.log(f"도구: {b.get('name')} — {what}")
        elif t == "result":
            self.set(state="idle")
            self.log("턴 끝" + ("" if o.get("subtype") == "success" else f" ({o.get('subtype')})"))
        elif t == "system" and o.get("subtype") == "task_notification":
            self.log(f"백그라운드 작업 {o.get('status')}: {o.get('task_id')}")
        elif t == "control_request":
            r = o.get("request") or {}
            if r.get("subtype") == "can_use_tool":
                ev = self.perms[o.get("request_id")] = threading.Event()
                threading.Thread(target=self.permission, args=(o.get("request_id"), r, ev), daemon=True).start()
            else:
                self.send({"type": "control_response", "response": {"subtype": "error", "request_id": o.get("request_id"),
                                                                     "error": "지원하지 않는 요청"}})
        elif t == "control_cancel_request":
            ev = self.perms.get(o.get("request_id"))
            if ev:
                ev.set()

    def permission(self, rid, r, cancelled):
        """권한 요청 → 방 [허용]/[거절] 카드 → 답을 claude 에 돌려준다. 방을 모르거나 시간이 지나면 거절."""
        import perm_hook, store
        from hook_chatlog import room_of
        tool, inp = r.get("tool_name") or "?", r.get("input") or {}
        ans, key, card = None, room_of(self.cwd), None
        self.log(f"권한 요청: {tool}")
        try:
            if key:
                if key in store.FIXED:
                    store.ensure_room(key, store.FIXED[key])
                card = perm_hook.post_card(key, tool, inp)["id"]
                self.set(state="perm")
                ans = perm_hook.wait_answer(key, card, config.PERM_WAIT, answered_elsewhere=cancelled.is_set)
        except Exception as e:
            self.log(f"권한 카드 오류: {type(e).__name__} {e}")
        finally:
            self.perms.pop(rid, None)
            if self.st.get("state") == "perm" and not self.perms:
                self.set(state="busy")
        if card and ans in (None, "TERMINAL"):  # 시간 초과·취소: 카드 닫기
            perm_hook.STATE.update(key=key, card=card)
            perm_hook.close_card("시간이 지나 닫힘 — 거절로 처리" if ans is None else "에이전트가 멈춰 닫힘")
        if ans == "TERMINAL":
            return
        if ans == "ALLOW":
            resp = {"behavior": "allow", "updatedInput": inp}
        else:
            msg = ("사용자가 AgentTalk 방에서 거절했습니다. 다른 방법을 찾거나 방에 물어보세요." if ans == "DENY"
                   else "권한 카드에 답이 없어 거절됐습니다. 방에 물어보세요.")
            resp = {"behavior": "deny", "message": msg}
        self.log(f"권한 답: {tool} → {'허용' if ans == 'ALLOW' else '거절'}")
        try:
            self.send({"type": "control_response", "response": {"subtype": "success", "request_id": rid, "response": resp}})
        except (OSError, ValueError):
            pass


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "host":
        Host(sys.argv[2]).run()
    else:
        sys.exit("사용: stream_agent.py host <세션>")
