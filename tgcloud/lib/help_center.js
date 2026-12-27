import { api } from './tg_api.js';
import { escapeHtml as escapeBase, isOwner } from './config.js';

const escapeHtml = value => escapeBase(value).replaceAll('"', '&quot;').replaceAll("'", '&#x27;');
const AZ_PER_PAGE = 22;

export const MEMBER_PAGES = [
  [
    "📚 Study, Books, Quizzes & Profile",
    "Core NEET/JEE study tools, PDFs, quizzes, syllabus & leaderboards.",
    [
      [
        "/books",
        "Search the group study library with AI & get 1-tap DM PDFs"
      ],
      [
        "/countdown",
        "Show today's live NEET/JEE exam countdown card"
      ],
      [
        "/find",
        "Global AI book & PDF hunter by title or book photo"
      ],
      [
        "/formulasheet",
        "Generate a quick chapter formula sheet PDF"
      ],
      [
        "/join",
        "Get the official Scholars Kingdom community invite"
      ],
      [
        "/menu",
        "Open the interactive quiz & study menu in DM"
      ],
      [
        "/neetdays",
        "Display remaining days to NEET exam with live card"
      ],
      [
        "/newquiz",
        "Create and launch a custom quiz in DM"
      ],
      [
        "/profile",
        "View your quiz stats, rank & performance card"
      ],
      [
        "/questions",
        "Generate custom practice questions PDF"
      ],
      [
        "/richest",
        "View the top points & quiz leaderboard in the group"
      ],
      [
        "/rts",
        "View upcoming RTS / NRTS mock test syllabus & schedule"
      ],
      [
        "/scanbooks",
        "Scan and index available study PDFs in the group"
      ],
      [
        "/scheduledquizzes",
        "View upcoming scheduled quizzes in DM"
      ],
      [
        "/shortnotes",
        "Generate crisp revision short-notes PDF"
      ],
      [
        "/skip",
        "Skip the current active quiz question"
      ],
      [
        "/start",
        "Start ELISHA bot & open the welcome home screen"
      ],
      [
        "/take",
        "Claim or participate in an active group quiz/task"
      ],
      [
        "/yakeen",
        "View Yakeen 2.0 NEET test schedule & full syllabus"
      ],
      [
        "/yptlist",
        "View the YPT study group tracking list"
      ]
    ]
  ],
  [
    "🎨 Mini Apps, Stickers, Fonts & Utilities",
    "Creative tools, standalone Mini Apps, AI threads & member utilities.",
    [
      [
        "/aajao",
        "Call & welcome group members with arrival alert"
      ],
      [
        "/academy",
        "Launch the ELISHA Academy Pro Mini App"
      ],
      [
        "/app",
        "Open the main ELISHA Study & Quiz Mini App"
      ],
      [
        "/del_own_msgs",
        "Delete your own indexed messages in this group"
      ],
      [
        "/delete_my_messages",
        "Erase your own recent indexed group messages"
      ],
      [
        "/font",
        "Style any text with 100+ Unicode fonts & symbols"
      ],
      [
        "/fonts",
        "Open the Stylish Unicode Font & Symbol Studio"
      ],
      [
        "/help",
        "Open this interactive A–Z Help & Command Center"
      ],
      [
        "/info",
        "View detailed user or group profile information"
      ],
      [
        "/kickme",
        "Self-kick yourself from the group for fun/break"
      ],
      [
        "/miniapp",
        "Open the ELISHA Academy Mini App launcher"
      ],
      [
        "/newthread",
        "Create a fresh private AI sidebar thread in DM"
      ],
      [
        "/packstudio",
        "Launch Sticker Studio Pro Mini App (Clone/Merge/Shapes)"
      ],
      [
        "/paysupport",
        "Send a Telegram Stars payment support message to owner"
      ],
      [
        "/report",
        "Report a message or member directly to group admins"
      ],
      [
        "/sticker",
        "Create glowing 3D Neon moving sticker (Group) / Studio (DM)"
      ],
      [
        "/stickerstudio",
        "Open Sticker Studio Pro Mini App in DM"
      ],
      [
        "/threads",
        "Manage your private DM sidebar AI threads"
      ]
    ]
  ],
  [
    "🤫 Whispers, Name History & Chat Archive",
    "Private burn/anonymous whispers (reply or target) & SangMata lookups.",
    [
      [
        "/whisper",
        "Send a secret whisper card (reply or @user)"
      ],
      [
        "/ch",
        "Check interactive user chat history (reply or @user)"
      ],
      [
        "/namehistory",
        "View recorded past names of a user (reply in group)"
      ],
      [
        "/nh",
        "View combined Name & Username history (reply or @user)"
      ],
      [
        "/unh",
        "View recorded past usernames of a user (reply or @user)"
      ],
      [
        "/usernamehistory",
        "View username change history (reply in group)"
      ],
      [
        "/whois",
        "Quick profile, Name & Username history lookup"
      ]
    ]
  ]
];

