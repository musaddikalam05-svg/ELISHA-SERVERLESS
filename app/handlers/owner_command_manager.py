"""
ELISHA Role-Based 4-Tier Telegram Slash Command Manager (v97.1).

Cleanly separates Telegram `/` command suggestions into 4 exact scopes:
1. Owner DM (`BotCommandScopeChat(8949872235)`)            -> Exact 100 most important & regularly used Owner commands
2. Members DM (`BotCommandScopeAllPrivateChats` + Default) -> 14 verified commands that work for members in DM
3. Group Members (`BotCommandScopeAllGroupChats`)          -> 12 clean member commands (del_own_msgs removed)
4. Group Admins (`BotCommandScopeAllChatAdministrators`)   -> 30 admin moderation/control commands
   (antispam, nightmode, daymode, stickermute, setquiz, setalldayquiz removed)

Also fixes `-1004424008724` by purging stuck per-chat scopes with `delete_my_commands`.
"""
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import asyncio
import json
import os
import re
from pathlib import Path

from telegram.error import BadRequest, RetryAfter
from telegram import (
    BotCommand,
    BotCommandScopeAllChatAdministrators,
    BotCommandScopeAllGroupChats,
    BotCommandScopeAllPrivateChats,
    BotCommandScopeChat,
    BotCommandScopeChatAdministrators,
    BotCommandScopeChatMember,
    BotCommandScopeDefault,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.ext import CommandHandler, CallbackQueryHandler, ContextTypes, filters

OWNER_ID = 8949872235
DATA_PATH = Path(__file__).resolve().parents[2] / "owner_group_commands.json"
STATE_KEY = "owner_command_manager_selection"
PAGE_SIZE = 12
MAX_TELEGRAM_COMMANDS = 100

STALE_PER_CHAT_PURGE_IDS: tuple[int, ...] = (-1004424008724,)

# 1. OWNER DM — EXACT 100 MOST IMPORTANT & REGULARLY USED COMMANDS
OWNER_DM_CURATED_COMMANDS: tuple[tuple[str, str], ...] = (
    ('start', 'Open ELISHA home & quick controls'),
    ('academy', 'Launch ELISHA Academy & Owner Studio Mini App'),
    ('settings', 'Manage group settings, protections & modes'),
    ('dashboard', 'Live Owner analytics & control dashboard'),
    ('menu', 'Interactive Quiz, Study & Library menu'),
    ('help', 'Complete A-Z Help & Command Center'),
    ('mod', 'Centralized Moderation Control Dashboard'),
    ('botaccess', 'Approve or revoke groups using ELISHA'),
    ('autoleave', 'Auto-leave settings for unapproved groups'),
    ('leavegroup', 'Make ELISHA leave a selected group cleanly'),
    ('mutegroup', 'Enable Total Silence on a group'),
    ('unmutegroup', 'Disable Total Silence on a group'),
    ('personalmute', 'Manage personal mutes across groups'),
    ('sblock', 'Silently block a user ID from bot access'),
    ('sunblock', 'Unblock a silently blocked user ID'),
    ('sblocklist', 'View & manage silently blocked users'),
    ('guardmode', 'Guard Gate Mini App join-request panel'),
    ('autodmapprove', 'Add a user to join-request approvers'),
    ('autodmapprovers', 'List all join-request approvers'),
    ('joinreqdm', 'Configure instant Join-Request Auto-DM'),
    ('scanadmins', 'Sync admin lists across all saved groups'),
    ('scandeleteusers', 'Scan & clean deleted accounts in groups'),
    ('addban', 'Add banned words to the profanity filter'),
    ('delban', 'Remove words from the banned words list'),
    ('listban', 'View all configured banned words'),
    ('setbanmute', 'Set ban/mute penalty duration rules'),
    ('banmutestatus', 'Check current ban/mute penalty settings'),
    ('topicdelete', 'Configure forum topic auto-deletion rules'),
    ('topicinspect', 'Inspect indexed messages in forum topics'),
    ('deleteown', "Delete bot's own messages in a target chat"),
    ('sangmata', 'Name & username history tracker panel'),
    ('namehistory', 'Lookup recorded past names of a user ID'),
    ('chathistory', 'Inspect recorded chat history of a user'),
    ('aiquestions', '24x7 AI Question Generator control studio'),
    ('alldayquiz', 'All-Day Quiz Pro scheduling & controls'),
    ('autoquiz', 'Daily AutoQuiz scheduler & status panel'),
    ('drippractice', 'Drip Practice schedule & deck controls'),
    ('newquiz', 'Create & launch a custom quiz'),
    ('todayquiz', "Launch or manage Today's Quiz"),
    ('scheduledquizzes', 'View all upcoming scheduled quizzes'),
    ('livequestions', 'View live question bank stats & status'),
    ('yakeen', 'Yakeen NEET test schedule & syllabus card'),
    ('rts', 'RTS / NRTS mock test syllabus card'),
    ('uploadsyllabus', 'Upload syllabus PDF to create mock test'),
    ('aibank', 'Manage AI Question Bank database'),
    ('qbaudit', 'Question Bank Quality Audit & Zero-Error Gate'),
    ('quizreader', 'Configure Quiz Reader auto-explainer'),
    ('studytracker', 'Open Study Tracker admin & member view'),
    ('statsmembers', 'View member study tracker statistics'),
    ('yptlist', 'View all YPT study registrations'),
    ('first3', 'Launch First-3 points claim in a group'),
    ('books', 'Search group study library & get PDFs'),
    ('find', 'Global AI Book & PDF Hunter'),
    ('questions', 'Generate custom practice questions PDF'),
    ('shortnotes', 'Generate crisp revision short-notes PDF'),
    ('formulasheet', 'Generate chapter formula sheet PDF'),
    ('groupai', 'Group AI multi-group & personality panel'),
    ('doubtsolver', 'Multi-Group & Forum Doubt Solver center'),
    ('ownerai', 'Owner natural-language AI command controls'),
    ('aikeystatus', 'Check Groq, Gemini & Cloudflare AI keys'),
    ('aikeyadd', 'Add a new AI API key to the pool'),
    ('aikeychange', 'Switch or rotate active AI API key'),
    ('aikeydel', 'Remove an expired or invalid AI key'),
    ('dmaion', 'Enable automatic AI replies in Owner DM'),
    ('dmaioff', 'Disable automatic AI replies in Owner DM'),
    ('voice', 'ELISHA Voice Studio & speech controls'),
    ('chatautomation', 'Business & Userbot Chat Automation panel'),
    ('clone', 'Profile Cloner (.copy / .restore) DM Control & Total List'),
    ('capurge', 'ChatAutomation Group Purge (/delete all, 1d, 2d, 3d) panel'),
    ('modes', 'Master Native Modes, Inline & Whisper Hub'),
    ('secretary', 'Business Secretary Pro & Away Mode panel'),
    ('bot2bot', 'Bot-to-Bot anti-loop firewall & whitelist'),
    ('mybots', 'Manage connected sub-bots panel'),
    ('dmsent', 'DM Engagement Engine & Video Story Reels hub'),
    ('videostory', '7-Day Video Story Reels Studio (Hinglish + EN)'),
    ('dminbox', 'View & reply to member DM inbox'),
    ('dmuser', 'Send a direct DM to a specific User ID'),
    ('dmreply', "Reply directly to a member's DM"),
    ('dmreport', 'Generate DM & study activity reports'),
    ('cdreport', 'Daily Countdown broadcast & CSV report'),
    ('recoverstarts', 'Scan & recover reachable DM start users'),
    ('promo', 'Promo Hub & scheduled community posts'),
    ('promostats', 'View DM promo & join statistics'),
    ('scholars', 'Scholars Kingdom promo & DM studio'),
    ('voting', 'Interactive Voting & Polls Studio'),
    ('tagmention', 'Configure member tag-mention alerts'),
    ('sendfile', 'Batch send & rebrand files to destinations'),
    ('destinations', 'Manage saved file upload destinations'),
    ('senttext', 'Send formatted text post to a target chat'),
    ('sentcard', 'Send interactive card post to a target chat'),
    ('wordsticker', 'Configure Word -> Sticker auto-triggers'),
    ('reactions', 'Open Smart Reactions configuration panel'),
    ('anim', 'Global 1-by-1 Char & Word Typewriter Animation Studio'),
    ('buttons', 'Open 64-Slot Easy Button Studio (DM + Visual Mini App)'),
    ('reactionlock', 'Open Reaction Lock Pro Dashboard (Group-wise)'),
    ('font', '100+ Stylish Unicode Fonts & Symbols Studio'),
    ('stickerstudio', 'Open Sticker Studio Pro Mini App'),
    ('ui', 'Group Notification UI & Welcome Studio'),
    ('menuaccess', 'Grant DM quiz menu access to a User ID'),
    ('vault', 'Cloud Vault backup & restore control panel'),
    ('syncnow', 'Instantly sync all DBs & configs to Vault'),
    ('ram', 'Inspect live 512MB Render RAM & trigger trim'),
    ('restart', 'Safely restart ELISHA bot'),
    ('synccommands', 'Force-sync all 4 slash menus & fix group scopes'),
    ('setgroupcommands', 'Customize slash menu for one specific group'),
    ('resetgroupcommands', 'Reset a group back to shared Member/Admin menus'),
)

# 2. MEMBERS DM — ONLY COMMANDS THAT WORK FOR REGULAR MEMBERS IN PRIVATE DM (14)
MEMBER_DM_CURATED_COMMANDS: tuple[tuple[str, str], ...] = (
    ("start", "Start ELISHA & open Welcome Home"),
    ("academy", "Open ELISHA Academy Study & Mock Tests App"),
    ("books", "Search Study Library & get 1-tap PDFs"),
    ("yakeen", "View Yakeen NEET test schedule & syllabus"),
    ("rts", "View RTS / NRTS mock test syllabus"),
    ("font", "100+ Stylish Unicode Fonts & Symbols Studio"),
    ("stickerstudio", "Open Sticker Studio Pro Mini App"),
    ("threads", "Manage your private AI sidebar threads"),
    ("newthread", "Create a new private AI thread"),
    ("join", "Get official Scholars Kingdom invite link"),
    ("paysupport", "Contact Owner for payment support"),
    ("help", "Open interactive Help & Command Center"),
)

# 3. GROUP MEMBERS — VISIBLE TO ALL REGULAR MEMBERS IN EVERY GROUP (12; del_own_msgs removed!)
GROUP_MEMBER_CURATED_COMMANDS: tuple[tuple[str, str], ...] = (
    ("academy", "Open ELISHA Academy Study & Mock Tests App"),
    ("profile", "View your quiz stats, rank & performance card"),
    ("richest", "View top quiz points leaderboard"),
    ("yakeen", "View Yakeen NEET test schedule & syllabus"),
    ("rts", "View RTS / NRTS mock test syllabus"),
    ("countdown", "Show live NEET exam countdown poster"),
    ("sticker", "Create glowing 3D Neon animated sticker"),
    ("whisper", "Send a secret whisper (reply or @user)"),
    ("report", "Report a message or member to group admins"),
    ("kickme", "Self-kick yourself from the group"),
    ("help", "Interactive Group Help & Command Center"),
)

# 4. GROUP ADMINISTRATORS — VISIBLE ONLY TO ADMINS & OWNERS IN EVERY GROUP (30; antispam/nightmode/daymode/stickermute/setquiz/setalldayquiz removed!)
GROUP_ADMIN_CURATED_COMMANDS: tuple[tuple[str, str], ...] = (
    ("settings", "Open Group Settings & Protections Panel"),
    ("approve", "Approve a member & manage 5 exemption toggles"),
    ("unapprove", "Remove a member from the approved list"),
    ("approved", "List all approved members in this group"),
    ("mute", "Mute a member in the group (reply or duration)"),
    ("unmute", "Unmute a muted member"),
    ("chup", "Silence a member's messages in this group"),
    ("warn", "Issue a formal warning to a member (reply)"),
    ("unwarn", "Remove a warning from a member (reply)"),
    ("warns", "Check total warnings for a member"),
    ("ban", "Permanently ban a member (reply)"),
    ("unban", "Lift an active ban on a member"),
    ("kick", "Kick a member from the group"),
    ("clear", "Clear recent human messages in current topic"),
    ("delete", "Delete indexed messages by period (e.g. 1d)"),
    ("deluser", "Delete recent messages from a replied user"),
    ("promote_admin", "Promote a member to admin with rights"),
    ("demote_admin", "Demote a group admin"),
    ("excepexamtopic", "Exempt this topic from quiet/emergency mute"),
    ("find", "Search & fetch study PDFs/books"),
    ("reactions", "Open Smart Reactions controls"),
    ("reactionlockall", "Owner: Lock all reactions in this group"),
    ("reactionunlock", "Owner: Unlock group/user reactions"),
    ("addstickerban", "Owner: Ban replied sticker/pack"),
    ("delstickerban", "Owner: Unban replied sticker/pack"),
    ("academy", "Open ELISHA Academy Study & Mock Tests App"),
    ("profile", "View quiz stats, rank & performance card"),
    ("richest", "View top quiz points leaderboard"),
    ("yakeen", "View Yakeen NEET test schedule & syllabus"),
    ("rts", "View RTS / NRTS mock test syllabus"),
    ("countdown", "Show live NEET exam countdown poster"),
    ("whisper", "Send a secret whisper (reply or @user)"),
    ("help", "Interactive Group Help & Command Center"),
)


def _to_bot_commands(pairs: tuple[tuple[str, str], ...]) -> list[BotCommand]:
    out: list[BotCommand] = []
    seen: set[str] = set()
    for raw_name, desc in pairs:
        name = str(raw_name).strip().lower()
        if not re.fullmatch(r"[a-z0-9_]{1,32}", name) or name in seen:
            continue
        seen.add(name)
        out.append(BotCommand(name, str(desc).strip()[:256] or name))
    return out[:MAX_TELEGRAM_COMMANDS]


def _owner_dm_menu_commands(commands=None):
    return _to_bot_commands(OWNER_DM_CURATED_COMMANDS)


def _load_group_config():
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}


