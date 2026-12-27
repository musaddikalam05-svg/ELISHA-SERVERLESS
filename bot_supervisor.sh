#!/data/data/com.termux/files/usr/bin/bash

# v38 Tunnel Mode Awareness: if quick tunnel URL file exists, tunnel URL is managed by v38 switcher
V38_QUICK_FILE="$HOME/ELISHA BOT/data/v38_quick_tunnel_url.txt"

set -u

cd "$HOME/ELISHA BOT" || exit 1

termux-wake-lock 2>/dev/null || true

ELISHA_PYTHON="$HOME/ELISHA BOT/.venv/bin/python"
BOT_SCRIPT="$HOME/ELISHA BOT/bot.py"
ENV_FILE="$HOME/ELISHA BOT/.env"

SUPERVISOR_LOG="$HOME/ELISHA BOT/supervisor.log"
BOT_LOG="$HOME/ELISHA BOT/bot.log"

LOCK_FILE="$HOME/.elisha_supervisor.lock"
PID_FILE="$HOME/ELISHA BOT/supervisor.pid"

# ELISHA_CF_TUNNEL_V1
CF_TUNNEL_NAME="elisha-app"
CF_TUNNEL_URL="https://app.elishaacademy.dpdns.org"
CF_TUNNEL_LOG="$HOME/ELISHA BOT/miniapp_tunnel.log"
CF_TUNNEL_CONFIG="$HOME/.cloudflared/config.yml"

# ============================================================
# ELSH SUPERVISOR V2
#
# Goals:
#   1. Never allow duplicate bot processes.
#   2. Detect orphaned bot processes globally.
#   3. Keep Python flock protection untouched.
#   4. Make stop/restart independent of PPID.
#   5. Wait for process + lock release before restarting.
# ============================================================

# ------------------------------------------------
# Load .env
# ------------------------------------------------
if [ -f "$ENV_FILE" ]; then
    set -a
    . "$ENV_FILE"
    set +a
fi


# ------------------------------------------------
# Logging helper
# ------------------------------------------------
log() {
    echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$SUPERVISOR_LOG"
}


# Keep bot.log from growing without a bound. Rotate only before a new bot launch.
rotate_bot_log_if_needed() {
    local max_bytes=20971520
    local size=0

    [ -f "$BOT_LOG" ] || return 0
    size="$(wc -c < "$BOT_LOG" 2>/dev/null | tr -d '[:space:]')"
    case "$size" in
        ''|*[!0-9]*) return 0 ;;
    esac

    if [ "$size" -ge "$max_bytes" ]; then
        rm -f "$BOT_LOG.2"
        [ ! -f "$BOT_LOG.1" ] || mv -f "$BOT_LOG.1" "$BOT_LOG.2"
        mv -f "$BOT_LOG" "$BOT_LOG.1" || return 1
        : > "$BOT_LOG"
        log "Rotated bot.log at ${size} bytes; retained bot.log.1 and bot.log.2."
    fi
}


# ------------------------------------------------
# Supervisor PID
# ------------------------------------------------
get_supervisor_pid() {
    if [ -f "$PID_FILE" ]; then
        cat "$PID_FILE" 2>/dev/null || true
    fi
}


is_supervisor_running() {
    local pid
    pid="$(get_supervisor_pid)"

    [ -n "$pid" ] || return 1

    kill -0 "$pid" 2>/dev/null
}


# ------------------------------------------------
# GLOBAL BOT PID DETECTION
#
# IMPORTANT:
# Do NOT use pgrep -P supervisor_pid.
#
# The bot can temporarily become orphaned / re-parented.
# We therefore identify the actual production bot command.
# ------------------------------------------------
get_bot_pids() {
    local bot_real="$BOT_SCRIPT"

    [ -f "$bot_real" ] || return 0

    ps -ef 2>/dev/null |
    awk -v bot="$bot_real" '
        NR > 1 && index($0, bot) && $0 !~ /awk/ {
            pid = $2
            if (pid ~ /^[0-9]+$/) print pid
        }
    '
}


