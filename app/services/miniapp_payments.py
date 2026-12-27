# -*- coding: utf-8 -*-
"""ELISHA Academy Pro v6.0 — Multi-Tier Practice Pass (1m/3m/6m/1y) + PDFs, Custom Tests & 10 Avatars."""
from __future__ import annotations

from datetime import datetime, timedelta
import logging
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo

from app.services import miniapp_db as db

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")

PLAN_SPECS: list[dict[str, Any]] = [
    {"id": "1m", "label": "Monthly Sprint", "duration_lbl": "30 Days", "months": 1, "days": 30, "discount": 0.0, "save_pct": 0, "tag": ""},
    {"id": "3m", "label": "Quarterly Edge", "duration_lbl": "90 Days", "months": 3, "days": 90, "discount": 0.16, "save_pct": 16, "tag": ""},
    {"id": "6m", "label": "NEET Season Pass", "duration_lbl": "180 Days", "months": 6, "days": 180, "discount": 0.26, "save_pct": 26, "tag": "ELISHA PICK"},
    {"id": "1y", "label": "Full-Year Ranker", "duration_lbl": "365 Days", "months": 12, "days": 365, "discount": 0.37, "save_pct": 37, "tag": "MAX SAVINGS"},
]
PLAN_BY_ID = {p["id"]: p for p in PLAN_SPECS}


def get_payment_settings() -> dict[str, Any]:
    s = db.get_app_settings()
    return {
        "pass_price_inr": int(s.get("pass_price_inr") or 79),
        "pass_price_stars": int(s.get("pass_price_stars") or 40),
        "pass_duration_days": int(s.get("pass_duration_days") or 30),
        "pass_3m_inr": int(s.get("pass_3m_inr") or 0),
        "pass_3m_stars": int(s.get("pass_3m_stars") or 0),
        "pass_6m_inr": int(s.get("pass_6m_inr") or 0),
        "pass_6m_stars": int(s.get("pass_6m_stars") or 0),
        "pass_1y_inr": int(s.get("pass_1y_inr") or 0),
        "pass_1y_stars": int(s.get("pass_1y_stars") or 0),
        "custom_test_price_inr": int(s.get("custom_test_price_inr") or 49),
        "custom_test_price_stars": int(s.get("custom_test_price_stars") or 49),
        "upi_id": str(s.get("upi_id") or "").strip(),
        "upi_name": str(s.get("upi_name") or "ELISHA Academy").strip(),
        "upi_qr_url": str(s.get("upi_qr_url") or "").strip(),
        "upi_enabled": bool(s.get("upi_enabled", True)),
        "stars_enabled": bool(s.get("stars_enabled", True)),
        "payment_note": str(s.get("payment_note") or "Pay once · no auto-renew. Instant unlock with Stars or UPI QR.").strip(),
    }


def get_pass_plans() -> list[dict[str, Any]]:
    ps = get_payment_settings()
    base_inr = max(1, int(ps["pass_price_inr"] or 79))
    base_stars = max(1, int(ps["pass_price_stars"] or 40))
    today = datetime.now(IST).date()

    out = []
    for sp in PLAN_SPECS:
        pid = sp["id"]
        m = sp["months"]
        days = sp["days"]
        orig_inr = base_inr * m
        orig_stars = base_stars * m

        custom_inr = int(ps.get(f"pass_{pid}_inr") or 0) if pid != "1m" else 0
        custom_stars = int(ps.get(f"pass_{pid}_stars") or 0) if pid != "1m" else 0

        price_inr = custom_inr if custom_inr > 0 else max(1, int(round(orig_inr * (1.0 - sp["discount"]))))
        price_stars = custom_stars if custom_stars > 0 else max(1, int(round(orig_stars * (1.0 - sp["discount"]))))
        per_month = max(1, int(round(price_inr / m)))
        save_pct = max(0, int(round(((orig_inr - price_inr) / max(1, orig_inr)) * 100))) if m > 1 else 0
        active_until = (today + timedelta(days=days)).strftime("%d %b %Y")

        out.append({
            "id": pid,
            "label": sp["label"],
            "duration_lbl": sp["duration_lbl"],
            "months": m,
            "days": days,
            "tag": sp["tag"],
            "price_inr": price_inr,
            "original_inr": orig_inr if orig_inr > price_inr else 0,
            "per_month_inr": per_month,
            "price_stars": price_stars,
            "save_pct": save_pct,
            "active_until": active_until,
        })
    return out


