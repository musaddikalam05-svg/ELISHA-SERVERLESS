import { table, integer, text, real, boolean, json, index, primaryKey, uniqueIndex, sql } from 'sdk/db';

export const kvStore = table('kv_store', {
  k: text('k').primaryKey(),
  v: json('v').notNull(),
});

export const users = table(
  'users',
  {
    id: integer('id').primaryKey(),
    username: text('username'),
    firstName: text('first_name'),
    lastName: text('last_name'),
    points: integer('points').notNull().default(0),
    bonusPoints: integer('bonus_points').notNull().default(0),
    correctCount: integer('correct_count').notNull().default(0),
    attemptCount: integer('attempt_count').notNull().default(0),
    streakDays: integer('streak_days').notNull().default(0),
    protectedUntil: real('protected_until').notNull().default(0),
    customRole: text('custom_role').notNull().default(''),
    updatedAt: real('updated_at').notNull().default(sql`(unixepoch())`),
    createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  },
  (t) => [uniqueIndex('p1_uq_users_0').on(t.id), index('idx_users_points').on(t.points)]
);

export const groups = table('groups', {
  id: integer('id').primaryKey(),
  title: text('title').notNull(),
  chatType: text('chat_type').notNull(),
  isBotAdmin: boolean('is_bot_admin').notNull().default(false),
  isApproved: boolean('is_approved').notNull().default(false),
  muteEnabled: boolean('mute_enabled').notNull().default(false),
  welcomeEnabled: boolean('welcome_enabled').notNull().default(false),
  welcomeText: text('welcome_text').notNull().default(''),
  quizThreadId: integer('quiz_thread_id'),
  leaderboardThreadId: integer('live_leaderboard_thread_id'),
  dripEnabled: boolean('drip_enabled').notNull().default(false),
  dripMode: text('drip_mode').notNull().default('off'),
  dripThreadId: integer('drip_thread_id').notNull().default(0),
  profileEnabled: boolean('profile_enabled').notNull().default(true),
  aiEnabled: boolean('ai_enabled').notNull().default(true),
  updatedAt: real('updated_at').notNull().default(sql`(unixepoch())`),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  muteUntil: text('mute_until'),
  mutedPermissions: text('muted_permissions'),
  memberIds: text('member_ids').default("[]"),
  yakeenAnnouncementThreadId: integer('yakeen_announcement_thread_id'),
  yakeenAnnouncementMessageId: integer('yakeen_announcement_message_id'),
  yakeenAnnouncementEnabled: integer('yakeen_announcement_enabled').notNull().default(1),
  pollAnnouncementThreadId: integer('poll_announcement_thread_id'),
  yakeenAnnouncementNrtsMessageId: integer('yakeen_announcement_nrts_message_id'),
}, (t) => [uniqueIndex('p1_uq_groups_0').on(t.id)]);

export const questionBank = table(
  'question_bank',
  {
    id: integer('id').primaryKey({ autoIncrement: true }),
    subject: text('subject').notNull(),
    chapter: text('chapter').notNull(),
    topic: text('topic'),
    questionText: text('question_text').notNull(),
    optionA: text('option_a').notNull(),
    optionB: text('option_b').notNull(),
    optionC: text('option_c').notNull(),
    optionD: text('option_d').notNull(),
    correctOption: text('correct_option').notNull(),
    explanation: text('explanation'),
    imageFileId: text('image_file_id'),
    difficulty: text('difficulty').notNull().default('medium'),
    examType: text('exam_type').notNull().default('NEET'),
    questionFormat: text('question_format').notNull().default('MCQ'),
    source: text('source').notNull().default('bank'),
    questionHash: text('question_hash').notNull(),
    createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  },
  (t) => [uniqueIndex('p1_uq_question_bank_0').on(t.subject,t.chapter,t.questionHash),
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
}, (t) => [uniqueIndex('p1_uq_total_silence_settings_0').on(t.chatId)]);

export const nightModeTopics = table(
  'night_mode_topics',
  {
    chatId: integer('chat_id').notNull(),
    threadId: integer('thread_id').notNull(),
    enabled: boolean('enabled').notNull().default(true),
    dayEnabled: boolean('day_enabled').notNull().default(false),
    nightStartMinute: integer('night_start_minute').notNull().default(1320),
    nightEndMinute: integer('night_end_minute').notNull().default(420),
    dayStartMinute: integer('day_start_minute').notNull().default(540),
    dayEndMinute: integer('day_end_minute').notNull().default(900),
    adminsExempt: boolean('admins_exempt').notNull().default(true),
    lastState: text('last_state').notNull().default('open'),
    updatedAt: real('updated_at').notNull().default(0),
    notificationMessageId: integer('notification_message_id'),
    createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
    dayNotificationMessageId: integer('day_notification_message_id'),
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
  dayNotificationMessageId: integer('day_notification_message_id'),
  nightNotificationMessageId: integer('night_notification_message_id'),
  dayBtnText: text('day_btn_text'),
  dayBtnUrl: text('day_btn_url'),
  dayBtnStyle: text('day_btn_style'),
  nightBtnText: text('night_btn_text'),
  nightBtnUrl: text('night_btn_url'),
  nightBtnStyle: text('night_btn_style'),
}, (t) => [uniqueIndex('p1_uq_group_quiet_mode_settings_0').on(t.chatId)]);

export const memberStickerSettings = table('member_sticker_settings', {
  chatId: integer('chat_id').primaryKey(),
  enabled: boolean('enabled').notNull().default(false),
  updatedAt: real('updated_at').notNull().default(0),
  userId: integer('user_id'),
  username: text('username'),
  displayName: text('display_name'),
}, (t) => [uniqueIndex('p1_uq_member_sticker_settings_0').on(t.chatId,t.userId)]);

export const memberStickerUsers = table(
  'member_sticker_users',
  {
    chatId: integer('chat_id').notNull(),
    userId: integer('user_id').notNull(),
    username: text('username').notNull().default(''),
    displayName: text('display_name').notNull().default(''),
    updatedAt: real('updated_at').notNull().default(0),
  },
  (t) => [index('ix_member_sticker_username').on(t.chatId,t.username), primaryKey({ columns: [t.chatId, t.userId] })]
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
    count: integer('warning_count').notNull().default(0),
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
    lockedAt: text('locked_at').notNull().default(sql`CURRENT_TIMESTAMP`),
    expiresAt: text('expires_at'),
    threadId: integer('thread_id'),
    targetName: text('target_name'),
  },
  (t) => [primaryKey({ columns: [t.chatId, t.userId] })]
);

export const approvedMembers = table(
  'approved_group_members',
  {
    chatId: integer('chat_id').notNull(),
    userId: integer('user_id').notNull(),
    addedAt: real('added_at').notNull().default(0),
    approvedBy: integer('approved_by'),
    createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
    quietBypass: integer('quiet_bypass').notNull().default(1),
    mediaLinks: integer('media_links').notNull().default(1),
    floodWords: integer('flood_words').notNull().default(1),
    totalSilence: integer('total_silence').notNull().default(0),
    emergencyMute: integer('emergency_mute').notNull().default(0),
    nightMode: integer('night_mode').notNull().default(0),
    classMode: integer('class_mode').notNull().default(0),
    generalMute: integer('general_mute').notNull().default(0),
  },
  (t) => [primaryKey({ columns: [t.chatId, t.userId] })]
);

