"""에이전트 실행 방식 고르기(Orca 를 끈 설치). config.json runner: auto(기본) / tmux / stream.
auto 순서: ① claude(Claude Code)가 있으면 stream(창 없이, 맥·Windows 같음) ② 없고 tmux 가 있으면 tmux
③ 둘 다 없으면 stream 으로 두고, 띄울 때 「Claude Code 설치 또는 WSL2」 안내(MISSING)를 낸다.
맥에서 터미널 화면이 필요하면 runner 를 tmux 로 고른다. 주의: tmux runner 도 지금은 claude 만 띄운다(다른 에이전트 CLI 설정 없음).
두 모듈은 같은 함수(start·alive·screen·idle·send_text·interrupt·close·session_name·attach_cmd·claude_bin·mark_workspace)를 둔다.
"""
import config, tmux_agent


def _has_tmux():
    try:
        tmux_agent.tmux_bin()
        return True
    except tmux_agent.TmuxMissing:
        return False


def _pick():
    if config.RUNNER in ("tmux", "stream"):
        return config.RUNNER
    import stream_agent
    if stream_agent.claude_bin():
        return "stream"
    return "tmux" if _has_tmux() else "stream"


NAME = _pick()
if NAME == "stream":
    import stream_agent as _m
    Missing = _m.ClaudeMissing
    check = _m.check
    MISSING, MISSING_CLI = _m.MISSING, _m.MISSING_CLI
    HINT_TAIL = ""
else:
    _m = tmux_agent
    Missing = tmux_agent.TmuxMissing
    check = tmux_agent.tmux_bin
    MISSING, MISSING_CLI = tmux_agent.MISSING, tmux_agent.MISSING_CLI
    HINT_TAIL = " (나올 때 Ctrl-b d)"

session_name, start, alive, screen, idle = _m.session_name, _m.start, _m.alive, _m.screen, _m.idle
send_text, interrupt, close, attach_cmd = _m.send_text, _m.interrupt, _m.close, _m.attach_cmd
claude_bin, mark_workspace = _m.claude_bin, _m.mark_workspace
STREAM = NAME == "stream"


def hint(session):
    """에이전트 창(tmux)·활동 기록(stream)을 볼 곳 안내."""
    return attach_cmd(session) + HINT_TAIL
