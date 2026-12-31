"""에이전트 실행 방식 고르기(Orca 를 끈 설치). config.json runner: auto(기본) / tmux / stream, agent_cli: auto(기본) / claude / codex.
CLI(auto): claude(Claude Code)가 있으면 claude, 없고 codex 가 있으면 codex.
runner(auto): ① CLI 가 codex 면 tmux(codex 는 터미널 화면 안에서만 뜸) ② claude 가 있으면 stream(창 없이, 맥·Windows 같음)
③ 없고 tmux 가 있으면 tmux ④ 둘 다 없으면 stream 으로 두고, 띄울 때 「Claude Code 설치 또는 WSL2」 안내(MISSING)를 낸다.
맥에서 터미널 화면이 필요하면 runner 를 tmux 로 고른다.
두 모듈은 같은 함수(start·alive·screen·idle·send_text·interrupt·close·session_name·attach_cmd·claude_bin·mark_workspace)를 둔다.
"""
import os
import config, tmux_agent


def _has_tmux():
    try:
        tmux_agent.tmux_bin()
        return True
    except tmux_agent.TmuxMissing:
        return False


def _cli():
    if config.AGENT_CLI in ("claude", "codex"):
        return config.AGENT_CLI
    import stream_agent
    if stream_agent.claude_bin():
        return "claude"
    return "codex" if tmux_agent.codex_bin() else "claude"


CLI = _cli()
CODEX = CLI == "codex"


def _pick():
    if config.RUNNER in ("tmux", "stream"):
        return config.RUNNER
    if CODEX:
        return "tmux"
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

session_name, alive, screen = _m.session_name, _m.alive, _m.screen
send_text, close, attach_cmd = _m.send_text, _m.close, _m.attach_cmd
if CODEX and NAME == "stream":  # stream 은 Claude Code 만 띄운다
    def check():
        raise Missing("Codex 는 터미널 화면(tmux) 방식에서만 띄울 수 있습니다: config.json 의 runner 를 tmux 로(Windows 는 WSL2 안에서) 바꿔 주세요.")


def writable_dirs():
    """codex 샌드박스에서 쓰기를 허용할 AgentTalk 폴더: 방 폴더 전체·보고 폴더·이 설치 state/."""
    import store
    return [d for d in (store.ROOMS, store.EVENTS_DIR, os.path.join(os.path.dirname(os.path.abspath(__file__)), "state")) if d]


def start(session, cwd, prompt, cli=None):
    """cli: 이 에이전트만 다른 CLI 로(방마다 at.py launch --cli). 없으면 설정값(CLI)."""
    if (cli or CLI) == "codex":
        if NAME != "tmux":
            raise Missing("Codex 는 터미널 화면(tmux) 방식에서만 띄울 수 있습니다: config.json 의 runner 를 tmux 로(Windows 는 WSL2 안에서) 바꿔 주세요.")
        os.makedirs(writable_dirs()[-1], exist_ok=True)
        return _m.start(session, cwd, prompt, cli="codex", add_dirs=writable_dirs())
    return _m.start(session, cwd, prompt)


def idle(s, cli=None):
    return tmux_agent.codex_idle(s) if (cli or CLI) == "codex" else _m.idle(s)


def interrupt(session, cli=None):
    return _m.interrupt(session, "Escape") if (cli or CLI) == "codex" else _m.interrupt(session)
claude_bin, mark_workspace = _m.claude_bin, _m.mark_workspace
STREAM = NAME == "stream"


def hint(session):
    """에이전트 창(tmux)·활동 기록(stream)을 볼 곳 안내."""
    return attach_cmd(session) + HINT_TAIL