is_bot_running() {
    [ -n "$(get_bot_pids)" ]
}


# ------------------------------------------------
# WAIT UNTIL BOT IS COMPLETELY GONE
# ------------------------------------------------
wait_for_bot_exit() {
    local timeout="${1:-15}"
    local i=0

    while [ "$i" -lt "$timeout" ]; do
        if ! is_bot_running; then
            return 0
        fi

        sleep 1
        i=$((i + 1))
    done

    return 1
}


# ------------------------------------------------
# STOP ALL BOT INSTANCES
# ------------------------------------------------
stop_bot() {
    local pids

    pids="$(get_bot_pids)"

    if [ -z "$pids" ]; then
        echo "ℹ️ Elisha bot is not running."
        return 0
    fi

    echo "🛑 Stopping Elisha bot PID(s): $pids"
    log "Stopping bot PID(s): $pids"

    # Graceful termination first.
    kill $pids 2>/dev/null || true

    if wait_for_bot_exit 15; then
        echo "✅ Elisha bot stopped."
        log "Bot stopped gracefully."
        return 0
    fi

    echo "⚠️ Bot did not stop gracefully. Sending SIGKILL..."
    log "Bot did not stop gracefully; sending SIGKILL."

    pids="$(get_bot_pids)"

    if [ -n "$pids" ]; then
        kill -9 $pids 2>/dev/null || true
    fi

    if wait_for_bot_exit 10; then
        echo "✅ Elisha bot force-stopped."
        log "Bot force-stopped successfully."
        return 0
    fi

    echo "❌ Failed to stop Elisha bot."
    log "ERROR: Failed to stop bot after SIGKILL."

    return 1
}


# ------------------------------------------------
# START SUPERVISOR
# ------------------------------------------------
start_supervisor() {

    if is_supervisor_running; then
        echo "ℹ️ Elisha supervisor already running. PID=$(get_supervisor_pid)"
        return 0
    fi

    # ------------------------------------------------
    # V2 SAFETY:
    # If a bot exists without a supervisor, it is an
    # orphan/manual instance. Remove it before creating
    # a supervised instance.
    # ------------------------------------------------
    local existing_bot_pids
    existing_bot_pids="$(get_bot_pids)"

    if [ -n "$existing_bot_pids" ]; then
        echo "⚠️ Existing bot instance detected: $existing_bot_pids"
        echo "🧹 Cleaning orphan/manual bot before supervisor start..."

        stop_bot || {
            echo "❌ Cannot safely start supervisor while bot is alive."
            return 1
        }

        sleep 2
    fi

    # Remove stale PID file only if its PID is dead.
    if [ -f "$PID_FILE" ]; then
        local old_pid
        old_pid="$(cat "$PID_FILE" 2>/dev/null || true)"

        if [ -z "$old_pid" ] || ! kill -0 "$old_pid" 2>/dev/null; then
            rm -f "$PID_FILE"
        fi
    fi

    # ------------------------------------------------
    # Start detached supervisor.
    # ------------------------------------------------
    nohup "$HOME/ELISHA BOT/bot_supervisor.sh" --run \
        >> "$SUPERVISOR_LOG" 2>&1 &

    local attempts=0
    local actual_pid=""

    while [ "$attempts" -lt 20 ]; do

        actual_pid="$(get_supervisor_pid)"

        if [ -n "$actual_pid" ] &&
           kill -0 "$actual_pid" 2>/dev/null; then

            echo "✅ Elisha supervisor started. PID=$actual_pid"
            return 0
        fi

        attempts=$((attempts + 1))
        sleep 0.5
    done

    echo "❌ Supervisor failed to start after 10 seconds."

    echo "----- Supervisor diagnostic -----"
    tail -n 30 "$SUPERVISOR_LOG" 2>/dev/null || true
    echo "---------------------------------"

    return 1
}