export const bannedWords = table(
  'banned_words',
  {
    chatId: integer('chat_id').notNull(),
    word: text('word').notNull(),
    id: integer('id'),
    createdAt: text('created_at').notNull(),
  },
  (t) => [uniqueIndex('p1_uq_banned_words_0').on(t.word), primaryKey({ columns: [t.chatId, t.word] })]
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
  chapterPairsJson: text('chapter_pairs_json').notNull(),
  startedAt: text('started_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  finishedAt: text('finished_at'),
  sendState: text('send_state').notNull().default("ready"),
  pendingQuestionId: integer('pending_question_id'),
  deadlineAt: text('deadline_at'),
  announcementSent: integer('announcement_sent').notNull().default(0),
});

export const quizPollMappings = table(
  'quiz_poll_mappings',
  {
    pollId: text('poll_id').unique().notNull(),
    chatId: integer('chat_id'),
    questionId: integer('question_id').notNull(),
    correctIndex: integer('correct_index').notNull().default(0),
    configId: integer('config_id').notNull().default(0),
    createdAt: real('created_at').notNull().default(sql`(unixepoch())`),
    id: integer('id').primaryKey({ autoIncrement: true }),
    quizRunId: integer('quiz_run_id').notNull(),
  },
  (t) => [index('ix_quiz_poll_mappings_quiz_run_id').on(t.quizRunId), index('ix_quiz_poll_mappings_question_id').on(t.questionId), index('idx_poll_chat').on(t.chatId), uniqueIndex('uq_quiz_poll_mappings_run_question').on(t.quizRunId, t.questionId)]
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
    lastRunAt: text('last_run_at').notNull(),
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

export const aiGroupContext = table('ai_group_context', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  chatId: integer('chat_id').notNull(),
  userName: text('user_name').notNull(),
  role: text('role').notNull(),
  content: text('content').notNull(),
  createdAt: text('created_at').default(sql`CURRENT_TIMESTAMP`),
});

export const aiMemory = table('ai_memory', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  chatId: integer('chat_id').notNull(),
  userId: integer('user_id'),
  userName: text('user_name').notNull(),
  memoryType: text('memory_type').notNull().default("general"),
  content: text('content').notNull(),
  importance: integer('importance').notNull().default(1),
  createdAt: text('created_at').default(sql`CURRENT_TIMESTAMP`),
  updatedAt: text('updated_at').default(sql`CURRENT_TIMESTAMP`),
});

export const aiQuestionControl = table('ai_question_control', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  enabled: integer('enabled').notNull().default(0),
  dailyTarget: integer('daily_target').notNull().default(500),
  selectedSubjectsJson: text('selected_subjects_json').notNull().default("[]"),
  lastRunDate: text('last_run_date'),
  lastEnqueuedCount: integer('last_enqueued_count').notNull().default(0),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  selectedChaptersJson: text('selected_chapters_json').notNull().default("{}"),
  mixMode: text('mix_mode').default("mixed"),
  focusSubject: text('focus_subject').default("Physics"),
});

export const aiQuestionHourlyRunJobs = table('ai_question_hourly_run_jobs', {
  runDate: text('run_date'),
  slotHour: integer('slot_hour'),
  jobId: integer('job_id'),
}, (t) => [primaryKey({columns:[t.runDate,t.slotHour,t.jobId]})]);

export const aiQuestionHourlyRuns = table('ai_question_hourly_runs', {
  runDate: text('run_date'),
  slotHour: integer('slot_hour'),
  status: text('status').notNull().default("pending"),
  keySlot: integer('key_slot'),
  createdAt: text('created_at').default(sql`CURRENT_TIMESTAMP`),
  enqueuedAt: text('enqueued_at'),
  completedAt: text('completed_at'),
}, (t) => [primaryKey({columns:[t.runDate,t.slotHour]})]);

export const alembicVersion = table('alembic_version', {
  versionNum: text('version_num').primaryKey(),
});

export const allDayQuizAiExplanations = table('all_day_quiz_ai_explanations', {
  questionId: integer('question_id').primaryKey(),
  explanation: text('explanation').notNull(),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
});

export const allDayQuizAnswers = table('all_day_quiz_answers', {
  pollId: text('poll_id'),
  userId: integer('user_id'),
  selectedOption: text('selected_option'),
  isCorrect: integer('is_correct').notNull(),
  points: integer('points').notNull(),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [primaryKey({columns:[t.pollId,t.userId]})]);

export const allDayQuizPending = table('all_day_quiz_pending', {
  ownerId: integer('owner_id').primaryKey(),
  subjectsJson: text('subjects_json').notNull(),
  chapterPairsJson: text('chapter_pairs_json').notNull(),
  questionIdsJson: text('question_ids_json').notNull(),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
});

export const allDayQuizPollTracking = table('all_day_quiz_poll_tracking', {
  pollId: text('poll_id').notNull().unique(),
  configId: integer('config_id').notNull(),
  chatId: integer('chat_id').notNull(),
  threadId: integer('thread_id').notNull(),
  questionId: integer('question_id').notNull(),
  questionText: text('question_text').notNull(),
  correctOption: text('correct_option').notNull(),
  explanation: text('explanation'),
  optionsJson: text('options_json'),
  messageId: integer('message_id'),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
});

export const allDayQuizTopics = table('all_day_quiz_topics', {
  ownerId: integer('owner_id').primaryKey(),
  chatId: integer('chat_id').notNull(),
  threadId: integer('thread_id').notNull(),
  registeredAt: text('registered_at').notNull().default(sql`CURRENT_TIMESTAMP`),
});

export const autoquizJobs = table('autoquiz_jobs', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  ownerId: integer('owner_id').notNull(),
  status: text('status').notNull().default("running"),
  subject: text('subject').notNull(),
  chapter: text('chapter').notNull(),
  chapterDetailsJson: text('chapter_details_json'),
  requestedCount: integer('requested_count').notNull(),
  generatedCount: integer('generated_count').notNull().default(0),
  questionsJson: text('questions_json').notNull().default("[]"),
  retryRound: integer('retry_round').notNull().default(0),
  maxRetryRounds: integer('max_retry_rounds').notNull().default(5),
  progressChatId: integer('progress_chat_id'),
  progressMessageId: integer('progress_message_id'),
  lastError: text('last_error'),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  questionStyle: text('question_style').notNull().default("normal"),
}, (t) => [index('ix_autoquiz_jobs_status').on(t.status), index('ix_autoquiz_jobs_owner_id').on(t.ownerId)]);

export const banWordMutes = table('ban_word_mutes', {
  chatId: integer('chat_id'),
  userId: integer('user_id'),
  expiresAt: text('expires_at').notNull(),
}, (t) => [primaryKey({columns:[t.chatId,t.userId]})]);

export const banWordReviews = table('ban_word_reviews', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  chatId: integer('chat_id').notNull(),
  userId: integer('user_id').notNull(),
  sourceText: text('source_text').notNull(),
  createdAt: text('created_at').notNull(),
});

