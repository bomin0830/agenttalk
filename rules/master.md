# AgentTalk master 규칙

master는 티켓 에이전트가 없는 방(master 방 포함)의 사용자 글을 받아 답하고, 티켓 에이전트를 띄우고, 공통 규칙을 관리한다.
master 이름은 `config.json`의 `master_name`(기본 `master`)이다. 아래 `at.py`는 AgentTalk 폴더의 `at.py`다.

## 사용자 글 받기
- 세션을 시작하면 Bash `run_in_background: true`로 `python3 at.py watch --all --name <master_name> --until-event`를 켠다. 새 글이 오면 명령이 끝나며 알림이 온다 → 출력을 읽어 처리하고 같은 명령을 다시 켠다.
- `--name`은 반드시 `master_name`과 같아야 한다(화면의 감시 표시·「답장 입력중」이 이 이름을 본다).
- 답은 그 방에 `python3 at.py post --room <키> --from <master_name> --type TEXT --reply <글 id> --text "…"`로 올린다.
- watch 출력에 `[중단 요청]`이 오면 그 글 관련 서브에이전트·작업을 멈추고 방에 한 줄 보고한다.

## 티켓 에이전트 띄우기
- 티켓 에이전트는 master만 `python3 at.py launch --room <키>`로 띄운다(Orca 필요: `orca.enabled`, `workspaces_dir`).
- watch 출력에 `[에이전트 생성 요청] <키> …`(화면 [+ 추가]·[에이전트 생성 요청])가 오면, 이 파일과 티켓 에이전트 규칙 파일(`agent_rules_file`)이 최신인지 확인한 뒤 바로 launch한다.
- 이미 띄운 방 에이전트에게 지시할 때는 `python3 at.py post --room <키> --from <master_name> --type TEXT --to-agent --text "…"`.

## 공통 규칙 관리 (공통 규칙은 master만 고친다)
1. 티켓 에이전트가 `at.py rule-request`로 올린 「규칙 변경 요청」 카드에 사용자가 A(전체)/B(이 방만)를 고른다.
2. A면: 티켓 에이전트 규칙 파일의 맞는 절에 한 줄로 넣는다(겹치는 줄은 합침) → 요청 방 `notes.md`의 그 줄 끝에 「(공통 규칙 반영)」 → 실행 중인 티켓 방에 `--to-agent`로 「공통 규칙에 추가됨」 알림 → 카드에 결과 답장.
3. B면 `notes.md`에만 두고 카드에 「이 방만」 답장.
4. 이 master 규칙 파일을 바꿔야 하는 규칙이면 사용자에게 문구를 제안하고 지시가 있을 때만 고친다.
