# -*- coding: utf-8 -*-
"""app/services/help_center_pro.py — ELISHA Interactive A-to-Z Help & Command Center (v78).

Features:
- Complete A-to-Z live command directory with crisp 1-line English descriptions
- Sleek line-by-line UI with 4 interactive bottom buttons:
    👥 Members  |  🛡️ Admin  |  👑 Owner (Strict Owner-Only Lock)  |  ✨ Others
- Full Alphabetical A–Z Index (role-filtered: non-owners NEVER see Owner commands!)
- Seamless integration with both `/help` (DM & Groups) and `/start` -> `📘 Help & Commands`
- Callback namespace strictly `^elhelp:` on free group=-21 (zero collision with existing handlers)
"""
from __future__ import annotations

import html
import math
import os
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import ContextTypes

HTML = ParseMode.HTML
_AZ_PER_PAGE = 22


def _get_owner_ids(context: ContextTypes.DEFAULT_TYPE | None = None) -> set[int]:
    ids: set[int] = {int(os.getenv("OWNER_ID", "8949872235"))}
    try:
        from app.config.owners import get_owner_ids
        ids.update(int(x) for x in get_owner_ids())
    except Exception:
        pass
    if context and getattr(context, "application", None):
        vals = context.application.bot_data.get("owner_ids", [])
        if isinstance(vals, (list, tuple, set)):
            for v in vals:
                try:
                    ids.add(int(v))
                except (TypeError, ValueError):
                    pass
    return ids


def _is_owner(user_id: int | None, context: ContextTypes.DEFAULT_TYPE | None = None) -> bool:
    return bool(user_id and int(user_id) in _get_owner_ids(context))


# ==============================================================================
# COMPLETE LIVE A-TO-Z COMMAND CATALOG (SHORT ENGLISH DESCRIPTIONS)
# ==============================================================================
MEMBER_PAGES: list[tuple[str, str, list[tuple[str, str]]]] = [
    (
        "📚 Study, Books, Quizzes & Profile",
        "Core NEET/JEE study tools, PDFs, quizzes, syllabus & leaderboards.",
        [
            ("/books", "Search the group study library with AI & get 1-tap DM PDFs"),
            ("/countdown", "Show today's live NEET/JEE exam countdown card"),
            ("/find", "Global AI book & PDF hunter by title or book photo"),
            ("/formulasheet", "Generate a quick chapter formula sheet PDF"),
            ("/join", "Get the official Scholars Kingdom community invite"),
            ("/menu", "Open the interactive quiz & study menu in DM"),
            ("/neetdays", "Display remaining days to NEET exam with live card"),
            ("/newquiz", "Create and launch a custom quiz in DM"),
            ("/profile", "View your quiz stats, rank & performance card"),
            ("/questions", "Generate custom practice questions PDF"),
            ("/richest", "View the top points & quiz leaderboard in the group"),
            ("/rts", "View upcoming RTS / NRTS mock test syllabus & schedule"),
            ("/scanbooks", "Scan and index available study PDFs in the group"),
            ("/scheduledquizzes", "View upcoming scheduled quizzes in DM"),
            ("/shortnotes", "Generate crisp revision short-notes PDF"),
            ("/skip", "Skip the current active quiz question"),
            ("/start", "Start ELISHA bot & open the welcome home screen"),
            ("/take", "Claim or participate in an active group quiz/task"),
            ("/yakeen", "View Yakeen 2.0 NEET test schedule & full syllabus"),
            ("/yptlist", "View the YPT study group tracking list"),
        ],
    ),
    (
        "🎨 Mini Apps, Stickers, Fonts & Utilities",
        "Creative tools, standalone Mini Apps, AI threads & member utilities.",
        [
            ("/aajao", "Call & welcome group members with arrival alert"),
            ("/academy", "Launch the ELISHA Academy Pro Mini App"),
            ("/app", "Open the main ELISHA Study & Quiz Mini App"),
            ("/del_own_msgs", "Delete your own indexed messages in this group"),
            ("/delete_my_messages", "Erase your own recent indexed group messages"),
            ("/font", "Style any text with 100+ Unicode fonts & symbols"),
            ("/fonts", "Open the Stylish Unicode Font & Symbol Studio"),
            ("/help", "Open this interactive A–Z Help & Command Center"),
            ("/info", "View detailed user or group profile information"),
            ("/kickme", "Self-kick yourself from the group for fun/break"),
            ("/miniapp", "Open the ELISHA Academy Mini App launcher"),
            ("/newthread", "Create a fresh private AI sidebar thread in DM"),
            ("/packstudio", "Launch Sticker Studio Pro Mini App (Clone/Merge/Shapes)"),
            ("/paysupport", "Send a Telegram Stars payment support message to owner"),
            ("/report", "Report a message or member directly to group admins"),
            ("/sticker", "Create glowing 3D Neon moving sticker (Group) / Studio (DM)"),
            ("/stickerstudio", "Open Sticker Studio Pro Mini App in DM"),
            ("/threads", "Manage your private DM sidebar AI threads"),
        ],
    ),
    (
        "🤫 Whispers, Name History & Chat Archive",
        "Private burn/anonymous whispers (reply or target) & SangMata lookups.",
        [
            ("/whisper", "Send a secret whisper card (reply or @user)"),
            ("/ch", "Check interactive user chat history (reply or @user)"),
            ("/namehistory", "View recorded past names of a user (reply in group)"),
            ("/nh", "View combined Name & Username history (reply or @user)"),
            ("/unh", "View recorded past usernames of a user (reply or @user)"),
            ("/usernamehistory", "View username change history (reply in group)"),
            ("/whois", "Quick profile, Name & Username history lookup"),
        ],
    ),
]

