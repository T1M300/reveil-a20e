#!/data/data/com.termux/files/usr/bin/bash
# Lance le réveil et le met à jour tout seul depuis GitHub (vérifie toutes les 5 min).
# Relance aussi le réveil s'il plante.
termux-wake-lock
cd "$(dirname "$0")"

while true; do
  python reveil.py >> reveil.log 2>&1 &
  PID=$!
  while kill -0 "$PID" 2>/dev/null; do
    sleep 300
    if git fetch -q 2>/dev/null && [ "$(git rev-parse HEAD)" != "$(git rev-parse '@{u}')" ]; then
      git pull -q && echo "$(date) mise à jour $(git log -1 --format=%h)" >> reveil.log
      kill "$PID"
    fi
  done
  sleep 10
done
