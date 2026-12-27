from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import os
from html import escape as html_escape
import re
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.db.session import SessionLocal

PRIMARY_OWNER = 8949872235
STATE_KEY = "lib_qm_state"

SUBJECT_FILTERS = [
    ("All", "All Subjects"),
    ("Physics", "Physics"),
    ("Physical Chemistry", "Physical Chem"),
    ("Inorganic Chemistry", "Inorganic Chem"),
    ("Organic Chemistry", "Organic Chem"),
    ("Botany", "Botany"),
    ("Zoology", "Zoology"),
]


def _is_owner(user_id: Optional[int]) -> bool:
    return _elisha_is_owner(user_id)


def _short_line(raw: Any, limit: int = 42) -> str:
    s = re.sub(r"\s+", " ", " ".join(str(raw or "").strip().splitlines()))
    return s if len(s) <= limit else (s[: limit - 1].rstrip() + "…")


# ELISHA_DEEP_REASONING_AUTOGUARD_V11
_USER_STATES: Dict[int, Dict[str, Any]] = {}


def _set_state(context: ContextTypes.DEFAULT_TYPE, user_id: Optional[int], state: Dict[str, Any]) -> None:
    context.user_data[STATE_KEY] = state
    if user_id:
        _USER_STATES[int(user_id)] = dict(state)


def _clear_state(context: ContextTypes.DEFAULT_TYPE, user_id: Optional[int] = None) -> None:
    context.user_data.pop(STATE_KEY, None)
    if user_id:
        _USER_STATES.pop(int(user_id), None)
    else:
        _USER_STATES.pop(PRIMARY_OWNER, None)