def build_qr_url(ps: dict[str, Any], amount_inr: int, note: str = "ELISHA Academy") -> tuple[str, str]:
    upi_id = str(ps.get("upi_id") or "").strip()
    upi_name = str(ps.get("upi_name") or "ELISHA Academy").strip()
    custom_qr = str(ps.get("upi_qr_url") or "").strip()
    if upi_id:
        uri = f"upi://pay?pa={quote(upi_id)}&pn={quote(upi_name)}&am={max(1, int(amount_inr))}&cu=INR&tn={quote(note[:40])}"
        qr = custom_qr if custom_qr else f"https://api.qrserver.com/v1/create-qr-code/?size=280x280&margin=10&data={quote(uri)}"
        return uri, qr
    return "", custom_qr


def resolve_checkout_target(target_type: str, target_id: str = "") -> dict[str, Any]:
    ps = get_payment_settings()
    tt = str(target_type or "pass").lower()

    if tt == "pass":
        plan_key = target_id if target_id in PLAN_BY_ID else "1m"
        plan = next((p for p in get_pass_plans() if p["id"] == plan_key), get_pass_plans()[0])
        inr = plan["price_inr"]
        stars = plan["price_stars"]
        days = plan["days"]
        uri, qr = build_qr_url(ps, inr, f"ELISHA Pass {plan['label']}")
        return {
            "target_type": "pass",
            "target_id": plan["id"],
            "title": f"ELISHA Scholar Pass · {plan['label']}",
            "subtitle": f"Active until {plan['active_until']} · Unlocks all Practice subjects, Hard High-Yield, Mixed Practice, Flash Quiz & Standard Mock Tests.",
            "price_inr": inr,
            "price_stars": stars,
            "duration_days": days,
            "active_until": plan["active_until"],
            "upi_configured": bool(ps["upi_id"] or ps["upi_qr_url"]),
            "qr_url": ps["upi_qr_url"] if ps["upi_qr_url"] else (f"/api/payments/qr_svg?target_type=pass&target_id={quote(plan['id'])}" if ps["upi_id"] else ""),
            "upi_enabled": ps["upi_enabled"],
            "stars_enabled": ps["stars_enabled"],
            "payment_note": ps["payment_note"],
        }

    con = db._connect_app()
    try:
        if tt == "pdf":
            row = con.execute("SELECT id, title, price_inr, price_stars FROM store_items WHERE id=?", (target_id,)).fetchone()
            if not row:
                raise ValueError("PDF not found")
            inr, stars = int(row["price_inr"] or 0), int(row["price_stars"] or 0)
            uri, qr = build_qr_url(ps, max(1, inr), f"PDF: {row['title'][:25]}")
            return {
                "target_type": "pdf", "target_id": row["id"], "title": f"PDF: {row['title']}",
                "subtitle": "Lifetime in-app reading access inside ELISHA Academy Library.",
                "price_inr": inr, "price_stars": stars, "duration_days": 0,
                "upi_configured": bool(ps["upi_id"] or ps["upi_qr_url"]), "qr_url": ps["upi_qr_url"] if ps["upi_qr_url"] else (f"/api/payments/qr_svg?target_type={quote(tt)}&target_id={quote(str(row['id']))}" if ps["upi_id"] else ""),
                "upi_enabled": ps["upi_enabled"], "stars_enabled": ps["stars_enabled"], "payment_note": ps["payment_note"],
            }
        if tt == "test":
            row = con.execute("SELECT id, title, price_inr, price_stars FROM mock_tests WHERE id=?", (target_id,)).fetchone()
            if not row:
                raise ValueError("Custom Test not found")
            inr, stars = int(row["price_inr"] or 0), int(row["price_stars"] or 0)
            uri, qr = build_qr_url(ps, max(1, inr), f"Test: {row['title'][:25]}")
            return {
                "target_type": "test", "target_id": row["id"], "title": f"Custom Test: {row['title']}",
                "subtitle": "Unlocks this private / exclusive Custom Test with NTA CBT evaluation & AI review.",
                "price_inr": inr, "price_stars": stars, "duration_days": 0,
                "upi_configured": bool(ps["upi_id"] or ps["upi_qr_url"]), "qr_url": ps["upi_qr_url"] if ps["upi_qr_url"] else (f"/api/payments/qr_svg?target_type={quote(tt)}&target_id={quote(str(row['id']))}" if ps["upi_id"] else ""),
                "upi_enabled": ps["upi_enabled"], "stars_enabled": ps["stars_enabled"], "payment_note": ps["payment_note"],
            }
        if tt == "avatar":
            row = con.execute("SELECT id, name, price_inr, price_stars FROM avatar_catalog WHERE id=?", (target_id,)).fetchone()
            if not row:
                raise ValueError("Avatar not found")
            inr, stars = int(row["price_inr"] or 0), int(row["price_stars"] or 0)
            uri, qr = build_qr_url(ps, max(1, inr), f"Avatar: {row['name'][:25]}")
            return {
                "target_type": "avatar", "target_id": row["id"], "title": f"Avatar: {row['name']}",
                "subtitle": "Permanently unlocks this custom profile avatar for your account.",
                "price_inr": inr, "price_stars": stars, "duration_days": 0,
                "upi_configured": bool(ps["upi_id"] or ps["upi_qr_url"]), "qr_url": ps["upi_qr_url"] if ps["upi_qr_url"] else (f"/api/payments/qr_svg?target_type={quote(tt)}&target_id={quote(str(row['id']))}" if ps["upi_id"] else ""),
                "upi_enabled": ps["upi_enabled"], "stars_enabled": ps["stars_enabled"], "payment_note": ps["payment_note"],
            }
    finally:
        con.close()
    raise ValueError("Unsupported checkout target")