export const banWordSettings = table('ban_word_settings', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  muteSeconds: integer('mute_seconds').notNull().default(1800),
  notificationTheme: text('notification_theme').notNull().default("emerald"),
  autocleanV822: integer('autoclean_v82_2').notNull().default(0),
});

export const bonusPoints = table('bonus_points', {
  chatId: integer('chat_id'),
  userId: integer('user_id'),
  balance: integer('balance').notNull().default(0),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [primaryKey({columns:[t.chatId,t.userId]})]);

export const bonusPointsTransactions = table('bonus_points_transactions', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  chatId: integer('chat_id').notNull(),
  actorId: integer('actor_id').notNull(),
  targetUserId: integer('target_user_id').notNull(),
  action: text('action').notNull(),
  amount: integer('amount').notNull(),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
});

export const botMessages = table('bot_messages', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  chatId: integer('chat_id').notNull(),
  messageId: integer('message_id').notNull(),
  chatTitle: text('chat_title').notNull(),
  text: text('text').notNull().default(""),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [index('ix_bot_messages_message_id').on(t.messageId), index('ix_bot_messages_chat_id').on(t.chatId), uniqueIndex('p1_bot_messages_0').on(t.chatId,t.messageId)]);

export const clearMessageIndex = table('clear_message_index', {
  chatId: integer('chat_id'),
  messageId: integer('message_id'),
  threadId: integer('thread_id').notNull().default(0),
  senderId: integer('sender_id'),
  senderIsBot: integer('sender_is_bot').notNull().default(0),
  createdAt: integer('created_at').notNull().default(0),
}, (t) => [primaryKey({columns:[t.chatId,t.messageId]})]);

export const dripAiQuestionReviews = table('drip_ai_question_reviews', {
  questionId: integer('question_id').primaryKey(),
  verdict: text('verdict').notNull(),
  reason: text('reason'),
  reviewJson: text('review_json'),
  reviewedAt: text('reviewed_at').notNull().default(sql`CURRENT_TIMESTAMP`),
});

export const dripInvalidQuestionArchive = table('drip_invalid_question_archive', {
  archiveId: integer('archive_id').primaryKey(),
  questionId: integer('question_id').notNull(),
  rowJson: text('row_json').notNull(),
  reason: text('reason').notNull(),
  aiReviewJson: text('ai_review_json'),
  archivedAt: text('archived_at').notNull().default(sql`CURRENT_TIMESTAMP`),
});

export const dripPollAnswers = table('drip_poll_answers', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  pollId: text('poll_id').notNull(),
  userId: integer('user_id').notNull(),
  selectedOption: text('selected_option'),
  isCorrect: integer('is_correct').notNull(),
  points: integer('points').notNull(),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [uniqueIndex('p1_drip_poll_answers_0').on(t.pollId,t.userId)]);

export const dripPollTracking = table('drip_poll_tracking', {
  pollId: text('poll_id').notNull().unique(),
  chatId: integer('chat_id').notNull(),
  messageThreadId: integer('message_thread_id'),
  questionText: text('question_text').notNull(),
  correctOption: text('correct_option').notNull(),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  explanation: text('explanation'),
  explanationMessageId: integer('explanation_message_id'),
  optionsJson: text('options_json'),
});

