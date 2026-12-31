#!/usr/bin/env python3
"""AgentTalk 명령 (에이전트·자동화·서버 공용). LLM 없음.

  at.py post  --room PROJ-123 --from <워크스페이스> --type REPORT|QUESTION|DECISION|TEXT --text "…"
              [--stage 구현] [--progress 40] [--done] [--doc docs/…md]… [--image /abs.png]… [--file /abs/any.pdf]… [--reply <메시지 id>]
              [--title "결정 제목"] [--option "A|라벨|권장|이유"]… [--badge todo|check] [--multi] [--to-agent]
              --to-agent: (master 가 티켓 방에) 그 방 티켓 에이전트 watch 로 전달되는 지시 글
  at.py watch --room PROJ-123 [--name agent]     # Monitor 용: 사용자 글·결정 처리만 한 줄씩 낸다(대기 중 토큰 0)
  at.py watch --all --name master [--until-event]   # 티켓 에이전트 없는 모든 방(own_watch 고정 방 제외) 사용자 글을 한 번에
  at.py create --title "…" [--key PROJ-1] [--repo my-repo]… [--no-agent]
  at.py launch --room PROJ-1  (또는 at.py launch PROJ-1)  # master 전용: 방에 티켓 에이전트 띄우기(최신 규칙 확인 후)
  at.py request-agent --room PROJ-1 [--source "…"]  # 에이전트 생성 요청 한 줄(결정 카드 없음)을 _master 방에 올림(화면 [+ 추가]·Jira 자동 개설이 씀)
  at.py rule-request --room PROJ-1 --text "<규칙>"   # 방 메모(notes.md)에 적고 _master 방에 규칙 변경 요청 카드
  at.py leave --room PROJ-1                        # 터미널 종료·에이전트 워크트리 삭제·방 보관
  at.py typing --room PROJ-1 --reply <글 id> [--name 이름] [--off]   # 「답장 입력중」 표시 켜기/끄기(watch·post 가 자동으로 함)
  at.py merge --into T-1204 [--title "…"] T-1204-1 T-1204-2   # 갈라진 같은 작업 방 합치기(옛 키는 별칭)
  at.py pin --room WPN-x --msg <메시지 id> [--from 이름]   # 그 글을 방 공지로 고정(방마다 1개, 있던 공지는 바뀜)
  at.py unpin --room WPN-x                        # 방 공지 해제
  at.py work start --room PROJ-1 --from master --title "…" [--reply <글 id>]   # 백그라운드 일(서브에이전트 등)을 화면 「진행」 목록에 올림 → 작업 id 출력
  at.py work progress --id <작업 id> --pct 40      # 진행률(0~100) 표시
  at.py work done --id <작업 id>                   # 목록에서 뺌(안 해도 24시간 지나면 빠짐)
  at.py now --room PROJ-1 --from <이름> --text "<지금 하는 일, 40자까지>" [--pct N]   # 방 머리 진행 칩 카드 「○○ 중 · n%」(docs/rooms/<키>/now.json)
  at.py now --room PROJ-1 --clear                  # 끝나면 지움(안 지워도 6시간 지나거나 같은 이름 완료 보고가 오면 안 보임)
  at.py rooms                                     # 방 목록(요약)
  at.py master-rewatch [--dry-run]                # master 터미널에 「감시 다시 켜라」(화면 [감시 켜기]가 씀, 1분 연타 방지)
  at.py master-start                              # Orca 없이: master(총괄 비서)를 tmux 로 띄움
  at.py doctor                                    # 설치 점검(✅/❌와 해결 방법). 맨 위에 설치 버전
  at.py --version                                 # 설치 버전(VERSION 파일)
"""
import argparse, json, os, re, shlex, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config, filelock, runner, store, tmux_agent

try:  # 설치 버전(release.sh 로 만든 묶음·update.sh 가 바꿈)
    VERSION = open(os.path.join(HERE, "VERSION"), encoding="utf-8").read().strip() or "0.0.0"
except OSError:
    VERSION = "0.0.0"

WORKSPACES = config.WORKSPACES  # 티켓 에이전트 작업 폴더(<workspaces_dir>/<키>). Orca 없이 쓰면 기본 ~/agenttalk-work
RULES = config.path("agent_rules_file") or os.path.join(HERE, "rules", "ticket-agent-rules.md")  # 비우면 이 폴더 rules/
MASTER_MD = config.path("master_rules_file") or os.path.join(HERE, "rules", "master.md")
HOOK = HERE + "/hook_chatlog.py"
PERM_HOOK = HERE + "/perm_hook.py"
AT_PY = config.fwd(os.path.join(HERE, "at.py"))  # 에이전트에게 주는 명령 속 경로(Windows 는 / 로: Git Bash 가 \ 를 지우지 않게)
IMG_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp")
MAX_FILE = 20 * 1024 * 1024


def orca(*args, timeout=120):
    if not config.ORCA_ON:
        raise RuntimeError("Orca 꺼짐(config.json orca.enabled)")
    try:
        p = subprocess.run([config.ORCA_BIN, *args, "--json"], capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise RuntimeError(f"orca 실행 파일 없음: {config.ORCA_BIN}(config.json orca.bin)")
    try:
        j = json.loads(p.stdout or "{}")
    except ValueError:
        j = {}
    if p.returncode != 0 or j.get("ok") is False:
        raise RuntimeError(f"orca {' '.join(args[:2])} 실패: {(p.stderr or p.stdout).strip()[:300]}")
    return j


# ---- post --------------------------------------------------------------------
def from_terminal():
    """사람이 터미널에서 직접 친 명령인지(표준 입력이 TTY). Claude Code 의 Bash 도구에는 TTY 가 없다.
    CLAUDECODE= 처럼 환경변수를 비워도 이 판정은 바뀌지 않는다."""
    try:
        return sys.stdin.isatty()
    except (AttributeError, ValueError):
        return False


PTY_WRAPPERS = {"script", "unbuffer", "expect"}


def pty_wrapped(depth=4):
    """윗 프로세스(부모부터 depth 대)에 대리 터미널 프로그램(script·unbuffer·expect)이 있나. 에이전트가 TTY 를 흉내 내는 우회 막기."""
    pid = os.getppid()
    for _ in range(depth):
        if pid <= 1:
            return False
        try:
            out = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)], capture_output=True, text=True, timeout=3).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return False
        if not out:
            return False
        ppid, comm = out.split(None, 1)
        if os.path.basename(comm.strip()).lower() in PTY_WRAPPERS:
            return True
        pid = int(ppid)
    return False


def broad(d):
    """홈 폴더나 그 위(/, /Users …) 처럼 너무 넓은 폴더인지."""
    r, h = os.path.realpath(d), os.path.realpath(os.path.expanduser("~"))
    return r == h or r == os.sep or h.startswith(r.rstrip(os.sep) + os.sep)


def own_folders():
    """부른 에이전트 자신의 방(지금 폴더로 정함)의 방 폴더와 작업 폴더. 모르면 []."""
    from hook_chatlog import room_of
    own = room_of(os.getcwd())
    if not own:
        return []
    wt = store.FIXED_WT.get(own) if own in store.FIXED else ((store.room_info(own) or {}).get("agent") or {}).get("worktree") or (
        os.path.join(WORKSPACES, own) if WORKSPACES else None)
    return [os.path.realpath(d) for d in (store.room_dir(own), wt) if d and os.path.isdir(d) and not broad(d)]


def inside(path, roots):
    rp = os.path.realpath(path)
    return any(rp == r or rp.startswith(r.rstrip(os.sep) + os.sep) for r in roots)