ADMIN_PAGES: list[tuple[str, str, list[tuple[str, str]]]] = [
    (
        "🛡️ Moderation, Bans, Mutes & Cleanup",
        "Group admin enforcement, spam shields & message cleanup tools.",
        [
            ("/antispam", "Configure group/topic anti-spam, link & flood guards"),
            ("/approve", "Approve a trusted member to bypass group restrictions"),
            ("/approved", "List all approved members in the current group"),
            ("/ban", "Permanently ban a member from the group (reply)"),
            ("/clear", "Clear recent human messages in the current topic"),
            ("/delete", "Delete indexed messages by period (e.g. /delete 1d|2d|3d)"),
            ("/deluser", "Delete all recent indexed messages from a specific user"),
            ("/excepexamtopic", "Exempt this topic from Emergency, Class & Night Mode"),
            ("/kick", "Kick a member from the group (they can rejoin later)"),
            ("/mute", "Mute a member in the group (reply or duration)"),
            ("/protect", "Toggle message/topic protection rules in the group"),
            ("/setfloodlimit", "Set the anti-flood message rate threshold"),
            ("/stickermute", "Enable automatic sticker cleanup in the current topic"),
            ("/unapprove", "Remove a member from the approved list"),
            ("/unban", "Lift an active ban on a member"),
            ("/unmute", "Unmute a muted member (respects owner locks)"),
            ("/unwarn", "Remove a warning from a member (reply)"),
            ("/warn", "Issue a formal warning to a member (reply)"),
            ("/warns", "Check total warnings for a member (reply)"),
        ],
    ),
    (
        "⚙️ Group Modes, Quizzes & Announcements",
        "Topic setup, night/day schedules, reactions, shayari & quiz routing.",
        [
            ("/daymode", "Disable night silence and switch group back to Day Mode"),
            ("/nightmode", "Enable Night Mode quiet hours in the group"),
            ("/pollannouncement", "Set the current topic for poll announcements"),
            ("/profileoff", "Disable member quiz profile cards in this group"),
            ("/profileon", "Enable member quiz profile cards in this group"),
            ("/reactionoff", "Disable automatic smart reactions in this group"),
            ("/reactionon", "Enable automatic smart reactions in this group"),
            ("/reactions", "Open Smart Reactions configuration panel"),
            ("/reactiontopic", "Bind or toggle smart reactions for the current topic"),
            ("/roastoff", "Disable roast mode in the current group"),
            ("/roaston", "Enable roast mode in the current group"),
            ("/roaststatus", "Check current roast mode status for this group"),
            ("/setalldayquiz", "Set the current topic as the All-Day Quiz channel"),
            ("/setdript", "Register this group/topic as a Drip Practice destination"),
            ("/setliveleaderboard", "Assign this topic for live quiz leaderboards"),
            ("/setquiz", "Configure the main quiz destination for this group"),
            ("/shayari", "Enable daily shayari posts in the current topic"),
            ("/shayarioff", "Disable shayari posts in the current topic"),
            ("/stopdript", "Stop or manage active Drip Practice in this topic"),
            ("/topic_welcome", "Set the dedicated topic for member welcome cards"),
            ("/welcomeoff", "Disable welcome messages in the current group"),
            ("/welcomeon", "Enable welcome messages in the current group"),
            ("/yakeen5", "Refresh and post the Yakeen test announcement card"),
            ("/yakeenannouncement", "Register this topic for Yakeen test announcements"),
        ],
    ),
]