export const dripQuestionHistory = table('drip_question_history', {
  chatId: integer('chat_id'),
  questionId: integer('question_id'),
  servedAt: text('served_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [primaryKey({columns:[t.chatId,t.questionId]})]);

export const dripSessions = table('drip_sessions', {
  chatId: integer('chat_id').primaryKey(),
  intervalSeconds: integer('interval_seconds').notNull().default(60),
  questionIdsJson: text('question_ids_json').notNull().default("[]"),
  nextIndex: integer('next_index').notNull().default(0),
  currentMessageId: integer('current_message_id'),
  currentPollId: text('current_poll_id'),
  active: integer('active').notNull().default(0),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  shuffleInitialized: integer('shuffle_initialized').notNull().default(0),
  currentQuestionMessageId: integer('current_question_message_id'),
  pendingQuestionId: integer('pending_question_id'),
  nextDeliveryAt: text('next_delivery_at'),
});

export const dripSettings = table('drip_settings', {
  settingKey: text('setting_key').primaryKey(),
  settingValue: text('setting_value').notNull(),
});

export const emergencyMuteExemptTopics = table('emergency_mute_exempt_topics', {
  chatId: integer('chat_id'),
  threadId: integer('thread_id'),
  exemptBy: integer('exempt_by'),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [primaryKey({columns:[t.chatId,t.threadId]})]);

export const emergencyMuteSettings = table('emergency_mute_settings', {
  chatId: integer('chat_id').notNull(),
  threadId: integer('thread_id').notNull(),
  enabled: integer('enabled').notNull().default(0),
  adminsExempt: integer('admins_exempt').notNull().default(1),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [primaryKey({columns:[t.chatId,t.threadId]})]);

export const first3Claims = table('first3_claims', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  groupId: integer('group_id').notNull(),
  messageId: integer('message_id').notNull(),
  userId: integer('user_id').notNull(),
  userName: text('user_name').notNull(),
  claimedAt: text('claimed_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [uniqueIndex('p1_first3_claims_0').on(t.groupId,t.messageId,t.userId)]);

export const groupAiMemory = table('group_ai_memory', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  groupId: integer('group_id').notNull(),
  userId: integer('user_id').notNull(),
  userName: text('user_name').notNull().default("Unknown User"),
  username: text('username'),
  messageText: text('message_text').notNull(),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [index('ix_group_ai_memory_user_id').on(t.userId), index('ix_group_ai_memory_group_id').on(t.groupId), index('ix_group_ai_memory_created_at').on(t.createdAt)]);

export const groupAntispamSettings = table('group_antispam_settings', {
  chatId: integer('chat_id').primaryKey(),
  bannedWordsEnabled: integer('banned_words_enabled').notNull().default(1),
  floodEnabled: integer('flood_enabled').notNull().default(0),
  linksEnabled: integer('links_enabled').notNull().default(0),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  floodLimit: integer('flood_limit').notNull().default(5),
  floodWindowSeconds: integer('flood_window_seconds').notNull().default(8),
  floodMuteMinutes: integer('flood_mute_minutes').notNull().default(30),
  qrEnabled: integer('qr_enabled').notNull().default(0),
  qrPunishment: text('qr_punishment').notNull().default("mute"),
  floodPunishment: text('flood_punishment').notNull().default("mute"),
  linkPunishment: text('link_punishment').notNull().default("mute"),
  scamLinkPunishment: text('scam_link_punishment').notNull().default("mute"),
  bwPunishment: text('bw_punishment').notNull().default("mute"),
  bwMuteMinutes: integer('bw_mute_minutes').notNull().default(30),
  bwAiDetect: integer('bw_ai_detect').notNull().default(1),
});

export const groupEyesReactionCategoryEmojis = table('group_eyes_reaction_category_emojis', {
  chatId: integer('chat_id'),
  category: text('category'),
  emoji: text('emoji'),
}, (t) => [primaryKey({columns:[t.chatId,t.category,t.emoji]})]);

export const groupEyesReactionEmojis = table('group_eyes_reaction_emojis', {
  chatId: integer('chat_id'),
  emoji: text('emoji'),
}, (t) => [primaryKey({columns:[t.chatId,t.emoji]})]);

export const groupEyesReactionModes = table('group_eyes_reaction_modes', {
  chatId: integer('chat_id').primaryKey(),
  mode: text('mode').notNull().default("both"),
}, (t) => [uniqueIndex('p1_uq_group_eyes_reaction_modes_0').on(t.chatId)]);

export const groupEyesReactionSettings = table('group_eyes_reaction_settings', {
  chatId: integer('chat_id').primaryKey(),
  enabled: integer('enabled').notNull().default(sql`FALSE`),
  updatedAt: text('updated_at').notNull(),
}, (t) => [uniqueIndex('p1_uq_group_eyes_reaction_settings_0').on(t.chatId)]);

export const groupPersonalMutes = table('group_personal_mutes', {
  chatId: integer('chat_id').notNull(),
  userId: integer('user_id').notNull(),
  muteUntil: text('mute_until'),
  mutedBy: integer('muted_by'),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  adminPermissions: text('admin_permissions'),
  muteReason: text('mute_reason'),
  memberPermissions: text('member_permissions'),
  nativeLock: integer('native_lock').notNull().default(0),
  chupLock: integer('chup_lock').notNull().default(0),
}, (t) => [primaryKey({columns:[t.chatId,t.userId]})]);

export const groupSpamRestrictions = table('group_spam_restrictions', {
  chatId: integer('chat_id'),
  userId: integer('user_id'),
  userName: text('user_name'),
  restrictedUntil: text('restricted_until').notNull(),
  reason: text('reason').notNull(),
  savedPermissions: text('saved_permissions').notNull(),
  createdAt: text('created_at').notNull(),
}, (t) => [primaryKey({columns:[t.chatId,t.userId]})]);

export const groupTopicMutes = table('group_topic_mutes', {
  chatId: integer('chat_id').notNull(),
  threadId: integer('thread_id').notNull(),
  muteUntil: text('mute_until'),
  mutedBy: integer('muted_by'),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [primaryKey({columns:[t.chatId,t.threadId]})]);

export const groupWelcomeEvent = table('group_welcome_event', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  groupId: integer('group_id').notNull(),
  userId: integer('user_id').notNull(),
  eventType: text('event_type').notNull(),
  messageText: text('message_text').notNull(),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [index('ix_group_welcome_event_group_id').on(t.groupId), index('ix_group_welcome_event_created_at').on(t.createdAt)]);

export const groupWelcomeHistory = table('group_welcome_history', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  groupId: integer('group_id').notNull(),
  userId: integer('user_id').notNull(),
  userName: text('user_name').notNull(),
  username: text('username'),
  joinCount: integer('join_count').notNull().default(0),
  leaveCount: integer('leave_count').notNull().default(0),
  lastJoinedAt: text('last_joined_at'),
  lastLeftAt: text('last_left_at'),
}, (t) => [index('ix_group_welcome_history_user_id').on(t.userId), index('ix_group_welcome_history_group_id').on(t.groupId)]);

export const invalidQuestionArchive = table('invalid_question_archive', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  quizRunId: integer('quiz_run_id'),
  questionId: integer('question_id'),
  bankId: integer('bank_id'),
  subject: text('subject'),
  chapter: text('chapter'),
  questionText: text('question_text').notNull(),
  optionA: text('option_a'),
  optionB: text('option_b'),
  optionC: text('option_c'),
  optionD: text('option_d'),
  correctOption: text('correct_option'),
  explanation: text('explanation'),
  reason: text('reason'),
  reviewJson: text('review_json'),
  archivedAt: text('archived_at').notNull().default(sql`CURRENT_TIMESTAMP`),
});

export const joinCaptchaCooldowns = table('join_captcha_cooldowns', {
  chatId: integer('chat_id'),
  userId: integer('user_id'),
  expiresAt: real('expires_at').notNull(),
}, (t) => [primaryKey({columns:[t.chatId,t.userId]})]);

export const joinCaptchaPending = table('join_captcha_pending', {
  chatId: integer('chat_id'),
  userId: integer('user_id'),
  promptMessageId: integer('prompt_message_id'),
  expectedAnswer: text('expected_answer').notNull(),
  attemptsLeft: integer('attempts_left').notNull().default(3),
  isJoinRequest: integer('is_join_request').default(0),
  createdAt: real('created_at').notNull(),
}, (t) => [primaryKey({columns:[t.chatId,t.userId,t.isJoinRequest]})]);

export const joinCaptchaSettings = table('join_captcha_settings', {
  chatId: integer('chat_id').primaryKey(),
  captchaEnabled: integer('captcha_enabled').notNull().default(0),
  joinReqCaptcha: integer('join_req_captcha').notNull().default(0),
  joinDelay: integer('join_delay').notNull().default(0),
  joinConfirm: text('join_confirm').notNull().default(""),
  joinConfirmDelay: text('join_confirm_delay').notNull().default(""),
  captchaMode: text('captcha_mode').notNull().default("numbers"),
  joinWelcomeHtml: text('join_welcome_html').notNull().default(""),
  joinWelcomePhotoId: text('join_welcome_photo_id').notNull().default(""),
  welcomeDmEnabled: integer('welcome_dm_enabled').notNull().default(0),
  autoApproveWelcomeDm: integer('auto_approve_welcome_dm').notNull().default(0),
  welcomeDmText: text('welcome_dm_text').notNull().default(""),
  maxAttempts: integer('max_attempts').notNull().default(3),
  cooldownMinutes: integer('cooldown_minutes').notNull().default(10),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [uniqueIndex('p1_uq_join_captcha_settings_0').on(t.chatId)]);

export const joinCaptchaStats = table('join_captcha_stats', {
  chatId: integer('chat_id').primaryKey(),
  delivered: integer('delivered').notNull().default(0),
  couldntDm: integer('couldnt_dm').notNull().default(0),
  errors: integer('errors').notNull().default(0),
  approved: integer('approved').notNull().default(0),
  declined: integer('declined').notNull().default(0),
  recentIssues: text('recent_issues').notNull().default("[]"),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [uniqueIndex('p1_uq_join_captcha_stats_0').on(t.chatId)]);

export const libraryGenerationJobs = table('library_generation_jobs', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  subject: text('subject').notNull(),
  chapter: text('chapter').notNull(),
  targetCount: integer('target_count').notNull().default(200),
  acceptedCount: integer('accepted_count').notNull().default(0),
  status: text('status').notNull().default("queued"),
  requestedBy: integer('requested_by'),
  error: text('error'),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  startedAt: text('started_at'),
  completedAt: text('completed_at'),
  questionStyle: text('question_style').notNull().default("normal"),
  autoDaily: integer('auto_daily').notNull().default(0),
}, (t) => [uniqueIndex('idx_library_generation_active').on(t.subject,t.chapter)]);

export const lostAndFound = table('lost_and_found', {
  rootpgno: integer('rootpgno'),
  pgno: integer('pgno'),
  nfield: integer('nfield'),
  id: integer('id'),
  c0: text('c0'),
  c1: text('c1'),
  c2: text('c2'),
  c3: text('c3'),
  c4: text('c4'),
  c5: text('c5'),
  c6: text('c6'),
  c7: text('c7'),
  c8: text('c8'),
  c9: text('c9'),
  c10: text('c10'),
  c11: text('c11'),
  c12: text('c12'),
});

export const memberActivity = table('member_activity', {
  chatId: integer('chat_id'),
  userId: integer('user_id'),
  messageCount: integer('message_count').notNull().default(0),
  firstSeenAt: text('first_seen_at').notNull(),
  lastActiveAt: text('last_active_at').notNull(),
}, (t) => [primaryKey({columns:[t.chatId,t.userId]})]);

export const memberCustomRoles = table('member_custom_roles', {
  chatId: integer('chat_id'),
  userId: integer('user_id'),
  roleName: text('role_name').notNull(),
  assignedBy: integer('assigned_by'),
  assignedAt: text('assigned_at').notNull(),
}, (t) => [primaryKey({columns:[t.chatId,t.userId]})]);

export const neetKnowledge = table('neet_knowledge', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  topic: text('topic').notNull(),
  content: text('content').notNull(),
  sourceYear: integer('source_year'),
  updatedAt: text('updated_at').default(sql`CURRENT_TIMESTAMP`),
});

export const personalMuteOwnerPermissionOverrides = table('personal_mute_owner_permission_overrides', {
  chatId: integer('chat_id'),
  userId: integer('user_id'),
  permissionsJson: text('permissions_json').notNull().default("{}"),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [primaryKey({columns:[t.chatId,t.userId]})]);

export const pointsWalletEvents = table('points_wallet_events', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  chatId: integer('chat_id').notNull(),
  userId: integer('user_id').notNull(),
  sourceType: text('source_type').notNull(),
  sourceId: text('source_id').notNull(),
  requestedDelta: integer('requested_delta').notNull(),
  appliedDelta: integer('applied_delta').notNull().default(0),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [uniqueIndex('p1_points_wallet_events_0').on(t.chatId,t.userId,t.sourceType,t.sourceId)]);

export const pollOptionMedia = table('poll_option_media', {
  quizId: integer('quiz_id'),
  questionId: integer('question_id'),
  optionIndex: integer('option_index'),
  fileId: text('file_id').notNull(),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [primaryKey({columns:[t.quizId,t.questionId,t.optionIndex]})]);

export const pollOptionPhotoSettings = table('poll_option_photo_settings', {
  scope: text('scope'),
  optionNumber: integer('option_number'),
  fileId: text('file_id').notNull(),
  updatedBy: integer('updated_by'),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [primaryKey({columns:[t.scope,t.optionNumber]})]);

export const protectCombinedSpending = table('protect_combined_spending', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  chatId: integer('chat_id').notNull(),
  userId: integer('user_id').notNull(),
  sourceId: text('source_id').notNull(),
  amount: integer('amount').notNull(),
  createdAt: integer('created_at').notNull(),
}, (t) => [uniqueIndex('p1_protect_combined_spending_0').on(t.chatId,t.userId,t.sourceId)]);

export const qbAuditProgress = table('qb_audit_progress', {
  questionId: integer('question_id').primaryKey(),
  status: text('status').notNull(),
  oldAns: text('old_ans'),
  newAns: text('new_ans'),
  note: text('note'),
  auditedAt: text('audited_at').notNull(),
});

export const quarantineQuestionBank = table('quarantine_question_bank', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  origQuestionId: integer('orig_question_id').default(0),
  subject: text('subject').notNull(),
  chapter: text('chapter').default(""),
  questionText: text('question_text').notNull(),
  optionsJson: text('options_json').notNull(),
  correctOption: text('correct_option').notNull(),
  explanation: text('explanation').default(""),
  rawRowJson: text('raw_row_json').default("{}"),
  failureReason: text('failure_reason').default(""),
  verifierNotes: text('verifier_notes').default(""),
  editedQuestionText: text('edited_question_text').default(""),
  editedOptionsJson: text('edited_options_json').default(""),
  editedCorrectOption: text('edited_correct_option').default(""),
  editedExplanation: text('edited_explanation').default(""),
  status: text('status').default("quarantined"),
  healAttempts: integer('heal_attempts').default(0),
  promotedQuestionId: integer('promoted_question_id').default(0),
  createdAt: text('created_at').notNull(),
  updatedAt: text('updated_at').notNull(),
}, (t) => [index('idx_v27_quar_status').on(t.status,t.subject)]);

export const questionResponses = table('question_responses', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  attemptId: integer('attempt_id').notNull(),
  questionId: integer('question_id').notNull(),
  selectedOption: text('selected_option'),
  isCorrect: integer('is_correct').notNull().default(0),
  answeredAt: text('answered_at'),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [index('ix_question_responses_question_id').on(t.questionId), index('ix_question_responses_attempt_id').on(t.attemptId), uniqueIndex('p1_question_responses_0').on(t.attemptId,t.questionId)]);

export const questions = table('questions', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  quizId: integer('quiz_id').notNull(),
  questionText: text('question_text').notNull(),
  optionA: text('option_a').notNull(),
  optionB: text('option_b').notNull(),
  optionC: text('option_c').notNull(),
  optionD: text('option_d').notNull(),
  correctOption: text('correct_option').notNull(),
  explanation: text('explanation'),
  chapter: text('chapter'),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  imageFileId: text('image_file_id'),
  questionType: text('question_type').notNull().default("normal"),
}, (t) => [index('ix_questions_quiz_id').on(t.quizId)]);

export const quizAttempts = table('quiz_attempts', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  quizRunId: integer('quiz_run_id').notNull(),
  userId: integer('user_id').notNull(),
  score: integer('score').notNull().default(0),
  totalQuestions: integer('total_questions').notNull().default(0),
  correctAnswers: integer('correct_answers').notNull().default(0),
  startedAt: text('started_at'),
  submittedAt: text('submitted_at'),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [index('ix_quiz_attempts_user_id').on(t.userId), index('ix_quiz_attempts_quiz_run_id').on(t.quizRunId), uniqueIndex('p1_quiz_attempts_0').on(t.quizRunId,t.userId)]);

export const quizManagerAccess = table('quiz_manager_access', {
  userId: integer('user_id').notNull(),
  groupId: integer('group_id').notNull(),
  enabled: integer('enabled').notNull().default(1),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [primaryKey({columns:[t.userId,t.groupId]})]);

export const quizQuestionReviews = table('quiz_question_reviews', {
  quizRunId: integer('quiz_run_id'),
  questionId: integer('question_id'),
  verdict: text('verdict').notNull(),
  confidence: real('confidence').notNull().default(0.0),
  reason: text('reason'),
  reviewJson: text('review_json'),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [primaryKey({columns:[t.quizRunId,t.questionId]})]);

export const quizRunExecutionState = table('quiz_run_execution_state', {
  quizRunId: integer('quiz_run_id').primaryKey(),
  questionIndex: integer('question_index').notNull().default(0),
  phase: text('phase').notNull().default("starting"),
  pollId: text('poll_id'),
  questionId: integer('question_id'),
  deadlineAt: text('deadline_at'),
  originalPermissionsJson: text('original_permissions_json'),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
});

export const quizRuns = table('quiz_runs', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  quizId: integer('quiz_id').notNull(),
  status: text('status').notNull().default("scheduled"),
  scheduledAt: text('scheduled_at'),
  startedAt: text('started_at'),
  endedAt: text('ended_at'),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  secondsPerQuestion: integer('seconds_per_question').notNull().default(60),
  alertMessageId: integer('alert_message_id'),
  liveLeaderboardMessageId: integer('live_leaderboard_message_id'),
  finalLeaderboardMessageId: integer('final_leaderboard_message_id'),
  subject: text('subject'),
  alertLastSentAt: text('alert_last_sent_at'),
  targetChatId: integer('target_chat_id'),
  targetThreadId: integer('target_thread_id'),
  resultPdfStatus: text('result_pdf_status'),
  resultPdfMessageId: integer('result_pdf_message_id'),
}, (t) => [index('ix_quiz_runs_quiz_id').on(t.quizId)]);

export const quizzes = table('quizzes', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  title: text('title').notNull(),
  description: text('description'),
  status: text('status').notNull().default("draft"),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  targetChatId: integer('target_chat_id'),
  targetThreadId: integer('target_thread_id'),
  createdBy: integer('created_by').notNull().default(8949872235),
  subject: text('subject'),
}, (t) => [index('ix_quizzes_target_chat_id').on(t.targetChatId)]);

export const secretClicks = table('secret_clicks', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  token: text('token').notNull(),
  userId: integer('user_id').notNull(),
  userName: text('user_name').notNull(),
  clickedAt: text('clicked_at').notNull().default(sql`CURRENT_TIMESTAMP`),
});

export const secretMessages = table('secret_messages', {
  token: text('token').primaryKey(),
  targetUserId: integer('target_user_id').notNull(),
  targetName: text('target_name').notNull(),
  secretText: text('secret_text').notNull(),
  groupId: integer('group_id').notNull(),
  createdBy: integer('created_by').notNull(),
  createdAt: text('created_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  ownerMessageId: integer('owner_message_id'),
  totalClicks: integer('total_clicks').notNull().default(0),
});

export const stealProtectChallenges = table('steal_protect_challenges', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  chatId: integer('chat_id').notNull(),
  challengerId: integer('challenger_id').notNull(),
  targetId: integer('target_id').notNull(),
  questionId: integer('question_id').notNull(),
  correctOption: text('correct_option').notNull(),
  explanation: text('explanation'),
  challengerAnswer: text('challenger_answer'),
  targetAnswer: text('target_answer'),
  status: text('status').notNull().default("open"),
  createdAt: integer('created_at').notNull(),
  expiresAt: integer('expires_at').notNull(),
  resolvedAt: integer('resolved_at'),
});

export const stealProtectState = table('steal_protect_state', {
  chatId: integer('chat_id'),
  userId: integer('user_id'),
  protectedUntil: integer('protected_until').notNull().default(0),
}, (t) => [primaryKey({columns:[t.chatId,t.userId]})]);

export const stealProtectTransactions = table('steal_protect_transactions', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  chatId: integer('chat_id').notNull(),
  actorId: integer('actor_id').notNull(),
  targetId: integer('target_id').notNull(),
  challengeId: integer('challenge_id'),
  action: text('action').notNull(),
  amount: integer('amount').notNull(),
  createdAt: integer('created_at').notNull(),
});

export const stickerDeleteSettings = table('sticker_delete_settings', {
  chatId: integer('chat_id'),
  threadId: integer('thread_id').default(0),
  enabled: integer('enabled').notNull().default(0),
  adminsExempt: integer('admins_exempt').notNull().default(1),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
  emojiEnabled: integer('emoji_enabled').notNull().default(0),
}, (t) => [primaryKey({columns:[t.chatId,t.threadId]})]);

export const stickerDeleteTopics = table('sticker_delete_topics', {
  chatId: integer('chat_id'),
  threadId: integer('thread_id'),
  title: text('title').notNull(),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [primaryKey({columns:[t.chatId,t.threadId]})]);

export const stickerSilenceSettings = table('sticker_silence_settings', {
  chatId: integer('chat_id').primaryKey(),
  enabled: integer('enabled').notNull().default(0),
  adminsExempt: integer('admins_exempt').notNull().default(1),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [uniqueIndex('p1_uq_sticker_silence_settings_0').on(t.chatId)]);

export const stickerSilenceUsers = table('sticker_silence_users', {
  chatId: integer('chat_id'),
  userId: integer('user_id'),
  mutedBy: integer('muted_by').notNull().default(0),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [primaryKey({columns:[t.chatId,t.userId]})]);

export const topicAutoDeleteOptions = table('topic_auto_delete_options', {
  chatId: integer('chat_id').primaryKey(),
  thresholdCount: integer('threshold_count').notNull().default(500),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
});

export const topicAutoDeleteRecoveryTopics = table('topic_auto_delete_recovery_topics', {
  chatId: integer('chat_id'),
  threadId: integer('thread_id'),
  enabledAfterMessageId: integer('enabled_after_message_id').notNull().default(0),
  lastScannedMessageId: integer('last_scanned_message_id').notNull().default(0),
  updatedAt: text('updated_at').notNull().default(sql`CURRENT_TIMESTAMP`),
}, (t) => [primaryKey({columns:[t.chatId,t.threadId]})]);

export const totalSilenceWarnings = table('total_silence_warnings', {
  chatId: integer('chat_id'),
  userId: integer('user_id'),
  warningCount: integer('warning_count').notNull().default(0),
}, (t) => [primaryKey({columns:[t.chatId,t.userId]})]);

export const trackerActivePollSessions = table('tracker_active_poll_sessions', {
  userId: integer('user_id').primaryKey(),
  pollId: text('poll_id'),
  pollMessageId: integer('poll_message_id'),
  sessionJson: text('session_json').notNull(),
  updatedAt: text('updated_at').notNull(),
});

export const trackerBacklog = table('tracker_backlog', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  userId: integer('user_id').notNull(),
  subject: text('subject').notNull().default(""),
  topic: text('topic').notNull().default(""),
  priority: text('priority').notNull().default("Normal"),
  done: integer('done').notNull().default(0),
  createdAt: text('created_at').notNull().default(""),
});

export const trackerChapters = table('tracker_chapters', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  userId: integer('user_id').notNull(),
  subject: text('subject').notNull(),
  chapter: text('chapter').notNull(),
  status: text('status').notNull().default("not_started"),
  targetDate: text('target_date').notNull().default(""),
  createdAt: text('created_at').notNull(),
}, (t) => [uniqueIndex('p1_tracker_chapters_0').on(t.userId,t.subject,t.chapter)]);

export const trackerDeliveryLog = table('tracker_delivery_log', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  targetType: text('target_type').notNull(),
  targetId: integer('target_id').notNull(),
  scheduledFor: text('scheduled_for').notNull(),
  sentAt: text('sent_at').notNull(),
  status: text('status').notNull(),
  error: text('error').notNull().default(""),
});

export const trackerGroups = table('tracker_groups', {
  chatId: integer('chat_id').primaryKey(),
  title: text('title').notNull().default(""),
  enabled: integer('enabled').notNull().default(0),
  lastSent: text('last_sent').notNull().default(""),
  groupTime: text('group_time').notNull().default("19:00"),
  dmTime: text('dm_time').notNull().default("20:00"),
  messageHtml: text('message_html').notNull().default(""),
  buttonText: text('button_text').notNull().default("\ud83c\udfaf TRACK YOUR PREPARATION"),
});

export const trackerLegacyImports = table('tracker_legacy_imports', {
  sourceTable: text('source_table'),
  sourceId: text('source_id'),
  importedAt: text('imported_at').notNull(),
}, (t) => [primaryKey({columns:[t.sourceTable,t.sourceId]})]);

export const trackerLogs = table('tracker_logs', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  userId: integer('user_id').notNull(),
  subject: text('subject').notNull(),
  minutes: integer('minutes').notNull(),
  logDate: text('log_date').notNull(),
  kind: text('kind').notNull().default("study"),
  units: integer('units').notNull().default(1),
  createdAt: text('created_at').notNull(),
});

export const trackerMeta = table('tracker_meta', {
  key: text('key').primaryKey(),
  value: text('value').notNull(),
});

export const trackerOnboarding = table('tracker_onboarding', {
  userId: integer('user_id').primaryKey(),
  step: text('step').notNull().default("welcome"),
  completed: integer('completed').notNull().default(0),
  updatedAt: text('updated_at').notNull(),
});

export const trackerQuizAnswers = table('tracker_quiz_answers', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  sessionId: integer('session_id').notNull(),
  questionId: integer('question_id').notNull(),
  subject: text('subject').notNull().default(""),
  chapter: text('chapter').notNull().default(""),
  selectedOption: text('selected_option'),
  correctOption: text('correct_option'),
  secondsTaken: integer('seconds_taken').notNull().default(0),
  markedReview: integer('marked_review').notNull().default(0),
});

export const trackerQuizSessions = table('tracker_quiz_sessions', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  userId: integer('user_id').notNull(),
  createdAt: text('created_at').notNull(),
  questionCount: integer('question_count').notNull().default(0),
  correct: integer('correct').notNull().default(0),
  wrong: integer('wrong').notNull().default(0),
  skipped: integer('skipped').notNull().default(0),
  score: integer('score').notNull().default(0),
  accuracy: real('accuracy').notNull().default(0.0),
  durationSeconds: integer('duration_seconds').notNull().default(0),
});

export const trackerSettings = table('tracker_settings', {
  userId: integer('user_id').primaryKey(),
  reminders: integer('reminders').notNull().default(0),
  dailyTarget: integer('daily_target').notNull().default(360),
  playback: real('playback').notNull().default(1.5),
  notesMinutes: integer('notes_minutes').notNull().default(0),
  revisionMinutes: integer('revision_minutes').notNull().default(30),
  lastDmSent: text('last_dm_sent').notNull().default(""),
  batchName: text('batch_name').notNull().default("Yakeen 2.0 2027"),
  startDate: text('start_date').notNull().default(""),
  targetDate: text('target_date').notNull().default(""),
  weeklyTarget: integer('weekly_target').notNull().default(0),
});

export const trackerSubjects = table('tracker_subjects', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  userId: integer('user_id').notNull(),
  name: text('name').notNull(),
  teacher: text('teacher').notNull().default(""),
}, (t) => [uniqueIndex('p1_tracker_subjects_0').on(t.userId,t.name)]);

