#!/bin/bash
# Release 묶음 만들기: ./release.sh 0.2.0 → dist/agenttalk.tar.gz(맥·리눅스) + dist/agenttalk.zip(Windows) (커밋된 파일만, 맨 위 폴더 agenttalk/)
# GitHub Release 는 만들지 않는다. 끝에 사람이 실행할 gh 명령을 출력한다.
# 설치 수 추적: GitHub 는 Release 에 올린 파일(asset)의 내려받기 수만 센다(자동 Source code 묶음은 안 셈).
#   install.sh·update.sh 는 releases/latest/download/agenttalk.tar.gz, install.ps1·update.ps1 은 agenttalk.zip 을 받으므로 이 파일 이름을 바꾸지 않는다.
set -euo pipefail
cd "$(dirname "$0")"

V=${1:-}
[[ $V =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "사용: ./release.sh <버전, 예 0.2.0>" >&2; exit 1; }
[[ $(cat VERSION) == "$V" ]] || { echo "VERSION 파일이 $(cat VERSION) 입니다. 먼저 VERSION 을 $V 로 바꿔 커밋하세요." >&2; exit 1; }
git diff --quiet HEAD -- || { echo "커밋 안 한 변경이 있습니다. 커밋한 뒤 다시 실행하세요." >&2; exit 1; }
git rev-parse -q --verify "refs/tags/v$V" >/dev/null && { echo "태그 v$V 가 이미 있습니다." >&2; exit 1; }
branch=$(git rev-parse --abbrev-ref HEAD)
[[ $branch == main ]] || echo "주의: 지금 브랜치가 $branch 입니다. Release 는 main 에서 만드세요." >&2

mkdir -p dist
git archive --format=tar.gz --prefix=agenttalk/ -o dist/agenttalk.tar.gz HEAD
git archive --format=zip --prefix=agenttalk/ -o dist/agenttalk.zip HEAD
echo "만듦: dist/agenttalk.tar.gz·agenttalk.zip (v$V, $(git rev-parse --short HEAD), $(du -h dist/agenttalk.tar.gz | cut -f1)·$(du -h dist/agenttalk.zip | cut -f1))"
cat <<EOF

main 에 머지한 뒤 main 에서 이 스크립트를 실행했다면, 아래 명령으로 Release 를 올리세요:
  gh release create v$V dist/agenttalk.tar.gz dist/agenttalk.zip --repo bomin0830/agenttalk --target main --title v$V --generate-notes
설치 수 보기:
  gh api repos/bomin0830/agenttalk/releases --jq '.[] | "\(.tag_name) \(.assets[] | select(.name=="agenttalk.tar.gz" or .name=="agenttalk.zip") | "\(.name) \(.download_count)")"'
EOF
