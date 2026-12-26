import { table, integer, text, real, boolean, json, index, primaryKey } from 'sdk/db';

export const kvStore = table('kv_store', {
  k: text('k').primaryKey(),
  v: json('v').notNull(),
});

export const users = table(
  'users',
  {
    id: integer('id').primaryKey(),
    username: text('username').notNull().default(''),
    firstName: text('first_name').notNull().default(''),
    lastName: text('last_name').notNull().default(''),
    points: integer('points').notNull().default(0),
    bonusPoints: integer('bonus_points').notNull().default(0),
    correctCount: integer('correct_count').notNull().default(0),
    attemptCount: integer('attempt_count').notNull().default(0),
    streakDays: integer('streak_days').notNull().default(0),
    protectedUntil: real('protected_until').notNull().default(0),
    customRole: text('custom_role').notNull().default(''),
    updatedAt: real('updated_at').notNull().default(0),
  },
  (t) => [index('idx_users_points').on(t.points)]
);

export const groups = table('groups', {
  id: integer('id').primaryKey(),
  title: text('title').notNull().default(''),
  chatType: text('chat_type').notNull().default('supergroup'),
  isBotAdmin: boolean('is_bot_admin').notNull().default(false),
  isApproved: boolean('is_approved').notNull().default(true),
  muteEnabled: boolean('mute_enabled').notNull().default(false),
  welcomeEnabled: boolean('welcome_enabled').notNull().default(false),
  welcomeText: text('welcome_text').notNull().default(''),
  quizThreadId: integer('quiz_thread_id').notNull().default(0),
  leaderboardThreadId: integer('leaderboard_thread_id').notNull().default(0),
  dripEnabled: boolean('drip_enabled').notNull().default(false),
  dripMode: text('drip_mode').notNull().default('off'),
  dripThreadId: integer('drip_thread_id').notNull().default(0),
  profileEnabled: boolean('profile_enabled').notNull().default(true),
  aiEnabled: boolean('ai_enabled').notNull().default(true),
  updatedAt: real('updated_at').notNull().default(0),
});

export const questionBank = table(
  'question_bank',
  {
    id: integer('id').primaryKey(),
    subject: text('subject').notNull().default('General'),
    chapter: text('chapter').notNull().default(''),
    topic: text('topic').notNull().default(''),
    questionText: text('question_text').notNull().default(''),
    optionA: text('option_a').notNull().default(''),
    optionB: text('option_b').notNull().default(''),
    optionC: text('option_c').notNull().default(''),
    optionD: text('option_d').notNull().default(''),
    correctOption: text('correct_option').notNull().default('A'),
    explanation: text('explanation').notNull().default(''),
    imageFileId: text('image_file_id').notNull().default(''),
    difficulty: text('difficulty').notNull().default('medium'),
    examType: text('exam_type').notNull().default('NEET'),
    questionFormat: text('question_format').notNull().default('mcq'),
    source: text('source').notNull().default('bank'),
    questionHash: text('question_hash').notNull().default(''),
  },
  (t) => [
    index('idx_qb_subject_chapter').on(t.subject, t.chapter),
    index('idx_qb_exam').on(t.examType),
  ]
);

export const advancedGroupSettings = table(
  'advanced_group_settings',
  {
    chatId: integer('chat_id').notNull(),
    settingKey: text('setting_key').notNull(),
    settingValue: text('setting_value').notNull().default(''),
    updatedAt: real('updated_at').notNull().default(0),
  },
  (t) => [primaryKey({ columns: [t.chatId, t.settingKey] })]
);

export const bioLinkSettings = table('bio_link_group_settings', {
  chatId: integer('chat_id').primaryKey(),
  enabled: boolean('enabled').notNull().default(false),
  updatedAt: real('updated_at').notNull().default(0),
});

export const totalSilenceSettings = table('total_silence_settings', {
  chatId: integer('chat_id').primaryKey(),
  enabled: boolean('enabled').notNull().default(false),
  updatedAt: real('updated_at').notNull().default(0),
});

export const nightModeTopics = table(
  'night_mode_topics',
  {
    chatId: integer('chat_id').notNull(),
    threadId: integer('thread_id').notNull().default(0),
    enabled: boolean('enabled').notNull().default(false),
    dayEnabled: boolean('day_enabled').notNull().default(false),
    nightStartMinute: integer('night_start_minute').notNull().default(1380),
    nightEndMinute: integer('night_end_minute').notNull().default(360),
    dayStartMinute: integer('day_start_minute').notNull().default(480),
    dayEndMinute: integer('day_end_minute').notNull().default(1080),
    adminsExempt: boolean('admins_exempt').notNull().default(true),
    lastState: text('last_state').notNull().default('open'),
    updatedAt: real('updated_at').notNull().default(0),
  },
  (t) => [primaryKey({ columns: [t.chatId, t.threadId] })]
);