# ------------------------------------------------
# STOP SUPERVISOR
# ------------------------------------------------
stop_supervisor() {
    local pid
    pid="$(get_supervisor_pid)"

    if [ -z "$pid" ]; then
        echo "ℹ️ No supervisor PID file found."
        return 0
    fi

    if ! kill -0 "$pid" 2>/dev/null; then
        echo "ℹ️ Supervisor PID $pid is not running."
        rm -f "$PID_FILE"
        return 0
    fi

    echo "🛑 Stopping supervisor PID=$pid"
    log "Stopping supervisor PID=$pid"

    kill "$pid" 2>/dev/null || true

    for _ in $(seq 1 10); do
        sleep 1

        if ! kill -0 "$pid" 2>/dev/null; then
            rm -f "$PID_FILE"
            echo "✅ Supervisor stopped."
            log "Supervisor stopped gracefully."
            return 0
        fi
    done

    echo "⚠️ Supervisor did not stop gracefully. Sending SIGKILL..."
    log "Supervisor did not stop gracefully; sending SIGKILL."

    kill -9 "$pid" 2>/dev/null || true

    rm -f "$PID_FILE"

    echo "✅ Supervisor force-stopped."
    log "Supervisor force-stopped."
}


# ------------------------------------------------
# STATUS
# ------------------------------------------------
status() {
    echo "===== ELSH SUPERVISOR V2 STATUS ====="

    local spid
    spid="$(get_supervisor_pid)"

    if [ -n "$spid" ] && kill -0 "$spid" 2>/dev/null; then
        echo "🟢 Supervisor: RUNNING (PID $spid)"
    else
        echo "🔴 Supervisor: STOPPED"
    fi

    local bpids
    bpids="$(get_bot_pids)"

    if [ -n "$bpids" ]; then
        echo "🟢 Bot: RUNNING"

        echo "$bpids" |
        while read -r pid; do
            [ -n "$pid" ] && echo "   PID: $pid"
        done
    else
        echo "🔴 Bot: STOPPED"
    fi

    echo
    echo "Supervisor PID file:"

    if [ -f "$PID_FILE" ]; then
        echo "   $PID_FILE -> $(cat "$PID_FILE")"
    else
        echo "   missing"
    fi

    echo
    local tpids
    tpids="$(get_tunnel_pids)"
    if [ -n "$tpids" ]; then
        echo "🟢 Tunnel ($CF_TUNNEL_NAME): RUNNING ($CF_TUNNEL_URL)"
        echo "$tpids" | while read -r tpid; do
            [ -n "$tpid" ] && echo "   PID: $tpid"
        done
    else
        echo "🔴 Tunnel ($CF_TUNNEL_NAME): STOPPED"
    fi

    echo
    echo "Bot lock:"
    if [ -f "$HOME/.elisha_bot.lock" ]; then
        echo "   $HOME/.elisha_bot.lock exists"
    else
        echo "   missing"
    fi
}


# ------------------------------------------------
# OWNER ALERT
# ------------------------------------------------
send_owner_alert() {
    local message="$1"
    local owner_id="${OWNER_ID:-}"

    if [ -z "${BOT_TOKEN:-}" ]; then
        log "BOT_TOKEN missing; owner alert skipped."
        return 0
    fi

    if [ -z "$owner_id" ]; then
        log "OWNER_ID missing; owner alert skipped."
        return 0
    fi

    "$ELISHA_PYTHON" - "$owner_id" "$message" \
        >> "$BOT_LOG" 2>&1 <<'PY'
import asyncio
import os
import sys
from telegram import Bot

async def main():
    owner_id = int(sys.argv[1])
    message = sys.argv[2]
    token = os.environ.get("BOT_TOKEN")

    if not token:
        return

    async with Bot(token=token) as bot:
        await bot.send_message(
            chat_id=owner_id,
            text=message,
        )

asyncio.run(main())
PY
}