export const ADMIN_PAGES = [
  [
    "🛡️ Moderation, Bans, Mutes & Cleanup",
    "Group admin enforcement, spam shields & message cleanup tools.",
    [
      [
        "/antispam",
        "Configure group/topic anti-spam, link & flood guards"
      ],
      [
        "/approve",
        "Approve a trusted member to bypass group restrictions"
      ],
      [
        "/approved",
        "List all approved members in the current group"
      ],
      [
        "/ban",
        "Permanently ban a member from the group (reply)"
      ],
      [
        "/clear",
        "Clear recent human messages in the current topic"
      ],
      [
        "/delete",
        "Delete indexed messages by period (e.g. /delete 1d|2d|3d)"
      ],
      [
        "/deluser",
        "Delete all recent indexed messages from a specific user"
      ],
      [
        "/excepexamtopic",
        "Exempt this topic from Emergency, Class & Night Mode"
      ],
      [
        "/kick",
        "Kick a member from the group (they can rejoin later)"
      ],
      [
        "/mute",
        "Mute a member in the group (reply or duration)"
      ],
      [
        "/protect",
        "Toggle message/topic protection rules in the group"
      ],
      [
        "/setfloodlimit",
        "Set the anti-flood message rate threshold"
      ],
      [
        "/stickermute",
        "Enable automatic sticker cleanup in the current topic"
      ],
      [
        "/unapprove",
        "Remove a member from the approved list"
      ],
      [
        "/unban",
        "Lift an active ban on a member"
      ],
      [
        "/unmute",
        "Unmute a muted member (respects owner locks)"
      ],
      [
        "/unwarn",
        "Remove a warning from a member (reply)"
      ],
      [
        "/warn",
        "Issue a formal warning to a member (reply)"
      ],
      [
        "/warns",
        "Check total warnings for a member (reply)"
      ]
    ]
  ],
  [
    "⚙️ Group Modes, Quizzes & Announcements",
    "Topic setup, night/day schedules, reactions, shayari & quiz routing.",
    [
      [
        "/daymode",
        "Disable night silence and switch group back to Day Mode"
      ],
      [
        "/nightmode",
        "Enable Night Mode quiet hours in the group"
      ],
      [
        "/pollannouncement",
        "Set the current topic for poll announcements"
      ],
      [
        "/profileoff",
        "Disable member quiz profile cards in this group"
      ],
      [
        "/profileon",
        "Enable member quiz profile cards in this group"
      ],
      [
        "/reactionoff",
        "Disable automatic smart reactions in this group"
      ],
      [
        "/reactionon",
        "Enable automatic smart reactions in this group"
      ],
      [
        "/reactions",
        "Open Smart Reactions configuration panel"
      ],
      [
        "/reactiontopic",
        "Bind or toggle smart reactions for the current topic"
      ],
      [
        "/roastoff",
        "Disable roast mode in the current group"
      ],
      [
        "/roaston",
        "Enable roast mode in the current group"
      ],
      [
        "/roaststatus",
        "Check current roast mode status for this group"
      ],
      [
        "/setalldayquiz",
        "Set the current topic as the All-Day Quiz channel"
      ],
      [
        "/setdript",
        "Register this group/topic as a Drip Practice destination"
      ],
      [
        "/setliveleaderboard",
        "Assign this topic for live quiz leaderboards"
      ],
      [
        "/setquiz",
        "Configure the main quiz destination for this group"
      ],
      [
        "/shayari",
        "Enable daily shayari posts in the current topic"
      ],
      [
        "/shayarioff",
        "Disable shayari posts in the current topic"
      ],
      [
        "/stopdript",
        "Stop or manage active Drip Practice in this topic"
      ],
      [
        "/topic_welcome",
        "Set the dedicated topic for member welcome cards"
      ],
      [
        "/welcomeoff",
        "Disable welcome messages in the current group"
      ],
      [
        "/welcomeon",
        "Enable welcome messages in the current group"
      ],
      [
        "/yakeen5",
        "Refresh and post the Yakeen test announcement card"
      ],
      [
        "/yakeenannouncement",
        "Register this topic for Yakeen test announcements"
      ]
    ]
  ]
];