export const quietModeSettings = table('group_quiet_mode_settings', {
  chatId: integer('chat_id').primaryKey(),
  dayEnabled: boolean('day_enabled').notNull().default(false),
  dayStartMinute: integer('day_start_minute').notNull().default(480),
  dayEndMinute: integer('day_end_minute').notNull().default(1080),
  dayAdminsExempt: boolean('day_admins_exempt').notNull().default(true),
  nightEnabled: boolean('night_enabled').notNull().default(false),
  nightStartMinute: integer('night_start_minute').notNull().default(1380),
  nightEndMinute: integer('night_end_minute').notNull().default(360),
  nightAdminsExempt: boolean('night_admins_exempt').notNull().default(true),
  lastState: text('last_state').notNull().default('open'),
  updatedAt: real('updated_at').notNull().default(0),
});

export const memberStickerSettings = table('member_sticker_settings', {
  chatId: integer('chat_id').primaryKey(),
  enabled: boolean('enabled').notNull().default(false),
  updatedAt: real('updated_at').notNull().default(0),
});

export const memberStickerUsers = table(
  'member_sticker_users',
  {
    chatId: integer('chat_id').notNull(),
    userId: integer('user_id').notNull(),
    username: text('username').notNull().default(''),
    displayName: text('display_name').notNull().default(''),
    updatedAt: real('updated_at').notNull().default(0),
  },
  (t) => [primaryKey({ columns: [t.chatId, t.userId] })]
);

export const bannedStickers = table(
  'banned_stickers',
  {
    chatId: integer('chat_id').notNull(),
    setOrId: text('set_or_id').notNull(),
    addedAt: real('added_at').notNull().default(0),
  },
  (t) => [primaryKey({ columns: [t.chatId, t.setOrId] })]
);

export const wordTriggers = table(
  'word_triggers',
  {
    chatId: integer('chat_id').notNull(),
    triggerWord: text('trigger_word').notNull(),
    replyType: text('reply_type').notNull().default('text'),
    replyValue: text('reply_value').notNull().default(''),
    updatedAt: real('updated_at').notNull().default(0),
  },
  (t) => [primaryKey({ columns: [t.chatId, t.triggerWord] })]
);

export const groupUiOverrides = table(
  'group_ui_overrides',
  {
    chatId: integer('chat_id').notNull(),
    slotKey: text('slot_key').notNull(),
    customText: text('custom_text').notNull().default(''),
    buttonsJson: text('buttons_json').notNull().default('[]'),
    showPreviewBtn: boolean('show_preview_btn').notNull().default(false),
    updatedAt: real('updated_at').notNull().default(0),
  },
  (t) => [primaryKey({ columns: [t.chatId, t.slotKey] })]
);

export const groupWarnings = table(
  'group_warnings',
  {
    chatId: integer('chat_id').notNull(),
    userId: integer('user_id').notNull(),
    count: integer('count').notNull().default(0),
    lastReason: text('last_reason').notNull().default(''),
    updatedAt: real('updated_at').notNull().default(0),
  },
  (t) => [primaryKey({ columns: [t.chatId, t.userId] })]
);

export const chupLocks = table(
  'elisha_chup_locks',
  {
    chatId: integer('chat_id').notNull(),
    userId: integer('user_id').notNull(),
    untilTs: real('until_ts').notNull().default(0),
    lockedBy: integer('locked_by').notNull().default(0),
  },
  (t) => [primaryKey({ columns: [t.chatId, t.userId] })]
);

export const approvedMembers = table(
  'approved_group_members',
  {
    chatId: integer('chat_id').notNull(),
    userId: integer('user_id').notNull(),
    addedAt: real('added_at').notNull().default(0),
  },
  (t) => [primaryKey({ columns: [t.chatId, t.userId] })]
);

export const bannedWords = table(
  'banned_words',
  {
    chatId: integer('chat_id').notNull(),
    word: text('word').notNull(),
  },
  (t) => [primaryKey({ columns: [t.chatId, t.word] })]
);

export const allDayQuizConfigs = table('all_day_quiz_configs', {
  id: integer('id').primaryKey(),
  ownerId: integer('owner_id').notNull().default(0),
  chatId: integer('chat_id').notNull(),
  threadId: integer('thread_id').notNull().default(0),
  title: text('title').notNull().default('Daily All-Day Quiz'),
  subjectsJson: text('subjects_json').notNull().default('[]'),
  questionIdsJson: text('question_ids_json').notNull().default('[]'),
  nextIndex: integer('next_index').notNull().default(0),
  active: boolean('active').notNull().default(false),
  currentPollId: text('current_poll_id').notNull().default(''),
  status: text('status').notNull().default('idle'),
  intervalMinutes: integer('interval_minutes').notNull().default(15),
  lastSentTs: real('last_sent_ts').notNull().default(0),
});

export const quizPollMappings = table(
  'quiz_poll_mappings',
  {
    pollId: text('poll_id').primaryKey(),
    chatId: integer('chat_id').notNull(),
    questionId: integer('question_id').notNull().default(0),
    correctIndex: integer('correct_index').notNull().default(0),
    configId: integer('config_id').notNull().default(0),
    createdAt: real('created_at').notNull().default(0),
  },
  (t) => [index('idx_poll_chat').on(t.chatId)]
);