def _save_group_config(data):
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = DATA_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, DATA_PATH)
    try:
        import sync_state as _ss
        _ss.request_instant_sync("owner_group_commands")
    except Exception:
        pass


def _registered_commands(application):
    found = {}
    for handler_list in application.handlers.values():
        for handler in handler_list:
            if not isinstance(handler, CommandHandler):
                continue
            commands = getattr(handler, "commands", ()) or ()
            callback = getattr(handler, "callback", None)
            doc = (getattr(callback, "__doc__", "") or "").strip().splitlines()
            description = (doc[0].strip() if doc else "")
            for raw in commands:
                name = str(raw).lower()
                if not re.fullmatch(r"[a-z0-9_]{1,32}", name):
                    continue
                if name not in found:
                    found[name] = description[:256] or name.replace("_", " ").capitalize()[:256]
    for cur_list in (
        OWNER_DM_CURATED_COMMANDS,
        MEMBER_DM_CURATED_COMMANDS,
        GROUP_MEMBER_CURATED_COMMANDS,
        GROUP_ADMIN_CURATED_COMMANDS,
    ):
        for name, desc in cur_list:
            found[name] = desc
    found["mutegroup"] = "Enable Total Silence"
    found["unmutegroup"] = "Disable Total Silence"
    return [BotCommand(name, found[name]) for name in sorted(found)]


