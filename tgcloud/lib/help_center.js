import { api } from './tg_api.js';
import { escapeHtml, isOwner } from './config.js';

const AZ_PER_PAGE = 22;

export const MEMBER_PAGES = [
  [
    '📚 Study, Books, Quizzes & Profile',
    'Core NEET/JEE study tools, PDFs, quizzes, syllabus & leaderboards.',
    [
      ['/books', 'Search the group study library with AI & get 1-tap DM PDFs'],
      ['/countdown', "Show today's live NEET/JEE exam countdown card"],
      ['/find', 'Global AI book & PDF hunter by title or book photo'],
      ['/formulasheet', 'Generate a quick chapter formula sheet PDF'],
      ['/join', 'Get the official Scholars Kingdom community invite'],
      ['/menu', 'Open the interactive quiz & study menu in DM'],
      ['/neetdays', 'Display remaining days to NEET exam with live card'],
      ['/newquiz', 'Create and launch a custom quiz in DM'],
      ['/profile', 'View your quiz stats, rank & performance card'],
      ['/questions', 'Generate custom practice questions PDF'],
      ['/richest', 'View the top points & quiz leaderboard in the group'],
      ['/rts', 'View upcoming RTS / NRTS mock test syllabus & schedule'],
      ['/scanbooks', 'Scan and index available study PDFs in the group'],
      ['/scheduledquizzes', 'View upcoming scheduled quizzes in DM'],
      ['/shortnotes', 'Generate crisp revision short-notes PDF'],
      ['/skip', 'Skip the current active quiz question'],
      ['/start', 'Start ELISHA bot & open the welcome home screen'],
      ['/take', 'Claim or participate in an active group quiz/task'],
      ['/yakeen', 'View Yakeen 2.0 NEET test schedule & full syllabus'],
      ['/yptlist', 'View the YPT study group tracking list'],
    ],
  ],
  [
    '🎨 Mini Apps, Stickers, Fonts & Utilities',
    'Creative tools, standalone Mini Apps, AI threads & member utilities.',
    [
      ['/aajao', 'Call & welcome group members with arrival alert'],
      ['/academy', 'Launch the ELISHA Academy Pro Mini App'],
      ['/app', 'Open the main ELISHA Study & Quiz Mini App'],
      ['/del_own_msgs', 'Delete your own indexed messages in this group'],
      ['/delete_my_messages', 'Erase your own recent indexed group messages'],
      ['/font', 'Style any text with 100+ Unicode fonts & symbols'],
      ['/fonts', 'Open the Stylish Unicode Font & Symbol Studio'],
      ['/help', 'Open this interactive A–Z Help & Command Center'],
      ['/info', 'View detailed user or group profile information'],
      ['/kickme', 'Self-kick yourself from the group for fun/break'],
      ['/miniapp', 'Open the ELISHA Academy Mini App launcher'],
      ['/newthread', 'Create a fresh private AI sidebar thread in DM'],
      ['/packstudio', 'Launch Sticker Studio Pro Mini App (Clone/Merge/Shapes)'],
      ['/paysupport', 'Send a Telegram Stars payment support message to owner'],
      ['/report', 'Report a message or member directly to group admins'],
      ['/sticker', 'Create glowing 3D Neon moving sticker (Group) / Studio (DM)'],
      ['/stickerstudio', 'Open Sticker Studio Pro Mini App in DM'],
      ['/threads', 'Manage your private DM sidebar AI threads'],
    ],
  ],
  [
    '🤫 Whispers, Name History & Chat Archive',
    'Private burn/anonymous whispers (reply or target) & SangMata lookups.',
    [
      ['/whisper', 'Send a secret whisper card (reply or @user)'],
      ['/ch', 'Check interactive user chat history (reply or @user)'],
      ['/namehistory', 'View recorded past names of a user (reply in group)'],
      ['/nh', 'View combined Name & Username history (reply or @user)'],
      ['/unh', 'View recorded past usernames of a user (reply or @user)'],
      ['/usernamehistory', 'View username change history (reply in group)'],
      ['/whois', 'Quick profile, Name & Username history lookup'],
    ],
  ],
];

