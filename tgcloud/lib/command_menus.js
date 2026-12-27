import { kv } from 'sdk';
import { api } from './tg_api.js';
import { escapeHtml, getOwnerIds } from './config.js';

export const OWNER_DM_COMMANDS = [{"command":"power","description":"Owner master switch ON/OFF"},{"command": "start", "description": "Open ELISHA home & quick controls"}, {"command": "academy", "description": "Launch ELISHA Academy & Owner Studio Mini App"}, {"command": "settings", "description": "Manage group settings, protections & modes"}, {"command": "dashboard", "description": "Live Owner analytics & control dashboard"}, {"command": "menu", "description": "Interactive Quiz, Study & Library menu"}, {"command": "help", "description": "Complete A-Z Help & Command Center"}, {"command": "mod", "description": "Centralized Moderation Control Dashboard"}, {"command": "botaccess", "description": "Approve or revoke groups using ELISHA"}, {"command": "autoleave", "description": "Auto-leave settings for unapproved groups"}, {"command": "leavegroup", "description": "Make ELISHA leave a selected group cleanly"}, {"command": "mutegroup", "description": "Enable Total Silence on a group"}, {"command": "unmutegroup", "description": "Disable Total Silence on a group"}, {"command": "personalmute", "description": "Manage personal mutes across groups"}, {"command": "sblock", "description": "Silently block a user ID from bot access"}, {"command": "sunblock", "description": "Unblock a silently blocked user ID"}, {"command": "sblocklist", "description": "View & manage silently blocked users"}, {"command": "guardmode", "description": "Guard Gate Mini App join-request panel"}, {"command": "autodmapprove", "description": "Add a user to join-request approvers"}, {"command": "autodmapprovers", "description": "List all join-request approvers"}, {"command": "joinreqdm", "description": "Configure instant Join-Request Auto-DM"}, {"command": "scanadmins", "description": "Sync admin lists across all saved groups"}, {"command": "scandeleteusers", "description": "Scan & clean deleted accounts in groups"}, {"command": "addban", "description": "Add banned words to the profanity filter"}, {"command": "delban", "description": "Remove words from the banned words list"}, {"command": "listban", "description": "View all configured banned words"}, {"command": "setbanmute", "description": "Set ban/mute penalty duration rules"}, {"command": "banmutestatus", "description": "Check current ban/mute penalty settings"}, {"command": "topicdelete", "description": "Configure forum topic auto-deletion rules"}, {"command": "topicinspect", "description": "Inspect indexed messages in forum topics"}, {"command": "deleteown", "description": "Delete bot's own messages in a target chat"}, {"command": "sangmata", "description": "Name & username history tracker panel"}, {"command": "namehistory", "description": "Lookup recorded past names of a user ID"}, {"command": "chathistory", "description": "Inspect recorded chat history of a user"}, {"command": "aiquestions", "description": "24x7 AI Question Generator control studio"}, {"command": "alldayquiz", "description": "All-Day Quiz Pro scheduling & controls"}, {"command": "autoquiz", "description": "Daily AutoQuiz scheduler & status panel"}, {"command": "drippractice", "description": "Drip Practice schedule & deck controls"}, {"command": "newquiz", "description": "Create & launch a custom quiz"}, {"command": "todayquiz", "description": "Launch or manage Today's Quiz"}, {"command": "scheduledquizzes", "description": "View all upcoming scheduled quizzes"}, {"command": "livequestions", "description": "View live question bank stats & status"}, {"command": "yakeen", "description": "Yakeen NEET test schedule & syllabus card"}, {"command": "rts", "description": "RTS / NRTS mock test syllabus card"}, {"command": "uploadsyllabus", "description": "Upload syllabus PDF to create mock test"}, {"command": "aibank", "description": "Manage AI Question Bank database"}, {"command": "qbaudit", "description": "Question Bank Quality Audit & Zero-Error Gate"}, {"command": "quizreader", "description": "Configure Quiz Reader auto-explainer"}, {"command": "studytracker", "description": "Open Study Tracker admin & member view"}, {"command": "statsmembers", "description": "View member study tracker statistics"}, {"command": "yptlist", "description": "View all YPT study registrations"}, {"command": "first3", "description": "Launch First-3 points claim in a group"}, {"command": "books", "description": "Search group study library & get PDFs"}, {"command": "find", "description": "Global AI Book & PDF Hunter"}, {"command": "questions", "description": "Generate custom practice questions PDF"}, {"command": "shortnotes", "description": "Generate crisp revision short-notes PDF"}, {"command": "formulasheet", "description": "Generate chapter formula sheet PDF"}, {"command": "groupai", "description": "Group AI multi-group & personality panel"}, {"command": "doubtsolver", "description": "Multi-Group & Forum Doubt Solver center"}, {"command": "ownerai", "description": "Owner natural-language AI command controls"}, {"command": "aikeystatus", "description": "Check Groq, Gemini & Cloudflare AI keys"}, {"command": "aikeyadd", "description": "Add a new AI API key to the pool"}, {"command": "aikeychange", "description": "Switch or rotate active AI API key"}, {"command": "aikeydel", "description": "Remove an expired or invalid AI key"}, {"command": "dmaion", "description": "Enable automatic AI replies in Owner DM"}, {"command": "dmaioff", "description": "Disable automatic AI replies in Owner DM"}, {"command": "voice", "description": "ELISHA Voice Studio & speech controls"}, {"command": "chatautomation", "description": "Business & Userbot Chat Automation panel"}, {"command": "clone", "description": "Profile Cloner (.copy / .restore) DM Control & Total List"}, {"command": "capurge", "description": "ChatAutomation Group Purge (/delete all, 1d, 2d, 3d) panel"}, {"command": "modes", "description": "Master Native Modes, Inline & Whisper Hub"}, {"command": "secretary", "description": "Business Secretary Pro & Away Mode panel"}, {"command": "bot2bot", "description": "Bot-to-Bot anti-loop firewall & whitelist"}, {"command": "mybots", "description": "Manage connected sub-bots panel"}, {"command": "dmsent", "description": "DM Engagement Engine & Video Story Reels hub"}, {"command": "videostory", "description": "7-Day Video Story Reels Studio (Hinglish + EN)"}, {"command": "dminbox", "description": "View & reply to member DM inbox"}, {"command": "dmuser", "description": "Send a direct DM to a specific User ID"}, {"command": "dmreply", "description": "Reply directly to a member's DM"}, {"command": "dmreport", "description": "Generate DM & study activity reports"}, {"command": "cdreport", "description": "Daily Countdown broadcast & CSV report"}, {"command": "recoverstarts", "description": "Scan & recover reachable DM start users"}, {"command": "promo", "description": "Promo Hub & scheduled community posts"}, {"command": "promostats", "description": "View DM promo & join statistics"}, {"command": "scholars", "description": "Scholars Kingdom promo & DM studio"}, {"command": "voting", "description": "Interactive Voting & Polls Studio"}, {"command": "tagmention", "description": "Configure member tag-mention alerts"}, {"command": "sendfile", "description": "Batch send & rebrand files to destinations"}, {"command": "destinations", "description": "Manage saved file upload destinations"}, {"command": "senttext", "description": "Send formatted text post to a target chat"}, {"command": "sentcard", "description": "Send interactive card post to a target chat"}, {"command": "wordsticker", "description": "Configure Word -> Sticker auto-triggers"}, {"command": "reactions", "description": "Open Smart Reactions configuration panel"}, {"command": "anim", "description": "Global 1-by-1 Char & Word Typewriter Animation Studio"}, {"command": "buttons", "description": "Open 64-Slot Easy Button Studio (DM + Visual Mini App)"}, {"command": "reactionlock", "description": "Open Reaction Lock Pro Dashboard (Group-wise)"}, {"command": "font", "description": "100+ Stylish Unicode Fonts & Symbols Studio"}, {"command": "stickerstudio", "description": "Open Sticker Studio Pro Mini App"}, {"command": "ui", "description": "Group Notification UI & Welcome Studio"}, {"command": "menuaccess", "description": "Grant DM quiz menu access to a User ID"}, {"command": "vault", "description": "Cloud Vault backup & restore control panel"}];
export const MEMBER_DM_COMMANDS = [{"command": "qotd", "description": "Open Question of the Day"}, {"command": "prepvault", "description": "Open Prep Vault study resources"}, {"command": "start", "description": "Start ELISHA & open Welcome Home"}, {"command": "academy", "description": "Open ELISHA Academy Study & Mock Tests App"}, {"command": "books", "description": "Search Study Library & get 1-tap PDFs"}, {"command": "yakeen", "description": "View Yakeen NEET test schedule & syllabus"}, {"command": "rts", "description": "View RTS / NRTS mock test syllabus"}, {"command": "font", "description": "100+ Stylish Unicode Fonts & Symbols Studio"}, {"command": "stickerstudio", "description": "Open Sticker Studio Pro Mini App"}, {"command": "threads", "description": "Manage your private AI sidebar threads"}, {"command": "newthread", "description": "Create a new private AI thread"}, {"command": "join", "description": "Get official Scholars Kingdom invite link"}, {"command": "paysupport", "description": "Contact Owner for payment support"}, {"command": "help", "description": "Open interactive Help & Command Center"}];
export const GROUP_MEMBER_COMMANDS = [{"command": "qotd", "description": "Open Question of the Day"}, {"command": "prepvault", "description": "Open Prep Vault study resources"}, {"command": "academy", "description": "Open ELISHA Academy Study & Mock Tests App"}, {"command": "profile", "description": "View your quiz stats, rank & performance card"}, {"command": "richest", "description": "View top quiz points leaderboard"}, {"command": "yakeen", "description": "View Yakeen NEET test schedule & syllabus"}, {"command": "rts", "description": "View RTS / NRTS mock test syllabus"}, {"command": "countdown", "description": "Show live NEET exam countdown poster"}, {"command": "sticker", "description": "Create glowing 3D Neon animated sticker"}, {"command": "whisper", "description": "Send a secret whisper (reply or @user)"}, {"command": "report", "description": "Report a message or member to group admins"}, {"command": "kickme", "description": "Self-kick yourself from the group"}, {"command": "help", "description": "Interactive Group Help & Command Center"}];
export const GROUP_ADMIN_COMMANDS = [{"command": "settings", "description": "Open Group Settings & Protections Panel"}, {"command": "approve", "description": "Approve a member & manage 5 exemption toggles"}, {"command": "unapprove", "description": "Remove a member from the approved list"}, {"command": "approved", "description": "List all approved members in this group"}, {"command": "mute", "description": "Mute a member in the group (reply or duration)"}, {"command": "unmute", "description": "Unmute a muted member"}, {"command": "chup", "description": "Silence a member's messages in this group"}, {"command": "warn", "description": "Issue a formal warning to a member (reply)"}, {"command": "unwarn", "description": "Remove a warning from a member (reply)"}, {"command": "warns", "description": "Check total warnings for a member"}, {"command": "ban", "description": "Permanently ban a member (reply)"}, {"command": "unban", "description": "Lift an active ban on a member"}, {"command": "kick", "description": "Kick a member from the group"}, {"command": "clear", "description": "Clear recent human messages in current topic"}, {"command": "delete", "description": "Delete indexed messages by period (e.g. 1d)"}, {"command": "deluser", "description": "Delete recent messages from a replied user"}, {"command": "promote_admin", "description": "Promote a member to admin with rights"}, {"command": "demote_admin", "description": "Demote a group admin"}, {"command": "excepexamtopic", "description": "Exempt this topic from quiet/emergency mute"}, {"command": "find", "description": "Search & fetch study PDFs/books"}, {"command": "reactions", "description": "Open Smart Reactions controls"}, {"command": "reactionlockall", "description": "Owner: Lock all reactions in this group"}, {"command": "reactionunlock", "description": "Owner: Unlock group/user reactions"}, {"command": "addstickerban", "description": "Owner: Ban replied sticker/pack"}, {"command": "delstickerban", "description": "Owner: Unban replied sticker/pack"}, {"command": "academy", "description": "Open ELISHA Academy Study & Mock Tests App"}, {"command": "profile", "description": "View quiz stats, rank & performance card"}, {"command": "richest", "description": "View top quiz points leaderboard"}, {"command": "yakeen", "description": "View Yakeen NEET test schedule & syllabus"}, {"command": "rts", "description": "View RTS / NRTS mock test syllabus"}, {"command": "countdown", "description": "Show live NEET exam countdown poster"}, {"command": "whisper", "description": "Send a secret whisper (reply or @user)"}, {"command": "help", "description": "Interactive Group Help & Command Center"}];