export const OWNER_PAGES = [
  [
    "👑 Core Controls, Modes, Vault & System",
    "BotFather native modes, Cloud Vault backups, RAM guard & access control.",
    [
      [
        "/autoleave",
        "Configure auto-leaving from unapproved groups"
      ],
      [
        "/backupnow",
        "Instantly push all DBs, env & state to Cloud Vault"
      ],
      [
        "/biodetecter",
        "Configure Bio Link Detector scan & penalties"
      ],
      [
        "/bot2bot",
        "Configure Bot-to-Bot anti-loop firewall & whitelist"
      ],
      [
        "/botaccess",
        "Approve or revoke group access to ELISHA bot"
      ],
      [
        "/cancel",
        "Cancel any active owner setup wizard in DM"
      ],
      [
        "/dashboard",
        "Open the full Owner Live Analytics Dashboard"
      ],
      [
        "/demote_admin",
        "Demote a group admin (reply to their message)"
      ],
      [
        "/forcebackup",
        "Force full Cloud Vault snapshot immediately"
      ],
      [
        "/guardmode",
        "Open Guard Gate Mini App join-request panel"
      ],
      [
        "/leavegroup",
        "Make ELISHA leave a selected group cleanly"
      ],
      [
        "/menuaccess",
        "Grant private DM quiz menu access to a User ID"
      ],
      [
        "/menustatus",
        "List all users with private DM menu access"
      ],
      [
        "/mod",
        "Open the centralized Moderation Control Dashboard"
      ],
      [
        "/modes",
        "Open Master Native Modes, Inline, Whisper & History Hub"
      ],
      [
        "/mybots",
        "Manage connected sub-bots via Bot Management Mode"
      ],
      [
        "/promote_admin",
        "Promote a member to admin with custom rights"
      ],
      [
        "/ram",
        "Inspect live 512MB Render cgroup RAM & trigger trim"
      ],
      [
        "/restart",
        "Safely restart ELISHA bot from Owner DM"
      ],
      [
        "/savestate",
        "Alias to immediately sync all SQLite DBs to Vault"
      ],
      [
        "/scanadmins",
        "Scan and sync admin lists across saved groups"
      ],
      [
        "/scandeleteusers",
        "Scan and clean deleted Telegram accounts in groups"
      ],
      [
        "/secretary",
        "Open Business Secretary Pro & Away Mode panel"
      ],
      [
        "/setminiappurl",
        "Update the public HTTPS base URL for Mini Apps"
      ],
      [
        "/settings",
        "Open global ELISHA Owner Settings panel"
      ],
      [
        "/syncnow",
        "Immediately push all live databases & configs to Vault"
      ],
      [
        "/vault",
        "Open Cloud Vault Pro backup & restore control panel"
      ]
    ]
  ],
  [
    "🧠 AI Keys, Group AI, Doubt Solver & Voice",
    "Multi-provider AI rotation, Doubt Solver Control Center & Voice Studio.",
    [
      [
        "/aikeyadd",
        "Add a new Groq / Gemini / AI API key to the pool"
      ],
      [
        "/aikeychange",
        "Switch or rotate the active AI key slot"
      ],
      [
        "/aikeydel",
        "Remove an invalid or expired AI API key"
      ],
      [
        "/aikeystatus",
        "Check live health & quotas of all AI key pools"
      ],
      [
        "/aioff",
        "Turn OFF Group AI replies in the current group"
      ],
      [
        "/aion",
        "Turn ON Group AI replies in the current group"
      ],
      [
        "/aistatus",
        "Check Group AI status & active personality mode"
      ],
      [
        "/dmaioff",
        "Disable automatic AI replies in private DMs"
      ],
      [
        "/dmaion",
        "Enable automatic AI replies in private DMs"
      ],
      [
        "/doubtadd",
        "Enable Doubt Solver in current group/topic (alias)"
      ],
      [
        "/doubtremove",
        "Disable Doubt Solver in current group/topic (alias)"
      ],
      [
        "/doubtsolver",
        "Open Multi-Group & Forum Doubt Solver Control Center"
      ],
      [
        "/dsadd",
        "1-tap enable Doubt Solver in current group or topic"
      ],
      [
        "/dsremove",
        "1-tap disable Doubt Solver in current group or topic"
      ],
      [
        "/elishavoice",
        "Open Google Smiling Voice TTS Studio (alias)"
      ],
      [
        "/groupai",
        "Open the Group AI multi-group & personality panel"
      ],
      [
        "/ownerai",
        "Open Owner natural-language AI command controls"
      ],
      [
        "/voice",
        "Configure ELISHA Voice Studio & speech synthesis"
      ]
    ]
  ],
  [
    "🎯 AutoQuiz, Question Bank & Study Tracker",
    "24x7 AI question generator, AutoQuiz scheduler, Quiz Reader & Trackers.",
    [
      [
        "/aibank",
        "Manage the AI-generated Question Bank database"
      ],
      [
        "/aiquestions",
        "Open 24x7 AI Question Generator control studio"
      ],
      [
        "/alldayquiz",
        "Open All-Day Quiz Pro scheduling control panel"
      ],
      [
        "/autoquiz",
        "Open Daily AutoQuiz master status & control panel"
      ],
      [
        "/autoquizcount",
        "Set number of questions per daily AutoQuiz run"
      ],
      [
        "/autoquizhelp",
        "Show detailed AutoQuiz configuration reference"
      ],
      [
        "/autoquizlead",
        "Configure AutoQuiz leaderboard posting"
      ],
      [
        "/autoquizoff",
        "Disable daily automated quiz scheduling"
      ],
      [
        "/autoquizon",
        "Enable daily automated quiz scheduling"
      ],
      [
        "/autoquizset",
        "Assign subject for a specific weekday (e.g. MON Physics)"
      ],
      [
        "/autoquizsetgroup",
        "Bind the current group/topic as AutoQuiz target"
      ],
      [
        "/autoquizsettime",
        "Set custom IST launch time for daily AutoQuiz"
      ],
      [
        "/autoquizstatus",
        "Show active AutoQuiz schedule, target & timer"
      ],
      [
        "/autoquiztest",
        "Trigger an immediate test run of AutoQuiz"
      ],
      [
        "/autoquiztimer",
        "Set per-question countdown seconds for AutoQuiz"
      ],
      [
        "/drippractice",
        "Open Drip Practice random deck control studio"
      ],
      [
        "/livequestions",
        "View real-time Question Bank count & chapter drilldown"
      ],
      [
        "/neettracker",
        "Open the NEET Study Tracker & daily progress studio"
      ],
      [
        "/qbaudit",
        "Run AI Question Bank accuracy & duplicate audit"
      ],
      [
        "/qgate",
        "Manage Quarantine Gate for flagged questions"
      ],
      [
        "/quizreader",
        "Configure Quiz Reader auto-import from topics"
      ],
      [
        "/quizreadercancel",
        "Abort active Quiz Reader setup wizard"
      ],
      [
        "/quizreaderid",
        "Display current chat ID and forum topic ID"
      ],
      [
        "/quizreaderlist",
        "List all configured Quiz Reader source topics"
      ],
      [
        "/quizreaderoff",
        "Disable Quiz Reader auto-capture"
      ],
      [
        "/quizreaderstatus",
        "View active Quiz Reader status & stats"
      ],
      [
        "/statsmembers",
        "View member NEET study & activity statistics"
      ],
      [
        "/studycancel",
        "Cancel active Study Tracker setup flow"
      ],
      [
        "/studytracker",
        "Open NEET/JEE Daily Study Tracker control panel"
      ],
      [
        "/todayquiz",
        "Launch or manage Today's Special Quiz session"
      ],
      [
        "/tracker",
        "Shortcut to open the Study Tracker admin studio"
      ],
      [
        "/uploadsyllabus",
        "Upload a batch syllabus PDF into ELISHA database"
      ]
    ]
  ],
  [
    "📣 DM Broadcasts, Scholars, History & Tagging",
    "Turbo DM pool, Scholars promo, SangMata, Chat Archive & Tag Blast.",
    [
      [
        "/blast",
        "Launch a promotional message blast across targets"
      ],
      [
        "/cancelreply",
        "Cancel an active tag/mention reply session"
      ],
      [
        "/cdreport",
        "View Daily Countdown DM broadcast delivery report"
      ],
      [
        "/chatautomation",
        "Open Telethon Userbot Chat Automation bridge"
      ],
      [
        "/chathistory",
        "Fetch full PNG & HTML Chat History for any user"
      ],
      [
        "/chathistory_test",
        "Preview a sample 2-user Chat History PNG card"
      ],
      [
        "/delchathistory",
        "Delete saved chat archive logs for a user"
      ],
      [
        "/dminbox",
        "Open Owner DM Inbox to read incoming user DMs"
      ],
      [
        "/dmreply",
        "Reply to a user DM directly through ELISHA"
      ],
      [
        "/dmreport",
        "Open Bidirectional DM Forensic Archive & Search"
      ],
      [
        "/dmsent",
        "View history of outgoing DMs sent by ELISHA"
      ],
      [
        "/dmuser",
        "Send a direct message to any user ID via ELISHA"
      ],
      [
        "/first3",
        "Open First-3 / top-performer reward controls"
      ],
      [
        "/give",
        "Owner-only reward/points grant command"
      ],
      [
        "/joinreqdm",
        "Configure instant auto-DM on channel/group join requests"
      ],
      [
        "/promo",
        "Open Promo Hub campaign creator & tracker"
      ],
      [
        "/promostats",
        "View live click & conversion stats for DM promos"
      ],
      [
        "/recoverstarts",
        "Recover missing /start DM users via Telethon logs"
      ],
      [
        "/sangmata",
        "Open SangMata Pro Name/Username tracker panel"
      ],
      [
        "/sangmataoff",
        "Disable SangMata profile change alerts"
      ],
      [
        "/sangmataon",
        "Enable SangMata profile change alerts"
      ],
      [
        "/scandmstarts",
        "Scan & sync active reachable DM user pool"
      ],
      [
        "/scholars",
        "Open Scholars Kingdom DM broadcast & series studio"
      ],
      [
        "/secret",
        "Create an owner-managed secret announcement"
      ],
      [
        "/sentcard",
        "Send a formatted media/card broadcast to targets"
      ],
      [
        "/sentstop",
        "Stop an active scheduled or live broadcast"
      ],
      [
        "/senttext",
        "Send a formatted text broadcast to targets"
      ],
      [
        "/stoptag",
        "Immediately stop an active Tag Blast mention run"
      ],
      [
        "/tagmention",
        "Configure custom member mention tagging"
      ],
      [
        "/tagsettings",
        "Configure Tag Blast batch size & speed"
      ],
      [
        "/tagstatus",
        "Check status of running or completed Tag Blasts"
      ],
      [
        "/voting",
        "Open Voting Studio Pro poll & campaign manager"
      ]
    ]
  ],
  [
    "🔐 Locks, Filters, Cleanup, Menus & Rebrand",
    "Total silence, banned words, custom command menus, SendFile & Rebrand.",
    [
      [
        "/addban",
        "Add a word or phrase to the global banned-words list"
      ],
      [
        "/allowrebrand",
        "Grant a user permission to use Rebrand uploads"
      ],
      [
        "/banmutestatus",
        "Check auto-mute duration for banned-word triggers"
      ],
      [
        "/canceldeleteown",
        "Cancel an active Delete-Own cleanup task"
      ],
      [
        "/chup",
        "Activate high-speed Owner-only silence lock in group"
      ],
      [
        "/delban",
        "Remove a word from the banned-words list"
      ],
      [
        "/deleteown",
        "Bulk-delete your own messages in a target group"
      ],
      [
        "/destinations",
        "Manage saved SendFile target groups/channels"
      ],
      [
        "/Fileuploadoff",
        "Disable Rebrand file uploads (Owner DM only)"
      ],
      [
        "/Fileuploadon",
        "Enable Rebrand file uploads (Owner DM only)"
      ],
      [
        "/groupcommands",
        "Inspect saved custom command menus for groups"
      ],
      [
        "/listban",
        "List all currently blocked banned words"
      ],
      [
        "/lockreactions",
        "Lock group reactions so non-owners cannot react"
      ],
      [
        "/mutegroup",
        "Enable Total Silence across a selected group"
      ],
      [
        "/personalmute",
        "Manage personal per-user silent mute locks"
      ],
      [
        "/rebrandbrand",
        "Configure custom brand header/watermark for Rebrand"
      ],
      [
        "/rebrandtarget",
        "Set a Rebrand output destination group/topic"
      ],
      [
        "/rebrandtargets",
        "View or manage all Rebrand output destinations"
      ],
      [
        "/rebrandunwatch",
        "Stop watching a source topic for auto-rebrand"
      ],
      [
        "/rebrandwatch",
        "Watch a source topic for automatic file rebranding"
      ],
      [
        "/removegroupcommands",
        "Remove custom bot command menu from a group"
      ],
      [
        "/resetgroupcommands",
        "Reset a group's command menu back to defaults"
      ],
      [
        "/revokerebrand",
        "Revoke a user's Rebrand upload permission"
      ],
      [
        "/sendfile",
        "Forward/send a rebranded or queued file to targets"
      ],
      [
        "/sendingoff",
        "Pause outgoing SendFile delivery queue"
      ],
      [
        "/sendingon",
        "Resume outgoing SendFile delivery queue"
      ],
      [
        "/setallgroupcommands",
        "Apply a shared command menu to all groups"
      ],
      [
        "/setbanmute",
        "Set mute duration for banned-word violations"
      ],
      [
        "/setgroupcommands",
        "Customize visible slash commands for one group"
      ],
      [
        "/setrebrandnotes",
        "Configure footer notes attached to rebranded files"
      ],
      [
        "/topicdelete",
        "Bulk-delete messages inside a specific forum topic"
      ],
      [
        "/topicinspect",
        "Inspect message counts & metadata of a forum topic"
      ],
      [
        "/UI",
        "Open Group UI Message Studio to customize bot texts"
      ],
      [
        "/uicancel",
        "Cancel an active Group UI Studio edit session"
      ],
      [
        "/unblock",
        "Clear owner mute/block lock on a user"
      ],
      [
        "/unchup",
        "Lift an active /chup silence lock in the group"
      ],
      [
        "/unlockreactions",
        "Remove reaction lock so members can react again"
      ],
      [
        "/unmuteall",
        "Lift all active mutes & /chup locks in the group"
      ],
      [
        "/unmutegroup",
        "Disable Total Silence in a selected group"
      ]
    ]
  ]
];

