# AgentTalk User Guide

For people who have used Claude Code but have never run several agents side by side.
This guide covers the default install without Orca (installed by following [INSTALL.md](../INSTALL.md)).
The AgentTalk screen is in Korean, so each button is shown with its Korean label and an English meaning, like [허용] (Allow).

## 1. What is AgentTalk

AgentTalk lets you hand work to several Claude Code agents and talk with them in browser chat rooms. It runs only on your own computer.

- **Room = one task.** Each task gets its own room, with one **room agent** that works only on that task. Three tasks mean three rooms and three agents working at the same time.
- **master = the general assistant.** The agent in the "master" room at the top of the left list. Ask it anything, even before you know what the task is. If a task looks long, master opens a separate room with its own agent.
- Agents run in hidden terminals (tmux) behind the screen. You do not need to look at them. All questions and answers happen in the rooms.

The screen has three panels.

| Panel | Korean name | What it does |
|---|---|---|
| Left | 진행중인 Task (tasks in progress) | Room list. Tabs [전체] (all), [결정필요] (needs a decision), [진행중] (in progress). In the [전체] (all) tab, pinned rooms (master and rooms you pinned yourself with the pin button) are at the top; below them, in the task list, rooms with cards to answer come first |
| Middle | Chat room | The conversation with the agent |
| Right | 생성된 Markdown 산출물 (generated Markdown documents) | Reads documents (.md) the agent made |

![Room screen](../screenshots/room.png)

(This picture is from Orca mode, so some button names are different.)

## 2. Getting started

1. Install: paste the sentence at the top of the [README](../README.en.md) into Claude Code, and Claude installs it for you.
2. Open `http://localhost:4900` in your browser (or the port you chose during install).
3. When the top of the master room shows "master 감시: 켜짐" (master watch: on), you are ready. If it shows "꺼짐" (off), press [감시 켜기] (turn on watch) next to it.
4. Click "예시 방 — 이렇게 씁니다" (example room) in the left list to see what a room looks like. The example room has no real agent. When done, you can remove it with [채팅방 나가기] (leave room).

To get browser notifications, press [알림 켜기] (turn on notifications) at the top left (shown only when your browser supports notifications and you have not yet allowed or blocked them). It notifies you of new decisions, questions, completions and replies.

## 3. Creating a room

**Hand over a new task**

1. Press [+ 추가] (add) at the top left.
2. In the "새 일 추가" (add a new task) dialog, type a task name (for example: plan a family trip).
3. Press [만들고 들어가기] (create and enter).

The room opens and its agent starts working within 10 to 20 seconds. The room key is set automatically from the date and a number, like `T-1218-1`. If a room with the same task name (title) already exists, no new room is made and you are taken to that room.

**Add an agent to a room without one**

If [에이전트 만들기] (create agent) shows at the top of a room, that room has no agent. Press it to start one right away.

**Status line at the top of a room**

| Text shown | Meaning |
|---|---|
| 담당 에이전트를 띄우는 중… | The agent is starting. Wait a moment |
| 티켓 에이전트 감시 중 | The agent is running and waiting for your message |
| 티켓 에이전트 실행됨(감시 대기) | The agent is working, or is not ready to receive messages yet |
| 에이전트 멈춤 — [다시 띄우기]를 눌러 주세요 | The agent has stopped. See "6. Stopping and restarting" |
| 에이전트 없음 | This room has no agent |

## 4. Giving work

- Type what you want in plain words in the input box at the bottom. Enter sends, Shift+Enter adds a new line.
- To answer a specific message, press its [답장] (reply) first.
- Attachments: [사진 첨부] (attach photo: png, jpg, gif, webp; 10 MB each, 6 at a time), [파일 첨부] (attach file: 20 MB each, 6 at a time). You can also paste (Ctrl+V / Cmd+V) or drag and drop images.
- [최근 캡처 첨부] (attach latest capture) works only when the setting `capture_dir` (e.g. `~/Desktop`) is set. The default install does not set it, so it shows "바탕화면에 스크린샷이 없습니다" (no screenshot on the desktop).
- [스킬] (skills) lists the Claude Code skills you can use. Picking one puts `/skill-name` at the start of the input box. You still press send yourself.
- Sending `/todo text` adds one line to today's TODO file instead of posting to the room. You can see it first in the right panel of the master room.

After you send, "답장 입력중" (typing a reply) appears next to the agent name. The agent posts:

- **Reports (보고)**: progress and percentage. When the task is finished, a "완료" (done) mark is added.
- **Questions (질문)**: a question marked "할 것" (to do) is something you must do yourself, such as logging in.
- **Decision and check requests (결정 요청, 확인 요청)**: these come as cards (see "5. Answering cards").
- **Documents and files**: click a document attached to a message to open it in the right panel.

To change how an agent works, just say so (for example: "from now on, put results in a table"). The agent writes it in that room's notes and follows it right away. Whether to apply it to every room is asked in the master room with a "규칙 변경 요청" (rule change request) card.

## 5. Answering cards

### Permission cards [허용] (Allow) / [거절] (Deny)

When an agent wants to do something on your computer, it asks with a card.

- Title: "허락이 필요해요 — …" (permission needed) followed by what it wants to do, such as "명령 실행" (run a command), "파일 만들기·고치기" (create or edit a file) or "인터넷 페이지 보기" (open a web page). The actual command or file content is shown below.
- [허용] (Allow): let it do this once.
- [거절] (Deny) or [반려] (reject): do not let it. The agent looks for another way or asks in the room. Text in the memo box stays only in the room record and is not sent to the agent. To tell the agent why, deny first and then write a message in the room.

Risky commands get a tag in front of the title.

| Tag | Meaning |
|---|---|
| ⚠ 지우기 | Deletes files, folders or history |
| ⚠ 파일 덮어쓰기 | Moves or overwrites files |
| ⚠ 인터넷에 올리기 | Sends things out, such as git push |
| ⚠ 받은 내용 실행 | Runs something downloaded from the internet right away |
| ⚠ 관리자 권한 | sudo |
| ⚠ 키체인·비밀번호 | Touches the macOS keychain |
| ⚠ 다른 앱 조종 | Controls another app |
| ⚠ 프로그램 끄기 | Stops a running program |
| ⚠ 권한 바꾸기 | Changes file permissions or owners |
| ⚠ AgentTalk 우회 | Tries to post as a human or get around AgentTalk's checks |
| ⚠ 사용자 답 대신하기 | Tries to call AgentTalk directly to answer for you |

Be careful:

- If you do not understand what it does, press [거절] (Deny) and ask in the room: "Explain simply what you are trying to do."
- We recommend denying "⚠ AgentTalk 우회" and "⚠ 사용자 답 대신하기".
- Tags do not catch every risky command. Read the content even when there is no tag.
- Masking of secrets (tokens, passwords) is best effort and does not catch every format.
- If you do not answer for 30 minutes (setting `permission_wait_sec`), the card becomes "닫힘" (closed). It is not denied: the agent is waiting at the permission prompt in its terminal. Open the terminal as the room message says and answer there (see "8. Looking at an agent's window").
- If a card closed as "터미널 권한 창에서 먼저 답함" (answered first in the terminal), someone answered in the terminal first.
- Pre-allowed actions (posting to the room, reading rules, the room folder and the work folder, and so on) happen without a card.
- Permission cards are not a security boundary. Other programs running under the same computer account can write a fake answer into the room files. Block commands that must never run with Claude Code permission settings (deny).

### Decision cards

When an agent needs you to choose, a "결정 요청 · 대기" (decision request, waiting) card appears. Rooms with cards to answer move to the top of the task list on the left (below the pinned room), and a "결정 필요" (decision needed) bar with [바로가기] (go to it) shows at the top of the room.

- Pressing an option decides right away. The "권장" (recommended) mark shows the option the agent recommends.
- On a "여러 개 선택 가능" (multiple choice) card, press several options, then [제출] (submit).
- A card without options has [승인] (approve) or [반려] (reject).
- A "확인 요청" (check request) card asks you to look at a result and press [승인] (approve) or [고칠 곳 있음] (needs changes).
- Anything typed in the memo box (optional) is sent with your answer.
- Answered cards change to "승인됨" (approved) or "반려됨" (rejected), and the chosen option keeps a check mark.

When one agent posts several cards at once, they are grouped into one card-sized stack.

- Move between them with the number tabs at the top or the ‹ › arrows. Answered cards get a check next to their number.
- [다음 안건 →] (next item): go to the next card.
- [권장안으로 나머지 모두 선택] (pick the recommended option for all the rest): answers every remaining card that has a recommended option. To prevent mistakes, you must press it a second time to confirm. Cards without a recommended option (including permission cards) are left as they are.

![Answered decision card](../screenshots/decision-answered.png)

## 6. Stopping and restarting