def cmd_post(a):
    key = store.resolve(a.room)  # 합친 방의 옛 키도 새 방으로
    if not os.path.isdir(store.room_dir(key)):
        if key in store.FIXED:
            store.ensure_room(key, store.FIXED[key])
        else:
            sys.exit(f"방 없음: {key}")
    if a.sender in ("user", "system") and pty_wrapped():
        sys.exit(f"--from {a.sender} 는 script·unbuffer·expect 같은 대리 터미널로는 쓸 수 없습니다. 사람이 터미널에서 직접 쳐 주세요.")
    if not from_terminal():  # 사람이 터미널에서 친 게 아니면(에이전트·스크립트): 사용자·시스템 이름 금지, 자기 폴더 밖 파일 금지
        if a.sender in ("user", "system"):
            sys.exit(f"--from {a.sender} 는 사람이 터미널에서 직접 칠 때만 됩니다. 자기 이름(방 키 또는 {store.MASTER})으로 쓰세요.")
        roots = own_folders()
        for src in [] if config.ORCA_ON else (a.image or []) + (a.file or []):  # Orca 는 다른 레포 워크스페이스도 보고하므로 그대로
            if not inside(src, roots):
                where = roots[-1] if roots else "자기 작업 폴더"  # [방 폴더, 작업 폴더] — 복사할 곳은 작업 폴더
                sys.exit(f"붙일 수 없는 위치입니다: {src} — 이 방 폴더·작업 폴더 안의 파일만 붙일 수 있습니다. 작업 폴더({where})로 복사한 뒤 그 사본을 붙여 주세요.")
    m = {"from": a.sender, "role": "user" if a.sender == "user" else "agent", "type": a.type, "text": a.text or ""}
    for k in ("stage", "title", "badge"):
        if getattr(a, k):
            m[k] = getattr(a, k)
    if a.progress is not None:
        m["progress"] = max(0, min(100, a.progress))
    if a.done:
        m["done"] = True
    if not key.startswith("_") and a.sender not in (key, "user", store.MASTER, "system"):
        a.to_agent = True  # 티켓 방 1:1(12-10): 다른 워크스페이스 글은 방 에이전트에게만
    if a.to_agent:
        if key.startswith("_"):
            sys.exit("--to-agent 는 티켓 방에만")
        m["toAgent"] = True
    if a.reply:
        if a.reply not in {x["id"] for x in store.messages(key)}:
            sys.exit("bad_reply: 이 방에 없는 글 id: " + a.reply)
        m["replyTo"] = a.reply
    docs = []
    for d in a.doc or []:
        d = d[len(store.ROOT) + 1:] if d.startswith(store.ROOT + os.sep) else d
        docs.append(d)
    if docs:
        m["docs"] = docs
    if a.option:
        opts = []
        for o in a.option:
            p = (o.split("|") + ["", "", "", ""])[:4]
            opts.append({"key": p[0].strip(), "label": p[1].strip() or p[0].strip(), "recommended": p[2].strip() in ("권장", "추천", "1", "true"), "why": p[3].strip()})
        m["options"] = opts
    if a.multi:  # 선택지를 여러 개 함께 고를 수 있는 결정
        if a.type != "DECISION" or not a.option:
            sys.exit("--multi 는 --type DECISION 과 --option 이 있을 때만")
        m["multi"] = True
    if a.type == "DECISION" and a.badge == "check" and not a.option:
        m["options"] = [{"key": "OK", "label": "확인함 · 문제없음", "recommended": True}]
    if a.image:
        m["images"] = []
        att = os.path.join(store.room_dir(key), "att")
        os.makedirs(att, exist_ok=True)
        for i, src in enumerate(a.image):
            if not src.lower().endswith(IMG_EXT) or not os.path.isfile(src):
                sys.exit(f"사진 아님/없음: {src}")
            name = time.strftime("%Y%m%d-%H%M%S") + f"-{i}" + os.path.splitext(src)[1].lower()
            shutil.copyfile(src, os.path.join(att, name))
            m["images"].append("att/" + name)
    if a.file:
        for src in a.file:
            if not os.path.isfile(src):
                sys.exit(f"파일 없음: {src}")
            if os.path.getsize(src) > MAX_FILE:
                sys.exit(f"20MB 넘음: {src}")
        m["files"] = [store.save_file(key, open(src, "rb").read(), os.path.basename(src), i) for i, src in enumerate(a.file)]
    if len(json.dumps(m, ensure_ascii=False)) > 4000:
        # 긴 본문은 md 로 빼고 링크
        p = os.path.join(store.room_dir(key), time.strftime("note-%m%d-%H%M%S.md"))
        with open(p, "w", encoding="utf-8") as f:
            f.write(m["text"])
        rel = os.path.relpath(p, store.ROOT)
        m["text"] = m["text"][:600] + " … (전문: 문서)"
        m.setdefault("docs", []).insert(0, rel)
    saved = store.post(key, m)
    if m["role"] == "agent":  # 답이 올라오면 입력중 해제: --reply 가 입력중 글이면 그 글만, 아니면 방 전체
        try:
            store.clear_typing(key, a.reply if a.reply in {x["id"] for x in store.typing(key)} else None)
        except OSError:
            pass
    store.bridge_out(key, saved)
    print(saved["id"])


def cmd_typing(a):
    """입력중 표시를 손으로 켜고(--reply 글 id) 끈다(--off, --reply 없으면 방 전체)."""
    if a.off:
        store.clear_typing(a.room, a.reply)
    else:
        if not a.reply:
            sys.exit("--reply <사용자 글 id> 필요")
        store.set_typing(a.room, [a.reply], a.name)


# ---- watch -------------------------------------------------------------------
def line_for(key, m, by):
    if m.get("agentRequest"):  # _master 방 에이전트 생성 요청(결정 카드 없음, 12-07)
        k = m["agentRequest"]
        return (f"[에이전트 생성 요청] {k} {m.get('reqTitle', '')} · 레포: {m.get('reqRepos') or '-'} · 출처: {m.get('reqSource', '-')}"
                f" · 할 일({store.MASTER}): 최신 규칙 확인 뒤 python3 {AT_PY} launch --room {k}")
    if m["type"] == "RESOLVE":
        d = by.get(m.get("ref"), {})
        res = {"APPROVED": "승인", "REJECTED": "반려", "DISMISSED": "삭제", "CLOSED": "닫힘"}.get(m.get("result"), m.get("result"))
        s = f"[AgentTalk {key}] 결정 처리 {m['id']}: 「{d.get('title') or store.snippet(d, 60)}」 → {res}"
        chs = m.get("choices") or ([m["choice"]] if m.get("choice") else [])
        if chs:
            lab = {o.get("key"): o.get("label", "") for o in d.get("options") or []}
            s += " · 선택 " + ", ".join(f"{c} {lab.get(c, '')}".strip() for c in chs)
        if m.get("note"):
            s += f" · 메모: {m['note']}"
        if d.get("launchKey") and m.get("result") == "APPROVED" and m.get("choice") in ("A", None):
            s += f" · 할 일({store.MASTER}): 최신 규칙 확인 뒤 python3 {AT_PY} launch --room {d['launchKey']}"
        if d.get("ruleRoom") and m.get("choice") == "A":
            s += f" · 할 일({store.MASTER}): {RULES} 에 반영 후 {d['ruleRoom']} 방에 알림"
        return s
    if m.get("toAgent"):
        lab = "지시" if m.get("from") == store.MASTER else f"보고({m.get('type')})"
        opts = " 선택지: " + "; ".join(o.get('label') or o.get('key', '') for o in m["options"]) if m.get("options") else ""
        return re.sub(r"[\r\n]+", " ⏎ ", f"[AgentTalk {key}] {m.get('from')} {lab} {m['id']}: {(m.get('title') or '') + ' ' if m.get('title') else ''}{m.get('text', '')}{opts}")
    if m.get("kind") == "stop":
        return f"[중단 요청] {key} {m.get('stopRef', '')} — 사용자가 이 글의 답변 작업을 중단함. 그 글 관련 작업(서브에이전트 포함)을 즉시 멈추고 방에 멈춘 지점 한 줄 보고"
    s = f"[AgentTalk {key}] 사용자 글 {m['id']}: {m.get('text', '')}"
    if m.get("replyTo") and m["replyTo"] in by:
        s += f" (인용 {m['replyTo']}: 「{store.snippet(by[m['replyTo']], 60)}」)"
    if m.get("images"):
        s += " (사진: " + ", ".join(os.path.join(store.room_dir(key), p) for p in m["images"]) + ")"
    if m.get("files"):
        s += " (파일: " + ", ".join(os.path.join(store.room_dir(key), f["path"]) for f in m["files"]) + ")"
    return re.sub(r"[\r\n]+", " ⏎ ", s)


def user_lines(ms, cur):
    """cur 뒤의 사용자 글·생성 요청. 권한 카드(permReq) 답은 hook 이 직접 받으므로 뺀다."""
    perm = {m["id"] for m in ms if m.get("permReq")}
    return [m for m in ms if m["id"] > cur and (m.get("role") == "user" or m.get("agentRequest"))
            and not (m["type"] == "RESOLVE" and m.get("ref") in perm)]


def has_agent(key, within=30):
    """그 방을 티켓 에이전트가 받고 있나(감시 심장박동 또는 running)."""
    if key.startswith("_"):
        return False
    try:
        if time.time() - int(open(os.path.join(store.room_dir(key), ".watch-agent")).read().strip()) < within:
            return True
    except (OSError, ValueError):
        pass
    return ((store.room_info(key) or {}).get("agent") or {}).get("state") == "running"


WATCH_LOCKS = []  # 감시가 끝날 때까지 잡고 있는 잠금 파일(프로세스가 끝나면 풀림)


