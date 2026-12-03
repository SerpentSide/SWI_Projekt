#!/bin/bash
# start the API on the isolated test DB; $1 = log file
cd /home/user/swi_projekt
CINEMA_DB=/home/user/c10/run/cinema.sqlite3 nohup .venv/bin/uvicorn cinema.main:app --app-dir src --host 127.0.0.1 --port 8010 >>"$1" 2>&1 &
echo $! > /home/user/c10/run/pid
for i in $(seq 1 50); do curl -s http://127.0.0.1:8010/health >/dev/null && break; sleep 0.2; done