export const trackerTests = table('tracker_tests', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  userId: integer('user_id').notNull(),
  testDate: text('test_date').notNull().default(""),
  title: text('title').notNull().default(""),
  syllabus: text('syllabus').notNull().default(""),
  done: integer('done').notNull().default(0),
  createdAt: text('created_at').notNull().default(""),
});

export const trackerTimetable = table('tracker_timetable', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  userId: integer('user_id').notNull(),
  weekday: integer('weekday').notNull(),
  startTime: text('start_time').notNull(),
  endTime: text('end_time').notNull(),
  subject: text('subject').notNull(),
  activity: text('activity').notNull().default("Study"),
});

export const trackerUsers = table('tracker_users', {
  userId: integer('user_id').primaryKey(),
  name: text('name').notNull().default(""),
  username: text('username').notNull().default(""),
  createdAt: text('created_at').notNull(),
  lastSeen: text('last_seen').notNull(),
  groupId: integer('group_id').notNull().default(0),
});

export const v27GuardConfig = table('v27_guard_config', {
  cfgKey: text('cfg_key').primaryKey(),
  cfgValue: text('cfg_value').notNull(),
  updatedAt: text('updated_at').notNull(),
});

export const v27GuardVerified = table('v27_guard_verified', {
  questionId: integer('question_id').primaryKey(),
  subject: text('subject').default(""),
  chapter: text('chapter').default(""),
  verifierModel: text('verifier_model').default(""),
  verifiedAt: text('verified_at').notNull(),
});