export const OTHERS_PAGES = [
  [
    "⚡ Inline Mode (@Elisha_m_bot Anywhere)",
    "Type @Elisha_m_bot inside ANY chat or group to use live inline cards:",
    [
      [
        "@Elisha_m_bot @user msg",
        "Send Burn, Anonymous or Secret inline whisper"
      ],
      [
        "@Elisha_m_bot burn @user msg",
        "Send a one-time Burn-after-reading whisper"
      ],
      [
        "@Elisha_m_bot anon @user msg",
        "Send an Anonymous whisper (sender hidden)"
      ],
      [
        "@Elisha_m_bot aburn @user msg",
        "Send an Anonymous one-time Burn whisper"
      ],
      [
        "@Elisha_m_bot name @user",
        "Live SangMata Name & Username history card"
      ],
      [
        "@Elisha_m_bot history @user 7d",
        "Live interactive Chat History card (24h/7d/30d/All)"
      ],
      [
        "@Elisha_m_bot ask <question>",
        "Instant interactive Elisha AI answer card"
      ],
      [
        "@Elisha_m_bot quiz <topic>",
        "Interactive 4-option verified NEET/JEE MCQ"
      ],
      [
        "@Elisha_m_bot test",
        "Share upcoming Yakeen 2.0 Test & Syllabus card"
      ],
      [
        "@Elisha_m_bot series",
        "Share today's UDAAN / Khamosh Khat episode"
      ]
    ]
  ],
  [
    "🚀 Natural Triggers, Mini Apps & Smart Studios",
    "Hands-free triggers & standalone web apps built into ELISHA:",
    [
      [
        "Elisha explain / solve",
        "Reply to any photo/text doubt in Doubt topics for 2-pass verified handwritten notes + Hinglish"
      ],
      [
        "/sticker <color> <text>",
        "Glowing 3D Neon moving sticker in groups (colors: pink, cyan, fire, gold, green, purple, ice, rgb)"
      ],
      [
        "ELISHA Academy (:8088)",
        "Full NEET/JEE Mock Tests, QOTD, Notes & Leaderboard Mini App via /app"
      ],
      [
        "Sticker Studio Pro (:8090)",
        "Clone packs, link changer, 5 shapes, Sticker↔Emoji whole pack & Merge 2–10 packs via /Stickerstudio"
      ],
      [
        "Guard Gate (:8089)",
        "Anti-bot join verification Mini App with Owner-only approval via /guardmode"
      ],
      [
        "Daily Series Engine",
        "Automated 113-day morning UDAAN & nightly Khamosh Khat broadcasts"
      ],
      [
        "ELISHA iska chat history do",
        "Owner natural-language trigger on reply to pull 2-user PNG chat cards"
      ],
      [
        "Elisha chup / Elisha bol",
        "Owner quick phrases to silence or resume Group AI instantly"
      ]
    ]
  ]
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
  rows.sort((a, b) => { const x = a[0].replace(/^\/+/, '').toLowerCase(); const y = b[0].replace(/^\/+/, '').toLowerCase(); return x < y ? -1 : x > y ? 1 : 0; });
  return rows;
}

