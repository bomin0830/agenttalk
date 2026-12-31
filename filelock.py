"""파일 잠금(모든 OS): POSIX 는 fcntl.flock, Windows 는 msvcrt.locking(파일 첫 1바이트). 잠금은 파일을 닫거나 프로세스가 끝나면 풀린다.
lock(f) 는 잡을 때까지 기다리고, lock(f, block=False) 는 바로 못 잡으면 OSError."""
import os, time

if os.name == "nt":
    import msvcrt

    def lock(f, block=True):
        while True:
            try:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                return
            except OSError:
                if not block:
                    raise
                time.sleep(0.05)
else:
    import fcntl

    def lock(f, block=True):
        fcntl.flock(f, fcntl.LOCK_EX | (0 if block else fcntl.LOCK_NB))
