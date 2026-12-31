<h1 align="center">AgentTalk</h1>

<p align="center">
  A local multi-agent chat app: hand work to several Claude Code agents and talk with them in browser chat rooms
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
  <img alt="Python 3.9+" src="https://img.shields.io/badge/python-3.9%2B-3776AB.svg?logo=python&logoColor=white">
</p>

<p align="center">
  <a href="README.md">한국어</a> | <b>English</b>
  &nbsp;·&nbsp;
  <a href="https://bomin0830.github.io/agenttalk/"><b>Install page</b></a> (Korean)
  &nbsp;·&nbsp;
  <a href="https://bomin0830.github.io/agenttalk/guide.html"><b>Usage guide</b></a> (Korean) · <a href="docs/USER_GUIDE.en.md">User Guide (English)</a>
</p>

![Room with a decision card and progress reports](screenshots/room.png)

AgentTalk is a local web UI for Claude Code. Run several AI coding agents at once and work with them through agent chat, like a messenger.

**One room per task.** Each task gets its own room and its own agent, and the agents work at the same time. Agents post reports, questions and decision cards in the room; you answer with buttons in the browser. The UI text and the guide are in plain Korean, written for non-developers.

- **master = your coordinator.** Talk through undecided work in the master room at the top; once a task is clear, master opens a room for it.
- **Answer with cards.** Choices come as decision cards; permission requests come as [Allow]/[Deny] cards.
- **No tokens while an agent waits.** An agent blocks until your message arrives, then wakes up.
- **Light install.** Python standard library only; data stays in room folders on your computer.

## 🚀 Install (one line)

**Paste this into the Mac Terminal:**

```sh
curl -fsSL https://raw.githubusercontent.com/bomin0830/agenttalk/main/install.sh | bash
```

It installs Homebrew (if missing; asks for your Mac password), python3 (tmux only if Claude Code is missing or `AGENTTALK_RUNNER=tmux` is set), downloads the latest Release into `~/agenttalk`, creates `config.json` (only if missing), starts the server and runs the check (doctor). You only type your Mac password and install and log in to Claude Code (a paid Claude plan is needed). To install elsewhere, prefix `AGENTTALK_DIR=~/other-folder`. For the tmux mode with a visible terminal window, replace the final `bash` with `AGENTTALK_RUNNER=tmux bash`.

**Paste this into Windows PowerShell (beta):**

```powershell
irm https://raw.githubusercontent.com/bomin0830/agenttalk/main/install.ps1 | iex
```

Without admin rights it installs Python (and Git via winget if missing) for the current user, asks whether to install Claude Code if it is missing (Enter = install), downloads the latest Release (`agenttalk.zip`) into `%LOCALAPPDATA%\AgentTalk`, creates `config.json` (`runner: stream`), adds Start menu shortcuts (start, stop, update) and start-at-login, then starts the server and opens the browser. You only log in to Claude (run `claude` in a new PowerShell window) and press [감시 켜기] (start watch) in the master room. Voice input is Mac only.