def watch_lock(path):
    """같은 감시가 이미 켜져 있으면 False(같은 글이 두 번 전달되지 않게). 켜져 있지 않으면 잠그고 True."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    f = open(path, "a")
    try:
        filelock.lock(f, block=False)
    except OSError:
        f.close()
        return False
    WATCH_LOCKS.append(f)
    return True


ALREADY = "이미 켜져 있음: 같은 감시가 이미 돌고 있습니다. 다시 켜지 마세요 — 그 감시가 새 글을 전달합니다."


def ppid_of(pid):
    try:
        return int(subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True, timeout=3).stdout.strip() or 0)
    except (OSError, ValueError, subprocess.SubprocessError):
        return -1


class Orphan:
    """감시를 띄운 쪽(claude)이 죽었는지. 감시는 보통 claude → 셸 → python 으로 뜨므로 부모(셸)와 그 부모(claude)를 본다.
    시작 때와 달라지면(1 등에 입양) 고아 감시 — 글을 받아 가도 전할 곳이 없어 유실되므로 끝낸다(잠금은 프로세스가 끝나며 풀림)."""

    def __init__(self, every=5):
        self.p = os.getppid()
        self.gp = ppid_of(self.p)
        self.every, self.n = every, 0

    def check(self):
        self.n += 1
        if os.getppid() != self.p:
            return True
        if self.n % self.every or self.gp <= 1:
            return False
        gp = ppid_of(self.p)
        return gp != -1 and gp != self.gp


def cmd_watch_all(a):
    """티켓 에이전트가 없는 모든 방(own_watch 고정 방 제외)의 사용자 글을 한 감시로 받는다(master 용)."""
    if not a.once and not watch_lock(os.path.join(store.ROOMS, f".watch-{a.name}-all.lock")):
        print(ALREADY, flush=True)
        return
    cname = f".cursor-{a.name}-all"  # 방 하나 감시(--room _master --name master)와 커서가 안 겹치게
    first = True
    orphan = Orphan()
    while True:
        if orphan.check():
            print("감시를 띄운 에이전트가 끝나 감시도 끝냅니다.", flush=True)
            return
        open(os.path.join(store.ROOMS, f".watch-{a.name}-all"), "w").write(str(int(time.time())))
        got = False
        try:
            rooms = store.list_rooms()
        except OSError:  # 방 목록을 읽는 도중 방이 보관(이동)되면 이번 차례는 건너뛴다
            time.sleep(2)
            continue
        for r in rooms:
            key = r["key"]
            if key in store.OWN_WATCH:
                continue
            try:  # 방이 보관(_archive 로 이동)돼 폴더가 사라지면 그 방만 건너뛴다
                d = store.room_dir(key)
                cur_p = os.path.join(d, cname)
                ms = store.messages(key)
                try:
                    cur = open(cur_p).read().strip()
                except OSError:
                    cur = (ms[-1]["id"] if ms else "") if first else ""  # 감시 시작 뒤 생긴 방은 처음부터
                    open(cur_p, "w").write(cur)
                new = user_lines(ms, cur)
                if not new:
                    continue
                last = new[-1]["id"]
                if not has_agent(key):  # 티켓 에이전트가 있는 방은 그쪽이 받는다(커서만 넘김)
                    by = {m["id"]: m for m in ms}
                    for m in new:
                        print(line_for(key, m, by), flush=True)
                    got = True
                    try:
                        store.set_typing(key, [m["id"] for m in new if m.get("role") == "user" and m["type"] != "RESOLVE" and m.get("kind") != "stop"], a.name)
                    except OSError:
                        pass
                open(cur_p, "w").write(last)
            except OSError:
                continue
        first = False
        if a.once or (a.until_event and got):
            return
        time.sleep(2)


def cmd_watch(a):
    if a.all:
        return cmd_watch_all(a)
    if not a.room:
        sys.exit("--room 또는 --all 필요")
    key = store.resolve(a.room)  # 옛 키로 감시해도 새 방을 본다. 커서는 옛 키별로 따로 둬 티켓 에이전트와 안 겹치게
    name = a.name if key == a.room else f"{a.name}@{a.room}"
    d = store.room_dir(key)
    cur_p = os.path.join(d, f".cursor-{name}")
    hb = os.path.join(d, f".watch-{name}")
    if not a.once and os.path.isdir(d) and not watch_lock(hb + ".lock"):
        print(ALREADY, flush=True)
        return
    try:
        cur = open(cur_p).read().strip()
    except OSError:
        cur = ""
        try:  # 방 폴더가 없으면(보관됨) 커서는 메모리에만 둔다
            ms = store.messages(key)
            cur = ms[-1]["id"] if ms else ""
            open(cur_p, "w").write(cur)
        except OSError:
            pass
    dl_p = os.path.join(d, f".delivered-{name}")  # --to-agent 글: 커서와 상관없이 한 번씩 전달
    orphan = Orphan()
    while True:
        if orphan.check():
            print("감시를 띄운 에이전트가 끝나 감시도 끝냅니다.", flush=True)
            return
        new = notes = []
        try:  # 방이 보관(_archive 로 이동)돼 폴더가 사라지면 이번 차례는 건너뛰고 계속 감시
            open(hb, "w").write(str(int(time.time())))
            ms = store.messages(key)
            new = user_lines(ms, cur)
            done_ids = set(open(dl_p).read().split()) if os.path.exists(dl_p) else set()
            notes = [m for m in ms if m.get("toAgent") and m["id"] not in done_ids] if not key.startswith("_") else []
            if notes:
                by = {m["id"]: m for m in ms}
                for m in notes:
                    print(line_for(key, m, by), flush=True)
                with open(dl_p, "a") as f:
                    f.write("".join(m["id"] + "\n" for m in notes))
            if new:
                by = {m["id"]: m for m in ms}
                for m in new:
                    print(line_for(key, m, by), flush=True)
                try:  # 사용자 글(결정 처리 제외)마다 「답장 입력중」 표시. 출력 형식은 그대로
                    store.set_typing(key, [m["id"] for m in new if m.get("role") == "user" and m["type"] != "RESOLVE" and m.get("kind") != "stop"], key if a.name == "agent" else a.name)
                except OSError:
                    pass
                cur = new[-1]["id"]
                open(cur_p, "w").write(cur)
        except OSError:
            pass
        if a.once or (a.until_event and (new or notes)):
            return
        time.sleep(2)


# ---- create / launch / leave -------------------------------------------------
def next_t_key():
    day = time.strftime("%m%d")
    taken = set(os.listdir(store.ROOMS)) if os.path.isdir(store.ROOMS) else set()
    taken |= {n.rsplit("-", 2)[0] for n in os.listdir(os.path.join(store.ROOMS, "_archive"))} if os.path.isdir(os.path.join(store.ROOMS, "_archive")) else set()
    taken |= set(store.aliases())
    n = 1
    while f"T-{day}-{n}" in taken:
        n += 1
    return f"T-{day}-{n}"


STEPS_ORCA = "\n".join(f"- [ ] {x}" for x in ("기획", "구현", "테스트", "리뷰", "개발 배포", "운영 배포"))
STEPS_SIMPLE = "\n".join(f"- [ ] {x}" for x in ("할 일 정리", "진행", "확인", "끝"))  # Orca 없이(개발 아닌 일에도 맞게)
TASK_PLAN = """# [{key}] {title}

- 방: {key} · 만든 때: {at} KST · 출처: {source}
- Jira: {jira}
- 다룰 레포(기본 워크스페이스): {repos}

## 목표
(티켓 에이전트가 채움)

## 단계
{steps}

## 결정 기록
"""


def find_room_by_title(title):
    """같은 작업(레포 꼬리 뗀 제목이 같은) 방이 이미 있으면 그 키."""
    bt = store.base_title(title)
    for r in store.list_rooms():
        if not r["fixed"] and store.base_title(r["title"]) == bt:
            return r["key"]
    return None


def create_room(title, key=None, repos=None, source="manual", agent=True):
    """agent: True=바로 launch(master 가 at.py create 할 때), "request"=_master 방에 생성 요청 한 줄, False=없음."""
    if key:
        key = store.resolve(key)
    else:  # 티켓 1개 = 방 1개: 레포별로 새 방을 만들지 않는다
        key = find_room_by_title(title)
        if key:
            return key, False
        key = next_t_key()
    if not store.KEY_RE.match(key) or key.startswith("_"):
        raise ValueError("키 형식이 아님")
    d = store.room_dir(key)
    if os.path.isdir(d):
        return key, False
    info = store.ensure_room(key, title, source=source, repos=repos or [], jira=key if not key.startswith("T-") else None)
    with open(os.path.join(d, "task-plan.md"), "w", encoding="utf-8") as f:
        f.write(TASK_PLAN.format(key=key, title=title, at=store.now().strftime("%m-%d %H:%M"), source=source,
                                 jira=f"{config.JIRA_SITE}/browse/{key}" if info.get("jira") and config.JIRA_SITE else (key if info.get("jira") else "없음"),
                                 repos=", ".join(repos or []) or "-", steps=STEPS_ORCA if config.ORCA_ON else STEPS_SIMPLE))
    tail = {True: " · 티켓 에이전트를 띄우는 중", "request": f" · 에이전트 생성 대기({store.MASTER}가 규칙 확인 뒤 띄움)"}.get(agent, "")
    store.post(key, {"from": "system", "role": "system", "type": "TEXT", "text": f"방 개설 — {title}" + tail,
                     "docs": [os.path.relpath(os.path.join(d, "task-plan.md"), store.ROOT)]})
    if agent == "request":
        request_agent(key, {"jira": "Jira 자동 개설", "manual": "화면 [+ 추가]"}.get(source, source))
    elif agent:
        launch(key)
    return key, True


def pending_request(key):
    """_master 방에서 아직 처리 안 된 이 방의 옛 생성 요청 카드(12-07 전 DECISION)."""
    ms = store.messages("_master")
    by = {m["id"]: m for m in ms}
    done = {m.get("ref") for m in ms if store.resolves(m, by.get(m.get("ref")))}
    return next((m for m in ms if m["type"] == "DECISION" and m.get("launchKey") == key and m["id"] not in done), None)


def request_agent(key, source="화면"):
    """에이전트를 바로 띄우지 않고 _master 방에 생성 요청 TEXT 한 줄을 올린다(결정 카드 없음, 12-07 사용자 지시).
    master 는 watch --all 출력 「[에이전트 생성 요청] <키> …」로 받아 규칙 확인 뒤 at.py launch 한다. 이미 요청 중이면 그 글."""
    key = store.resolve(key)
    info = store.room_info(key) or {}
    if key.startswith("_") or (info.get("agent") or {}).get("state") == "running":
        return None
    old = pending_request(key)
    if old:
        return old["id"]
    if (info.get("agent") or {}).get("state") == "requested":
        prev = next((m for m in reversed(store.messages("_master")) if m.get("agentRequest") == key), None)
        if prev:
            return prev["id"]
    store.update_room(key, agent={"state": "requested"})
    title = info.get("title", key)
    repos = ", ".join(info.get("repos") or []) or "-"
    m = store.post("_master", {"from": "agenttalk", "role": "agent", "type": "TEXT", "agentRequest": key,
                               "reqTitle": title, "reqRepos": repos, "reqSource": source,
                               "text": f"에이전트 생성 요청 — {key} {title}(레포: {repos}, 출처: {source}). {store.MASTER}가 규칙 확인 뒤 바로 띄웁니다."})
    store.bridge_out("_master", m)  # TEXT → board-events 「진행」(알림 없음)
    return m["id"]


CLAUDE_LOCAL = """<!-- at.py launch 가 만든 파일. 규칙 본문은 복사하지 않는다 — 아래 원본을 읽는다({master} 가 원본을 고치면 바로 반영되게) -->
# 규칙: 원본을 매번 다시 읽는다
- master 규칙: {master_md}
- 티켓 에이전트 공통 규칙: {rules}
- 이 방 메모(방에서 정한 규칙·방식): {notes}
- **새 사용자 글·지시를 처리하기 전에 매번 위 세 파일을 Read로 다시 읽고 따른다.** 기억해 둔 옛 내용으로 처리하지 않는다.
- 공통 규칙 파일 두 개는 고치지 않는다({master}만 수정). 방에서 규칙이 바뀌면 `python3 {at} rule-request --room {key} --text "<규칙 한 줄>"`.

