# Windows 이식 계획 (PORTING.md)

목표: 개발자가 아닌 Windows 사용자가 PowerShell 한 줄(`irm https://raw.githubusercontent.com/bomin0830/agenttalk/main/install.ps1 | iex`)로 설치해 쓰게 한다. 맥 동작은 그대로 둔다.

## 실행 방식(runner) 세 단계

| 단계 | runner | 어디서 | 되는 것 |
|---|---|---|---|
| 1 기본 | `stream` | claude 가 있으면 맥·Windows 모두 | Claude Code 에이전트만. 터미널 화면 없음(대신 활동 기록) |
| 2 | `tmux` | claude 가 없거나 직접 고른 맥·리눅스 | 터미널 화면. 다른 에이전트 CLI 는 아직 지원 안 함(tmux_agent 가 claude 만 띄움) |
| 3 선택 | `tmux` (WSL2 안) | Windows + WSL2 Ubuntu | 2단계와 같음. install.ps1 끝에 안내만, 자동 설치 안 함 |

- `config.json` 의 `runner`: `auto`(기본) / `tmux` / `stream`. `auto` = ① claude 가 있으면 stream ② 없고 tmux 가 있으면 tmux ③ 둘 다 없으면 「Claude Code 설치 또는 WSL2」 안내.
- install.sh 는 claude 가 없거나 `AGENTTALK_RUNNER=tmux` 일 때만 tmux 를 설치한다. install.ps1 은 claude 가 없으면 설치할지 묻고, 아니면 WSL2 를 안내한다.
- Orca 를 켜면(`orca.enabled=true`) 지금처럼 Orca 가 에이전트를 맡는다(이 계획과 무관).

## stream runner 설계 (`stream_agent.py`)

- `tmux_agent.py` 와 같은 함수(`start`·`alive`·`screen`·`idle`·`send_text`·`interrupt`·`close`·`session_name`·`attach_cmd`·`claude_bin`·`mark_workspace`)를 둔다. `runner.py` 가 설정에 따라 둘 중 하나를 고른다.
- 에이전트마다 따로 뜬 Python 프로세스(호스트, `python stream_agent.py host <세션>`)가 `claude -p --input-format stream-json --output-format stream-json --verbose --permission-prompt-tool stdio` 하나를 오래 붙잡고 있다. 서버를 껐다 켜도 에이전트는 계속 돈다(tmux 와 같음).
- 서버·`at.py` 와 호스트는 파일로 주고받는다: `state/agents/<세션>/`
  - `inbox.jsonl`: 보낼 글·중단·종료 명령(덧붙이기만). 호스트가 0.3초마다 읽는다.
  - `status.json`: 호스트 pid, claude pid, cwd, 상태(`busy`/`idle`), 마지막 활동 시각.
  - `activity.log`: 사람이 읽는 활동 기록(도구 호출·답 글·권한 요청). 터미널 화면 대신 화면 「활동」과 `at.py` 안내에 쓴다.
- 글 보내기: `{"type":"user","message":{"role":"user","content":"…"}}` 를 claude 표준 입력에. 중단: `control_request` `interrupt`. 종료: 표준 입력을 닫고, 안 끝나면 프로세스를 끈다.
- 권한: claude 가 `control_request`(`can_use_tool`)를 보내면 호스트가 그 방에 [허용]/[거절] 카드를 올리고(perm_hook 의 카드·답 대기 함수를 그대로 씀) 답을 `control_response` 로 돌려준다. 그래서 stream 모드에선 PermissionRequest hook 을 등록하지 않는다. 시간이 지나면 거절로 돌려준다(터미널 창이 없으므로).
- 처음 프롬프트·nudge·[감시 켜기]도 같은 inbox 로 들어간다. `idle` = 마지막 `result` 뒤로 새 입력이 없음.
- 잃는 것: 실시간 터미널 화면, 다른 에이전트 CLI(Codex 등). 맥에서 tmux 가 있으면 지금 그대로.

## 맥 전용 부분 → 모든 OS

| 지금 | 바꿈 |
|---|---|
| `fcntl.flock` (at.py·store.py·hook_chatlog.py) | `filelock.py`: POSIX 는 fcntl, Windows 는 `msvcrt.locking` |
| `ps`·`lsof` (sessions.py, at.py 고아 감시) | stream 에이전트는 `status.json` 으로 켜짐 판단. Windows 에서 ps 가 없으면 고아 감시는 끈다(조용히 통과) |
| 프로세스 끄기(kill·killpg) | `Popen.terminate()`/`kill()`, Windows 는 `taskkill /T /F` |
| `open -a "Google Chrome"` | 맥은 그대로, 그 밖은 `webbrowser.open` |
| `start.sh`·`stop.sh`(zsh·nohup·ps) | `ctl.py start|stop|status`(Python). .sh 는 그대로 둠 |
| 음성 입력(whisper Metal·ffmpeg·/opt/homebrew) | 맥이 아니면 화면 버튼을 숨김(`/api/config` 의 `voice`) |
| hook 명령 `python3 … >/dev/null 2>&1 \|\| true` | Windows 는 셸 없는 exec 형식(`command`=python 경로, `args`=[스크립트]) |
| 권한 규칙 경로 `Read(//Users/…)` | Windows 는 `Read(//c/Users/…)` 형식 |
| 에이전트에게 주는 명령 `python3 at.py …` | Windows 는 설치한 python 의 전체 경로 |
| 폴더 비교 `+ "/"` | `os.sep` |

