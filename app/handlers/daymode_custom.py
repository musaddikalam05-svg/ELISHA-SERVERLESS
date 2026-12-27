"""DM custom time & ON-notification button input handler for Class Mode and Night Mode."""
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
from html import escape as html_escape
import re

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from app.handlers.api_keys import OWNER_ID
from app.services.quiet_mode_service import (
    VALID_BUTTON_STYLES,
    format_minute,
    update_group_quiet_mode,
)

STYLE_LABELS = {
    "primary": "🔵 Blue (Primary)",
    "success": "🟢 Green (Success)",
    "danger": "🔴 Red (Danger)",
    None: "⚪ Default",
}


def build_quiet_button_panel(group_id: int, mode: str, cfg: dict) -> tuple[str, InlineKeyboardMarkup]:
    """Build text + keyboard for configuring the ON notification button."""
    is_night = mode == "night"
    prefix = "nightmode" if is_night else "daymode"
    col_prefix = "night" if is_night else "day"
    title = "Night Mode" if is_night else "Class Mode"
    icon = "🌙" if is_night else "☀️"
    back_cb = f"settings_{prefix}:{group_id}"

    btn_text = (cfg.get(f"{col_prefix}_btn_text") or "").strip()
    btn_url = (cfg.get(f"{col_prefix}_btn_url") or "").strip()
    btn_style = cfg.get(f"{col_prefix}_btn_style")
    if btn_style not in VALID_BUTTON_STYLES:
        btn_style = None

    name_display = html_escape(btn_text) if btn_text else "<i>Default (💬 DOUBTS DISCUSSION)</i>"
    url_display = f"<code>{html_escape(btn_url)}</code>" if btn_url else "<i>Auto (Exempt topic link)</i>"
    style_display = STYLE_LABELS.get(btn_style, "⚪ Default")

    def _style_btn(label: str, key: str | None):
        selected = btn_style == key
        text_lbl = f"✅ {label}" if selected else label
        cb_val = key if key is not None else "default"
        kwargs: dict = {
            "text": text_lbl,
            "callback_data": f"{prefix}_btn:{group_id}:style:{cb_val}",
        }
        if key in VALID_BUTTON_STYLES:
            kwargs["style"] = key
        try:
            return InlineKeyboardButton(**kwargs)
        except TypeError:
            kwargs.pop("style", None)
            return InlineKeyboardButton(**kwargs)

    keyboard = [
        [
            InlineKeyboardButton("✏️ Set Button Name", callback_data=f"{prefix}_btn:{group_id}:name"),
            InlineKeyboardButton("🔗 Set Button Link", callback_data=f"{prefix}_btn:{group_id}:link"),
        ],
        [
            _style_btn("🔵 Blue", "primary"),
            _style_btn("🟢 Green", "success"),
        ],
        [
            _style_btn("🔴 Red", "danger"),
            _style_btn("⚪ Default", None),
        ],
        [
            InlineKeyboardButton(
                f"⚡ Easy Buttons ({title} ON)",
                callback_data=f"ebtn:open:{'night_mode_on' if is_night else 'day_mode_on'}:{group_id}",
            ),
            InlineKeyboardButton(
                f"⚡ Easy Buttons ({title} OFF)",
                callback_data=f"ebtn:open:{'night_mode_off' if is_night else 'day_mode_off'}:{group_id}",
            ),
        ],
        [
            InlineKeyboardButton("🗑️ Reset / Clear Button", callback_data=f"{prefix}_btn:{group_id}:clear"),
        ],
        [
            InlineKeyboardButton("⬅️ BACK", callback_data=back_cb),
            InlineKeyboardButton("🏠 DASHBOARD", callback_data=f"settings_group:{group_id}"),
        ],
    ]

    text_msg = (
        f"🔘 <b>{icon} {title} — ON Notification Button</b>\n"
        f"<i>Anti-Spam › {title} › Button Settings</i>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"📝 <b>Button Name:</b> {name_display}\n"
        f"🔗 <b>Button Link:</b> {url_display}\n"
        f"🎨 <b>Button Style:</b> {style_display}\n\n"
        "<i>This button appears below the ON PNG card in the group.</i>"
    )
    return text_msg, InlineKeyboardMarkup(keyboard)


