import { db, cache, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq, and } from 'sdk/db';
import {
  totalSilenceSettings,
  chupLocks,
  bioLinkSettings,
  memberStickerSettings,
  memberStickerUsers,
  bannedStickers,
  approvedMembers,
  bannedWords,
  wordTriggers,
  groupWarnings,
  nightModeTopics,
  quietModeSettings,
} from '../schema.js';
import {
  escapeHtml,
  getGroupSettingsMap,
  getIstParts,
  isChatAdmin,
  isOwner,
  parseBoolSetting,
  notifyOwnerDm,
  nowSec,
  safeRun,
  sendTempReply,
} from './config.js';
import { getLiveCfg } from './deep_p1_settings_live.js';
import { containsQr } from './qr_guard.js';
import { hydrateAdvSettings } from './settings_ui.js';
import { workerResolveEntity } from './worker_client.js';
import { getMemberApprovePerms } from './approve_perms.js';
import { isMemberStickerBlocked } from './phase6_studios.js';
import { getQuietNotifCaption } from './phase9_studios.js';
import { shouldDeleteByStickerModes } from './phase12_studios.js';
import { sendBannedWordModAlert, sendBioLinkModAlert } from './deep_p6_guard_vault.js';

import { getLinkTypeRules } from './ui_clone_p2_linktypes.js';

const LINK_RE = /(?:https?:\/\/|t\.me\/|telegram\.me\/|www\.|@[a-zA-Z0-9_]{4,})/i;
const ADULT_RE = /\b(?:porn|xxx|xvideos|xnxx|pornhub|onlyfans|nudes?|sexchat|chut|lund|bobs|vagene)\b/i;

async function notice(msg,title,reason,action='delete',ok=false,seconds=1800) {
  const id=msg.from?.id || msg.sender_chat?.id;
  const name=escapeHtml((msg.from?.first_name || msg.sender_chat?.title || 'Member').slice(0,32));
  const key=['guard_notice',msg.chat.id,id,title.replace(/[^a-zA-Z0-9]/g,'')].join(':');
  if (!await cache.add(key,true,{ttl:15})) return;
  let line='🗑️ <b>Action:</b> Message removed.';
  if (ok && action==='mute') line='🔇 <b>Action:</b> Message deleted &amp; member muted for '+(seconds/60)+' minutes'+(seconds===21600?' (6 hours)':'')+'.';
  if (ok && action==='ban') line='🔨 <b>Action:</b> Message deleted &amp; member banned.';
  if (ok && action==='kick') line='👢 <b>Action:</b> Message deleted &amp; member kicked.';
  if (ok && action==='warn') line='⚠️ <b>Action:</b> Message deleted &amp; member warned.';
  await api.sendMessage({chat_id:msg.chat.id,parse_mode:'HTML',
    text:'🛡️ <b>'+escapeHtml(title)+'</b>\n\n👤 <b>Member:</b> <a href="tg://user?id='+id+'">'+name+'</a> (<code>'+id+'</code>)\n'+line+'\n📌 <b>Reason:</b> '+escapeHtml(reason),
    ...(msg.message_thread_id ? {message_thread_id:msg.message_thread_id}:{})});
}

export async function isApprovedMember(chatId, userId) {
  const row = await db
    .select()
    .from(approvedMembers)
    .where(and(eq(approvedMembers.chatId, chatId), eq(approvedMembers.userId, userId)))
    .get().catch(() => null);
  return Boolean(row);
}