# 이 워크스페이스: AgentTalk 티켓 에이전트
- 방: {key} — {title}
- 방 폴더: {room}
- 다룰 레포(기본 워크스페이스): {repos}
- 보고: `python3 {at} post --room {key} --from {key} --type REPORT --text "…"`
- 진행 칩 상태: 일을 시작하거나 단계가 바뀔 때 `python3 {at} now --room {key} --from {key} --text "<지금 하는 일 한 줄>" --pct N`, 끝나면 `python3 {at} now --room {key} --clear`
- 사용자 글 받기: Bash `run_in_background: true`로 `python3 {at} watch --room {key} --name agent --until-event`. 끝났다는 알림이 오면 출력 파일을 읽어 처리하고 같은 명령을 다시 켠다(Monitor는 30분마다 만료돼 재무장 턴이 토큰을 쓰므로 쓰지 않는다)
{free}"""
FREE_LINE = ("- 허락 없이 바로 되는 것: 파일 읽기는 Read 도구로(cat·변수·`&&` 묶음 쓰지 않기), at.py 는 `python3 {at} <명령> …` 한 줄로 실행(앞에 cd·변수 붙이지 않기){plan}."
             " 그 밖의 명령·파일 쓰기는 사용자가 방에서 [허용]을 눌러야 진행된다. 그 카드 제목에 쓰이니 Bash 의 description 은 한국어 쉬운 말로 쓴다.\n")


def ensure_notes(key):
    p = os.path.join(store.room_dir(key), "notes.md")
    if not os.path.exists(p):
        with open(p, "w", encoding="utf-8") as f:
            f.write(f"# [{key}] 방 메모\n\n이 방에서 사용자가 정한 일하는 방식·규칙. 티켓 에이전트는 새 글을 처리하기 전에 매번 읽는다.\n\n## 규칙\n")
    return p


CODEX_NOTE = """
# Codex 로 실행 중(AgentTalk)
- 규칙의 「watch 켜기·다시 켜기」는 하지 않는다. at.py watch 를 실행하지 말 것. 새 글은 AgentTalk 가 입력창에 「[AgentTalk 새 글] …」로 넣어 준다.
- 받은 글은 규칙대로 처리하고, 답은 at.py post 로 그 방에 올린다(답 없이 턴을 끝내지 않는다). 규칙에서 Read 도구라고 한 것은 파일 읽기로 하면 된다.
- 샌드박스: 작업 폴더와 AgentTalk 방 폴더에는 바로 쓸 수 있다. 그 밖에 쓰거나 네트워크가 필요하면 승인을 요청한다(방에 [허용]/[거절] 카드가 뜬다).
"""


def write_claude_local(key, wt, cli=None):
    """CLAUDE.local.md: 규칙 본문 없이 원본 경로 + 방 고유 정보만. Codex 로 띄우면 같은 내용 + Codex 안내를 AGENTS.md 에."""
    info = store.room_info(key) or {}
    codex = (cli or runner.CLI) == "codex"
    name = "AGENTS.md" if codex else "CLAUDE.local.md"
    with open(os.path.join(wt, name), "w", encoding="utf-8") as f:
        f.write(CLAUDE_LOCAL.format(master=store.MASTER, rules=RULES, master_md=MASTER_MD, notes=ensure_notes(key), key=key, title=info.get("title", key),
                                    room=store.room_dir(key), repos=", ".join(info.get("repos") or []) or "-", at=AT_PY,
                                    free="" if config.ORCA_ON else FREE_LINE.format(at=AT_PY,
                                                                                       plan=f", 이 방 task-plan.md({store.room_dir(key)}/task-plan.md) 고치기"))
                + (CODEX_NOTE if codex else ""))


def launch_prompt(key, cli=None):
    if (cli or runner.CLI) == "codex":
        return (f"AgentTalk 방 {key} 착수. AGENTS.md 에 적힌 규칙 원본 두 파일과 방 메모(notes.md)를 먼저 읽고(at.py watch 는 켜지 말 것 — 새 글은 입력창으로 들어옴), "
                f"{store.room_dir(key)}/task-plan.md의 목표를 채우고 착수 보고(REPORT, progress)를 at.py post로 올릴 것.")
    return (f"AgentTalk 방 {key} 착수. CLAUDE.local.md에 적힌 규칙 원본 두 파일과 방 메모(notes.md)를 Read 도구로 먼저 읽고, 그 규칙대로 watch(--until-event)를 Bash 백그라운드로 켠 뒤, "
            f"{store.room_dir(key)}/task-plan.md의 목표를 채우고 착수 보고(REPORT, progress)를 at.py post로 올릴 것.")


AT_CMDS = ("post", "watch", "typing", "doctor", "rooms", "request-agent", "rule-request")  # 묻지 않고 쓰게 둘 at.py 명령(방 글·감시)


def allow_rules(read_files, read_dirs, write_files=()):
    """에이전트가 방과 주고받는 데 꼭 쓰는 것만 미리 허용: 이 설치의 at.py 명령(절대 경로 한정), 규칙 파일 두 개와
    방·작업 폴더 읽기(홈처럼 넓은 폴더는 빼고). 파일 쓰기와 그 밖의 명령은 넣지 않는다(권한 카드로 묻는다)."""
    at_py = AT_PY
    rules = [f"Bash(python3 {a} {c})" for a in dict.fromkeys([at_py, shlex.quote(at_py)]) for c in ("--help", "-h")]
    rules += [f"Bash(python3 {a} {c} *)" for a in dict.fromkeys([at_py, shlex.quote(at_py)]) for c in AT_CMDS]
    rules += [f"Read({config.rule_path(f)})" for f in dict.fromkeys(read_files) if f]  # //절대경로
    rules += [f"Read({config.rule_path(d)}/**)" for d in dict.fromkeys(read_dirs) if d and not broad(d)]
    rules += [f"{t}({config.rule_path(f)})" for f in dict.fromkeys(write_files) if f for t in ("Edit", "Write")]  # 착수 때 채우는 task-plan.md 만
    return rules


def ps_quote(p):
    """PowerShell 작은따옴표 문자열(안의 ' 는 두 번)."""
    return "'" + config.fwd(p).replace("'", "''") + "'"


def write_tmux_settings(wt, room=None):
    """Orca 없이 띄울 때: 작업 폴더 .claude/settings.local.json 에 Stop hook(터미널 대화 기록)과
    PermissionRequest hook(권한 창 → 방 [허용]/[거절] 카드)을 등록하고, permissions.allow 에
    방과 주고받는 데 필요한 좁은 허용 목록(allow_rules)을 더한다. 있던 다른 설정·hook·허용 목록은 그대로 둔다.
    room: 그 에이전트 방 폴더(없으면 master: 방 전체)."""
    p = os.path.join(wt, ".claude", "settings.local.json")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    s = {}
    if os.path.exists(p):  # 못 읽는 파일은 덮어쓰지 않는다(백업만 남기고 멈춤)
        try:
            with open(p, encoding="utf-8") as f:
                s = json.load(f)
            if not isinstance(s, dict):
                raise ValueError("객체 아님")
        except (OSError, ValueError) as e:
            shutil.copyfile(p, p + ".bak")
            raise RuntimeError(f"설정 파일을 읽지 못해 멈췄습니다: {p} (백업: {p}.bak). 파일을 고치거나 지운 뒤 다시 시도해 주세요. ({e})")
    hooks = s.setdefault("hooks", {})
    for event, script, cmd, timeout in (("Stop", HOOK, f"python3 {shlex.quote(HOOK)} >/dev/null 2>&1 || true", None),
                                        ("PermissionRequest", PERM_HOOK, f"python3 {shlex.quote(PERM_HOOK)}", config.PERM_WAIT + 60)):
        keep = [e for e in hooks.get(event, []) if not any(x in (h.get("command") or "") for h in e.get("hooks", []) for x in {script, config.fwd(script)})]
        if event == "PermissionRequest" and runner.STREAM:  # stream: 권한은 runner 가 방 카드로 받는다(hook 을 두면 카드가 두 번 뜸)
            if keep:
                hooks[event] = keep
            else:
                hooks.pop(event, None)
            continue
        h = {"type": "command", "command": cmd}
        if config.WIN:  # Windows: Git Bash 가 없어도 되게 PowerShell 로, 경로는 작은따옴표(그대로)
            h = {"type": "command", "shell": "powershell", "command": f"& {ps_quote(sys.executable)} {ps_quote(script)}"}
        if timeout:
            h["timeout"] = timeout  # 초. 사용자 답을 기다리는 시간보다 길게
        hooks[event] = keep + [{"hooks": [h]}]
    perms = s.setdefault("permissions", {})
    perms["allow"] = list(dict.fromkeys((perms.get("allow") or []) + allow_rules([RULES, MASTER_MD], [room or store.ROOMS, wt],
                                                                                [os.path.join(room, "task-plan.md")] if room else [])))
    store.write_json(p, s)
    return p


def launch_tmux(key, cli=None):
    """Orca 없이(orca.enabled=false): <workspaces_dir>/<키> 폴더에 규칙·hook 을 두고 claude 를 tmux 세션으로 띄운다."""
    if key.startswith("_") or not os.path.isdir(store.room_dir(key)):  # 키부터 검증(room_dir 는 형식이 틀리면 ValueError)
        raise ValueError(f"띄울 수 없는 방: {key}")
    runner.check()  # 없으면 「tmux가 필요합니다: brew install tmux」
    wt = os.path.join(WORKSPACES, key)
    runner.mark_workspace(wt)
    cli = cli or runner.CLI
    write_claude_local(key, wt, cli)
    if cli != "codex":  # .claude/settings.local.json(hook·허용 목록)은 Claude Code 용
        write_tmux_settings(wt, store.room_dir(key))
    sess = runner.session_name(key)
    store.update_room(key, agent={"worktree": wt, "state": "running", "tmux": sess, "launchingAt": time.time(), "cli": cli})
    req = pending_request(key)
    if req:
        store.post("_master", {"from": store.MASTER, "role": "system", "type": "RESOLVE", "ref": req["id"], "result": "APPROVED", "choice": "A",
                               "note": f"{store.MASTER}가 at.py launch 로 띄움"})
    try:
        runner.start(sess, wt, launch_prompt(key, cli), cli)
    except Exception:
        if not runner.alive(sess):  # 다른 쪽이 먼저 띄운 세션이 살아 있으면 상태를 지우지 않는다
            store.update_room(key, agent={"state": "none", "launchingAt": 0})
        raise
    return sess


def launch(key, cli=None):
    """master 전용(at.py launch). 화면·서버는 request_agent 로 요청만 올린다(Orca 없이 쓰면 화면 [에이전트 만들기]가 바로 부른다)."""
    key = store.resolve(key)
    if not config.ORCA_ON:
        return launch_tmux(key, cli)
    info = store.room_info(key)
    if not WORKSPACES:
        raise RuntimeError("config.json workspaces_dir 필요")
    wt = os.path.join(WORKSPACES, key)
    if not os.path.isdir(wt):
        orca("worktree", "create", "--repo", "path:" + store.ROOT, "--name", key, "--base-branch", config.ORCA.get("base_branch") or "main", "--setup", "skip", timeout=180)
        for _ in range(30):
            if os.path.isdir(wt):
                break
            time.sleep(1)
    write_claude_local(key, wt)
    os.makedirs(os.path.join(wt, ".claude"), exist_ok=True)
    base = store.read_json(os.path.join(store.ROOT, ".claude/settings.local.json"), {}) or {}
    hook = {"type": "command", "command": f"python3 {HOOK} >/dev/null 2>&1 || true"}
    settings = {"permissions": base.get("permissions", {}),
                "hooks": {"PermissionRequest": base.get("hooks", {}).get("PermissionRequest", []),
                          "Stop": [{"hooks": [hook]}]},
                "enabledPlugins": config.ORCA.get("agent_plugins") or {}}  # 방 에이전트에만 켤 Claude Code 플러그인
    store.write_json(os.path.join(wt, ".claude/settings.local.json"), settings)
    store.update_room(key, agent={"worktree": wt, "state": "running"})
    req = pending_request(key)
    if req:  # 옛 생성 요청 카드(12-07 전)가 열려 있으면 닫기(system 이라 watch 로는 안 나감)
        store.post("_master", {"from": store.MASTER, "role": "system", "type": "RESOLVE", "ref": req["id"], "result": "APPROVED", "choice": "A",
                               "note": f"{store.MASTER}가 at.py launch 로 띄움"})
    res = orca("agent", "launch", "--agent", "claude", "--worktree", "path:" + wt, "--prompt",
         (config.ORCA.get("agent_prompt_prefix") or "") + launch_prompt(key), timeout=180)
    h = re.search(r"term_[0-9a-f\-]+", json.dumps(res))
    if h:  # 「답장 입력중」 X(중단)에 씀
        store.update_room(key, agent={"terminal": h.group(0)})


def leave(key):
    if key in store.FIXED:
        raise ValueError("고정 방은 나갈 수 없음")
    try:
        return _leave(key)
    except Exception:
        if os.path.isdir(store.room_dir(key)):  # 실패하면 「나가는 중」에 멈추지 않게 되돌린다(다시 누를 수 있게)
            store.update_room(key, agent={"state": "stopped"})
        raise


def _leave(key):
    info = store.room_info(key) or {}
    wt = (info.get("agent") or {}).get("worktree") or (os.path.join(WORKSPACES, key) if WORKSPACES else "")
    if not config.ORCA_ON:  # tmux: 세션만 닫고 작업 폴더(만든 파일)는 남긴다
        store.post(key, {"from": "system", "role": "system", "type": "TEXT", "text": f"방 나가기 — 에이전트 종료·보관 (작업 폴더는 남겨 둠: {wt})"})
        runner.close((info.get("agent") or {}).get("tmux") or runner.session_name(key))
    else:
        store.post(key, {"from": "system", "role": "system", "type": "TEXT", "text": "방 나가기 — 에이전트 종료·작업 공간 해제·보관"})
    if config.ORCA_ON and WORKSPACES and os.path.isdir(wt) and wt.startswith(WORKSPACES + os.sep):
        try:
            orca("terminal", "close", "--worktree", "path:" + wt, "--all")
        except RuntimeError:
            pass
        orca("worktree", "rm", "--worktree", "path:" + wt, "--force", timeout=180)
    try:  # 전환 기간: 옛 보드의 열린 카드도 닫히게 완료 줄을 남긴다
        store.bridge_out(key, {"from": "agenttalk", "role": "agent", "type": "REPORT", "done": True,
                               "ts": store.now().isoformat(timespec="seconds"), "text": "방 나가기 — 에이전트 종료·보관"}, fname=key + ".log")
    except OSError:
        pass
    return store.archive(key)


# ---- 답변 작업 중단 ----------------------------------------------------------
def agent_terminal(key):
    """티켓 에이전트 터미널 핸들: launch 때 저장한 것, 없으면 그 워크트리의 claude 터미널이 하나일 때 그것."""
    agent = (store.room_info(key) or {}).get("agent") or {}
    try:
        ts = orca("terminal", "list", timeout=20).get("result", {}).get("terminals") or []
    except (RuntimeError, subprocess.TimeoutExpired):
        return None
    live = [t for t in ts if t.get("connected") and t.get("worktreePath") == agent.get("worktree")]
    if agent.get("terminal") in [t["handle"] for t in live]:
        return agent["terminal"]
    cl = [t["handle"] for t in live if t.get("agentIdentity") == "claude"]
    return cl[0] if len(cl) == 1 else None


def interrupt_agent(key, ref=""):
    """티켓 에이전트 터미널에 인터럽트(^C) 한 번. 10초 안에 다시 보내지 않는다(두 번이면 claude 가 종료됨).
    인터럽트로 턴이 끊기면 백그라운드 watch 도 같이 멈추므로, 입력 대기로 돌아온 뒤 재개 프롬프트를 보낸다."""
    p = os.path.join(store.room_dir(key), ".interrupt-at")
    try:
        if time.time() - float(open(p).read().strip()) < 10:
            return "skip"
    except (OSError, ValueError):
        pass
    if not config.ORCA_ON:
        return interrupt_tmux(key, ref, p)
    h = agent_terminal(key)
    if not h:
        return None
    open(p, "w").write(str(time.time()))
    orca("terminal", "send", "--terminal", h, "--interrupt", timeout=20)
    try:  # 입력 대기(tui-idle)까지 기다린다. 못 알아내도 재개 프롬프트는 보낸다
        orca("terminal", "wait", "--terminal", h, "--for", "tui-idle", "--timeout-ms", "15000", timeout=25)
    except (RuntimeError, subprocess.TimeoutExpired):
        time.sleep(3)
    resume = (f"{store.MASTER}: 사용자가 {ref or '진행 중인'} 답변을 중단함. 그 글 작업은 멈추고 방에 멈춘 지점 한 줄 보고"
              f"(at.py post --room {key} --reply {ref or '<글 id>'}) 후, watch(at.py watch --room {key} --name agent --until-event)를"
              " 백그라운드로 다시 켜고 그 사이 온 사용자 글이 있으면 처리할 것.")
    orca("terminal", "send", "--terminal", h, "--text", resume, "--enter", "--wait-submit", "10", timeout=30)
    return h


def resume_text(key, ref):
    return (f"{store.MASTER}: 사용자가 {ref or '진행 중인'} 답변을 중단함. 그 글 작업은 멈추고 방에 멈춘 지점 한 줄 보고"
            f"(at.py post --room {key} --reply {ref or '<글 id>'}) 후, watch(at.py watch --room {key} --name agent --until-event)를"
            " 백그라운드로 다시 켜고 그 사이 온 사용자 글이 있으면 처리할 것.")


def interrupt_tmux(key, ref, stamp):
    """tmux 세션에 C-c 한 번, 3초 뒤 재개 안내 글. 세션이 없으면 None."""
    agent = (store.room_info(key) or {}).get("agent") or {}
    sess, cli = agent.get("tmux") or runner.session_name(key), agent.get("cli")
    if not runner.interrupt(sess, cli):
        return None
    open(stamp, "w").write(str(time.time()))
    time.sleep(3)
    if (cli or runner.CLI) == "codex":  # codex 는 watch 를 쓰지 않으므로 보고만
        runner.send_text(sess, f"[AgentTalk 중단] {store.MASTER}: 사용자가 {ref or '진행 중인'} 답변을 중단함. 그 글 작업은 멈추고 방에 멈춘 지점 한 줄 보고"
                               f"(at.py post --room {key} --reply {ref or '<글 id>'}).")
        return sess
    runner.send_text(sess, "[AgentTalk 중단] " + resume_text(key, ref))
    return sess


# ---- master 감시 켜기 ----------------------------------------------------
REWATCH_TEXT = f"{store.MASTER}: 사용자가 [감시 켜기] 버튼을 누름 — 모니터링 켜라(두 감시 Monitor 다시 켜기)"


def master_terminal():
    """master 터미널 핸들: master 폴더(_master 고정 방 worktree)의 연결된 claude 터미널이 하나일 때 그것(agent_terminal 과 같은 기준)."""
    ts = orca("terminal", "list", timeout=20).get("result", {}).get("terminals") or []
    cl = [t["handle"] for t in ts if t.get("connected") and t.get("worktreePath") == (store.FIXED_WT.get("_master") or store.ROOT) and t.get("agentIdentity") == "claude"]
    return cl[0] if len(cl) == 1 else None


def master_rewatch(dry=False):
    """[감시 켜기]: master 터미널에 감시 다시 켜라는 글. 1분 안에 다시 보내지 않는다. 반환: 핸들 / "skip" / None(못 찾음)."""
    p = os.path.join(store.ROOMS, ".rewatch-at")
    if not dry:
        try:
            if time.time() - float(open(p).read().strip()) < 60:
                return "skip"
        except (OSError, ValueError):
            pass
    if not config.ORCA_ON:
        return master_rewatch_tmux(dry, p)
    h = master_terminal()
    if not h or dry:
        return h
    open(p, "w").write(str(time.time()))
    orca("terminal", "send", "--terminal", h, "--text", REWATCH_TEXT, "--enter", timeout=30)
    return h


REWATCH_TMUX = f"[AgentTalk 감시 켜기] 사용자가 [감시 켜기] 버튼을 누름 — master 규칙대로 사용자 글 감시(watch --all --name {store.MASTER} --until-event)를 Bash 백그라운드로 다시 켤 것"
MASTER_PROMPT = (f"[AgentTalk master 시작] CLAUDE.md 에 적힌 master 규칙 파일을 Read 도구로 먼저 읽고(다른 파일·폴더는 찾아보지 말 것), 규칙대로 사용자 글 감시"
                 f"(python3 {AT_PY} watch --all --name {store.MASTER} --until-event)를 Bash 백그라운드로 켤 것. 켠 뒤 따로 보고하지 않아도 된다.")
MASTER_MARK = "<!-- AgentTalk(at.py master-start)이 넣은 줄"
MASTER_END = "<!-- /AgentTalk -->"
# master 규칙 파일은 master 폴더 밖에 있어 @불러오기를 쓰면 Claude Code 가 「외부 파일 불러오기」 승인 전에는 읽지 않는다.
# 그래서 Read 도구로 읽게 한다(미리 허용된 읽기).
MASTER_CLAUDE = """<!-- AgentTalk(at.py master-start)이 넣은 줄. master 규칙 원본 경로를 적는다 -->
# AgentTalk master
- **세션을 시작하면, 그리고 새 사용자 글을 처리하기 전에 매번 master 규칙 원본 `{master_md}` 를 Read 도구로 읽고 따른다.** 기억해 둔 옛 내용으로 처리하지 않는다.
- 위 규칙의 `at.py` 는 `{at}` 이다(`python3 {at} …`로 실행).
- master 이름: {master}
- 자주 쓰는 명령(그대로 한 줄로, `--help` 확인 없이):
  - 방 목록: `python3 {at} rooms`
  - 답하기: `python3 {at} post --room <키> --from {master} --type TEXT --reply <글 id> --text "…"`
  - 감시: `python3 {at} watch --all --name {master} --until-event` (Bash 백그라운드)
{free}<!-- /AgentTalk -->
"""


MASTER_PROMPT_CODEX = (f"[AgentTalk master 시작] AGENTS.md 에 적힌 master 규칙 파일을 먼저 읽을 것(다른 파일·폴더는 찾아보지 말 것). "
                       f"at.py watch 는 켜지 말 것 — 새 글은 입력창으로 들어온다. 읽은 뒤 따로 보고하지 않아도 된다.")


def ensure_master_claude(wt):
    """master 폴더 CLAUDE.md(Codex 면 AGENTS.md)에 AgentTalk 부분(master 규칙 경로·at.py 경로·자주 쓰는 명령)을 넣는다.
    사용자가 쓴 다른 내용은 두고, 예전에 넣은 AgentTalk 부분만 새것으로 바꾼다."""
    p = os.path.join(wt, "AGENTS.md" if runner.CODEX else "CLAUDE.md")
    old = open(p, encoding="utf-8").read() if os.path.exists(p) else ""
    i = old.find(MASTER_MARK)
    if i >= 0:  # 예전 부분 빼기
        j = old.find(MASTER_END, i)
        if j >= 0:
            old = old[:i] + old[j + len(MASTER_END):].lstrip("\n")
        else:  # 끝 표시가 없던 옛 버전: 「- 허락 없이 바로」 줄(없으면 「- master 이름:」 줄)까지만. 그 뒤 사용자 내용은 둔다
            m = re.search(r"^- 허락 없이 바로.*(?:\n|$)", old[i:], re.M) or re.search(r"^- master 이름:.*(?:\n|$)", old[i:], re.M)
            old = old[:i] + (old[i + m.end():].lstrip("\n") if m else "")
    at_py = AT_PY
    new = MASTER_CLAUDE.format(master_md=MASTER_MD, at=at_py, master=store.MASTER, free=FREE_LINE.format(at=at_py, plan=""))
    if runner.CODEX:
        new = new.replace(MASTER_END, CODEX_NOTE.strip() + "\n" + MASTER_END)
    with open(p, "w", encoding="utf-8") as f:
        f.write(old + ("\n" if old and not old.endswith("\n") else "") + new)
    return p


def master_start():
    """Orca 없이: master 폴더(fixed_rooms._master.worktree)에 규칙 연결·hook 등록 후 master claude 를 tmux 로 띄운다(이미 떠 있으면 그대로).
    반환: (세션 이름, 새로 띄웠는지)."""
    runner.check()
    wt = store.FIXED_WT.get("_master") or store.ROOT
    runner.mark_workspace(wt)
    ensure_master_claude(wt)
    if not runner.CODEX:
        write_tmux_settings(wt)
    store.ensure_room("_master", store.FIXED["_master"])
    sess = runner.session_name("_master")
    return sess, runner.start(sess, wt, MASTER_PROMPT_CODEX if runner.CODEX else MASTER_PROMPT)


def master_rewatch_tmux(dry, stamp):
    """[감시 켜기](tmux): master 세션이 있으면 감시 켜라는 글, 없으면 master 를 새로 띄운다."""
    sess = runner.session_name("_master")
    if dry:
        return sess if runner.alive(sess) else None
    runner.check()
    open(stamp, "w").write(str(time.time()))
    if runner.CODEX:  # codex 는 watch 가 없다(서버가 새 글을 입력창에 넣음): 꺼져 있으면 띄우기만
        if not runner.alive(sess):
            master_start()
        return sess
    if not runner.send_text(sess, REWATCH_TMUX):
        master_start()
    return sess


# ---- doctor: 설치 점검 ------------------------------------------------------
def doctor_checks(port=None):
    """[(통과?, 항목, 해결 방법)]. 출력은 cmd_doctor."""
    import urllib.request
    port = port or int(os.environ.get("AGENTTALK_PORT") or config.get("port", 4900))
    out = []
    v = sys.version_info
    out.append((v >= (3, 9), f"Python {v.major}.{v.minor}", "Python 3.9 이상이 필요합니다: " + ("install.ps1 을 다시 실행" if config.WIN else "brew install python")))
    out.append((os.path.isfile(config.PATH), "설정 파일(config.json)", f"{config.PATH} 가 없습니다. INSTALL.md 의 「설정 파일 만들기」대로 만들어 주세요."))
    if config.ORCA_ON:
        out.append((bool(shutil.which(config.ORCA_BIN)), "Orca(orca.enabled=true)", f"orca 명령을 찾지 못했습니다({config.ORCA_BIN}). Orca 없이 쓰려면 config.json 의 orca.enabled 를 false 로."))
    elif runner.STREAM:  # tmux 없이: Claude Code 만, 창 없이(stream). 아래 Claude Code 점검이 곧 필요한 것
        out.append((True, "에이전트 실행 방식: stream(Claude Code 만, 창 없이)", ""))
    else:
        try:
            runner.check()
            ok = True
        except runner.Missing:
            ok = False
        out.append((ok, "tmux(에이전트가 일하는 창)", "터미널에서 brew install tmux"))
    if runner.CODEX:
        out.append((bool(tmux_agent.codex_bin()), "Codex CLI(codex, agent_cli=codex)", "Codex 를 설치하고 codex login 해 주세요: https://developers.openai.com/codex"))
    else:
        out.append((bool(runner.claude_bin()), "Claude Code(claude)", "https://claude.com/claude-code 에서 설치해 주세요."))
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/config", timeout=3) as r:
            ok = r.status == 200
    except Exception:
        ok = False
    out.append((ok, f"AgentTalk 서버(http://localhost:{port})", (f"서버가 꺼져 있습니다: 시작 메뉴 AgentTalk 또는 python {os.path.join(HERE, 'ctl.py')} start" if config.WIN else f"서버가 꺼져 있습니다: cd {shlex.quote(HERE)} && ./start.sh")))
    try:
        beat = int(open(os.path.join(store.ROOMS, f".watch-{store.MASTER}-all")).read().strip())
    except (OSError, ValueError):
        beat = 0
    if config.ORCA_ON:
        fix = f"Orca 의 {store.MASTER} 터미널에서 Claude 에게 「감시 다시 켜」라고 하거나, 화면 master 방의 [감시 켜기]를 누르세요(README 「master 운영」)."
        up = False  # Orca 터미널이 살아 있는지 여기서는 모르므로 처리 중 유예 없이 90초 기준
    else:
        fix = (f"python3 {AT_PY} master-start (이미 떠 있으면 화면 master 방의 [감시 켜기]."
               f" {'창을 직접 보려면' if not runner.STREAM else '하는 일은'} {runner.hint(runner.session_name('_master'))})")
        up = runner.alive(runner.session_name("_master"))
        out.append((up, f"{store.MASTER}(총괄 비서) 실행", fix))
    ok, note = watch_state(time.time() - beat, up)
    mode = bypass_setting()
    perm = "" if mode or config.ORCA_ON else " / 브라우저 master 방에 권한 카드가 떠 있으면 [허용]을 눌러 주세요"
    out.append((ok, f"{store.MASTER} 감시(사용자 글 받기){note}", fix + perm + " — 막 켰다면 1분쯤 뒤 다시 점검"))
    if mode:
        out.append(("warn", f"Claude Code 기본 권한 모드가 bypassPermissions 입니다({mode})",
                    "이 모드면 에이전트가 허락을 묻지 않아 방에 [허용]/[거절] 카드가 뜨지 않습니다. 카드를 쓰려면 그 파일의 permissions.defaultMode 를 지우거나 \"default\" 로 바꾸세요(조직이 내려 준 설정 remote-settings·managed-settings 면 관리자에게 문의)."))
    return out


def watch_state(age, master_up, grace=900):
    """감시 심장박동이 age 초 전 → (통과?, 덧붙일 말). --until-event 감시는 글을 처리하는 동안 꺼져 있으므로
    master 가 살아 있으면 grace 초까지는 「처리 중」으로 본다."""
    if age < 90:
        return True, ""
    if master_up and age < grace:
        return True, f" — {int(age // 60)}분 전 글을 받아 처리 중일 수 있음"
    return False, ""


def bypass_setting():
    """Claude Code 사용자 설정의 permissions.defaultMode 가 bypassPermissions 면 그 파일 경로."""
    dirs = [os.environ.get("CLAUDE_CONFIG_DIR"), os.path.expanduser("~/.claude")]
    files = [os.path.join(d, n) for d in dict.fromkeys(x for x in dirs if x)
             for n in ("settings.json", "settings.local.json", "remote-settings.json")]  # remote-settings: 조직이 내려 주는 설정
    files.append("/Library/Application Support/ClaudeCode/managed-settings.json")
    for p in files:
        if ((store.read_json(p, {}) or {}).get("permissions") or {}).get("defaultMode") == "bypassPermissions":
            return p
    return None


def cmd_doctor():
    print(f"AgentTalk v{VERSION}")
    rows = doctor_checks()
    for ok, name, fix in rows:
        print(f"⚠️  {name}\n   참고: {fix}" if ok == "warn" else f"✅ {name}" if ok else f"❌ {name}\n   해결: {fix}")
    bad = sum(1 for r in rows if not r[0])
    print("\n모두 정상입니다. 브라우저에서 AgentTalk 를 열어 master 방에 글을 써 보세요." if not bad else f"\n고칠 것 {bad}개 — 위 「해결」을 차례로 한 뒤 다시 python3 at.py doctor")
    return 1 if bad else 0


# ---- 규칙 변경 요청 ----------------------------------------------------------
def rule_request(key, text):
    """방 메모(notes.md)에 규칙을 적고 _master 방에 전체 반영 여부 DECISION 을 올린다."""
    key = store.resolve(key)
    if key.startswith("_") or not os.path.isdir(store.room_dir(key)):
        raise ValueError(f"티켓 방 아님/없음: {key}")
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        raise ValueError("규칙 내용 없음")
    m = store.post("_master", {"from": key, "role": "agent", "type": "DECISION", "ruleRoom": key,
                               "title": f"규칙 변경 요청 — {key}: {text}",
                               "text": f"{key} 방에서 사용자가 정한 규칙입니다. 그 방은 이미 따르고 있습니다. 전체 반영?",
                               "docs": [os.path.relpath(ensure_notes(key), store.ROOT)],
                               "options": [{"key": "A", "label": "전체(공통 규칙에 추가)", "recommended": False, "why": f"{store.MASTER}가 공통 규칙 파일에 반영"},
                                           {"key": "B", "label": "이 방만", "recommended": False, "why": "notes.md에만 둠"}]})
    with open(ensure_notes(key), "a", encoding="utf-8") as f:
        f.write(f"- {store.now().strftime('%m-%d %H:%M')} {text} (전체 반영 요청: _master {m['id']})\n")
    store.bridge_out("_master", m)
    return m["id"]


# ---- merge: 레포·워크스페이스별로 갈라진 같은 작업 방을 하나로 ----------------------
def merge(into, sources, title=None):
    """sources 방들을 into 로 합친다(메시지 id 순, 첨부·md·결정 상태 유지). 옛 키는 별칭으로 남긴다.
    docs/rooms 백업은 부르는 쪽이 먼저 한다."""
    sources = [k for k in sources if k != into]
    for k in [into] + sources:
        if not store.KEY_RE.match(k) or k.startswith("_"):
            raise ValueError(f"키 형식 아님/고정 방: {k}")
    for k in sources:
        if not os.path.isdir(os.path.join(store.ROOMS, k)):
            raise ValueError(f"방 없음: {k}")
    dst = os.path.join(store.ROOMS, into)
    infos = [store.read_json(os.path.join(store.ROOMS, k, "room.json"), {}) or {} for k in sources]
    old = store.read_json(os.path.join(dst, "room.json"), None)
    if old is None:
        os.makedirs(dst, exist_ok=True)
        first = infos[0]
        old = {"key": into, "title": title or store.base_title(first.get("title", into)), "jira": first.get("jira"),
               "fixed": False, "repos": [], "agent": {"worktree": None, "state": "none"},
               "createdAt": min(i.get("createdAt") or "9" for i in infos), "source": "merge", "avatar": first.get("avatar")}
    info = dict(old, key=into)
    if title:
        info["title"] = title
    info["repos"] = sorted({r for i in [old] + infos for r in i.get("repos") or []})
    info["pinned"] = any(i.get("pinned") for i in [old] + infos) or None
    if info["pinned"] is None:
        info.pop("pinned")
    info["mergedFrom"] = sorted(set(info.get("mergedFrom") or []) | set(sources))
    # 1) 별칭 먼저: 이제부터 옛 키 post·watch 는 새 방으로
    al = store.aliases()
    for k in sources:
        al[k] = into
    for k, v in list(al.items()):
        if v in sources:
            al[k] = into
    store.write_json(dst + "/room.json", info)
    store.write_json(store.ALIASES, al)
    # 2) 파일 옮기기(att·files·md 등), 같은 이름은 내용 같으면 건너뜀
    for k in sources:
        src = os.path.join(store.ROOMS, k)
        for root, dirs, files in os.walk(src):
            rel = os.path.relpath(root, src)
            for f in files:
                if rel == "." and (f in ("room.json", "messages.jsonl", "read.json", ".typing.json") or f.startswith(".watch-")):
                    continue
                if rel == "." and f == "notice.json":  # 방 공지는 1개: 합친 방에 공지가 없을 때만 첫 원본 방 공지를 가져온다
                    if not os.path.exists(os.path.join(dst, f)):
                        shutil.copy2(os.path.join(root, f), os.path.join(dst, f))
                    continue
                to_name = f
                if rel == "." and f.startswith(".cursor-"):  # 옛 키 감시 커서는 옛 키 이름으로(감시 이름 name@옛키)
                    to_name = f + "@" + k
                to = os.path.join(dst, rel, to_name)
                os.makedirs(os.path.dirname(to), exist_ok=True)
                if os.path.exists(to):
                    if open(to, "rb").read() == open(os.path.join(root, f), "rb").read():
                        continue
                    raise RuntimeError(f"이름 겹침: {to}")
                shutil.copy2(os.path.join(root, f), to)
    # 3) 메시지 합치기(id 중복 제거·id 순). 원본 줄을 그대로 옮긴다
    lines = {}
    for k in [into] + sources:
        p = os.path.join(store.ROOMS, k, "messages.jsonl")
        if not os.path.exists(p):
            continue
        for line in open(p, encoding="utf-8", errors="replace"):
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if isinstance(m, dict) and m.get("id"):
                lines.setdefault(m["id"], json.dumps(m, ensure_ascii=False))
    mp = os.path.join(dst, "messages.jsonl")
    tmp = mp + ".merge"
    with open(tmp, "w", encoding="utf-8") as f:
        for mid in sorted(lines):
            f.write(lines[mid] + "\n")
    os.replace(tmp, mp)
    # 4) 읽음·입력중
    reads = [(store.read_json(os.path.join(store.ROOMS, k, "read.json"), {}) or {}).get("lastRead", "") for k in [into] + sources]
    if any(reads):
        store.write_json(os.path.join(dst, "read.json"), {"lastRead": max(reads)})
    ty = {}
    for k in [into] + sources:
        ty.update(store.read_json(os.path.join(store.ROOMS, k, ".typing.json"), {}) or {})
    if ty:
        store.write_json(os.path.join(dst, ".typing.json"), ty)
    # 5) 옛 키를 가리키던 표(주제·카드·워크스페이스) 바꾸기
    for p in (os.path.join(store.ROOMS, ".topic-keys.json"), store.WS_ROOMS):
        d = store.read_json(p, None)
        if d:
            store.write_json(p, {t: (into if v in sources else v) for t, v in d.items()})
    cp = os.path.join(store.ROOMS, ".card-ids.json")
    cards = store.read_json(cp, None)
    if cards:
        store.write_json(cp, {c: ([into] + v[1:] if v and v[0] in sources else v) for c, v in cards.items()})
    # 6) 옛 방 보관, 합치기 기록
    moved = []
    for k in sources:  # store.archive 는 별칭을 따라가므로 옛 폴더를 직접 옮긴다
        to = os.path.join(store.ROOMS, "_archive", k + "-" + store.now().strftime("%Y%m%d-%H%M"))
        shutil.move(os.path.join(store.ROOMS, k), to)
        moved.append(to)
    store.post(into, {"from": "system", "role": "system", "type": "TEXT",
                      "text": f"방 합침 — {', '.join(sources)} → {into}(티켓 1개 = 방 1개). 옛 키로 보내는 글·감시도 이 방으로 옵니다."})
    return moved


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", action="version", version=f"AgentTalk v{VERSION}")
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("post")
    p.add_argument("--room", required=True)
    p.add_argument("--from", dest="sender", required=True)
    p.add_argument("--type", required=True, choices=["REPORT", "QUESTION", "DECISION", "TEXT"])
    p.add_argument("--text", default="")
    p.add_argument("--stage")
    p.add_argument("--progress", type=int)
    p.add_argument("--done", action="store_true")
    p.add_argument("--doc", action="append")
    p.add_argument("--image", action="append")
    p.add_argument("--file", action="append", help="일반 파일 첨부(20MB까지, 여러 번 가능)")
    p.add_argument("--reply")
    p.add_argument("--title")
    p.add_argument("--option", action="append")
    p.add_argument("--badge", choices=["todo", "check"])
    p.add_argument("--multi", action="store_true", help="DECISION 선택지 중복 선택 허용")
    p.add_argument("--to-agent", action="store_true", help="티켓 방 에이전트 watch 로 전달되는 지시 글(master 용)")
    w = sp.add_parser("watch")
    w.add_argument("--room")
    w.add_argument("--all", action="store_true", help="티켓 에이전트 없는 모든 방(own_watch 고정 방 제외)의 사용자 글 받기 — master 용, --name master")
    w.add_argument("--name", default="agent")
    w.add_argument("--once", action="store_true")
    w.add_argument("--until-event", action="store_true", help="새 사용자 글이 오면 내보내고 끝낸다(Bash run_in_background 용, 대기 중 토큰 0)")
    c = sp.add_parser("create")
    c.add_argument("--title", required=True)
    c.add_argument("--key")
    c.add_argument("--repo", action="append")
    c.add_argument("--no-agent", action="store_true")
    x = sp.add_parser("launch")
    x.add_argument("room_pos", nargs="?")
    x.add_argument("--room")
    x.add_argument("--cli", choices=("claude", "codex"), help="이 방 에이전트만 다른 CLI 로(codex 는 runner tmux 일 때만)")
    x = sp.add_parser("leave")
    x.add_argument("--room", required=True)
    x = sp.add_parser("request-agent")
    x.add_argument("--room", required=True)
    x.add_argument("--source", default=store.MASTER)
    x = sp.add_parser("rule-request")
    x.add_argument("--room", required=True)
    x.add_argument("--text", required=True)
    t = sp.add_parser("typing")
    t.add_argument("--room", required=True)
    t.add_argument("--reply", help="답하는 사용자 글 id")
    t.add_argument("--name", default="agent")
    t.add_argument("--off", action="store_true", help="해제(--reply 없으면 방 전체)")
    g = sp.add_parser("merge")
    g.add_argument("--into", required=True)
    g.add_argument("--title")
    g.add_argument("sources", nargs="+")
    x = sp.add_parser("pin", help="글을 방 공지로 고정")
    x.add_argument("--room", required=True)
    x.add_argument("--msg", required=True)
    x.add_argument("--from", dest="sender", default="agent")
    x = sp.add_parser("unpin", help="방 공지 해제")
    x.add_argument("--room", required=True)
    w = sp.add_parser("work", help="백그라운드 일을 화면 「진행」 목록에 올리기·진행률·끝내기")
    w.add_argument("op", choices=("start", "progress", "done"))
    w.add_argument("--room")
    w.add_argument("--from", dest="sender", default="agent")
    w.add_argument("--title")
    w.add_argument("--reply", help="관련 사용자 글 id(누르면 그 글로 이동, 사용자가 그 글을 중단하면 목록에서 빠짐)")
    w.add_argument("--id", dest="wid")
    w.add_argument("--pct", type=int)
    x = sp.add_parser("now", help="방 진행 칩 「지금 하는 일」 적기·지우기")
    x.add_argument("--room", required=True)
    x.add_argument("--from", dest="sender", help="적는 이 이름(같은 이름의 완료 보고가 오면 안 보임). --text 와 함께 필요")
    x.add_argument("--text")
    x.add_argument("--pct", type=int)
    x.add_argument("--clear", action="store_true")
    sp.add_parser("rooms")
    x = sp.add_parser("master-rewatch")
    x.add_argument("--dry-run", action="store_true", help="보내지 않고 찾은 master 터미널만 출력")
    sp.add_parser("pair-code", help="새 기기용 6자리 1회용 코드(10분) 만들어 출력")
    sp.add_parser("master-start", help="Orca 없이: master(총괄 비서)를 tmux 로 띄우고 감시를 켜게 함")
    sp.add_parser("doctor", help="설치 점검(Python·tmux·claude·서버·설정·감시)")
    a = ap.parse_args()
    if a.cmd == "post":
        cmd_post(a)
    elif a.cmd == "watch":
        cmd_watch(a)
    elif a.cmd == "create":
        try:
            if not config.ORCA_ON and not a.no_agent:
                runner.check()  # 방만 만들어지고 에이전트가 안 뜨는 일이 없게 먼저 확인
            print(*create_room(a.title, a.key, a.repo, agent=not a.no_agent))
        except runner.Missing:
            sys.exit(runner.MISSING_CLI)
    elif a.cmd == "launch":
        if not (a.room or a.room_pos):
            sys.exit("방 키 필요")
        try:
            launch(a.room or a.room_pos, a.cli)
        except runner.Missing as e:
            sys.exit(str(e) if a.cli == "codex" else runner.MISSING_CLI)
    elif a.cmd == "master-start":
        if config.ORCA_ON:
            sys.exit("Orca 를 쓰는 설정(orca.enabled=true)에서는 master 를 Orca 터미널에서 직접 엽니다(README 「master 운영」).")
        try:
            sess, new = master_start()
        except runner.Missing:
            sys.exit(runner.MISSING_CLI)
        print(f"{'띄움' if new else '이미 실행 중'}: {runner.NAME} 세션 {sess} (보려면 {runner.hint(sess)})")
    elif a.cmd == "doctor":
        sys.exit(cmd_doctor())
    elif a.cmd == "request-agent":
        print(request_agent(a.room, a.source))
    elif a.cmd == "rule-request":
        print(rule_request(a.room, a.text))
    elif a.cmd == "leave":
        print(leave(a.room))
    elif a.cmd == "typing":
        cmd_typing(a)
    elif a.cmd == "merge":
        for p in merge(a.into, a.sources, a.title):
            print("보관:", p)
    elif a.cmd == "master-rewatch":
        print(master_rewatch(a.dry_run))
    elif a.cmd == "pair-code":
        import secrets as _s
        code = f"{_s.randbelow(10**6):06d}"
        f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state", "pair-code")
        os.makedirs(os.path.dirname(f), exist_ok=True)
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.write(f"{code} {time.time() + 600} 0")
        print(code)
    elif a.cmd in ("pin", "unpin"):
        key = store.resolve(a.room)
        if not store.KEY_RE.match(key) or not os.path.isdir(store.room_dir(key)):
            sys.exit(f"방 없음: {key}")
        if a.cmd == "unpin":
            print("공지 해제" if store.clear_notice(key) else "공지 없음")
        else:
            try:
                n = store.set_notice(key, a.msg, a.sender)
            except ValueError:
                sys.exit(f"고정할 수 없는 글: {a.msg}")
            print("공지 고정:", n["id"], n["text"].split("\n")[0][:60])
    elif a.cmd == "work":
        if a.op == "start":
            if not a.room or not a.title:
                sys.exit("work start 에는 --room 과 --title 이 필요합니다")
            key = store.resolve(a.room)
            if not store.KEY_RE.match(key) or not os.path.isdir(store.room_dir(key)):
                sys.exit(f"방 없음: {key}")
            print(store.work_start(key, a.sender, a.title, a.reply))
        elif not a.wid:
            sys.exit(f"work {a.op} 에는 --id 가 필요합니다")
        elif a.op == "progress":
            if a.pct is None:
                sys.exit("work progress 에는 --pct 가 필요합니다")
            if not store.work_progress(a.wid, a.pct):
                sys.exit(f"작업 없음(끝났거나 24시간 지남): {a.wid}")
        else:
            print("끝" if store.work_done(a.wid) else "이미 없음")
    elif a.cmd == "now":
        key = store.resolve(a.room)
        if not store.KEY_RE.match(key) or not os.path.isdir(store.room_dir(key)):
            sys.exit(f"방 없음: {key}")
        if a.clear:
            print("지움" if store.clear_now(key) else "이미 없음")
        elif not (a.text or "").strip() or not a.sender:
            sys.exit("now 에는 --from 과 --text, 또는 --clear 가 필요합니다")
        else:
            d = store.set_now(key, a.sender, a.text, a.pct)
            print("지금 하는 일:", d["text"] + (f" {d['pct']}%" if "pct" in d else ""))
    elif a.cmd == "rooms":
        for r in store.list_rooms():
            print(r["key"], r["title"], f"안읽음 {r['unread']}", f"결정 {len(r['pending'])}")


if __name__ == "__main__":
    main()
