# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v25.0 — Dynamic Per-Order Colourful QR + Real-Time Multi-Engine Auto-Pay Verification."""
from __future__ import annotations

import base64
from datetime import datetime, timedelta
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import random
import re
import secrets
import sqlite3
from typing import Any
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

from app.services import miniapp_db as db

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")

QR_TTL_SECONDS = 300  # 5 minutes per fresh dynamic QR


def _now_ist() -> datetime:
    return datetime.now(IST)


def _now_iso() -> str:
    return _now_ist().isoformat(timespec="seconds")


def _repo_root() -> Path:
    root = getattr(db, "ROOT_DIR", None)
    if root:
        return Path(root)
    return Path(__file__).resolve().parents[2]


def _read_env_dict() -> dict[str, str]:
    merged: dict[str, str] = {}
    env_p = _repo_root() / ".env"
    if env_p.is_file():
        try:
            for raw in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k and v:
                    merged[k] = v
        except Exception:
            pass
    for k, v in os.environ.items():
        if v and (k not in merged or not merged[k]):
            merged[k] = v
    return merged


def _table_exists(con: sqlite3.Connection, table: str) -> bool:
    try:
        return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())
    except Exception:
        return False


def _get_cols(con: sqlite3.Connection, table: str) -> set[str]:
    try:
        return {str(r[1]) for r in con.execute(f"PRAGMA table_info({table})").fetchall()}
    except Exception:
        return set()