// Both chat_member and the join service message can describe the same arrivals.
// Track a rolling window, then mark only those newcomers. Never rewrite Telegram
// permissions (doing so would interfere with captcha or an existing mute).
export async function trackRaidJoins(chatId, members) {
  const cfg = await getLiveCfg(chatId);
  if (!cfg.raid_protection) return;
  const ids = [...new Set(members.filter(m => m?.id && !m.is_bot).map(m => m.id))];
  if (!ids.length) return;
  const key = `raid:${chatId}:${cfg.raid_epoch || 0}`, now = nowSec();
  let prev = await kv.get(key);
  for (let i = 0; i < 8; i++) {
    const active = prev?.until > now;
    const joins = active ? {} : Object.fromEntries(Object.entries(prev?.joins || {}).filter(([,t]) => t > now-10));
    for (const id of ids) joins[id] ??= now;
    const burst = Object.keys(joins).length >= 5;
    const until = active ? prev.until : burst ? now + 120 : 0;
    if (!active) {
      const result = await kv.compareAndSwap(key, prev, { joins: burst ? {} : joins, until }, { ttl: burst ? 120 : 10 });
      if (!result.ok) { prev = result.value; continue; }
    }
    if (until) {
      for (const id of Object.keys(joins)) await kv.set(`raid_member:${chatId}:${id}`, { until, epoch: cfg.raid_epoch || 0 }, { ttl: 120 });
    }
    return;
  }
}

