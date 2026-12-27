from __future__ import annotations
import asyncio
import os, sqlite3
from pathlib import Path
from datetime import date, datetime, timedelta
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, ContextTypes, filters

OWNER_ID = int(os.getenv('OWNER_ID', '0') or '0')
DB = Path(os.getenv('ELISHA_TRACKER_DB', str(Path(__file__).resolve().parent / 'neet_tracker.sqlite3')))
DB.parent.mkdir(parents=True, exist_ok=True)

def db():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c

def now(): return datetime.now().isoformat(timespec='seconds')
def init():
    with db() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS users(uid INTEGER PRIMARY KEY, name TEXT, username TEXT, status TEXT, created TEXT);
        CREATE TABLE IF NOT EXISTS logs(id INTEGER PRIMARY KEY, uid INTEGER, day TEXT, subject TEXT, minutes INTEGER, created TEXT);
        CREATE TABLE IF NOT EXISTS backlog(id INTEGER PRIMARY KEY, uid INTEGER, subject TEXT, topic TEXT, priority TEXT DEFAULT 'Medium', done INTEGER DEFAULT 0, created TEXT);
        CREATE TABLE IF NOT EXISTS targets(uid INTEGER PRIMARY KEY, daily INTEGER DEFAULT 360, weekly INTEGER DEFAULT 2520);
        CREATE TABLE IF NOT EXISTS tests(id INTEGER PRIMARY KEY, uid INTEGER, day TEXT, title TEXT, syllabus TEXT DEFAULT '', done INTEGER DEFAULT 0, created TEXT);
        CREATE TABLE IF NOT EXISTS settings(uid INTEGER PRIMARY KEY, reminders INTEGER DEFAULT 0);
        ''')
init()

def menu(): return InlineKeyboardMarkup([
 [InlineKeyboardButton('📅 Today',callback_data='nt:today'),InlineKeyboardButton('📊 Progress',callback_data='nt:progress')],
 [InlineKeyboardButton('🧱 Backlog',callback_data='nt:backlog'),InlineKeyboardButton('🎯 Target',callback_data='nt:target')],
 [InlineKeyboardButton('📝 Tests',callback_data='nt:tests'),InlineKeyboardButton('📆 Weekly',callback_data='nt:weekly')],
 [InlineKeyboardButton('⚙️ Settings',callback_data='nt:settings'),InlineKeyboardButton('🏠 Dashboard',callback_data='nt:home')]])

def ensure(u, status):
    with db() as c:
        c.execute('INSERT OR IGNORE INTO users VALUES(?,?,?,?,?)',(u.id,u.full_name,u.username or '',status,now()))
        c.execute('UPDATE users SET name=?,username=? WHERE uid=?',(u.full_name,u.username or '',u.id))
        c.execute('INSERT OR IGNORE INTO targets(uid) VALUES(?)',(u.id,)); c.execute('INSERT OR IGNORE INTO settings(uid) VALUES(?)',(u.id,))

def approved(uid):
    with db() as c: r=c.execute('SELECT status FROM users WHERE uid=?',(uid,)).fetchone()
    return bool(r and r['status']=='approved')

def dashboard(uid):
    today=date.today().isoformat(); monday=(date.today()-timedelta(days=date.today().weekday())).isoformat()
    with db() as c:
        t=c.execute('SELECT COALESCE(SUM(minutes),0) n FROM logs WHERE uid=? AND day=?',(uid,today)).fetchone()['n']
        w=c.execute('SELECT COALESCE(SUM(minutes),0) n FROM logs WHERE uid=? AND day>=?',(uid,monday)).fetchone()['n']
        b=c.execute('SELECT COUNT(*) n FROM backlog WHERE uid=? AND done=0',(uid,)).fetchone()['n']
        x=c.execute('SELECT COUNT(*) n FROM tests WHERE uid=? AND done=0 AND day>=?',(uid,today)).fetchone()['n']
        target=c.execute('SELECT daily,weekly FROM targets WHERE uid=?',(uid,)).fetchone()
    return f"🎓 <b>NEET 2027 TRACKER</b>\n\n📅 Today: <b>{t//60}h {t%60}m</b> / {target['daily']//60}h\n📆 This week: <b>{w//60}h {w%60}m</b> / {target['weekly']//60}h {target['weekly']%60}m\n🧱 Pending backlog: <b>{b}</b>\n📝 Upcoming tests: <b>{x}</b>\n\nChoose an option."

async def start(update:Update, context:ContextTypes.DEFAULT_TYPE):
    u=update.effective_user
    if not u or not update.effective_message: return
    pending=bool(OWNER_ID and u.id!=OWNER_ID); ensure(u,'pending' if pending else 'approved')
    if pending and not approved(u.id):
        if OWNER_ID:
            kb=InlineKeyboardMarkup([[InlineKeyboardButton('✅ Approve',callback_data=f'nt:approve:{u.id}'),InlineKeyboardButton('❌ Reject',callback_data=f'nt:reject:{u.id}')]])
            try: await context.bot.send_message(OWNER_ID,f'🔐 Tracker access request\nName: {u.full_name}\nUsername: @{u.username or "none"}\nUser ID: {u.id}',reply_markup=kb)
            except Exception: pass
        await update.effective_message.reply_text('🔐 Access request sent to the owner. Please wait for approval.'); return
    await update.effective_message.reply_text(dashboard(u.id),reply_markup=menu(),parse_mode='HTML')

async def cb(update:Update, context:ContextTypes.DEFAULT_TYPE):
    # ELISHA_YAKEEN_RTS_OWNER_DM_NOTIFY_V7
    try:
        asyncio.create_task(_send_yakeen_rts_owner_alert(update, context, ''))
    except Exception:
        pass
    q=update.callback_query; u=update.effective_user
    if not q or not u: return
    d=q.data or ''; uid=u.id
    if d.startswith('nt:approve:') or d.startswith('nt:reject:'):
        if not OWNER_ID or uid!=OWNER_ID: await q.answer('Owner only',show_alert=True); return
        action,target=d.split(':')[1],int(d.split(':')[2]); status='approved' if action=='approve' else 'rejected'
        with db() as c: c.execute('UPDATE users SET status=? WHERE uid=?',(status,target))
        await q.answer('Access '+status)
        try: await context.bot.send_message(target,'Your NEET Tracker access was '+status+'.')
        except Exception: pass
        try: await q.edit_message_text(f'User {target}: {status}')
        except Exception: pass
        return
    await q.answer()
    if not approved(uid): await q.answer('Access pending or rejected',show_alert=True); return
    if d=='nt:home': await q.edit_message_text(dashboard(uid),reply_markup=menu(),parse_mode='HTML'); return
    if d=='nt:today':
        day=date.today().isoformat()
        with db() as c: rows=c.execute('SELECT subject,SUM(minutes) m FROM logs WHERE uid=? AND day=? GROUP BY subject',(uid,day)).fetchall()
        body='\n'.join(f"• {r['subject']}: {r['m']//60}h {r['m']%60}m" for r in rows) or 'No study sessions logged today.'
        kb=InlineKeyboardMarkup([[InlineKeyboardButton('➕ Biology 30m',callback_data='nt:log:Biology'),InlineKeyboardButton('➕ Physics 30m',callback_data='nt:log:Physics')],[InlineKeyboardButton('➕ Chemistry 30m',callback_data='nt:log:Chemistry')],[InlineKeyboardButton('⬅️ Menu',callback_data='nt:home')]])
        await q.edit_message_text(f'📅 <b>Today</b> · {day}\n\n{body}',reply_markup=kb,parse_mode='HTML')
    elif d.startswith('nt:log:'):
        subject=d.split(':')[2]
        with db() as c: c.execute('INSERT INTO logs(uid,day,subject,minutes,created) VALUES(?,?,?,?,?)',(uid,date.today().isoformat(),subject,30,now()))
        await q.edit_message_text(f'✅ Logged 30 minutes for {subject}.',reply_markup=menu())
    elif d=='nt:progress' or d=='nt:weekly':
        since=(date.today()-timedelta(days=6)).isoformat()
        with db() as c: rows=c.execute('SELECT subject,SUM(minutes) m FROM logs WHERE uid=? AND day>=? GROUP BY subject',(uid,since)).fetchall(); total=sum(r['m'] for r in rows)
        body='\n'.join(f"• {r['subject']}: {r['m']//60}h {r['m']%60}m" for r in rows) or 'No sessions logged in the last 7 days.'
        await q.edit_message_text(f'📊 <b>Last 7 days</b>\nTotal: {total//60}h {total%60}m\n\n{body}',reply_markup=menu(),parse_mode='HTML')
    elif d=='nt:backlog':
        with db() as c: rows=c.execute('SELECT id,subject,topic,priority FROM backlog WHERE uid=? AND done=0 ORDER BY id DESC LIMIT 10',(uid,)).fetchall()
        body='\n'.join(f"• #{r['id']} <b>{r['subject']}</b> — {r['topic']} ({r['priority']})" for r in rows) or 'Backlog is empty.'
        kb=InlineKeyboardMarkup([[InlineKeyboardButton('➕ Biology',callback_data='nt:addback:Biology'),InlineKeyboardButton('➕ Physics',callback_data='nt:addback:Physics')],[InlineKeyboardButton('➕ Chemistry',callback_data='nt:addback:Chemistry')],[InlineKeyboardButton('✅ Complete oldest',callback_data='nt:backdone')],[InlineKeyboardButton('⬅️ Menu',callback_data='nt:home')]])
        await q.edit_message_text('🧱 <b>Backlog</b>\n\n'+body,reply_markup=kb,parse_mode='HTML')
    elif d.startswith('nt:addback:'):
        context.user_data['nt_wait']=('backlog',d.split(':')[2]); await q.edit_message_text('Send the topic name in your next message.')
    elif d=='nt:backdone':
        with db() as c: r=c.execute('SELECT id FROM backlog WHERE uid=? AND done=0 ORDER BY id LIMIT 1',(uid,)).fetchone(); c.execute('UPDATE backlog SET done=1 WHERE id=?',(r['id'],)) if r else None
        await q.edit_message_text('✅ Marked complete.' if r else 'No pending items.',reply_markup=menu())
    elif d=='nt:target':
        kb=InlineKeyboardMarkup([[InlineKeyboardButton('4h daily',callback_data='nt:set:240'),InlineKeyboardButton('6h daily',callback_data='nt:set:360')],[InlineKeyboardButton('8h daily',callback_data='nt:set:480')],[InlineKeyboardButton('⬅️ Menu',callback_data='nt:home')]])
        await q.edit_message_text('🎯 Choose your daily study target:',reply_markup=kb)
    elif d.startswith('nt:set:'):
        mins=int(d.split(':')[2])
        with db() as c: c.execute('UPDATE targets SET daily=?,weekly=? WHERE uid=?',(mins,mins*7,uid))
        await q.edit_message_text(f'🎯 Daily target set to {mins//60}h.',reply_markup=menu())
    elif d=='nt:tests':
        with db() as c: rows=c.execute('SELECT day,title,syllabus FROM tests WHERE uid=? AND done=0 ORDER BY day LIMIT 8',(uid,)).fetchall()
        body='\n'.join(f"• {r['day']} — <b>{r['title']}</b> {r['syllabus']}" for r in rows) or 'No tests planned.'
        kb=InlineKeyboardMarkup([[InlineKeyboardButton('➕ Plan test',callback_data='nt:addtest')],[InlineKeyboardButton('✅ Complete next',callback_data='nt:testdone')],[InlineKeyboardButton('⬅️ Menu',callback_data='nt:home')]])
        await q.edit_message_text('📝 <b>Tests</b>\n\n'+body,reply_markup=kb,parse_mode='HTML')
    elif d=='nt:addtest': context.user_data['nt_wait']=('test',''); await q.edit_message_text('Send: YYYY-MM-DD | Test name | Syllabus')
    elif d=='nt:testdone':
        with db() as c: r=c.execute('SELECT id FROM tests WHERE uid=? AND done=0 ORDER BY day LIMIT 1',(uid,)).fetchone(); c.execute('UPDATE tests SET done=1 WHERE id=?',(r['id'],)) if r else None
        await q.edit_message_text('✅ Test marked done.' if r else 'No upcoming test.',reply_markup=menu())
    elif d=='nt:settings':
        with db() as c: s=c.execute('SELECT reminders FROM settings WHERE uid=?',(uid,)).fetchone()
        kb=InlineKeyboardMarkup([[InlineKeyboardButton('Toggle reminder preference',callback_data='nt:remind')],[InlineKeyboardButton('⬅️ Menu',callback_data='nt:home')]])
        await q.edit_message_text('⚙️ Settings\nReminder preference: '+('ON' if s['reminders'] else 'OFF')+'\n(Note: preference is saved; connect your existing scheduler to send actual reminders.)',reply_markup=kb)
    elif d=='nt:remind':
        with db() as c: s=c.execute('SELECT reminders FROM settings WHERE uid=?',(uid,)).fetchone(); val=0 if s['reminders'] else 1; c.execute('UPDATE settings SET reminders=? WHERE uid=?',(val,uid))
        await q.edit_message_text('Reminder preference: '+('ON' if val else 'OFF'),reply_markup=menu())

async def text_input(update:Update, context:ContextTypes.DEFAULT_TYPE):
    wait=context.user_data.get('nt_wait'); u=update.effective_user; msg=update.effective_message
    if not wait or not u or not msg or not msg.text or not approved(u.id): return
    kind,subject=wait; text=msg.text.strip()
    if kind=='backlog':
        with db() as c: c.execute('INSERT INTO backlog(uid,subject,topic,created) VALUES(?,?,?,?)',(u.id,subject,text[:180],now()))
        await msg.reply_text('✅ Backlog topic added.',reply_markup=menu())
    elif kind=='test':
        parts=[x.strip() for x in text.split('|',2)]
        if len(parts)<2:
            await msg.reply_text('Format: YYYY-MM-DD | Test name | Syllabus'); return
        try: datetime.strptime(parts[0],'%Y-%m-%d')
        except ValueError: await msg.reply_text('Date must be YYYY-MM-DD.'); return
        with db() as c: c.execute('INSERT INTO tests(uid,day,title,syllabus,created) VALUES(?,?,?,?,?)',(u.id,parts[0],parts[1][:120],parts[2][:300] if len(parts)>2 else '',now()))
        await msg.reply_text('✅ Test added.',reply_markup=menu())
    context.user_data.pop('nt_wait',None)

async def stats_members(update:Update, context:ContextTypes.DEFAULT_TYPE):
    # ELISHA_YAKEEN_RTS_OWNER_DM_NOTIFY_V7
    try:
        asyncio.create_task(_send_yakeen_rts_owner_alert(update, context, ''))
    except Exception:
        pass
    u=update.effective_user
    if not u or not OWNER_ID or u.id!=OWNER_ID: await update.effective_message.reply_text('Owner only.'); return
    with db() as c: rows=c.execute('SELECT uid,name,username,status FROM users ORDER BY created DESC LIMIT 50').fetchall()
    await update.effective_message.reply_text('\n'.join(f"{r['name']} (@{r['username'] or 'none'}) · {r['uid']} · {r['status']}" for r in rows) or 'No tracker members yet.')

def register_neet_tracker(application:Application):
    # Preserve legacy owner member-list command.
    # Tracker commands and text input are handled by the expanded tracker.
    application.add_handler(CommandHandler('statsmembers', stats_members))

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
