# -*- coding: utf-8 -*-
"""ELISHA 3-Layer Smart Anti-Duplicate & Fresh-History Engine (v6.0)."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import re
import tempfile
import time
from typing import Any

from sqlalchemy import text

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
HISTORY_PATH = PROJECT_ROOT / "data" / "autoquiz_used_history.json"
HISTORY_TTL_DAYS = 30
MAX_HISTORY_PER_CHAT = 1200

_STOPWORDS = frozenset({
    "the", "is", "are", "was", "were", "of", "in", "to", "a", "an", "and", "or",
    "for", "with", "on", "at", "by", "from", "as", "which", "following", "true",
    "false", "correct", "incorrect", "statement", "statements", "given", "below",
    "among", "about", "that", "this", "these", "those", "not", "be", "has", "have",
})


def canonical_stem(raw_text: str) -> str:
    """Normalize a question stem so minor formatting/numbering differences match identically."""
    s = str(raw_text or "").strip().lower()
    s = re.sub(r"^(?:question\s*)?q?\s*\d+(?:\s*/\s*\d+)?\s*[\.\)\-•:\]]+\s*", "", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def stem_tokens(canon: str) -> frozenset[str]:
    toks = [w for w in canon.split() if len(w) >= 3 and w not in _STOPWORDS]
    if not toks:
        toks = canon.split()
    return frozenset(toks)


def is_near_duplicate(
    cand_canon: str,
    cand_tokens: frozenset[str],
    existing_canons: set[str],
    existing_token_sets: list[tuple[str, frozenset[str]]],
    *,
    threshold: float = 0.80,
) -> bool:
    """Return True if candidate is an exact or near-duplicate (>=80% token overlap)."""
    if not cand_canon:
        return True
    if cand_canon in existing_canons:
        return True
    if len(cand_tokens) < 4:
        return False

    c_len = len(cand_tokens)
    for _, ex_toks in existing_token_sets:
        e_len = len(ex_toks)
        if e_len < 4:
            continue
        if min(c_len, e_len) / max(c_len, e_len) < threshold:
            continue
        inter = len(cand_tokens & ex_toks)
        union = c_len + e_len - inter
        if union > 0 and (inter / union) >= threshold:
            return True
    return False


class QuestionDedupTracker:
    """Tracks exact + near-duplicate questions within a quiz build or live quiz run."""

    def __init__(self, threshold: float = 0.80) -> None:
        self.threshold = float(threshold)
        self.canons: set[str] = set()
        self.token_sets: list[tuple[str, frozenset[str]]] = []

    def add(self, raw_text: str) -> None:
        c = canonical_stem(raw_text)
        if not c or c in self.canons:
            return
        self.canons.add(c)
        self.token_sets.append((c, stem_tokens(c)))

    def is_dup(self, raw_text: str) -> bool:
        c = canonical_stem(raw_text)
        if not c:
            return True
        return is_near_duplicate(
            c,
            stem_tokens(c),
            self.canons,
            self.token_sets,
            threshold=self.threshold,
        )

    def add_if_unique(self, raw_text: str) -> bool:
        if self.is_dup(raw_text):
            return False
        self.add(raw_text)
        return True


def _load_history_file() -> dict[str, Any]:
    try:
        if HISTORY_PATH.exists():
            data = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {"chats": {}}


def _save_history_file(data: dict[str, Any]) -> None:
    try:
        HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".aqhist_", suffix=".json", dir=str(HISTORY_PATH.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, HISTORY_PATH)
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
    except Exception:
        logger.debug("Failed saving autoquiz_used_history.json", exc_info=True)


def record_used_questions_for_chat(chat_id: int | None, stems: list[str]) -> None:
    if not chat_id or not stems:
        return
    now_ts = int(time.time())
    cutoff = now_ts - (HISTORY_TTL_DAYS * 86400)
    data = _load_history_file()
    chats = data.setdefault("chats", {})
    key = str(int(chat_id))
    existing: dict[str, int] = chats.get(key) if isinstance(chats.get(key), dict) else {}

    pruned = {k: int(ts) for k, ts in existing.items() if int(ts) >= cutoff}
    for st in stems:
        c = canonical_stem(st)
        if c:
            pruned[c] = now_ts

    if len(pruned) > MAX_HISTORY_PER_CHAT:
        items_sorted = sorted(pruned.items(), key=lambda x: x[1], reverse=True)[:MAX_HISTORY_PER_CHAT]
        pruned = dict(items_sorted)

    chats[key] = pruned
    _save_history_file(data)


async def load_recent_history_for_chat(session_factory_or_session, chat_id: int | None) -> set[str]:
    recent: set[str] = set()
    if not chat_id:
        return recent

    now_ts = int(time.time())
    cutoff = now_ts - (HISTORY_TTL_DAYS * 86400)
    data = _load_history_file()
    chat_map = (data.get("chats") or {}).get(str(int(chat_id)))
    if isinstance(chat_map, dict):
        for c_stem, ts in chat_map.items():
            if int(ts or 0) >= cutoff and c_stem:
                recent.add(str(c_stem))

    sql = text(
        """
        SELECT q.question_text
        FROM questions q
        JOIN quizzes z ON z.id = q.quiz_id
        WHERE z.target_chat_id = :cid
        ORDER BY q.id DESC
        LIMIT 300
        """
    )
    try:
        if not isinstance(session_factory_or_session, type) and hasattr(session_factory_or_session, "execute"):
            res = await session_factory_or_session.execute(sql, {"cid": int(chat_id)})
            for (qt,) in res.all():
                c = canonical_stem(qt)
                if c:
                    recent.add(c)
        elif callable(session_factory_or_session):
            async with session_factory_or_session() as sess:
                res = await sess.execute(sql, {"cid": int(chat_id)})
                for (qt,) in res.all():
                    c = canonical_stem(qt)
                    if c:
                        recent.add(c)
    except Exception:
        logger.debug("DB history lookup skipped for chat=%s", chat_id, exc_info=True)

    return recent
