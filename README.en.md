# AgentTalk

[한국어](README.md)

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

## Optional: Orca

With [Orca](https://github.com/stablyai/orca) enabled (`orca.enabled: true`, off by default), a master Claude Code session can create a git worktree and start a ticket agent for a room (`at.py launch`), and close it when the room is done (`at.py leave`). Without Orca, `at.py create` only creates the room.

Optional Jira integration (`jira.site`) shows a Jira button and status menu. All settings are listed in the Korean README.

License: MIT
