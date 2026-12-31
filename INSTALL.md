# AgentTalk 설치 절차 (Claude Code가 읽고 따르는 문서)

이 문서는 Claude Code가 사용자 대신 AgentTalk를 설치할 때 따르는 절차다. 사용자는 개발자가 아닐 수 있다.

- 사용자에게는 한국어로, 쉬운 말로, 지금 무엇을 하는지 한 줄씩 알린다.
- 명령은 Claude가 직접 실행한다. 사용자가 직접 해야 하는 것(비밀번호 입력, GitHub 로그인)만 부탁하고, 그때는 무엇을 어디에 치면 되는지 정확히 알려 준다.
- 비밀번호·토큰 값은 대신 입력하거나 화면에 적지 않는다.
- 한 단계가 실패하면 다음 단계로 넘어가지 말고, 원인과 해결 방법을 쉬운 말로 알린 뒤 고친다.
- 맥(macOS) 기준이다. 아래에서 `<설치 폴더>`는 `~/agenttalk`다.

## 0. 한 줄 설치(먼저 시도)

`curl -fsSL https://raw.githubusercontent.com/bomin0830/agenttalk/main/install.sh | bash` 를 실행한다. 이 스크립트가 아래 1~3·5·7단계(Homebrew·python3·tmux 설치, 최신 Release 받기, config.json 만들기, 서버 켜기, doctor)를 한 번에 한다. gh 로그인은 필요 없다.
- Homebrew가 없으면 맥 비밀번호를 묻는다. 사용자에게 터미널에 직접 입력해 달라고 부탁한다.
- 끝나면 6단계(master-start)와 7단계(doctor)만 이어서 한다. Claude Code가 없거나 로그인이 안 돼 있으면 사용자에게 설치·로그인을 부탁한다.
- 스크립트가 실패하거나 아직 Release가 없으면(받기 실패) 아래 1단계부터 직접 한다.

## 업데이트

`~/agenttalk/update.sh` 를 실행한다. 최신 Release가 지금 버전(`VERSION`)보다 새로울 때만 코드를 바꾸고, `config.json`·방 데이터(`docs/`)·`state/`는 그대로 둔다. git으로 받은 설치(1단계)는 `cd ~/agenttalk && git pull`로 바꾼다.

## 1. 레포 받기

1. Homebrew(맥에 프로그램을 까는 도구)부터 확인한다: `brew --version`. 없으면 사용자에게 https://brew.sh 의 설치 명령을 터미널에 붙여 넣고 맥 비밀번호를 입력해 달라고 부탁한다(비밀번호는 사용자가 직접 입력). 설치가 끝나면 화면 끝의 「Next steps」 안내(PATH 추가 명령 두 줄)도 실행한 뒤 `brew --version`이 되는지 다시 본다.
2. `~/agenttalk` 폴더가 이미 있으면 `cd ~/agenttalk && git pull`만 하고 2단계로 간다.
3. `gh --version`으로 GitHub CLI가 있는지 본다. 없으면 `brew install gh`.
4. `gh auth status`로 로그인 상태를 본다. 로그인이 안 돼 있으면 사용자에게 부탁한다:
   「터미널에 `gh auth login`을 입력하고, 안내대로 GitHub.com → HTTPS → 브라우저 로그인을 골라 주세요. 끝나면 알려 주세요.」
   (이 레포는 공개라 아무 GitHub 계정이면 된다. 로그인은 `gh repo clone`을 쓰기 위해 필요하다.)
5. `gh repo clone bomin0830/agenttalk ~/agenttalk`

## 2. 필요한 프로그램 확인

1. Python 3.9 이상: `python3 --version`. 없거나 낮으면 `brew install python`.
2. tmux(에이전트가 일하는 보이지 않는 창): `tmux -V`. 없으면 `brew install tmux`.
3. Claude Code: `claude --version`(지금 이 Claude가 돌고 있으면 이미 있다).
4. Claude Code 권한 모드: `~/.claude/settings.json`에 `"defaultMode": "bypassPermissions"`가 있으면 에이전트가 허락을 묻지 않아 방에 [허용]/[거절] 카드가 뜨지 않는다. 사용자에게 알리고, 원하면 그 줄을 지워 기본 권한 모드로 둔다(7단계 doctor 가 ⚠️로도 알려 준다).

## 3. 설정 파일 만들기