def _get_state(context: ContextTypes.DEFAULT_TYPE, user_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    st = context.user_data.get(STATE_KEY)
    if isinstance(st, dict):
        return st
    uid = int(user_id) if user_id else PRIMARY_OWNER
    st2 = _USER_STATES.get(uid)
    return st2 if isinstance(st2, dict) else None


async def _fetch_question(qid: int) -> Optional[Dict[str, Any]]:
    async with SessionLocal() as session:
        res = await session.execute(
            text("""
                SELECT id, subject, chapter, question_text,
                       option_a, option_b, option_c, option_d,
                       correct_option, explanation, image_file_id
                FROM question_bank
                WHERE id = :qid
            """),
            {"qid": qid},
        )
        row = res.mappings().first()
        return dict(row) if row else None


async def _search_questions(
    query_str: str,
    subject_filter: str = "All",
    limit: int = 8,
) -> List[Dict[str, Any]]:
    q = (query_str or "").strip()
    async with SessionLocal() as session:
        id_match = re.fullmatch(r"(?:question\s*)?(?:id\s*[:#-]?\s*|#)?(\d+)", q, flags=re.IGNORECASE)
        if id_match:
            qid = int(id_match.group(1))
            res = await session.execute(
                text("SELECT id, subject, chapter, question_text FROM question_bank WHERE id = :qid"),
                {"qid": qid},
            )
            rows = [dict(r) for r in res.mappings().all()]
            if rows:
                return rows

        if q == "__LATEST__":
            if subject_filter and subject_filter != "All":
                res = await session.execute(
                    text("""
                        SELECT id, subject, chapter, question_text
                        FROM question_bank WHERE subject = :subj
                        ORDER BY id DESC LIMIT :lim
                    """),
                    {"subj": subject_filter, "lim": limit},
                )
            else:
                res = await session.execute(
                    text("""
                        SELECT id, subject, chapter, question_text
                        FROM question_bank ORDER BY id DESC LIMIT :lim
                    """),
                    {"lim": limit},
                )
            return [dict(r) for r in res.mappings().all()]

        pat = f"%{q}%"
        where_subj = "subject = :subj AND " if (subject_filter and subject_filter != "All") else ""
        params: Dict[str, Any] = {"pat": pat, "prefix_pat": f"{q}%", "lim": limit}
        if where_subj:
            params["subj"] = subject_filter

        res = await session.execute(
            text(f"""
                SELECT id, subject, chapter, question_text
                FROM question_bank
                WHERE {where_subj}(
                    question_text LIKE :pat
                    OR option_a LIKE :pat
                    OR option_b LIKE :pat
                    OR option_c LIKE :pat
                    OR option_d LIKE :pat
                    OR chapter LIKE :pat
                )
                ORDER BY CASE WHEN question_text LIKE :prefix_pat THEN 0 ELSE 1 END, id DESC
                LIMIT :lim
            """),
            params,
        )
        found = [dict(r) for r in res.mappings().all()]
        if found:
            return found

        first_line = next((ln.strip() for ln in q.splitlines() if ln.strip()), "")
        first_line = re.sub(r"^(?:question\s*)?q?\s*\d*(?:\s*/\s*\d+)?\s*[\.\)\-•:\]]+\s*", "", first_line, flags=re.IGNORECASE).strip()
        for alt in (first_line, first_line[:60].strip()):
            if alt and len(alt) >= 3 and alt != q:
                p2 = dict(params)
                p2["pat"] = f"%{alt}%"
                p2["prefix_pat"] = f"{alt}%"
                r2 = await session.execute(
                    text(f"""
                        SELECT id, subject, chapter, question_text
                        FROM question_bank
                        WHERE {where_subj}(
                            question_text LIKE :pat
                            OR option_a LIKE :pat
                            OR option_b LIKE :pat
                            OR option_c LIKE :pat
                            OR option_d LIKE :pat
                            OR chapter LIKE :pat
                        )
                        ORDER BY CASE WHEN question_text LIKE :prefix_pat THEN 0 ELSE 1 END, id DESC
                        LIMIT :lim
                    """),
                    p2,
                )
                found2 = [dict(r) for r in r2.mappings().all()]
                if found2:
                    return found2
        return []


def _render_question_card_text(row: Dict[str, Any], notice: str = "") -> str:
    qid = int(row["id"])
    subj = html_escape(str(row.get("subject") or "Unknown"))
    chap = html_escape(str(row.get("chapter") or "Unknown"))
    qtext = html_escape(str(row.get("question_text") or ""))
    oa = html_escape(str(row.get("option_a") or ""))
    ob = html_escape(str(row.get("option_b") or ""))
    oc = html_escape(str(row.get("option_c") or ""))
    od = html_escape(str(row.get("option_d") or ""))
    ans = html_escape(str(row.get("correct_option") or "?"))
    exp = str(row.get("explanation") or "").strip()

    lines: List[str] = []
    if notice:
        lines.extend([notice, ""])
    lines.extend([
        f"🆔 <b>Question ID:</b> <code>{qid}</code>",
        f"📚 <b>{subj}</b> · <i>{chap}</i>",
        "",
        f"<b>Q.</b> {qtext}",
        "",
        f"<b>A)</b> {oa}",
        f"<b>B)</b> {ob}",
        f"<b>C)</b> {oc}",
        f"<b>D)</b> {od}",
        "",
        f"✅ <b>Correct Answer:</b> <code>{ans}</code>",
    ])
    if exp:
        lines.extend(["", f"💡 <b>Explanation:</b> {html_escape(exp[:900])}"])
    else:
        lines.extend(["", "💡 <b>Explanation:</b> <i>(none)</i>"])
    return "\n".join(lines)


def _question_card_keyboard(qid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🛡️ Deep AI Verify & Auto-Fix", callback_data=f"lib_ag:one:{qid}"),
        ],
        [
            InlineKeyboardButton("✏️ Edit Question", callback_data=f"lib_q_edit:{qid}:question_text"),
            InlineKeyboardButton("✅ Change Ans", callback_data=f"lib_q_ans:{qid}"),
        ],
        [
            InlineKeyboardButton("✏️ Opt A", callback_data=f"lib_q_edit:{qid}:option_a"),
            InlineKeyboardButton("✏️ Opt B", callback_data=f"lib_q_edit:{qid}:option_b"),
        ],
        [
            InlineKeyboardButton("✏️ Opt C", callback_data=f"lib_q_edit:{qid}:option_c"),
            InlineKeyboardButton("✏️ Opt D", callback_data=f"lib_q_edit:{qid}:option_d"),
        ],
        [
            InlineKeyboardButton("💡 Edit Explanation", callback_data=f"lib_q_edit:{qid}:explanation"),
            InlineKeyboardButton("🗑️ Delete Q", callback_data=f"lib_q_del:{qid}"),
        ],
        [
            InlineKeyboardButton("🔍 Find Another", callback_data="lib_find:open"),
            InlineKeyboardButton("⬅️ Browse Library", callback_data="quiz_browse"),
        ],
    ])