export const ADMIN_PAGES = [
  [
    '🛡️ Moderation, Bans, Mutes & Cleanup',
    'Group admin enforcement, spam shields & message cleanup tools.',
    [
      ['/antispam', 'Configure group/topic anti-spam, link & flood guards'],
      ['/approve', 'Approve a trusted member to bypass group restrictions'],
      ['/approved', 'List all approved members in the current group'],
      ['/ban', 'Permanently ban a member from the group (reply)'],
      ['/clear', 'Clear recent human messages in the current topic'],
      ['/delete', 'Delete indexed messages by period (e.g. /delete 1d|2d|3d)'],
      ['/deluser', 'Delete all recent indexed messages from a specific user'],
      ['/excepexamtopic', 'Exempt this topic from Emergency, Class & Night Mode'],
      ['/kick', 'Kick a member from the group (they can rejoin later)'],
      ['/mute', 'Mute a member in the group (reply or duration)'],
      ['/protect', 'Toggle message/topic protection rules in the group'],
      ['/setfloodlimit', 'Set the anti-flood message rate threshold'],
      ['/stickermute', 'Enable automatic sticker cleanup in the current topic'],
      ['/unapprove', 'Remove a member from the approved list'],
      ['/unban', 'Lift an active ban on a member'],
      ['/unmute', 'Unmute a muted member (respects owner locks)'],
      ['/unwarn', 'Remove a warning from a member (reply)'],
      ['/warn', 'Issue a formal warning to a member (reply)'],
      ['/warns', 'Check total warnings for a member (reply)'],
    ],
  ],
  [
    '⚙️ Group Modes, Quizzes & Announcements',
    'Topic setup, night/day schedules, reactions, shayari & quiz routing.',
    [
      ['/daymode', 'Disable night silence and switch group back to Day Mode'],
      ['/nightmode', 'Enable Night Mode quiet hours in the group'],
      ['/pollannouncement', 'Set the current topic for poll announcements'],
      ['/profileoff', 'Disable member quiz profile cards in this group'],
      ['/profileon', 'Enable member quiz profile cards in this group'],
      ['/reactionoff', 'Disable automatic smart reactions in this group'],
      ['/reactionon', 'Enable automatic smart reactions in this group'],
      ['/reactions', 'Open Smart Reactions configuration panel'],
      ['/reactiontopic', 'Bind or toggle smart reactions for the current topic'],
      ['/roastoff', 'Disable roast mode in the current group'],
      ['/roaston', 'Enable roast mode in the current group'],
      ['/roaststatus', 'Check current roast mode status for this group'],
      ['/setalldayquiz', 'Set the current topic as the All-Day Quiz channel'],
      ['/setdript', 'Register this group/topic as a Drip Practice destination'],
      ['/setliveleaderboard', 'Assign this topic for live quiz leaderboards'],
      ['/setquiz', 'Configure the main quiz destination for this group'],
      ['/shayari', 'Enable daily shayari posts in the current topic'],
      ['/shayarioff', 'Disable shayari posts in the current topic'],
      ['/stopdript', 'Stop or manage active Drip Practice in this topic'],
      ['/topic_welcome', 'Set the dedicated topic for member welcome cards'],
      ['/welcomeoff', 'Disable welcome messages in the current group'],
      ['/welcomeon', 'Enable welcome messages in the current group'],
      ['/yakeen5', 'Refresh and post the Yakeen test announcement card'],
      ['/yakeenannouncement', 'Register this topic for Yakeen test announcements'],
    ],
  ],
];