const CUSTOM_GRP_CMDS_KEY = (chatId) => `elisha:custom_cmds:${chatId}`;

export async function syncAll4TierMenus() {
  const owners = await getOwnerIds();
  const report = [];

  try {
    await api.setMyCommands({ commands: MEMBER_DM_COMMANDS, scope: { type: 'default' } });
    await api.setMyCommands({ commands: MEMBER_DM_COMMANDS, scope: { type: 'all_private_chats' } });
    report.push(`✅ Members DM: ${MEMBER_DM_COMMANDS.length} cmds`);
  } catch (e) {
    report.push(`⚠️ Members DM: ${e?.message || 'err'}`);
  }

  try {
    await api.setMyCommands({ commands: GROUP_MEMBER_COMMANDS, scope: { type: 'all_group_chats' } });
    report.push(`✅ Group Members: ${GROUP_MEMBER_COMMANDS.length} cmds`);
  } catch (e) {
    report.push(`⚠️ Group Members: ${e?.message || 'err'}`);
  }

  try {
    await api.setMyCommands({ commands: GROUP_ADMIN_COMMANDS, scope: { type: 'all_chat_administrators' } });
    report.push(`✅ Group Admins: ${GROUP_ADMIN_COMMANDS.length} cmds`);
  } catch (e) {
    report.push(`⚠️ Group Admins: ${e?.message || 'err'}`);
  }

  let ownerOk = 0;
  for (const oid of owners) {
    try {
      await api.setMyCommands({ commands: OWNER_DM_COMMANDS.slice(0, 100), scope: { type: 'chat', chat_id: oid } });
      ownerOk += 1;
    } catch {
      // ignore if secondary owner never started bot
    }
  }
  report.push(`👑 Owner DM (${ownerOk}/${owners.length}): ${OWNER_DM_COMMANDS.slice(0, 100).length} cmds`);

  return report;
}

