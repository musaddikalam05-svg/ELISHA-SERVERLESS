"""
handlers/key_rotation.py — shared cooldown-aware rotation for API key pools
(Groq, Gemini, and any future provider). Used by groq_keys.py and
gemini_keys.py, which each wrap RotationState in a thin provider-specific
module; chat_ai.py and intent_ai.py hold their own independent instances
per caller (see those modules' comments for why rotation state is never
shared across callers).

WHY THIS EXISTS — upgrade over the old plain round-robin RotationState
that used to live separately in groq_keys.py and gemini_keys.py:

The old version just advanced an index by 1 on any failure (429/401/403/
network error) and otherwise always returned to key[0] first on the very
next unrelated call, since the index isn't sticky across independent
current_key() calls in the way callers actually use it — every fresh
_call_groq()/_call_groq_classifier() invocation starts scanning from
wherever the last one left off, so a key that just got rate-limited a
second ago is immediately eligible again on the next incoming message.
For a bot getting steady traffic, a single 429'd key gets retried on
almost every subsequent call instead of actually resting — burning a
request (and a small latency hit) against a key that's extremely likely
to fail again for at least a few seconds/minutes, instead of just using a
key that's known-good right now.

This version adds a light in-memory COOLDOWN: a key that fails gets
marked with a cooldown-until timestamp, and current_key()/the rotation
loop skips any key still in cooldown, falling through to the next
available one. Cooldown length depends on WHY it failed:
  - 429 (rate limited)      -> RATE_LIMIT_COOLDOWN_SECONDS (short: the
                                provider is telling us to slow down, not
                                that anything is actually broken)
  - 401/403 (bad/revoked)   -> AUTH_FAILURE_COOLDOWN_SECONDS (long: an
                                invalid key isn't going to start working
                                again on its own, but we still don't want
                                to just remove it silently — an owner-
                                added key that's temporarily suspended
                                upstream, or a fat-fingered .env edit that
                                gets fixed later, should recover once the
                                process restarts / the cooldown lapses,
                                rather than requiring a manual
                                /removegroqkey + /addgroqkey round trip)
  - network/timeout error   -> NETWORK_ERROR_COOLDOWN_SECONDS (short:
                                almost always transient)

If EVERY key in the pool is currently in cooldown, current_key() still
returns the one with the SOONEST cooldown expiry rather than None — a
slightly-too-early retry beats refusing to answer at all, and the normal
per-status-code handling in the caller's request loop will just cool it
down again if it's still actually failing.

IN-MEMORY, NOT DB-BACKED, DELIBERATELY: cooldown state resets on every
process restart, same lifetime as the RotationState index it replaces.
A key that was mid-cooldown at restart just gets tried again immediately
— a harmless extra attempt, not a correctness issue — rather than adding
DB writes to the hot path of every single AI call this bot makes.
"""

import logging
import threading
import time

logger = logging.getLogger(__name__)

RATE_LIMIT_COOLDOWN_SECONDS = 60          # 429 — back off briefly, provider-side throttle
AUTH_FAILURE_COOLDOWN_SECONDS = 30 * 60   # 401/403 — likely broken/revoked, rest it much longer
NETWORK_ERROR_COOLDOWN_SECONDS = 20       # timeout/connection error — usually clears fast