export const OWNER_PAGES = [
  [
    '👑 Core Controls, Modes, Vault & System',
    'BotFather native modes, Cloud Vault backups, Worker bridge & access control.',
    [
      ['/autoleave', 'Configure auto-leaving from unapproved groups'],
      ['/biodetecter', 'Configure Bio Link Detector scan & penalties'],
      ['/botaccess', 'Approve or revoke group access to ELISHA bot'],
      ['/cancel', 'Cancel any active owner setup wizard in DM'],
      ['/dashboard', 'Open the full Owner Live Analytics Dashboard'],
      ['/demote_admin', 'Demote a group admin (reply to their message)'],
      ['/guardmode', 'Open Guard Gate Mini App join-request panel'],
      ['/menuaccess', 'Grant private DM quiz menu access to a User ID'],
      ['/menustatus', 'List all users with private DM menu access'],
      ['/mod', 'Open the centralized Moderation Control Dashboard'],
      ['/modes', 'Open Master Native Modes, Inline, Whisper & History Hub'],
      ['/promote_admin', 'Promote a member to admin with custom rights'],
      ['/scandeleteusers', 'Scan and clean deleted Telegram accounts in groups'],
      ['/setminiappurl', 'Update the public HTTPS base URL for Mini Apps'],
      ['/settings', 'Open global ELISHA Owner Settings panel'],
      ['/setworker', 'Connect 5% Railway Telethon Worker URL & Secret'],
      ['/worker', 'Check Railway Telethon Worker connection health'],
    ],
  ],
  [
    '🧠 AI Keys, Group AI, Doubt Solver & Voice',
    'Multi-provider AI rotation, Doubt Solver Control Center & Voice Studio.',
    [
      ['/aikeyadd', 'Add a new Groq / Gemini / AI API key to the pool'],
      ['/aikeydel', 'Remove an invalid or expired AI API key'],
      ['/aikeystatus', 'Check live health & quotas of all AI key pools'],
      ['/aioff', 'Turn OFF Group AI replies in the current group'],
      ['/aion', 'Turn ON Group AI replies in the current group'],
      ['/aistatus', 'Check Group AI status & active personality mode'],
      ['/dmaioff', 'Disable automatic AI replies in private DMs'],
      ['/dmaion', 'Enable automatic AI replies in private DMs'],
      ['/doubtsolver', 'Open Multi-Group & Forum Doubt Solver Control Center'],
      ['/groupai', 'Open the Group AI multi-group & personality panel'],
      ['/ownerai', 'Open Owner natural-language AI command controls'],
      ['/setenv', 'Update any Serverless KV environment key in DM'],
    ],
  ],
  [
    '🎯 AutoQuiz, Question Bank & Study Tracker',
    'Question Bank, AutoQuiz scheduler, All-Day Quiz & Trackers.',
    [
      ['/aibank', 'Manage the AI-generated Question Bank database'],
      ['/alldayquiz', 'Open All-Day Quiz Pro scheduling control panel'],
      ['/autoquiz', 'Open Daily AutoQuiz master status & control panel'],
      ['/autoquizoff', 'Disable daily automated quiz scheduling'],
      ['/autoquizon', 'Enable daily automated quiz scheduling'],
      ['/autoquizstatus', 'Show active AutoQuiz schedule, target & timer'],
      ['/autoquiztest', 'Trigger an immediate test run of AutoQuiz'],
      ['/drippractice', 'Open Drip Practice random deck control studio'],
      ['/livequestions', 'View real-time Question Bank count & subject split'],
      ['/neettracker', 'Open the NEET Study Tracker & daily progress studio'],
      ['/qbstats', 'Live Question Bank subject-wise count (19,382+)'],
      ['/studytracker', 'Open NEET/JEE Daily Study Tracker control panel'],
      ['/todayquiz', "Launch or manage Today's Special Quiz session"],
      ['/tracker', 'Shortcut to open the Study Tracker admin studio'],
    ],
  ],
  [
    '📣 DM Broadcasts, Scholars, History & Locks',
    'DM pool broadcast, Scholars promo, SangMata, Chat Archive & Locks.',
    [
      ['/addban', 'Add a word or phrase to the group banned-words list'],
      ['/blast', 'Launch a promotional message blast across targets'],
      ['/broadcast', 'Reply to any message in DM to broadcast in 20-user chunks'],
      ['/chatautomation', 'Open Telethon Userbot Chat Automation bridge'],
      ['/chathistory', 'Fetch Chat History via Railway Telethon worker'],
      ['/chup', 'Activate high-speed Owner-only silence lock in group'],
      ['/delban', 'Remove a word from the banned-words list'],
      ['/dmuser', 'Send a direct message to any user ID via ELISHA'],
      ['/give', 'Owner-only reward/points grant command'],
      ['/joinreqdm', 'Configure instant auto-DM on channel/group join requests'],
      ['/listban', 'List all currently blocked banned words'],
      ['/mutegroup', 'Enable Total Silence across a selected group'],
      ['/promo', 'Open Promo Hub campaign creator & tracker'],
      ['/promostats', 'View live click & conversion stats for DM promos'],
      ['/sangmata', 'Open SangMata Pro Name/Username tracker panel'],
      ['/scholars', 'Open Scholars Kingdom DM broadcast & series studio'],
      ['/topicdelete', 'Bulk-delete messages inside a forum topic (Railway Telethon)'],
      ['/UI', 'Open Group UI Message & Easy Buttons Studio'],
      ['/unchup', 'Lift an active /chup silence lock in the group'],
      ['/unmutegroup', 'Disable Total Silence in a selected group'],
    ],
  ],
];