def update_payment_settings(changes: dict[str, Any]) -> dict[str, Any]:
    int_keys = (
        "pass_price_inr", "pass_price_stars", "pass_duration_days",
        "pass_3m_inr", "pass_3m_stars", "pass_6m_inr", "pass_6m_stars", "pass_1y_inr", "pass_1y_stars",
        "custom_test_price_inr", "custom_test_price_stars",
    )
    clean: dict[str, Any] = {}
    for k in int_keys + ("upi_id", "upi_name", "upi_qr_url", "upi_enabled", "stars_enabled", "payment_note"):
        if k in changes:
            v = changes[k]
            if k in int_keys:
                min_v = 0 if k.startswith(("pass_3m_", "pass_6m_", "pass_1y_")) else 1
                clean[k] = max(min_v, min(100000, int(v or 0)))
            elif k in ("upi_enabled", "stars_enabled"):
                clean[k] = bool(v)
            else:
                clean[k] = str(v or "").strip()
    if clean:
        db.update_app_settings(clean)
    return get_payment_settings()


def grant_practice_pass(user_id: int, days: int = 30) -> str:
    days = max(1, int(days or 30))
    u = db.ensure_user(int(user_id))
    today = datetime.now(IST).date()
    base_date = today
    # Extend from existing expiry if user already has an active future pass
    old_exp = str(u.get("pass_expires_at") or "").strip()
    if bool(u.get("has_pass")) and len(old_exp) == 10:
        try:
            parsed_old = datetime.strptime(old_exp, "%Y-%m-%d").date()
            if parsed_old > today:
                base_date = parsed_old
        except Exception:
            pass
    exp = (base_date + timedelta(days=days)).isoformat()
    con = db._connect_app()
    try:
        con.execute("UPDATE miniapp_users SET has_pass=1, pass_expires_at=?, updated_at=? WHERE user_id=?", (exp, datetime.now(IST).isoformat(timespec="seconds"), int(user_id)))
        con.commit()
    finally:
        con.close()
    return exp


def fulfill_target_unlock(user_id: int, target_type: str, target_id: str, *, method: str = "paid", amount_label: str = "") -> str:
    tt = str(target_type or "pass").lower()
    if tt == "pass":
        plan = PLAN_BY_ID.get(target_id)
        days = int(plan["days"]) if plan else int(get_payment_settings()["pass_duration_days"])
        exp = grant_practice_pass(user_id, days)
        return f"Practice Pass ({days} days) active until {exp}"
    db.grant_item_purchase(user_id, tt, target_id, method=method, amount_label=amount_label)
    if tt == "avatar":
        db.equip_user_avatar(user_id, target_id)
    return f"Unlocked {tt.upper()} ({target_id})"