def _find_prompt_keyboard(subject_filter: str = "All") -> InlineKeyboardMarkup:
    rows: List[List[InlineKeyboardButton]] = [
        [InlineKeyboardButton("🆕 Latest 8 Questions", callback_data=f"lib_find:latest:{subject_filter}")]
    ]
    pair: List[InlineKeyboardButton] = []
    for key, label in SUBJECT_FILTERS:
        mark = "• " if key == subject_filter else ""
        pair.append(InlineKeyboardButton(f"{mark}{label}", callback_data=f"lib_find:subj:{key}"))
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    rows.append([InlineKeyboardButton("❌ Cancel", callback_data="lib_find:cancel"), InlineKeyboardButton("⬅️ Library", callback_data="quiz_browse")])
    return InlineKeyboardMarkup(rows)


async def _show_find_prompt(
    query,
    context: ContextTypes.DEFAULT_TYPE,
    subject_filter: str = "All",
    extra_note: str = "",
) -> None:
    _set_state(context, query.from_user.id if getattr(query, 'from_user', None) else PRIMARY_OWNER, {
        "mode": "search",
        "subject_filter": subject_filter,
        "chat_id": query.message.chat_id if query.message else None,
    })
    note_block = f"{extra_note}\n\n" if extra_note else ""
    text_msg = (
        f"{note_block}"
        "🔍 <b>Find Question in Question Bank</b>\n\n"
        f"🎯 <b>Subject Filter:</b> <code>{html_escape(subject_filter)}</code>\n\n"
        "Ab chat mein bhejo:\n"
        "• <b>Question ID</b> (e.g. <code>1425</code> ya <code>#1425</code>)\n"
        "• <b>Question ki 1st line</b> ya koi keyword\n"
        "• Ya kisi <b>Option / Chapter</b> ka text"
    )
    await query.edit_message_text(
        text_msg,
        parse_mode="HTML",
        reply_markup=_find_prompt_keyboard(subject_filter),
    )