`~/agenttalk/config.json`이 없을 때만 아래 내용으로 만든다(있으면 그대로 둔다). Orca 없이 쓰는 설정이다.

```json
{
  "port": 4900,
  "orca": {"enabled": false},
  "workspaces_dir": "~/agenttalk-work",
  "fixed_rooms": {
    "_master": {"title": "master", "owner": "master", "worktree": "~/agenttalk-work/master"}
  }
}
```

- `~/agenttalk-work/<방 키>`: 방마다 담당 에이전트가 일하고 결과 파일을 두는 폴더.
- `~/agenttalk-work/master`: master(총괄 비서)가 일하는 폴더.
- 4900 포트를 이미 다른 프로그램이 쓰면(`lsof -iTCP:4900 -sTCP:LISTEN`에 무언가 나오면) `port`를 4910처럼 비어 있는 번호로 바꾼다. 아래 주소의 4900도 같이 바꾼다.

## 4. master 폴더에 규칙 연결

`python3 ~/agenttalk/at.py master-start`(6단계)가 `~/agenttalk-work/master/CLAUDE.md`에 master 규칙 파일(`~/agenttalk/rules/master.md`) 경로와 「매번 Read로 읽기」 안내를 넣고, 권한 창을 방으로 보내는 hook(`.claude/settings.local.json`)을 등록한다. 이 hook 설정에는 미리 허용 목록도 들어간다: 이 설치 `at.py`의 방 글·감시 명령(post·watch·typing·doctor·rooms·request-agent·rule-request, 절대 경로로 부를 때만)과 규칙 파일·방 폴더·작업 폴더 읽기, 담당 에이전트의 그 방 `task-plan.md` 고치기는 묻지 않고 하고, 그 밖의 파일 쓰기와 명령은 브라우저 방에 [허용]/[거절] 카드로 묻는다. 따로 할 일은 없다. 6단계 뒤 `~/agenttalk-work/master/CLAUDE.md`에 `…/rules/master.md` 경로가 적혀 있는지만 확인한다.

## 5. 서버 켜고 브라우저 열기

1. `cd ~/agenttalk && ./start.sh` — 「시작함 … http://localhost:4900」이 나오면 성공.
2. `open http://localhost:4900` — master 방에 환영 글과 「예시 방」이 보인다.

## 6. master(총괄 비서) 켜기

1. `python3 ~/agenttalk/at.py master-start` — 「띄움: tmux 세션 agenttalk-master」가 나오면 성공.
2. master가 규칙을 읽고 감시를 켜기까지 30초~1분 걸린다. 화면 master 방 위에 「master 감시: 켜짐」이 보이면 된다.

## 7. 점검

1. `python3 ~/agenttalk/at.py doctor` — 모든 줄이 ✅이면 끝. ❌ 줄은 바로 아래 「해결」대로 고친 뒤 다시 실행한다(감시는 막 켰다면 1분 뒤 다시).
2. 사용자에게 마지막으로 알린다:
   - 「브라우저에서 http://localhost:4900 을 열면 됩니다. master 방에 하고 싶은 일을 쓰거나, 왼쪽 위 [+ 추가]로 일을 맡기세요.」
   - 「에이전트가 허락을 구하면 방에 [허용]/[거절] 카드가 올라옵니다.」
   - 「컴퓨터를 다시 켠 뒤에는 Claude Code에 `~/agenttalk/INSTALL.md 를 읽고 「다시 켜기」대로 AgentTalk 다시 켜 줘`라고 하면 됩니다.」 (아래 「다시 켜기」 절)

## 다시 켜기

컴퓨터를 다시 켠 뒤 사용자가 다시 켜 달라고 하면 아래만 한다(설치 단계는 다시 하지 않는다).

1. 5-1: `cd ~/agenttalk && ./start.sh`
2. 6-1: `python3 ~/agenttalk/at.py master-start`
3. 7-1: `python3 ~/agenttalk/at.py doctor`
4. 사용자에게 알린다: 「담당 에이전트들은 꺼진 채 남아 있습니다. 각 방 위의 [멈춤 — 다시 띄우기]를 누르면 같은 폴더에서 다시 켜집니다.」

## 참고: 에이전트 창 들여다보기

에이전트는 tmux 안에서 돈다. 직접 보고 싶으면 `tmux -L agenttalk attach -t agenttalk-master`(담당 에이전트는 `agenttalk-<방 키>`), 나올 때는 `Ctrl-b`를 누른 뒤 `d`.
