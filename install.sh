#!/bin/bash
# AgentTalk 한 줄 설치(맥):
#   curl -fsSL https://raw.githubusercontent.com/bomin0830/agenttalk/main/install.sh | bash
# 하는 일: Homebrew(없으면)·python3 설치, tmux 는 Claude Code 가 없거나 AGENTTALK_RUNNER=tmux 일 때만 설치(실패해도 계속). 리눅스(WSL2)는 apt 로 미리 설치 → 최신 Release 묶음(agenttalk.tar.gz) 받아 풀기 → config.json(없을 때만) → 서버 켜기 → doctor
# 바꿀 수 있는 값(환경변수): AGENTTALK_DIR(설치 폴더, 기본 ~/agenttalk), AGENTTALK_WORK(작업 폴더, 기본 ~/agenttalk-work),
#   AGENTTALK_PORT(기본 4900, 쓰는 중이면 4910·4920… 중 빈 번호), AGENTTALK_URL(묶음 주소, 시험용),
#   AGENTTALK_RUNNER(auto 기본: Claude Code 가 있으면 창 없이 / tmux: 터미널 화면 방식을 고름 → config.json runner)
set -euo pipefail

REPO=bomin0830/agenttalk
DIR=${AGENTTALK_DIR:-$HOME/agenttalk}
WORK=${AGENTTALK_WORK:-$HOME/agenttalk-work}
URL=${AGENTTALK_URL:-https://github.com/$REPO/releases/latest/download/agenttalk.tar.gz}
RUNNER=${AGENTTALK_RUNNER:-auto}
[[ $RUNNER == auto || $RUNNER == tmux || $RUNNER == stream ]] || { echo "AGENTTALK_RUNNER 는 auto·tmux·stream 중 하나" >&2; exit 1; }
# tmux 가 필요한 때: 직접 골랐거나, Claude Code 가 없을 때(auto 가 tmux 로 감)
has_claude() { command -v claude >/dev/null || [[ -x $HOME/.local/bin/claude || -x $HOME/.claude/local/claude ]]; }
has_codex() { command -v codex >/dev/null || [[ -x $HOME/.local/bin/codex ]]; }
want_tmux() { [[ $RUNNER == tmux ]] || { [[ $RUNNER == auto ]] && ! has_claude; }; }  # Claude Code 가 없으면 Codex(tmux 안)로
say() { printf '\n==> %s\n' "$*"; }
die() { printf '\n❌ %s\n' "$*" >&2; exit 1; }

if [[ -f $DIR/at.py ]]; then
  echo "이미 설치돼 있습니다: $DIR (v$(cat "$DIR/VERSION" 2>/dev/null || echo '?'))"
  echo "새 버전으로 바꾸려면: $DIR/update.sh"
  exit 0
fi
[[ -e $DIR && -n $(ls -A "$DIR" 2>/dev/null) ]] && die "$DIR 폴더가 비어 있지 않습니다. 다른 곳에 깔려면 AGENTTALK_DIR=<폴더> 를 앞에 붙여 다시 실행하세요."

# 1. Homebrew(맥에 프로그램을 까는 도구). 리눅스(WSL2 Ubuntu 등)는 apt 안내만
LINUX=0; [[ $(uname -s) == Linux ]] && LINUX=1
if ((LINUX)); then
  command -v python3 >/dev/null && python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' ||
    die "python3(3.9 이상)이 필요합니다: sudo apt-get update && sudo apt-get install -y python3 tmux 를 실행한 뒤 다시 실행하세요."
  if want_tmux && ! command -v tmux >/dev/null; then echo "참고: tmux 가 필요합니다(터미널 화면 방식): sudo apt-get install -y tmux"; fi
else
if ! command -v brew >/dev/null; then
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [[ -x $b ]] && eval "$("$b" shellenv)" && break; done
fi
need=()
command -v python3 >/dev/null && python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || need+=(python)
want_tmux && ! command -v tmux >/dev/null && need+=(tmux)
if ((${#need[@]})) && ! command -v brew >/dev/null; then
  say "Homebrew 설치 — 맥 비밀번호를 물으면 입력해 주세요(화면에 글자가 안 보여도 입력되고 있습니다)"
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" </dev/tty
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [[ -x $b ]] && eval "$("$b" shellenv)" && break; done
  command -v brew >/dev/null || die "Homebrew 설치를 확인하지 못했습니다. https://brew.sh 안내대로 설치한 뒤 다시 실행하세요."
  echo "참고: 새 터미널에서도 brew 를 쓰려면 Homebrew 설치 끝 「Next steps」의 두 줄을 실행하세요."
fi

# 2. python3(3.9 이상)·tmux(필요할 때만). tmux 는 설치에 실패해도 계속
if ((${#need[@]})); then
  say "설치: ${need[*]}"
  if [[ " ${need[*]} " == *" python "* ]]; then brew install python; fi
  if [[ " ${need[*]} " == *" tmux "* ]]; then
    brew install tmux || echo "참고: tmux 설치 실패 — 나중에 brew install tmux 로 설치하세요."
  fi
fi
fi

# 3. 최신 Release 묶음 받기
say "AgentTalk 받는 중"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
curl -fsSL "$URL" -o "$TMP/agenttalk.tar.gz" || die "받기 실패: $URL (인터넷 연결이나 Release 가 있는지 확인)"
mkdir -p "$TMP/x"
tar -xzf "$TMP/agenttalk.tar.gz" -C "$TMP/x"
[[ -f $TMP/x/agenttalk/at.py ]] || die "묶음 안에 agenttalk/at.py 가 없습니다: $URL"
mkdir -p "$DIR"
cp -R "$TMP/x/agenttalk/." "$DIR/"
echo "설치 폴더: $DIR (v$(cat "$DIR/VERSION"))"

# 4. 설정 파일(있으면 그대로 둠)
if ! has_claude && has_codex; then echo "참고: Claude Code 가 없고 Codex 가 있어 에이전트를 Codex 로(tmux 안에서) 띄웁니다."; fi
if [[ ! -f $DIR/config.json ]]; then
  PORT=${AGENTTALK_PORT:-4900}
  while lsof -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; do PORT=$((PORT + 10)); done
  cat >"$DIR/config.json" <<EOF
{
  "port": $PORT,
  "orca": {"enabled": false},
  "runner": "$RUNNER",
  "workspaces_dir": "$WORK",
  "fixed_rooms": {
    "_master": {"title": "master", "owner": "master", "worktree": "$WORK/master"}
  }
}
EOF
  echo "설정 파일 만듦: $DIR/config.json (포트 $PORT)"
else
  echo "설정 파일 그대로 둠: $DIR/config.json"
fi
PORT=$(cd "$DIR" && python3 -c 'import config; print(config.get("port", 4900))')

# 5. 서버 켜기 → 점검
say "서버 켜기"
"$DIR/start.sh"
say "점검(doctor)"
python3 "$DIR/at.py" doctor || true

cat <<EOF

==> 설치 끝. 사람이 해야 할 것:
  1. 에이전트 CLI 로그인: Claude Code(https://claude.com/claude-code, 터미널에서 claude 를 한 번 실행해 로그인) 또는
     Codex(Claude Code 가 없을 때 자동으로 씀, tmux 필요: https://developers.openai.com/codex 안내대로 설치 뒤 codex login)
  2. master(총괄 비서) 켜기: python3 $DIR/at.py master-start
  3. 브라우저로 열기: http://localhost:$PORT
  4. 다시 점검: python3 $DIR/at.py doctor
  새 버전 받기: $DIR/update.sh   (음성 입력은 기본 설치에 들어 있지 않습니다)
EOF
