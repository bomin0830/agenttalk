#!/bin/zsh
# AgentTalk 서버 시작: http://localhost:<port> (config.json port, 기본 4900. AGENTTALK_PORT 가 우선) + 같은 프로세스에서 https PORT+1(state/tls 인증서 있을 때)
D=${0:A:h}
PORT=${AGENTTALK_PORT:-$(cd $D && python3 -c 'import config; print(config.get("port", 4900))')}
PIDF=$D/state/agenttalk-$PORT.pid  # 설치 폴더별(같은 포트를 쓰는 다른 설치와 안 겹치게)
mine() { [[ -f $PIDF ]] && ps -o command= -p $(<$PIDF) 2>/dev/null | grep -qF "$D/server.py"; }  # 이 설치가 띄운 server.py 인지
LOG=${TMPDIR:-/tmp}/agenttalk-$PORT.log
if mine; then echo "이미 실행 중 (pid $(<$PIDF)) http://localhost:$PORT"; exit 0; fi
mkdir -p $D/state
AGENTTALK_QUIET=${AGENTTALK_QUIET:-1} AGENTTALK_PORT=$PORT nohup python3 $D/server.py >> $LOG 2>&1 &
echo $! > $PIDF
sleep 1
if kill -0 $(<$PIDF) 2>/dev/null; then echo "시작함 (pid $(<$PIDF)) http://localhost:$PORT  로그: $LOG"; else echo "시작 실패 — $LOG 확인"; rm -f $PIDF; exit 1; fi
