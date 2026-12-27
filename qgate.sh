#!/usr/bin/env bash
set -e
BOT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$BOT_DIR"
PID_FILE="$BOT_DIR/data/qgate.pid"
LOG_FILE="$BOT_DIR/qb_quarantine_gate.log"
mkdir -p "$BOT_DIR/data"

is_running() {
    if [ -f "$PID_FILE" ]; then
        pid=$(cat "$PID_FILE" 2>/dev/null || true)
        if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
            return 0
        fi
    fi
    return 1
}

case "${1:-status}" in
    start)
        if is_running; then
            echo "🟢 Quarantine Gate already running (PID $(cat "$PID_FILE"))"
        else
            nohup python3 "$BOT_DIR/qb_quarantine_gate.py" run --workers 2 --watch >> "$LOG_FILE" 2>&1 &
            echo $! > "$PID_FILE"
            sleep 1
            echo "🚀 Started Quarantine Zero-Error Gate (PID $(cat "$PID_FILE"))"
        fi
        ;;
    stop)
        if is_running; then
            pid=$(cat "$PID_FILE")
            kill "$pid" 2>/dev/null || true
            sleep 1
            rm -f "$PID_FILE"
            echo "🛑 Stopped Quarantine Gate (PID $pid)"
        else
            pkill -f "qb_quarantine_gate.py" 2>/dev/null || true
            rm -f "$PID_FILE"
            echo "ℹ️ Quarantine Gate is not running."
        fi
        ;;
    restart)
        bash "$0" stop
        bash "$0" start
        ;;
    logs)
        tail -n 35 "$LOG_FILE" 2>/dev/null || echo "No logs yet."
        ;;
    status|*)
        if is_running; then
            echo "🟢 Worker Status: RUNNING (PID $(cat "$PID_FILE"))"
        else
            echo "🔴 Worker Status: STOPPED (run: bash qgate.sh start)"
        fi
        python3 "$BOT_DIR/qb_quarantine_gate.py" status
        ;;
esac