OWNER_PAGES: list[tuple[str, str, list[tuple[str, str]]]] = [
    (
        "👑 Core Controls, Modes, Vault & System",
        "BotFather native modes, Cloud Vault backups, RAM guard & access control.",
        [
            ("/autoleave", "Configure auto-leaving from unapproved groups"),
            ("/backupnow", "Instantly push all DBs, env & state to Cloud Vault"),
            ("/biodetecter", "Configure Bio Link Detector scan & penalties"),
            ("/bot2bot", "Configure Bot-to-Bot anti-loop firewall & whitelist"),
            ("/botaccess", "Approve or revoke group access to ELISHA bot"),
            ("/cancel", "Cancel any active owner setup wizard in DM"),
            ("/dashboard", "Open the full Owner Live Analytics Dashboard"),
            ("/demote_admin", "Demote a group admin (reply to their message)"),
            ("/forcebackup", "Force full Cloud Vault snapshot immediately"),
            ("/guardmode", "Open Guard Gate Mini App join-request panel"),
            ("/leavegroup", "Make ELISHA leave a selected group cleanly"),
            ("/menuaccess", "Grant private DM quiz menu access to a User ID"),
            ("/menustatus", "List all users with private DM menu access"),
            ("/mod", "Open the centralized Moderation Control Dashboard"),
            ("/modes", "Open Master Native Modes, Inline, Whisper & History Hub"),
            ("/mybots", "Manage connected sub-bots via Bot Management Mode"),
            ("/promote_admin", "Promote a member to admin with custom rights"),
            ("/ram", "Inspect live 512MB Render cgroup RAM & trigger trim"),
            ("/restart", "Safely restart ELISHA bot from Owner DM"),
            ("/savestate", "Alias to immediately sync all SQLite DBs to Vault"),
            ("/scanadmins", "Scan and sync admin lists across saved groups"),
            ("/scandeleteusers", "Scan and clean deleted Telegram accounts in groups"),
            ("/secretary", "Open Business Secretary Pro & Away Mode panel"),
            ("/setminiappurl", "Update the public HTTPS base URL for Mini Apps"),
            ("/settings", "Open global ELISHA Owner Settings panel"),
            ("/syncnow", "Immediately push all live databases & configs to Vault"),
            ("/vault", "Open Cloud Vault Pro backup & restore control panel"),
        ],
    ),
    (
        "🧠 AI Keys, Group AI, Doubt Solver & Voice",
        "Multi-provider AI rotation, Doubt Solver Control Center & Voice Studio.",
        [
            ("/aikeyadd", "Add a new Groq / Gemini / AI API key to the pool"),
            ("/aikeychange", "Switch or rotate the active AI key slot"),
            ("/aikeydel", "Remove an invalid or expired AI API key"),
            ("/aikeystatus", "Check live health & quotas of all AI key pools"),
            ("/aioff", "Turn OFF Group AI replies in the current group"),
            ("/aion", "Turn ON Group AI replies in the current group"),
            ("/aistatus", "Check Group AI status & active personality mode"),
            ("/dmaioff", "Disable automatic AI replies in private DMs"),
            ("/dmaion", "Enable automatic AI replies in private DMs"),
            ("/doubtadd", "Enable Doubt Solver in current group/topic (alias)"),
            ("/doubtremove", "Disable Doubt Solver in current group/topic (alias)"),
            ("/doubtsolver", "Open Multi-Group & Forum Doubt Solver Control Center"),
            ("/dsadd", "1-tap enable Doubt Solver in current group or topic"),
            ("/dsremove", "1-tap disable Doubt Solver in current group or topic"),
            ("/elishavoice", "Open Google Smiling Voice TTS Studio (alias)"),
            ("/groupai", "Open the Group AI multi-group & personality panel"),
            ("/ownerai", "Open Owner natural-language AI command controls"),
            ("/voice", "Configure ELISHA Voice Studio & speech synthesis"),
        ],
    ),
    (
        "🎯 AutoQuiz, Question Bank & Study Tracker",
        "24x7 AI question generator, AutoQuiz scheduler, Quiz Reader & Trackers.",
        [
            ("/aibank", "Manage the AI-generated Question Bank database"),
            ("/aiquestions", "Open 24x7 AI Question Generator control studio"),
            ("/alldayquiz", "Open All-Day Quiz Pro scheduling control panel"),
            ("/autoquiz", "Open Daily AutoQuiz master status & control panel"),
            ("/autoquizcount", "Set number of questions per daily AutoQuiz run"),
            ("/autoquizhelp", "Show detailed AutoQuiz configuration reference"),
            ("/autoquizlead", "Configure AutoQuiz leaderboard posting"),
            ("/autoquizoff", "Disable daily automated quiz scheduling"),
            ("/autoquizon", "Enable daily automated quiz scheduling"),
            ("/autoquizset", "Assign subject for a specific weekday (e.g. MON Physics)"),
            ("/autoquizsetgroup", "Bind the current group/topic as AutoQuiz target"),
            ("/autoquizsettime", "Set custom IST launch time for daily AutoQuiz"),
            ("/autoquizstatus", "Show active AutoQuiz schedule, target & timer"),
            ("/autoquiztest", "Trigger an immediate test run of AutoQuiz"),
            ("/autoquiztimer", "Set per-question countdown seconds for AutoQuiz"),
            ("/drippractice", "Open Drip Practice random deck control studio"),
            ("/livequestions", "View real-time Question Bank count & chapter drilldown"),
            ("/neettracker", "Open the NEET Study Tracker & daily progress studio"),
            ("/qbaudit", "Run AI Question Bank accuracy & duplicate audit"),
            ("/qgate", "Manage Quarantine Gate for flagged questions"),
            ("/quizreader", "Configure Quiz Reader auto-import from topics"),
            ("/quizreadercancel", "Abort active Quiz Reader setup wizard"),
            ("/quizreaderid", "Display current chat ID and forum topic ID"),
            ("/quizreaderlist", "List all configured Quiz Reader source topics"),
            ("/quizreaderoff", "Disable Quiz Reader auto-capture"),
            ("/quizreaderstatus", "View active Quiz Reader status & stats"),
            ("/statsmembers", "View member NEET study & activity statistics"),
            ("/studycancel", "Cancel active Study Tracker setup flow"),
            ("/studytracker", "Open NEET/JEE Daily Study Tracker control panel"),
            ("/todayquiz", "Launch or manage Today's Special Quiz session"),
            ("/tracker", "Shortcut to open the Study Tracker admin studio"),
            ("/uploadsyllabus", "Upload a batch syllabus PDF into ELISHA database"),
        ],
    ),
    (
        "📣 DM Broadcasts, Scholars, History & Tagging",
        "Turbo DM pool, Scholars promo, SangMata, Chat Archive & Tag Blast.",
        [
            ("/blast", "Launch a promotional message blast across targets"),
            ("/cancelreply", "Cancel an active tag/mention reply session"),
            ("/cdreport", "View Daily Countdown DM broadcast delivery report"),
            ("/chatautomation", "Open Telethon Userbot Chat Automation bridge"),
            ("/chathistory", "Fetch full PNG & HTML Chat History for any user"),
            ("/chathistory_test", "Preview a sample 2-user Chat History PNG card"),
            ("/delchathistory", "Delete saved chat archive logs for a user"),
            ("/dminbox", "Open Owner DM Inbox to read incoming user DMs"),
            ("/dmreply", "Reply to a user DM directly through ELISHA"),
            ("/dmreport", "Open Bidirectional DM Forensic Archive & Search"),
            ("/dmsent", "View history of outgoing DMs sent by ELISHA"),
            ("/dmuser", "Send a direct message to any user ID via ELISHA"),
            ("/first3", "Open First-3 / top-performer reward controls"),
            ("/give", "Owner-only reward/points grant command"),
            ("/joinreqdm", "Configure instant auto-DM on channel/group join requests"),
            ("/promo", "Open Promo Hub campaign creator & tracker"),
            ("/promostats", "View live click & conversion stats for DM promos"),
            ("/recoverstarts", "Recover missing /start DM users via Telethon logs"),
            ("/sangmata", "Open SangMata Pro Name/Username tracker panel"),
            ("/sangmataoff", "Disable SangMata profile change alerts"),
            ("/sangmataon", "Enable SangMata profile change alerts"),
            ("/scandmstarts", "Scan & sync active reachable DM user pool"),
            ("/scholars", "Open Scholars Kingdom DM broadcast & series studio"),
            ("/secret", "Create an owner-managed secret announcement"),
            ("/sentcard", "Send a formatted media/card broadcast to targets"),
            ("/sentstop", "Stop an active scheduled or live broadcast"),
            ("/senttext", "Send a formatted text broadcast to targets"),
            ("/stoptag", "Immediately stop an active Tag Blast mention run"),
            ("/tagmention", "Configure custom member mention tagging"),
            ("/tagsettings", "Configure Tag Blast batch size & speed"),
            ("/tagstatus", "Check status of running or completed Tag Blasts"),
            ("/voting", "Open Voting Studio Pro poll & campaign manager"),
        ],
    ),
    (
        "🔐 Locks, Filters, Cleanup, Menus & Rebrand",
        "Total silence, banned words, custom command menus, SendFile & Rebrand.",
        [
            ("/addban", "Add a word or phrase to the global banned-words list"),
            ("/allowrebrand", "Grant a user permission to use Rebrand uploads"),
            ("/banmutestatus", "Check auto-mute duration for banned-word triggers"),
            ("/canceldeleteown", "Cancel an active Delete-Own cleanup task"),
            ("/chup", "Activate high-speed Owner-only silence lock in group"),
            ("/delban", "Remove a word from the banned-words list"),
            ("/deleteown", "Bulk-delete your own messages in a target group"),
            ("/destinations", "Manage saved SendFile target groups/channels"),
            ("/Fileuploadoff", "Disable Rebrand file uploads (Owner DM only)"),
            ("/Fileuploadon", "Enable Rebrand file uploads (Owner DM only)"),
            ("/groupcommands", "Inspect saved custom command menus for groups"),
            ("/listban", "List all currently blocked banned words"),
            ("/lockreactions", "Lock group reactions so non-owners cannot react"),
            ("/mutegroup", "Enable Total Silence across a selected group"),
            ("/personalmute", "Manage personal per-user silent mute locks"),
            ("/rebrandbrand", "Configure custom brand header/watermark for Rebrand"),
            ("/rebrandtarget", "Set a Rebrand output destination group/topic"),
            ("/rebrandtargets", "View or manage all Rebrand output destinations"),
            ("/rebrandunwatch", "Stop watching a source topic for auto-rebrand"),
            ("/rebrandwatch", "Watch a source topic for automatic file rebranding"),
            ("/removegroupcommands", "Remove custom bot command menu from a group"),
            ("/resetgroupcommands", "Reset a group's command menu back to defaults"),
            ("/revokerebrand", "Revoke a user's Rebrand upload permission"),
            ("/sendfile", "Forward/send a rebranded or queued file to targets"),
            ("/sendingoff", "Pause outgoing SendFile delivery queue"),
            ("/sendingon", "Resume outgoing SendFile delivery queue"),
            ("/setallgroupcommands", "Apply a shared command menu to all groups"),
            ("/setbanmute", "Set mute duration for banned-word violations"),
            ("/setgroupcommands", "Customize visible slash commands for one group"),
            ("/setrebrandnotes", "Configure footer notes attached to rebranded files"),
            ("/topicdelete", "Bulk-delete messages inside a specific forum topic"),
            ("/topicinspect", "Inspect message counts & metadata of a forum topic"),
            ("/UI", "Open Group UI Message Studio to customize bot texts"),
            ("/uicancel", "Cancel an active Group UI Studio edit session"),
            ("/unblock", "Clear owner mute/block lock on a user"),
            ("/unchup", "Lift an active /chup silence lock in the group"),
            ("/unlockreactions", "Remove reaction lock so members can react again"),
            ("/unmuteall", "Lift all active mutes & /chup locks in the group"),
            ("/unmutegroup", "Disable Total Silence in a selected group"),
        ],
    ),
]