export async function setCustomGroupCommands(chatId, rawLines) {
  const list = [];
  for (const line of String(rawLines || '').split(/\n|,/)) {
    const clean = line.trim().replace(/^\//, '');
    if (!clean) continue;
    const m = clean.match(/^([a-zA-Z0-9_]{1,32})(?:\s*[-:]\s*|\s+)?(.*)$/);
    if (!m) continue;
    if (list.some(x => x.command === m[1].toLowerCase())) continue;
    list.push({ command: m[1].toLowerCase(), description: (m[2] || 'ELISHA group command').trim().slice(0, 200) });
  }
  if (!list.length) return { ok: false, error: 'Provide commands like: /setgroupcommands quiz - Start quiz, profile - My stats' };
  await api.setMyCommands({ commands: list.slice(0, 100), scope: { type: 'chat', chat_id: chatId } });
  await kv.set(CUSTOM_GRP_CMDS_KEY(chatId), list.slice(0, 100)).catch(() => {});
  return { ok: true, count: Math.min(100, list.length) };
}

export async function resetCustomGroupCommands(chatId) {
  await api.deleteMyCommands({ scope: { type: 'chat', chat_id: chatId } });
  await kv.delete(CUSTOM_GRP_CMDS_KEY(chatId));
  return { ok: true };
}

export async function getCustomGroupCommandsText(chatId) {
  const list = (await kv.get(CUSTOM_GRP_CMDS_KEY(chatId)).catch(() => null)) || [];
  if (!Array.isArray(list) || !list.length) {
    return '📋 <b>Custom Group Commands:</b> None (using ELISHA default 4-tier menu).';
  }
  return (
    `📋 <b>CUSTOM GROUP COMMANDS (${list.length})</b>\n` +
    list.map((c) => `• <code>/${escapeHtml(c.command)}</code> — ${escapeHtml(c.description)}`).join('\n')
  );
}
