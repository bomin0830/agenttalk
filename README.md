<h1 align="center">AgentTalk</h1>

<p align="center">
  클로드 코드(Claude Code) 에이전트 여러 개에게 일을 맡기고, 브라우저 채팅방에서 주고받는 내 컴퓨터 안의 멀티 에이전트 도구
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
  <img alt="Python 3.9+" src="https://img.shields.io/badge/python-3.9%2B-3776AB.svg?logo=python&logoColor=white">
</p>

<p align="center">
  <b>한국어</b> | <a href="README.en.md">English</a>
  &nbsp;·&nbsp;
  <a href="https://bomin0830.github.io/agenttalk/"><b>설치 페이지</b></a>
  &nbsp;·&nbsp;
  <a href="https://bomin0830.github.io/agenttalk/guide.html"><b>사용 가이드</b></a>
</p>

![결정 카드와 진행 보고가 있는 방](screenshots/room.png)

AgentTalk는 Claude Code를 위한 로컬 웹 UI입니다. 코딩 에이전트 여러 개를 동시에 돌리고, 메신저처럼 채팅하며 AI 에이전트 협업을 이끕니다.

**방 하나에 일 하나.** 일마다 방을 만들면 그 일만 맡는 담당 에이전트가 붙어 동시에 일합니다. 에이전트는 방에 보고·질문·결정 카드를 올리고, 사람은 브라우저에서 버튼으로 답합니다. 개발자가 아니어도 쓸 수 있게 화면과 안내는 쉬운 한국어로 되어 있습니다.

- **master = 총괄 비서.** 맨 위 master 방에서 아직 정하지 않은 일을 상의하면, 일이 정해질 때 담당 방을 만들어 맡깁니다.
- **카드로 답하기.** 고를 것은 결정 카드, 허락할 것은 [허용]/[거절] 권한 카드로 옵니다.
- **기다리는 동안 토큰 0.** 에이전트는 내 글이 올 때까지 멈춰 있다가 글이 오면 깨어납니다.
- **설치가 가볍습니다.** Python 표준 라이브러리만 쓰고, 데이터는 내 컴퓨터의 방 폴더 파일에 쌓입니다.

## 🚀 설치 (한 줄)

**Mac 터미널에 붙여 넣으세요:**

```sh
curl -fsSL https://raw.githubusercontent.com/bomin0830/agenttalk/main/install.sh | bash
```

Homebrew(없으면, 맥 비밀번호를 물음)·python3를 깔고(tmux는 Claude Code가 없거나 `AGENTTALK_RUNNER=tmux`일 때만), 최신 Release를 `~/agenttalk`에 받아 `config.json`(없을 때만)을 만들고 서버를 켠 뒤 점검(doctor)까지 합니다. 사람이 할 것은 맥 비밀번호 입력과 Claude Code 설치·로그인(유료 Claude 구독 필요)뿐입니다. 설치 폴더는 `AGENTTALK_DIR=~/다른폴더`를 앞에 붙여 바꿉니다. 터미널 창이 보이는 tmux 방식으로 설치하려면 끝의 `bash`를 `AGENTTALK_RUNNER=tmux bash`로 바꿉니다.

**Windows PowerShell에 붙여 넣으세요(베타):**

```powershell
irm https://raw.githubusercontent.com/bomin0830/agenttalk/main/install.ps1 | iex
```

관리자 권한 없이 Python(Git이 없으면 winget으로 Git도)을 이 사용자 폴더에 깔고, Claude Code가 없으면 설치할지 묻고(Enter = 설치), 최신 Release(`agenttalk.zip`)를 `%LOCALAPPDATA%\AgentTalk`에 받아 `config.json`(`runner: stream`)을 만든 뒤 시작 메뉴 바로가기(켜기·끄기·업데이트)와 로그인 때 자동 시작을 등록하고 서버를 켜 브라우저를 엽니다. 사람이 할 것은 Claude 로그인(새 PowerShell 창에서 `claude`)과 master 방 [감시 켜기]뿐입니다. 음성 입력은 Mac 전용입니다.