# ------------------------------------------------
# SUPERVISOR MAIN LOOP
# ------------------------------------------------
run_supervisor() {

    # Supervisor-level flock.
    exec 9>"$LOCK_FILE"

    if ! flock -n 9 2>/dev/null; then
        log "Another supervisor is already running."
        exit 1
    fi

    echo "$$" > "$PID_FILE"

    trap 'rm -f "$PID_FILE"; exit 0' INT TERM EXIT

    log "Elisha Auto-Heal Supervisor V2 started. PID=$$"

    RESTART_COUNT=0
    RAPID_FAILURES=0

    while true; do

        START_TIME=$(date +%s)

        # ------------------------------------------------
        # NEVER start another bot if one already exists.
        # ------------------------------------------------
        existing_bot_pids="$(get_bot_pids)"

        if [ -n "$existing_bot_pids" ]; then
            log "Existing bot detected before launch: PID(s)=$existing_bot_pids"

            # This should normally only happen during recovery.
            # Do not create a duplicate process.
            log "Skipping duplicate launch. Waiting 10s."

            sleep 10
            continue
        fi


        # Keep independent AI Question Engine runner alive
        if ! ps -ef 2>/dev/null | awk '/ai_generation_runner/ && !/awk/ {found=1} END{exit !found}'; then
            # V39_LEGACY_AI_RUNNER_DISABLED: Replaced by Unified Master Quiz Engine v39.0
    # nohup "$ELISHA_PYTHON" -m app.services.ai_generation_runner 9>&- >> "$HOME/ELISHA BOT/ai_engine.log" 2>&1 &
            sleep 1
            RPID="$(ps -ef 2>/dev/null | awk '/ai_generation_runner/ && !/awk/ {print $2; exit}')"
            [ -n "$RPID" ] && printf "%s\n" "$RPID" > "$HOME/ELISHA BOT/ai_generation_worker.pid"
        fi

        # Keep permanent Cloudflare Named Tunnel alive
        if [ -f "$CF_TUNNEL_CONFIG" ] && [ -z "$(get_tunnel_pids)" ]; then
            rotate_tunnel_log_if_needed
            nohup cloudflared tunnel --no-autoupdate run "$CF_TUNNEL_NAME" 9>&- >> "$CF_TUNNEL_LOG" 2>&1 &
            log "Auto-started Cloudflare tunnel ($CF_TUNNEL_NAME) from supervisor loop."
        fi

        rotate_bot_log_if_needed || log "WARNING: bot.log rotation failed; continuing startup."
        log "Starting Elisha. Restart count=$RESTART_COUNT"

        "$ELISHA_PYTHON" "$BOT_SCRIPT" 9>&- \
            >> "$BOT_LOG" 2>&1

        EXIT_CODE=$?

        END_TIME=$(date +%s)
        RUNTIME=$((END_TIME - START_TIME))

        log "Elisha exited. code=$EXIT_CODE runtime=${RUNTIME}s"

        # ------------------------------------------------
        # NORMAL EXIT
        # ------------------------------------------------
        if [ "$EXIT_CODE" -eq 0 ]; then

            RAPID_FAILURES=0

            log "Bot exited normally. Restarting in 10s."

            sleep 10
            continue
        fi

        # ------------------------------------------------
        # CRASH / LOCK / STARTUP FAILURE
        # ------------------------------------------------
        RESTART_COUNT=$((RESTART_COUNT + 1))

        if [ "$RUNTIME" -lt 15 ]; then

            RAPID_FAILURES=$((RAPID_FAILURES + 1))

            case "$RAPID_FAILURES" in
                1) WAIT_TIME=30 ;;
                2) WAIT_TIME=45 ;;
                3) WAIT_TIME=60 ;;
                4) WAIT_TIME=90 ;;
                *) WAIT_TIME=120 ;;
            esac

        else

            RAPID_FAILURES=0
            WAIT_TIME=10

        fi

        log "Crash detected (code=$EXIT_CODE, runtime=${RUNTIME}s). Restarting in ${WAIT_TIME}s. Rapid failures=${RAPID_FAILURES}."

        CRASH_TIME="$(date '+%d %b %Y %I:%M %p')"
        send_owner_alert "⚠️ ELISHA CRASHED

