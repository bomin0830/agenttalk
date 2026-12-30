#!/bin/zsh
# AgentTalk 서버 시작: http://localhost:<port> (config.json port, 기본 4900. AGENTTALK_PORT 가 우선) + 같은 프로세스에서 https PORT+1(state/tls 인증서 있을 때)
D=${0:A:h}
CFG_PORT=$(cd $D && python3 -c 'import config; print(config.get("port", 4900))')
PORT=${AGENTTALK_PORT:-$CFG_PORT}
# 실제 서버(config 포트)는 부른 셸에 남은 시험용 환경변수를 물려받지 않는다(시험 셸의 AGENTTALK_ROOMS 를 물려받으면 빈 시험 폴더를 봄)
[[ $PORT == $CFG_PORT ]] && unset AGENTTALK_ROOMS AGENTTALK_EVENTS AGENTTALK_TODO_DIR AGENTTALK_FOLLOW AGENTTALK_JIRA AGENTTALK_JIRA_DRYRUN AGENTTALK_JIRA_ENV AGENTTALK_TLS_PORT AGENTTALK_AVATARS AGENTTALK_QUIET AGENTTALK_OPEN_BIN BRIDGE_TO_EVENTS
PIDF=$D/state/agenttalk-$PORT.pid  # 설치 폴더별(같은 포트를 쓰는 다른 설치와 안 겹치게)
mine() { [[ -f $PIDF ]] && ps -o command= -p $(<$PIDF) 2>/dev/null | grep -qF "$D/server.py"; }  # 이 설치가 띄운 server.py 인지
LOG=${TMPDIR:-/tmp}/agenttalk-$PORT.log
if mine; then echo "이미 실행 중 (pid $(<$PIDF)) http://localhost:$PORT"; exit 0; fi
mkdir -p $D/state
AGENTTALK_QUIET=${AGENTTALK_QUIET:-1} AGENTTALK_PORT=$PORT nohup python3 $D/server.py >> $LOG 2>&1 &
echo $! > $PIDF
sleep 1
if kill -0 $(<$PIDF) 2>/dev/null; then echo "시작함 (pid $(<$PIDF)) http://localhost:$PORT  로그: $LOG"; else echo "시작 실패 — $LOG 확인"; rm -f $PIDF; exit 1; fi
