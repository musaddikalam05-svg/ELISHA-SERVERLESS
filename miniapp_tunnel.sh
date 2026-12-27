#!/usr/bin/env bash
set -euo pipefail

BOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$BOT_DIR/data/miniapp_tunnel.pid"
LOG_FILE="$BOT_DIR/data/miniapp_tunnel.log"
URL_FILE="$BOT_DIR/data/miniapp_public_url.txt"
PORT="${MINIAPP_PORT:-8088}"

mkdir -p "$BOT_DIR/data"

sync_telegram_menu() {
  local url="$1"
  local tok=""
  if [ -f "$BOT_DIR/.env" ]; then
    tok="$(grep -E '^BOT_TOKEN=' "$BOT_DIR/.env" | head -n1 | cut -d'=' -f2- | tr -d '"' | tr -d "'" | tr -d '\r')"
  fi
  if [ -n "$tok" ] && [ -n "$url" ]; then
    curl -sS -X POST "https://api.telegram.org/bot${tok}/setChatMenuButton" \
      -H "Content-Type: application/json" \
      -d "{\"menu_button\":{\"type\":\"web_app\",\"text\":\"✨ELISHA ACADEMY\",\"web_app\":{\"url\":\"${url}\"}}}" >/dev/null 2>&1 || true
  fi
}

stop_tunnel() {
  if [ -f "$PID_FILE" ]; then
    local pid
    pid="$(cat "$PID_FILE" 2>/dev/null || true)"
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      sleep 1
    fi
    rm -f "$PID_FILE"
  fi
  pkill -f "cloudflared tunnel --url http://127.0.0.1:${PORT}" 2>/dev/null || true
}

start_tunnel() {
  if ! command -v cloudflared >/dev/null 2>&1; then
    echo "❌ cloudflared not found. Install in Termux: pkg install cloudflared"
    exit 1
  fi
  stop_tunnel
  : > "$LOG_FILE"
  nohup cloudflared tunnel --url "http://127.0.0.1:${PORT}" --no-autoupdate > "$LOG_FILE" 2>&1 &
  echo $! > "$PID_FILE"

  echo "⏳ Waiting for Cloudflare HTTPS URL..."
  local url=""
  for _ in $(seq 1 25); do
    url="$(grep -oE 'https://[a-zA-Z0-9.-]+\.trycloudflare\.com' "$LOG_FILE" | head -n1 || true)"
    if [ -n "$url" ]; then
      break
    fi
    sleep 1
  done

  if [ -n "$url" ]; then
    echo "$url" > "$URL_FILE"
    sync_telegram_menu "$url"
    echo "✅ ELISHA Mini App HTTPS URL LIVE: $url"
    echo "✅ Saved to data/miniapp_public_url.txt & synced Telegram Menu Button!"
  else
    echo "⚠️ Tunnel started (PID $(cat "$PID_FILE")), still negotiating URL. Check: tail -n 20 $LOG_FILE"
  fi
}

status_tunnel() {
  if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    echo "🟢 Mini App Tunnel RUNNING (PID $(cat "$PID_FILE"))"
    [ -f "$URL_FILE" ] && echo "🔗 Live URL: $(cat "$URL_FILE")"
  else
    echo "🔴 Mini App Tunnel STOPPED"
  fi
}

case "${1:-start}" in
  start) start_tunnel ;;
  stop) stop_tunnel; echo "🛑 Mini App Tunnel stopped." ;;
  restart) start_tunnel ;;
  status) status_tunnel ;;
  *) echo "Usage: bash miniapp_tunnel.sh {start|stop|restart|status}" ;;
esac