OTHERS_PAGES: list[tuple[str, str, list[tuple[str, str]]]] = [
    (
        "⚡ Inline Mode (@Elisha_m_bot Anywhere)",
        "Type @Elisha_m_bot inside ANY chat or group to use live inline cards:",
        [
            ("@Elisha_m_bot @user msg", "Send Burn, Anonymous or Secret inline whisper"),
            ("@Elisha_m_bot burn @user msg", "Send a one-time Burn-after-reading whisper"),
            ("@Elisha_m_bot anon @user msg", "Send an Anonymous whisper (sender hidden)"),
            ("@Elisha_m_bot aburn @user msg", "Send an Anonymous one-time Burn whisper"),
            ("@Elisha_m_bot name @user", "Live SangMata Name & Username history card"),
            ("@Elisha_m_bot history @user 7d", "Live interactive Chat History card (24h/7d/30d/All)"),
            ("@Elisha_m_bot ask <question>", "Instant interactive Elisha AI answer card"),
            ("@Elisha_m_bot quiz <topic>", "Interactive 4-option verified NEET/JEE MCQ"),
            ("@Elisha_m_bot test", "Share upcoming Yakeen 2.0 Test & Syllabus card"),
            ("@Elisha_m_bot series", "Share today's UDAAN / Khamosh Khat episode"),
        ],
    ),
    (
        "🚀 Natural Triggers, Mini Apps & Smart Studios",
        "Hands-free triggers & standalone web apps built into ELISHA:",
        [
            ("Elisha explain / solve", "Reply to any photo/text doubt in Doubt topics for 2-pass verified handwritten notes + Hinglish"),
            ("/sticker <color> <text>", "Glowing 3D Neon moving sticker in groups (colors: pink, cyan, fire, gold, green, purple, ice, rgb)"),
            ("ELISHA Academy (:8088)", "Full NEET/JEE Mock Tests, QOTD, Notes & Leaderboard Mini App via /app"),
            ("Sticker Studio Pro (:8090)", "Clone packs, link changer, 5 shapes, Sticker↔Emoji whole pack & Merge 2–10 packs via /Stickerstudio"),
            ("Guard Gate (:8089)", "Anti-bot join verification Mini App with Owner-only approval via /guardmode"),
            ("Daily Series Engine", "Automated 113-day morning UDAAN & nightly Khamosh Khat broadcasts"),
            ("ELISHA iska chat history do", "Owner natural-language trigger on reply to pull 2-user PNG chat cards"),
            ("Elisha chup / Elisha bol", "Owner quick phrases to silence or resume Group AI instantly"),
        ],
    ),
]