export function buildHelpHomeView(owner) {
  const mCnt = countPages(MEMBER_PAGES);
  const aCnt = countPages(ADMIN_PAGES);
  const oCnt = countPages(OWNER_PAGES);
  const totalCmds = new Set([...MEMBER_PAGES, ...ADMIN_PAGES, ...OWNER_PAGES].flatMap(p => p[2].map(([cmd]) => cmd.toLowerCase()))).size;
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
    `${catTitle} <b>— ${escapeHtml(subTitle)}</b>`,
    '━━━━━━━━━━━━━━━━━━━━━━━━',
    `<i>${escapeHtml(subDesc)}</i>`,
    '',
  ];
  for (const [cmd, desc] of items) {
    lines.push(`▸ <code>${escapeHtml(cmd)}</code> — ${escapeHtml(desc)}`);
  }

  lines.push('', `📄 <i>Section ${page + 1} of ${totalP} · ${items.length} items</i>`);
  const kb = [];
  if (totalP > 1) {
    const nav = [];
    if (page > 0) nav.push({ text: '◀ Prev', callback_data: `elhelp:cat:${category}:${page - 1}` });
    nav.push({ text: `📄 ${page + 1}/${totalP}`, callback_data: 'elhelp:noop' });
    if (page + 1 < totalP) nav.push({ text: 'Next ▶', callback_data: `elhelp:cat:${category}:${page + 1}` });
    kb.push(nav);
  }
  const lbl = (k, t) => (k === category ? `• ${t} •` : t);
  const ownerTxt = lbl('owner', owner ? '👑 Owner' : '👑 Owner 🔒');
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
    `🔤 <b>ELISHA A–Z COMMAND INDEX (${slice[0]?.[0].replace(/^\/+/, '')[0].toUpperCase() || 'A'}–${slice.at(-1)?.[0].replace(/^\/+/, '')[0].toUpperCase() || 'Z'})</b>`,
    '━━━━━━━━━━━━━━━━━━━━━━━━',
    `<i>Scope: ${owner ? 'All Roles (Owner View)' : 'Members + Admin'} · Total: ${rows.length} commands</i>`,
    '',
  ];
  for (const [cmd, desc, badge] of slice) {
    lines.push(`${badge} <code>${escapeHtml(cmd)}</code> — ${escapeHtml(desc)}`);
  }

  lines.push('', `📄 <i>Page ${page + 1} of ${totalP}</i>`);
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
    });
    return true;
  }

  const parts = data.split(':');
  const act = parts[1];

  if (act === 'noop') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    return true;
  }
  if (act === 'close') {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Closed' });
    try {
      await api.deleteMessage({ chat_id: cq.message.chat.id, message_id: cq.message.message_id });
    } catch {
      await api.editMessageReplyMarkup({ chat_id: cq.message.chat.id, message_id: cq.message.message_id, reply_markup: null }).catch(() => {});
    }
    return true;
  }

  let view = buildHelpHomeView(owner);
  if (act === 'home') {
    view = buildHelpHomeView(owner);
  } else if (act === 'cat') {
    const cat = parts[2] || 'members';
    if (cat === 'owner' && !owner) {
      await api.answerCallbackQuery({
        callback_query_id: cq.id,
        text: '⛔ Owner Only — You do not have permission to open Owner commands.',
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
    }).catch(err => { if (!String(err?.message || err).toLowerCase().includes('not modified')) throw err; });
  }
  return true;
}
