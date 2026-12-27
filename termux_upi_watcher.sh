#!/data/data/com.termux/files/usr/bin/bash
set -u
WEBHOOK_URL="${1:-http://127.0.0.1:8088/api/v24/pay/upi_webhook}"
WEBHOOK_KEY="${2:-}"
if [ -z "$WEBHOOK_KEY" ]; then
  echo "Usage: bash termux_upi_watcher.sh "http://127.0.0.1:8088/api/v24/pay/upi_webhook" "YOUR_WEBHOOK_KEY""
  exit 1
fi
SEEN_FILE="$HOME/.elisha_upi_seen_v25.log"
touch "$SEEN_FILE"
echo "📱 [ELISHA UPI Watcher v25] Monitoring Android UPI Notifications + Bank SMS -> $WEBHOOK_URL"
while true; do
  python3 - "$WEBHOOK_URL" "$WEBHOOK_KEY" "$SEEN_FILE" <<'PY'
import json, shutil, subprocess, sys, urllib.request
url, key, seen_f = sys.argv[1], sys.argv[2], sys.argv[3]
seen = set(open(seen_f, encoding="utf-8", errors="ignore").read().splitlines())
events = []
if shutil.which("termux-notification-list"):
    try:
        raw = subprocess.check_output(["termux-notification-list"], text=True, timeout=5)
        for n in json.loads(raw or "[]"):
            pkg = str(n.get("packageName") or "").lower()
            title = str(n.get("title") or "")
            content = str(n.get("content") or "")
            full = f"{title} {content}".strip()
            nid = f"N|{pkg}|{n.get('when','')}|{full[:80]}"
            upi_pkgs = ("gpay", "paisa", "phonepe", "paytm", "bhim", "bharatpe", "amazon", "cred", "bank", "sbi", "hdfc", "icici", "axis", "kotak", "sms", "messaging")
            if any(p in pkg for p in upi_pkgs) and any(k in full.lower() for k in ("received", "credited", "paid you", "sent you", "upi")):
                events.append((nid, full, f"notif:{pkg}"))
    except Exception:
        pass
if shutil.which("termux-sms-list"):
    try:
        raw = subprocess.check_output(["termux-sms-list", "-l", "5", "-t", "inbox"], text=True, timeout=5)
        for s in json.loads(raw or "[]"):
            body = str(s.get("body") or "").strip()
            sender = str(s.get("number") or "")
            sid = f"S|{s.get('received','')}|{body[:80]}"
            low = body.lower()
            if any(k in low for k in ("credited", "received", "cr by", "upi")) and not any(d in low for d in ("debited", "spent", "withdrawn", "otp")):
                events.append((sid, body, f"sms:{sender}"))
    except Exception:
        pass
for eid, text, note in events:
    if eid in seen: continue
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps({"raw_text": text, "sender_note": note}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-UPI-Webhook-Key": key},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=6).read()
        with open(seen_f, "a", encoding="utf-8") as fh:
            fh.write(eid + "
")
    except Exception:
        pass
PY
  sleep 3
done