export const OTHERS_PAGES = [
  [
    '⚡ Inline Mode (@Elisha_m_bot Anywhere)',
    'Type @Elisha_m_bot inside ANY chat or group to use live inline cards:',
    [
      ['@Elisha_m_bot @user msg', 'Send Burn, Anonymous or Secret inline whisper'],
      ['@Elisha_m_bot burn @user msg', 'Send a one-time Burn-after-reading whisper'],
      ['@Elisha_m_bot anon @user msg', 'Send an Anonymous whisper (sender hidden)'],
      ['@Elisha_m_bot aburn @user msg', 'Send an Anonymous one-time Burn whisper'],
      ['@Elisha_m_bot name @user', 'Live SangMata Name & Username history card'],
      ['@Elisha_m_bot ask <question>', 'Instant interactive Elisha AI answer card'],
      ['@Elisha_m_bot quiz <topic>', 'Interactive 4-option verified NEET/JEE MCQ'],
      ['@Elisha_m_bot test', 'Share upcoming Yakeen 2.0 Test & Syllabus card'],
    ],
  ],
  [
    '🚀 Natural Triggers, Mini Apps & Smart Studios',
    'Hands-free triggers & standalone web apps built into ELISHA:',
    [
      ['Elisha <question>', 'Mention ELISHA anywhere in group for instant AI reply'],
      ['ELISHA Academy Pro', 'Full NEET/JEE Mock Tests, QOTD, Notes & Leaderboard Mini App via /app'],
      ['Join-Request 20-Quiz AutoDM', 'Zero-latency Serverless human verification + 25s loud-pin reminder'],
      ['Railway 5% Telethon Bridge', 'ChatAutomation .copy/.restore, /topicdelete, Bio-Link & Admin-Bot Demote'],
    ],
  ],
];

function countPages(pages) {
  return pages.reduce((acc, p) => acc + p[2].length, 0);
}