// app/services/settings_rbac_pro.py:175–186 (separate Python lock database).
export const settingsToggleLocks = table('settings_toggle_locks', {
  chatId: integer('chat_id').notNull(),
  settingKey: text('setting_key').notNull(),
  settingLabel: text('setting_label').notNull().default(''),
  lockedById: integer('locked_by_id').notNull(),
  lockedByRole: text('locked_by_role').notNull(),
  lockedByName: text('locked_by_name').notNull().default(''),
  lockedAt: text('locked_at').notNull(),
}, t => [primaryKey({ columns: [t.chatId, t.settingKey] })]);

// Durable equivalents of start.py's atomic, per-user JSON registries.
export const scholarsDmRecipients = table('scholars_dm_recipients', {
  id: integer('id').primaryKey(), username: text('username'), firstName: text('first_name'), lastName: text('last_name'),
  firstStartedAt: text('first_started_at').notNull(), lastStartedAt: text('last_started_at').notNull(),
});
export const yptRegistrations = table('ypt_registrations', {
  id: integer('id').primaryKey(), username: text('username'), firstName: text('first_name'), lastName: text('last_name'),
  fullName: text('full_name').notNull(), registeredAt: text('registered_at').notNull(),
});
export const proLaunches = table('pro_launches', {
  id: integer('id').primaryKey({ autoIncrement: true }), kind: text('kind').notNull(), title: text('title').notNull(),
  targetChatId: integer('target_chat_id').notNull(), targetTitle: text('target_title'),
  totalItems: integer('total_items').notNull().default(1), sentItems: integer('sent_items').notNull().default(0),
  createdBy: integer('created_by').notNull(), ts: real('ts').notNull(),
}, t => [index('idx_pro_launches_ts').on(t.ts)]);

