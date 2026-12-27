#!/data/data/com.termux/files/usr/bin/bash
cd "$HOME/ELISHA BOT" || exit 1

exec 9>"$HOME/.elisha_ai_guard.lock"
flock -n 9 || exit 0

command -v termux-wake-lock >/dev/null 2>&1 && termux-wake-lock

echo "$(date) | AI watchdog started" >> ai_guard.log

while true; do
    if ! bash ai_generation_supervisor.sh status 2>/dev/null | grep -q "AI Generation Supervisor: RUNNING"; then
        echo "$(date) | Supervisor missing; restarting" >> ai_guard.log
        bash ai_generation_supervisor.sh start >> ai_guard.log 2>&1
    fi
    sleep 15
done