async def _safe_tg_call(coro_fn, *args, **kwargs):
    for attempt in range(2):
        try:
            return await coro_fn(*args, **kwargs)
        except RetryAfter as exc:
            wait_s = min(float(getattr(exc, "retry_after", 2) or 2) + 0.5, 8.0)
            await asyncio.sleep(wait_s)
        except Exception:
            if attempt == 1:
                raise
            await asyncio.sleep(0.4)
    return None


async def clear_per_chat_command_overrides(bot, chat_id: int) -> None:
    gid = int(chat_id)
    for scope in (
        BotCommandScopeChat(chat_id=gid),
        BotCommandScopeChatAdministrators(chat_id=gid),
        BotCommandScopeChatMember(chat_id=gid, user_id=OWNER_ID),
    ):
        try:
            await _safe_tg_call(bot.delete_my_commands, scope=scope)
        except Exception:
            pass
        await asyncio.sleep(0.18)


async def sync_all_role_command_menus(application, *, extra_purge_chat_ids: list[int] | None = None) -> dict:
    """Apply all 4 role-based command scopes cleanly (v97.1) and purge stale per-chat overrides."""
    bot = application.bot
    commands = _registered_commands(application)
    application.bot_data["owner_command_manager_commands"] = commands

    owner_dm_cmds = _to_bot_commands(OWNER_DM_CURATED_COMMANDS)
    member_dm_cmds = _to_bot_commands(MEMBER_DM_CURATED_COMMANDS)
    group_member_cmds = _to_bot_commands(GROUP_MEMBER_CURATED_COMMANDS)
    group_admin_cmds = _to_bot_commands(GROUP_ADMIN_CURATED_COMMANDS)

    saved = _load_group_config()
    if not saved.get("__V97_1_ROLE_SCOPES__"):
        saved.pop("-1004424008724", None)
        saved["__ALL_GROUPS__"] = [c.command for c in group_member_cmds]
        saved["__ALL_GROUP_ADMINS__"] = [c.command for c in group_admin_cmds]
        saved["__V97_ROLE_SCOPES__"] = True
        saved["__V97_1_ROLE_SCOPES__"] = True
        _save_group_config(saved)
    else:
        custom_all = saved.get("__ALL_GROUPS__")
        if isinstance(custom_all, list) and custom_all:
            by_name = {c.command: c for c in commands}
            picked = [by_name[n] for n in custom_all if n in by_name]
            if picked:
                group_member_cmds = picked[:MAX_TELEGRAM_COMMANDS]

    report = {
        "owner_dm": len(owner_dm_cmds),
        "member_dm": len(member_dm_cmds),
        "group_members": len(group_member_cmds),
        "group_admins": len(group_admin_cmds),
        "purged_chats": [],
        "custom_groups": [],
        "errors": [],
    }

    for label, scope, cmd_list in (
        ("default", BotCommandScopeDefault(), member_dm_cmds),
        ("member_dm", BotCommandScopeAllPrivateChats(), member_dm_cmds),
        ("owner_dm", BotCommandScopeChat(chat_id=OWNER_ID), owner_dm_cmds),
        ("group_members", BotCommandScopeAllGroupChats(), group_member_cmds),
        ("group_admins", BotCommandScopeAllChatAdministrators(), group_admin_cmds),
    ):
        try:
            await _safe_tg_call(bot.set_my_commands, cmd_list, scope=scope)
        except Exception as exc:
            report["errors"].append(f"{label}: {exc}")
        await asyncio.sleep(0.25)

    purge_ids: list[int] = list(STALE_PER_CHAT_PURGE_IDS)
    for cid in (extra_purge_chat_ids or []):
        if int(cid) not in purge_ids:
            purge_ids.append(int(cid))
    for gid in purge_ids:
        if str(gid) not in saved:
            await clear_per_chat_command_overrides(bot, gid)
            report["purged_chats"].append(gid)

    by_name = {c.command: c for c in commands}
    for group_id, names in saved.items():
        if str(group_id).startswith("__"):
            continue
        try:
            gid = int(group_id)
            if not isinstance(names, list) or not names:
                await clear_per_chat_command_overrides(bot, gid)
                report["purged_chats"].append(gid)
                continue
            grp_cmds = [by_name[n] for n in names if n in by_name][:MAX_TELEGRAM_COMMANDS]
            if grp_cmds:
                await _safe_tg_call(bot.set_my_commands, grp_cmds, scope=BotCommandScopeChat(chat_id=gid))
                await _safe_tg_call(bot.set_my_commands, group_admin_cmds, scope=BotCommandScopeChatAdministrators(chat_id=gid))
                report["custom_groups"].append(gid)
        except Exception as exc:
            report["errors"].append(f"group {group_id}: {exc}")
        await asyncio.sleep(0.25)

    return report


