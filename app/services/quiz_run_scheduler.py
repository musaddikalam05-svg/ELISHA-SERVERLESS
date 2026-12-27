import os
import asyncio
import json
from telegram import ChatPermissions
from telegram.error import Forbidden, NetworkError, TimedOut
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.db.session import SessionLocal
from app.repositories.quiz_run_repository import QuizRunRepository
from app.models.quiz import Quiz
from app.models.question import Question
from app.models.group import Group
from app.models.night_mode_topic import NightModeTopic
from app.models.group_personal_mute import GroupPersonalMute
from app.models.group_topic_mute import GroupTopicMute
from app.services.bot_message_tracker import track_bot_message
from app.handlers.quiz import send_scheduled_quiz_alert
from app.services.quiz_run_poll_launcher import (
    QuizRunPollLauncher,
    get_active_quiz_task,
)


def _thread_kwargs(thread_id: int | None) -> dict:
    # Telegram's General topic is not addressed with message_thread_id=1.
    if thread_id in (None, 1):
        return {}
    return {"message_thread_id": thread_id}


class QuizRunScheduler:
    def __init__(self, application):
        self.application = application
        self.task = None
        self.running = False

    async def start(self):
        if self.running:
            return

        self.running = True
        if self.task is not None and not self.task.done():
            print("⚠️ QuizRunScheduler already running; duplicate start skipped.")
            return
        self.task = asyncio.create_task(self._loop())

        print("⏰ QuizRunScheduler started.")

    async def stop(self):
        self.running = False

        if self.task is not None:
            self.task.cancel()

            try:
                await self.task
            except asyncio.CancelledError:
                pass

            self.task = None

        print("⏰ QuizRunScheduler stopped.")

    async def _loop(self):
        while self.running:
            try:
                await self._check_night_mode()
                await self._check_day_mode()
                await self._check_scheduled_quiz_alerts()
                await self._check_autoquiz_daily()
                await self._check_scheduled_runs()
                await self._check_expired_group_mutes()
                await self._check_expired_topic_mutes()
                await self._check_expired_personal_mutes()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                print(f"🙂‍↔️ Quiz scheduler error: {exc}")

            await asyncio.sleep(30)

    async def _check_expired_group_mutes(self):
        """Automatically disable timed group auto-delete when expiry is reached."""

        # mute_until is stored as UTC-naive datetime in the database.
        now_utc = datetime.now(ZoneInfo("UTC")).replace(tzinfo=None)

        async with SessionLocal() as session:
            result = await session.execute(
                __import__("sqlalchemy").select(Group).where(
                    Group.mute_enabled == True,
                    Group.mute_until.is_not(None),
                    Group.mute_until <= now_utc,
                )
            )

            groups = list(result.scalars().all())

            for group in groups:
                group.mute_enabled = False
                group.mute_until = None
                await session.commit()

                try:
                    await self.application.bot.send_message(
                        chat_id=group.id,
                        text=(
                            "୨୧ ⊹ ࣪ ˖\n\n"
                            "🌸✨ 𝗪𝗲'𝗿𝗲 𝗯𝗮𝗰𝗸 𝗼𝗻𝗹𝗶𝗻𝗲, 𝗹𝗼𝘃𝗲𝗹𝗶𝗲𝘀! ✨🌸\n\n"
                            "the little silent break is over~ 💌\n\n"
                            "💬 come on in, the group is open for chatting again!\n\n"
                            "thank you for keeping things peaceful while we were away. 🧸🌷\n\n"
                            "୨୧ ⊹ ࣪ ˖"
                        ),
                    )
                    print(
                        f"🔊 Group mute expired: "
                        f"{group.id} ({group.title})"
                    )
                except Exception as exc:
                    print(
                        f"⚠️ Group {group.id} unmuted, "
                        f"but notification failed: {exc}"
                    )

    async def _check_expired_topic_mutes(self):
        """Automatically restore saved forum topics after scheduled mute expiry."""

        # mute_until is stored as UTC-naive datetime in the database.
        now_utc = datetime.now(ZoneInfo("UTC")).replace(tzinfo=None)

        async with SessionLocal() as session:
            result = await session.execute(
                __import__("sqlalchemy").select(GroupTopicMute).where(
                    GroupTopicMute.mute_until.is_not(None),
                    GroupTopicMute.mute_until <= now_utc,
                )
            )

            expired_topics = list(result.scalars().all())

            if not expired_topics:
                return

            chat_ids = set()

            from app.models.emergency_mute_setting import EmergencyMuteSetting
            from app.handlers.group_access import refresh_topic_mute_cache

            for topic_mute in expired_topics:
                chat_ids.add(topic_mute.chat_id)
                topic_mute.mute_until = None

            if chat_ids:
                em_res = await session.execute(
                    __import__("sqlalchemy").select(EmergencyMuteSetting).where(
                        EmergencyMuteSetting.chat_id.in_(list(chat_ids)),
                    )
                )
                for em_row in em_res.scalars().all():
                    em_row.enabled = False
                    em_row.updated_at = now_utc

            await session.commit()

        await refresh_topic_mute_cache()

        for chat_id in chat_ids:
            try:
                await self.application.bot.send_message(
                    chat_id=chat_id,
                    text=(
                        "☆ ✦ ⋆⁺₊\n\n"
                        "🔊🌸 𝚈𝙰𝚈~ 𝚃𝙷𝙴 𝙶𝚁𝙾𝚄𝙿 𝙸𝚂 𝙾𝙿𝙴𝙽 𝙰𝙶𝙰𝙸𝙽! 🌸🔊\n\n"
                        "💌 𝚃𝙷𝙴 𝚀𝚄𝙸𝙴𝚃 𝙿𝙰𝚄𝚂𝙴 𝙸𝚂 𝙾𝚅𝙴𝚁~\n"
                        "𝙲𝙷𝙰𝚃𝚃𝙸𝙽𝙶 𝙸𝚂 𝙱𝙰𝙲𝙺 𝙰𝙶𝙰𝙸𝙽, 𝙴𝚅𝙴𝚁𝚈𝙾𝙽𝙴!\n\n"
                        "✨ 𝚃𝙷𝙰𝙽𝙺 𝚈𝙾𝚄 𝙵𝙾𝚁 𝚆𝙰𝙸𝚃𝙸𝙽𝙶~\n\n"
                        "☆ ✦ ⋆⁺₊"
                    ),
                )

                print(
                    f"🔊 Scheduled topic mute expired: {chat_id}"
                )

            except Exception as exc:
                print(
                    f"⚠️ Topic mutes expired for {chat_id}, "
                    f"but notification failed: {exc}"
                )

    async def _check_expired_personal_mutes(self):
        """
        Enforce active native personal locks and restore expired mutes.
        Callback rows retain their original expiry behavior.
        """
        from sqlalchemy import select, or_, and_

        now_utc = datetime.now(ZoneInfo("UTC")).replace(tzinfo=None)
        bot = self.application.bot

        async with SessionLocal() as session:
            result = await session.execute(
                select(GroupPersonalMute).where(
                    or_(
                        GroupPersonalMute.native_lock.is_(True),
                        and_(
                            GroupPersonalMute.mute_until.is_not(None),
                            GroupPersonalMute.mute_until <= now_utc,
                        ),
                    )
                )
            )
            mute_rows = list(result.scalars().all())

            for mute in mute_rows:
                expired = (
                    mute.mute_until is not None
                    and mute.mute_until <= now_utc
                )

                # Preserve callback expiry behavior.
                if expired and not bool(mute.native_lock):
                    await session.delete(mute)
                    await session.commit()
                    print(
                        "🔊 Expired legacy personal mute removed: "
                        f"chat={mute.chat_id} user={mute.user_id}",
                        flush=True,
                    )
                    continue

                # Expired native mute: restore permissions before deleting.
                if expired and bool(mute.native_lock):
                    restored = False

                    try:
                        if mute.admin_permissions:
                            data = json.loads(mute.admin_permissions)
                            await bot.promote_chat_member(
                                chat_id=mute.chat_id,
                                user_id=mute.user_id,
                                is_anonymous=bool(data.get("is_anonymous", False)),
                                can_manage_chat=bool(data.get("can_manage_chat", False)),
                                can_change_info=bool(data.get("can_change_info", False)),
                                can_post_messages=bool(data.get("can_post_messages", False)),
                                can_edit_messages=bool(data.get("can_edit_messages", False)),
                                can_delete_messages=bool(data.get("can_delete_messages", False)),
                                can_invite_users=bool(data.get("can_invite_users", False)),
                                can_restrict_members=bool(data.get("can_restrict_members", False)),
                                can_pin_messages=bool(data.get("can_pin_messages", False)),
                                can_promote_members=bool(data.get("can_promote_members", False)),
                                can_manage_video_chats=bool(data.get("can_manage_video_chats", False)),
                                can_manage_topics=bool(data.get("can_manage_topics", False)),
                                can_post_stories=bool(data.get("can_post_stories", False)),
                                can_edit_stories=bool(data.get("can_edit_stories", False)),
                                can_delete_stories=bool(data.get("can_delete_stories", False)),
                            )
                            restored = True

                        elif mute.member_permissions:
                            data = json.loads(mute.member_permissions)
                            await bot.restrict_chat_member(
                                chat_id=mute.chat_id,
                                user_id=mute.user_id,
                                permissions=ChatPermissions(**data),
                            )
                            restored = True

                        else:
                            print(
                                "⚠️ Cannot restore expired native mute: "
                                f"missing saved permissions "
                                f"chat={mute.chat_id} user={mute.user_id}",
                                flush=True,
                            )

                    except Exception as exc:
                        print(
                            "⚠️ Expired native mute restoration failed; "
                            "database row retained: "
                            f"chat={mute.chat_id} user={mute.user_id}: "
                            f"{type(exc).__name__}: {str(exc)[:250]}",
                            flush=True,
                        )

                    if restored:
                        await session.delete(mute)
                        await session.commit()
                        print(
                            "🔓 Expired native personal mute restored: "
                            f"chat={mute.chat_id} user={mute.user_id}",
                            flush=True,
                        )
                    continue

                # Permanent or not-yet-expired native lock: enforce it.
                if not bool(mute.native_lock):
                    continue

                try:
                    member = await bot.get_chat_member(
                        chat_id=mute.chat_id,
                        user_id=mute.user_id,
                    )

                    # If another admin promoted the muted user, demote them
                    # before reapplying the native restriction.
                    if member.status == "administrator":
                        await bot.promote_chat_member(
                            chat_id=mute.chat_id,
                            user_id=mute.user_id,
                            is_anonymous=False,
                            can_manage_chat=False,
                            can_change_info=False,
                            can_post_messages=False,
                            can_edit_messages=False,
                            can_delete_messages=False,
                            can_invite_users=False,
                            can_restrict_members=False,
                            can_pin_messages=False,
                            can_promote_members=False,
                            can_manage_video_chats=False,
                            can_manage_topics=False,
                            can_post_stories=False,
                            can_edit_stories=False,
                            can_delete_stories=False,
                        )

                    elif member.status == "creator":
                        print(
                            "⚠️ Cannot enforce native mute on group creator: "
                            f"chat={mute.chat_id} user={mute.user_id}",
                            flush=True,
                        )
                        continue

                    await bot.restrict_chat_member(
                        chat_id=mute.chat_id,
                        user_id=mute.user_id,
                        permissions=ChatPermissions(
                            can_send_messages=False,
                            can_send_audios=False,
                            can_send_documents=False,
                            can_send_photos=False,
                            can_send_videos=False,
                            can_send_video_notes=False,
                            can_send_voice_notes=False,
                            can_send_polls=False,
                            can_send_other_messages=False,
                            can_add_web_page_previews=False,
                            can_change_info=False,
                            can_invite_users=False,
                            can_pin_messages=False,
                            can_manage_topics=False,
                        ),
                    )

                except Exception as exc:
                    print(
                        "⚠️ Native personal mute enforcement failed: "
                        f"chat={mute.chat_id} user={mute.user_id}: "
                        f"{type(exc).__name__}: {str(exc)[:250]}",
                        flush=True,
                    )

    async def _remove_stale_group(self, chat_id: int) -> None:
        """Remove database records when the bot is no longer in a group."""
        from sqlalchemy import select

        async with SessionLocal() as cleanup_session:
            # Keep quiz records, but detach them from the deleted group.
            quizzes = (
                await cleanup_session.execute(
                    select(Quiz).where(Quiz.target_chat_id == chat_id)
                )
            ).scalars().all()

            for quiz in quizzes:
                quiz.target_chat_id = None
                quiz.target_thread_id = None

            # Delete all Night/Class mode topics for this chat.
            topics = (
                await cleanup_session.execute(
                    select(NightModeTopic).where(
                        NightModeTopic.chat_id == chat_id
                    )
                )
            ).scalars().all()

            for topic in topics:
                await cleanup_session.delete(topic)

            # Delete the main group record.
            group = await cleanup_session.get(Group, chat_id)
            if group is not None:
                await cleanup_session.delete(group)

            await cleanup_session.commit()

        print(f"🧹 Removed stale group records: {chat_id}")

    async def _check_night_mode(self):
        """Send/clear Night Mode PNG banner on scheduled window start/end transitions."""
        from app.services.quiet_mode_service import (
            get_last_window_state,
            is_minute_in_window,
            list_all_quiet_modes,
            send_quiet_mode_transition_banner,
            set_last_window_state,
        )

        IST = ZoneInfo("Asia/Kolkata")
        now = datetime.now(IST)
        now_minute = now.hour * 60 + now.minute

        configs = await list_all_quiet_modes()
        for cfg in configs:
            chat_id = int(cfg["chat_id"])
            enabled = bool(cfg["night_enabled"])
            in_window = is_minute_in_window(
                now_minute,
                int(cfg["night_start_minute"]),
                int(cfg["night_end_minute"]),
            )
            prev_in_window = get_last_window_state(chat_id, "night")
            notif_id = cfg["night_notification_message_id"]

            if not enabled:
                if notif_id is not None:
                    try:
                        await send_quiet_mode_transition_banner(
                            self.application.bot,
                            chat_id=chat_id,
                            mode="night",
                            is_on=False,
                        )
                        print(f"☀️ Night Mode OFF banner sent (disabled): {chat_id}")
                    except Exception as exc:
                        print(f"⚠️ Night Mode OFF banner error for {chat_id}: {exc}")
                set_last_window_state(chat_id, "night", False)
                continue

            try:
                if in_window and (notif_id is None or prev_in_window is not True):
                    await send_quiet_mode_transition_banner(
                        self.application.bot,
                        chat_id=chat_id,
                        mode="night",
                        is_on=True,
                    )
                    set_last_window_state(chat_id, "night", True)
                    print(f"🌙 Night Mode scheduled ON banner sent: {chat_id}")
                elif not in_window and (notif_id is not None or prev_in_window is True):
                    await send_quiet_mode_transition_banner(
                        self.application.bot,
                        chat_id=chat_id,
                        mode="night",
                        is_on=False,
                    )
                    set_last_window_state(chat_id, "night", False)
                    print(f"☀️ Night Mode scheduled OFF banner sent: {chat_id}")
                else:
                    set_last_window_state(chat_id, "night", in_window)
            except Forbidden as exc:
                error_text = str(exc).lower()
                if "not a member" in error_text or "chat not found" in error_text:
                    await self._remove_stale_group(chat_id)
                else:
                    print(f"⚠️ Night Mode forbidden for {chat_id}: {exc}")
            except Exception as exc:
                print(f"⚠️ Night Mode scheduler error for {chat_id}: {exc}")

    async def _check_day_mode(self):
        """Send/clear Class Mode PNG banner on scheduled window start/end transitions."""
        from app.services.quiet_mode_service import (
            get_last_window_state,
            is_minute_in_window,
            list_all_quiet_modes,
            send_quiet_mode_transition_banner,
            set_last_window_state,
        )

        IST = ZoneInfo("Asia/Kolkata")
        now = datetime.now(IST)
        now_minute = now.hour * 60 + now.minute

        configs = await list_all_quiet_modes()
        for cfg in configs:
            chat_id = int(cfg["chat_id"])
            enabled = bool(cfg["day_enabled"])
            in_window = is_minute_in_window(
                now_minute,
                int(cfg["day_start_minute"]),
                int(cfg["day_end_minute"]),
            )
            prev_in_window = get_last_window_state(chat_id, "day")
            notif_id = cfg["day_notification_message_id"]

            if not enabled:
                if notif_id is not None:
                    try:
                        await send_quiet_mode_transition_banner(
                            self.application.bot,
                            chat_id=chat_id,
                            mode="day",
                            is_on=False,
                        )
                        print(f"🌤️ Class Mode OFF banner sent (disabled): {chat_id}")
                    except Exception as exc:
                        print(f"⚠️ Class Mode OFF banner error for {chat_id}: {exc}")
                set_last_window_state(chat_id, "day", False)
                continue

            try:
                if in_window and (notif_id is None or prev_in_window is not True):
                    await send_quiet_mode_transition_banner(
                        self.application.bot,
                        chat_id=chat_id,
                        mode="day",
                        is_on=True,
                    )
                    set_last_window_state(chat_id, "day", True)
                    print(f"☀️ Class Mode scheduled ON banner sent: {chat_id}")
                elif not in_window and (notif_id is not None or prev_in_window is True):
                    await send_quiet_mode_transition_banner(
                        self.application.bot,
                        chat_id=chat_id,
                        mode="day",
                        is_on=False,
                    )
                    set_last_window_state(chat_id, "day", False)
                    print(f"🌤️ Class Mode scheduled OFF banner sent: {chat_id}")
                else:
                    set_last_window_state(chat_id, "day", in_window)
            except Forbidden as exc:
                error_text = str(exc).lower()
                if "not a member" in error_text or "chat not found" in error_text:
                    await self._remove_stale_group(chat_id)
                else:
                    print(f"⚠️ Class Mode forbidden for {chat_id}: {exc}")
            except Exception as exc:
                print(f"⚠️ Class Mode scheduler error for {chat_id}: {exc}")

    async def _check_scheduled_quiz_alerts(self):
        """Send/refresh quiz alerts from the quiz-day 07:00 IST (or immediately
        when created after 07:00 on the same day) until the quiz starts.

        Each quiz has its own 45-minute refresh cycle and previous alert message
        is deleted before the replacement is sent.
        """

        IST = ZoneInfo("Asia/Kolkata")
        now = datetime.now(IST).replace(tzinfo=None)
        today_start = datetime.combine(now.date(), time(7, 0))

        async with SessionLocal() as session:
            QuizRun = __import__(
                "app.models.quiz_run",
                fromlist=["QuizRun"],
            ).QuizRun
            from sqlalchemy import select, func

            result = await session.execute(
                select(QuizRun)
                .where(
                    QuizRun.status == "scheduled",
                    QuizRun.scheduled_at.is_not(None),
                    QuizRun.scheduled_at > now,
                )
                .order_by(QuizRun.scheduled_at.asc(), QuizRun.id.asc())
            )
            runs = list(result.scalars().all())

            for quiz_run in runs:
                scheduled_at = quiz_run.scheduled_at
                quiz_day_start = datetime.combine(
                    scheduled_at.date(), time(7, 0)
                )

                # Before the quiz day: wait until 07:00 IST on quiz day.
                # On the same day after 07:00: start immediately.
                if now.date() < scheduled_at.date():
                    continue
                if now < quiz_day_start:
                    continue

                # ELISHA_AUTOQUIZ_EXACT_COUNT_AND_ADAPTIVE_ALERT_V2
                # Adaptive cadence (45m -> 15m -> 10m -> 5m -> 2m) synced with quiz_alert_engine!
                quiz_peek = (
                    await session.execute(select(Quiz).where(Quiz.id == quiz_run.quiz_id))
                ).scalar_one_or_none()
                if quiz_peek is None or quiz_peek.target_chat_id is None:
                    continue
                from app.services.quiz_alert_engine import should_send_adaptive_alert

                _should_alert, _adaptive_kind = should_send_adaptive_alert(
                    now.replace(tzinfo=IST),
                    scheduled_at.replace(tzinfo=IST),
                    chat_id=int(quiz_peek.target_chat_id),
                    thread_id=getattr(quiz_peek, "target_thread_id", None),
                    last_sent_dt=quiz_run.alert_last_sent_at,
                )
                if not _should_alert:
                    continue

                quiz_result = await session.execute(
                    select(Quiz).where(Quiz.id == quiz_run.quiz_id)
                )
                quiz = quiz_result.scalar_one_or_none()
                if quiz is None or quiz.target_chat_id is None:
                    continue

                total_questions_result = await session.execute(
                    select(func.count(Question.id)).where(
                        Question.quiz_id == quiz.id
                    )
                )
                total_questions = total_questions_result.scalar_one() or 0


                # ELISHA_AI_QUIZ_ALERT_SYNC_V1_SAFE_SUBJECT_LOOKUP
                from sqlalchemy import text as _sq_text

                chapter_result = await session.execute(
                    select(Question.chapter).where(
                        Question.quiz_id == quiz.id
                    )
                )
                fallback_subj = (
                    str(quiz.subject or "").strip()
                    or str(quiz_run.subject or "").strip()
                    or "Mixed"
                )
                chapters = []
                for (q_chap,) in chapter_result.all():
                    c_lbl = str(q_chap or "").strip()
                    if c_lbl and c_lbl not in chapters:
                        chapters.append(c_lbl)

                chap_to_subj: dict[str, str] = {}
                if chapters:
                    try:
                        qb_rows = await session.execute(
                            _sq_text("SELECT DISTINCT chapter, subject FROM question_bank WHERE subject IS NOT NULL AND chapter IS NOT NULL")
                        )
                        for qb_c, qb_s in qb_rows.all():
                            if qb_c and qb_s:
                                chap_to_subj[str(qb_c).strip().casefold()] = str(qb_s).strip()
                    except Exception:
                        pass

                grouped_sc: dict[str, list[str]] = {}
                for c_lbl in chapters:
                    s_lbl = chap_to_subj.get(c_lbl.casefold()) or fallback_subj
                    grouped_sc.setdefault(s_lbl, [])
                    if c_lbl not in grouped_sc[s_lbl]:
                        grouped_sc[s_lbl].append(c_lbl)
                subject_chapters = list(grouped_sc.items()) if grouped_sc else None
                chapter_text = " + ".join(chapters) if chapters else "Chapter not set"
                resolved_subject = (
                    " + ".join(grouped_sc.keys())
                    if grouped_sc
                    else fallback_subj
                )

                group_title = "Quiz Group"
                group_result = await session.execute(
                    select(Group).where(Group.id == quiz.target_chat_id)
                )
                group = group_result.scalar_one_or_none()
                if group is not None and group.title:
                    group_title = group.title

                extra_del = [int(quiz_run.alert_message_id)] if quiz_run.alert_message_id is not None else None

                try:
                    alert_message = await send_scheduled_quiz_alert(
                        context=self.application,
                        chat_id=quiz.target_chat_id,
                        group_title=group_title,
                        title=quiz.title,
                        subject=resolved_subject,
                        chapter=chapter_text,
                        subject_chapters=subject_chapters,
                        total_questions=total_questions,
                        seconds_per_question=quiz_run.seconds_per_question,
                        scheduled_at=scheduled_at,
                        message_thread_id=getattr(
                            quiz, "target_thread_id", None
                        ),
                        alert_kind=_adaptive_kind,
                        extra_delete_ids=extra_del,
                    )
                    if alert_message is None:
                        quiz_run.alert_last_sent_at = now
                        await session.commit()
                        continue
                    quiz_run.alert_message_id = alert_message.message_id
                    quiz_run.alert_last_sent_at = now
                    await session.commit()

                    try:
                        await track_bot_message(alert_message)
                    except Exception as track_exc:
                        print(
                            f"⚠️ Could not track scheduled quiz alert: "
                            f"{track_exc}"
                        )

                    print(
                        f"🔔 QuizRun {quiz_run.id} alert refreshed "
                        f"at {now.strftime('%Y-%m-%d %H:%M:%S')} IST"
                    )
                except Exception as exc:
                    print(
                        f"🙂‍↔️ Could not send scheduled quiz alert "
                        f"for QuizRun {quiz_run.id}: {exc}"
                    )

    async def _get_quiz_chat_id(self, session, quiz_id: int):
        result = await session.execute(
            __import__("sqlalchemy").select(Quiz.target_chat_id).where(
                Quiz.id == quiz_id
            )
        )
        return result.scalar_one_or_none()


    async def _check_autoquiz_daily(self):
        """Check the persistent daily AutoQuiz schedule without a second loop."""
        try:
            from app.services.autoquiz_daily import check_due_autoquiz_daily
            await check_due_autoquiz_daily(self.application)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(
                f"⚠️ Daily AutoQuiz scheduler error: "
                f"{type(exc).__name__}: {exc}",
                flush=True,
            )

    async def _check_scheduled_runs(self):
        now = datetime.now(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)

        async with SessionLocal() as session:
            # Recover interrupted runs after restart. In-process manual/live
            # runs are left alone; their active asyncio task owns execution.
            QuizRun = __import__(
                "app.models.quiz_run",
                fromlist=["QuizRun"],
            ).QuizRun

            stale_result = await session.execute(
                __import__("sqlalchemy").select(QuizRun).where(
                    QuizRun.status == "running"
                )
            )

            stale_runs = list(stale_result.scalars().all())

            # Running rows are interrupted runs. Keep their status and
            # resume from the durable poll/deadline checkpoint instead of
            # cancelling them on every bot restart.
            from app.services.quiz_run_poll_launcher import get_active_quiz_task
            for stale_run in stale_runs:
                if get_active_quiz_task(stale_run.id) is not None:
                    continue
                print(
                    f"♻️ QuizRun {stale_run.id}: restart recovery requested.",
                    flush=True,
                )
                await self._launch_run(session, stale_run)

            result = await session.execute(
                __import__("sqlalchemy").select(
                    __import__("app.models.quiz_run", fromlist=["QuizRun"]).QuizRun
                )
                .where(
                    __import__("app.models.quiz_run", fromlist=["QuizRun"]).QuizRun.status == "scheduled",
                    __import__("app.models.quiz_run", fromlist=["QuizRun"]).QuizRun.scheduled_at.is_not(None),
                    __import__("app.models.quiz_run", fromlist=["QuizRun"]).QuizRun.scheduled_at <= now,
                )
                .order_by(
                    __import__("app.models.quiz_run", fromlist=["QuizRun"]).QuizRun.id.asc()
                )
            )

            runs = list(result.scalars().all())

            for quiz_run in runs:
                await self._launch_run(
                    session,
                    quiz_run,
                )

    async def _launch_run(self, session, quiz_run):
        # ELISHA_AUTODELETE_ALERTS_ON_LAUNCH_V2
        try:
            _al_bot = getattr(self, "bot", None) or getattr(getattr(self, "application", None), "bot", None)
            _al_cid = getattr(quiz_run, "target_chat_id", None) or getattr(quiz_run, "chat_id", None)
            _al_tid = getattr(quiz_run, "target_thread_id", None)
            if _al_bot is not None and _al_cid:
                from app.services.quiz_alert_engine import cleanup_all_quiz_alerts_on_start
                await cleanup_all_quiz_alerts_on_start(_al_bot, int(_al_cid), int(_al_tid) if _al_tid else None)
        except Exception:
            pass
        quiz_result = await session.execute(
            __import__("sqlalchemy").select(Quiz).where(
                Quiz.id == quiz_run.quiz_id
            )
        )

        quiz = quiz_result.scalar_one_or_none()

        if quiz is None:
            quiz_run.status = "failed"
            await session.commit()
            print(
                f"🙂‍↔️ QuizRun {quiz_run.id}: quiz not found."
            )
            return

        # /todayquiz can override destination for this run only.
        # Old runs have NULL and continue using Quiz destination.
        run_chat_id = getattr(quiz_run, "target_chat_id", None)
        run_thread_id = getattr(quiz_run, "target_thread_id", None)

        chat_id = run_chat_id or quiz.target_chat_id

        # ELISHA_LIVE_DRIP_AI_GUARD_SEPARATE_TEXT_V5
        if run_chat_id is not None:
            thread_id = run_thread_id or getattr(quiz, "target_thread_id", None)
        else:
            thread_id = getattr(quiz, "target_thread_id", None)
        if thread_id is None and chat_id is not None:
            try:
                _grp_tid = (
                    await session.execute(
                        __import__("sqlalchemy").select(Group.quiz_thread_id).where(Group.id == chat_id)
                    )
                ).scalar_one_or_none()
                if _grp_tid is not None and int(_grp_tid) > 0:
                    thread_id = int(_grp_tid)
            except Exception:
                pass

        if chat_id is None:
            quiz_run.status = "failed"
            await session.commit()
            print(
                f"🙂‍↔️ QuizRun {quiz_run.id}: target group missing."
            )
            return

        # Scheduled runs must be atomically claimed. Restart-recovered
        # runs are already "running" and retain their persisted checkpoint.
        if quiz_run.status == "scheduled":
            repository = QuizRunRepository(session)
            claimed_run = await repository.claim_scheduled(
                quiz_run.id,
                datetime.now(ZoneInfo("UTC")).replace(tzinfo=None),
            )
            if claimed_run is None:
                print(
                    f"⚠️ QuizRun {quiz_run.id} was already claimed; skipping."
                )
                return
            await session.commit()
        elif quiz_run.status == "running":
            claimed_run = quiz_run
        else:
            return

        print(
            f"🚀 Starting QuizRun {quiz_run.id} "
            f"in chat {chat_id}"
        )

        launcher = QuizRunPollLauncher(
            session=session,
            bot=self.application.bot,
        )

        try:
            await launcher.launch(
                quiz_run_id=quiz_run.id,
                chat_id=chat_id,
                message_thread_id=thread_id,
            )

            print(
                f"✅ QuizRun {quiz_run.id} completed."
            )

        except Exception as exc:
            transient_send = isinstance(exc, (NetworkError, TimedOut))
            quiz_run.status = "running" if transient_send else "failed"
            await session.commit()

            if transient_send:
                print(
                    f"⏸️ QuizRun {quiz_run.id} paused after Telegram network "
                    f"uncertainty; scheduler will recover it: {exc}",
                    flush=True,
                )
            else:
                print(
                    f"🙂‍↔️ QuizRun {quiz_run.id} failed: {exc}",
                    flush=True,
                )