function allCommandsForRole(owner) {
  const seen = new Set();
  const rows = [];
  const add = (pages, badge) => {
    for (const [, , items] of pages) {
      for (const [cmd, desc] of items) {
        const k = cmd.toLowerCase();
        if (!seen.has(k)) {
          seen.add(k);
          rows.push([cmd, desc, badge]);
        }
      }
    }
  };
  add(MEMBER_PAGES, '👥');
  add(ADMIN_PAGES, '🛡️');
  if (owner) add(OWNER_PAGES, '👑');
  rows.sort((a, b) => a[0].replace(/^\//, '').toLowerCase().localeCompare(b[0].replace(/^\//, '').toLowerCase()));
  return rows;
}

export function buildHelpHomeView(owner) {
  const mCnt = countPages(MEMBER_PAGES);
  const aCnt = countPages(ADMIN_PAGES);
  const oCnt = countPages(OWNER_PAGES);
  const totalCmds = mCnt + aCnt + oCnt;
  const roleTag = owner ? '👑 Bot Owner (Full Access)' : '👥 Member / Group User';

  const text =
    '✨ <b>ELISHA BOT — INTERACTIVE HELP CENTER</b>\n' +
    '━━━━━━━━━━━━━━━━━━━━━━━━\n' +
    '<i>Your complete A–Z command guide for Study, AI, Mini Apps, Stickers, Whispers &amp; Moderation.</i>\n\n' +
    `• <b>Live Commands:</b> <code>${totalCmds}+</code> active commands\n` +
    `• <b>Your Access:</b> <b>${roleTag}</b>\n\n` +
    '<b>📂 Browse by Category:</b>\n' +
    '<blockquote>' +
    `👥 <b>Members</b> (<code>${mCnt}</code>) — Study, Books, Quizzes, Mini Apps, Stickers, Whispers &amp; History\n` +
    `🛡️ <b>Admin</b> (<code>${aCnt}</code>) — Moderation, Anti-Spam, Cleanup, Night Mode &amp; Topic Setup\n` +
    `👑 <b>Owner</b> (<code>${oCnt}</code>) — Master Panels, AI Keys, AutoQuiz, Vault &amp; Locks <i>(Owner Only)</i>\n` +
    '✨ <b>Others</b> — Inline Mode (<code>@Elisha_m_bot</code>), Doubt Triggers &amp; Standalone Mini Apps' +
    '</blockquote>\n\n' +
    '👇 <i>Tap any button below to explore commands line by line:</i>';

  const ownerLbl = owner ? '👑 Owner' : '👑 Owner 🔒';
  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '👥 Members', callback_data: 'elhelp:cat:members:0' },
          { text: '🛡️ Admin', callback_data: 'elhelp:cat:admin:0' },
        ],
        [
          { text: ownerLbl, callback_data: 'elhelp:cat:owner:0' },
          { text: '✨ Others', callback_data: 'elhelp:cat:others:0' },
        ],
        [
          { text: '🔤 Full A–Z List', callback_data: 'elhelp:az:0' },
          { text: '❌ Close', callback_data: 'elhelp:close' },
        ],
      ],
    },
  };
}