def submit_upi_payment(user: dict[str, Any], utr_ref: str, target_type: str = "pass", target_id: str = "1m") -> dict[str, Any]:
    utr = str(utr_ref or "").strip()
    if len(utr) < 6:
        raise ValueError("Please enter a valid UTR / Transaction Reference ID (at least 6 characters).")
    info = resolve_checkout_target(target_type, target_id)
    now_s = datetime.now(IST).isoformat(timespec="seconds")
    con = db._connect_app()
    try:
        cur = con.execute(
            """
            INSERT INTO payment_requests (
                user_id, username, first_name, method, target_type, target_id, target_label,
                amount_label, utr_ref, status, created_at
            ) VALUES (?, ?, ?, 'upi', ?, ?, ?, ?, ?, 'pending', ?)
            """,
            (
                int(user["user_id"]), str(user.get("username") or ""), str(user.get("first_name") or "Scholar"),
                info["target_type"], info["target_id"], info["title"],
                f"₹{info['price_inr']}", utr[:80], now_s,
            ),
        )
        con.commit()
        return {
            "ok": True,
            "request_id": int(cur.lastrowid),
            "target_label": info["title"],
            "amount_label": f"₹{info['price_inr']}",
            "message": "Payment UTR submitted! Owner has been notified and will approve shortly.",
        }
    finally:
        con.close()


def list_payment_requests(limit: int = 60) -> list[dict[str, Any]]:
    con = db._connect_app()
    try:
        rows = con.execute("SELECT * FROM payment_requests ORDER BY CASE WHEN status='pending' THEN 0 ELSE 1 END, id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def resolve_payment_request(request_id: int, action: str) -> dict[str, Any]:
    act = str(action or "").lower()
    if act not in ("approve", "reject"):
        raise ValueError("Invalid action")
    con = db._connect_app()
    try:
        row = con.execute("SELECT * FROM payment_requests WHERE id=?", (int(request_id),)).fetchone()
        if not row:
            raise ValueError("Payment request not found")
        now_s = datetime.now(IST).isoformat(timespec="seconds")
        new_status = "approved" if act == "approve" else "rejected"
        con.execute("UPDATE payment_requests SET status=?, resolved_at=? WHERE id=?", (new_status, now_s, int(request_id)))
        con.commit()
    finally:
        con.close()

    if act == "approve":
        summary = fulfill_target_unlock(
            int(row["user_id"]),
            str(row["target_type"] or "pass"),
            str(row["target_id"] or "1m"),
            method="upi",
            amount_label=str(row["amount_label"] or ""),
        )
        return {"ok": True, "status": "approved", "user_id": int(row["user_id"]), "target_label": row["target_label"], "summary": summary}
    return {"ok": True, "status": "rejected", "user_id": int(row["user_id"]), "target_label": row["target_label"]}


# ELISHA_COLORFUL_QR_V17
def _build_qr_matrix(data: str) -> list[list[bool]]:
    """Build a Level-H (30% error correction) QR boolean matrix using ReportLab or qrcode."""
    try:
        from reportlab.graphics.barcode import qrencoder
        qr = qrencoder.QRCode(None, qrencoder.QRErrorCorrectLevel.H)
        qr.addData(data)
        qr.make()
        n = qr.getModuleCount()
        return [[bool(qr.isDark(r, c)) for c in range(n)] for r in range(n)]
    except Exception:
        import qrcode
        qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_H, box_size=1, border=0)
        qr.add_data(data)
        qr.make(fit=True)
        return [[bool(cell) for cell in row] for row in qr.get_matrix()]


