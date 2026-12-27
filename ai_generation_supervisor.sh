#!/data/data/com.termux/files/usr/bin/bash

set -u

cd "$HOME/ELISHA BOT" || exit 1

PYTHON="$HOME/ELISHA BOT/.venv/bin/python"
ENV_FILE="$HOME/ELISHA BOT/.env"
RUNNER="$HOME/ELISHA BOT/app/services/ai_generation_runner.py"

PID_FILE="$HOME/ELISHA BOT/ai_generation_supervisor.pid"
WORKER_PID_FILE="$HOME/ELISHA BOT/ai_generation_worker.pid"
LOCK_FILE="$HOME/.elisha_ai_generation.lock"
LOG_FILE="$HOME/ELISHA BOT/ai_generation.log"

is_running() {
    [ -f "$PID_FILE" ] || return 1
    local pid
    pid="$(cat "$PID_FILE" 2>/dev/null || true)"
    [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null
}

start_service() {
    if is_running; then
        echo "AI generation service already running: PID $(cat "$PID_FILE")"
        return 0
    fi

    rm -f "$PID_FILE"
    nohup bash "$HOME/ELISHA BOT/ai_generation_supervisor.sh" --run >> "$LOG_FILE" 2>&1 </dev/null &
    echo "AI generation supervisor launching..."

    for _ in $(seq 1 10); do
        sleep 1
        if is_running; then
            echo "AI generation service started: PID $(cat "$PID_FILE")"
            return 0
        fi
    done

    echo "AI service failed to start. Recent log:"
    tail -30 "$LOG_FILE" 2>/dev/null || true
    return 1
}

stop_service() {
    if ! is_running; then
        echo "AI generation service is not running."
        rm -f "$PID_FILE"
        return 0
    fi

    local pid
    pid="$(cat "$PID_FILE")"
    echo "Stopping AI generation service PID=$pid..."
    kill -TERM "$pid" 2>/dev/null || true

    for _ in $(seq 1 15); do
        if ! kill -0 "$pid" 2>/dev/null; then
            rm -f "$PID_FILE"
            echo "AI generation service stopped."
            return 0
        fi
        sleep 1
    done

    echo "Graceful stop timed out; sending SIGKILL."
    kill -KILL "$pid" 2>/dev/null || true
    rm -f "$PID_FILE"
}

show_status() {
    if is_running; then
        echo "AI Generation Supervisor: RUNNING"
        echo "Supervisor PID: $(cat "$PID_FILE")"
    else
        echo "AI Generation Supervisor: STOPPED"
    fi

    if [ -f "$WORKER_PID_FILE" ]; then
        local pid
        pid="$(cat "$WORKER_PID_FILE" 2>/dev/null || true)"
        if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
            echo "AI Worker: RUNNING (PID $pid)"
        else
            echo "AI Worker: STOPPED / stale PID file"
        fi
    else
        echo "AI Worker: STOPPED"
    fi
}

run_service() {
    exec 9>"$LOCK_FILE"
    if ! flock -n 9; then
        echo "Another AI supervisor is already running."
        exit 1
    fi

    echo "$$" > "$PID_FILE"
    local child=""

    shutdown() {
        trap - TERM INT EXIT
        if [ -n "$child" ] && kill -0 "$child" 2>/dev/null; then
            kill -TERM "$child" 2>/dev/null || true
            wait "$child" 2>/dev/null || true
        fi
        rm -f "$WORKER_PID_FILE" "$PID_FILE"
        exit 0
    }

    trap shutdown TERM INT EXIT

    if [ -f "$ENV_FILE" ]; then
        set -a
        . "$ENV_FILE"
        set +a
    fi

    export PYTHONPATH="$HOME/ELISHA BOT${PYTHONPATH:+:$PYTHONPATH}"
    echo "$(date '+%F %T') | AI supervisor started | PID=$$" >> "$LOG_FILE"

    while true; do
        "$PYTHON" "$RUNNER" >> "$LOG_FILE" 2>&1 &
        child=$!
        echo "$child" > "$WORKER_PID_FILE"

        echo "$(date '+%F %T') | AI worker launched | PID=$child" >> "$LOG_FILE"

        wait "$child"
        result=$?

        rm -f "$WORKER_PID_FILE"
        child=""

        echo "$(date '+%F %T') | AI worker exited | code=$result" >> "$LOG_FILE"
        sleep 5
    done
}

case "${1:-status}" in
    start)
        start_service
        ;;
    stop)
        stop_service
        ;;
    restart)
        stop_service
        sleep 2
        start_service
        ;;
    status)
        show_status
        ;;
    --run)
        run_service
        ;;
    *)
        echo "Usage: $0 {start|stop|restart|status}"
        exit 1
        ;;
esac