// Durable adapter for menu_pro_studio.py's _LIVE_SESSIONS/_BATCH_STOP RAM state.
export const menuStudioSessions = table('menu_studio_sessions', {
  id: text('id').primaryKey(), data: text('data').notNull(),
});
export const menuStudioScores = table('menu_studio_scores', {
  sessionId: text('session_id').notNull(), userId: integer('user_id').notNull(), name: text('name').notNull(),
  correct: integer('correct').notNull().default(0), answered: integer('answered').notNull().default(0),
}, t => [primaryKey({ columns: [t.sessionId,t.userId] })]);
export const menuStudioDrafts = table('menu_studio_drafts', {
  key: text('key').primaryKey(), data: text('data').notNull(),
});

// Managed equivalent of app/data/group_ai_settings.json, one atomic row per group.
export const groupAiModes = table('group_ai_modes', {
  groupId: integer('group_id').primaryKey(), data: text('data').notNull(),
});

// app/services/native_modes_store.py isolated settings table.
export const nativeModeSettings = table('native_mode_settings', {
  key: text('key').primaryKey(), value: text('value').notNull(), updatedAt: text('updated_at').notNull(),
});
export const dmPrivateThreads = table('dm_private_threads', {
  userId: integer('user_id').notNull(),
  threadId: integer('thread_id').notNull(),
  threadKey: text('thread_key').notNull().default('general'),
  title: text('title').notNull().default(''),
  msgCount: integer('msg_count').notNull().default(0),
  updatedAt: text('updated_at').notNull(),
}, (t) => [primaryKey({ columns: [t.userId, t.threadId] })]);
export const secretaryConnections = table('secretary_connections', {
  bcId: text('bc_id').primaryKey(), userId: integer('user_id').notNull().default(0), userName: text('user_name').notNull().default(''),
  canReply: integer('can_reply').notNull().default(0), isEnabled: integer('is_enabled').notNull().default(1), updatedAt: text('updated_at').notNull(),
});
export const secretaryDeletedLogs = table('secretary_deleted_logs', {
  id: integer('id').primaryKey({autoIncrement:true}),bcId:text('bc_id').notNull().default(''),chatId:integer('chat_id').notNull().default(0),messageId:integer('message_id').notNull().default(0),senderName:text('sender_name').notNull().default(''),deletedText:text('deleted_text').notNull().default(''),createdAt:text('created_at').notNull(),
});
export const bot2botWhitelist = table('bot2bot_whitelist', {
  botIdentifier:text('bot_identifier').primaryKey(),label:text('label').notNull().default(''),addedAt:text('added_at').notNull(),
});
export const secretaryBusinessCache = table('secretary_business_cache', {
  chatId:integer('chat_id').notNull(),messageId:integer('message_id').notNull(),text:text('text').notNull(),
},t=>[primaryKey({columns:[t.chatId,t.messageId]})]);
export const nativeControlCounters = table('native_control_counters', {
  key:text('key').primaryKey(),value:integer('value').notNull().default(0),
});
export const settingsMessageCustomizers = table('settings_message_customizers', {
  chatId:integer('chat_id').notNull(),kind:text('kind').notNull(),data:text('data').notNull(),
},t=>[primaryKey({columns:[t.chatId,t.kind]})]);