> [!WARNING]
> **Windows는 베타입니다.** 실제 Windows PC에서는 아직 시험하지 않았습니다(Mac에서 PowerShell 문법 검사와 stream 방식 동작만 확인). 안 되면 [Issues](https://github.com/bomin0830/agenttalk/issues)에 알려 주세요.

**또는 Claude Code에 이 문장을 붙여 넣으세요:**

```text
gh repo clone bomin0830/agenttalk ~/agenttalk 로 받은 뒤 ~/agenttalk/INSTALL.md 를 읽고 그 순서대로 AgentTalk를 설치해 줘
```

(Homebrew·gh가 없으면 먼저 설치하고 `gh auth login`(아무 GitHub 계정)을 마친 뒤에 붙여 넣으세요.)

## ⏱ 빠른 시작

1. **권한 묻기 건너뛰기(권장, 처음 한 번):** master를 켜기 전에 아래 한 줄을 터미널(Windows는 PowerShell)에 붙여 넣습니다. Claude Code 설정 파일(`~/.claude/settings.json`, Windows는 `%USERPROFILE%\.claude\settings.json`)에 `permissions.defaultMode: "bypassPermissions"`와 `skipDangerousModePermissionPrompt: true`를 더합니다(다른 설정은 그대로). 이걸 안 하면 master가 다른 에이전트를 만들어 일을 시킬 때마다 방에 [허용]/[거절] 카드가 쌓이고 답할 때까지 멈춥니다.

   ```sh
   python3 -c "import json,os;p=os.path.expanduser('~/.claude/settings.json');os.makedirs(os.path.dirname(p),exist_ok=True);s=json.load(open(p,encoding='utf-8-sig')) if os.path.exists(p) else {};s.setdefault('permissions',{})['defaultMode']='bypassPermissions';s['skipDangerousModePermissionPrompt']=True;json.dump(s,open(p,'w',encoding='utf-8'),indent=2);print('saved:',p)"
   ```

   > [!CAUTION]
   > 이 설정을 하면 에이전트가 파일 지우기·명령 실행도 묻지 않고 합니다. 내 컴퓨터·내 프로젝트에서만 쓰세요. 설정 뒤 `doctor`의 bypassPermissions ⚠️는 이 설정 때문이라 정상입니다. 되돌리려면 그 파일에서 `"defaultMode": "bypassPermissions"`를 지웁니다. 이미 켜진 에이전트는 다시 켜야 적용됩니다.

2. **master 켜기:** 터미널에서 `python3 ~/agenttalk/at.py master-start` (Windows: 브라우저 master 방의 [감시 켜기])
3. **브라우저로 열기:** http://localhost:4900 (설치 때 포트가 바뀌었으면 그 번호). master 방 위에 「master 감시: 켜짐」이 보이면 준비 끝입니다.
4. **첫 일 맡기기:** 왼쪽 위 [+ 추가] → 일 이름(예: 가족 여행 일정 짜기) → [만들고 들어가기]. 10~20초 안에 담당 에이전트가 일을 시작합니다.
5. **카드에 답하기:** 결정 카드는 선택지 버튼(「권장」이 에이전트가 권하는 안), 권한 카드는 내용을 읽고 [허용]/[거절].
6. **막히면 점검:** `python3 ~/agenttalk/at.py doctor` — ❌ 줄마다 해결 방법이 나옵니다.

잘 쓰는 요령·상황별 방법·문제 해결은 **[사용 가이드](https://bomin0830.github.io/agenttalk/guide.html)**에 있습니다(자세한 화면 설명: [docs/USER_GUIDE.ko.md](docs/USER_GUIDE.ko.md)).

## 실행 방식 3가지

고르지 않아도 됩니다. `config.json`의 `runner`가 `auto`(기본)면 Claude Code가 있으면 1번, 없고 tmux가 있으면 2번을 쓰고, 둘 다 없으면 Claude Code 설치나 WSL2를 안내합니다. Claude Code가 있어도 `"runner": "tmux"`로 2번을 고를 수 있습니다. Orca를 켜면(`orca.enabled: true`) Orca가 에이전트를 맡습니다.

| 방식 | OS | 쓸 수 있는 에이전트 | 터미널 창 | 상태 |
|---|---|---|---|---|
| 1. Claude Code 직접 실행(stream) | Mac · Windows · Linux | Claude Code | 없음(뒤에서 돎, 활동 기록 `state/agents/<세션>/activity.log`) | **기본** · Mac에서 시험함 · Windows는 베타 |
| 2. 터미널 방식(tmux) — 터미널 창이 보이는 방식(`runner: tmux`) | Mac · Linux | 지금은 Claude Code만. 다른 에이전트 CLI(Codex 등)는 준비 중 | 있음(`tmux attach`로 직접 볼 수 있음) | 선택 |
| 3. Windows + WSL2 | Windows(선택) | 2번과 같음 | 있음 | 직접 설정(자동 설치 안 함) |

- 1번에서는 권한 요청이 방 [허용]/[거절] 카드로만 오고, `permission_wait_sec`(기본 1800초) 동안 답이 없으면 거절로 처리합니다. 위 「권한 묻기 건너뛰기」를 했으면 카드가 뜨지 않습니다.
- 3번: 관리자 PowerShell에서 `wsl --install` → Ubuntu 창에서 `sudo apt-get update && sudo apt-get install -y tmux python3 curl` → `curl -fsSL https://raw.githubusercontent.com/bomin0830/agenttalk/main/install.sh | AGENTTALK_RUNNER=tmux bash`. Windows 설치와 따로 돌아가므로 하나만 쓰세요.

## 목차 (참고 자료)

아래는 직접 설치·설정하거나 고급 기능을 쓰는 분을 위한 참고 자료입니다.

- [설치·실행 (직접 할 때)](#설치실행-직접-할-때)
- [업데이트·릴리스](#업데이트릴리스)
- [Orca 없이 쓰기 (기본)](#orca-없이-쓰기-기본)
- [폰 등 다른 기기에서 접속](#폰-등-다른-기기에서-접속)
- [에이전트 쪽 명령](#에이전트-쪽-명령)
- [master 운영 (Orca를 쓸 때)](#master-운영-orca를-쓸-때)
- [설정 (config.json)](#설정-configjson)
- [보안](#-보안)
- [라이선스](#라이선스)

| 옆 칸에 열린 Markdown 문서 | 사람이 A를 고른 뒤의 결정 카드 |
|---|---|
| ![옆 칸에 열린 Markdown 문서](screenshots/doc-viewer.png) | ![사람이 A를 고른 뒤의 결정 카드](screenshots/decision-answered.png) |

## 설치·실행 (직접 할 때)

처음 설치는 [설치](#-설치-한-줄)의 「Claude Code에 붙여 넣는」 한 문장으로 Claude Code에 맡기는 것을 권한다([INSTALL.md](INSTALL.md) 순서대로 한다). 직접 하려면 아래.

| 구분 | 필요한 것 |
|---|---|
| 항상 | Python 3.9+, zsh(`start.sh`·`stop.sh`는 zsh 전용이라 macOS 기본 셸로 돈다. zsh가 없으면 `python3 ctl.py start`·`stop`·`status`로 같은 일을 한다(모든 OS)) |
| Orca 없이 쓸 때(기본) | Claude Code(tmux 방식을 고르면 tmux도) |
| 선택 | [Orca](https://github.com/stablyai/orca) CLI(에이전트 자동 생성·종료) |

```sh
cp config.example.json config.json   # 필요한 값만 고친다(설정 파일이 없어도 기본값으로 뜬다)
./start.sh                           # http://localhost:4900
./stop.sh
```

- 포트만 바꾸려면 `AGENTTALK_PORT=4950 ./start.sh`. 앞에서 띄우려면 `python3 server.py`.
- 설치 점검: `python3 at.py doctor`(Python·설정·tmux·claude·서버·master 실행·master 감시를 ✅/❌와 해결 방법으로 보여 준다. 권한 모드가 `bypassPermissions`면 ⚠️).

> [!NOTE]
> Orca 없이 쓸 때는 `config.example.json` 대신 [INSTALL.md](INSTALL.md) 3단계의 설정을 쓴다. 예시 파일은 `fixed_rooms._master.worktree`가 `.`이라 그대로 쓰면 master 폴더가 이 설치 폴더가 된다.

## 업데이트·릴리스

- 버전은 `VERSION` 파일(예 `0.1.0`)에 있다. `python3 at.py --version`, `python3 at.py doctor` 맨 윗줄에서 볼 수 있다.
- 서버는 켜질 때와 하루에 한 번 GitHub 최신 Release만 확인한다(보내는 정보 없음, 오프라인·Release 없음이면 조용히 넘어감). 새 버전이 있으면 방 목록 위에 「업데이트 있음 vX — update.sh 실행」이 뜬다.
- 업데이트: `~/agenttalk/update.sh`(Windows: 시작 메뉴 「AgentTalk 업데이트」 = `update.ps1`). 새 Release 묶음을 받아 코드만 바꾸고 `config.json`·`docs/` 방 데이터·`state/`는 그대로 둔다. 고친 `rules/*.md`는 남기고 새 판을 `.new`로 옆에 둔다. 서버가 켜져 있었으면 다시 켠다.
- 릴리스(관리자): `VERSION`을 올려 커밋 → main 머지 → main에서 `./release.sh <버전>` → 출력된 `gh release create …` 명령 실행. 묶음 이름은 항상 `agenttalk.tar.gz`(Mac·Linux)와 `agenttalk.zip`(Windows)이다(설치 수는 Release에 올린 이 두 파일의 내려받기 수로 본다. 자동 Source code 묶음은 세지 않는다).

## Orca 없이 쓰기 (기본)

`orca.enabled: false`(기본)이고 `runner`가 tmux로 정해지면(직접 `"runner": "tmux"`를 쓰거나, Claude Code가 없고 tmux가 있을 때) 에이전트를 tmux 세션으로 띄운다. 필요한 것: tmux(`brew install tmux`), Claude Code. 기본(Claude Code가 있음)은 아래 「stream 방식」 접힌 칸대로 돈다.

- **master(총괄 비서):** `python3 at.py master-start` → tmux 세션 `agenttalk-master`가 `fixed_rooms._master.worktree` 폴더(설정이 없으면 `<workspaces_dir>/master`)에서 claude를 띄우고, 그 폴더 `CLAUDE.md`에 `rules/master.md` 경로를 적어 매번 Read로 읽게 한다(폴더 밖 파일 `@`불러오기는 Claude Code 승인 전에는 읽히지 않아 쓰지 않음). 화면 master 방의 [감시 켜기]도 같은 일을 한다(떠 있으면 감시 켜라는 글을 보내고, 없으면 새로 띄움).
- **담당 에이전트:** 화면 [+ 추가](제목만 쓰면 됨. 키는 `T-<월일>-<번호>`로 자동)나 방의 [에이전트 만들기]를 누르면 `workspaces_dir`(기본 `~/agenttalk-work`)`/<키>` 폴더에 규칙(`CLAUDE.local.md`)과 hook을 두고 tmux 세션 `agenttalk-<키>`로 바로 띄운다. 같은 제목의 방이 이미 있으면 그 방으로 간다.
- **다시 띄우기:** 에이전트 세션이 꺼지면 방 위에 [멈춤 — 다시 띄우기]가 나온다. 누르면 같은 폴더에서 다시 띄운다.
- **중단·나가기:** 「답장 입력중」 옆 X → [중단]을 누르면 그 방 담당 에이전트 세션에 Ctrl-C를 보내 멈춘다(master 방은 중단 글만 보낸다). [채팅방 나가기]는 세션을 닫고 방을 보관한다(작업 폴더는 남김).
- **권한 창:** 에이전트 폴더의 `.claude/settings.local.json`에 PermissionRequest hook(`perm_hook.py`)이 자동 등록된다. 에이전트가 허락을 구하면 방에 [허용]/[거절] 카드가 올라오고, 누른 답이 Claude Code로 돌아간다. 자세한 동작은 아래 접힌 칸.
- **신뢰 화면:** claude가 처음 여는 폴더에서 묻는 「이 폴더를 믿나요?」는 AgentTalk가 만든 작업 폴더(표시 파일 `.agenttalk-workspace`가 있고 화면의 경로가 그 폴더와 같을 때)에서만 자동으로 「Yes」를 고른다.
- **세션 보기:** `tmux -L agenttalk attach -t agenttalk-<키>`, 나오기 `Ctrl-b d`. 세션은 AgentTalk 전용 tmux 서버(`-L agenttalk`, `~/.tmux.conf` 안 읽음)에 뜬다. 소켓 이름은 config `tmux_socket`으로 바꾼다(한 컴퓨터에 설치가 둘 이상일 때). 터미널에서 직접 친 질문과 그 답도 방에 글로 남는다(Stop hook `hook_chatlog.py`, 자동 등록).
- **첫 실행:** 서버가 처음 뜰 때(방이 비어 있으면) master 방 환영 글과 예시 방(`EXAMPLE-1`)을 만든다.

<details>
<summary><b>stream 방식(Claude Code 직접 실행, 기본)</b></summary>

- 에이전트마다 따로 뜬 Python 호스트(`stream_agent.py`)가 `claude -p --input-format stream-json --output-format stream-json` 하나를 붙잡고 있다. 서버를 껐다 켜도 에이전트는 계속 돈다.
- 터미널 창이 없다. 방 안내의 「활동 기록」 경로(`state/agents/<세션>/activity.log`)에 도구 호출·답 글·권한 요청이 남는다.
- 권한은 PermissionRequest hook을 쓰지 않고 호스트가 방 [허용]/[거절] 카드로 받는다. `permission_wait_sec` 동안 답이 없으면 거절로 돌려준다.
- [중단]·[채팅방 나가기]·[멈춤 — 다시 띄우기]·[감시 켜기]는 tmux 방식과 같게 동작한다. Claude Code 말고 다른 에이전트 CLI는 띄우지 못한다.

</details>

<details>
<summary><b>권한 카드 자세히</b></summary>

- 터미널의 기본 권한 창은 hook을 기다리지 않고 동시에 뜬다(claude 2.1.352에서 확인). 먼저 답한 쪽이 적용되며, `tmux -L agenttalk attach -t agenttalk-<키>`로 터미널에서 먼저 답하면 카드는 「터미널 권한 창에서 먼저 답함」으로 닫힌다.
- `permission_wait_sec`(기본 1800초) 동안 카드에 답이 없으면 카드만 닫는다(거절하지 않음). 터미널 권한 창은 그대로 떠 있어 거기서 답해야 이어진다.
- Claude Code 기본 권한 모드가 `bypassPermissions`면 허락을 묻지 않으므로 카드가 뜨지 않는다. 카드를 쓰려면 기본 권한 모드로 둔다(`at.py doctor`가 ⚠️로 알려 준다).
- 미리 허용(카드 없이 바로): 이 설치 `at.py`의 방 글·감시 명령(post·watch·typing·doctor·rooms·request-agent·rule-request·`--help`, 절대 경로로 부를 때만), 규칙 파일 두 개·그 방 폴더·작업 폴더 읽기, 그 방 폴더의 `task-plan.md` 고치기(담당 에이전트만). 그 밖의 파일 쓰기와 명령은 카드로 묻는다.
- `at.py post`의 `--from user`·`--from system`은 사람이 터미널에서 직접 칠 때(TTY)만 된다. 터미널이 아닌 곳(에이전트·스크립트)에서 부른 `--file`·`--image`는 부른 쪽 자기 방의 방 폴더와 작업 폴더(master는 master 폴더) 안 파일만 붙는다. 다른 곳의 파일은 작업 폴더로 복사한 뒤 붙인다(Orca 모드는 첨부 제한 없음).
- 감시가 꺼진 채 글이 오면(예: 터미널 권한 창에서 Esc) 서버가 에이전트 창이 입력창에서 쉬고 있을 때만 「[AgentTalk 감시 켜기]」 한 줄을 보낸다. 같은 감시는 한 번에 하나만 돈다(두 번째는 「이미 켜져 있음」으로 바로 끝남).
- 카드의 비밀값(토큰·암호 등) 가리기는 최선 노력이다. 모든 형식을 가리지는 못한다.

</details>

> [!NOTE]
> 포트·PID 충돌 주의: 한 컴퓨터에 AgentTalk를 둘 이상 설치하면 포트를 서로 다르게 둔다. PID 파일은 설치 폴더의 `state/agenttalk-<포트>.pid`라 `stop.sh`는 자기 설치가 띄운 서버만 끈다.

## 폰 등 다른 기기에서 접속

1. `remote_network`에 접속을 허용할 대역을 넣는다(예: `<내 VPN 대역>`). 기본값 `null`은 이 컴퓨터(loopback)에서만 열린다.
2. `extra_hosts`에 그 기기가 쓰는 주소(`<내 VPN 주소>`·호스트 이름)를 넣고 서버를 다시 띄운다.
3. 처음 한 번 `http://<주소>:<포트>/?t=<토큰>`으로 연다. 토큰은 서버가 처음 뜰 때 만든 `state/phone-token` 파일의 값이다. 한 번 열면 쿠키가 남아 다음부터는 `?t=` 없이 열린다.
4. 토큰을 옮기기 번거로우면 `python3 at.py pair-code`가 내는 6자리 1회용 코드(10분)를 `?t=<코드>`로 써도 된다.

### 터널(ngrok·cloudflared)로 접속

VPN 없이 터널 주소로 열 수도 있다. `tunnel_hosts`를 켠 경우에만 된다.

1. `tunnel_hosts`에 터널 주소의 끝부분을 넣고 서버를 다시 띄운다. 예: `"tunnel_hosts": [".ngrok-free.app", ".ngrok-free.dev", ".ngrok.app", ".trycloudflare.com"]`. ngrok은 계정·요금제에 따라 주소 끝부분이 다르니, ngrok이 준 주소에 맞는 끝부분을 넣는다. 기본값 `[]`이면 Host를 그대로 넘기는 터널(기본 설정)로 온 요청은 403, Host를 `localhost`로 바꿔 넘기는 터널로 온 요청은 토큰이 없으면 401.
2. 서버의 http 포트로 터널을 연다: `ngrok http 4900` 또는 `cloudflared tunnel --url http://localhost:4900`. Host를 바꾸는 옵션(`--host-header`, `--http-host-header`)은 쓰지 않는다(쓰면 글쓰기·카드 답이 403으로 막힌다).
3. 처음 한 번 `https://<터널 주소>/?t=<토큰>` 또는 `https://<터널 주소>/?t=<pair-code 6자리>`로 연다. 쿠키가 남아 다음부터는 `?t=` 없이 열린다.

| 터널 | 상태 |
|---|---|
| cloudflared quick tunnel(`cloudflared tunnel --url …`) | 확인됨 |
| ngrok(`ngrok http …`) | 확인 못 함(같은 검사를 받지만 직접 시험하지 못함) |

- 터널을 거친 요청은 이 컴퓨터 안에서 와도 토큰(쿠키·`?t=`)이 있어야 열린다. 터널이 붙이는 헤더(`X-Forwarded-For`·`Forwarded`·`CF-*`·`ngrok-*` 등)로 알아본다. 아이콘·manifest도 토큰 없이는 안 열린다.
- 터널로 온 글쓰기·카드 답(POST)은 브라우저가 보내는 `Origin`이 터널 주소와 같을 때만 받는다. `Origin`이 없으면 거부한다.
- 터널로 받은 쿠키에는 항상 `Secure`가 붙는다(`X-Forwarded-Proto` 값과 상관없음). 그래서 터널 주소는 https로 연다.

> [!WARNING]
> - 터널 주소를 남에게 알리지 말 것. 토큰은 비밀번호처럼 다루고, 쓰지 않을 때는 터널을 끈다.
> - `tunnel_hosts`를 켜지 않은 채 터널을 열지 말 것. 헤더를 붙이지 않는 TCP 터널(`ssh -R`, `ngrok tcp` 등)은 어떤 설정으로도 쓰지 말 것. 이유는 [보안](#-보안) 참고.

## 에이전트 쪽 명령

```sh
python3 at.py create --title "로그인 문구 수정" --key PROJ-123 --no-agent   # 방 만들기
python3 at.py post --room PROJ-123 --from PROJ-123 --type REPORT --text "착수" --progress 10
python3 at.py post --room PROJ-123 --from PROJ-123 --type DECISION --title "방식 선택" \
  --option "A|기존 화면 고치기|권장|변경 적음" --option "B|새 화면"
python3 at.py watch --room PROJ-123 --until-event   # 사람이 쓴 글이 오면 출력하고 끝남(대기 중 토큰 0)
python3 at.py rooms
```

전체 명령은 `python3 at.py -h`, 파일 맨 위 설명 참고.

## master 운영 (Orca를 쓸 때)

master는 티켓 에이전트가 없는 방의 글에 답하고, 티켓 에이전트를 띄우는 Claude Code 세션이다. 규칙은 `rules/master.md`, 티켓 에이전트 규칙은 `rules/ticket-agent-rules.md`(설정 `master_rules_file`·`agent_rules_file`로 바꿀 수 있다).

<details>
<summary><b>Orca로 master 띄우는 순서</b></summary>

1. `root` 폴더(Orca에 등록된 git 레포)에서 Claude Code를 열고 `rules/master.md`를 읽게 한다.
2. 감시를 켠다: `python3 at.py watch --all --name <master_name> --until-event`(Bash 백그라운드). `--name`은 `master_name`과 같아야 한다.
3. 화면 [+ 추가]·[에이전트 생성 요청]이 오면 watch에 `[에이전트 생성 요청] <키> …`가 나온다. master가 규칙 파일을 확인한 뒤 `python3 at.py launch --room <키>`로 티켓 에이전트를 띄운다. launch는 `<workspaces_dir>/<키>`에 Orca 워크트리를 만들고 `CLAUDE.local.md`(규칙 원본 경로)와 hook을 넣은 뒤 Claude Code를 실행한다.
4. 방을 끝내면 `python3 at.py leave --room <키>`(화면 [채팅방 나가기]와 같음).

Orca 모드에서 [+ 추가]에 티켓 키를 비우면 방을 만들지 않고 master 방에 논의 글을 올린다. Orca가 꺼져 있으면(`orca.enabled: false`) `at.py create`·`launch`는 runner(기본 stream, 또는 tmux)로 에이전트를 띄운다(위 「Orca 없이 쓰기」).

티켓 에이전트 폴더에는 Stop hook(`hook_chatlog.py`)이 자동으로 들어간다. Orca master의 터미널 대화도 방에 남기려면 master 폴더의 Claude Code Stop hook에 `python3 <이 폴더>/hook_chatlog.py`를 건다.

</details>

## 설정 (config.json)

상대 경로는 `root` 기준이다. 비워 두면 기본값.

<details>
<summary><b>설정 항목 전체 표 열기</b></summary>

| 항목 | 기본값 | 설명 |
|---|---|---|
| `port` | 4900 | http 포트. https는 port+1(`state/tls/cert.pem`·`key.pem`이 있을 때만) |
| `root` | `.` | 문서 경로(`docs/…`)의 기준 폴더. Orca를 쓰면 Orca에 등록된 git 레포여야 한다(launch가 이 레포에서 워크트리를 만든다) |
| `rooms_dir` | `docs/rooms` | 방 데이터 폴더(대화·첨부). 나간 방은 그 안 `_archive`로 옮겨진다 |
| `doc_dirs` | `["docs"]` | 화면 문서 칸에서 열 수 있는 폴더 |
| `extra_image_dirs` | `[]` | md 안 절대 경로 이미지를 보여 줄 폴더 |
| `master_name` | `master` | 에이전트가 없는 방의 글을 받는 총괄 에이전트 이름 |
| `fixed_rooms` | `_master`만 | 항상 있는 방. `title`, `owner`(답하는 에이전트), `worktree`(그 에이전트 폴더. 비우면 Orca: `root` / Orca 없이: `<workspaces_dir>/master`), `own_watch`(true면 `watch --all`에서 뺌) |
| `repos` | `[]` | Orca를 쓸 때 [+ 추가] 화면의 레포 목록(Orca 레포 목록을 못 읽으면 이 값). Orca 없이 쓰면 이 칸은 화면에 나오지 않는다 |
| `capture_dir` | 없음(꺼짐) | [최근 캡처 첨부]가 읽는 폴더(예: `~/Desktop`). 비우면 이 버튼이 아무것도 첨부하지 않는다 |
| `todo_dir` | `docs/todo` | 입력창에서 `/todo 내용`을 보내면 날짜별 `YYYY-MM-DD.md`에 `- [ ] 내용 (HH:mm)` 한 줄이 쌓이는 폴더(티켓 방이면 `[키] 내용`). master 방 MD 뷰어 맨 앞에 오늘 파일이 고정된다 |
| `avatar_dir` | 없음 | 방 아바타 이미지 폴더 |
| `chatlog_dirs` | `{}` | 방별 지난 대화 md 폴더 `{방 키: 폴더}` |
| `events_dir` | 없음 | 옛 로그 형식으로도 내보낼 폴더(없으면 끔) |
| `extra_hosts` | `[]` | 폰 등 다른 기기에서 접속할 때 쓰는 IP·호스트 이름 |
| `remote_network` | 없음(로컬만) | 토큰을 받고 접속을 허용할 대역(예: `<내 VPN 대역>`). `null`이면 로컬만 |
| `tunnel_hosts` | `[]`(꺼짐) | 토큰을 받고 접속을 허용할 터널 주소 끝부분(예: `.ngrok-free.app`, `.ngrok-free.dev`, `.trycloudflare.com`). `.app`처럼 이름 칸이 하나뿐인 값은 무시. 포트가 붙은 주소는 거부 |
| `utc_offset_hours` | 9 | 시간 표시 기준 |
| `jira.site` | 없음 | 예: `https://<사이트>.atlassian.net`. 비우면 Jira 버튼을 숨긴다. 채우면 `~/.config/agenttalk/jira.env` 토큰이 자동으로 쓰인다 |
| `jira.transitions` | 비움 | 상태 바꾸기 메뉴의 목표 상태 id. 비운 항목은 숨김 |
| `jira.jql`, `jira.auto_rooms` | 진행 중 내 티켓, false | true면 Orca Jira 연결로 5분마다 방 자동 개설 |
| `orca.enabled` | false | Orca CLI로 에이전트 생성(`at.py launch`)·종료(`leave`)·중단·레포 목록 |
| `orca.base_branch`, `agent_prompt_prefix`, `agent_plugins` | `main`, 없음, 없음 | 에이전트 워크트리 기준 브랜치, 첫 프롬프트 앞말, 켤 Claude Code 플러그인 |
| `workspaces_dir` | Orca: 없음 / Orca 없이: `~/agenttalk-work` | 티켓 에이전트 작업 폴더(`<폴더>/<키>`). Orca를 쓰면 Orca가 실제로 워크트리를 만드는 위치와 같아야 한다 |
| `runner` | `auto` | 에이전트 실행 방식: `auto`(Claude Code가 있으면 stream, 없고 tmux가 있으면 tmux) / `tmux` / `stream`. Orca를 켜면 쓰지 않는다 |
| `tmux_socket` | `agenttalk` | (tmux) AgentTalk 전용 tmux 서버 이름(`tmux -L <이름>`). 설치가 둘 이상이면 서로 다르게 |
| `permission_wait_sec` | 1800 | 권한 카드 답을 기다리는 시간(초). tmux: 지나면 카드만 닫고 터미널 권한 창에 맡긴다 / stream: 지나면 거절 |
| `agent_rules_file`, `master_rules_file` | 이 폴더의 `rules/ticket-agent-rules.md`, `rules/master.md` | 에이전트가 매번 읽을 규칙 파일 |
| `orca_profile_db`, `hook_skip_prefixes` | Orca 기본 위치, `[]` | hook이 자동 실행 프롬프트를 거르는 데 씀 |

</details>

> [!NOTE]
> Jira 토큰은 설정 파일이 아니라 `~/.config/agenttalk/jira.env`(권한 600)에 둔다: `JIRA_EMAIL=…`, `JIRA_API_TOKEN=…`.

## 🔒 보안

> [!WARNING]
> - **권한 카드는 보안 경계가 아니다.** 같은 계정으로 도는 다른 에이전트·프로그램은 방 파일에 답을 위조해 쓸 수 있다. hook은 사용자(role=user)가 고른 A(허용)·B(거절)만 받지만, 꼭 막아야 하는 명령은 Claude Code 권한 규칙(deny)으로 막는다.
> - **터널·프록시는 위 「터널(ngrok·cloudflared)로 접속」 방법으로만 쓴다.** 서버는 터널이 붙이는 헤더로 터널 요청을 알아보고 토큰을 요구한다. 헤더를 붙이지 않는 터널(`ssh -R`, `ngrok tcp` 등)이나 그 헤더를 지우는 설정은 서버가 알아볼 수 없어 이 컴퓨터에서 온 요청처럼 토큰 없이 열리므로 쓰지 말 것.
> - **방 글·첨부는 암호화 없이 방 폴더 파일에 그대로 저장된다. 비밀번호·토큰 값은 방에 쓰지 않는다.** 카드의 비밀값 가리기도 최선 노력이라 모든 형식을 가리지는 못한다.

<details>
<summary><b>접속 허용 범위와 저장 방식</b></summary>

- 0.0.0.0에 바인드하지만 loopback만 바로 허용, `remote_network` 대역과 터널을 거친 요청은 토큰 쿠키가 있어야 하고, 나머지는 403.
- 토큰·인증서·세션 상태는 `state/`에 생기며 git에 넣지 않는다(`.gitignore`).
- 방 데이터(`docs/`)도 사용자 가이드 파일 빼고 git에 넣지 않는다.

</details>

## 라이선스

[MIT](LICENSE)
