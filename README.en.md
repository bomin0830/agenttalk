# AgentTalk

[한국어](README.md)

> **Paste this sentence into Claude Code:**
> `Clone it with gh repo clone bomin0830/agenttalk ~/agenttalk, then read ~/agenttalk/INSTALL.md and install AgentTalk by following it step by step`
>
> If Homebrew or gh is missing, install them first and finish `gh auth login` (with a GitHub account that has access to this private repo) before pasting. Repo: https://github.com/bomin0830/agenttalk

A local web tool where AI coding agents (Claude Code) and a human talk through per-ticket chat rooms.
Agents post reports, questions and decision cards with the `at.py` command; the human answers in the browser.
The server uses only the Python standard library, and room data is stored as jsonl files in each room folder.
The UI text is in Korean.

![Room with a decision card and progress reports](screenshots/room.png)

## What is different

- **One ticket = one room.** Each room has its own conversation, attachments and Markdown documents.
- **Decision cards.** An agent posts options (`A|label|recommended|reason`); the human picks one in the browser and the choice goes back to the agent.
- **No tokens while an agent waits.** `at.py watch --until-event` blocks until a human message arrives, then prints it and exits, so a waiting agent does not spend model tokens.
- **Python standard library only.** No pip install. The browser UI bundles `marked` and `DOMPurify` under `vendor/`.
- **Markdown viewer.** Documents attached to a post open in a side panel.

![Markdown document opened in the side panel](screenshots/doc-viewer.png)

![Decision card after the human picked option A](screenshots/decision-answered.png)

## Quick start

Requirements: Python 3.9+, zsh (`start.sh` and `stop.sh` are zsh scripts; on Linux install zsh or run `python3 server.py`).

```sh
cp config.example.json config.json   # optional; defaults are used without it
./start.sh                           # http://localhost:4900
./stop.sh
```

To change only the port: `AGENTTALK_PORT=4950 ./start.sh`.

Agent-side commands:

```sh
python3 at.py create --title "Fix login copy" --key PROJ-123 --no-agent
python3 at.py post --room PROJ-123 --from PROJ-123 --type REPORT --text "Started" --progress 10
python3 at.py post --room PROJ-123 --from PROJ-123 --type DECISION --title "Pick an approach" \
  --option "A|Edit the existing screen|recommended|fewer changes" --option "B|New screen"
python3 at.py watch --room PROJ-123 --until-event
python3 at.py rooms
```

See `python3 at.py -h` for all commands.

Access from a phone or another device is limited to an allowed network range (`remote_network`) plus a token. Do not put the server behind a proxy or tunnel; see the Korean README for details.

## Without Orca (tmux, default)

With `orca.enabled: false` (default), agents run in tmux sessions (`brew install tmux`). `python3 at.py master-start` starts the master session; the room buttons [+ 추가] and [에이전트 만들기] start a room agent right away in `~/agenttalk-work/<key>`. A PermissionRequest hook (`perm_hook.py`) is registered in each agent folder, so permission prompts show up in the room as Allow/Deny cards. The normal terminal prompt appears at the same time (whichever answers first wins); after `permission_wait_sec` (default 1800) without an answer only the card closes. If Claude Code's default permission mode is `bypassPermissions`, no prompts (and no cards) appear. Agents' sessions run on a dedicated tmux server (`tmux -L agenttalk attach -t agenttalk-<key>`; set `tmux_socket` to change it). Pre-allowed without a card: this install's `at.py` room commands (post/watch/typing/doctor/rooms/…, absolute path only), reading the two rule files, the room folder and the work folder, and editing that room's own `task-plan.md` (room agents only); other file writes and commands ask via a card. `at.py post --from user|system` works only from a real terminal (TTY); when not run from a terminal, `--file`/`--image` only accept files inside the caller's own room folder and work folder (master: the master folder). Secret masking on cards is best effort. Permission cards are not a security boundary: other programs running as the same user can forge an answer in the room files. `python3 at.py doctor` checks the install.

## Optional: Orca

With [Orca](https://github.com/stablyai/orca) enabled (`orca.enabled: true`, off by default), a master Claude Code session can create a git worktree and start a ticket agent for a room (`at.py launch`), and close it when the room is done (`at.py leave`). Without Orca, `at.py create` starts the agent with tmux.

Optional Jira integration (`jira.site`) shows a Jira button and status menu. All settings are listed in the Korean README.

License: MIT