def _all_commands_for_role(is_owner: bool) -> list[tuple[str, str, str]]:
    """Return sorted A–Z list of `(cmd, desc, role_badge)` filtered strictly by viewer role."""
    seen: set[str] = set()
    rows: list[tuple[str, str, str]] = []

    def _add(pages: list[tuple[str, str, list[tuple[str, str]]]], badge: str) -> None:
        for _, _, items in pages:
            for cmd, desc in items:
                k = cmd.lower()
                if k not in seen:
                    seen.add(k)
                    rows.append((cmd, desc, badge))

    _add(MEMBER_PAGES, "👥")
    _add(ADMIN_PAGES, "🛡️")
    if is_owner:
        _add(OWNER_PAGES, "👑")

    rows.sort(key=lambda x: x[0].lstrip("/").lower())
    return rows


def _total_live_command_count() -> int:
    seen: set[str] = set()
    for grp in (MEMBER_PAGES, ADMIN_PAGES, OWNER_PAGES):
        for _, _, items in grp:
            for cmd, _ in items:
                seen.add(cmd.lower())
    return len(seen)


# ==============================================================================
# VIEW BUILDERS (CLEAN LINE-BY-LINE UI + 4 BOTTOM CATEGORY BUTTONS)
# ==============================================================================
def build_help_home_view(is_owner: bool) -> tuple[str, InlineKeyboardMarkup]:
    total_cmds = _total_live_command_count()
    m_cnt = sum(len(p[2]) for p in MEMBER_PAGES)
    a_cnt = sum(len(p[2]) for p in ADMIN_PAGES)
    o_cnt = sum(len(p[2]) for p in OWNER_PAGES)
    role_tag = "👑 Bot Owner (Full Access)" if is_owner else "👥 Member / Group User"

    text = (
        "✨ <b>ELISHA BOT — INTERACTIVE HELP CENTER</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "<i>Your complete A–Z command guide for Study, AI, Mini Apps, Stickers, Whispers &amp; Moderation.</i>\n\n"
        f"• <b>Live Commands:</b> <code>{total_cmds}+</code> active commands\n"
        f"• <b>Your Access:</b> <b>{role_tag}</b>\n\n"
        "<b>📂 Browse by Category:</b>\n"
        f"<blockquote>"
        f"👥 <b>Members</b> (<code>{m_cnt}</code>) — Study, Books, Quizzes, Mini Apps, Stickers, Whispers &amp; History\n"
        f"🛡️ <b>Admin</b> (<code>{a_cnt}</code>) — Moderation, Anti-Spam, Cleanup, Night Mode &amp; Topic Setup\n"
        f"👑 <b>Owner</b> (<code>{o_cnt}</code>) — Master Panels, AI Keys, AutoQuiz, Vault &amp; Locks <i>(Owner Only)</i>\n"
        f"✨ <b>Others</b> — Inline Mode (<code>@Elisha_m_bot</code>), Doubt Triggers &amp; Standalone Mini Apps"
        f"</blockquote>\n\n"
        "👇 <i>Tap any button below to explore commands line by line:</i>"
    )

    owner_lbl = "👑 Owner" if is_owner else "👑 Owner 🔒"
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("👥 Members", callback_data="elhelp:cat:members:0"),
            InlineKeyboardButton("🛡️ Admin", callback_data="elhelp:cat:admin:0"),
        ],
        [
            InlineKeyboardButton(owner_lbl, callback_data="elhelp:cat:owner:0"),
            InlineKeyboardButton("✨ Others", callback_data="elhelp:cat:others:0"),
        ],
        [
            InlineKeyboardButton("🔤 Full A–Z List", callback_data="elhelp:az:0"),
            InlineKeyboardButton("❌ Close", callback_data="elhelp:close"),
        ],
    ])
    return text, kb


