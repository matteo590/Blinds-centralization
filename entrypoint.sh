#!/bin/bash
set -e

(
  while true; do
    socat pty,link=/tmp/ttyMEGA,raw,echo=0 "tcp:${MEGA_BRIDGE}"
    echo "[entrypoint] socat caduto, riconnessione tra 5s..."
    sleep 5
  done
) &

for i in $(seq 1 30); do
  [ -e /tmp/ttyMEGA ] && break
  sleep 1
done

if [ ! -e /tmp/ttyMEGA ]; then
  echo "[entrypoint] ATTENZIONE: /tmp/ttyMEGA non creata, bridge irraggiungibile?"
fi

exec python3 main.py