export function buildCategoryView(category, pageIdx, owner) {
  const map = {
    members: ['👥 MEMBERS', MEMBER_PAGES],
    admin: ['🛡️ ADMIN', ADMIN_PAGES],
    owner: ['👑 OWNER', OWNER_PAGES],
    others: ['✨ OTHERS', OTHERS_PAGES],
  };
  const [catTitle, pages] = map[category] || map.members;
  const totalP = pages.length;
  const page = Math.max(0, Math.min(totalP - 1, Number(pageIdx || 0)));
  const [subTitle, subDesc, items] = pages[page];

  const lines = [
    `<b>${catTitle} COMMANDS</b>  <i>(${page + 1}/${totalP})</i>`,
    '━━━━━━━━━━━━━━━━━━━━━━━━',
    `<b>${escapeHtml(subTitle)}</b>`,
    `<i>${escapeHtml(subDesc)}</i>\n`,
  ];
  for (const [cmd, desc] of items) {
    lines.push(`• <code>${escapeHtml(cmd)}</code> — ${escapeHtml(desc)}`);
  }

  const kb = [];
  if (totalP > 1) {
    const nav = [];
    if (page > 0) nav.push({ text: '◀ Prev', callback_data: `elhelp:cat:${category}:${page - 1}` });
    nav.push({ text: `📄 ${page + 1}/${totalP}`, callback_data: 'elhelp:noop' });
    if (page + 1 < totalP) nav.push({ text: 'Next ▶', callback_data: `elhelp:cat:${category}:${page + 1}` });
    kb.push(nav);
  }
  const lbl = (k, t) => (k === category ? `• ${t} •` : t);
  const ownerTxt = owner ? lbl('owner', '👑 Owner') : '👑 Owner 🔒';
  kb.push([
    { text: lbl('members', '👥 Members'), callback_data: 'elhelp:cat:members:0' },
    { text: lbl('admin', '🛡️ Admin'), callback_data: 'elhelp:cat:admin:0' },
  ]);
  kb.push([
    { text: ownerTxt, callback_data: 'elhelp:cat:owner:0' },
    { text: lbl('others', '✨ Others'), callback_data: 'elhelp:cat:others:0' },
  ]);
  kb.push([
    { text: '🔤 A–Z Index', callback_data: 'elhelp:az:0' },
    { text: '🏠 Home', callback_data: 'elhelp:home' },
  ]);
  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

export function buildAzView(pageIdx, owner) {
  const rows = allCommandsForRole(owner);
  const totalP = Math.max(1, Math.ceil(rows.length / AZ_PER_PAGE));
  const page = Math.max(0, Math.min(totalP - 1, Number(pageIdx || 0)));
  const slice = rows.slice(page * AZ_PER_PAGE, (page + 1) * AZ_PER_PAGE);

  const lines = [
    `🔤 <b>ELISHA A–Z COMMAND INDEX</b>  <i>(${page + 1}/${totalP})</i>`,
    '━━━━━━━━━━━━━━━━━━━━━━━━',
  ];
  for (const [cmd, desc, badge] of slice) {
    lines.push(`${badge} <code>${escapeHtml(cmd)}</code> — ${escapeHtml(desc)}`);
  }

  const nav = [];
  if (page > 0) nav.push({ text: '◀ Prev', callback_data: `elhelp:az:${page - 1}` });
  nav.push({ text: `📄 ${page + 1}/${totalP}`, callback_data: 'elhelp:noop' });
  if (page + 1 < totalP) nav.push({ text: 'Next ▶', callback_data: `elhelp:az:${page + 1}` });

  const ownerTxt = owner ? '👑 Owner' : '👑 Owner 🔒';
  return {
    text: lines.join('\n'),
    reply_markup: {
      inline_keyboard: [
        nav,
        [
          { text: '👥 Members', callback_data: 'elhelp:cat:members:0' },
          { text: '🛡️ Admin', callback_data: 'elhelp:cat:admin:0' },
        ],
        [
          { text: ownerTxt, callback_data: 'elhelp:cat:owner:0' },
          { text: '✨ Others', callback_data: 'elhelp:cat:others:0' },
        ],
        [
          { text: '🏠 Home', callback_data: 'elhelp:home' },
          { text: '❌ Close', callback_data: 'elhelp:close' },
        ],
      ],
    },
  };
}

export async function handleHelpCallback(cq) {
  const data = String(cq.data || '');
  if (!data.startsWith('elhelp:') && data !== 'start_help_commands') return false;

  const uid = cq.from?.id || 0;
  const owner = await isOwner(uid);

  if (data === 'start_help_commands') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = buildHelpHomeView(owner);
    await api.sendMessage({
      chat_id: cq.message.chat.id,
      text: v.text,
      parse_mode: 'HTML',
      reply_markup: v.reply_markup,
      disable_web_page_preview: true,
    }).catch(() => {});
    return true;
  }

  const parts = data.split(':');
  const act = parts[1];

  if (act === 'noop') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    return true;
  }
  if (act === 'close') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await api.deleteMessage({ chat_id: cq.message.chat.id, message_id: cq.message.message_id }).catch(() => {});
    return true;
  }

  let view = null;
  if (act === 'home') {
    view = buildHelpHomeView(owner);
  } else if (act === 'cat') {
    const cat = parts[2] || 'members';
    if (cat === 'owner' && !owner) {
      await api.answerCallbackQuery({
        callback_query_id: cq.id,
        text: '🔒 Owner commands are strictly locked for Bot Owner only!',
        show_alert: true,
      }).catch(() => {});
      return true;
    }
    view = buildCategoryView(cat, Number(parts[3] || 0), owner);
  } else if (act === 'az') {
    view = buildAzView(Number(parts[2] || 0), owner);
  }

  await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
  if (view) {
    await api.editMessageText({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      text: view.text,
      parse_mode: 'HTML',
      reply_markup: view.reply_markup,
      disable_web_page_preview: true,
    }).catch(() => {});
  }
  return true;
}
