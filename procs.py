"""프로세스 다루기(모든 OS, 표준 라이브러리만): 살아 있나·끄기·따로 띄우기.
Windows 에는 ps·kill 0·killpg 가 없어 ctypes(OpenProcess)·taskkill 을 쓴다(os.kill 은 Windows 에서 신호와 상관없이 끝내 버리므로 쓰지 않는다)."""
import os, signal, subprocess

WIN = os.name == "nt"
NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW: 검은 창을 띄우지 않음
NEW_GROUP = 0x00000200  # CREATE_NEW_PROCESS_GROUP: 부른 창의 Ctrl-C 가 넘어오지 않게


def alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if WIN:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def stop(pid, tree=False, force=False):
    """끄기. tree=True 면 그 아래 프로세스까지(POSIX 는 spawn_detached 로 띄운 프로세스 그룹 전체)."""
    if not alive(pid):
        return False
    if WIN:
        subprocess.run(["taskkill", "/PID", str(pid)] + (["/T"] if tree else []) + (["/F"] if force or tree else []),
                       capture_output=True, creationflags=NO_WINDOW)
        return True
    sig = signal.SIGKILL if force else signal.SIGTERM
    try:
        if tree:
            os.killpg(pid, sig)
        else:
            os.kill(pid, sig)
    except (ProcessLookupError, PermissionError):
        try:
            os.kill(pid, sig)
        except OSError:
            return False
    return True


def popen_kw():
    """창 없이·부른 쪽과 따로 띄우는 Popen 인자."""
    return {"creationflags": NO_WINDOW | NEW_GROUP} if WIN else {"start_new_session": True}


def spawn_detached(args, cwd=None, log=None, env=None):
    """부른 프로세스·창이 끝나도 계속 도는 프로세스로 띄운다. 출력은 log 파일(없으면 버림)."""
    out = open(log, "ab") if log else subprocess.DEVNULL
    try:
        p = subprocess.Popen(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                             close_fds=True, **popen_kw())
        import threading
        threading.Thread(target=p.wait, daemon=True).start()  # 오래 도는 서버가 띄웠으면 끝난 뒤 거둔다(좀비 방지)
        return p
    finally:
        if log:
            out.close()