export const managedBots = table('managed_bots', {
 botId: integer('bot_id').primaryKey(), botUsername: text('bot_username').notNull().default(''), botName: text('bot_name').notNull().default(''),
 ownerUserId: integer('owner_user_id').notNull().default(0), botToken: text('bot_token').notNull().default(''), status: text('status').notNull().default('active'),
 createdAt: text('created_at').notNull(), updatedAt: text('updated_at').notNull(),
});

export const groupUiCustomizations = table('group_ui_customizations', {
  itemKey: text('item_key').primaryKey(),
  overrides: text('overrides').notNull().default('{}'),
  observed: text('observed').notNull().default('{}'),
  observedCount: integer('observed_count').notNull().default(0),
});

export const whisperChannelLinks = table('wh_channel_links', {
  channelId: integer('channel_id').notNull(),
  userId: integer('user_id').notNull(),
  channelUsername: text('channel_username').default(''),
  channelTitle: text('channel_title').default(''),
  role: text('role').notNull().default('creator'),
  verifiedVia: text('verified_via').notNull().default('telegram_api'),
  linkedAt: real('linked_at').notNull(),
}, (t) => [
  primaryKey({ columns: [t.channelId, t.userId] }),
  index('idx_whcl_user').on(t.userId),
  index('idx_whcl_uname').on(t.channelUsername),
]);

export const phase4FloodEvents = table('phase4_flood_events', {
  chatId: integer('chat_id').notNull(),
  userId: integer('user_id').notNull(),
  messageId: integer('message_id').notNull(),
  receivedAt: real('received_at').notNull(),
  signature: text('signature').notNull(),
  album: text('album').notNull(),
}, (t) => [primaryKey({ columns: [t.chatId, t.userId, t.messageId] }), index('phase4_flood_events_received').on(t.receivedAt)]);

export const phase4FloodState = table('phase4_flood_state', {
  chatId: integer('chat_id').notNull(),
  userId: integer('user_id').notNull(),
  lockedUntil: real('locked_until').notNull().default(0),
  alertUntil: real('alert_until').notNull().default(0),
}, (t) => [primaryKey({ columns: [t.chatId, t.userId] })]);

export const phase4LinkRules = table('phase4_link_rules', {
  chatId: integer('chat_id').notNull(),
  scope: text('scope').notNull(),
  category: text('category').notNull(),
  allowed: integer('allowed').notNull(),
}, (t) => [primaryKey({ columns: [t.chatId, t.scope, t.category] })]);

export const phase4BioState = table('phase4_bio_state', {
  chatId: integer('chat_id').notNull(),
  userId: integer('user_id').notNull(),
  muted: integer('muted').notNull().default(0),
  alertUntil: integer('alert_until').notNull().default(0),
  dismissUntil: integer('dismiss_until').notNull().default(0),
}, (t) => [primaryKey({ columns: [t.chatId, t.userId] })]);

export const phase4BioAlerts = table('phase4_bio_alerts', {
  chatId: integer('chat_id').notNull(),
  userId: integer('user_id').notNull(),
  alertChatId: integer('alert_chat_id').notNull(),
  messageId: integer('message_id').notNull(),
  threadId: integer('thread_id'),
  hasThreadInfo: integer('has_thread_info').notNull().default(1),
}, (t) => [primaryKey({ columns: [t.alertChatId, t.messageId] }), index('phase4_bio_alerts_member').on(t.chatId, t.userId)]);

export const phase4SmartMutes = table('phase4_smart_mutes', {
  chatId: integer('chat_id').notNull(),
  userId: integer('user_id').notNull(),
  expiresAt: integer('expires_at').notNull(),
}, (t) => [primaryKey({ columns: [t.chatId, t.userId] })]);

export const miniappStarInvoices = table('miniapp_star_invoices', {
  payload: text('payload').primaryKey(),
  userId: integer('user_id').notNull(),
  stars: integer('stars').notNull(),
  createdAt: integer('created_at').notNull(),
  checkoutQueryId: text('checkout_query_id'),
  paidAt: integer('paid_at'),
});