// Check all URLs, including hidden targets, independently.
async function blockedLink(msg, settings) {
  const text = msg.text || msg.caption || '';
  const links = text.match(/(?:https?:\/\/|www\.|(?:t|telegram)\.(?:me|dog)\/)[^\s<>,]+|\b(?:[\w-]+\.)+(?:com|net|org|in|io|me|co|gg|xyz|site|online|live|app|dev|link|ly|to|be)\b(?:\/[^\s<>,]*)?/gi) || [];
  for (const ent of msg.entities || msg.caption_entities || []) {
    if (ent.type === 'text_link' && ent.url) links.push(ent.url);
    if (ent.type === 'url') links.push(text.slice(ent.offset, ent.offset + ent.length));
  }
  let blocked = false;
  const saved = await kv.get('elisha:ltr_v100:chat:' + msg.chat.id);
  const rules = saved ? await getLinkTypeRules(msg.chat.id, 'chat') : null;
  for (const link of links) {
    const url = link.toLowerCase().replace(/^https?:\/\//, '');
    const host = url.split(/[/?#\\]/)[0].split('@').pop().replace(/:\d+$/, '');
    const domain = (...names) => names.some(n => host === n || host.endsWith('.' + n));
    if (domain('bit.ly','tinyurl.com','cutt.ly','t.co','rb.gy','clck.ru') ||
        /free[-_]?(?:robux|nitro|spin|gift|money|crypto|airdrop|bonus|claim|reward)|grabify|iplogger|airdrop|claim[-_]?now|wallet[-_]?connect|seed[-_]?phrase|kyc[-_]?update/.test(url)) { if (!rules || !rules[domain('bit.ly','tinyurl.com','cutt.ly','t.co','rb.gy','clck.ru')?'shorteners':'scam_betting']) return 'scam'; continue; }
    let type = 'other';
    if (domain('t.me','telegram.me','telegram.dog')) {
      const path = url.split('/')[1]?.split(/[?#]/)[0];
      if (path && (path === msg.chat.username?.toLowerCase() || path === 'elisha_m_bot')) {
        if (!rules || rules[path === 'elisha_m_bot' ? 'elisha_bot' : 'same_group']) continue;
        blocked = true; continue;
      }
      type = /^\w+bot$/.test(path) ? 'tg_bot' : 'tg_group';
    } else if (domain('youtube.com','youtu.be')) type = 'youtube';
    else if (domain('instagram.com')) type = 'instagram';
    else if (domain('whatsapp.com','wa.me')) type = 'whatsapp';
    else if (domain('facebook.com','fb.com')) type = 'facebook';
    else if (domain('twitter.com','x.com')) type = 'twitter';
    else if (domain('discord.gg','discord.com')) type = 'discord';
    else if (domain('tiktok.com','snapchat.com','snap.com')) type = 'tiktok';
    const category = ({tg_bot:'telegram_bot',tg_group:'telegram_group',twitter:'twitter_x',tiktok:'tiktok_snap',other:'website'})[type] || type;
    let cat = category;
    if (domain('drive.google.com','docs.google.com','google.com')) cat='google_drive';
    else if (domain('github.com','stackoverflow.com','gitlab.com')) cat='github_code';
    else if (domain('linkedin.com','threads.net')) cat='linkedin_threads';
    else if (domain('reddit.com','pinterest.com','quora.com')) cat='reddit_pinterest';
    else if (/\.edu(?:\.|$)|ncert|nta\.ac\.in/.test(host)) cat='education';
    if (ADULT_RE.test(url)) cat='adult';
    if (rules ? !rules[cat] : !settings['link_allow_' + type]) blocked = true;
  }
  return blocked ? 'link' : '';
}

async function penalize(chatId, userId, action, reason, seconds = 1800) {
  const target = { chat_id: chatId, user_id: userId };
  if (action === 'warn') return addWarning(chatId, userId, reason);
  if (action === 'mute') {
    const until_date = seconds === 0 ? 0 : nowSec() + (seconds >= 60 ? seconds : 1800);
    return api.restrictChatMember({ ...target, permissions: { can_send_messages: false }, until_date }).catch(() => false);
  }
  if (action === 'kick' || action === 'ban') {
    const banned = await api.banChatMember({ ...target, ...(action === 'kick' ? { until_date: nowSec() + 60 } : {}) }).catch(() => false);
    if (banned && action === 'kick') return api.unbanChatMember({ ...target, only_if_banned: true }).catch(() => false);
    return banned;
  }
  return false;
}

export async function checkGroupMessageGuards(msg, edited = false) {
  const chatId = msg.chat.id;
  const userId = msg.from?.id;
  const threadId = msg.message_thread_id || 0;
  const raw = await getGroupSettingsMap(chatId);
  const adv = hydrateAdvSettings(raw);
  const remove = async (reason, key = '', quiet = false) => {
    const action = key ? raw['pun_' + key] || 'delete' : 'delete';
    if (action === 'off') return false;
    await api.deleteMessage({chat_id:chatId,message_id:msg.message_id});
    if (key && action !== 'delete') await penalize(chatId,userId,action,reason,Number(raw['dur_' + key] || 30)*60);
    if (adv.log_channel) await api.sendMessage({
      chat_id:Number(adv.log_channel),parse_mode:'HTML',
      text:'🧹 <b>ELISHA moderation</b>\nGroup: <code>'+chatId+'</code>\nUser: '+escapeHtml((msg.from?.first_name || 'Unknown sender')+' ('+(userId || msg.sender_chat?.id)+')')+'\nReason: '+escapeHtml(reason)+'\n'+escapeHtml((msg.text || msg.caption || '').slice(0,700))
    });
    if (!quiet) await notice(msg,reason,reason,action,action !== 'delete',Number(raw['dur_'+key] || 30)*60);
    return true;
  };

  if (msg.new_chat_members?.length) await trackRaidJoins(chatId, msg.new_chat_members).catch(() => {});

  // Service message auto-delete rules
  if (adv.delete_joined && Array.isArray(msg.new_chat_members) && msg.new_chat_members.length) {
    await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id });
  }
  if (adv.delete_left && msg.left_chat_member) {
    await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id });
  }
  if ((adv.delete_pinned && msg.pinned_message) || (adv.delete_chat_photo && (msg.new_chat_photo || msg.delete_chat_photo || msg.new_chat_title))) {
    await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id });
  }

  if (msg.pinned_message || msg.new_chat_members || msg.left_chat_member || msg.new_chat_photo || msg.delete_chat_photo || msg.new_chat_title) return false;

  // Channel auto-posts / sender_chat guard
  if (msg.sender_chat && msg.sender_chat.id !== chatId) {
    if (adv.block_channel_posts || (adv.remove_channel_autoposts && msg.is_automatic_forward)) {
      return remove('Channel post blocked', adv.block_channel_posts?'block_channel_posts':'remove_channel_autoposts');
    }
  }

  if (!userId || msg.sender_chat?.id === chatId || msg.from?.is_bot) return false;
  const rawText = (msg.text || msg.caption || '').trim();

  if (await isOwner(userId)) return false;
  const admin = await isChatAdmin(chatId, userId);
  const approved = admin || (await isApprovedMember(chatId, userId));

  // 1. Per-user /chup lock
  const chup = await db
    .select()
    .from(chupLocks)
    .where(and(eq(chupLocks.chatId, chatId), eq(chupLocks.userId, userId)))
    .get().catch(() => null);
  if (chup && (chup.untilTs === 0 || chup.untilTs > nowSec())) {
    await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id });
    return true;
  }

  // 1b. Personal Mute (`/personalmute`) enforcement across groups (with timed expiry!)
  const pMutes = await kv.get('elisha:personal_mutes').catch(() => null);
  const pmRec = pMutes && pMutes[`${chatId}:${userId}`];
  if (pmRec && (!pmRec.untilTs || pmRec.untilTs === 0 || pmRec.untilTs > nowSec())) {
    await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id });
    return true;
  }

  // 1c. STICKER SILENCE v91 + Topic-Scoped Sticker Delete Mode (runs even for admins if admins_only / all!)
  if (await shouldDeleteByStickerModes(msg, { admin, approved: approved && !admin })) {
    await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id });
    return true;
  }

  // Enforce Total Silence & Emergency Mute even for approved members UNLESS their specific toggle is ON!
  {
    const isExemptTopic = threadId > 0 && String(raw[`exempt_topic_${threadId}`] || '') === '1';
    const appPerms = approved && !admin ? await getMemberApprovePerms(chatId, userId) : null;
    if (!admin && adv.lock_general_topic && threadId === 0 && !appPerms?.general_mute) {
      if (await remove('General topic locked','lock_general_topic')) return true;
    }
    if (!isExemptTopic && adv.emergency_mute && !appPerms?.emergency_mute && !(admin && parseBoolSetting(raw.emergency_admins_exempt, true))) {
      await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id });
      return true;
    }
    if (!admin && !isExemptTopic && !appPerms?.total_silence) {
      const tsRow = await db.select().from(totalSilenceSettings).where(eq(totalSilenceSettings.chatId, chatId)).get().catch(() => null);
      if (tsRow && tsRow.enabled) {
        await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id });
        return true;
      }
    }
    // Live Night Mode & Class Mode IST window enforcement (all msgs/stickers/media — from nightmode.py & mute_media_guard.py!)
    if (!isExemptTopic) {
      const qm = await db.select().from(quietModeSettings).where(eq(quietModeSettings.chatId, chatId)).get().catch(() => null);
      if (qm && (qm.nightEnabled || qm.dayEnabled)) {
        const curMin = getIstParts().minuteOfDay;
        const inNight = Boolean(qm.nightEnabled && isMinuteInWindow(curMin, qm.nightStartMinute, qm.nightEndMinute));
        const inDay = Boolean(qm.dayEnabled && isMinuteInWindow(curMin, qm.dayStartMinute, qm.dayEndMinute));
        if ((inNight && !appPerms?.night_mode && !(admin && parseBoolSetting(raw.night_admins_exempt, qm.nightAdminsExempt ?? true))) ||
            (inDay && !appPerms?.class_mode && !(admin && parseBoolSetting(raw.day_admins_exempt, qm.dayAdminsExempt ?? true)))) {
          await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id });
          return true;
        }
      }
    }
  }

  if (!approved) {
    const raid = await kv.get(`raid_member:${chatId}:${userId}`).catch(() => null);
    if (raid?.until > nowSec() && !msg.new_chat_members && !msg.left_chat_member) {
      const cfg = await getLiveCfg(chatId);
      if (cfg.raid_protection && raid.epoch === (cfg.raid_epoch || 0)) {
        return remove('Raid Protection Triggered');
      }
    }
    if (adv.block_qr && await containsQr(msg)) {
      await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id });
      const action = raw.qr_punishment || 'mute';
      const ok = await penalize(chatId, userId, action, 'QR code', 21600);
      await notice(msg,'QR Code Blocker Triggered','Sending images or stickers containing QR codes is not allowed in this group.',action,ok,21600);
      return true;
    }

    // 3. Delete /commands if enabled
    if (adv.delete_commands && rawText.startsWith('/')) {
      await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id });
      return true;
    }

    // 4. Need @username & No links in Name
    if (adv.need_username && !msg.from?.username) {
      if (await remove('Username required', 'need_username')) return true;
    }
    const fullName = `${msg.from?.first_name || ''} ${msg.from?.last_name || ''}`;
    if (adv.need_photo) {
      const photos = await api.getUserProfilePhotos({ user_id: userId, limit: 1 }).catch(() => null);
      if (photos?.total_count === 0) {
        if (await remove('Profile photo required', 'need_photo')) return true;
      }
    }
    if (adv.must_join_channel) {
      const membership = await api.getChatMember({ chat_id: adv.must_join_channel, user_id: userId }).catch(() => null);
      if (membership && (['left', 'kicked'].includes(membership.status) || membership.is_member === false)) {
        return remove('Required channel membership');
      }
    }
    if ((adv.no_name_links && LINK_RE.test(fullName)) || (adv.adult_names && ADULT_RE.test(fullName))) {
      if (await remove('Restricted member name',adv.no_name_links && LINK_RE.test(fullName)?'no_name_links':'adult_names')) return true;
    }

    // Only inspect Telegram metadata, never infer content from an unlabelled image.
    const media = msg.video || msg.animation || msg.document || msg.audio || msg.sticker || msg.photo;
    if (raw.pun_adult_media !== 'off' && adv.adult_media && media && ADULT_RE.test([media.file_name, media.set_name, msg.caption].join(' '))) {
      await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id });
      const ok = await penalize(chatId, userId, raw.pun_adult_media || adv.adult_media_action, 'Adult media', Number(raw.dur_adult_media || adv.adult_media_mute_mins)*60);
      await notice(msg,'Adult Media Blocked','Adult media is not allowed.',raw.pun_adult_media || adv.adult_media_action,ok,Number(raw.dur_adult_media || adv.adult_media_mute_mins)*60);
      return true;
    }

    for (const [key,value] of Object.entries({
      media_photo:msg.photo,media_video:msg.video,media_voice:msg.voice,media_audio:msg.audio,
      media_document:msg.document && !msg.animation,media_sticker:msg.sticker,media_gif:msg.animation,
      media_round_video:msg.video_note,media_contact:msg.contact,media_location:msg.location || msg.venue,media_poll:msg.poll
    })) {
      if (!adv[key] && value && await remove('Media type blocked',key)) return true;
    }
    if (msg.sticker && await isMemberStickerBlocked(chatId,userId)) return remove('Member sticker lock');

    // 6. Forwards
    if (!adv.forwards_allowed && (msg.forward_origin || msg.forward_from || msg.forward_from_chat)) {
      if (await remove('Forwarded messages blocked','forwards_allowed')) return true;
    }

    // 7. Length, Mentions, Hashtags, Alphabets, Adult Text
    if (rawText || (msg.entities || msg.caption_entities || []).some(e=>e.type==='text_link')) {
      if ((adv.max_length > 0 && rawText.length > adv.max_length) || (adv.min_length > 0 && rawText.length < adv.min_length)) {
        return remove('Message length limit');
      }
      if (adv.max_mentions > 0 && Math.max((rawText.match(/@[a-zA-Z0-9_]{3,}/g)||[]).length, (msg.entities || msg.caption_entities || []).filter(e=>['mention','text_mention'].includes(e.type)).length) > adv.max_mentions) {
        if (await remove('Mention limit', 'max_mentions')) return true;
      }
      if (adv.max_hashtags > 0 && (rawText.match(/#[a-zA-Z0-9_]+/g) || []).length > adv.max_hashtags) {
        if (await remove('Hashtag limit', 'max_hashtags')) return true;
      }
      for (const [key,re] of Object.entries({alpha_latin:/[a-z]/i,alpha_arabic:/[\u0600-\u06ff]/,alpha_cyrillic:/[\u0400-\u04ff]/,alpha_cjk:/[\u4e00-\u9fff\u3040-\u30ff]/,alpha_korean:/[\uac00-\ud7af]/,alpha_devanagari:/[\u0900-\u097f]/})) {
        if (!adv[key] && re.test(rawText) && await remove('Alphabet blocked',key)) return true;
      }
      if (adv.adult_filter && ADULT_RE.test(rawText) && await remove('Adult text blocked','adult_filter')) return true;
      const blocked = adv.block_links && await blockedLink(msg, adv);
      if (blocked) {
        await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id });
        const action = blocked === 'scam' ? raw.scam_link_punishment || 'ban' : raw.link_punishment || 'delete';
        const ok = await penalize(chatId, userId, action, 'Blocked ' + blocked);
        await notice(msg,blocked === 'scam'?'Scam Link Blocked':'Link Restriction Triggered','This link is not allowed in this group.',action,ok);
        return true;
      }
    }

    // 8. Count new messages only. Editing must not increment flood strikes.
    const fl = Number(adv.flood_limit || 0);
    if (!edited && fl >= 2) {
      const fk = ['flood', chatId, userId, fl].join(':');
      const cnt = await cache.incr(fk, 1, { ttl: 10 }).catch(() => 1);
      if (cnt > fl) {
        await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id });
        if (cnt === fl + 1) {
          const action = raw.flood_punishment || 'mute';
          const ok = await penalize(chatId,userId,action,'Flood');
          await notice(msg,'Flood Protection Triggered','Too many messages in a short time.',action,ok);
        }
        return true;
      }
    }

    // 9. Banned Stickers + Sticker Pass
    if (msg.sticker || msg.animation) {
      if (msg.sticker) {
        const setName = String(msg.sticker.set_name || '');
        const uniq = String(msg.sticker.file_unique_id || '');
        const banned = await db.select().from(bannedStickers).where(eq(bannedStickers.chatId, chatId)).all().catch(() => []);
        if (banned.some((b) => (setName && b.setOrId === setName) || (uniq && b.setOrId === uniq))) {
          await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id });
          return true;
        }
      }
      const sp = await db.select().from(memberStickerSettings).where(eq(memberStickerSettings.chatId, chatId)).get().catch(() => null);
      if (sp && sp.enabled) {
        const holder = await db.select().from(memberStickerUsers).where(and(eq(memberStickerUsers.chatId, chatId), eq(memberStickerUsers.userId, userId))).get().catch(() => null);
        if (!holder) {
          await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id });
          if (await cache.add(`sp_warn:${chatId}:${userId}`, 1, { ttl: 120 }).catch(() => false)) {
            await sendTempReply(
              chatId,
              `🎟 <b>Sticker Pass Required!</b>\n${escapeHtml(msg.from.first_name || 'Member')}, Daily All-Day Quiz mein <b>20+ correct (60%+ accuracy)</b> score karke Sticker Pass unlock karo ✨`,
              { threadId, deleteAfterSec: 12 }
            );
          }
          return true;
        }
      }
    }

    // 10. Banned Words
    if (adv.banned_words_enabled && rawText) {
      const bwords = await db.select().from(bannedWords).where(eq(bannedWords.chatId, chatId)).all().catch(() => []);
      const low = rawText.toLowerCase();
      const normalized = parseBoolSetting(raw.bw_ai_detect, true) ? low.normalize('NFKC').replace(/[\u200b-\u200f\ufeff]/g, '') : low;
      for (const bw of bwords) {
        if (bw.word && (low.includes(bw.word.toLowerCase()) || normalized.includes(bw.word.toLowerCase()))) {
          await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id });
          await penalize(chatId, userId, raw.bw_punishment || 'mute', 'Banned word', Number(raw.bw_mute_duration ?? 30) * 60);
          if (await cache.add(`bw_alert:${chatId}:${userId}`, 1, { ttl: 30 }).catch(() => false)) {
            await sendBannedWordModAlert({ chatId, threadId: msg.message_thread_id || 0, user: msg.from, matchedWord: bw.word, rawText, muted: (raw.bw_punishment || 'mute') === 'mute' });
          }
          return true;
        }
      }
    }

    // 11. Bio-Link Pro (cached Railway Telethon bio lookup)
    const bioRow = await db.select().from(bioLinkSettings).where(eq(bioLinkSettings.chatId, chatId)).get().catch(() => null);
    if (bioRow && bioRow.enabled) {
      const ck = `bio_link_flag:${userId}`;
      let flagged = await cache.get(ck).catch(() => null);
      if (flagged === null) {
        const res = await workerResolveEntity(userId, true);
        if (res && res.ok) {
          flagged = LINK_RE.test(String(res.bio || '')) ? 'yes' : 'no';
          await cache.set(ck, flagged, { ttl: 1800 }).catch(() => {});
        }
      }
      if (flagged === 'yes') {
        await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id });
        if (await cache.add(`bio_warn:${chatId}:${userId}`, 1, { ttl: 180 }).catch(() => false)) {
          await sendBioLinkModAlert({ chatId, threadId: msg.message_thread_id || 0, user: msg.from, detectedType: 'restricted bio link', muted: false }).catch(() => {});
        }
        return true;
      }
    }
  }

  if (edited) return false;

  // 12. @admin call
  if (adv.admin_call && /(?:^|\s)@admin\b/i.test(rawText)) {
    if (await cache.add(`admin_call:${chatId}`, 1, { ttl: adv.admin_call_cooldown }).catch(() => false)) {
      await notifyOwnerDm(`🚨 <b>@admin Alert</b> in <b>${escapeHtml(msg.chat.title || String(chatId))}</b>\nBy: ${escapeHtml(msg.from.first_name || 'User')} (<code>${userId}</code>)\nMsg: ${escapeHtml(rawText.slice(0, 200))}`);
      await sendTempReply(chatId, '🚨 Admins have been alerted!', { replyTo: msg.message_id, threadId, deleteAfterSec: 12 });
    }
  }

  // 13. Word Triggers
  if (rawText && !rawText.startsWith('/')) {
    const trig = await db
      .select()
      .from(wordTriggers)
      .where(and(eq(wordTriggers.chatId, chatId), eq(wordTriggers.triggerWord, rawText.toLowerCase())))
      .get().catch(() => null);
    if (trig && trig.replyValue) {
      try {
        if (trig.replyType === 'sticker') {
          await api.sendSticker({ chat_id: chatId, sticker: trig.replyValue, reply_to_message_id: msg.message_id, ...(threadId ? { message_thread_id: threadId } : {}) });
        } else {
          await api.sendMessage({ chat_id: chatId, text: trig.replyValue, parse_mode: 'HTML', reply_to_message_id: msg.message_id, ...(threadId ? { message_thread_id: threadId } : {}) });
        }
      } catch {
        // ignore
      }
    }
  }
  return false;
}