async def lib_qm_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return
    data = query.data

    if not _is_owner(query.from_user.id if query.from_user else None):
        await query.answer("⛔ Primary Owner only.", show_alert=True)
        return

    if data == "lib_find:open":
        await query.answer()
        st = _get_state(context)
        await _show_find_prompt(query, context, subject_filter=(st or {}).get("subject_filter", "All"))
        return

    if data.startswith("lib_find:subj:"):
        await query.answer()
        subj = data.removeprefix("lib_find:subj:").strip() or "All"
        await _show_find_prompt(query, context, subject_filter=subj)
        return

    if data.startswith("lib_find:latest:"):
        await query.answer()
        subj = data.removeprefix("lib_find:latest:").strip() or "All"
        _clear_state(context)
        rows = await _search_questions("__LATEST__", subject_filter=subj, limit=8)
        if not rows:
            await _show_find_prompt(query, context, subject_filter=subj, extra_note="⚠️ No questions matched this filter.")
            return
        kb: List[List[InlineKeyboardButton]] = []
        lines = [f"🆕 <b>Latest {len(rows)} Questions</b> (Filter: <code>{html_escape(subj)}</code>)", ""]
        for r in rows:
            qid = int(r["id"])
            lines.append(f"• <code>#{qid}</code> [{html_escape(str(r.get('subject') or ''))}] {html_escape(_short_line(r.get('question_text'), 36))}")
            kb.append([InlineKeyboardButton(f"#{qid} · {_short_line(r.get('question_text'), 34)}", callback_data=f"lib_q_view:{qid}")])
        kb.append([
            InlineKeyboardButton("🔍 Search by ID / Text", callback_data="lib_find:open"),
            InlineKeyboardButton("⬅️ Browse Library", callback_data="quiz_browse"),
        ])
        await query.edit_message_text("\n".join(lines), parse_mode="HTML", reply_markup=InlineKeyboardMarkup(kb))
        return

    if data == "lib_find:cancel":
        await query.answer("Cancelled")
        _clear_state(context)
        await query.edit_message_text(
            "❌ <b>Search Cancelled.</b>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔍 Search Again", callback_data="lib_find:open"),
                InlineKeyboardButton("⬅️ Back to Library", callback_data="quiz_browse"),
            ]]),
        )
        return

    if data.startswith("lib_q_view:"):
        await query.answer()
        _clear_state(context)
        try:
            qid = int(data.removeprefix("lib_q_view:").split(":", 1)[0])
        except ValueError:
            await query.answer("❌ Invalid Question ID.", show_alert=True)
            return
        row = await _fetch_question(qid)
        if not row:
            await query.edit_message_text(
                f"❌ Question ID <code>{qid}</code> was not found in the database.",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔍 Find Another", callback_data="lib_find:open"),
                    InlineKeyboardButton("⬅️ Browse Library", callback_data="quiz_browse"),
                ]]),
            )
            return
        await query.edit_message_text(_render_question_card_text(row), parse_mode="HTML", reply_markup=_question_card_keyboard(qid))
        return

    if data.startswith("lib_q_edit:"):
        await query.answer()
        parts = data.split(":")
        if len(parts) < 3:
            return
        try:
            qid = int(parts[1])
        except ValueError:
            return
        field = parts[2].strip()
        allowed = {
            "question_text": "Question Text",
            "option_a": "Option A",
            "option_b": "Option B",
            "option_c": "Option C",
            "option_d": "Option D",
            "explanation": "Explanation",
        }
        if field not in allowed:
            return
        row = await _fetch_question(qid)
        if not row:
            await query.answer("❌ Question not found.", show_alert=True)
            return
        _set_state(context, query.from_user.id if getattr(query, 'from_user', None) else PRIMARY_OWNER, {
            "mode": "edit_field",
            "qid": qid,
            "field": field,
            "chat_id": query.message.chat_id if query.message else None,
        })
        cur_val = html_escape(str(row.get(field) or "(empty)"))
        kb = []
        if field == "explanation":
            kb.append([InlineKeyboardButton("🧹 Clear Explanation", callback_data=f"lib_q_clear_exp:{qid}")])
        kb.append([InlineKeyboardButton("❌ Cancel Edit", callback_data=f"lib_q_view:{qid}")])
        await query.edit_message_text(
            f"✏️ <b>Editing {allowed[field]}</b> · ID <code>{qid}</code>\n\n"
            f"<b>Current:</b>\n<code>{cur_val[:1200]}</code>\n\n"
            f"Ab chat mein naya <b>{allowed[field]}</b> bhejo:",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(kb),
        )
        return

    if data.startswith("lib_q_clear_exp:"):
        try:
            qid = int(data.removeprefix("lib_q_clear_exp:"))
        except ValueError:
            return
        _clear_state(context)
        async with SessionLocal() as session:
            await session.execute(text("UPDATE question_bank SET explanation = '' WHERE id = :qid"), {"qid": qid})
            await session.commit()
        await query.answer("🧹 Explanation cleared!")
        row = await _fetch_question(qid)
        if row:
            await query.edit_message_text(
                _render_question_card_text(row, notice="✅ <b>Explanation cleared.</b>"),
                parse_mode="HTML",
                reply_markup=_question_card_keyboard(qid),
            )
        return

    if data.startswith("lib_q_ans:"):
        await query.answer()
        try:
            qid = int(data.removeprefix("lib_q_ans:"))
        except ValueError:
            return
        row = await _fetch_question(qid)
        if not row:
            await query.answer("❌ Question not found.", show_alert=True)
            return
        cur = str(row.get("correct_option") or "").strip().upper()
        btns = [
            InlineKeyboardButton(f"{'✅ ' if o == cur else ''}{o}", callback_data=f"lib_q_setans:{qid}:{o}")
            for o in ("A", "B", "C", "D")
        ]
        await query.edit_message_text(
            f"✅ <b>Select Correct Option</b> · ID <code>{qid}</code>\n\n"
            f"A) {html_escape(str(row.get('option_a') or ''))}\n"
            f"B) {html_escape(str(row.get('option_b') or ''))}\n"
            f"C) {html_escape(str(row.get('option_c') or ''))}\n"
            f"D) {html_escape(str(row.get('option_d') or ''))}",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([btns, [InlineKeyboardButton("⬅️ Back", callback_data=f"lib_q_view:{qid}")]]),
        )
        return

    if data.startswith("lib_q_setans:"):
        parts = data.split(":")
        if len(parts) != 3:
            return
        try:
            qid = int(parts[1])
        except ValueError:
            return
        new_ans = parts[2].strip().upper()
        if new_ans not in {"A", "B", "C", "D"}:
            return
        async with SessionLocal() as session:
            await session.execute(text("UPDATE question_bank SET correct_option = :ans WHERE id = :qid"), {"ans": new_ans, "qid": qid})
            await session.commit()
        await query.answer(f"✅ Answer set to {new_ans}")
        row = await _fetch_question(qid)
        if row:
            await query.edit_message_text(
                _render_question_card_text(row, notice=f"✅ <b>Correct option updated to {new_ans}.</b>"),
                parse_mode="HTML",
                reply_markup=_question_card_keyboard(qid),
            )
        return

    if data.startswith("lib_q_del:"):
        await query.answer()
        try:
            qid = int(data.removeprefix("lib_q_del:"))
        except ValueError:
            return
        row = await _fetch_question(qid)
        if not row:
            await query.answer("❌ Already deleted.", show_alert=True)
            return
        await query.edit_message_text(
            "⚠️ <b>Confirm Delete Question?</b>\n\n"
            f"🆔 <b>ID:</b> <code>{qid}</code>\n"
            f"📚 <b>{html_escape(str(row.get('subject') or ''))}</b> · {html_escape(str(row.get('chapter') or ''))}\n\n"
            f"<b>{html_escape(str(row.get('question_text') or '')[:500])}</b>\n\n"
            "<i>This action cannot be undone.</i>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🗑️ Yes, Delete Permanently", callback_data=f"lib_q_del_ok:{qid}")],
                [InlineKeyboardButton("❌ Cancel", callback_data=f"lib_q_view:{qid}")],
            ]),
        )
        return

    if data.startswith("lib_q_del_ok:"):
        try:
            qid = int(data.removeprefix("lib_q_del_ok:"))
        except ValueError:
            return
        _clear_state(context)
        async with SessionLocal() as session:
            await session.execute(text("DELETE FROM question_bank WHERE id = :qid"), {"qid": qid})
            await session.commit()
        await query.answer("🗑️ Deleted!")
        await query.edit_message_text(
            f"🗑️ <b>Question ID <code>{qid}</code> deleted from Question Bank.</b>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔍 Find Another", callback_data="lib_find:open"),
                InlineKeyboardButton("⬅️ Browse Library", callback_data="quiz_browse"),
            ]]),
        )
        return