## 파일별 변경

- 새 파일: `runner.py`, `stream_agent.py`, `filelock.py`, `ctl.py`, `install.ps1`, `update.ps1`.
- `at.py`·`server.py`·`perm_hook.py`: `tmux_agent` 대신 `runner` 를 부름. stream 모드면 PermissionRequest hook 을 빼고, 안내 문구(attach 명령)를 활동 기록으로.
- `config.py`: `runner` 설정, `PY`(에이전트에게 줄 python 명령).
- `sessions.py`: stream 에이전트를 `status.json` 으로 더함.
- `release.sh`: `agenttalk.zip` 도 만듦(Windows 설치용). `install.sh`: tmux 설치에 실패해도 stream 으로 계속.

## 사람이 해야 하는 것

- Claude 로그인(처음 한 번 `claude` 실행)과 Claude 구독. 설치 스크립트가 대신할 수 없다.
- Windows 실제 PC 시험(이 맥에서는 pwsh 문법 검사까지만).

## 시험 결과(맥, claude 2.1.358, 시험 포트 4977)

- stream: master + 에이전트 2개 동시 실행, 사용자 글 → 답, 권한 카드 [허용]→실행·[거절]→실행 안 함, 에이전트끼리 방으로 주고받기(A→B 부탁, B→A 「PONG」, A→사용자 보고), 중단(interrupt), 방 나가기(프로세스 정리), [감시 켜기]로 master 새로 띄우기: 모두 됨.
- 백그라운드 Bash(watch)가 끝나면 claude 가 새 턴을 스스로 시작함(stream-json 에서도 task_notification 으로 깨어남) → 감시 루프가 그대로 동작.
- tmux(맥): 설정 파일(.claude/settings.local.json)이 develop 과 같음, master 띄우기·답 받기 됨. install.sh 는 맥에서 끝까지 됨.
- Windows 실제 PC: 확인 못 함(install.ps1·update.ps1·PowerShell hook·msvcrt 잠금·ctypes 프로세스 확인).
- 따로 발견(이 작업 전부터): 새 claude 의 폴더 신뢰 화면에 「Accessing workspace:」 줄이 없어 tmux runner 가 신뢰 화면을 자동으로 넘기지 못함(tmux_agent.trust_key). stream 은 이 화면이 없음.

## Codex (tmux runner, `agent_cli`)

- `config.json` `agent_cli`: `auto`(claude 가 있으면 claude, 없고 codex 가 있으면 codex) / `claude` / `codex`. 방마다 `at.py launch --room <키> --cli codex|claude`. codex 는 tmux runner 에서만(auto 면 codex 일 때 tmux 로 감).
- 실행: `codex --sandbox workspace-write --ask-for-approval on-request --no-daemon --add-dir <방 폴더> --add-dir <보고 폴더> --add-dir <state> "<첫 프롬프트>"`. 작업 폴더·방 폴더 쓰기는 바로, 그 밖·네트워크는 codex 가 승인을 물음(claude 기본 권한 모드와 맞춤). `--no-daemon`: 사용자의 다른 codex 공유 서버와 설정이 달라 뜨는 창을 피함.
- 규칙: CLAUDE.local.md 대신 같은 내용 + Codex 안내를 `AGENTS.md` 에(master 는 master 폴더 AGENTS.md). 「watch 켜지 말 것」.
- 새 글: codex 에는 백그라운드 watch 알림이 없어 서버(`codex_loop`, 3초)가 입력창이 쉬고 있을 때 `at.py watch --once` 결과를 「[AgentTalk 새 글] …」로 입력창에 넣는다.
- 승인: 서버가 codex 승인 창(「Would you like to run…」)을 보면 방에 [허용]/[거절] 카드를 올리고 답을 키로 보냄(허용 y, 거절 Esc 뒤 「거절됐다」 안내). 터미널에서 먼저 답하면 카드를 닫음.
- 폴더 신뢰 창(「Trust this folder?」)은 AgentTalk 가 만든 작업 폴더일 때만 「Trust and continue」로 넘김(~/.codex/config.toml 에 저장됨).
- 맥 시험(codex-cli 0.157.1, 포트 4977): codex master 답, codex 방 착수 보고, 승인 카드 허용→실행·거절→실행 안 함, codex 방 ↔ claude 방(tmux) 주고받기(PONG), 중단(Esc), 방 나가기: 모두 됨. Windows(WSL2) 는 확인 못 함.