def build_category_view(category: str, page: int, is_owner: bool) -> tuple[str, InlineKeyboardMarkup]:
    cat_map = {
        "members": ("👥 MEMBERS", MEMBER_PAGES),
        "admin": ("🛡️ ADMIN", ADMIN_PAGES),
        "owner": ("👑 OWNER", OWNER_PAGES),
        "others": ("✨ OTHERS", OTHERS_PAGES),
    }
    cat_title, pages = cat_map.get(category, ("👥 MEMBERS", MEMBER_PAGES))
    total_p = len(pages)
    page = max(0, min(page, total_p - 1))
    sec_title, sec_sub, items = pages[page]

    lines = [
        f"{cat_title} <b>— {html.escape(sec_title)}</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"<i>{html.escape(sec_sub)}</i>",
        "",
    ]
    for cmd, desc in items:
        lines.append(f"▸ <code>{html.escape(cmd)}</code> — {html.escape(desc)}")

    lines.append("")
    lines.append(f"📄 <i>Section {page + 1} of {total_p} · {len(items)} items</i>")
    text = "\n".join(lines)

    rows: list[list[InlineKeyboardButton]] = []
    if total_p > 1:
        nav: list[InlineKeyboardButton] = []
        if page > 0:
            nav.append(InlineKeyboardButton("◀ Prev", callback_data=f"elhelp:cat:{category}:{page - 1}"))
        nav.append(InlineKeyboardButton(f"📄 {page + 1}/{total_p}", callback_data="elhelp:noop"))
        if page + 1 < total_p:
            nav.append(InlineKeyboardButton("Next ▶", callback_data=f"elhelp:cat:{category}:{page + 1}"))
        rows.append(nav)

    # Persistent 4-category bottom switcher!
    def _lbl(key: str, base: str) -> str:
        return f"• {base} •" if key == category else base

    owner_txt = _lbl("owner", "👑 Owner" if is_owner else "👑 Owner 🔒")
    rows.append([
        InlineKeyboardButton(_lbl("members", "👥 Members"), callback_data="elhelp:cat:members:0"),
        InlineKeyboardButton(_lbl("admin", "🛡️ Admin"), callback_data="elhelp:cat:admin:0"),
    ])
    rows.append([
        InlineKeyboardButton(owner_txt, callback_data="elhelp:cat:owner:0"),
        InlineKeyboardButton(_lbl("others", "✨ Others"), callback_data="elhelp:cat:others:0"),
    ])
    rows.append([
        InlineKeyboardButton("🔤 A–Z Index", callback_data="elhelp:az:0"),
        InlineKeyboardButton("🏠 Home", callback_data="elhelp:home"),
    ])
    return text, InlineKeyboardMarkup(rows)