async def lib_qm_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or not _is_owner(user.id):
        return
    st = _get_state(context, user.id)
    if not st:
        return
    if st.get("chat_id") and msg.chat_id != st.get("chat_id"):
        return
    raw_preview = (msg.text or "").strip()
    if raw_preview.startswith("/") and raw_preview.lower() not in {"/cancel"}:
        _clear_state(context, user.id)
        return

    raw_text = (msg.text or "").strip()
    if not raw_text:
        return

    if raw_text.lower() in {"/cancel", "cancel"}:
        _clear_state(context)
        await msg.reply_text(
            "❌ Library search/edit cancelled.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Browse Library", callback_data="quiz_browse")]]),
        )
        raise ApplicationHandlerStop

    mode = st.get("mode")
    if mode == "search":
        subj_filter = str(st.get("subject_filter") or "All")
        rows = await _search_questions(raw_text, subject_filter=subj_filter, limit=8)

        if len(rows) == 1 and re.fullmatch(r"(?:question\s*)?(?:id\s*[:#-]?\s*|#)?\d+", raw_text, flags=re.IGNORECASE):
            _clear_state(context)
            full_row = await _fetch_question(int(rows[0]["id"]))
            if full_row:
                await msg.reply_text(
                    _render_question_card_text(full_row, notice="🎯 <b>Exact ID Match Found:</b>"),
                    parse_mode="HTML",
                    reply_markup=_question_card_keyboard(int(full_row["id"])),
                )
                raise ApplicationHandlerStop

        if not rows:
            await msg.reply_text(
                f"❌ <b>No matches</b> for: <code>{html_escape(raw_text[:80])}</code>\n"
                "Koi aur ID / 1st line keyword bhejo, ya <code>cancel</code> likho:",
                parse_mode="HTML",
                reply_markup=_find_prompt_keyboard(subj_filter),
            )
            raise ApplicationHandlerStop

        _clear_state(context)
        kb: List[List[InlineKeyboardButton]] = []
        lines = [f"🔍 <b>Matches for:</b> <code>{html_escape(raw_text[:60])}</code> ({len(rows)} shown)", ""]
        for r in rows:
            qid = int(r["id"])
            lines.append(f"• <code>#{qid}</code> [{html_escape(str(r.get('subject') or ''))}] {html_escape(_short_line(r.get('question_text'), 38))}")
            kb.append([InlineKeyboardButton(f"#{qid} · {_short_line(r.get('question_text'), 34)}", callback_data=f"lib_q_view:{qid}")])
        kb.append([
            InlineKeyboardButton("🔍 Search Again", callback_data="lib_find:open"),
            InlineKeyboardButton("⬅️ Browse Library", callback_data="quiz_browse"),
        ])
        await msg.reply_text("\n".join(lines), parse_mode="HTML", reply_markup=InlineKeyboardMarkup(kb))
        raise ApplicationHandlerStop

    if mode == "edit_field":
        qid = int(st.get("qid") or 0)
        field = str(st.get("field") or "")
        allowed_cols = {"question_text", "option_a", "option_b", "option_c", "option_d", "explanation"}
        if qid <= 0 or field not in allowed_cols:
            _clear_state(context)
            return
        async with SessionLocal() as session:
            await session.execute(text(f"UPDATE question_bank SET {field} = :val WHERE id = :qid"), {"val": raw_text, "qid": qid})
            await session.commit()
        _clear_state(context)
        updated = await _fetch_question(qid)
        if updated:
            await msg.reply_text(
                _render_question_card_text(updated, notice=f"✅ <b>Updated {html_escape(field)} for ID #{qid}!</b>"),
                parse_mode="HTML",
                reply_markup=_question_card_keyboard(qid),
            )
        raise ApplicationHandlerStop


async def _auto_clear_state(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if q and q.data and not q.data.startswith("lib_"):
        _clear_state(context)


def register_library_question_manager(application: Application) -> None:
    application.add_handler(CallbackQueryHandler(_auto_clear_state), group=-16)
    application.add_handler(
        CallbackQueryHandler(
            lib_qm_callback,
            pattern=r"^lib_(?:find|q_view|q_edit|q_clear_exp|q_ans|q_setans|q_del|q_del_ok):",
        ),
        group=-15,
    )
    # group=-18 runs strictly BEFORE contact_owner_one_message_handler (group=-15)!
    application.add_handler(
        MessageHandler(
            filters.TEXT & filters.User(_elisha_get_owner_ids()),
            lib_qm_text_input,
        ),
        group=-18,
    )
    from app.services.library_autoguard_scanner import register_library_autoguard_scanner
    register_library_autoguard_scanner(application)