🔴 Unexpected process exit.
🔢 Exit code: $EXIT_CODE
⏱️ Runtime: ${RUNTIME}s
🔄 Automatic restart in ${WAIT_TIME}s.
🕒 $CRASH_TIME" || true

        sleep "$WAIT_TIME" 9>&-
    done
}


# ------------------------------------------------
# COMMAND ROUTER
# ------------------------------------------------
# ------------------------------------------------
# CLOUDFLARE NAMED TUNNEL (elisha-app)
# ------------------------------------------------
rotate_tunnel_log_if_needed() {
    local max_bytes=10485760
    local size=0
    [ -f "$CF_TUNNEL_LOG" ] || return 0
    size="$(wc -c < "$CF_TUNNEL_LOG" 2>/dev/null | tr -d '[:space:]')"
    case "$size" in
        ''|*[!0-9]*) return 0 ;;
    esac
    if [ "$size" -ge "$max_bytes" ]; then
        mv -f "$CF_TUNNEL_LOG" "$CF_TUNNEL_LOG.1" 2>/dev/null || true
        : > "$CF_TUNNEL_LOG"
    fi
}

get_tunnel_pids() {
    ps -ef 2>/dev/null | awk -v name="$CF_TUNNEL_NAME" '
        NR > 1 && /cloudflared/ && index($0, name) && $0 !~ /awk/ {
            if ($2 ~ /^[0-9]+$/) print $2
        }
    '
}

start_tunnel_clean() {
    if ! command -v cloudflared >/dev/null 2>&1; then
        echo "⚠️ cloudflared binary not found; skipping tunnel."
        return 0
    fi
    if [ ! -f "$CF_TUNNEL_CONFIG" ]; then
        echo "⚠️ $CF_TUNNEL_CONFIG missing; skipping tunnel."
        return 0
    fi

    # Clean any old temporary trycloudflare quick-tunnel if lingering
    pkill -f "cloudflared.*--url http://127.0.0.1:8088" 2>/dev/null || true

    local tpids
    tpids="$(get_tunnel_pids)"
    if [ -n "$tpids" ]; then
        echo "✅ Cloudflare tunnel ($CF_TUNNEL_NAME) already running. PID(s): $tpids"
        return 0
    fi

    rotate_tunnel_log_if_needed
    nohup cloudflared tunnel --no-autoupdate run "$CF_TUNNEL_NAME" 9>&-         >> "$CF_TUNNEL_LOG" 2>&1 &
    sleep 2

    tpids="$(get_tunnel_pids)"
    if [ -n "$tpids" ]; then
        echo "✅ Cloudflare tunnel ($CF_TUNNEL_NAME) started. PID=$tpids ($CF_TUNNEL_URL)"
        log "Cloudflare tunnel ($CF_TUNNEL_NAME) started. PID=$tpids"
        return 0
    fi

    echo "❌ Cloudflare tunnel ($CF_TUNNEL_NAME) failed to start. Check miniapp_tunnel.log"
    log "ERROR: Cloudflare tunnel ($CF_TUNNEL_NAME) failed to start."
    return 1
}