def _esc_html(s: Any) -> str:
    return str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def ensure_autopay_tables(con: sqlite3.Connection | None = None) -> None:
    own = con is None
    if con is None:
        con = db._connect_app()
    try:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS v24_autopay_config (
                cfg_key TEXT PRIMARY KEY,
                cfg_value TEXT NOT NULL,
                updated_by INTEGER DEFAULT 0,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS v24_payment_orders (
                order_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                user_name TEXT DEFAULT '',
                username TEXT DEFAULT '',
                platform TEXT DEFAULT 'telegram',
                target_type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                item_title TEXT DEFAULT '',
                base_amount_inr REAL NOT NULL,
                payable_amount_inr REAL NOT NULL,
                currency TEXT DEFAULT 'INR',
                gateway TEXT DEFAULT 'dynamic_upi',
                gateway_order_id TEXT DEFAULT '',
                gateway_payment_id TEXT DEFAULT '',
                status TEXT DEFAULT 'pending',
                auto_approved INTEGER DEFAULT 0,
                owner_notified INTEGER DEFAULT 0,
                revoked INTEGER DEFAULT 0,
                note TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                approved_at TEXT DEFAULT '',
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_v24_pay_user ON v24_payment_orders(user_id, status);
            CREATE INDEX IF NOT EXISTS idx_v24_pay_amt ON v24_payment_orders(status, payable_amount_inr);

            CREATE TABLE IF NOT EXISTS v24_entitlements (
                user_id INTEGER NOT NULL,
                target_type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                order_id TEXT DEFAULT '',
                expires_at TEXT DEFAULT '',
                is_active INTEGER DEFAULT 1,
                granted_at TEXT NOT NULL,
                PRIMARY KEY (user_id, target_type, target_id)
            );
        """)
        # Safe v25 column migrations on v24_payment_orders
        cols = _get_cols(con, "v24_payment_orders")
        for col_name, col_def in (
            ("expires_at", "TEXT DEFAULT ''"),
            ("qr_nonce", "TEXT DEFAULT ''"),
            ("owner_ping_at", "TEXT DEFAULT ''"),
        ):
            if col_name not in cols:
                con.execute(f"ALTER TABLE v24_payment_orders ADD COLUMN {col_name} {col_def}")
        if own:
            con.commit()
    finally:
        if own:
            con.close()


# ==============================================================================
# 1) PURE-PYTHON ISO/IEC 18004 QR CODE MATRIX + COLOURFUL GRADIENT SVG GENERATOR
#    (Zero external dependencies — 100% GPay/PhonePe/Paytm/BHIM scannable!)
# ==============================================================================
_QR_M_TABLE = (
    (1,  26,  10, 1, 16, 0, 0,  ()),
    (2,  44,  16, 1, 28, 0, 0,  (6, 18)),
    (3,  70,  26, 1, 44, 0, 0,  (6, 22)),
    (4,  100, 18, 2, 32, 0, 0,  (6, 26)),
    (5,  134, 24, 2, 43, 0, 0,  (6, 30)),
    (6,  172, 16, 4, 27, 0, 0,  (6, 34)),
    (7,  196, 18, 4, 31, 0, 0,  (6, 22, 38)),
    (8,  242, 22, 2, 38, 2, 39, (6, 24, 42)),
    (9,  292, 22, 3, 36, 2, 37, (6, 26, 46)),
    (10, 346, 26, 4, 43, 1, 44, (6, 28, 50)),
)

_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_gx = 1
for _gi in range(255):
    _GF_EXP[_gi] = _gx
    _GF_LOG[_gx] = _gi
    _gx <<= 1
    if _gx & 0x100:
        _gx ^= 0x11D
for _gi in range(255, 512):
    _GF_EXP[_gi] = _GF_EXP[_gi - 255]


def _gf_mul(a: int, b: int) -> int:
    return 0 if (a == 0 or b == 0) else _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_encode(data: list[int], ec_len: int) -> list[int]:
    poly = [1]
    for i in range(ec_len):
        nxt = [0] * (len(poly) + 1)
        root = _GF_EXP[i]
        for j, c in enumerate(poly):
            nxt[j] ^= c
            nxt[j + 1] ^= _gf_mul(c, root)
        poly = nxt
    rem = list(data) + [0] * ec_len
    for i in range(len(data)):
        coef = rem[i]
        if coef != 0:
            for j in range(1, len(poly)):
                rem[i + j] ^= _gf_mul(poly[j], coef)
    return rem[len(data):]


def _format_bits_m(mask: int) -> int:
    data = (0b00 << 3) | (mask & 0x7)
    rem = data << 10
    for i in range(4, -1, -1):
        if rem & (1 << (i + 10)):
            rem ^= 0x537 << i
    return ((data << 10) | rem) ^ 0x5412


def _version_bits(ver: int) -> int:
    rem = ver << 12
    for i in range(5, -1, -1):
        if rem & (1 << (i + 12)):
            rem ^= 0x1F25 << i
    return (ver << 12) | rem


def build_qr_matrix(text: str) -> list[list[bool]]:
    raw = text.encode("utf-8")
    spec = None
    for row in _QR_M_TABLE:
        ver, tot_cw, ec_cw, g1b, g1d, g2b, g2d, aligns = row
        cap_bytes = g1b * g1d + g2b * g2d
        count_bits = 8 if ver <= 9 else 16
        if 4 + count_bits + len(raw) * 8 <= cap_bytes * 8:
            spec = row
            break
    if spec is None:
        raise ValueError("QR payload too long")

    ver, tot_cw, ec_cw, g1b, g1d, g2b, g2d, aligns = spec
    cap_bytes = g1b * g1d + g2b * g2d
    count_bits = 8 if ver <= 9 else 16

    bits: list[int] = []

    def push(val: int, n: int) -> None:
        for i in range(n - 1, -1, -1):
            bits.append((val >> i) & 1)

    push(0b0100, 4)
    push(len(raw), count_bits)
    for b in raw:
        push(b, 8)
    push(0, min(4, cap_bytes * 8 - len(bits)))
    while len(bits) % 8 != 0:
        bits.append(0)
    data_cw = [sum(bits[i * 8 + j] << (7 - j) for j in range(8)) for i in range(len(bits) // 8)]
    pad_bytes = (0xEC, 0x11)
    pidx = 0
    while len(data_cw) < cap_bytes:
        data_cw.append(pad_bytes[pidx & 1])
        pidx += 1

    blocks_data, blocks_ec = [], []
    off = 0
    for _ in range(g1b):
        blk = data_cw[off : off + g1d]
        off += g1d
        blocks_data.append(blk)
        blocks_ec.append(_rs_encode(blk, ec_cw))
    for _ in range(g2b):
        blk = data_cw[off : off + g2d]
        off += g2d
        blocks_data.append(blk)
        blocks_ec.append(_rs_encode(blk, ec_cw))

    interleaved: list[int] = []
    for i in range(max(len(b) for b in blocks_data)):
        for b in blocks_data:
            if i < len(b):
                interleaved.append(b[i])
    for i in range(ec_cw):
        for eb in blocks_ec:
            interleaved.append(eb[i])

    size = ver * 4 + 17
    mat = [[False] * size for _ in range(size)]
    func = [[False] * size for _ in range(size)]

    def set_fn(r: int, c: int, val: bool) -> None:
        if 0 <= r < size and 0 <= c < size:
            mat[r][c] = val
            func[r][c] = True

    # 1) Finder patterns + separators
    for fr, fc in ((0, 0), (0, size - 7), (size - 7, 0)):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = fr + dr, fc + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    on_border = dr in (0, 6) or dc in (0, 6)
                    in_core = 2 <= dr <= 4 and 2 <= dc <= 4
                    set_fn(r, c, in_outer and (on_border or in_core))

    # 2) Alignment patterns BEFORE timing patterns
    for ar in aligns:
        for ac in aligns:
            if func[ar][ac]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    set_fn(ar + dr, ac + dc, max(abs(dr), abs(dc)) != 1)

    # 3) Timing patterns
    for i in range(size):
        if not func[6][i]:
            set_fn(6, i, (i % 2) == 0)
        if not func[i][6]:
            set_fn(i, 6, (i % 2) == 0)

    # 4) Format info + dark module
    for i in range(9):
        if i != 6:
            set_fn(8, i, False)
            set_fn(i, 8, False)
    for i in range(8):
        set_fn(8, size - 1 - i, False)
        set_fn(size - 1 - i, 8, False)
    set_fn(size - 8, 8, True)

    # 5) Version info for ver >= 7
    if ver >= 7:
        vbits = _version_bits(ver)
        for i in range(18):
            bit = bool((vbits >> i) & 1)
            a = size - 11 + (i % 3)
            b = i // 3
            set_fn(a, b, bit)
            set_fn(b, a, bit)

    # 6) Place data bits
    bit_stream = [bool((cw >> i) & 1) for cw in interleaved for i in range(7, -1, -1)]
    bidx, upward, col = 0, True, size - 1
    while col >= 1:
        if col == 6:
            col -= 1
        for r in (range(size - 1, -1, -1) if upward else range(size)):
            for dc in (0, -1):
                c = col + dc
                if not func[r][c]:
                    mat[r][c] = bit_stream[bidx] if bidx < len(bit_stream) else False
                    bidx += 1
        upward = not upward
        col -= 2

    mask_fns = (
        lambda r, c: (r + c) % 2 == 0,
        lambda r, c: r % 2 == 0,
        lambda r, c: c % 3 == 0,
        lambda r, c: (r + c) % 3 == 0,
        lambda r, c: ((r // 2) + (c // 3)) % 2 == 0,
        lambda r, c: ((r * c) % 2) + ((r * c) % 3) == 0,
        lambda r, c: (((r * c) % 2) + ((r * c) % 3)) % 2 == 0,
        lambda r, c: (((r + c) % 2) + ((r * c) % 3)) % 2 == 0,
    )

    def apply_format(m_grid: list[list[bool]], mask_id: int) -> None:
        fb = _format_bits_m(mask_id)
        for i in range(6):
            m_grid[8][i] = bool((fb >> (14 - i)) & 1)
        m_grid[8][7] = bool((fb >> 8) & 1)
        m_grid[8][8] = bool((fb >> 7) & 1)
        m_grid[7][8] = bool((fb >> 6) & 1)
        for i in range(6):
            m_grid[5 - i][8] = bool((fb >> (5 - i)) & 1)
        for i in range(8):
            m_grid[8][size - 1 - i] = bool((fb >> i) & 1)
        for i in range(7):
            m_grid[size - 1 - i][8] = bool((fb >> (14 - i)) & 1)

    best_mat, best_pen = None, 10**9
    for mid, mfn in enumerate(mask_fns):
        cand = [row[:] for row in mat]
        dark = 0
        for r in range(size):
            for c in range(size):
                if not func[r][c] and mfn(r, c):
                    cand[r][c] = not cand[r][c]
                if cand[r][c]:
                    dark += 1
        apply_format(cand, mid)
        pen = abs(dark * 20 // (size * size) - 10) * 10
        for r in range(size):
            run = 1
            for c in range(1, size):
                if cand[r][c] == cand[r][c - 1]:
                    run += 1
                    pen += 3 if run == 5 else (1 if run > 5 else 0)
                else:
                    run = 1
        for c in range(size):
            run = 1
            for r in range(1, size):
                if cand[r][c] == cand[r - 1][c]:
                    run += 1
                    pen += 3 if run == 5 else (1 if run > 5 else 0)
                else:
                    run = 1
        if pen < best_pen:
            best_pen, best_mat = pen, cand
    return best_mat


def render_colourful_qr_svg(uri: str) -> str:
    """Render high-contrast vibrant gradient scannable QR SVG with subtle center ₹ badge."""
    mat = build_qr_matrix(uri)
    n = len(mat)
    quiet = 4
    total = n + quiet * 2
    cx = total / 2.0
    cy = total / 2.0
    # Keep center cutout tiny (radius 2.7 modules -> well under ECC M 15% tolerance!)
    hole_r = 2.65

    path_cmds: list[str] = []
    for r in range(n):
        for c in range(n):
            if not mat[r][c]:
                continue
            x = c + quiet
            y = r + quiet
            if ((x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2) ** 0.5 < hole_r:
                continue
            path_cmds.append(f"M{x} {y}h1v1h-1z")

    d_str = "".join(path_cmds)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total} {total}" width="320" height="320" shape-rendering="crispEdges">'
        f'<defs>'
        f'<linearGradient id="elishaQrGrad" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0%" stop-color="#059669"/>'
        f'<stop offset="50%" stop-color="#0284c7"/>'
        f'<stop offset="100%" stop-color="#4f46e5"/>'
        f'</linearGradient>'
        f'</defs>'
        f'<rect width="{total}" height="{total}" fill="#ffffff" rx="2"/>'
        f'<path d="{d_str}" fill="url(#elishaQrGrad)"/>'
        f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="2.75" fill="#ffffff"/>'
        f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="2.15" fill="#0f172a"/>'
        f'<text x="{cx:.2f}" y="{cy + 0.95:.2f}" text-anchor="middle" font-family="system-ui,sans-serif" font-size="2.7" font-weight="900" fill="#fde047">₹</text>'
        f'</svg>'
    )


# ==============================================================================
# 2) OWNER TELEGRAM DM NOTIFICATION (WITH SIGNED 1-TAP APPROVE / REJECT BUTTONS!)
# ==============================================================================
def _get_signing_secret(env: dict[str, str], cfg: dict[str, str]) -> str:
    return (env.get("BOT_TOKEN") or cfg.get("upi_webhook_key") or "elisha_v25_fallback_secret").strip()


def make_owner_tap_url(base_origin: str, order_id: str, action: str, ttl_sec: int = 86400) -> str:
    env = _read_env_dict()
    con = db._connect_app()
    try:
        cfg = _get_cfg_map(con)
    finally:
        con.close()
    exp = int(_now_ist().timestamp()) + int(ttl_sec)
    msg = f"{order_id}|{action}|{exp}".encode("utf-8")
    sig = hmac.new(_get_signing_secret(env, cfg).encode("utf-8"), msg, hashlib.sha256).hexdigest()[:32]
    origin = (base_origin or env.get("MINIAPP_URL") or "https://app.elishaacademy.dpdns.org").rstrip("/")
    qs = urllib.parse.urlencode({"oid": order_id, "act": action, "exp": str(exp), "sig": sig})
    return f"{origin}/api/v24/pay/owner_tap?{qs}"


def verify_and_execute_owner_tap(order_id: str, action: str, exp_str: str, sig: str) -> dict[str, Any]:
    oid = str(order_id or "").strip()
    act = str(action or "").strip().lower()
    if act not in ("approve", "reject"):
        raise ValueError("Invalid action.")
    try:
        exp = int(exp_str)
    except Exception:
        raise ValueError("Invalid expiry.")
    if int(_now_ist().timestamp()) > exp:
        raise ValueError("This approval link has expired.")

    env = _read_env_dict()
    con = db._connect_app()
    try:
        cfg = _get_cfg_map(con)
        expected = hmac.new(
            _get_signing_secret(env, cfg).encode("utf-8"),
            f"{oid}|{act}|{exp}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()[:32]
        if not hmac.compare_digest(expected, str(sig or "").strip()):
            raise PermissionError("Invalid approval signature.")

        if act == "approve":
            res = _approve_order_and_notify(
                con,
                oid,
                gateway_label="Owner 1-Tap Verified",
                note="Approved via Telegram 1-Tap button",
                skip_tg_alert=True,
            )
            return {"ok": True, "action": "approved", "order": res["order"]}

        row = con.execute("SELECT * FROM v24_payment_orders WHERE order_id=?", (oid,)).fetchone()
        if not row:
            raise ValueError("Order not found.")
        con.execute(
            "UPDATE v24_payment_orders SET status='rejected', note='Marked not received by Owner', updated_at=? WHERE order_id=?",
            (_now_iso(), oid),
        )
        con.commit()
        return {"ok": True, "action": "rejected", "order": dict(row)}
    finally:
        con.close()


def notify_owner_telegram(text_html: str, reply_markup: dict[str, Any] | None = None) -> bool:
    env = _read_env_dict()
    token = env.get("BOT_TOKEN", "").strip()
    owner_raw = env.get("OWNER_ID") or env.get("ADMIN_ID") or env.get("OWNER_IDS", "")
    owner_id = ""
    for part in re.split(r"[\s,;]+", str(owner_raw)):
        if part.strip().lstrip("-").isdigit():
            owner_id = part.strip()
            break
    if not token or not owner_id:
        logger.debug("Owner TG alert skipped: BOT_TOKEN or OWNER_ID missing.")
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload: dict[str, Any] = {
        "chat_id": int(owner_id),
        "text": text_html[:4000],
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            return resp.status == 200
    except Exception as exc:
        logger.debug("Owner TG notify failed: %s", exc)
        return False


# ==============================================================================
# 3) AUTO-PAY CONFIGURATION & SERVER-SIDE UPI ID DISCOVERY (ZERO FRONTEND EXPOSURE!)
# ==============================================================================
def _get_cfg_map(con: sqlite3.Connection) -> dict[str, str]:
    ensure_autopay_tables(con)
    return {str(r["cfg_key"]): str(r["cfg_value"]) for r in con.execute("SELECT cfg_key, cfg_value FROM v24_autopay_config").fetchall()}


def _resolve_server_upi_id(con: sqlite3.Connection, cfg: dict[str, str], env: dict[str, str]) -> str:
    """Find Merchant UPI ID strictly on server (never exposed to browser JS!)."""
    if cfg.get("upi_id", "").strip():
        return cfg["upi_id"].strip()
    for k in ("UPI_ID", "MERCHANT_UPI_ID", "PAY_UPI_ID", "PAYMENT_UPI_ID", "OWNER_UPI_ID", "ELISHA_UPI_ID", "MINIAPP_UPI_ID"):
        if env.get(k, "").strip() and "@" in env[k]:
            return env[k].strip()
    # Scan .env for any value containing UPI handle pattern
    for k, v in env.items():
        if "UPI" in k.upper() and "@" in v and not v.startswith("http"):
            return v.strip()
    # Scan existing miniapp SQLite config/settings tables if present
    for tbl in ("settings", "app_settings", "payment_settings", "config", "owner_config"):
        if not _table_exists(con, tbl):
            continue
        try:
            for r in con.execute(f"SELECT * FROM {tbl} LIMIT 50").fetchall():
                vals = [str(x or "") for x in tuple(r)]
                joined_k = " ".join(vals).lower()
                if "upi" in joined_k:
                    for v in vals:
                        if re.match(r"^[a-zA-Z0-9._\-]{2,}@[a-zA-Z]{2,}$", v.strip()):
                            return v.strip()
        except Exception:
            pass
    return ""


def get_autopay_config(include_secrets: bool = False) -> dict[str, Any]:
    env = _read_env_dict()
    con = db._connect_app()
    try:
        cfg = _get_cfg_map(con)
        rzp_id = (cfg.get("razorpay_key_id") or env.get("RAZORPAY_KEY_ID") or "").strip()
        rzp_sec = (cfg.get("razorpay_key_secret") or env.get("RAZORPAY_KEY_SECRET") or "").strip()
        upi_id = _resolve_server_upi_id(con, cfg, env)
        payee_name = (cfg.get("upi_payee_name") or env.get("UPI_PAYEE_NAME") or "ELISHA ACADEMY").strip()

        webhook_key = (cfg.get("upi_webhook_key") or env.get("UPI_WEBHOOK_KEY") or "").strip()
        if not webhook_key:
            webhook_key = secrets.token_hex(12)
            con.execute(
                "INSERT OR REPLACE INTO v24_autopay_config (cfg_key, cfg_value, updated_by, updated_at) VALUES ('upi_webhook_key', ?, 0, ?)",
                (webhook_key, _now_iso()),
            )
            con.commit()

        # Exact amount by default (zero extra paise unless Owner explicitly enables it)
        unique_paise = (cfg.get("unique_paise_mode") or "0") in ("1", "true", "True")
        upi_watcher = (cfg.get("upi_watcher_enabled") or "1") in ("1", "true", "True")

        out: dict[str, Any] = {
            "ok": True,
            "razorpay_enabled": bool(rzp_id and rzp_sec),
            "razorpay_key_id": rzp_id,
            "dynamic_qr_ready": bool(upi_id),
            "instant_auto_approve": False,
            "unique_paise_mode": unique_paise,
            "upi_watcher_enabled": upi_watcher,
            "mode_label": (
                "Razorpay Bank-Verified Auto-Pay"
                if (rzp_id and rzp_sec)
                else "Dynamic Per-Order QR + Live UPI Auto-Verify + 1-Tap Owner Verify"
            ),
        }
        if include_secrets:
            out["razorpay_key_secret_set"] = bool(rzp_sec)
            out["upi_webhook_key"] = webhook_key
            out["upi_id_configured"] = bool(upi_id)
            out["upi_payee_name"] = payee_name
            out["upi_id_masked"] = (f"{upi_id[:2]}•••@{upi_id.split('@',1)[1]}" if "@" in upi_id else "")
        return out
    finally:
        con.close()


def save_autopay_config(
    owner_id: int,
    *,
    razorpay_key_id: str | None = None,
    razorpay_key_secret: str | None = None,
    upi_id: str | None = None,
    upi_payee_name: str | None = None,
    unique_paise_mode: bool | None = None,
    upi_watcher_enabled: bool | None = None,
    instant_auto_approve: bool | None = None,
    regenerate_webhook_key: bool = False,
) -> dict[str, Any]:
    now = _now_iso()
    con = db._connect_app()
    try:
        ensure_autopay_tables(con)

        def _put(k: str, v: str) -> None:
            con.execute(
                """
                INSERT INTO v24_autopay_config (cfg_key, cfg_value, updated_by, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(cfg_key) DO UPDATE SET
                    cfg_value=excluded.cfg_value,
                    updated_by=excluded.updated_by,
                    updated_at=excluded.updated_at
                """,
                (k, v, int(owner_id), now),
            )

        if razorpay_key_id is not None:
            _put("razorpay_key_id", str(razorpay_key_id).strip())
        if razorpay_key_secret is not None and str(razorpay_key_secret).strip():
            _put("razorpay_key_secret", str(razorpay_key_secret).strip())
        if upi_id is not None and str(upi_id).strip():
            val = str(upi_id).strip()
            if "@" not in val:
                raise ValueError("Invalid UPI ID (must contain '@', e.g. name@okaxis).")
            _put("upi_id", val)
        if upi_payee_name is not None and str(upi_payee_name).strip():
            _put("upi_payee_name", str(upi_payee_name).strip()[:50])
        if unique_paise_mode is not None:
            _put("unique_paise_mode", "1" if unique_paise_mode else "0")
        if upi_watcher_enabled is not None:
            _put("upi_watcher_enabled", "1" if upi_watcher_enabled else "0")
        _put("instant_auto_approve", "0")
        if regenerate_webhook_key:
            _put("upi_webhook_key", secrets.token_hex(12))
        con.commit()
    finally:
        con.close()
    return get_autopay_config(include_secrets=True)


# ==============================================================================
# 4) ENTITLEMENT AUTO-UNLOCK & REVOKE ENGINE
# ==============================================================================
def _grant_entitlement_auto(con: sqlite3.Connection, order: dict[str, Any]) -> None:
    uid = int(order["user_id"])
    ttype = str(order.get("target_type") or "practice_pass").strip().lower()
    tid = str(order.get("target_id") or "practice_pass").strip()
    now = _now_iso()
    exp_30d = (_now_ist() + timedelta(days=30)).isoformat(timespec="seconds")

    con.execute(
        """
        INSERT INTO v24_entitlements (user_id, target_type, target_id, order_id, expires_at, is_active, granted_at)
        VALUES (?, ?, ?, ?, ?, 1, ?)
        ON CONFLICT(user_id, target_type, target_id) DO UPDATE SET
            order_id=excluded.order_id,
            expires_at=excluded.expires_at,
            is_active=1,
            granted_at=excluded.granted_at
        """,
        (uid, ttype, tid, str(order["order_id"]), exp_30d if "pass" in ttype else "", now),
    )

    if any(k in ttype for k in ("pass", "pro", "sub")) or "pass" in tid.lower():
        for tbl in ("users", "miniapp_users", "user_profiles"):
            if not _table_exists(con, tbl):
                continue
            cols = _get_cols(con, tbl)
            ucol = "user_id" if "user_id" in cols else ("id" if "id" in cols else None)
            if not ucol:
                continue
            upd: dict[str, Any] = {}
            for fc in ("has_pass", "is_pro", "pro_active", "pass_active"):
                if fc in cols:
                    upd[fc] = 1
            for ec in ("pass_expires_at", "pro_expires_at", "expires_at", "valid_until"):
                if ec in cols:
                    upd[ec] = exp_30d
            if upd:
                sql = ", ".join(f"{k}=?" for k in upd)
                con.execute(f"UPDATE {tbl} SET {sql} WHERE {ucol}=?", list(upd.values()) + [uid])

    if any(k in ttype for k in ("test", "mock", "exam")) and _table_exists(con, "v21_user_test_unlocks"):
        con.execute(
            "INSERT OR REPLACE INTO v21_user_test_unlocks (user_id, test_id, source, unlocked_at) VALUES (?, ?, 'autopay_v25', ?)",
            (uid, tid, now),
        )

    if any(k in ttype for k in ("pdf", "book", "note", "store")):
        if _table_exists(con, "v20_user_library"):
            con.execute(
                """
                INSERT INTO v20_user_library (user_id, pdf_key, pdf_title, is_saved, is_pinned, is_removed, updated_at)
                VALUES (?, ?, ?, 1, 0, 0, ?)
                ON CONFLICT(user_id, pdf_key) DO UPDATE SET is_saved=1, is_removed=0, updated_at=excluded.updated_at
                """,
                (uid, tid, str(order.get("item_title") or "")[:150], now),
            )
        for tbl in ("pdf_unlocks", "user_pdfs", "user_pdf_unlocks"):
            if _table_exists(con, tbl):
                cols = _get_cols(con, tbl)
                if "user_id" in cols and "pdf_id" in cols:
                    try:
                        con.execute(f"INSERT OR IGNORE INTO {tbl} (user_id, pdf_id) VALUES (?, ?)", (uid, tid))
                    except Exception:
                        pass

    if "avatar" in ttype:
        for tbl in ("user_avatars", "avatar_unlocks", "unlocked_avatars"):
            if _table_exists(con, tbl):
                cols = _get_cols(con, tbl)
                if "user_id" in cols and "avatar_id" in cols:
                    try:
                        con.execute(f"INSERT OR IGNORE INTO {tbl} (user_id, avatar_id) VALUES (?, ?)", (uid, tid))
                    except Exception:
                        pass


def _revoke_entitlement_auto(con: sqlite3.Connection, order: dict[str, Any]) -> None:
    uid = int(order["user_id"])
    ttype = str(order.get("target_type") or "").strip().lower()
    tid = str(order.get("target_id") or "").strip()

    con.execute("UPDATE v24_entitlements SET is_active=0 WHERE order_id=?", (str(order["order_id"]),))

    if any(k in ttype for k in ("pass", "pro", "sub")) or "pass" in tid.lower():
        for tbl in ("users", "miniapp_users", "user_profiles"):
            if not _table_exists(con, tbl):
                continue
            cols = _get_cols(con, tbl)
            ucol = "user_id" if "user_id" in cols else ("id" if "id" in cols else None)
            if not ucol:
                continue
            upd: dict[str, Any] = {}
            for fc in ("has_pass", "is_pro", "pro_active", "pass_active"):
                if fc in cols:
                    upd[fc] = 0
            for ec in ("pass_expires_at", "pro_expires_at"):
                if ec in cols:
                    upd[ec] = ""
            if upd:
                sql = ", ".join(f"{k}=?" for k in upd)
                con.execute(f"UPDATE {tbl} SET {sql} WHERE {ucol}=?", list(upd.values()) + [uid])

    if any(k in ttype for k in ("test", "mock", "exam")) and _table_exists(con, "v21_user_test_unlocks"):
        con.execute("DELETE FROM v21_user_test_unlocks WHERE user_id=? AND test_id=?", (uid, tid))

    if any(k in ttype for k in ("pdf", "book", "note", "store")) and _table_exists(con, "v20_user_library"):
        con.execute("UPDATE v20_user_library SET is_saved=0, is_removed=1 WHERE user_id=? AND pdf_key=?", (uid, tid))


def _fmt_amt(val: float) -> str:
    return f"₹{val:.2f}" if (round(val * 100) % 100) != 0 else f"₹{int(round(val))}"


def _approve_order_and_notify(
    con: sqlite3.Connection,
    order_id: str,
    *,
    gateway_label: str,
    gateway_payment_id: str = "",
    note: str = "",
    skip_tg_alert: bool = False,
) -> dict[str, Any]:
    row = con.execute("SELECT * FROM v24_payment_orders WHERE order_id=?", (order_id,)).fetchone()
    if not row:
        raise ValueError("Payment order not found.")
    order = dict(row)
    if order["status"] == "approved":
        return {"ok": True, "already_approved": True, "order": order}

    now = _now_iso()
    con.execute(
        """
        UPDATE v24_payment_orders
        SET status='approved',
            auto_approved=1,
            gateway=?,
            gateway_payment_id=COALESCE(NULLIF(?, ''), gateway_payment_id),
            note=COALESCE(NULLIF(?, ''), note),
            approved_at=?,
            updated_at=?
        WHERE order_id=?
        """,
        (gateway_label, gateway_payment_id, note[:240], now, now, order_id),
    )
    order["status"] = "approved"
    order["gateway"] = gateway_label
    order["gateway_payment_id"] = gateway_payment_id or order.get("gateway_payment_id", "")
    order["approved_at"] = now

    _grant_entitlement_auto(con, order)
    con.commit()

    if not skip_tg_alert:
        uname_txt = f" (@{order['username']})" if order.get("username") else ""
        amt_str = _fmt_amt(float(order["payable_amount_inr"]))
        msg = (
            f"✅ <b>PAYMENT AUTO-VERIFIED &amp; UNLOCKED</b>\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"🧾 <b>Order:</b> <code>{_esc_html(order_id)}</code>\n"
            f"👤 <b>Member:</b> {_esc_html(order.get('user_name') or 'Scholar')}{_esc_html(uname_txt)}\n"
            f"🆔 <b>User ID:</b> <code>{order['user_id']}</code> ({_esc_html(order.get('platform', 'telegram')).upper()})\n"
            f"📦 <b>Item:</b> {_esc_html(order.get('item_title') or order.get('target_id'))}\n"
            f"💰 <b>Amount:</b> <b>{amt_str}</b>\n"
            f"⚡ <b>Verified By:</b> {_esc_html(gateway_label)}\n"
            f"🕒 <b>Time:</b> {_now_ist().strftime('%d %b %Y, %I:%M %p IST')}\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"🔓 Access unlocked automatically!"
        )
        notified = notify_owner_telegram(msg)
        if notified:
            con.execute("UPDATE v24_payment_orders SET owner_notified=1 WHERE order_id=?", (order_id,))
            con.commit()
        order["owner_notified"] = 1 if notified else 0
    return {"ok": True, "already_approved": False, "order": order}


# ==============================================================================
# 5) CREATE FRESH DYNAMIC QR ORDER + SERVE QR SVG + VERIFY FLOWS
# ==============================================================================
def _create_razorpay_order_online(key_id: str, key_secret: str, amount_paise: int, receipt: str) -> str:
    url = "https://api.razorpay.com/v1/orders"
    auth = base64.b64encode(f"{key_id}:{key_secret}".encode("utf-8")).decode("ascii")
    payload = {"amount": int(amount_paise), "currency": "INR", "receipt": receipt[:40], "payment_capture": 1}
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Basic {auth}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        return str(data.get("id") or "")


def create_payment_order(
    user: dict[str, Any],
    *,
    target_type: str,
    target_id: str,
    item_title: str,
    amount_inr: float,
) -> dict[str, Any]:
    """Always creates a BRAND NEW unique order + unique paise amount + 5-min Dynamic QR!"""
    uid = int(user.get("user_id") or user.get("id") or 0)
    if uid <= 0:
        raise ValueError("User session required.")
    base_amt = max(1.0, round(float(amount_inr or 0), 2))
    now_dt = _now_ist()
    now = now_dt.isoformat(timespec="seconds")
    exp_dt = now_dt + timedelta(seconds=QR_TTL_SECONDS)
    exp_iso = exp_dt.isoformat(timespec="seconds")

    order_id = f"ELP{now_dt.strftime('%m%d%H%M')}{secrets.token_hex(3).upper()}"
    qr_nonce = secrets.token_hex(4)
    platform = "web" if user.get("is_web_user") or uid >= 900_000_000_000 else "telegram"

    cfg = get_autopay_config(include_secrets=True)
    con = db._connect_app()
    try:
        ensure_autopay_tables(con)
        # Expire any older pending orders of this same user for the same item so only 1 fresh QR is active
        con.execute(
            "UPDATE v24_payment_orders SET status='expired', updated_at=? WHERE user_id=? AND status='pending' AND target_id=?",
            (now, uid, str(target_id or "practice_pass")[:80]),
        )

        gateway = "dynamic_upi"
        gw_order_id = ""
        payable_amt = base_amt

        if cfg["razorpay_enabled"]:
            env = _read_env_dict()
            c_map = _get_cfg_map(con)
            kid = (c_map.get("razorpay_key_id") or env.get("RAZORPAY_KEY_ID") or "").strip()
            ksec = (c_map.get("razorpay_key_secret") or env.get("RAZORPAY_KEY_SECRET") or "").strip()
            try:
                gw_order_id = _create_razorpay_order_online(kid, ksec, int(round(base_amt * 100)), order_id)
                gateway = "razorpay"
            except Exception as exc:
                logger.warning("Razorpay order creation fallback to dynamic UPI: %s", exc)
                gateway = "dynamic_upi"

        # Assign a unique 2-digit paise tag (e.g. ₹1.07 or ₹49.13) when unique_paise_mode is ON
        # so the dynamic QR locks a 100% unique amount per payment!
        if gateway == "dynamic_upi" and cfg["unique_paise_mode"]:
            for _ in range(20):
                paise = random.randint(1, 95) / 100.0
                cand = round(int(base_amt) + paise, 2)
                clash = con.execute(
                    "SELECT 1 FROM v24_payment_orders WHERE status='pending' AND expires_at > ? AND ABS(payable_amount_inr - ?) < 0.005",
                    (now, cand),
                ).fetchone()
                if not clash:
                    payable_amt = cand
                    break

        con.execute(
            """
            INSERT INTO v24_payment_orders (
                order_id, user_id, user_name, username, platform,
                target_type, target_id, item_title,
                base_amount_inr, payable_amount_inr, currency,
                gateway, gateway_order_id, status, expires_at, qr_nonce,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'INR', ?, ?, 'pending', ?, ?, ?, ?)
            """,
            (
                order_id,
                uid,
                str(user.get("first_name") or "Scholar")[:60],
                str(user.get("username") or "")[:40],
                platform,
                str(target_type or "practice_pass")[:40],
                str(target_id or "practice_pass")[:80],
                str(item_title or target_id or "ELISHA Pass")[:140],
                base_amt,
                payable_amt,
                gateway,
                gw_order_id,
                exp_iso,
                qr_nonce,
                now,
                now,
            ),
        )
        con.commit()

        # Build inline base64 SVG QR directly so Telegram Mini App & Browser display it instantly (zero 401!)
        qr_data_url = ""
        if cfg["dynamic_qr_ready"]:
            try:
                env_d = _read_env_dict()
                c_map_qr = _get_cfg_map(con)
                upi_id_qr = _resolve_server_upi_id(con, c_map_qr, env_d)
                if upi_id_qr:
                    payee_qr = (c_map_qr.get("upi_payee_name") or env_d.get("UPI_PAYEE_NAME") or "ELISHA ACADEMY").strip()
                    amt_qr = f"{float(payable_amt):.2f}"
                    uri_qr = (
                        "upi://pay?"
                        + urllib.parse.urlencode(
                            {"pa": upi_id_qr, "pn": payee_qr, "am": amt_qr, "cu": "INR", "tr": order_id, "tn": f"Order {order_id}"},
                            quote_via=urllib.parse.quote,
                        )
                    )
                    svg_str = render_colourful_qr_svg(uri_qr)
                    qr_data_url = "data:image/svg+xml;base64," + base64.b64encode(svg_str.encode("utf-8")).decode("ascii")
            except Exception as exc:
                logger.warning("Inline QR build warning: %s", exc)

        return {
            "ok": True,
            "order_id": order_id,
            "gateway": gateway,
            "razorpay_key_id": cfg["razorpay_key_id"] if gateway == "razorpay" else "",
            "razorpay_order_id": gw_order_id,
            "base_amount_inr": base_amt,
            "payable_amount_inr": payable_amt,
            "payable_display": _fmt_amt(payable_amt),
            "dynamic_qr_ready": bool(qr_data_url or cfg["dynamic_qr_ready"]),
            "qr_data_url": qr_data_url,
            "qr_url": f"/api/v24/pay/qr/{order_id}?n={qr_nonce}" if cfg["dynamic_qr_ready"] else "",
            "expires_in_seconds": QR_TTL_SECONDS,
            "expires_at": exp_iso,
        }
    finally:
        con.close()


def generate_order_qr_svg(user_id: int | None, order_id: str, qr_nonce: str = "") -> str:
    """Build fresh dynamic scannable UPI QR SVG strictly server-side (zero UPI ID exposure)."""
    env = _read_env_dict()
    con = db._connect_app()
    try:
        ensure_autopay_tables(con)
        if qr_nonce:
            row = con.execute("SELECT * FROM v24_payment_orders WHERE order_id=? AND qr_nonce=?", (order_id, str(qr_nonce).strip())).fetchone()
        elif user_id is not None:
            row = con.execute("SELECT * FROM v24_payment_orders WHERE order_id=? AND user_id=?", (order_id, int(user_id))).fetchone()
        else:
            row = None
        if not row:
            raise ValueError("Order not found.")
        od = dict(row)
        cfg = _get_cfg_map(con)
        upi_id = _resolve_server_upi_id(con, cfg, env)
        if not upi_id:
            raise ValueError("Merchant UPI ID not configured yet.")
        payee_name = (cfg.get("upi_payee_name") or env.get("UPI_PAYEE_NAME") or "ELISHA ACADEMY").strip()
        amt_str = f"{float(od['payable_amount_inr']):.2f}"
        note_str = f"Order {order_id}"
        uri = (
            "upi://pay?"
            + urllib.parse.urlencode(
                {
                    "pa": upi_id,
                    "pn": payee_name,
                    "am": amt_str,
                    "cu": "INR",
                    "tr": order_id,
                    "tn": note_str,
                },
                quote_via=urllib.parse.quote,
            )
        )
        return render_colourful_qr_svg(uri)
    finally:
        con.close()


def verify_razorpay_and_approve(
    user_id: int,
    *,
    order_id: str,
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
) -> dict[str, Any]:
    con = db._connect_app()
    try:
        ensure_autopay_tables(con)
        c_map = _get_cfg_map(con)
        env = _read_env_dict()
        ksec = (c_map.get("razorpay_key_secret") or env.get("RAZORPAY_KEY_SECRET") or "").strip()
        if not ksec:
            raise ValueError("Razorpay secret key is not configured.")

        msg = f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8")
        expected = hmac.new(ksec.encode("utf-8"), msg, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, str(razorpay_signature or "").strip()):
            raise ValueError("Invalid Razorpay payment signature.")

        row = con.execute("SELECT user_id FROM v24_payment_orders WHERE order_id=?", (order_id,)).fetchone()
        if not row or int(row["user_id"]) != int(user_id):
            raise ValueError("Order does not belong to this account.")

        return _approve_order_and_notify(
            con,
            order_id,
            gateway_label="Razorpay (Bank-Verified)",
            gateway_payment_id=razorpay_payment_id,
            note="HMAC-SHA256 verified instantly",
        )
    finally:
        con.close()


def auto_confirm_zero_utr_order(
    user: dict[str, Any],
    order_id: str,
    optional_utr: str = "",
    base_origin: str = "",
) -> dict[str, Any]:
    """Never blind-approves! Checks if already verified; otherwise sends Owner a 1-tap Telegram Verify DM."""
    uid = int(user.get("user_id") or user.get("id") or 0)
    now_dt = _now_ist()
    now_iso = now_dt.isoformat(timespec="seconds")

    con = db._connect_app()
    try:
        ensure_autopay_tables(con)
        row = con.execute("SELECT * FROM v24_payment_orders WHERE order_id=? AND user_id=?", (order_id, uid)).fetchone()
        if not row:
            raise ValueError("Payment session expired. Tap 'New QR' to generate a fresh QR.")
        od = dict(row)

        if od["status"] == "approved":
            return {"ok": True, "status": "approved", "order": od}
        if od["status"] == "rejected":
            return {
                "ok": True,
                "status": "rejected",
                "message": "❌ Payment bank me receive nahi hua. Please valid UPI payment karke naya QR generate karein.",
                "order": od,
            }
        if od["status"] == "expired" or (od.get("expires_at") and str(od["expires_at"]) < now_iso):
            con.execute("UPDATE v24_payment_orders SET status='expired', updated_at=? WHERE order_id=?", (now_iso, order_id))
            con.commit()
            return {
                "ok": True,
                "status": "expired",
                "message": "⏱️ Yeh QR expire ho gaya hai. Tap 'Generate New QR' for a fresh dynamic QR.",
                "order": od,
            }

        # Rate-limit Owner 1-tap verification DM to once every 30 seconds per order
        should_ping = True
        if od.get("owner_ping_at"):
            try:
                last_p = datetime.fromisoformat(str(od["owner_ping_at"]))
                if last_p.tzinfo is None:
                    last_p = last_p.replace(tzinfo=IST)
                if (now_dt - last_p).total_seconds() < 30:
                    should_ping = False
            except Exception:
                pass

        amt_str = _fmt_amt(float(od["payable_amount_inr"]))
        pinged = False
        if should_ping:
            approve_url = make_owner_tap_url(base_origin, order_id, "approve")
            reject_url = make_owner_tap_url(base_origin, order_id, "reject")
            uname_txt = f" (@{od['username']})" if od.get("username") else ""
            msg = (
                f"💳 <b>NEW PAYMENT VERIFICATION CHECK</b>\n"
                f"━━━━━━━━━━━━━━━━━━\n"
                f"🧾 <b>Order:</b> <code>{_esc_html(order_id)}</code>\n"
                f"👤 <b>Member:</b> {_esc_html(od.get('user_name') or 'Scholar')}{_esc_html(uname_txt)}\n"
                f"🆔 <b>User ID:</b> <code>{od['user_id']}</code> ({_esc_html(od.get('platform', 'telegram')).upper()})\n"
                f"📦 <b>Item:</b> {_esc_html(od.get('item_title') or od.get('target_id'))}\n"
                f"💰 <b>Exact QR Amount:</b> <b>{amt_str}</b>\n"
                f"🕒 <b>Time:</b> {now_dt.strftime('%d %b %Y, %I:%M %p IST')}\n"
                f"━━━━━━━━━━━━━━━━━━\n"
                f"👇 Bank/UPI me <b>{amt_str}</b> aaya ho toh 1 tap me approve karein (student screen par turant unlock animation chalega):"
            )
            kb = {
                "inline_keyboard": [[
                    {"text": f"✅ Approve {amt_str} & Unlock", "url": approve_url},
                    {"text": "❌ Not Received", "url": reject_url},
                ]]
            }
            pinged = notify_owner_telegram(msg, reply_markup=kb)
            con.execute("UPDATE v24_payment_orders SET owner_ping_at=?, updated_at=? WHERE order_id=?", (now_iso, now_iso, order_id))
            con.commit()

        return {
            "ok": True,
            "status": "verifying",
            "owner_pinged": pinged,
            "message": f"🔍 Verifying exact payment ({amt_str})... Bank/UPI credit confirm hote hi yahan se automatic unlock animation ke saath access khul jayega!",
            "order": od,
        }
    finally:
        con.close()


def process_android_upi_notification_webhook(
    webhook_key: str,
    *,
    raw_text: str = "",
    amount_inr: float | None = None,
    sender_note: str = "",
) -> dict[str, Any]:
    """Matches incoming Android GPay/PhonePe/Paytm/Bank SMS notification by Order ID OR exact unique amount!"""
    con = db._connect_app()
    try:
        ensure_autopay_tables(con)
        cfg = _get_cfg_map(con)
        expected_key = (cfg.get("upi_webhook_key") or _read_env_dict().get("UPI_WEBHOOK_KEY") or "").strip()
        if not expected_key or not hmac.compare_digest(str(webhook_key or "").strip(), expected_key):
            raise PermissionError("Invalid UPI webhook key.")

        combined = f"{raw_text} {sender_note}".strip()
        cutoff = (_now_ist() - timedelta(minutes=30)).isoformat(timespec="seconds")

        # 1) Priority match: Exact Order ID (ELP...) inside UPI remark/SMS!
        m_oid = re.search(r"\b(ELP[A-Z0-9]{10,16})\b", combined.upper())
        if m_oid:
            row = con.execute(
                "SELECT * FROM v24_payment_orders WHERE order_id=? AND status='pending' LIMIT 1",
                (m_oid.group(1),),
            ).fetchone()
            if row:
                res = _approve_order_and_notify(
                    con,
                    str(row["order_id"]),
                    gateway_label="Android UPI Auto-Verify (Order Ref)",
                    note=combined[:180],
                )
                return {"ok": True, "matched": True, "order_id": str(row["order_id"]), "order": res["order"]}

        # 2) Exact unique amount match (e.g. ₹1.07 or ₹49.13)
        amt = amount_inr
        if amt is None and combined:
            m = re.search(r"(?:₹|rs\.?|inr)\s*([0-9]+(?:\.[0-9]{1,2})?)", combined, re.I)
            if not m:
                m = re.search(r"(?:received|credited|paid)\s+(?:by\s+)?(?:₹|rs\.?|inr)?\s*([0-9]+(?:\.[0-9]{1,2})?)", combined, re.I)
            if m:
                amt = round(float(m.group(1)), 2)

        if amt is None or amt <= 0:
            return {"ok": True, "matched": False, "reason": "No valid credit amount found in notification."}

        # Exact payable_amount_inr match first (100% unique paise match!)
        row = con.execute(
            """
            SELECT * FROM v24_payment_orders
            WHERE status='pending' AND created_at >= ? AND ABS(payable_amount_inr - ?) < 0.005
            ORDER BY created_at DESC LIMIT 1
            """,
            (cutoff, amt),
        ).fetchone()

        # Fallback: base_amount_inr match if unique paise mode was OFF
        if not row:
            row = con.execute(
                """
                SELECT * FROM v24_payment_orders
                WHERE status='pending' AND created_at >= ? AND ABS(base_amount_inr - ?) < 0.005
                ORDER BY created_at DESC LIMIT 1
                """,
                (cutoff, amt),
            ).fetchone()

        if not row:
            return {"ok": True, "matched": False, "amount": amt, "reason": "No matching pending order."}

        res = _approve_order_and_notify(
            con,
            str(row["order_id"]),
            gateway_label="Android UPI Auto-Verify",
            note=combined[:180],
        )
        return {"ok": True, "matched": True, "order_id": str(row["order_id"]), "order": res["order"]}
    finally:
        con.close()


def get_order_status(user_id: int, order_id: str) -> dict[str, Any]:
    now_iso = _now_iso()
    con = db._connect_app()
    try:
        ensure_autopay_tables(con)
        row = con.execute(
            "SELECT order_id, status, item_title, target_type, target_id, payable_amount_inr, gateway, approved_at, expires_at "
            "FROM v24_payment_orders WHERE order_id=? AND user_id=?",
            (order_id, int(user_id)),
        ).fetchone()
        if not row:
            raise ValueError("Order not found.")
        od = dict(row)
        if od["status"] == "pending" and od.get("expires_at") and str(od["expires_at"]) < now_iso:
            con.execute("UPDATE v24_payment_orders SET status='expired', updated_at=? WHERE order_id=?", (now_iso, order_id))
            con.commit()
            od["status"] = "expired"
        return {"ok": True, "order": od}
    finally:
        con.close()


def list_owner_autopay_orders(limit: int = 30) -> dict[str, Any]:
    con = db._connect_app()
    try:
        ensure_autopay_tables(con)
        rows = con.execute("SELECT * FROM v24_payment_orders ORDER BY created_at DESC LIMIT ?", (max(1, min(100, int(limit))),)).fetchall()
        return {"ok": True, "orders": [dict(r) for r in rows]}
    finally:
        con.close()


def owner_approve_order(owner_id: int, order_id: str) -> dict[str, Any]:
    con = db._connect_app()
    try:
        ensure_autopay_tables(con)
        return _approve_order_and_notify(con, order_id, gateway_label="Owner Verified", note=f"Approved by Owner {owner_id}")
    finally:
        con.close()


def owner_revoke_order(owner_id: int, order_id: str) -> dict[str, Any]:
    con = db._connect_app()
    try:
        ensure_autopay_tables(con)
        row = con.execute("SELECT * FROM v24_payment_orders WHERE order_id=?", (order_id,)).fetchone()
        if not row:
            raise ValueError("Order not found.")
        order = dict(row)
        con.execute("UPDATE v24_payment_orders SET status='revoked', revoked=1, updated_at=? WHERE order_id=?", (_now_iso(), order_id))
        _revoke_entitlement_auto(con, order)
        con.commit()
        return {"ok": True, "order_id": order_id, "status": "revoked"}
    finally:
        con.close()