def _normalize_url(raw: str) -> str | None:
    val = (raw or "").strip()
    if not val or " " in val:
        return None
    low = val.lower()
    if low.startswith("t.me/") or low.startswith("telegram.me/"):
        val = "https://" + val
        low = val.lower()
    if not (low.startswith("https://") or low.startswith("http://")):
        return None
    if len(val) < 10:
        return None
    return val


def _parse_time(value: str):
    value = value.strip().lower().replace(" ", "")

    match = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?(am|pm)?", value)
    if not match:
        return None

    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    suffix = match.group(3)

    if minute > 59:
        return None

    if suffix:
        if not 1 <= hour <= 12:
            return None
        if suffix == "am":
            hour = 0 if hour == 12 else hour
        else:
            hour = 12 if hour == 12 else hour + 12
    elif not 0 <= hour <= 23:
        return None

    return hour * 60 + minute


def _parse_range(value: str):
    cleaned = value.strip().lower()
    cleaned = cleaned.replace(" to ", "-")
    cleaned = cleaned.replace("–", "-")
    cleaned = cleaned.replace("—", "-")

    if "-" in cleaned:
        left, right = cleaned.split("-", 1)
    else:
        parts = cleaned.split()
        if len(parts) != 2:
            return None
        left, right = parts

    start = _parse_time(left)
    end = _parse_time(right)

    if start is None or end is None or start == end:
        return None

    return start, end


