#!/usr/bin/env python3
"""AgentTalk 서버 켜기·끄기(모든 OS). start.sh·stop.sh 와 같은 일을 Python 으로(Windows 용, 맥에서도 됨).
  python ctl.py start [--open]   서버를 따로 띄움(이미 켜져 있으면 그대로). --open: 브라우저로 열기
  python ctl.py stop             이 설치가 띄운 서버 끄기
  python ctl.py status
포트: config.json port(기본 4900), AGENTTALK_PORT 가 우선. pid 파일: state/agenttalk-<포트>.pid
"""
import json, os, sys, tempfile, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config, procs

TEST_VARS = ("AGENTTALK_ROOMS", "AGENTTALK_EVENTS", "AGENTTALK_TODO_DIR", "AGENTTALK_FOLLOW", "AGENTTALK_JIRA", "AGENTTALK_JIRA_DRYRUN",
             "AGENTTALK_JIRA_ENV", "AGENTTALK_TLS_PORT", "AGENTTALK_AVATARS", "AGENTTALK_QUIET", "AGENTTALK_OPEN_BIN", "BRIDGE_TO_EVENTS")


def port():
    return int(os.environ.get("AGENTTALK_PORT") or config.get("port", 4900))


def pidfile(p):
    return os.path.join(HERE, "state", f"agenttalk-{p}.pid")


def mine(p):
    """이 설치가 띄운 서버 pid(살아 있을 때만)."""
    try:
        pid = int(open(pidfile(p)).read().strip())
    except (OSError, ValueError):
        return None
    return pid if procs.alive(pid) else None


def up(p, wait=0):
    end = time.time() + wait
    while True:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{p}/api/config", timeout=2) as r:
                return r.status == 200
        except Exception:
            if time.time() >= end:
                return False
            time.sleep(0.5)


def python_bin():
    """서버용 python: Windows 는 창 없는 pythonw.exe(있으면)."""
    if config.WIN:
        w = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        if os.path.isfile(w):
            return w
    return sys.executable


def start(open_browser=False):
    p = port()
    url = f"http://localhost:{p}"
    pid = mine(p)
    if pid:
        print(f"이미 실행 중 (pid {pid}) {url}")
    else:
        env = dict(os.environ)
        if p == int(config.get("port", 4900)):  # 실제 서버는 시험용 환경변수를 물려받지 않는다(start.sh 와 같음)
            for k in TEST_VARS:
                env.pop(k, None)
        env.setdefault("AGENTTALK_QUIET", "1")
        env["AGENTTALK_PORT"] = str(p)
        env["PYTHONIOENCODING"] = "utf-8"
        os.makedirs(os.path.join(HERE, "state"), exist_ok=True)
        log = os.path.join(tempfile.gettempdir(), f"agenttalk-{p}.log")
        proc = procs.spawn_detached([python_bin(), os.path.join(HERE, "server.py")], cwd=HERE, log=log, env=env)
        with open(pidfile(p), "w") as f:
            f.write(str(proc.pid))
        if not up(p, wait=15):
            if not procs.alive(proc.pid):
                os.remove(pidfile(p))
            print(f"시작 실패 — 로그 확인: {log}")
            return 1
        print(f"시작함 (pid {proc.pid}) {url}  로그: {log}")
    if open_browser:
        import webbrowser
        webbrowser.open(url)
    return 0


def stop():
    p = port()
    pid = mine(p)
    if pid and procs.stop(pid):
        for _ in range(20):
            if not procs.alive(pid):
                break
            time.sleep(0.25)
        if procs.alive(pid):
            procs.stop(pid, force=True)
        print(f"멈춤 (pid {pid})")
    else:
        print("실행 중 아님")
    try:
        os.remove(pidfile(p))
    except OSError:
        pass
    return 0


def status():
    p = port()
    pid = mine(p)
    print(f"실행 중 (pid {pid}) http://localhost:{p}" if pid else "실행 중 아님")
    return 0 if pid else 1


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "start":
        sys.exit(start("--open" in sys.argv))
    if cmd == "stop":
        sys.exit(stop())
    if cmd == "status":
        sys.exit(status())
    sys.exit(__doc__)
