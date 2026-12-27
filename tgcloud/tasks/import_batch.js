import { questionHash } from '../lib/question_hash.js';
import { isPowerEnabled } from '../lib/power.js';
import { db, kv } from 'sdk';
import {
  questionBank,
  users,
  groups,
  advancedGroupSettings,
  bioLinkSettings,
  totalSilenceSettings,
  nightModeTopics,
  quietModeSettings,
  memberStickerSettings,
  memberStickerUsers,
  allDayQuizConfigs,
  promoCampaigns,
  dmContacts,
  miniappUsers,
  mockTests,
  appSettings,
  bannedWords,
  approvedMembers,
} from '../schema.js';
import { setEnvMap } from '../lib/config.js';

export default async function (input) {
  if (!await isPowerEnabled()) return;
  const kind = String(input?.kind || '');
  const rows = Array.isArray(input?.rows) ? input.rows : [];

  if (kind === 'kv_bulk' && Array.isArray(input?.entries)) {
    let saved = 0;
    for (const ent of input.entries) {
      if (!ent || !ent.k) continue;
      await kv.set(String(ent.k), ent.v).catch(() => {});
      saved += 1;
    }
    return { ok: true, kind, count: saved };
  }

  if (kind === 'env' && input?.env && typeof input.env === 'object') {
    await setEnvMap(input.env);
    return { ok: true, kind: 'env', keys: Object.keys(input.env).length };
  }

  let n = 0;
  if (kind === 'question_bank') {
    for (const r of rows) {
      await db.insert(questionBank).values({...r,questionHash:r.questionHash || questionHash(r.questionText,[r.optionA,r.optionB,r.optionC,r.optionD],r.correctOption)}).onConflictDoUpdate({
        target: questionBank.id,
        set: {
          subject: r.subject, chapter: r.chapter, topic: r.topic, questionText: r.questionText,
          optionA: r.optionA, optionB: r.optionB, optionC: r.optionC, optionD: r.optionD,
          correctOption: r.correctOption, questionHash: r.questionHash || questionHash(r.questionText,[r.optionA,r.optionB,r.optionC,r.optionD],r.correctOption), explanation: r.explanation, imageFileId: r.imageFileId,
          difficulty: r.difficulty, examType: r.examType,
        },
      });
      n += 1;
    }
  } else if (kind === 'users') {
    for (const r of rows) {
      await db.insert(users).values(r).onConflictDoUpdate({ target: users.id, set: { username: r.username, firstName: r.firstName, lastName: r.lastName } });
      n += 1;
    }
  } else if (kind === 'groups') {
    for (const r of rows) {
      await db.insert(groups).values(r).onConflictDoUpdate({ target: groups.id, set: { title: r.title, isBotAdmin: r.isBotAdmin } });
      n += 1;
    }
  } else if (kind === 'advanced_group_settings') {
    for (const r of rows) {
      await db.insert(advancedGroupSettings).values(r).onConflictDoUpdate({ target: [advancedGroupSettings.chatId, advancedGroupSettings.settingKey], set: { settingValue: r.settingValue, updatedAt: r.updatedAt } });
      n += 1;
    }
  } else if (kind === 'bio_link_group_settings') {
    for (const r of rows) {
      await db.insert(bioLinkSettings).values(r).onConflictDoUpdate({ target: bioLinkSettings.chatId, set: { enabled: r.enabled } });
      n += 1;
    }
  } else if (kind === 'total_silence_settings') {
    for (const r of rows) {
      await db.insert(totalSilenceSettings).values(r).onConflictDoUpdate({ target: totalSilenceSettings.chatId, set: { enabled: r.enabled } });
      n += 1;
    }
  } else if (kind === 'night_mode_topics') {
    for (const r of rows) {
      await db.insert(nightModeTopics).values(r).onConflictDoUpdate({ target: [nightModeTopics.chatId, nightModeTopics.threadId], set: { enabled: r.enabled, dayEnabled: r.dayEnabled, nightStartMinute: r.nightStartMinute, nightEndMinute: r.nightEndMinute } });
      n += 1;
    }
  } else if (kind === 'group_quiet_mode_settings') {
    for (const r of rows) {
      await db.insert(quietModeSettings).values(r).onConflictDoUpdate({ target: quietModeSettings.chatId, set: { dayEnabled: r.dayEnabled, nightEnabled: r.nightEnabled } });
      n += 1;
    }
  } else if (kind === 'member_sticker_settings') {
    for (const r of rows) {
      await db.insert(memberStickerSettings).values(r).onConflictDoUpdate({ target: memberStickerSettings.chatId, set: { enabled: r.enabled } });
      n += 1;
    }
  } else if (kind === 'member_sticker_users') {
    for (const r of rows) {
      await db.insert(memberStickerUsers).values(r).onConflictDoUpdate({ target: [memberStickerUsers.chatId, memberStickerUsers.userId], set: { displayName: r.displayName, username: r.username } });
      n += 1;
    }
  } else if (kind === 'all_day_quiz_configs') {
    for (const r of rows) {
      await db.insert(allDayQuizConfigs).values({...r,chapterPairsJson:r.chapterPairsJson || "[]"}).onConflictDoUpdate({ target: allDayQuizConfigs.id, set: { active: r.active, nextIndex: r.nextIndex, subjectsJson: r.subjectsJson, questionIdsJson: r.questionIdsJson } });
      n += 1;
    }
  } else if (kind === 'promo_campaigns') {
    for (const r of rows) {
      await db.insert(promoCampaigns).values(r).onConflictDoUpdate({ target: promoCampaigns.id, set: { dataJson: r.dataJson, enabled: r.enabled } });
      n += 1;
    }
  } else if (kind === 'dm_contacts') {
    for (const r of rows) {
      await db.insert(dmContacts).values(r).onConflictDoUpdate({ target: dmContacts.userId, set: { firstName: r.firstName, username: r.username, active: r.active } });
      n += 1;
    }
  } else if (kind === 'miniapp_users') {
    for (const r of rows) {
      await db.insert(miniappUsers).values(r).onConflictDoUpdate({ target: miniappUsers.userId, set: { appPoints: r.appPoints, hasPass: r.hasPass, theme: r.theme, streakDays: r.streakDays } });
      n += 1;
    }
  } else if (kind === 'mock_tests') {
    for (const r of rows) {
      await db.insert(mockTests).values(r).onConflictDoUpdate({ target: mockTests.id, set: { title: r.title, isLive: r.isLive } });
      n += 1;
    }
  } else if (kind === 'app_settings') {
    for (const r of rows) {
      await db.insert(appSettings).values(r).onConflictDoUpdate({ target: appSettings.key, set: { value: r.value } });
      n += 1;
    }
  } else if (kind === 'approved_group_members') {
    for (const r of rows) {
      await db.insert(approvedMembers).values(r).onConflictDoUpdate({ target: [approvedMembers.chatId, approvedMembers.userId], set: { addedAt: r.addedAt } });
      n += 1;
    }
  } else if (kind === 'banned_words') {
    for (const r of rows) {
      await db.insert(bannedWords).values(r).onConflictDoUpdate({ target: [bannedWords.chatId, bannedWords.word], set: { word: r.word } });
      n += 1;
    }
  }

  return { ok: true, kind, imported: n };
}