async def handle_daymode_custom_input(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Receive DM inputs for Class Mode / Night Mode custom hours OR ON button name/link.

    Never sends a notification message to the group when changing settings.
    """
    message = update.effective_message
    user = update.effective_user

    if message is None or user is None:
        return

    # ELISHA_SETTINGS_RBAC_V92: Allow qualifying Settings admins who have an active Quiet Hours input state
    _dm_pending_gid = None
    if isinstance(context.user_data.get("quiet_btn_input"), dict):
        _dm_pending_gid = context.user_data["quiet_btn_input"].get("group_id")
    elif context.user_data.get("daymode_custom_group_id"):
        _dm_pending_gid = context.user_data.get("daymode_custom_group_id")
    elif context.user_data.get("nightmode_custom_group_id"):
        _dm_pending_gid = context.user_data.get("nightmode_custom_group_id")
    if not _elisha_is_owner(user.id):
        if not _dm_pending_gid:
            return
        from app.services.settings_rbac_pro import can_manage_group_settings as _dm_can_mgr
        if not await _dm_can_mgr(context.bot, int(_dm_pending_gid), user.id):
            return

    # ---------------------------------------------------------
    # 1. ON-NOTIFICATION BUTTON NAME / LINK INPUT
    # ---------------------------------------------------------
    btn_input = context.user_data.get("quiet_btn_input")
    if isinstance(btn_input, dict):
        group_id = int(btn_input["group_id"])
        mode = btn_input["mode"]
        field = btn_input["field"]
        col_prefix = "night" if mode == "night" else "day"
        title = "Night Mode" if mode == "night" else "Class Mode"

        value = (message.text or "").strip()
        if value.lower() in ("/cancel", "cancel"):
            context.user_data.pop("quiet_btn_input", None)
            await message.reply_text(f"🙂‍↔️ {title} button input cancelled.")
            return

        if field == "name":
            if not value or len(value) > 64:
                await message.reply_text(
                    "🙂‍↔️ Button name must be between 1 and 64 characters.\n"
                    'please try again or type <code>cancel</code>.',
                    parse_mode="HTML",
                )
                return
            cfg = await update_group_quiet_mode(group_id, **{f"{col_prefix}_btn_text": value})
            context.user_data.pop("quiet_btn_input", None)
            await message.reply_text(
                f"✅ <b>{title} Button Name</b> saved: <code>{html_escape(value)}</code>",
                parse_mode="HTML",
            )
            panel_text, panel_markup = build_quiet_button_panel(group_id, mode, cfg)
            await message.reply_text(panel_text, reply_markup=panel_markup, parse_mode="HTML")
            return

        if field == "link":
            norm_url = _normalize_url(value)
            if norm_url is None:
                await message.reply_text(
                    "🙂‍↔️ Invalid link.\n\n"
                    'Please send a valid link (e.g., <code>https://t.me/yourgroup/123</code> or <code>https://...</code>)\n'
                    "Or type <code>cancel</code>.",
                    parse_mode="HTML",
                )
                return
            cfg = await update_group_quiet_mode(group_id, **{f"{col_prefix}_btn_url": norm_url})
            context.user_data.pop("quiet_btn_input", None)
            await message.reply_text(
                f"✅ <b>{title} Button Link</b> saved: <code>{html_escape(norm_url)}</code>",
                parse_mode="HTML",
            )
            panel_text, panel_markup = build_quiet_button_panel(group_id, mode, cfg)
            await message.reply_text(panel_text, reply_markup=panel_markup, parse_mode="HTML")
            return

    # ---------------------------------------------------------
    # 2. CUSTOM HOURS INPUT (CLASS MODE / NIGHT MODE)
    # ---------------------------------------------------------
    day_gid = context.user_data.get("daymode_custom_group_id")
    night_gid = context.user_data.get("nightmode_custom_group_id")

    if not day_gid and not night_gid:
        return

    mode = "night" if night_gid else "day"
    group_id = int(night_gid or day_gid)
    state_key = "nightmode_custom_group_id" if mode == "night" else "daymode_custom_group_id"

    value = (message.text or "").strip()

    if value.lower() in ("/cancel", "cancel"):
        context.user_data.pop(state_key, None)
        label = "Night Mode" if mode == "night" else "Class Mode"
        await message.reply_text(f"🙂‍↔️ Custom {label} input cancelled.")
        return

    parsed = _parse_range(value)

    if parsed is None:
        await message.reply_text(
            "🙂‍↔️ Invalid time format.\n\n"
            "Examples:\n"
            "8:00PM to 7:00AM\n"
            "23:00-06:00\n"
            "11pm-6am\n"
            "23 6"
        )
        return

    start_minute, end_minute = parsed

    if mode == "night":
        cfg = await update_group_quiet_mode(
            group_id,
            night_start_minute=start_minute,
            night_end_minute=end_minute,
        )
        is_on = bool(cfg["night_enabled"])
        title = "Night Mode"
        desc = "Turns quiet-hours soft-mute on/off."
        prefix = "nightmode"
        back_cb = f"settings_nightmode:{group_id}"
    else:
        cfg = await update_group_quiet_mode(
            group_id,
            day_start_minute=start_minute,
            day_end_minute=end_minute,
        )
        is_on = bool(cfg["day_enabled"])
        title = "Class Mode"
        desc = "The daytime quiet window used while live classes run (called Class Mode). Turns it on/off."
        prefix = "daymode"
        back_cb = f"settings_daymode:{group_id}"

    context.user_data.pop(state_key, None)

    range_text = f"{format_minute(start_minute)} - {format_minute(end_minute)}"
    await message.reply_text(
        f"✅ <b>{title} Hours</b> updated — now <code>{range_text}</code>.",
        parse_mode="HTML",
    )

    toggle_label = "⚪ TURN OFF" if is_on else "🟢 TURN ON"
    toggle_action = "disable" if is_on else "enable"
    status_text = "🟢 On" if is_on else "⚪ Off"

    keyboard = [
        [
            InlineKeyboardButton(
                toggle_label,
                callback_data=f"{prefix}_action:{group_id}:{toggle_action}",
            ),
            InlineKeyboardButton(
                "✏️ EDIT SETTING",
                callback_data=f"{prefix}_edit:{group_id}",
            ),
        ],
        [
            InlineKeyboardButton(
                "◀️ BACK TO MODULE",
                callback_data=back_cb,
            ),
            InlineKeyboardButton(
                "🏠 DASHBOARD",
                callback_data=f"settings_group:{group_id}",
            ),
        ],
    ]

    await message.reply_text(
        f"⚙️ <b>{title}</b>\n"
        f"<i>{desc}</i>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"Status: {status_text}\n"
        f"Current setting: <code>{range_text}</code>",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML",
    )
