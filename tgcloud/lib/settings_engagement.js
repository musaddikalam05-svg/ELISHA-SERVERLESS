import { db, kv } from 'sdk';
import { eq } from 'sdk/db';
import { groups, users } from '../schema.js';
import { canManageGroupSettings, escapeHtml, getIstParts, sendTempReply, safeKvDel } from './config.js';
import { getLiveCfg } from './deep_p1_settings_live.js';
import { api } from './tg_api.js';

const key = (id, suffix) => ['engagement', id, suffix].join(':');
const mention = u => '<a href="tg://user?id=' + u.id + '">' + escapeHtml(u.first_name || 'Student') + '</a>';

export async function handleGroupEngagement(msg) {
  if (!['group', 'supergroup'].includes(msg.chat.type) || !msg.from || msg.from.is_bot || msg.sender_chat) return false;
  const match = /^\/(kudos|performance|kill|studybuddy|autotag|scheduletag|recurring)(?:@elisha_m_bot)?(?:\s+([\s\S]+))?$/i.exec((msg.text || '').trim());
  if (!match) return false;
  const cmd = match[1].toLowerCase(), arg = match[2] || '';
  const id = msg.chat.id, from = msg.from, target = msg.reply_to_message?.from;
  const cfg = await getLiveCfg(id);
  const reply = text => sendTempReply(id, text, { threadId: msg.message_thread_id || 0, deleteAfterSec: 60 });
  const toggle = { kudos: 'eng_kudos', performance: 'eng_performance', kill: 'eng_kill', studybuddy: 'eng_matching',
    autotag: 'bc_autotag', scheduletag: 'bc_scheduled', recurring: 'bc_recurring' }[cmd];
  if (toggle.startsWith('bc_') && !await canManageGroupSettings(id, from.id)) return true;
  if (!cfg[toggle]) {
    await reply('This feature is off in /settings.');
    return true;
  }
  if (cmd === 'performance') {
    const user = await db.select().from(users).where(eq(users.id, from.id)).get();
    const kudos = await kv.get(key(id, 'kudos:' + from.id));
    await reply(mention(from) + ' · Correct answers ' + (user?.correctCount || 0) + '/' + (user?.attemptCount || 0) + ' · Group kudos ' + (kudos || 0));
  } else if (cmd === 'kudos' || cmd === 'kill') {
    if (!target || target.is_bot || target.id === from.id) await reply('Reply to another member’s message.');
    else if (cmd === 'kill') await reply('🎮 ' + mention(from) + ' tagged ' + mention(target) + ' out of the round!');
    else {
      const once = key(id, ['award', from.id, target.id, getIstParts().dayKey].join(':'));
      if (await kv.compareAndSwap(once, null, true, { ttl: 86400 }).then(r => r.ok)) {
        const count = await kv.incr(key(id, 'kudos:' + target.id), 1);
        await reply('👏 ' + mention(target) + ' received kudos! Total ' + count);
      } else await reply('You already gave this member kudos today.');
    }
  } else if (cmd === 'studybuddy') {
    const slot = key(id, 'buddy');
    const prev = await kv.get(slot);
    const pair = prev?.id && prev.id !== from.id;
    const saved = await kv.compareAndSwap(slot, prev, pair ? { id: 0 } : { id: from.id, first_name: from.first_name }, { ttl: 1800 });
    if (!saved.ok) await reply('Another member just joined the queue. Try /studybuddy again.');
    else if (pair) await reply('🤝 Study partners for this session: ' + mention(prev) + ' and ' + mention(from));
    else await reply('Waiting for another /studybuddy for 30 minutes.');
  } else {
    // Require an explicit schedule and message. A toggle alone never sends a broadcast.
    const schedule = /^([01]\d|2[0-3]):([0-5]\d)\s+([\s\S]{1,1500})$/.exec(arg);
    const slot = key(id, toggle);
    if (arg === 'off') {
      await safeKvDel(slot);
      await reply('Schedule cleared.');
    } else if (!schedule || (cmd !== 'recurring' && (!target || target.is_bot))) {
      await reply('Use /' + cmd + ' HH:MM message (IST)' + (cmd === 'recurring' ? '.' : ' in reply to the member to tag.') + ' Use /' + cmd + ' off to clear.');
    } else {
      await kv.set(slot, { minute: Number(schedule[1])*60 + Number(schedule[2]), text: schedule[3], thread: msg.message_thread_id || 0,
        tag: cmd === 'recurring' ? '' : mention(target) });
      await reply('Saved ' + (cmd === 'scheduletag' ? 'one-time' : 'daily') + ' schedule for ' + arg.slice(0,5) + ' IST.');
    }
  }
  return true;
}

export async function tickGroupEngagement() {
  const { dayKey, minuteOfDay } = getIstParts();
  for (const { id } of await db.select().from(groups).all()) {
    const cfg = await kv.get('elisha:setlive_v1:' + id) || { bc_recurring: true };
    for (const mode of ['eng_pep', 'bc_autotag', 'bc_scheduled', 'bc_recurring']) {
      if (!cfg[mode]) continue;
      const slot = key(id, mode);
      const job = mode === 'eng_pep' ? { minute: 480, text: '📚 Start with one focused study block. Pick a topic, practise five questions, and review every mistake.' } : await kv.get(slot);
      if (!job || job.minute !== minuteOfDay) continue;
      const sent = slot + ':' + dayKey;
      if (!(await kv.compareAndSwap(sent, null, true, { ttl: 86400 })).ok) continue;
      try {
        await api.sendMessage({ chat_id: id, text: (job.tag ? job.tag + ' ' : '') + escapeHtml(job.text), parse_mode: 'HTML',
          ...(job.thread ? { message_thread_id: job.thread } : {}) });
        if (mode === 'bc_scheduled') await safeKvDel(slot);
      } catch {
        await safeKvDel(sent);
      }
    }
  }
}