async def initialize_owner_command_manager(application):
    try:
        rep = await sync_all_role_command_menus(application)
        print(
            f"✅ ELISHA_COMMAND_MENUS_V97_1_READY | owner_dm={rep['owner_dm']} member_dm={rep['member_dm']} "
            f"group_members={rep['group_members']} group_admins={rep['group_admins']} "
            f"purged={rep['purged_chats']} errors={len(rep['errors'])}",
            flush=True,
        )
        if rep["errors"]:
            print(f"⚠️ COMMAND_MENU_SYNC_NOTES: {rep['errors']}", flush=True)
    except Exception as exc:
        print(f"OWNER_COMMAND_MANAGER_INIT_FAILED: {type(exc).__name__}: {exc}", flush=True)


def _is_owner_dm(update):
    user = update.effective_user
    chat = update.effective_chat
    return bool(user and chat and _elisha_is_owner(user.id) and chat.type == "private")


def _all_names(application):
    commands = application.bot_data.get("owner_command_manager_commands")
    if not commands:
        commands = _registered_commands(application)
        application.bot_data["owner_command_manager_commands"] = commands
    return [c.command for c in commands]


async def synccommands_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Owner-only: Re-sync all 4 role-based command menus & inspect live Telegram scopes."""
    if not _is_owner_dm(update):
        return
    extra_gids: list[int] = []
    if context.args:
        for arg in context.args:
            try:
                v = int(arg)
                if v < 0:
                    extra_gids.append(v)
                    saved = _load_group_config()
                    if str(v) in saved:
                        saved.pop(str(v), None)
                        _save_group_config(saved)
            except ValueError:
                pass

    wait_msg = await update.effective_message.reply_text("⏳ Syncing all 4 Telegram slash-command menus (v97.1)...")
    rep = await sync_all_role_command_menus(context.application, extra_purge_chat_ids=extra_gids)

    bot = context.bot
    live_lines = []
    for lbl, sc in (
        ("Owner DM", BotCommandScopeChat(chat_id=OWNER_ID)),
        ("Members DM", BotCommandScopeAllPrivateChats()),
        ("Group Members (All)", BotCommandScopeAllGroupChats()),
        ("Group Admins (All)", BotCommandScopeAllChatAdministrators()),
        ("Group -1004424008724 override", BotCommandScopeChat(chat_id=-1004424008724)),
    ):
        try:
            got = await bot.get_my_commands(scope=sc)
            live_lines.append(f"• <b>{lbl}:</b> <code>{len(got)}</code> cmds")
        except Exception as e:
            live_lines.append(f"• <b>{lbl}:</b> err ({e})")

    err_txt = ("\n\n⚠️ <b>Notes:</b> " + "; ".join(rep["errors"])) if rep["errors"] else ""
    await wait_msg.edit_text(
        "✅ <b>ELISHA Slash Command Menus Synced (v97.1)</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        + "\n".join(live_lines)
        + f"\n\n🧹 <b>Purged stuck per-chat overrides:</b> <code>{rep['purged_chats']}</code>\n"
        + "<i>Owner DM = 100 · Members DM = 14 · Group Members = 12 · Group Admins = 30.</i>"
        + err_txt,
        parse_mode="HTML",
    )


def _selection_keyboard(group_id, page, selected, names, mode):
    total_pages = max(1, (len(names) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    start = page * PAGE_SIZE
    shown = names[start:start + PAGE_SIZE]
    rows = []
    row = []
    for name in shown:
        mark = "✅" if name in selected else "▫️"
        row.append(InlineKeyboardButton(
            f"{mark} /{name}",
            callback_data=f"ocm:t:{group_id}:{page}:{name}",
        ))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️ Previous", callback_data=f"ocm:p:{group_id}:{page-1}"))
    nav.append(InlineKeyboardButton(f"{page+1}/{total_pages}", callback_data="ocm:noop"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Next ➡️", callback_data=f"ocm:p:{group_id}:{page+1}"))
    rows.append(nav)
    rows.append([
        InlineKeyboardButton("💾 Save menu", callback_data=f"ocm:s:{group_id}:{page}"),
        InlineKeyboardButton("❌ Cancel", callback_data="ocm:c"),
    ])
    return InlineKeyboardMarkup(rows)


async def _open_picker(update, context, group_id, mode):
    try:
        asyncio.create_task(_send_yakeen_rts_owner_alert(update, context, ''))
    except Exception:
        pass
    names = _all_names(context.application)
    saved = _load_group_config()
    selected = set(saved.get(str(group_id), saved.get("__ALL_GROUPS__", [])))
    context.user_data[STATE_KEY] = {
        "group_id": int(group_id),
        "selected": sorted(selected),
        "mode": mode,
    }
    markup = _selection_keyboard(group_id, 0, selected, names, mode)
    text = (
        f"Group ID: {group_id}\n"
        f"Selected commands: {len(selected)}\n"
        "Tap commands to select/deselect. Then press Save menu.\n"
        "This changes the command menu for this exact group only."
    )
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=markup)
    else:
        await update.effective_message.reply_text(text, reply_markup=markup)


async def setgroupcommands_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_owner_dm(update):
        return
    if not context.args:
        await update.effective_message.reply_text(
            "Usage: /setgroupcommands <group_id>\nExample: /setgroupcommands -1004424008724"
        )
        return
    try:
        group_id = int(context.args[0])
        if group_id >= 0:
            raise ValueError
    except ValueError:
        await update.effective_message.reply_text("Group ID must be a negative Telegram group/supergroup ID.")
        return
    await _open_picker(update, context, group_id, "set")


async def removegroupcommands_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_owner_dm(update):
        return
    if not context.args:
        await update.effective_message.reply_text("Usage: /removegroupcommands <group_id>")
        return
    try:
        group_id = int(context.args[0])
        if group_id >= 0:
            raise ValueError
    except ValueError:
        await update.effective_message.reply_text("Group ID must be a negative Telegram group/supergroup ID.")
        return
    await _open_picker(update, context, group_id, "remove")


async def groupcommands_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_owner_dm(update):
        return
    saved = _load_group_config()
    if context.args:
        try:
            gid = str(int(context.args[0]))
        except ValueError:
            await update.effective_message.reply_text("Invalid group ID.")
            return
        names = saved.get(gid, [])
        await update.effective_message.reply_text(
            f"Group {gid}\nSelected commands ({len(names)}):\n"
            + ("\n".join(f"/{n}" for n in names) if names else "(Inherits shared Member + Admin menus)")
        )
        return
    lines = []
    for gid, names in sorted(saved.items()):
        if isinstance(names, list):
            lines.append(f"{gid}: {len(names)} commands")
    await update.effective_message.reply_text(
        "Saved group command menus:\n" + ("\n".join(lines) or "(Default role menus active)")
        + "\n\nUse /synccommands to re-sync all 4 scopes or /resetgroupcommands <group_id>."
    )


async def setallgroupcommands_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_owner_dm(update):
        return
    names = _all_names(context.application)
    saved = _load_group_config()
    selected = set(saved.get("__ALL_GROUPS__", [c for c, _ in GROUP_MEMBER_CURATED_COMMANDS]))
    selected.intersection_update(names)
    context.user_data[STATE_KEY] = {
        "group_id": 0,
        "selected": sorted(selected),
        "mode": "all_groups",
    }
    markup = _selection_keyboard(0, 0, selected, names, "all_groups")
    await update.effective_message.reply_text(
        "Global command menu for all group members\n"
        f"Selected commands: {len(selected)}\n"
        "Tap commands to select/deselect, then press Save menu.",
        reply_markup=markup,
    )


async def resetgroupcommands_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_owner_dm(update):
        return
    if not context.args:
        await update.effective_message.reply_text("Usage: /resetgroupcommands <group_id>")
        return
    try:
        gid = int(context.args[0])
        if gid >= 0:
            raise ValueError
    except ValueError:
        await update.effective_message.reply_text("Group ID must be a negative Telegram group/supergroup ID.")
        return
    saved = _load_group_config()
    saved.pop(str(gid), None)
    _save_group_config(saved)
    try:
        await clear_per_chat_command_overrides(context.bot, gid)
        await update.effective_message.reply_text(
            f"✅ Cleared per-chat override for group {gid} using delete_my_commands.\n"
            "It now cleanly shows shared Group Member commands (to members) and Group Admin commands (to admins)!"
        )
    except Exception as exc:
        await update.effective_message.reply_text(f"Selection cleared, but Telegram update failed: {exc}")


async def owner_command_manager_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        asyncio.create_task(_send_yakeen_rts_owner_alert(update, context, ''))
    except Exception:
        pass
    query = update.callback_query
    if not _is_owner_dm(update):
        await query.answer("Owner DM only.", show_alert=True)
        return
    await query.answer()
    data = query.data or ""
    state = context.user_data.get(STATE_KEY)
    if data == "ocm:noop":
        return
    if data == "ocm:c":
        context.user_data.pop(STATE_KEY, None)
        await query.edit_message_text("Command selection cancelled.")
        return
    if not state:
        await query.edit_message_text("Selection expired. Start again with /setgroupcommands <group_id>.")
        return

    parts = data.split(":")
    action = parts[1] if len(parts) > 1 else ""
    try:
        group_id = int(parts[2])
        page = int(parts[3])
    except (ValueError, IndexError):
        await query.edit_message_text("Invalid selection callback. Start again.")
        return
    if group_id != state["group_id"]:
        await query.edit_message_text("Group ID mismatch. Start again.")
        return

    names = _all_names(context.application)
    selected = set(state.get("selected", []))
    if action == "t" and len(parts) >= 5:
        name = parts[4]
        if name in selected:
            selected.remove(name)
        else:
            selected.add(name)
        state["selected"] = sorted(selected)
    elif action == "s":
        valid = set(names)
        selected = selected.intersection(valid)
        selected_names = sorted(selected)[:MAX_TELEGRAM_COMMANDS]

        saved = _load_group_config()
        config_key = "__ALL_GROUPS__" if group_id == 0 else str(group_id)
        saved[config_key] = selected_names
        saved["__V97_ROLE_SCOPES__"] = True
        saved["__V97_1_ROLE_SCOPES__"] = True
        _save_group_config(saved)

        commands = [
            command
            for command in context.application.bot_data.get("owner_command_manager_commands", [])
            if command.command in selected_names
        ][:MAX_TELEGRAM_COMMANDS]

        try:
            if group_id == 0:
                await _safe_tg_call(context.bot.set_my_commands, commands, scope=BotCommandScopeAllGroupChats())
                success_text = f"Saved {len(commands)} commands to the shared menu for all group members."
            elif not commands:
                saved.pop(config_key, None)
                _save_group_config(saved)
                await clear_per_chat_command_overrides(context.bot, group_id)
                success_text = f"Cleared custom override for group {group_id} (now inherits shared Member + Admin menus)."
            else:
                await _safe_tg_call(context.bot.set_my_commands, commands, scope=BotCommandScopeChat(chat_id=group_id))
                await _safe_tg_call(
                    context.bot.set_my_commands,
                    _to_bot_commands(GROUP_ADMIN_CURATED_COMMANDS),
                    scope=BotCommandScopeChatAdministrators(chat_id=group_id),
                )
                success_text = f"Saved {len(commands)} member commands for group {group_id} (admin commands preserved)."

            context.user_data.pop(STATE_KEY, None)
            await query.edit_message_text("✅ " + success_text)
        except Exception as exc:
            await query.edit_message_text(f"Selection saved locally, but Telegram update failed: {exc}")
        return
    elif action == "p":
        pass
    else:
        return

    state["selected"] = sorted(selected)
    try:
        await query.edit_message_reply_markup(
            reply_markup=_selection_keyboard(group_id, page, selected, names, state.get("mode", "set"))
        )
    except BadRequest as exc:
        if "Message is not modified" not in str(exc):
            raise


def register_owner_command_manager(application):
    application.add_handler(CommandHandler("synccommands", synccommands_command, filters=filters.ChatType.PRIVATE))
    application.add_handler(CommandHandler("setallgroupcommands", setallgroupcommands_command, filters=filters.ChatType.PRIVATE))
    application.add_handler(CommandHandler("setgroupcommands", setgroupcommands_command, filters=filters.ChatType.PRIVATE))
    application.add_handler(CommandHandler("removegroupcommands", removegroupcommands_command, filters=filters.ChatType.PRIVATE))
    application.add_handler(CommandHandler("groupcommands", groupcommands_command, filters=filters.ChatType.PRIVATE))
    application.add_handler(CommandHandler("resetgroupcommands", resetgroupcommands_command, filters=filters.ChatType.PRIVATE))
    application.add_handler(CallbackQueryHandler(owner_command_manager_callback, pattern=r"^ocm:"))

# ELISHA_YAKEEN_RTS_OWNER_DM_NOTIFY_V7
import asyncio as _yr_asyncio
import os as _yr_os
from datetime import datetime as _YrNotifyDt
from zoneinfo import ZoneInfo as _YrNotifyZone

_YR_NOTIFY_IST = _YrNotifyZone("Asia/Kolkata")

def _yr_get_owner_ids() -> set[int]:
    ids: set[int] = set()
    for mod_name in ("app.handlers.api_keys", "app.config.settings"):
        try:
            m = __import__(mod_name, fromlist=["OWNER_ID", "OWNER_IDS"])
            oid = getattr(m, "OWNER_ID", None)
            if oid:
                ids.add(int(oid))
            for x in (getattr(m, "OWNER_IDS", ()) or ()):
                ids.add(int(x))
        except Exception:
            pass
    for ek in ("OWNER_ID", "ELISHA_OWNER_ID"):
        ev = _yr_os.getenv(ek, "").strip()
        if ev.isdigit():
            ids.add(int(ev))
    if not ids:
        ids.add(8949872235)
    return ids

def _yr_utf16_len(s: str) -> int:
    return len((s or "").encode("utf-16-le")) // 2

def _yr_build_alert_payload(user, chat, msg, cq, cmd_tag: str):
    uid = int(user.id)
    full_name = (getattr(user, "full_name", None) or "").strip() or (
        f"{getattr(user, 'first_name', '') or ''} {getattr(user, 'last_name', '') or ''}".strip()
        or f"User {uid}"
    )
    uname = f"@{user.username}" if getattr(user, "username", None) else "Not available"

    now_ist = _YrNotifyDt.now(_YR_NOTIFY_IST)
    date_str = now_ist.strftime("%d %b %Y")
    year_str = now_ist.strftime("%Y")
    time_str = now_ist.strftime("%I:%M:%S %p IST")

    chat_type = getattr(chat, "type", "") if chat else ""
    if chat_type == "private":
        source_str = "Bot DM (Private)"
    else:
        ctitle = (getattr(chat, "title", None) or "").strip() or "Group"
        cid_str = str(getattr(chat, "id", ""))
        source_str = f"{ctitle} ({cid_str})" if cid_str else ctitle

    cq_data = str(getattr(cq, "data", "") or "").strip() if cq else ""
    msg_txt = str(getattr(msg, "text", None) or getattr(msg, "caption", None) or "").strip()
    if cq is not None:
        trig_str = f"Button Click ({cq_data[:90] or cmd_tag})"
    else:
        trig_str = msg_txt[:160] if msg_txt else f"/{cmd_tag}"

    header = f"/{cmd_tag.upper()} TRIGGERED"
    sep = "--------------------"
    prefix_user = "User: "
    mention_name = full_name

    before_str = header + "\n" + sep + "\n" + prefix_user
    mention_offset = _yr_utf16_len(before_str)
    mention_length = max(1, _yr_utf16_len(mention_name))

    tail_lines = [
        f"User ID: {uid}",
        f"Username: {uname}",
        f"Date: {date_str}  |  Year: {year_str}",
        f"Time: {time_str}",
        f"Source: {source_str}",
        f"Trigger: {trig_str}",
    ]
    full_text = before_str + mention_name + "\n" + "\n".join(tail_lines)
    return full_text, mention_offset, mention_length

async def _send_yakeen_rts_owner_alert(update, context, cmd_tag: str = "") -> None:
    try:
        cq = getattr(update, "callback_query", None) if update else None
        user = (getattr(cq, 'from_user', None) if cq else None) or (
            getattr(update, 'effective_user', None) if update else None
        )
        msg = (getattr(cq, 'message', None) if cq else None) or (
            getattr(update, 'effective_message', None) if update else None
        )
        chat = (getattr(msg, 'chat', None) if msg else None) or (
            getattr(update, 'effective_chat', None) if update else None
        )
        if not user or not context or not getattr(context, "bot", None):
            return
        uid = int(user.id)
        if uid in _yr_get_owner_ids():
            return

        cq_data = str(getattr(cq, "data", "") or "").strip() if cq else ""
        msg_txt = str(getattr(msg, "text", None) or getattr(msg, "caption", None) or "").strip()
        low_comb = f"{msg_txt} {cq_data}".lower()

        # Only trigger when user explicitly types /yakeen
        import re as _yr_re
        if cq is not None or not _yr_re.match(r"^/yakeen(?:@\w+)?(?:\s|$)", msg_txt, flags=_yr_re.IGNORECASE):
            return

        if not cmd_tag:
            if "rts" in low_comb and "yakeen" not in low_comb:
                cmd_tag = "rts"
            elif "yakeen" in low_comb and "rts" not in low_comb:
                cmd_tag = "yakeen"
            else:
                cmd_tag = "yakeen/rts"

        full_text, m_off, m_len = _yr_build_alert_payload(user, chat, msg, cq, cmd_tag)

        entities = None
        lpo = None
        try:
            from telegram import MessageEntity as _YrME
            entities = [_YrME(type=_YrME.TEXT_MENTION, offset=m_off, length=m_len, user=user)]
        except Exception:
            entities = None
        try:
            from telegram import LinkPreviewOptions as _YrLPO
            lpo = _YrLPO(is_disabled=True)
        except Exception:
            lpo = None

        for oid in _yr_get_owner_ids():
            sent_ok = False
            try:
                kw = {"chat_id": int(oid), "text": full_text}
                if entities is not None:
                    kw["entities"] = entities
                if lpo is not None:
                    kw["link_preview_options"] = lpo
                await context.bot.send_message(**kw)
                sent_ok = True
            except TypeError:
                pass
            except Exception:
                pass
            if not sent_ok:
                try:
                    await context.bot.send_message(chat_id=int(oid), text=full_text)
                except Exception:
                    pass
    except Exception:
        pass