export async function addWarning(chatId, userId, reason = 'Rule violation') {
  const cur = await db
    .select()
    .from(groupWarnings)
    .where(and(eq(groupWarnings.chatId, chatId), eq(groupWarnings.userId, userId)))
    .get().catch(() => null);
  const next = (cur?.count || 0) + 1;
  await safeRun(
    db
      .insert(groupWarnings)
      .values({ chatId, userId, count: next, lastReason: reason, updatedAt: nowSec() })
      .onConflictDoUpdate({
        target: [groupWarnings.chatId, groupWarnings.userId],
        set: { count: next, lastReason: reason, updatedAt: nowSec() },
      })
  );
  const cfg = await getLiveCfg(chatId);
  if (next >= cfg.warn_limit && ['mute', 'kick', 'ban'].includes(cfg.warn_punishment) &&
      !(await isOwner(userId)) && !(await isChatAdmin(chatId, userId))) {
    if (await penalize(chatId, userId, cfg.warn_punishment, 'Warning limit', Number(cfg.warn_duration_seconds))) {
      await safeRun(db.delete(groupWarnings).where(and(eq(groupWarnings.chatId, chatId), eq(groupWarnings.userId, userId))));
    }
  }
  return next;
}

function isMinuteInWindow(nowMin, startMin, endMin) {
  if (startMin === endMin) return false;
  if (startMin < endMin) return nowMin >= startMin && nowMin < endMin;
  return nowMin >= startMin || nowMin < endMin;
}

