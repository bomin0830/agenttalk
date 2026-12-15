#!/bin/zsh
D=${0:A:h}
PORT=${AGENTTALK_PORT:-$(cd $D && python3 -c 'import config; print(config.get("port", 4900))')}
PIDF=$D/state/agenttalk-$PORT.pid  # 설치 폴더별(같은 포트를 쓰는 다른 설치와 안 겹치게)
mine() { [[ -f $PIDF ]] && ps -o command= -p $(<$PIDF) 2>/dev/null | grep -qF "$D/server.py"; }  # 이 설치가 띄운 server.py 인지
if mine && kill $(<$PIDF) 2>/dev/null; then echo "멈춤 (pid $(<$PIDF))"; else echo "실행 중 아님"; fi
rm -f $PIDF