export const quizScores = table(
  'quiz_scores',
  {
    chatId: integer('chat_id').notNull(),
    userId: integer('user_id').notNull(),
    dayKey: text('day_key').notNull(),
    firstName: text('first_name').notNull().default(''),
    correct: integer('correct').notNull().default(0),
    attempts: integer('attempts').notNull().default(0),
    points: integer('points').notNull().default(0),
  },
  (t) => [primaryKey({ columns: [t.chatId, t.userId, t.dayKey] })]
);

export const joinRequestPending = table(
  'join_request_pending',
  {
    chatId: integer('chat_id').notNull(),
    userId: integer('user_id').notNull(),
    expectedHash: text('expected_hash').notNull().default(''),
    dmMsgId: integer('dm_msg_id').notNull().default(0),
    verified: boolean('verified').notNull().default(false),
    createdAt: real('created_at').notNull().default(0),
  },
  (t) => [primaryKey({ columns: [t.chatId, t.userId] })]
);

export const promoCampaigns = table('promo_campaigns', {
  id: integer('id').primaryKey(),
  dataJson: text('data_json').notNull().default('{}'),
  enabled: boolean('enabled').notNull().default(false),
  nextRunTs: real('next_run_ts').notNull().default(0),
});

export const dmContacts = table('dm_contacts', {
  userId: integer('user_id').primaryKey(),
  firstName: text('first_name').notNull().default(''),
  username: text('username').notNull().default(''),
  active: boolean('active').notNull().default(true),
  updatedAt: real('updated_at').notNull().default(0),
});

export const miniappUsers = table('miniapp_users', {
  userId: integer('user_id').primaryKey(),
  username: text('username').notNull().default(''),
  firstName: text('first_name').notNull().default(''),
  lastName: text('last_name').notNull().default(''),
  dailyGoal: integer('daily_goal').notNull().default(30),
  theme: text('theme').notNull().default('dark'),
  hasPass: boolean('has_pass').notNull().default(false),
  passExpiresAt: text('pass_expires_at').notNull().default(''),
  isLocked: boolean('is_locked').notNull().default(false),
  appPoints: integer('app_points').notNull().default(0),
  streakDays: integer('streak_days').notNull().default(0),
  bestStreak: integer('best_streak').notNull().default(0),
  selectedAvatar: text('selected_avatar').notNull().default(''),
  customDisplayName: text('custom_display_name').notNull().default(''),
  updatedAt: real('updated_at').notNull().default(0),
});

export const miniappSavedQuestions = table(
  'miniapp_saved_questions',
  {
    userId: integer('user_id').notNull(),
    questionId: integer('question_id').notNull(),
    createdAt: real('created_at').notNull().default(0),
  },
  (t) => [primaryKey({ columns: [t.userId, t.questionId] })]
);

export const miniappSessions = table(
  'miniapp_sessions',
  {
    sessionId: text('session_id').primaryKey(),
    userId: integer('user_id').notNull(),
    status: text('status').notNull().default('active'),
    payloadJson: text('payload_json').notNull().default('{}'),
    updatedAt: real('updated_at').notNull().default(0),
  },
  (t) => [index('idx_msess_user').on(t.userId)]
);

export const mockTests = table('mock_tests', {
  id: text('id').primaryKey(),
  title: text('title').notNull().default(''),
  batch: text('batch').notNull().default(''),
  category: text('category').notNull().default('NEET'),
  durationMinutes: integer('duration_minutes').notNull().default(180),
  totalQuestions: integer('total_questions').notNull().default(0),
  maxMarks: integer('max_marks').notNull().default(720),
  subjectsJson: text('subjects_json').notNull().default('[]'),
  questionIdsJson: text('question_ids_json').notNull().default('[]'),
  isFree: boolean('is_free').notNull().default(true),
  isLive: boolean('is_live').notNull().default(true),
});

export const appSettings = table('app_settings', {
  key: text('key').primaryKey(),
  value: text('value').notNull().default(''),
});

export const whispers = table('inline_whispers', {
  id: text('id').primaryKey(),
  senderId: integer('sender_id').notNull(),
  targetRef: text('target_ref').notNull().default(''),
  secretText: text('secret_text').notNull().default(''),
  createdAt: real('created_at').notNull().default(0),
});

export const topicAutoDeleteSettings = table(
  'topic_auto_delete_settings',
  {
    chatId: integer('chat_id').notNull(),
    threadId: integer('thread_id').notNull().default(0),
    enabled: boolean('enabled').notNull().default(false),
    intervalMinutes: integer('interval_minutes').notNull().default(15),
    updatedAt: real('updated_at').notNull().default(0),
  },
  (t) => [primaryKey({ columns: [t.chatId, t.threadId] })]
);

export const topicAutoDeleteMessages = table(
  'topic_auto_delete_messages',
  {
    chatId: integer('chat_id').notNull(),
    threadId: integer('thread_id').notNull().default(0),
    messageId: integer('message_id').notNull(),
    createdAt: real('created_at').notNull().default(0),
  },
  (t) => [
    primaryKey({ columns: [t.chatId, t.threadId, t.messageId] }),
    index('idx_tad_created').on(t.createdAt),
  ]
);