def render_colorful_upi_qr_svg(upi_uri: str, amount_inr: int = 0) -> str:
    """Render an ultra-light (~14KB) high-contrast colourful gradient SVG QR code (100% UPI scannable).
    Merges horizontal runs so mobile WebViews render it instantaneously. Never exposes UPI ID visually."""
    mat = _build_qr_matrix(upi_uri)
    n = len(mat)
    quiet = 4
    total = n + quiet * 2

    def _in_finder(r: int, c: int) -> bool:
        return (r < 7 and c < 7) or (r < 7 and c >= n - 7) or (r >= n - 7 and c < 7)

    mid = n / 2.0
    clear_r = max(2.3, min(3.6, n * 0.10))

    def _in_center(r: int, c: int) -> bool:
        return abs((r + 0.5) - mid) <= clear_r and abs((c + 0.5) - mid) <= clear_r

    # Merge contiguous horizontal dark modules into compact SVG path rectangles (~18x smaller SVG!)
    segs: list[str] = []
    for r in range(n):
        c = 0
        y = r + quiet
        while c < n:
            if not mat[r][c] or _in_finder(r, c) or _in_center(r, c):
                c += 1
                continue
            start = c
            while c < n and mat[r][c] and not _in_finder(r, c) and not _in_center(r, c):
                c += 1
            run_w = c - start
            segs.append(f"M{start + quiet} {y}h{run_w}v1h-{run_w}z")

    eye_specs = [
        (quiet, quiet, "#047857", "#4338CA"),
        (quiet + n - 7, quiet, "#4338CA", "#0D9488"),
        (quiet, quiet + n - 7, "#6D28D9", "#059669"),
    ]
    eyes_svg = "".join(
        f'<rect x="{ex}" y="{ey}" width="7" height="7" rx="1.6" fill="{oc}"/>'
        f'<rect x="{ex+1}" y="{ey+1}" width="5" height="5" rx="1.0" fill="#FFFFFF"/>'
        f'<rect x="{ex+2}" y="{ey+2}" width="3" height="3" rx="0.7" fill="{ic}"/>'
        for ex, ey, oc, ic in eye_specs
    )

    cx = mid + quiet
    cy = mid + quiet
    br = clear_r + 0.15
    center_svg = (
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{br + 0.45:.1f}" fill="#FFFFFF"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{br:.1f}" fill="url(#elishaCenterGrad)" stroke="#FACC15" stroke-width="0.45"/>'
        f'<text x="{cx:.1f}" y="{cy + br * 0.36:.1f}" text-anchor="middle" '
        f'font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="{br * 1.15:.1f}" fill="#FFFFFF">&#8377;</text>'
    )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total} {total}" width="320" height="320">'
        '<defs>'
        '<linearGradient id="elishaQrGrad" x1="0%" y1="0%" x2="100%" y2="100%">'
        '<stop offset="0%" stop-color="#047857"/>'
        '<stop offset="48%" stop-color="#0D9488"/>'
        '<stop offset="78%" stop-color="#4338CA"/>'
        '<stop offset="100%" stop-color="#6D28D9"/>'
        '</linearGradient>'
        '<linearGradient id="elishaCenterGrad" x1="0%" y1="0%" x2="100%" y2="100%">'
        '<stop offset="0%" stop-color="#064E3B"/>'
        '<stop offset="100%" stop-color="#312E81"/>'
        '</linearGradient>'
        '</defs>'
        f'<rect width="{total}" height="{total}" rx="2.5" fill="#FFFFFF"/>'
        f'<path d="{"".join(segs)}" fill="url(#elishaQrGrad)"/>'
        f'{eyes_svg}{center_svg}'
        '</svg>'
    )


def _resolve_upi_uri_internal(target_type: str, target_id: str = "") -> tuple[str, int, str]:
    """Server-side only: build UPI URI without ever sending upi_id to the client."""
    ps = get_payment_settings()
    upi_id = str(ps.get("upi_id") or "").strip()
    upi_name = str(ps.get("upi_name") or "ELISHA Academy").strip()
    info = resolve_checkout_target(target_type, target_id)
    amount = max(1, int(info.get("price_inr") or 1))
    note = str(info.get("title") or "ELISHA Academy")[:40]
    if not upi_id:
        return "", amount, note
    uri = f"upi://pay?pa={quote(upi_id)}&pn={quote(upi_name)}&am={amount}&cu=INR&tn={quote(note)}"
    return uri, amount, note


def generate_checkout_qr_svg(target_type: str, target_id: str = "") -> tuple[str, int]:
    uri, amount, _note = _resolve_upi_uri_internal(target_type, target_id)
    if not uri:
        raise ValueError("UPI QR is not configured by the Owner yet.")
    return render_colorful_upi_qr_svg(uri, amount), amount