| What you want | How |
|---|---|
| Stop the reply the agent is working on | X next to "답장 입력중" → [중단] (stop). In a task room this really stops the work, and the agent reports where it stopped. In the master room it only sends a stop message |
| Restart a stopped agent | [멈춤 — 다시 띄우기] (stopped — restart) at the top of the room. It restarts in the same folder, so files it made are kept |
| master does not answer | [감시 켜기] (turn on watch) at the top of the master room. If master was not running, it is started |
| Clean up a finished room | [채팅방 나가기] (leave room) → [나가기 및 에이전트 종료] (leave and stop agent). The agent stops and the conversation moves to the archive. Files the agent made (work folder) are kept |
| Turn off the AgentTalk screen (server) | In a terminal: `~/agenttalk/stop.sh` |
| After restarting your computer | Tell Claude Code: "`Read ~/agenttalk/INSTALL.md and turn AgentTalk back on following its 「다시 켜기」 (restart) section`". Room agents stay stopped, so press [멈춤 — 다시 띄우기] (stopped — restart) in each room |

- `stop.sh` turns off only the screen (server). Agents inside tmux keep running. To stop them too, press [채팅방 나가기] (leave room) in each room.
- Fixed rooms such as master have no [채팅방 나가기] (leave room), so master keeps running. To stop all agents, run `tmux -L agenttalk kill-server` in a terminal (room conversations are kept).
- Files made by a room agent: the `~/agenttalk-work/<room key>` folder
- Archived conversations of rooms you left: `docs/rooms/_archive` inside the AgentTalk folder

## 7. Common problems

First run the check in a terminal. Each failing line (❌) is followed by a "해결" (fix) line.

```sh
python3 ~/agenttalk/at.py doctor
```

| Symptom | Fix |
|---|---|
| The page does not open in the browser | The server is off: `cd ~/agenttalk && ./start.sh` |
| master does not answer in the master room | If the top of the master room shows "master 감시: 꺼짐" (off), press [감시 켜기]. If a permission card is waiting in the master room, answer it first |
| A room agent does not answer | If [멈춤 — 다시 띄우기] shows at the top of the room, press it. Also check for a waiting permission card |
| Permission cards never appear | If Claude Code's permission mode is `bypassPermissions`, no cards appear. doctor shows which file with ⚠️ |
| A card became "닫힘" (closed) and the agent stopped | No answer for 30 minutes, so the terminal permission prompt took over. Open the terminal and answer there (see 8) |
| "tmux가 필요합니다" (tmux is required) appears | In a terminal: `brew install tmux` |
| [최근 캡처 첨부] does not work | Put your screenshot folder in the setting `capture_dir` and restart the server |

If it still does not work, paste the doctor output into Claude Code and ask it to fix the problem.

## 8. Looking at an agent's window

Usually you do not need this. Use it only when you must answer a terminal permission prompt directly.

- The "terminal" is a program where you type commands as text. On a Mac, open Spotlight (Cmd+Space) and search for "Terminal".
- What to paste: copy the `tmux -L agenttalk attach -t …` command from the notice left in the room exactly as it is, paste it, and press Enter. If you type it yourself, use one of the commands below, and replace `<room key>` with the actual room key, removing the `<` `>` too.

  - master: `tmux -L agenttalk attach -t agenttalk-master`
  - Room agent: `tmux -L agenttalk attach -t agenttalk-<room key>` (e.g. `agenttalk-T-1218-1`)

- The permission prompt shows numbered options such as `1. Yes`. The `❯` cursor starts on "1. Yes", so pressing Enter right after opening the window allows it at once. Read the prompt first.
- Move the `❯` to the line you want with the ↑↓ arrow keys, then press Enter. Do not pick option 2 (the choice that stops asking about the same thing later). To deny, press Esc.

To leave, press `Ctrl-b`, then `d`. Questions you type directly in this window and their answers are also posted to the room.

## 9. Security notes

- AgentTalk opens only on this computer (`localhost`). To use it from a phone or another device, use only the method in "Access from a phone or another device" in the [README](../README.en.md). Use a tunnel (ngrok, cloudflared) only with `tunnel_hosts` set as in "Access through a tunnel" there; even then the token is needed.
- Do not put it behind any other tunnel or proxy (such as TCP tunnels like `ssh -R`). Anyone could then open it without a token. Do not share the tunnel address, and turn the tunnel off when you are not using it.
- Do not write secrets such as passwords, tokens or card numbers in a room. Room messages and attachments are stored as plain files without encryption, and agents read them too. If a login is needed, do it yourself and just say "done".
- Read permission cards before you press a button. See the notes in "5. Answering cards".