def build_az_index_view(page: int, is_owner: bool) -> tuple[str, InlineKeyboardMarkup]:
    all_rows = _all_commands_for_role(is_owner)
    total_p = max(1, math.ceil(len(all_rows) / _AZ_PER_PAGE))
    page = max(0, min(page, total_p - 1))
    chunk = all_rows[page * _AZ_PER_PAGE : (page + 1) * _AZ_PER_PAGE]

    first_ch = chunk[0][0].lstrip("/")[0].upper() if chunk else "A"
    last_ch = chunk[-1][0].lstrip("/")[0].upper() if chunk else "Z"
    scope_lbl = "All Roles (Owner View)" if is_owner else "Members + Admin"

    lines = [
        f"🔤 <b>ELISHA A–Z COMMAND INDEX ({first_ch}–{last_ch})</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"<i>Scope: {scope_lbl} · Total: {len(all_rows)} commands</i>",
        "",
    ]
    for cmd, desc, badge in chunk:
        lines.append(f"{badge} <code>{html.escape(cmd)}</code> — {html.escape(desc)}")

    lines.append("")
    lines.append(f"📄 <i>Page {page + 1} of {total_p}</i>")
    text = "\n".join(lines)

    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton("◀ Prev", callback_data=f"elhelp:az:{page - 1}"))
    nav.append(InlineKeyboardButton(f"📄 {page + 1}/{total_p}", callback_data="elhelp:noop"))
    if page + 1 < total_p:
        nav.append(InlineKeyboardButton("Next ▶", callback_data=f"elhelp:az:{page + 1}"))

    owner_txt = "👑 Owner" if is_owner else "👑 Owner 🔒"
    kb = InlineKeyboardMarkup([
        nav,
        [
            InlineKeyboardButton("👥 Members", callback_data="elhelp:cat:members:0"),
            InlineKeyboardButton("🛡️ Admin", callback_data="elhelp:cat:admin:0"),
        ],
        [
            InlineKeyboardButton(owner_txt, callback_data="elhelp:cat:owner:0"),
            InlineKeyboardButton("✨ Others", callback_data="elhelp:cat:others:0"),
        ],
        [
            InlineKeyboardButton("🏠 Home", callback_data="elhelp:home"),
            InlineKeyboardButton("❌ Close", callback_data="elhelp:close"),
        ],
    ])
    return text, kb


