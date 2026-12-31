#!/bin/bash
# AgentTalk 업데이트: 설치 폴더의 VERSION 과 GitHub 최신 Release 를 비교해 새 버전이면 묶음을 받아 코드만 바꾼다.
# 그대로 두는 것: config.json, 데이터(docs/ 의 방 대화·문서, state/, handoffs/, models/, 로그), 고친 rules/*.md(새 판은 .new 로 옆에 둠)
# 서버가 켜져 있었으면 껐다가 다시 켠다. 사용: ~/agenttalk/update.sh
# 시험용 환경변수: AGENTTALK_UPDATE_API(최신 Release JSON 주소), AGENTTALK_URL(묶음 주소)
set -euo pipefail

REPO=bomin0830/agenttalk
DIR=$(cd "$(dirname "$0")" && pwd)
API=${AGENTTALK_UPDATE_API:-https://api.github.com/repos/$REPO/releases/latest}
URL=${AGENTTALK_URL:-https://github.com/$REPO/releases/latest/download/agenttalk.tar.gz}
die() { printf '❌ %s\n' "$*" >&2; exit 1; }

cur=$(cat "$DIR/VERSION" 2>/dev/null || echo 0.0.0)
latest=$(curl -fsSL -H 'Accept: application/vnd.github+json' "$API" 2>/dev/null |
  python3 -c 'import json, sys; print(json.load(sys.stdin)["tag_name"].lstrip("v"))' 2>/dev/null) ||
  die "최신 버전을 확인하지 못했습니다(인터넷 연결 또는 아직 Release 없음)."
newer=$(python3 -c 'import re, sys; v = lambda s: tuple(map(int, re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", s).groups())); print(int(v(sys.argv[2]) > v(sys.argv[1])))' "$cur" "$latest") ||
  die "버전 형식을 읽지 못했습니다: 지금 $cur, 최신 $latest"
if [[ $newer != 1 ]]; then echo "이미 최신입니다 (v$cur)"; exit 0; fi

echo "==> v$cur → v$latest 받는 중"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
curl -fsSL "$URL" -o "$TMP/agenttalk.tar.gz" || die "받기 실패: $URL"
mkdir -p "$TMP/x"
tar -xzf "$TMP/agenttalk.tar.gz" -C "$TMP/x"
NEW=$TMP/x/agenttalk
[[ -f $NEW/at.py && -f $NEW/VERSION ]] || die "묶음이 올바르지 않습니다: $URL"
rm -f "$NEW/config.json"  # 묶음에 없지만 혹시 있어도 사용자 설정을 덮지 않게

# 사용자가 고친 규칙 파일은 남기고 새 판은 .new 로
for f in "$NEW"/rules/*.md; do
  [[ -f $f ]] || continue
  mine=$DIR/rules/$(basename "$f")
  if [[ -f $mine ]] && ! cmp -s "$f" "$mine"; then
    mv "$f" "$mine.new"
    echo "규칙 파일은 그대로 둠: $mine (새 판: $mine.new — 비교해서 필요하면 옮기세요)"
  fi
done

out=$("$DIR/stop.sh" 2>&1 || true)
was_running=0; [[ $out == 멈춤* ]] && was_running=1
# 묶음 안의 파일만 덮어씀(그 밖의 파일·폴더는 손대지 않음)
(cd "$NEW" && tar -cf - .) | (cd "$DIR" && tar -xf -)
echo "바꿈: v$(cat "$DIR/VERSION") ($DIR)"
if ((was_running)); then "$DIR/start.sh"; fi
echo "master 가 켜져 있으면 다음 명령부터 새 코드를 씁니다. 점검: python3 $DIR/at.py doctor"