export async function tickScheduledModes() {
  const { minuteOfDay } = getIstParts();

  const nmRows = await db.select().from(nightModeTopics).all().catch(() => []);
  for (const r of nmRows) {
    if (!r.enabled && !r.dayEnabled && r.lastState === 'open') continue;
    const inNight = r.enabled && isMinuteInWindow(minuteOfDay, r.nightStartMinute, r.nightEndMinute);
    const inDay = r.dayEnabled && isMinuteInWindow(minuteOfDay, r.dayStartMinute, r.dayEndMinute);
    const desired = inNight ? 'night_closed' : inDay ? 'day_closed' : 'open';
    if (desired === r.lastState) continue;
    try {
      if (r.threadId > 0) {
        if (desired === 'open') await api.reopenForumTopic({ chat_id: r.chatId, message_thread_id: r.threadId });
        else await api.closeForumTopic({ chat_id: r.chatId, message_thread_id: r.threadId });
      } else {
        await api.setChatPermissions({
          chat_id: r.chatId,
          permissions: { can_send_messages: desired === 'open', can_send_photos: desired === 'open', can_send_videos: desired === 'open', can_send_other_messages: desired === 'open' },
        });
      }
      await safeRun(db.update(nightModeTopics).set({ lastState: desired, updatedAt: nowSec() }).where(and(eq(nightModeTopics.chatId, r.chatId), eq(nightModeTopics.threadId, r.threadId))));
    } catch {
      // ignore
    }
  }

  const qmRows = await db.select().from(quietModeSettings).all().catch(() => []);
  for (const q of qmRows) {
    if (!q.dayEnabled && !q.nightEnabled && q.lastState === 'open') continue;
    const inNight = q.nightEnabled && isMinuteInWindow(minuteOfDay, q.nightStartMinute, q.nightEndMinute);
    const inDay = q.dayEnabled && isMinuteInWindow(minuteOfDay, q.dayStartMinute, q.dayEndMinute);
    const desired = inNight || inDay ? 'quiet_guard' : 'open';
    if (desired === q.lastState) continue;
    try {
      // Quiet mode is enforced per message. Global permission changes would
      // block exempt topics, approved members and the /kickme escape command.
      if (q.lastState === 'quiet') {
        // Complete the last global lock created by the older scheduler.
        await api.setChatPermissions({ chat_id: q.chatId, permissions: {
          can_send_messages: true, can_send_photos: true, can_send_videos: true, can_send_other_messages: true,
        } });
      }
      if (desired === 'quiet_guard') {
        const mode = inNight ? 'night' : 'day';
        const cap = await getQuietNotifCaption(q.chatId, mode);
        const button = await kv.get(['elisha:qbtn_v1', q.chatId, mode].join(':'));
        const markup = button?.enabled && button.name && button.url ? { inline_keyboard: [[{ text: button.name, url: button.url }]] } : undefined;
        await api.sendMessage({ chat_id: q.chatId, text: cap, parse_mode: 'HTML', ...(markup ? { reply_markup: markup } : {}) }).catch(() => {});
      }
      await safeRun(db.update(quietModeSettings).set({ lastState: desired, updatedAt: nowSec() }).where(eq(quietModeSettings.chatId, q.chatId)));
    } catch {
      // ignore
    }
  }
}