# ==============================================================================
# PUBLIC HANDLERS (`/help`, `/start` Help Button & `elhelp:` Callbacks)
# ==============================================================================
async def send_interactive_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Launch the new interactive /help Command Center (works in DM, Groups & /start callback!)."""
    user = update.effective_user
    msg = update.effective_message
    q = update.callback_query
    is_own = _is_owner(user.id if user else None, context)
    text, kb = build_help_home_view(is_own)

    if q is not None:
        try:
            await q.answer()
        except Exception:
            pass
        if q.message:
            try:
                await q.message.reply_text(
                    text,
                    parse_mode=HTML,
                    reply_markup=kb,
                    disable_web_page_preview=True,
                )
                return
            except Exception:
                pass
    if msg is not None:
        await msg.reply_text(
            text,
            parse_mode=HTML,
            reply_markup=kb,
            disable_web_page_preview=True,
        )


async def help_center_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle all `elhelp:` button taps with STRICT Owner-Only lock on Owner commands!"""
    q = update.callback_query
    user = update.effective_user
    if not q or not user:
        return

    data = str(q.data or "")
    parts = data.split(":")
    act = parts[1] if len(parts) > 1 else "home"
    is_own = _is_owner(user.id, context)

    if act == "noop":
        await q.answer()
        return

    if act == "close":
        await q.answer("Closed")
        try:
            await q.message.delete()
        except Exception:
            try:
                await q.edit_message_reply_markup(reply_markup=None)
            except Exception:
                pass
        return

    # STRICT OWNER-ONLY GUARD: Non-owners can NEVER open the Owner section!
    if act == "cat" and len(parts) >= 3 and parts[2] == "owner":
        if not is_own:
            await q.answer(
                "⛔ Owner Only — You do not have permission to open Owner commands.",
                show_alert=True,
            )
            return

    await q.answer()

    if act == "home":
        text, kb = build_help_home_view(is_own)
    elif act == "cat" and len(parts) >= 3:
        cat = parts[2]
        page = int(parts[3]) if len(parts) >= 4 and parts[3].isdigit() else 0
        text, kb = build_category_view(cat, page, is_own)
    elif act == "az":
        page = int(parts[2]) if len(parts) >= 3 and parts[2].isdigit() else 0
        text, kb = build_az_index_view(page, is_own)
    else:
        text, kb = build_help_home_view(is_own)

    try:
        await q.edit_message_text(
            text,
            parse_mode=HTML,
            reply_markup=kb,
            disable_web_page_preview=True,
        )
    except BadRequest as exc:
        if "not modified" not in str(exc).lower():
            raise