> [!WARNING]
> **Windows is beta.** It has not been tested on a real Windows PC yet (only PowerShell syntax checks and the stream runner on a Mac). If it fails, please open an [issue](https://github.com/bomin0830/agenttalk/issues).

**Or paste this sentence into Claude Code:**

```text
Clone it with gh repo clone bomin0830/agenttalk ~/agenttalk, then read ~/agenttalk/INSTALL.md and install AgentTalk by following it step by step
```

(If Homebrew or gh is missing, install them first and finish `gh auth login` with any GitHub account.)

## ⏱ Quick start

1. **Skip permission prompts (recommended, once):** before starting master, paste this line into the Terminal (Windows: PowerShell). It adds `permissions.defaultMode: "bypassPermissions"` and `skipDangerousModePermissionPrompt: true` to the Claude Code settings file (`~/.claude/settings.json`, Windows `%USERPROFILE%\.claude\settings.json`), keeping other settings. Without it, every time master creates and directs other agents, [허용]/[거절] (allow/deny) cards pile up in the rooms and work stops until you answer.

   ```sh
   python3 -c "import json,os;p=os.path.expanduser('~/.claude/settings.json');os.makedirs(os.path.dirname(p),exist_ok=True);s=json.load(open(p,encoding='utf-8-sig')) if os.path.exists(p) else {};s.setdefault('permissions',{})['defaultMode']='bypassPermissions';s['skipDangerousModePermissionPrompt']=True;json.dump(s,open(p,'w',encoding='utf-8'),indent=2);print('saved:',p)"
   ```

   > [!CAUTION]
   > With this setting agents delete files and run commands without asking. Use it only on your own computer and projects. Afterwards `doctor` shows a bypassPermissions ⚠️; that is expected. To undo, remove `"defaultMode": "bypassPermissions"` from that file. Agents already running must be restarted to pick it up.

2. **Start master:** `python3 ~/agenttalk/at.py master-start` in the Terminal (Windows: press [감시 켜기] in the master room).
3. **Open the browser:** http://localhost:4900 (or the port chosen at install). When the master room shows "master 감시: 켜짐" (watch: on), you are ready.
4. **Give the first task:** [+ 추가] (Add) at the top left → a task name → [만들고 들어가기] (Create and enter). The room's agent starts within 10–20 seconds.
5. **Answer cards:** on a decision card press an option ("권장" marks the agent's recommendation); on a permission card read it, then [허용] (Allow) or [거절] (Deny).
6. **If stuck:** `python3 ~/agenttalk/at.py doctor` shows a fix under each ❌ line.

Tips, recipes and troubleshooting are in the **[usage guide](https://bomin0830.github.io/agenttalk/guide.html)** (Korean). Screen-by-screen details in English: [docs/USER_GUIDE.en.md](docs/USER_GUIDE.en.md).

## Three ways to run

You do not have to choose. With `runner: auto` (default) in `config.json`, option 1 is used if Claude Code is installed; otherwise option 2 if tmux is present; if neither, you are told to install Claude Code or use WSL2. Even with Claude Code you can pick option 2 with `"runner": "tmux"`. With Orca on (`orca.enabled: true`), Orca runs the agents.

| Option | OS | Agents | Terminal window | Status |
|---|---|---|---|---|
| 1. Claude Code direct (stream) | Mac · Windows · Linux | Claude Code | None (runs in the background; activity log `state/agents/<session>/activity.log`) | **Default** · tested on Mac · Windows is beta |
| 2. Terminal mode (tmux) — a visible terminal window (`runner: tmux`) | Mac · Linux | Claude Code only for now; other agent CLIs (Codex etc.) planned | Yes (`tmux attach` to watch it live) | Optional |
| 3. Windows + WSL2 | Windows (optional) | Same as 2 | Yes | Manual setup (not installed automatically) |

- In option 1, permission requests come only as [허용]/[거절] cards in the room, and are denied if unanswered for `permission_wait_sec` (default 1800 s). With "Skip permission prompts" above, no cards appear.
- Option 3: `wsl --install` in an admin PowerShell → in the Ubuntu window `sudo apt-get update && sudo apt-get install -y tmux python3 curl` → `curl -fsSL https://raw.githubusercontent.com/bomin0830/agenttalk/main/install.sh | AGENTTALK_RUNNER=tmux bash`. It runs separately from the Windows install, so use only one.

## Contents (reference)

Reference material for setting things up by hand or using advanced features.

- [Install and run (by hand)](#install-and-run-by-hand)
- [Updates and releases](#updates-and-releases)
- [Without Orca (default)](#without-orca-default)
- [Access from a phone or another device](#access-from-a-phone-or-another-device)
- [Agent-side commands](#agent-side-commands)
- [Running master (with Orca)](#running-master-with-orca)
- [Settings (config.json)](#settings-configjson)
- [Security](#-security)
- [License](#license)

| Markdown document opened in the side panel | Decision card after the human picked option A |
|---|---|
| ![Markdown document opened in the side panel](screenshots/doc-viewer.png) | ![Decision card after the human picked option A](screenshots/decision-answered.png) |

## Install and run (by hand)

For a first install, we recommend pasting the Claude Code sentence in [Install](#-install-one-line) into Claude Code (it follows [INSTALL.md](INSTALL.md)). To do it by hand, see below.

| When | Requirements |
|---|---|
| Always | Python 3.9+, zsh (`start.sh` and `stop.sh` are zsh scripts and run with the macOS default shell; without zsh, `python3 ctl.py start`/`stop`/`status` does the same on any OS) |
| Without Orca (default) | Claude Code (plus tmux if you pick the tmux mode) |
| Optional | The [Orca](https://github.com/stablyai/orca) CLI (creates and closes agents automatically) |

```sh
cp config.example.json config.json   # change only what you need (defaults are used without a config file)
./start.sh                           # http://localhost:4900
./stop.sh
```

- To change only the port: `AGENTTALK_PORT=4950 ./start.sh`. To run in the foreground: `python3 server.py`.
- Install check: `python3 at.py doctor` (shows Python, config, tmux, claude, server, master running and master watch as ✅/❌ with a fix for each; ⚠️ if the permission mode is `bypassPermissions`).

> [!NOTE]
> Without Orca, use the config from step 3 of [INSTALL.md](INSTALL.md) instead of `config.example.json`. The example file sets `fixed_rooms._master.worktree` to `.`, so used as is, the master folder becomes this install folder.

## Updates and releases

- The version is in the `VERSION` file (e.g. `0.1.0`). See it with `python3 at.py --version` or on the first line of `python3 at.py doctor`.
- The server checks only the latest GitHub Release, at start and once a day (nothing is sent; offline or no Release is ignored). When a newer version exists, 「업데이트 있음 vX — update.sh 실행」 shows above the room list.
- Update: `~/agenttalk/update.sh` (Windows: Start menu "AgentTalk 업데이트" = `update.ps1`). It downloads the new Release bundle and replaces only the code, keeping `config.json`, room data in `docs/` and `state/`. Edited `rules/*.md` files are kept and the new copy is saved next to them as `.new`. A running server is restarted.
- Release (maintainer): bump `VERSION` and commit → merge to main → on main run `./release.sh <version>` → run the printed `gh release create …` command. The bundles are always named `agenttalk.tar.gz` (Mac, Linux) and `agenttalk.zip` (Windows) (installs are counted by downloads of these two Release assets; the automatic Source code archives are not counted).

## Without Orca (default)

With `orca.enabled: false` (default) and the runner resolved to tmux (you set `"runner": "tmux"`, or Claude Code is missing and tmux is present), agents run in tmux sessions. Requirements: tmux (`brew install tmux`), Claude Code. The default (Claude Code installed) follows the "stream runner" section below.

- **master (the general assistant):** `python3 at.py master-start` → tmux session `agenttalk-master` starts claude in the `fixed_rooms._master.worktree` folder (if not set, `<workspaces_dir>/master`) and writes the path of `rules/master.md` into that folder's `CLAUDE.md` so it is read with Read every time (`@` imports of files outside the folder are not used, because Claude Code does not read them until approved). The [감시 켜기] (turn on watch) button in the master room does the same (if master is running it sends a "turn on watch" line; if not, it starts master).
- **Room agents:** [+ 추가] (add; a title is enough, the key is generated as `T-<MMDD>-<n>`) or the room's [에이전트 만들기] (create agent) button puts rules (`CLAUDE.local.md`) and hooks in `workspaces_dir` (default `~/agenttalk-work`)`/<key>` and starts the tmux session `agenttalk-<key>` right away. If a room with the same title already exists, you are taken to that room.
- **Restart:** When an agent session ends, [멈춤 — 다시 띄우기] (stopped — restart) appears at the top of the room. It restarts the agent in the same folder.
- **Stop and leave:** The X next to "답장 입력중" (typing a reply) → [중단] (stop) sends Ctrl-C to that room's agent session (in the master room it only posts a stop message). [채팅방 나가기] (leave room) closes the session and archives the room (the work folder is kept).
- **Permission prompts:** A PermissionRequest hook (`perm_hook.py`) is registered in the agent folder's `.claude/settings.local.json`. When the agent asks for permission, an [허용]/[거절] (Allow/Deny) card appears in the room and your answer goes back to Claude Code. Details are in the collapsed section below.
- **Trust prompt:** Claude's "Do you trust this folder?" prompt on first open is answered "Yes" automatically only in work folders AgentTalk made (the marker file `.agenttalk-workspace` exists and the path on screen is that folder).
- **Viewing a session:** `tmux -L agenttalk attach -t agenttalk-<key>`, leave with `Ctrl-b d`. Sessions run on a dedicated tmux server (`-L agenttalk`, does not read `~/.tmux.conf`). Change the socket name with config `tmux_socket` (when one computer has more than one install). Questions you type directly in the terminal and their answers are also posted to the room (Stop hook `hook_chatlog.py`, registered automatically).
- **First start:** When there are no rooms, the server creates a welcome message in the master room and an example room (`EXAMPLE-1`).

<details>
<summary><b>stream runner (Claude Code direct, default)</b></summary>

- Each agent has its own Python host process (`stream_agent.py`) holding one `claude -p --input-format stream-json --output-format stream-json`. Agents keep running when the server restarts.
- There is no terminal window. Tool calls, replies and permission requests go to the activity log shown in the room (`state/agents/<session>/activity.log`).
- Permissions do not use the PermissionRequest hook; the host asks with a [허용]/[거절] card in the room. With no answer within `permission_wait_sec`, the request is denied.
- [중단] (stop), [채팅방 나가기] (leave), [멈춤 — 다시 띄우기] (relaunch) and [감시 켜기] (start watch) work as in tmux mode. Other agent CLIs cannot be launched.

</details>

<details>
<summary><b>Permission cards in detail</b></summary>

- The normal terminal permission prompt appears at the same time; it does not wait for the hook (checked with claude 2.1.352). Whichever answers first wins. If you answer first in the terminal (`tmux -L agenttalk attach -t agenttalk-<key>`), the card closes as "answered first in the terminal".
- If the card gets no answer for `permission_wait_sec` (default 1800 s), only the card closes (it is not denied). The terminal prompt stays open and must be answered there.
- If Claude Code's default permission mode is `bypassPermissions`, it never asks, so no cards appear. Keep the default permission mode to use cards (`at.py doctor` warns with ⚠️).
- Pre-allowed (no card): this install's `at.py` room and watch commands (post, watch, typing, doctor, rooms, request-agent, rule-request, `--help`; absolute path only), reading the two rule files, that room's folder and the work folder, and editing that room's `task-plan.md` (room agents only). Other file writes and commands ask via a card.
- `at.py post --from user` and `--from system` work only when a human types them in a real terminal (TTY). When not run from a terminal (agents, scripts), `--file`/`--image` only accept files inside the caller's own room folder and work folder (master: the master folder). Copy other files into the work folder first (no attachment limit in Orca mode).
- If a message arrives while watch is off (for example after Esc on a terminal permission prompt), the server sends one "[AgentTalk 감시 켜기]" line, only when the agent window is idle at the input box. Only one watch per name runs at a time (a second one exits at once with "already on").
- Secret masking (tokens, passwords) on cards is best effort. It does not catch every format.

</details>

> [!NOTE]
> Port/PID clashes: if one computer has more than one AgentTalk install, give each a different port. The PID file is `state/agenttalk-<port>.pid` in the install folder, so `stop.sh` stops only the server its own install started.

## Access from a phone or another device

1. Put the allowed network range in `remote_network` (for example `<your VPN range>`). The default `null` opens only on this computer (loopback).
2. Put the address the device uses (`<your VPN address>`, host name) in `extra_hosts` and restart the server.
3. The first time, open `http://<address>:<port>/?t=<token>`. The token is the value in `state/phone-token`, created when the server first starts. After that a cookie is kept, so `?t=` is not needed.
4. If moving the token is a hassle, use the 6-digit one-time code (10 minutes) from `python3 at.py pair-code` as `?t=<code>`.

### Access through a tunnel (ngrok, cloudflared)

You can also open it through a tunnel address without a VPN. This works only when `tunnel_hosts` is set.

1. Put the ending of the tunnel address in `tunnel_hosts` and restart the server. Example: `"tunnel_hosts": [".ngrok-free.app", ".ngrok-free.dev", ".ngrok.app", ".trycloudflare.com"]`. The ending of an ngrok address depends on your account and plan, so put the ending that matches the address ngrok gives you. With the default `[]`, requests through a tunnel that passes the Host unchanged (the default) get 403, and requests through a tunnel that rewrites the Host to `localhost` get 401 without the token.
2. Open the tunnel to the server's http port: `ngrok http 4900` or `cloudflared tunnel --url http://localhost:4900`. Do not use options that rewrite the Host (`--host-header`, `--http-host-header`); with them, posting and answering cards are blocked with 403.
3. The first time, open `https://<tunnel address>/?t=<token>` or `https://<tunnel address>/?t=<6-digit pair-code>`. A cookie is kept, so `?t=` is not needed after that.

| Tunnel | Status |
|---|---|
| cloudflared quick tunnel (`cloudflared tunnel --url …`) | Verified |
| ngrok (`ngrok http …`) | Not verified (goes through the same checks, but not tested directly) |

- A request that came through a tunnel needs the token (cookie or `?t=`) even though it arrives from this computer. The server recognizes it by the headers the tunnel adds (`X-Forwarded-For`, `Forwarded`, `CF-*`, `ngrok-*`, etc.). Icons and the manifest also need the token.
- Posts and card answers (POST) through a tunnel are accepted only when the `Origin` the browser sends equals the tunnel address. A request without `Origin` is rejected.
- A cookie issued through a tunnel always gets `Secure`, whatever `X-Forwarded-Proto` says. So open the tunnel address over https.

> [!WARNING]
> - Do not share the tunnel address. Treat the token like a password, and turn the tunnel off when you are not using it.
> - Do not open a tunnel without setting `tunnel_hosts`. Never use TCP tunnels that add no headers (`ssh -R`, `ngrok tcp`, etc.), whatever the settings. See [Security](#-security) for why.

## Agent-side commands

```sh
python3 at.py create --title "Fix login copy" --key PROJ-123 --no-agent   # create a room
python3 at.py post --room PROJ-123 --from PROJ-123 --type REPORT --text "Started" --progress 10
python3 at.py post --room PROJ-123 --from PROJ-123 --type DECISION --title "Pick an approach" \
  --option "A|Edit the existing screen|recommended|fewer changes" --option "B|New screen"
python3 at.py watch --room PROJ-123 --until-event   # prints a human message when it arrives, then exits (0 tokens while waiting)
python3 at.py rooms
```

See `python3 at.py -h` and the description at the top of the file for all commands.

## Running master (with Orca)

master is a Claude Code session that answers messages in rooms without a ticket agent and starts ticket agents. Its rules are `rules/master.md`; ticket agent rules are `rules/ticket-agent-rules.md` (change with `master_rules_file` / `agent_rules_file`).

<details>
<summary><b>Steps to run master with Orca</b></summary>

1. Open Claude Code in the `root` folder (a git repo registered in Orca) and have it read `rules/master.md`.
2. Turn on watch: `python3 at.py watch --all --name <master_name> --until-event` (Bash in the background). `--name` must equal `master_name`.
3. When [+ 추가] or [에이전트 생성 요청] (request agent) is used, watch prints `[에이전트 생성 요청] <key> …`. master checks the rule files and runs `python3 at.py launch --room <key>`. launch creates an Orca worktree at `<workspaces_dir>/<key>`, adds `CLAUDE.local.md` (paths to the rule files) and hooks, and starts Claude Code.
4. When a room is finished: `python3 at.py leave --room <key>` (same as [채팅방 나가기]).

In Orca mode, leaving the ticket key empty in [+ 추가] does not create a room; it posts a discussion message in the master room. With Orca off (`orca.enabled: false`), `at.py create` and `launch` start agents with the runner (stream by default, or tmux) (see "Without Orca" above).

Ticket agent folders get the Stop hook (`hook_chatlog.py`) automatically. To also post an Orca master's terminal conversation to the room, add `python3 <this folder>/hook_chatlog.py` as a Claude Code Stop hook in the master folder.

</details>

## Settings (config.json)

Relative paths are based on `root`. Empty means the default.

<details>
<summary><b>Open the full settings table</b></summary>

| Key | Default | Description |
|---|---|---|
| `port` | 4900 | http port. https is port+1 (only when `state/tls/cert.pem` and `key.pem` exist) |
| `root` | `.` | Base folder for document paths (`docs/…`). With Orca it must be a git repo registered in Orca (launch creates worktrees from it) |
| `rooms_dir` | `docs/rooms` | Room data folder (conversation, attachments). Rooms you leave are moved to `_archive` inside it |
| `doc_dirs` | `["docs"]` | Folders the document panel may open |
| `extra_image_dirs` | `[]` | Folders whose absolute-path images inside md files may be shown |
| `master_name` | `master` | Name of the general agent that receives messages in rooms without an agent |
| `fixed_rooms` | `_master` only | Always-present rooms. `title`, `owner` (answering agent), `worktree` (that agent's folder; empty means Orca: `root` / without Orca: `<workspaces_dir>/master`), `own_watch` (true = excluded from `watch --all`) |
| `repos` | `[]` | With Orca: repo list in the [+ 추가] dialog (used when Orca's repo list cannot be read). Without Orca this field is not shown |
| `capture_dir` | none (off) | Folder read by [최근 캡처 첨부] (attach latest capture), e.g. `~/Desktop`. Empty means the button attaches nothing |
| `todo_dir` | `docs/todo` | Sending `/todo text` in the input box adds `- [ ] text (HH:mm)` to a dated `YYYY-MM-DD.md` here (`[key] text` in a ticket room). Today's file is pinned first in the master room's MD viewer |
| `avatar_dir` | none | Folder of room avatar images |
| `chatlog_dirs` | `{}` | Past-conversation md folders per room `{room key: folder}` |
| `events_dir` | none | Folder to also export the old log format to (off if empty) |
| `extra_hosts` | `[]` | IPs and host names used when connecting from a phone or another device |
| `remote_network` | none (local only) | Network range allowed with a token (e.g. `<your VPN range>`). `null` = local only |
| `tunnel_hosts` | `[]` (off) | Tunnel address endings allowed with a token (e.g. `.ngrok-free.app`, `.ngrok-free.dev`, `.trycloudflare.com`). Values with only one label, such as `.app`, are ignored. Addresses with a port are rejected |
| `utc_offset_hours` | 9 | Time zone for displayed times |
| `jira.site` | none | e.g. `https://<site>.atlassian.net`. Empty hides the Jira button. When set, the token in `~/.config/agenttalk/jira.env` is used |
| `jira.transitions` | empty | Target status ids for the status menu. Empty entries are hidden |
| `jira.jql`, `jira.auto_rooms` | my in-progress tickets, false | true = open rooms automatically every 5 minutes through Orca's Jira connection |
| `orca.enabled` | false | Use the Orca CLI to create (`at.py launch`), close (`leave`) and interrupt agents, and list repos |
| `orca.base_branch`, `agent_prompt_prefix`, `agent_plugins` | `main`, none, none | Base branch for agent worktrees, prefix for the first prompt, Claude Code plugins to enable |
| `workspaces_dir` | Orca: none / without Orca: `~/agenttalk-work` | Ticket agent work folders (`<folder>/<key>`). With Orca it must match where Orca actually creates worktrees |
| `runner` | `auto` | How agents run: `auto` (stream if Claude Code is installed, else tmux if present) / `tmux` / `stream`. Not used with Orca |
| `tmux_socket` | `agenttalk` | (tmux) Name of AgentTalk's own tmux server (`tmux -L <name>`). Use different names for multiple installs |
| `permission_wait_sec` | 1800 | Seconds to wait for a permission card answer. tmux: after that only the card closes and the terminal prompt takes over / stream: denied |
| `agent_rules_file`, `master_rules_file` | `rules/ticket-agent-rules.md`, `rules/master.md` in this folder | Rule files agents read every time |
| `orca_profile_db`, `hook_skip_prefixes` | Orca default location, `[]` | Used by the hook to skip automated prompts |

</details>

> [!NOTE]
> Keep the Jira token in `~/.config/agenttalk/jira.env` (mode 600), not in the config file: `JIRA_EMAIL=…`, `JIRA_API_TOKEN=…`.

## 🔒 Security

> [!WARNING]
> - **Permission cards are not a security boundary.** Other agents or programs running as the same user can forge an answer in the room files. The hook only accepts A (Allow) or B (Deny) chosen by the user (role=user), but commands that must be blocked should be blocked with Claude Code permission rules (deny).
> - **Use tunnels and proxies only as described in "Access through a tunnel (ngrok, cloudflared)" above.** The server recognizes tunnel requests by the headers the tunnel adds and asks for the token. Tunnels that add no headers (`ssh -R`, `ngrok tcp`, etc.) or settings that strip those headers cannot be recognized, so requests look like they come from this computer and open without a token. Do not use them.
> - **Room messages and attachments are stored as plain files in the room folder, without encryption. Do not write password or token values in a room.** Secret masking on cards is also best effort and does not catch every format.

<details>
<summary><b>Allowed access and how data is stored</b></summary>

- Binds to 0.0.0.0, but only loopback is allowed directly; the `remote_network` range and requests through a tunnel need the token cookie; everything else gets 403.
- Tokens, certificates and session state live in `state/` and are not committed (`.gitignore`).
- Room data (`docs/`) is not committed either, except the user guide files.

</details>

## License

[MIT](LICENSE)