stop_tunnel_clean() {
    local tpids
    tpids="$(get_tunnel_pids)"
    if [ -z "$tpids" ]; then
        echo "ℹ️ Cloudflare tunnel ($CF_TUNNEL_NAME) is not running."
        return 0
    fi
    echo "🛑 Stopping Cloudflare tunnel ($CF_TUNNEL_NAME) PID(s): $tpids"
    kill $tpids 2>/dev/null || true
    sleep 2
    tpids="$(get_tunnel_pids)"
    if [ -n "$tpids" ]; then
        kill -9 $tpids 2>/dev/null || true
    fi
    echo "✅ Cloudflare tunnel stopped."
    log "Cloudflare tunnel ($CF_TUNNEL_NAME) stopped."
}

# ELISHA_SYNC_AI_GEN_V2
AI_GEN_SUP="$HOME/ELISHA BOT/ai_generation_supervisor.sh"

stop_ai_gen_clean() {
    [ -f "$AI_GEN_SUP" ] || return 0
    bash "$AI_GEN_SUP" stop 2>/dev/null || true
    sleep 1
    local pids p
    pids="$(pgrep -f "ai_generation_supervisor\.sh --run|app/services/ai_generation_runner\.py" 2>/dev/null || true)"
    if [ -n "$pids" ]; then
        kill $pids 2>/dev/null || true
        sleep 2
        for p in $pids; do
            kill -0 "$p" 2>/dev/null && kill -9 "$p" 2>/dev/null || true
        done
    fi
}

start_ai_gen_clean() {
    [ -f "$AI_GEN_SUP" ] || return 0
    local sup_pid wrk_pid
    sup_pid="$(pgrep -f "ai_generation_supervisor\.sh --run" 2>/dev/null || true)"
    wrk_pid="$(pgrep -f "app/services/ai_generation_runner\.py" 2>/dev/null || true)"
    if [ -n "$sup_pid" ] && [ -n "$wrk_pid" ]; then
        echo "✅ AI generation service already running (Supervisor: $sup_pid | Worker: $wrk_pid)"
        return 0
    fi
    if [ -n "$sup_pid" ] || [ -n "$wrk_pid" ]; then
        echo "🧹 Cleaning stale AI generation process..."
        stop_ai_gen_clean
        sleep 1
    fi
    echo "🚀 Starting AI generation service..."
    bash "$AI_GEN_SUP" start || true
}

restart_ai_gen_clean() {
    [ -f "$AI_GEN_SUP" ] || return 0
    echo "🔄 Restarting AI generation service cleanly..."
    stop_ai_gen_clean
    sleep 2
    bash "$AI_GEN_SUP" start || true
}

case "${1:-status}" in

    start)
        start_supervisor
        sleep 2
        start_ai_gen_clean
        start_tunnel_clean
        ;;

    stop)
        WAS_RUNNING="$(get_bot_pids)"
        stop_bot
        STOP_RESULT=$?
        stop_supervisor
        stop_tunnel_clean
        if [ -n "$WAS_RUNNING" ] && [ "$STOP_RESULT" -eq 0 ]; then
            send_owner_alert "🔴 ELISHA IS OFFLINE!

🛑 Bot stopped through the supervisor.
📴 Status: OFFLINE" || true
        fi
        ;;

    restart)
        touch "$HOME/ELISHA BOT/.restart_pending"

        stop_bot
        STOP_RESULT=$?
        if [ "$STOP_RESULT" -ne 0 ]; then
            echo "❌ Bot did not stop safely; restart aborted."
            exit 1
        fi

        stop_supervisor
        sleep 3

        if is_bot_running; then
            echo "❌ Bot is still alive after restart cleanup."
            echo "❌ Restart aborted to prevent duplicate instance."
            exit 1
        fi

        start_supervisor
        sleep 2
        restart_ai_gen_clean
        start_tunnel_clean
        sleep 2
        ;;

    status)
        status
        if [ -f "$AI_GEN_SUP" ]; then
            echo ""
            bash "$AI_GEN_SUP" status || true
        fi
        ;;

    --run)
        run_supervisor
        ;;

    *)
        echo "Usage: $0 {start|stop|restart|status}"
        exit 1
        ;;

esac