class RotationState:
    """One caller's independent position + cooldown map into whatever
    key list get_combined_keys() currently returns for that provider.
    Keys are identified by the raw key string itself (not index), so
    cooldown state survives the pool growing/shrinking between calls
    (a key added/removed via /addgroqkey mid-run) — only the specific
    key string that failed is ever affected."""

    def __init__(self):
        self._index = 0
        # key_string -> unix timestamp the cooldown expires
        self._cooldown_until: dict[str, float] = {}
        # key_string -> count of calls currently "checked out" on that key
        # (acquired but not yet released via release_key()). This is what
        # actually spreads simultaneous requests across different keys:
        # current_key()/rotate the index alone only decide where the NEXT
        # scan starts, they don't reserve anything, so two threads calling
        # current_key() microseconds apart before either has gotten a
        # response back would both happily receive the same key. acquire_key()
        # treats "in cooldown" and "already has N calls in flight" the same
        # way when picking — skip forward to a key with fewer/no calls
        # outstanding — so concurrent students actually land on different
        # keys out of the pool instead of queueing behind one.
        self._in_flight: dict[str, int] = {}
        # Each RotationState instance (e.g. chat_ai.py's module-level
        # _groq_rotation) is shared across EVERY student's in-flight AI
        # call — with multiple students now genuinely running in
        # parallel on utils._ai_executor's worker threads (up to 24 at
        # once), current_key()/mark_failure()/mark_success() are called
        # concurrently from different threads on the same instance.
        # Python's GIL makes each individual dict/list op atomic, but
        # the READ-then-WRITE sequences in current_key() (read _index,
        # scan, write _index) and mark_failure() (read keys.index(key),
        # write _index) are NOT atomic as a whole — two threads racing
        # through current_key() at the same moment can both read the
        # same _index before either writes it back, occasionally
        # picking the same key twice in a row or skipping past one that
        # was never actually tried. Not a crash risk (worst case is a
        # slightly suboptimal pick, not corrupted state — keys/cooldowns
        # themselves stay individually consistent), but a plain lock
        # around each method's critical section removes the race
        # entirely at negligible cost (this is a few dict/list ops, not
        # the network call itself — the lock is never held during the
        # actual requests.post).
        self._lock = threading.Lock()

    def _is_cooling_down(self, key: str) -> bool:
        until = self._cooldown_until.get(key)
        return until is not None and until > time.time()

    def _prune_expired(self):
        # Opportunistic cleanup so this dict doesn't grow unbounded
        # across a long-running process with many rotating keys over
        # time (keys added/removed repeatedly) — cheap, only ever
        # drops entries that have already expired anyway.
        now = time.time()
        expired = [k for k, until in self._cooldown_until.items() if until <= now]
        for k in expired:
            self._cooldown_until.pop(k, None)

    def current_key(self, keys: list[str]) -> str | None:
        """Returns the best available key: the pool position this
        state is currently pointing at, skipped forward past anything
        still in cooldown. If every key is cooling down, returns
        whichever one expires soonest instead of refusing outright —
        see module docstring."""
        if not keys:
            return None
        with self._lock:
            if self._index >= len(keys):
                self._index = 0

            # Scan forward from the current position for the first key
            # that's not in cooldown, wrapping at most once around the pool.
            for offset in range(len(keys)):
                idx = (self._index + offset) % len(keys)
                candidate = keys[idx]
                if not self._is_cooling_down(candidate):
                    self._index = idx
                    return candidate

            # Every key is in cooldown — fall back to soonest-to-recover
            # rather than returning None and failing the whole call outright.
            soonest = min(keys, key=lambda k: self._cooldown_until.get(k, 0))
            logger.warning(
                "key_rotation: every key in pool (%d keys) is in cooldown — "
                "using soonest-to-recover key anyway rather than failing outright",
                len(keys),
            )
            return soonest

    def acquire_key(self, keys: list[str]) -> str | None:
        """Like current_key(), but actually reserves the key it returns
        by incrementing its in-flight count BEFORE releasing the lock —
        so a second thread calling acquire_key() a moment later, while
        the first call's HTTP request is still in progress, sees that
        this key already has a call outstanding and prefers a different,
        idle one instead. This is the piece that makes "20+ keys, many
        students at once" actually spread load across the pool rather
        than everyone racing for whatever current_key() happened to
        return at that instant.

        Every acquire_key() MUST be paired with exactly one release_key()
        call (in a finally block) once the request finishes, whether it
        succeeded or failed — mark_success()/mark_failure() do NOT
        release the in-flight slot on their own, since a caller may want
        to inspect/act on the result before releasing.

        Preference order when scanning: (1) not in cooldown AND zero
        calls in flight, (2) not in cooldown but some calls already in
        flight (picks the least-loaded such key), (3) every key is
        either in cooldown or busy — falls back to current_key()'s
        soonest-to-recover choice so we still return *something* rather
        than blocking or failing outright.
        """
        if not keys:
            return None
        with self._lock:
            if self._index >= len(keys):
                self._index = 0

            idle_available: list[str] = []
            busy_available: list[str] = []
            for offset in range(len(keys)):
                idx = (self._index + offset) % len(keys)
                candidate = keys[idx]
                if self._is_cooling_down(candidate):
                    continue
                if self._in_flight.get(candidate, 0) > 0:
                    busy_available.append(candidate)
                else:
                    idle_available.append(candidate)

            if idle_available:
                chosen = idle_available[0]
                self._index = (keys.index(chosen) + 1) % len(keys)
            elif busy_available:
                # All non-cooling keys already have something running —
                # pick whichever has the fewest calls stacked on it.
                chosen = min(busy_available, key=lambda k: self._in_flight.get(k, 0))
                self._index = (keys.index(chosen) + 1) % len(keys)
            else:
                # Every key is in cooldown — same last-resort fallback
                # current_key() uses, so we never return None with a
                # non-empty pool.
                chosen = min(keys, key=lambda k: self._cooldown_until.get(k, 0))
                logger.warning(
                    "key_rotation: every key in pool (%d keys) is in cooldown — "
                    "using soonest-to-recover key anyway rather than failing outright",
                    len(keys),
                )

            self._in_flight[chosen] = self._in_flight.get(chosen, 0) + 1
            return chosen

    def release_key(self, key: str | None):
        """Releases the in-flight reservation acquire_key() placed on
        `key`. Safe to call even if key is None or was never acquired
        (e.g. current_key() legacy path) — just a no-op decrement floor
        at zero."""
        if key is None:
            return
        with self._lock:
            remaining = self._in_flight.get(key, 0) - 1
            if remaining <= 0:
                self._in_flight.pop(key, None)
            else:
                self._in_flight[key] = remaining

    def rotate(self, keys: list[str]):
        """Advances to the next key WITHOUT marking a cooldown — kept
        for any caller that just wants plain round-robin on a non-
        error condition. Most callers should use mark_failure() instead
        on an actual error, since that both rotates AND cools the failed
        key down so it isn't immediately retried by the very next call."""
        with self._lock:
            if keys:
                self._index = (self._index + 1) % len(keys)

    def mark_failure(self, key: str, keys: list[str], reason: str = "unknown"):
        """Call this on an actual failed response (429/401/403/network
        error) instead of bare rotate(). Puts `key` on cooldown for a
        length depending on `reason`, and advances the rotation position
        so the very next current_key() call skips straight past it
        instead of needing a second failed attempt first."""
        if reason == "rate_limit":
            cooldown = RATE_LIMIT_COOLDOWN_SECONDS
        elif reason == "auth":
            cooldown = AUTH_FAILURE_COOLDOWN_SECONDS
        elif reason == "network":
            cooldown = NETWORK_ERROR_COOLDOWN_SECONDS
        else:
            cooldown = RATE_LIMIT_COOLDOWN_SECONDS

        with self._lock:
            self._cooldown_until[key] = time.time() + cooldown
            self._prune_expired()

            if keys:
                try:
                    idx = keys.index(key)
                    self._index = (idx + 1) % len(keys)
                except ValueError:
                    # Key no longer in the pool (removed via /removegroqkey
                    # mid-run) — nothing to advance past, leave position as-is.
                    pass

    def mark_success(self, key: str):
        """Clears any lingering cooldown on a key that just worked —
        covers the case where a key was marked auth-failed by a
        transient upstream 401/403 blip (not actually revoked) and then
        recovers before its cooldown would naturally expire."""
        with self._lock:
            self._cooldown_until.pop(key, None)

    def status(self, keys: list[str]) -> list[dict]:
        """Returns per-key status for diagnostics (e.g. an owner-facing
        /groqkeys or /geminikeys health line) without exposing raw key
        material beyond what the caller already has. Each entry:
        {"key": <str>, "cooling_down": bool, "seconds_remaining": float}."""
        now = time.time()
        out = []
        with self._lock:
            for k in keys:
                until = self._cooldown_until.get(k)
                cooling = until is not None and until > now
                out.append({
                    "key": k,
                    "cooling_down": cooling,
                    "seconds_remaining": max(0.0, until - now) if cooling else 0.0,
                })
        return out
