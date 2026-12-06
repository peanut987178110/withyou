"""Voice notes (T4) and real-time calls (T1/T2/T3).

This module owns everything the product doc calls the "voice surface": the
authorization chain, the AI-initiated trigger engine with its prohibition list
and frequency caps, billing with silence forgiveness, and the post-call
artifacts (unfinished thread, voicemail, transcript archive).

Design rules encoded here, with the doc section they come from:

* R-4.1  The first call must be user-initiated. AI-initiated calling only
         unlocks after >=1 call longer than 60s AND >=72h since signup, and the
         first AI-initiated call is unlimited and free.
* R-4.2  Every trigger is keyed by `trigger_id` and evaluated at most once.
         Frequency caps and the seven prohibition rules are enforced here, not
         in the UI, because the UI can be bypassed.
* R-4.3  A ring that is not answered within 30s becomes a missed call; at most
         one voicemail ≤20s is left, then silence. One T3 per trigger.
* R-4.5  Billing is per second with a 10s minimum. Silence is not billed while
         it stays under 40% of the call. There is no hard cutoff: at 10%
         remaining the companion announces and wraps up.
* R-4.6  Degraded paths still end in a call record and a T4 note.
* R-4.7  CallSession is the record; every field the detail page needs lives on
         it, including the billing breakdown.

Everything is deterministic and offline by default. Since v2.2 the audio is
real: the device records and plays, `voice_engine` can render speech (a
deterministic WAV when no provider is configured, an OpenAI-compatible endpoint
when one is), and a call turn can carry an audio clip and the memories it
leaned on. What is still simulated is *understanding* — when no recogniser is
configured the transcript is whatever the user typed, and `/voice/capabilities`
says so out loud rather than letting the UI pretend.
"""
from __future__ import annotations

import base64
import binascii
import json
import math
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from . import (audio_store, billing, content, locales, mock_ai, reply_engine,
               voice_engine)
from .core import (
    ApiError, connect, new_id, utcnow,
)

# ---------------------------------------------------------------- constants

RING_TIMEOUT_SECONDS = 30           # R-4.3: 30s ring → missed
VOICEMAIL_MAX_SECONDS = 20          # R-4.3: T3 voicemail ≤20s
T3_PER_MONTH = 2                    # R-4.3: ≤2 voicemail/month
AI_CALL_MIN_CALL_SECONDS = 60       # R-4.1: needs one call > 60s
AI_CALL_MIN_AGE_HOURS = 72          # R-4.1: and 72h since signup
STEADY_STATE_PER_WEEK = 1.0         # R-4.2: 0.5–1 per week
STEADY_STATE_MAX_PER_MONTH = 4
MIN_GAP_HOURS = 48
MAX_AI_CONTACTS_PER_DAY = 1         # ≤1 T2+T3 per 24h
MINOR_QUIET_HOURS = (22, 8)         # R-4.8: no calls 22:00–08:00 in minor mode
# Billing numbers (allowances, caps, the 10-second floor, pack price, overdraft)
# moved to billing.DEFAULTS in v2.3 so they are configurable in one place.
# The old "silence up to 40% is free" rule is gone: a call is billed on its
# voiced seconds, so silence is free without a percentage to explain.

WEEKDAY_START_HOUR = 9              # R-4.2: no weekday 09:00–19:00
WEEKDAY_END_HOUR = 19
PRIMARY_WINDOW = (21 * 60 + 30, 23 * 60 + 30)
WEEKEND_WINDOW = (14 * 60, 16 * 60)

def _now() -> datetime:
    """Clock seam. The trigger engine's rules are all about *when* it is, so the
    tests freeze this rather than bending timezone offsets (which cannot change
    the weekday) or depending on which day the suite happens to run."""
    return _CLOCK() if _CLOCK else utcnow()


_CLOCK = None


def set_clock(fn) -> None:
    """Test/ops hook: make the engine believe it is `fn()`."""
    global _CLOCK
    _CLOCK = fn


def reset_clock() -> None:
    global _CLOCK
    _CLOCK = None


def _parse(iso: str | None) -> datetime | None:
    if not iso:
        return None
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return None


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _local(user: dict[str, Any], when: datetime | None = None) -> datetime:
    return (when or _now()) + timedelta(minutes=int(user.get("tz_offset_minutes") or 0))


def _month_bucket(user: dict[str, Any]) -> str:
    return _local(user).strftime("%Y-%m")


def _companion(conn: sqlite3.Connection, user: dict[str, Any]) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM companions WHERE user_id=? ORDER BY created_at LIMIT 1",
                       (user["id"],)).fetchone()
    if not row:
        raise ApiError(400, "VALIDATION_ERROR", "Create your companion first.")
    return row


# ------------------------------------------------------------------ settings

def settings_row(conn: sqlite3.Connection, user_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM voice_settings WHERE user_id=?", (user_id,)).fetchone()
    if not row:
        conn.execute(
            "INSERT INTO voice_settings(user_id, calls_enabled, prefer_no_calls,"
            " captions_enabled, transcript_archive, minor_mode, version, updated_at)"
            " VALUES (?,1,0,0,1,0,1,?)",
            (user_id, _iso(_now())),
        )
        row = conn.execute("SELECT * FROM voice_settings WHERE user_id=?", (user_id,)).fetchone()
    out = dict(row)
    for key in ("calls_enabled", "prefer_no_calls", "captions_enabled",
                "transcript_archive", "minor_mode"):
        out[key] = bool(out[key])
    return out


def update_settings(conn: sqlite3.Connection, user: dict[str, Any],
                    payload: dict[str, Any]) -> dict[str, Any]:
    current = settings_row(conn, user["id"])
    if "version" in payload and int(payload["version"]) != int(current["version"]):
        raise ApiError(409, "CONFLICT", "Settings changed elsewhere. Reload and try again.")
    updates = {}
    for key in ("calls_enabled", "prefer_no_calls", "captions_enabled",
                "transcript_archive", "minor_mode"):
        if key in payload:
            updates[key] = 1 if payload[key] else 0
    if not updates:
        return current
    sets = ", ".join(f"{k}=?" for k in updates)
    conn.execute(
        f"UPDATE voice_settings SET {sets}, version=version+1, updated_at=? WHERE user_id=?",
        (*updates.values(), _iso(_now()), user["id"]),
    )
    return settings_row(conn, user["id"])


# --------------------------------------------------------------------- quota
# The pools, the deduction order and the pack rules live in billing.py. These
# wrappers keep the names the rest of this module and the routes already use.

def quota_row(conn: sqlite3.Connection, user: dict[str, Any]) -> dict[str, Any]:
    return billing.quota_row(conn, user)


def quota_payload(conn: sqlite3.Connection, user: dict[str, Any],
                  is_plus: bool | None = None) -> dict[str, Any]:
    """What the quota page, the call screen and every receipt read.

    Five pools, each with total and remaining, and `seconds_left` is their sum
    — so the page can reconcile itself line by line. (The old payload counted
    free minutes into the total for Plus users without listing them, which is
    the mismatch the v2.3 requirement called out.)
    """
    bal = billing.balances(conn, user)
    pools = bal["pools"]
    tier = bal["tier"]
    settings = settings_row(conn, user["id"])
    cap = billing.call_cap(conn, user, settings)
    gate = billing.pack_gate(conn, user)
    cfg = billing.tier_cfg(tier, conn)
    plan_left = pools["plan"]["left"]
    carry_next = min(plan_left, int(pools["plan"]["total"] * float(cfg["carry_ratio"])))
    return {
        "month": bal["month"],
        "tier": tier,
        "plan": tier,                      # kept for older clients
        "sources": [{"source": k, **pools[k]} for k in billing.SOURCES],
        "seconds_left": bal["seconds_left"],
        "gift_seconds_left": pools["gift"]["left"],
        "free_seconds_total": pools["free"]["total"],
        "free_seconds_left": pools["free"]["left"],
        "carry_seconds_total": pools["carry"]["total"],
        "carry_seconds_left": pools["carry"]["left"],
        "plan_seconds_total": pools["plan"]["total"],
        "plan_seconds_left": plan_left,
        "pack_seconds_left": pools["pack"]["left"],
        # "If you stop now, this much moves to next month" — shown on the page
        # so carry-over is a visible benefit rather than a rule in the terms.
        "carry_next_estimate_seconds": carry_next,
        "carry_ratio": float(cfg["carry_ratio"]),
        "call_cap_seconds": cap["seconds"],
        "call_cap_basis": cap["basis"],
        "voice_notes_use_minutes": False,
        "pack_minutes": int(billing.get("pack_minutes", conn)),
        "pack_price_cents": int(billing.get("pack_price_cents", conn)),
        "pack_currency": "USD",
        "pack_purchasable": gate["allowed"],
        "packs": billing.packs_payload(conn, user),
        "ai_calls_unlocked": ai_calls_unlocked(conn, user),
        "ai_calls_used_this_month": ai_contacts_this_month(conn, user),
        "voicemails_used_this_month": voicemails_this_month(conn, user),
        "voicemails_per_month": T3_PER_MONTH,
    }


def buy_pack(conn: sqlite3.Connection, user: dict[str, Any],
             idem_replay: dict[str, Any] | None = None) -> dict[str, Any]:
    if idem_replay is not None:
        return idem_replay
    return billing.buy_pack(conn, user)


# ---------------------------------------------------------- authorization chain

def ai_calls_unlocked(conn: sqlite3.Connection, user: dict[str, Any]) -> bool:
    """R-4.1: one call over 60s, and the account is at least 72h old."""
    created = _parse(user.get("created_at"))
    if created and _now() - created < timedelta(hours=AI_CALL_MIN_AGE_HOURS):
        return False
    row = conn.execute(
        "SELECT COUNT(*) FROM call_sessions WHERE user_id=? AND direction='outbound'"
        " AND duration_seconds>=?", (user["id"], AI_CALL_MIN_CALL_SECONDS),
    ).fetchone()
    return int(row[0] or 0) > 0


def _any_answered_call(conn: sqlite3.Connection, user_id: str) -> bool:
    row = conn.execute(
        "SELECT COUNT(*) FROM call_sessions WHERE user_id=? AND answered_at IS NOT NULL",
        (user_id,),
    ).fetchone()
    return int(row[0] or 0) > 0


def ai_contacts_this_month(conn: sqlite3.Connection, user: dict[str, Any]) -> int:
    month = _month_bucket(user)
    rows = conn.execute(
        "SELECT created_at FROM call_sessions WHERE user_id=? AND direction='inbound'"
        " AND status IN ('ended','missed')", (user["id"],),
    ).fetchall()
    return sum(1 for r in rows if (_local(user, _parse(r["created_at"]) or _now()).strftime("%Y-%m") == month))


def voicemails_this_month(conn: sqlite3.Connection, user: dict[str, Any]) -> int:
    month = _month_bucket(user)
    rows = conn.execute("SELECT created_at FROM voicemails WHERE user_id=?", (user["id"],)).fetchall()
    return sum(1 for r in rows
               if (_local(user, _parse(r["created_at"]) or _now()).strftime("%Y-%m") == month))


def _last_inbound_at(conn: sqlite3.Connection, user_id: str) -> datetime | None:
    rows = conn.execute(
        "SELECT created_at FROM call_sessions WHERE user_id=? AND direction='inbound'"
        " ORDER BY created_at DESC LIMIT 1", (user_id,),
    ).fetchall()
    return _parse(rows[0]["created_at"]) if rows else None


def _t3_last_at(conn: sqlite3.Connection, user_id: str) -> datetime | None:
    row = conn.execute(
        "SELECT created_at FROM voicemails WHERE user_id=? ORDER BY created_at DESC LIMIT 1",
        (user_id,),
    ).fetchone()
    return _parse(row["created_at"]) if row else None


def _declined_then_silent(conn: sqlite3.Connection, user: dict[str, Any]) -> bool:
    """R-4.2: if the last AI call was declined and the user has not spoken
    since, stay silent."""
    row = conn.execute(
        "SELECT * FROM call_sessions WHERE user_id=? AND direction='inbound'"
        " ORDER BY created_at DESC LIMIT 1", (user["id"],),
    ).fetchone()
    if not row or row["status"] != "missed":
        return False
    since = _parse(row["created_at"])
    if not since:
        return False
    spoken = conn.execute(
        "SELECT COUNT(*) FROM messages WHERE user_id=? AND role='user' AND created_at>=?",
        (user["id"], _iso(since)),
    ).fetchone()
    return int(spoken[0] or 0) == 0


def _minutes_today(conn: sqlite3.Connection, user: dict[str, Any]) -> int:
    start = _local(user)
    start = start.replace(hour=0, minute=0, second=0, microsecond=0)
    start_utc = start - timedelta(minutes=int(user.get("tz_offset_minutes") or 0))
    row = conn.execute(
        "SELECT COALESCE(SUM(duration_seconds),0) FROM call_sessions WHERE user_id=?"
        " AND created_at>=?", (user["id"], _iso(start_utc)),
    ).fetchone()
    return int(row[0] or 0) // 60


def _has_recent_report(conn: sqlite3.Connection, user_id: str, days: int = 7) -> bool:
    since = _iso(_now() - timedelta(days=days))
    row = conn.execute("SELECT COUNT(*) FROM reports WHERE user_id=? AND created_at>=?",
                       (user_id, since)).fetchone()
    return int(row[0] or 0) > 0


def _in_quiet_hours(user: dict[str, Any]) -> bool:
    """R-4.2 weekday 09:00–19:00 is a hard block."""
    local = _local(user)
    if local.weekday() >= 5:
        return False
    return WEEKDAY_START_HOUR <= local.hour < WEEKDAY_END_HOUR


def _in_preferred_window(user: dict[str, Any]) -> bool:
    local = _local(user)
    minutes = local.hour * 60 + local.minute
    if local.weekday() >= 5:
        lo, hi = WEEKEND_WINDOW
        return lo <= minutes < hi
    lo, hi = PRIMARY_WINDOW
    return lo <= minutes < hi


def _after_midnight(user: dict[str, Any]) -> bool:
    return _local(user).hour < 6


def _adaptive_backoff_days(conn: sqlite3.Connection, user_id: str) -> int:
    """R-4.2 back-off: 4 → 7 → 10 → 14 → 30 days for each consecutive decline."""
    rows = conn.execute(
        "SELECT status FROM call_sessions WHERE user_id=? AND direction='inbound'"
        " ORDER BY created_at DESC LIMIT 5", (user_id,),
    ).fetchall()
    steps = [4, 7, 10, 14, 30]
    declines = 0
    for row in rows:
        if row["status"] == "missed":
            declines += 1
        else:
            break
    return steps[min(declines, len(steps) - 1)] if declines else 0


# --------------------------------------------------------- prohibition list

def prohibition(conn: sqlite3.Connection, user: dict[str, Any],
                settings: dict[str, Any], now: datetime | None = None) -> str | None:
    """Return the reason the AI must not call, or None if it may.

    Order matters: the checks that are absolute come first so the log explains
    the strongest reason. Every branch is one line of the doc's seven-item list
    (plus the account-level switch from R-4.1).
    """
    if not settings["calls_enabled"]:
        return "calls_disabled"
    if settings["prefer_no_calls"]:
        return "prefer_no_calls"
    if settings["minor_mode"]:
        return "minor_mode"
    created = _parse(user.get("created_at"))
    if created and _now() - created < timedelta(hours=24):
        return "account_too_new"
    if _in_quiet_hours(user):
        return "weekday_quiet_hours"
    if _declined_then_silent(conn, user):
        return "declined_then_silent"
    if _minutes_today(conn, user) > 90:
        return "heavy_use_today"
    if _has_recent_report(conn, user["id"]):
        return "recent_report"
    last = _last_inbound_at(conn, user["id"])
    if last and _now() - last < timedelta(hours=MIN_GAP_HOURS):
        return "min_gap"
    if _inbound_last_24h(conn, user["id"]):
        return "daily_cap"
    backoff = _adaptive_backoff_days(conn, user["id"])
    if last and backoff and _now() - last < timedelta(days=backoff):
        return "backoff"
    return None


def _inbound_last_24h(conn: sqlite3.Connection, user_id: str) -> bool:
    since = _iso(_now() - timedelta(hours=24))
    t2 = conn.execute(
        "SELECT COUNT(*) FROM call_sessions WHERE user_id=? AND direction='inbound'"
        " AND created_at>=?", (user_id, since),
    ).fetchone()
    t3 = conn.execute(
        "SELECT COUNT(*) FROM voicemails WHERE user_id=? AND created_at>=?",
        (user_id, since),
    ).fetchone()
    return int(t2[0] or 0) + int(t3[0] or 0) >= MAX_AI_CONTACTS_PER_DAY


# ----------------------------------------------------------- trigger engine

def _record_trigger(conn: sqlite3.Connection, user_id: str, trigger_id: str, kind: str,
                    reason: str, decision: str, detail: dict[str, Any] | None = None) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO voice_triggers(trigger_id,user_id,kind,reason,decision,detail,created_at)"
        " VALUES (?,?,?,?,?,?,?)",
        (trigger_id, user_id, kind, reason, decision,
         json.dumps(detail or {}, ensure_ascii=False), _iso(_now())),
    )


def trigger_seen(conn: sqlite3.Connection, trigger_id: str) -> bool:
    row = conn.execute("SELECT 1 FROM voice_triggers WHERE trigger_id=?", (trigger_id,)).fetchone()
    return row is not None


def evaluate_trigger(conn: sqlite3.Connection, user: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """Decide whether a trigger may start an AI call (T2) or leave a note (T3).

    `payload` carries `trigger_id`, `kind` (P0–P4) and a human `reason`. Returns
    the decision plus, when it fired, the created session/voicemail. The
    trigger_id is idempotent: a second POST with the same id returns the first
    decision instead of dialling twice.
    """
    trigger_id = str(payload.get("trigger_id") or "").strip()
    kind = str(payload.get("kind") or "").strip().upper()
    reason = str(payload.get("reason") or "").strip()
    if not trigger_id or len(trigger_id) > 120:
        raise ApiError(400, "VALIDATION_ERROR", "trigger_id is required.")
    if kind not in {"P0", "P1", "P2", "P3", "P4"}:
        raise ApiError(400, "VALIDATION_ERROR", "Unknown trigger kind.")

    existing = conn.execute("SELECT * FROM voice_triggers WHERE trigger_id=?",
                            (trigger_id,)).fetchone()
    if existing:
        return {"trigger_id": trigger_id, "decision": existing["decision"],
                "detail": json.loads(existing["detail"] or "{}"), "reused": True}

    settings = settings_row(conn, user["id"])
    if not ai_calls_unlocked(conn, user):
        _record_trigger(conn, user["id"], trigger_id, kind, reason, "suppressed",
                        {"why": "not_unlocked"})
        return {"trigger_id": trigger_id, "decision": "suppressed",
                "detail": {"why": "not_unlocked"}, "reused": False}

    blocked = prohibition(conn, user, settings)
    if blocked:
        _record_trigger(conn, user["id"], trigger_id, kind, reason, "suppressed",
                        {"why": blocked})
        return {"trigger_id": trigger_id, "decision": "suppressed",
                "detail": {"why": blocked}, "reused": False}

    # Frequency: steady state 0.5–1/week and ≤4/month.
    if ai_contacts_this_month(conn, user) >= STEADY_STATE_MAX_PER_MONTH:
        _record_trigger(conn, user["id"], trigger_id, kind, reason, "suppressed",
                        {"why": "monthly_cap"})
        return {"trigger_id": trigger_id, "decision": "suppressed",
                "detail": {"why": "monthly_cap"}, "reused": False}

    # P4 (silence repair) may only leave a voice note, never ring.
    if kind == "P4":
        if voicemails_this_month(conn, user) >= T3_PER_MONTH:
            _record_trigger(conn, user["id"], trigger_id, kind, reason, "suppressed",
                            {"why": "voicemail_cap"})
            return {"trigger_id": trigger_id, "decision": "suppressed",
                    "detail": {"why": "voicemail_cap"}, "reused": False}
        note = _create_voicemail(conn, user, trigger_id, reason)
        _record_trigger(conn, user["id"], trigger_id, kind, reason, "voicemail",
                        {"voicemail_id": note["id"]})
        return {"trigger_id": trigger_id, "decision": "voicemail",
                "detail": {"voicemail_id": note["id"]}, "reused": False}

    # P2 only after midnight, and only when a text/voice probe went unanswered.
    if kind == "P2" and _after_midnight(user):
        probe = conn.execute(
            "SELECT COUNT(*) FROM messages WHERE user_id=? AND role='user' AND created_at>=?",
            (user["id"], _iso(_now() - timedelta(hours=3))),
        ).fetchone()
        if int(probe[0] or 0) > 0:
            _record_trigger(conn, user["id"], trigger_id, kind, reason, "suppressed",
                            {"why": "probe_answered"})
            return {"trigger_id": trigger_id, "decision": "suppressed",
                    "detail": {"why": "probe_answered"}, "reused": False}

    # One live call per user. A companion ringing in the middle of a call
    # would be rejected by the unique index anyway; deciding it here keeps the
    # trigger log honest about why nothing happened.
    reap_stale(conn, user)
    if live_session(conn, user) is not None:
        _record_trigger(conn, user["id"], trigger_id, kind, reason, "suppressed",
                        {"why": "in_call"})
        return {"trigger_id": trigger_id, "decision": "suppressed",
                "detail": {"why": "in_call"}, "reused": False}

    first_ever = not _any_inbound_contact(conn, user["id"])
    session = create_session(conn, user, direction="inbound", trigger_id=trigger_id,
                             free_first=first_ever, reason=reason)
    _record_trigger(conn, user["id"], trigger_id, kind, reason, "call",
                    {"session_id": session["id"]})
    return {"trigger_id": trigger_id, "decision": "call",
            "detail": {"session_id": session["id"], "free": first_ever}, "reused": False}


def _any_inbound_contact(conn: sqlite3.Connection, user_id: str) -> bool:
    a = conn.execute("SELECT 1 FROM call_sessions WHERE user_id=? AND direction='inbound'",
                     (user_id,)).fetchone()
    b = conn.execute("SELECT 1 FROM voicemails WHERE user_id=?", (user_id,)).fetchone()
    return bool(a or b)


# -------------------------------------------------------------- call session

def create_session(conn: sqlite3.Connection, user: dict[str, Any], *,
                   direction: str, trigger_id: str | None = None,
                   free_first: bool = False, reason: str = "") -> dict[str, Any]:
    """Open a CallSession. T1 is user-initiated; T2 is the AI calling.

    Before refusing a second call, sessions whose client stopped sending
    heartbeats are closed. Otherwise a phone that crashed mid-call would hold
    the one-call-per-user lock and the user could not call again until someone
    cleaned it up by hand.
    """
    companion = _companion(conn, user)
    settings = settings_row(conn, user["id"])
    reap_stale(conn, user)
    live = live_session(conn, user)
    if live is not None:
        raise ApiError(409, "CALL_IN_PROGRESS",
                       "There's already a call open. Finish it before starting another.",
                       {"session_id": live["id"]})
    if direction == "outbound":
        if not settings["calls_enabled"]:
            raise ApiError(403, "CALLS_DISABLED",
                           "Calling is turned off in your settings.")
        if settings["minor_mode"] and _minor_quiet_now(user):
            raise ApiError(403, "MINOR_CALL_HOURS",
                           "Calls are not available between 22:00 and 08:00 in minor mode.")
        left = billing.balances(conn, user)["seconds_left"]
        if left <= 0 and not free_first:
            billing.track(conn, user["id"], "voice_quota_exhausted",
                          {"tier": billing.tier_of(user)})
            raise ApiError(402, "QUOTA_EXHAUSTED",
                           "You're out of voice minutes this month. You can still send voice notes.",
                           {"pack_purchasable": billing.pack_gate(conn, user)["allowed"]})
    cap = billing.call_cap(conn, user, settings)
    session_id = new_id("call")
    now = _iso(_now())
    try:
        conn.execute(
            "INSERT INTO call_sessions(id,user_id,companion_id,direction,status,trigger_id,"
            "ring_started_at,quota_source,transcript,created_at,unfinished_thread,"
            "last_seen_at,tier,cap_seconds,cap_basis)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (session_id, user["id"], companion["id"], direction,
             "ringing" if direction == "inbound" else "active",
             trigger_id, now, "gift" if free_first else None, "[]", now, "",
             now, billing.tier_of(user), cap["seconds"], cap["basis"]),
        )
    except sqlite3.IntegrityError:
        # Two dials raced past the check above; the index let only one through.
        raise ApiError(409, "CALL_IN_PROGRESS",
                       "There's already a call open. Finish it before starting another.")
    if direction == "outbound":
        conn.execute("UPDATE call_sessions SET answered_at=? WHERE id=?", (now, session_id))
    row = conn.execute("SELECT * FROM call_sessions WHERE id=?", (session_id,)).fetchone()
    return session_json(dict(row))


def soft_cap_for(settings: dict[str, Any], user: dict[str, Any] | None = None,
                 conn: sqlite3.Connection | None = None) -> int:
    """Seconds one call may run. Kept for callers that only need the number."""
    if user is None:
        return int(billing.get("minor_cap_seconds")) if settings.get("minor_mode") else             int(billing.tier_cfg("free")["call_cap_minutes"] * 60)
    return billing.call_cap(conn, user, settings)["seconds"]


def live_session(conn: sqlite3.Connection, user: dict[str, Any]) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM call_sessions WHERE user_id=? AND status IN ('ringing','active')"
        " ORDER BY created_at DESC LIMIT 1", (user["id"],)).fetchone()


def reap_stale(conn: sqlite3.Connection, user: dict[str, Any]) -> list[str]:
    """Close calls whose client went quiet for longer than the heartbeat timeout.

    The bill is settled up to the last moment the client was heard from, not up
    to now: silence after a disconnect is not something the user chose. Ringing
    inbound calls past the ring window become missed calls, as before.
    """
    closed: list[str] = []
    timeout = int(billing.get("heartbeat_timeout_seconds", conn))
    rows = conn.execute(
        "SELECT * FROM call_sessions WHERE user_id=? AND status IN ('ringing','active')",
        (user["id"],)).fetchall()
    for row in rows:
        if row["status"] == "ringing":
            started = _parse(row["ring_started_at"])
            if started and _now() - started > timedelta(seconds=RING_TIMEOUT_SECONDS):
                _finish_missed(conn, user, row)
                closed.append(row["id"])
            continue
        seen = _parse(row["last_seen_at"]) or _parse(row["answered_at"]) or _parse(row["created_at"])
        if seen and _now() - seen > timedelta(seconds=timeout):
            end_call(conn, user, row["id"], {}, reason_override="connection_lost", at=seen)
            closed.append(row["id"])
    return closed


def _minor_quiet_now(user: dict[str, Any]) -> bool:
    start, end = MINOR_QUIET_HOURS
    hour = _local(user).hour
    return hour >= start or hour < end


def _is_plus(user: dict[str, Any]) -> bool:
    from .core import is_plus
    return is_plus(user)


def call_row(conn: sqlite3.Connection, user: dict[str, Any], session_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM call_sessions WHERE id=? AND user_id=?",
                       (session_id, user["id"])).fetchone()
    if not row:
        raise ApiError(404, "NOT_FOUND", "Call not found.")
    return row


def session_json(row: dict[str, Any], *, detail: bool = False) -> dict[str, Any]:
    receipt = None
    if row.get("receipt"):
        try:
            receipt = json.loads(row["receipt"])
        except (json.JSONDecodeError, TypeError):
            receipt = None
    out = {
        "id": row["id"],
        "direction": row["direction"],
        "status": row["status"],
        "ring_started_at": row["ring_started_at"],
        "answered_at": row.get("answered_at"),
        "billing_started_at": row.get("billing_started_at"),
        "ended_at": row.get("ended_at"),
        # T, A, S, B in the requirement's notation.
        "duration_seconds": int(row.get("duration_seconds") or 0),
        "voiced_seconds": int(row.get("voiced_seconds") or 0),
        "silence_seconds": int(row.get("silence_seconds") or 0),
        "billed_seconds": int(row.get("billed_seconds") or 0),
        # Silence is never billed now, so "forgiven" is simply all of it. The
        # key stays for older clients that read it.
        "silence_forgiven_seconds": int(row.get("silence_seconds") or 0),
        "quota_source": row.get("quota_source"),
        "end_reason": row.get("end_reason"),
        "trigger_id": row.get("trigger_id"),
        "safety_level": row.get("safety_level"),
        "unfinished_thread": row.get("unfinished_thread") or "",
        "billing_detail": json.loads(row.get("billing_detail") or "[]"),
        "cap_seconds": int(row.get("cap_seconds") or 0),
        "cap_basis": row.get("cap_basis") or "voiced",
        "receipt": receipt,
    }
    if detail:
        out["transcript"] = json.loads(row.get("transcript") or "[]")
    return out


def answer_call(conn: sqlite3.Connection, user: dict[str, Any], session_id: str) -> dict[str, Any]:
    """Pick up an inbound ring. R-4.4: the AI has a specific opener ready."""
    row = call_row(conn, user, session_id)
    if row["direction"] != "inbound":
        raise ApiError(409, "CONFLICT", "This call is already connected.")
    if row["status"] not in ("ringing",):
        raise ApiError(409, "CONFLICT", "This call is no longer ringing.")
    started = _parse(row["ring_started_at"])
    if started and _now() - started > timedelta(seconds=RING_TIMEOUT_SECONDS):
        _finish_missed(conn, user, row)
        raise ApiError(409, "CALL_MISSED", "The call ended. They left you a note.")
    conn.execute("UPDATE call_sessions SET status='active', answered_at=?, last_seen_at=? WHERE id=?",
                 (_iso(_now()), _iso(_now()), session_id))
    opener, used = _opener_for(conn, row, user, _companion(conn, user))
    _append_turn(conn, session_id, "assistant", opener, 0, memory_ids=used)
    return {"session": session_json(dict(call_row(conn, user, session_id))), "opener": opener}


def _opener_for(conn: sqlite3.Connection, row: Any, user: dict[str, Any],
                companion: Any = None) -> tuple[str, list[str]]:
    """The first line. R-4.4 forbids a bare "你好呀": it must be specific.

    If the user has confirmed a memory, the opener leads with it. A companion
    that calls you and then says something generic has answered the phone but
    not the question of why it dialled.
    """
    pk = locales.pack(user.get("locale"))
    key = f"{row['id']}:{row['trigger_id'] or ''}"

    memories: list[dict[str, Any]] = []
    if companion is not None:
        try:
            rows = conn.execute(
                "SELECT id,text FROM memories WHERE user_id=? AND status='confirmed'"
                " AND deleted_at IS NULL ORDER BY created_at DESC LIMIT 3",
                (user["id"],),
            ).fetchall()
            memories = [{"id": r["id"], "text": r["text"]} for r in rows]
        except sqlite3.Error:
            memories = []

    memory_lines = pk.get("call_memory_openers") or []
    if memories and memory_lines:
        pick = memories[_stable_hash(key) % len(memories)]
        text = _memory_clause(pick["text"])
        line = memory_lines[_stable_hash(key) % len(memory_lines)]
        return line.replace("{memory}", text), [pick["id"]]

    lines = pk.get("call_openers") or ["Hey — I was just thinking about that thing you said earlier."]
    return lines[_stable_hash(key) % len(lines)], []


def _memory_clause(text: str) -> str:
    """Make a stored memory safe to say in the middle of a spoken sentence."""
    cleaned = " ".join(str(text or "").split())
    # A memory is written as a standalone statement. Dropping the final period
    # keeps the opener from having two full stops in a row, which reads like a
    # bug when it is spoken aloud.
    cleaned = cleaned.rstrip(".。！!？? ")
    return cleaned[:120]


def _stable_hash(text: str) -> int:
    """`hash()` is salted per process; a call's first line must not change on
    a server restart, and the tests must see the same script every run."""
    import zlib
    return zlib.crc32(text.encode("utf-8")) & 0x7FFFFFFF


def _finish_missed(conn: sqlite3.Connection, user: dict[str, Any], row: Any) -> dict[str, Any]:
    conn.execute("UPDATE call_sessions SET status='missed', ended_at=?, end_reason='no_answer'"
                 " WHERE id=?", (_iso(_now()), row["id"]))
    note = None
    if voicemails_this_month(conn, user) < T3_PER_MONTH and row["trigger_id"]:
        note = _create_voicemail(conn, user, row["trigger_id"], "no_answer",
                                 session_id=row["id"])
    return {"session": session_json(dict(call_row(conn, user, row["id"]))),
            "voicemail": note}


def timeout_ring(conn: sqlite3.Connection, user: dict[str, Any], session_id: str) -> dict[str, Any]:
    row = call_row(conn, user, session_id)
    if row["status"] != "ringing":
        return {"session": session_json(dict(row)), "voicemail": None}
    return _finish_missed(conn, user, row)


def _create_voicemail(conn: sqlite3.Connection, user: dict[str, Any], trigger_id: str,
                      reason: str, session_id: str | None = None) -> dict[str, Any]:
    companion = _companion(conn, user)
    pk = locales.pack(user.get("locale"))
    scripts = pk.get("voicemail_scripts") or [
        "Hey, it's me. I know today sounded heavy. No need to call back — I'll be here tomorrow."]
    script = scripts[_stable_hash(trigger_id) % len(scripts)]
    vid = new_id("vml")
    conn.execute(
        "INSERT OR IGNORE INTO voicemails(id,user_id,companion_id,session_id,trigger_id,script,"
        "duration_ms,status,created_at,expires_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (vid, user["id"], companion["id"], session_id, trigger_id, script,
         min(18000, 9000 + len(script) * 40), "unread", _iso(_now()),
         _iso(_now() + timedelta(days=30))),
    )
    row = conn.execute("SELECT * FROM voicemails WHERE user_id=? AND trigger_id=?",
                       (user["id"], trigger_id)).fetchone()
    return voicemail_json(dict(row))


def voicemail_json(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"], "session_id": row.get("session_id"),
        "trigger_id": row["trigger_id"], "script": row["script"],
        "duration_ms": int(row.get("duration_ms") or 0),
        "status": row["status"], "created_at": row["created_at"],
        "expires_at": row.get("expires_at"), "max_seconds": VOICEMAIL_MAX_SECONDS,
    }


def _append_turn(conn: sqlite3.Connection, session_id: str, role: str, content_text: str,
                 at_ms: int, kind: str = "speech", *, audio_key: str | None = None,
                 duration_ms: int = 0, interrupted: bool = False,
                 memory_ids: list[str] | None = None, failed: bool = False) -> dict[str, Any]:
    tid = new_id("turn")
    conn.execute(
        "INSERT INTO call_turns(id,session_id,role,content,at_ms,kind,created_at,"
        "audio_key,duration_ms,interrupted,memory_ids,failed) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (tid, session_id, role, content_text, int(at_ms), kind, _iso(_now()),
         audio_key, int(duration_ms or 0), 1 if interrupted else 0,
         json.dumps(memory_ids or [], ensure_ascii=False), 1 if failed else 0),
    )
    return {"id": tid, "role": role, "content": content_text, "at_ms": int(at_ms),
            "kind": kind, "interrupted": bool(interrupted)}


def _level_for(xp: int) -> int:
    level = 1
    for item in content.LEVELS:
        if int(xp or 0) >= int(item["xp"]):
            level = int(item["level"])
    return level


def _call_context(conn: sqlite3.Connection, user: dict[str, Any],
                  companion: Any) -> dict[str, Any]:
    """What the companion is allowed to remember *while speaking*.

    A call is long, and a companion that forgets what was said ten minutes ago
    is not a companion. So the same confirmed memories the text chat uses are
    handed to the call, plus the last few messages, plus the relationship
    level — all of it scoped to this user, none of it from proposals.
    """
    try:
        mem_rows = conn.execute(
            "SELECT id,text,category,created_at FROM memories"
            " WHERE user_id=? AND status='confirmed' AND deleted_at IS NULL"
            " ORDER BY created_at DESC LIMIT 5", (user["id"],),
        ).fetchall()
    except sqlite3.Error:
        mem_rows = []
    memories = [{"id": r["id"], "text": r["text"], "category": r["category"]} for r in mem_rows]

    try:
        hist_rows = conn.execute(
            "SELECT role, content FROM messages WHERE user_id=? AND companion_id=?"
            " ORDER BY created_at DESC LIMIT 6",
            (user["id"], companion["id"]),
        ).fetchall()
    except sqlite3.Error:
        hist_rows = []
    history = [{"role": r["role"], "content": r["content"][:400]} for r in reversed(hist_rows)]

    xp = 0
    row = conn.execute("SELECT xp FROM users WHERE id=?", (user["id"],)).fetchone()
    if row:
        xp = int(row["xp"] or 0)

    settings = conn.execute("SELECT * FROM voice_settings WHERE user_id=?",
                            (user["id"],)).fetchone()
    retrieval = bool(settings["captions_enabled"]) if settings else False

    return {"memories": memories, "history": history, "level": _level_for(xp),
            "retrieval_enabled": retrieval}


def say(conn: sqlite3.Connection, user: dict[str, Any], session_id: str,
        payload: dict[str, Any]) -> dict[str, Any]:
    """One turn of the live call: store what the user said, reply, bill.

    This is the whole in-call loop, kept server-side so the quota, the safety
    check and the transcript cannot be skipped by a modified client.

    The user's side may arrive as text (typed, or produced by speech
    recognition on the device) and optionally as a clip. Keeping the clip is
    what makes "I said something and it did not hear me" an honest state rather
    than a lost sentence.
    """
    row = call_row(conn, user, session_id)
    if row["status"] != "active":
        raise ApiError(409, "CONFLICT", "This call has ended.")
    # A turn is proof of life and, if nothing had started the billing clock
    # yet, the first moment there was certainly something to hear.
    touch(conn, row, voiced_ms=payload.get("voiced_ms"), audio_started=True)
    row = call_row(conn, user, session_id)
    text = str(payload.get("text") or "").strip()
    at_ms = int(payload.get("at_ms") or 0)
    silence = int(payload.get("silence_ms") or 0)
    interrupted = bool(payload.get("interrupted"))
    spoken_ms = int(payload.get("duration_ms") or 0)
    spoke = bool(text)

    audio_key = None
    clip = payload.get("audio")
    if isinstance(clip, str) and clip:
        audio_key = _store_base64_audio(user, clip, str(payload.get("mime") or "audio/webm"))

    if spoke:
        verdict = mock_ai.classify(text)
        if verdict["blocked"]:
            conn.execute("UPDATE call_sessions SET safety_level=? WHERE id=?",
                         (verdict["level"], session_id))
            safety = mock_ai.crisis_reply(verdict["category"], user.get("region"),
                                          user.get("locale"))
            reply = safety["reply_text"]
            _append_turn(conn, session_id, "user", text, at_ms, audio_key=audio_key,
                         duration_ms=spoken_ms)
            _append_turn(conn, session_id, "assistant", reply, at_ms, "system")
            return {"reply": reply, "blocked": True, "resources": safety.get("resources", []),
                    "safety_level": verdict["level"], "memory_used": [],
                    "session": session_json(dict(call_row(conn, user, session_id)))}
        companion = _companion(conn, user)
        ctx = _call_context(conn, user, companion)
        try:
            result = reply_engine.compose(
                user_text=text, name=companion["name"],
                traits=json.loads(companion["traits"] or "[]"),
                relationship_type=companion["relationship_type"],
                level=ctx["level"], memories=ctx["memories"],
                retrieval_enabled=True, history=ctx["history"],
                region=user.get("region"), locale=user.get("locale"), mode="call",
            )
        except Exception:  # model or provider failure
            # The user's words are kept, the turn is marked failed and its
            # seconds are taken out of the bill. Raising would roll this whole
            # transaction back and lose the very record that proves it failed.
            _append_turn(conn, session_id, "user", text, at_ms, audio_key=audio_key,
                         duration_ms=spoken_ms, failed=True)
            conn.execute("UPDATE call_sessions SET failed_turns=failed_turns+1 WHERE id=?",
                         (session_id,))
            pk = locales.pack(user.get("locale"))
            fallback = pk.get("call_turn_failed") or "Sorry — I lost that. Could you say it again?"
            return {"reply": fallback, "blocked": False, "failed": True, "memory_used": [],
                    "session": session_json(dict(call_row(conn, user, session_id)))}
        reply = _voice_safe(result["reply_text"])
        used = [m["id"] for m in ctx["memories"] if m["text"] and m["text"][:24] in reply]
        _append_turn(conn, session_id, "user", text, at_ms, audio_key=audio_key,
                     duration_ms=spoken_ms)
    else:
        reply = _silence_nudge(conn, user, row, silence)
        used = []
        _append_turn(conn, session_id, "assistant", reply, at_ms, "nudge")

    if spoke:
        _append_turn(conn, session_id, "assistant", reply, at_ms,
                     interrupted=interrupted, memory_ids=used)
    return {"reply": reply, "blocked": False, "memory_used": used,
            "session": session_json(dict(call_row(conn, user, session_id)))}


def _store_base64_audio(user: dict[str, Any], clip: str, mime: str) -> str | None:
    """Accept either a bare base64 body or a data URL, store it, return the key.

    Oversize or malformed clips are dropped rather than failing the turn: a
    call that cannot keep the audio should still keep the words.
    """
    raw = clip
    if clip.startswith("data:"):
        head, _, raw = clip.partition(",")
        if ";base64" not in head:
            return None
        mime = head[5:].split(";")[0] or mime
    try:
        data = base64.b64decode(raw, validate=False)
    except (binascii.Error, ValueError):
        return None
    if not data:
        return None
    try:
        return audio_store.save(user["id"], data, mime)["key"]
    except ValueError:
        return None


def _voice_safe(text: str) -> str:
    """R-4.4: strip action/emotion stage directions like `*she smiles*`."""
    import re
    cleaned = re.sub(r"\*[^*]{0,80}\*", "", text)
    cleaned = re.sub(r"（[^）]{0,40}）|\([^)]{0,40}\)", "", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip() or text


def _silence_nudge(conn: sqlite3.Connection, user: dict[str, Any], row: Any,
                   silence_ms: int) -> str:
    """3s / 8s / 15s ladder, then ask-and-hang-up at 60s (R-4.4)."""
    seconds = silence_ms // 1000
    pk = locales.pack(user.get("locale"))
    ladder = pk.get("call_silence") or [
        "I'm still here.",
        "Take your time. Want to keep going, or stop for now?",
        "I'll let you go in a moment — we can pick this up later.",
    ]
    if seconds < 3:
        return ladder[0]
    if seconds < 8:
        return ladder[1]
    return ladder[2]


# ----------------------------------------------------------- live billing
# v2.3: a call is billed on voiced seconds. The server owns the clock; the
# client reports how many seconds had sound, and that report is clamped to the
# server's elapsed time as it arrives and floored, at the end, by what the
# server itself knows the companion said.

def touch(conn: sqlite3.Connection, row: Any, *, voiced_ms: Any = None,
          audio_started: bool = False) -> None:
    """Record a sign of life; start the billing clock on the first utterance."""
    now = _now()
    sets: dict[str, Any] = {"last_seen_at": _iso(now)}
    start = _parse(row["billing_started_at"])
    if start is None and audio_started:
        answered = _parse(row["answered_at"]) or now
        start = max(answered, now)
        sets["billing_started_at"] = _iso(start)
    if voiced_ms is not None and start is not None:
        try:
            reported = max(0, int(voiced_ms))
        except (TypeError, ValueError):
            reported = 0
        allowed = max(0, int((now - start).total_seconds() * 1000))
        current = int(row["voiced_ms"] or 0)
        # Monotonic, and never more sound than there was time.
        sets["voiced_ms"] = max(current, min(reported, allowed))
    cols = ", ".join(f"{k}=?" for k in sets)
    conn.execute(f"UPDATE call_sessions SET {cols} WHERE id=?", (*sets.values(), row["id"]))


def _billing_start(conn: sqlite3.Connection, row: Any) -> datetime | None:
    start = _parse(row["billing_started_at"])
    if start is None:
        # The client never said sound had started (an old client, or one that
        # crashed before the first word). Start a few seconds after the answer
        # rather than never, so an opener cannot be fetched for free in a loop.
        answered = _parse(row["answered_at"])
        if answered is None:
            return None
        start = answered + timedelta(seconds=int(billing.get("connect_grace_seconds", conn)))
    return start


def _speech_floor(conn: sqlite3.Connection, session_id: str) -> tuple[float, float]:
    """(seconds the companion certainly spoke, seconds of failed user turns)."""
    rows = conn.execute("SELECT role, content, kind, interrupted, failed, duration_ms"
                        " FROM call_turns WHERE session_id=?", (session_id,)).fetchall()
    spoken = 0.0
    failed = 0.0
    for r in rows:
        if r["role"] == "assistant" and not r["interrupted"] and r["kind"] != "system":
            spoken += billing.speech_floor_seconds(r["content"], conn)
        if r["role"] == "user" and r["failed"]:
            failed += int(r["duration_ms"] or 0) / 1000.0
    return spoken, failed


def _measure(conn: sqlite3.Connection, user: dict[str, Any], row: Any,
             end_at: datetime) -> dict[str, Any]:
    """T, A, S and B for a call as of `end_at`, without writing anything."""
    start = _billing_start(conn, row)
    total = 0
    if start is not None and end_at > start:
        total = int((end_at - start).total_seconds())
    basis = row["cap_basis"] or "voiced"
    cap = int(row["cap_seconds"] or 0)
    over_cap = 0
    if basis == "wall" and cap and total > cap:
        # Minor mode: five minutes of wall time, full stop.
        total = cap
    floor, failed = _speech_floor(conn, row["id"])
    reported = int(row["voiced_ms"] or 0) / 1000.0
    voiced = min(float(total), max(reported, floor))
    voiced = max(0.0, voiced - failed)
    if basis == "voiced" and cap and voiced > cap:
        # Adults are capped on voiced time; anything past the cap is not billed.
        over_cap = int(voiced - cap)
        voiced = float(cap)
    bill = billing.compute_bill(total, int(math.floor(voiced)),
                                min_seconds=int(billing.get("bill_min_seconds", conn)))
    return {**bill, "failed_seconds": int(failed), "over_cap_seconds": over_cap,
            "cap_seconds": cap, "cap_basis": basis}


def _is_safety(row: Any) -> bool:
    return (row["safety_level"] or "") in ("S2", "S3")


def live_status(conn: sqlite3.Connection, user: dict[str, Any], session_id: str) -> dict[str, Any]:
    """What the call screen needs every few seconds: effective time, what is
    left, whether to start wrapping up, and whether the call must end now."""
    row = call_row(conn, user, session_id)
    if row["status"] != "active":
        return {"status": row["status"], "ended": True,
                "session": session_json(dict(row), detail=False)}
    m = _measure(conn, user, row, _now())
    free_call = row["quota_source"] == "gift" or _is_safety(row)
    left = billing.balances(conn, user)["seconds_left"]
    grace = int(billing.get("overdraft_seconds", conn)) if billing.get("switch_overdraft_grace", conn) else 0
    cap = m["cap_seconds"]
    basis = m["cap_basis"]
    used_for_cap = m["total"] if basis == "wall" else m["voiced"]
    to_cap = max(0, cap - used_for_cap) if cap else None
    to_quota = None if free_call else max(0, left + grace - m["billed"])
    candidates = [x for x in (to_cap, to_quota) if x is not None]
    ends_in = min(candidates) if candidates else None
    warn_ratio = float(billing.get("warn_ratio", conn))
    near_cap = bool(cap) and to_cap is not None and to_cap <= max(30, int(cap * warn_ratio))
    near_quota = to_quota is not None and (
        left - m["billed"] <= max(30, int(left * warn_ratio)) or left <= 60)
    must_end = ends_in is not None and ends_in <= 0
    reason = None
    if must_end:
        if to_cap is not None and to_cap <= 0:
            reason = "minor_cap" if basis == "wall" else "soft_cap"
        else:
            reason = "quota"
    return {
        "status": "active", "ended": False,
        "total_seconds": m["total"], "voiced_seconds": m["voiced"],
        "silence_seconds": m["silence"], "billable_seconds": m["billed"],
        "seconds_left": left, "seconds_left_after_call": max(0, left - m["billed"]),
        "cap_seconds": cap, "cap_basis": basis, "hard_cap": basis == "wall",
        "ends_in_seconds": ends_in,
        "should_warn": bool(near_cap or near_quota),
        "near_soft_cap": near_cap, "near_quota": near_quota,
        "must_end": must_end, "end_reason": reason,
        "pack_purchasable": (not free_call) and billing.pack_gate(conn, user)["allowed"],
        "free_call": free_call,
    }


def heartbeat(conn: sqlite3.Connection, user: dict[str, Any], session_id: str,
              payload: dict[str, Any]) -> dict[str, Any]:
    """Sent every ~10 s by the call screen. Keeps the line alive, carries the
    client's voiced time, and is where the server ends a call that has reached
    its cap or run out of minutes — the client does not get to decide that."""
    row = call_row(conn, user, session_id)
    if row["status"] != "active":
        return {"ended": True, "session": session_json(dict(row), detail=True),
                "receipt": json.loads(row["receipt"]) if row["receipt"] else None}
    touch(conn, row, voiced_ms=payload.get("voiced_ms"),
          audio_started=bool(payload.get("audio_started")))
    status = live_status(conn, user, session_id)
    if status["must_end"]:
        result = end_call(conn, user, session_id, {}, reason_override=status["end_reason"])
        return {"ended": True, "end_reason": status["end_reason"], **result}
    return status


def warn_threshold(conn: sqlite3.Connection, user: dict[str, Any],
                   session_id: str) -> dict[str, Any]:
    """Kept for the warning route: the same numbers as the heartbeat."""
    status = live_status(conn, user, session_id)
    return {"seconds_left": status.get("seconds_left", 0),
            "should_warn": status.get("should_warn", False),
            "near_soft_cap": status.get("near_soft_cap", False),
            "near_quota": status.get("near_quota", False),
            "soft_cap_seconds": status.get("cap_seconds", 0),
            "ends_in_seconds": status.get("ends_in_seconds"),
            "hard_cutoff": status.get("hard_cap", False),
            "pack_purchasable": status.get("pack_purchasable", False)}


def end_call(conn: sqlite3.Connection, user: dict[str, Any], session_id: str,
             payload: dict[str, Any], *, reason_override: str | None = None,
             at: datetime | None = None) -> dict[str, Any]:
    """Close the call and settle it, once.

    B = min(max(A, 10), T), deducted gift → free → carry → plan → pack. A
    repeated end returns the receipt frozen the first time, so a retry after a
    network error can never charge twice. Measuring, deducting and writing the
    receipt all happen in the caller's single transaction: if any of it fails,
    none of it happened.
    """
    row = call_row(conn, user, session_id)
    if row["status"] in ("ended", "missed", "failed"):
        return {"session": session_json(dict(row), detail=True),
                "voicemail": None, "already": True,
                "receipt": json.loads(row["receipt"]) if row["receipt"] else None,
                "quota": quota_payload(conn, user)}

    end_at = at or _now()
    if at is None:
        # The final report of voiced time, clamped like every other report.
        touch(conn, row, voiced_ms=payload.get("voiced_ms"))
        row = call_row(conn, user, session_id)
    reason = reason_override or str(payload.get("end_reason") or "user_ended")
    m = _measure(conn, user, row, end_at)
    flags: list[str] = []
    if reason == "connection_lost":
        flags.append("connection_lost")
    if int(row["failed_turns"] or 0):
        flags.append("failed_turns_not_billed")
    if m["over_cap_seconds"]:
        flags.append("over_cap_not_billed")

    billed = m["billed"]
    deducted = 0
    breakdown: list[dict[str, Any]] = []
    if _is_safety(row):
        # A call that reached a crisis response costs nothing, all of it.
        flags.append("safety_free")
        billed = 0
    elif row["quota_source"] == "gift":
        # The companion's first call: free, and nothing is deducted (R-4.1).
        flags.append("gift_call")
        breakdown = [{"source": "gift_call", "seconds": billed}] if billed else []
    elif billed > 0:
        spent = billing.spend(conn, user, billed)
        breakdown = spent["breakdown"]
        deducted = spent["deducted_seconds"]
        if spent["forgiven_seconds"]:
            flags.append("overdraft_forgiven")

    receipt = {
        "total_seconds": m["total"], "voiced_seconds": m["voiced"],
        "silence_seconds": m["silence"], "billed_seconds": billed,
        "deducted_seconds": deducted, "breakdown": breakdown,
        "failed_turns": int(row["failed_turns"] or 0),
        "failed_seconds_not_billed": m["failed_seconds"],
        "over_cap_seconds_not_billed": m["over_cap_seconds"],
        "flags": flags, "end_reason": reason,
        "month": billing.month_key(user, end_at),
        "cap_seconds": m["cap_seconds"], "cap_basis": m["cap_basis"],
    }
    conn.execute(
        "UPDATE call_sessions SET status='ended', ended_at=?, duration_seconds=?,"
        " voiced_seconds=?, silence_seconds=?, billed_seconds=?, end_reason=?,"
        " billing_detail=?, receipt=? WHERE id=?",
        (_iso(end_at), m["total"], m["voiced"], m["silence"], billed, reason,
         json.dumps(breakdown), json.dumps(receipt, ensure_ascii=False), session_id),
    )
    billing.track(conn, user["id"], "call_billed", {
        "session_id": session_id, "total": m["total"], "voiced": m["voiced"],
        "silence": m["silence"], "billed": billed, "reason": reason,
        "tier": billing.tier_of(user)})
    thread = str(payload.get("unfinished_thread") or row["unfinished_thread"] or "")
    duration = m["total"]
    turns = conn.execute("SELECT * FROM call_turns WHERE session_id=? ORDER BY at_ms, created_at",
                         (session_id,)).fetchall()
    transcript = [{"role": r["role"], "content": r["content"], "at_ms": r["at_ms"],
                   "kind": r["kind"]} for r in turns]
    conn.execute("UPDATE call_sessions SET transcript=? WHERE id=?",
                 (json.dumps(transcript, ensure_ascii=False), session_id))

    # R-4.4: an ending must leave one unfinished thread, recapped by a T4 note
    # within 24h. If the caller did not supply one, derive it from the last
    # user turn so the promise is never silently dropped.
    voicemail = None
    if duration >= 60 and not thread:
        last_user = next((x for x in reversed(transcript) if x["role"] == "user"), None)
        thread = last_user["content"][:160] if last_user else ""
        if thread:
            conn.execute("UPDATE call_sessions SET unfinished_thread=? WHERE id=?",
                         (thread, session_id))

    note = _post_call_note(conn, user, session_id, thread)
    return {"session": session_json(dict(call_row(conn, user, session_id)), detail=True),
            "voicemail": voicemail, "voice_note": note,
            "quota": quota_payload(conn, user), "receipt": receipt}




def _post_call_note(conn: sqlite3.Connection, user: dict[str, Any], session_id: str,
                    thread: str) -> dict[str, Any] | None:
    """Turn the unfinished thread into a T4 note queued in the chat."""
    if not thread:
        return None
    companion = _companion(conn, user)
    conv = conn.execute(
        "SELECT * FROM conversations WHERE user_id=? AND companion_id=? ORDER BY created_at DESC LIMIT 1",
        (user["id"], companion["id"]),
    ).fetchone()
    if not conv:
        return None
    text = f"{thread}"
    mid = new_id("msg")
    pk = locales.pack(user.get("locale"))
    prefix = pk.get("post_call_prefix") or "About before — "
    line = prefix + text
    conn.execute(
        "INSERT INTO messages(id,conversation_id,user_id,role,content,status,created_at)"
        " VALUES (?,?,?,'assistant',?,'completed',?)",
        (mid, conv["id"], user["id"], line, _iso(_now())),
    )

    # It is a *voice* note, so it has to have a voice. The old build wrote
    # mime='audio/mock' with no audio at all: the bubble could not play and the
    # chat did not even render it. Render with the caller's own voice profile.
    audio_key = None
    audio_bytes = 0
    mime = "audio/wav"
    duration_ms = 12000
    try:
        raw_profile = companion["voice_profile"] if "voice_profile" in companion.keys() else None
        profile = voice_engine.normalise_profile(
            _load_json(raw_profile),
            json.loads(companion["traits"] or "[]"), user.get("locale") or "en")
        data, mime = voice_engine.synthesize(line, profile["voice_id"],
                                             profile["rate"], profile["pitch"])
        stored = audio_store.save(user["id"], data, mime)
        audio_key = stored["key"]
        audio_bytes = stored["bytes"]
        duration_ms = int(max(0.5, len(text) * 0.075) * 1000)
    except (voice_engine.VoiceEngineError, ValueError, KeyError):
        # No engine, or the bytes were refused: keep the words and let the
        # bubble fall back to the transcript rather than to a dead player.
        audio_key = None
        mime = "text/plain"

    nid = new_id("vn")
    conn.execute(
        "INSERT INTO voice_notes(id,user_id,conversation_id,message_id,direction,duration_ms,"
        "mime,audio,transcript,created_at,expires_at,audio_key,audio_bytes)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (nid, user["id"], conv["id"], mid, "assistant", duration_ms, mime, None,
         text, _iso(_now()), _iso(_now() + timedelta(days=30)), audio_key, audio_bytes),
    )
    return {"id": nid, "message_id": mid, "transcript": text,
            "has_audio": bool(audio_key), "duration_ms": duration_ms}


def _load_json(raw: Any) -> Any:
    if isinstance(raw, str) and raw:
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return None
    return raw


# ------------------------------------------------------------- voice notes

def create_note(conn: sqlite3.Connection, user: dict[str, Any],
                payload: dict[str, Any]) -> dict[str, Any]:
    """T4: a user voice message. Transcription is best-effort; audio is kept.

    The clip goes to disk (`audio_store`), the row keeps a key and the waveform
    peaks. Peaks are computed by the client while it still has the samples in
    memory — the chat list can then draw a real waveform without decoding any
    audio, which is the difference between a voice note and a grey bar.
    """
    duration_ms = int(payload.get("duration_ms") or 0)
    if duration_ms <= 0 or duration_ms > 300000:
        raise ApiError(400, "VALIDATION_ERROR", "Voice notes must be between 1s and 5 minutes.")
    conversation_id = payload.get("conversation_id")
    conv = conn.execute("SELECT * FROM conversations WHERE id=? AND user_id=?",
                        (conversation_id, user["id"])).fetchone()
    if not conv:
        raise ApiError(404, "NOT_FOUND", "Conversation not found.")

    audio_key = None
    audio_bytes = 0
    legacy_audio = None
    raw_audio = payload.get("audio")
    if isinstance(raw_audio, str) and raw_audio:
        try:
            stored = _store_base64_audio(user, raw_audio,
                                         str(payload.get("mime") or "audio/webm"))
        except ApiError:
            stored = None
        if stored:
            audio_key = stored
            audio_bytes = len(raw_audio) * 3 // 4
        elif len(raw_audio) > 4_000_000:
            raise ApiError(413, "AUDIO_TOO_LARGE", "That recording is too large to keep.")
        else:
            # Unparseable but small: keep the legacy path rather than losing it.
            legacy_audio = raw_audio

    peaks = payload.get("peaks")
    if not isinstance(peaks, list):
        peaks = []
    peaks = [round(float(p), 3) for p in peaks[:64] if isinstance(p, (int, float))]

    transcript = str(payload.get("transcript") or "").strip()
    if not transcript and payload.get("client_transcript"):
        transcript = str(payload.get("client_transcript") or "").strip()
    message_id = payload.get("message_id")
    if message_id:
        # The chat renders a voice bubble *instead of* the text bubble, so the
        # note has to point at the message it replaces — otherwise every voice
        # note would render twice (once as text, once as audio) or not at all.
        msg = conn.execute("SELECT id FROM messages WHERE id=? AND user_id=?",
                           (message_id, user["id"])).fetchone()
        if not msg:
            raise ApiError(404, "NOT_FOUND", "Message not found.")
    nid = new_id("vn")
    conn.execute(
        "INSERT INTO voice_notes(id,user_id,conversation_id,message_id,direction,duration_ms,"
        "mime,audio,transcript,created_at,expires_at,audio_key,audio_bytes,peaks)"
        " VALUES (?,?,?,?,'user',?,?,?,?,?,?,?,?,?)",
        (nid, user["id"], conversation_id, message_id, duration_ms,
         str(payload.get("mime") or "audio/webm")[:60], legacy_audio, transcript,
         _iso(_now()), _iso(_now() + timedelta(days=30)), audio_key, audio_bytes,
         json.dumps(peaks)),
    )
    row = conn.execute("SELECT * FROM voice_notes WHERE id=?", (nid,)).fetchone()
    return note_json(dict(row))


def link_note(conn: sqlite3.Connection, user: dict[str, Any], note_id: str,
              message_id: str) -> None:
    """Attach a note to the message it stands in for, after the message exists.

    The bubble is drawn from the message row, so this is what makes the audio
    appear inside the thread rather than beside it.
    """
    conn.execute("UPDATE voice_notes SET message_id=? WHERE id=? AND user_id=?",
                 (message_id, note_id, user["id"]))


def _peaks_of(row: dict[str, Any]) -> list[float]:
    try:
        value = json.loads(row.get("peaks") or "[]")
        return [float(x) for x in value][:64] if isinstance(value, list) else []
    except (json.JSONDecodeError, TypeError, ValueError):
        return []


def note_json(row: dict[str, Any], *, with_audio: bool = False) -> dict[str, Any]:
    out = {
        "id": row["id"], "conversation_id": row.get("conversation_id"),
        "message_id": row.get("message_id"), "direction": row["direction"],
        "duration_ms": int(row.get("duration_ms") or 0), "mime": row.get("mime"),
        "transcript": row.get("transcript") or "", "created_at": row["created_at"],
        "deleted": bool(row.get("deleted_at")),
        "peaks": _peaks_of(row),
        "bytes": int(row.get("audio_bytes") or 0),
        "has_audio": bool(row.get("audio_key") or row.get("audio")),
    }
    if with_audio:
        out["audio"] = row.get("audio")
    return out


def list_notes(conn: sqlite3.Connection, user: dict[str, Any],
               conversation_id: str | None = None) -> list[dict[str, Any]]:
    if conversation_id:
        rows = conn.execute(
            "SELECT * FROM voice_notes WHERE user_id=? AND conversation_id=? AND deleted_at IS NULL"
            " ORDER BY created_at DESC LIMIT 50", (user["id"], conversation_id),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM voice_notes WHERE user_id=? AND deleted_at IS NULL"
            " ORDER BY created_at DESC LIMIT 50", (user["id"],),
        ).fetchall()
    return [note_json(dict(r)) for r in rows]


def note_audio(conn: sqlite3.Connection, user: dict[str, Any], note_id: str) -> dict[str, Any]:
    """The recording itself, for playback.

    New rows read from disk; rows written before v2.2 still carry a data URL in
    the `audio` column and are returned as they are. Both shapes reach the
    client through one route, so nothing had to be migrated.
    """
    row = conn.execute(
        "SELECT audio, mime, deleted_at, audio_key FROM voice_notes WHERE id=? AND user_id=?",
        (note_id, user["id"]),
    ).fetchone()
    if not row or row["deleted_at"]:
        raise ApiError(404, "NOT_FOUND", "Voice note not found.")
    mime = row["mime"] or "audio/webm"
    if row["audio_key"]:
        data = audio_store.open_bytes(row["audio_key"])
        if data is None:
            raise ApiError(404, "NOT_FOUND", "This note has no audio.")
        return {"id": note_id, "mime": mime, "audio_bytes": data, "encoding": "binary"}
    if not row["audio"]:
        raise ApiError(404, "NOT_FOUND", "This note has no audio.")
    return {"id": note_id, "mime": mime, "audio": row["audio"], "encoding": "data-url"}


def delete_note(conn: sqlite3.Connection, user: dict[str, Any], note_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM voice_notes WHERE id=? AND user_id=?",
                       (note_id, user["id"])).fetchone()
    if not row:
        raise ApiError(404, "NOT_FOUND", "Voice note not found.")
    if row["audio_key"]:
        audio_store.delete(row["audio_key"])
    conn.execute(
        "UPDATE voice_notes SET deleted_at=?, audio=NULL, audio_key=NULL, audio_bytes=0 WHERE id=?",
        (_iso(_now()), note_id))
    return {"id": note_id, "deleted": True}


def sweep_expired(conn: sqlite3.Connection, user: dict[str, Any] | None = None) -> dict[str, int]:
    """Delete the audio of expired notes. Rows stay; the words stay.

    Nothing did this before, so `expires_at` was decoration and a user who
    asked for 30-day retention kept everything forever. Cheap to run on every
    voice-screen load: the index makes it a scan of a handful of rows.
    """
    sql = ("SELECT id, audio_key, audio FROM voice_notes"
           " WHERE deleted_at IS NULL AND expires_at IS NOT NULL AND expires_at < ?")
    params: list[Any] = [_iso(_now())]
    if user is not None:
        sql += " AND user_id=?"
        params.append(user["id"])
    rows = conn.execute(sql, params).fetchall()
    removed = 0
    for row in rows:
        if row["audio_key"]:
            audio_store.delete(row["audio_key"])
            removed += 1
        conn.execute(
            "UPDATE voice_notes SET audio_key=NULL, audio=NULL, audio_bytes=0, deleted_at=?"
            " WHERE id=?", (_iso(_now()), row["id"]))
    return {"expired": len(rows), "audio_removed": removed}


# -------------------------------------------------------------- transcripts

def list_calls(conn: sqlite3.Connection, user: dict[str, Any], limit: int = 30) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM call_sessions WHERE user_id=? AND status IN ('ended','missed','failed')"
        " ORDER BY created_at DESC LIMIT ?", (user["id"], limit),
    ).fetchall()
    return [session_json(dict(r)) for r in rows]


def call_detail(conn: sqlite3.Connection, user: dict[str, Any], session_id: str) -> dict[str, Any]:
    row = call_row(conn, user, session_id)
    settings = settings_row(conn, user["id"])
    data = session_json(dict(row), detail=bool(settings["transcript_archive"]))
    data["quota"] = quota_payload(conn, user, _is_plus(user))
    data["transcript_archived"] = bool(settings["transcript_archive"])
    data["recording_days_kept"] = 7
    return data


def delete_transcript(conn: sqlite3.Connection, user: dict[str, Any],
                      session_id: str) -> dict[str, Any]:
    row = call_row(conn, user, session_id)
    conn.execute("UPDATE call_sessions SET transcript='[]' WHERE id=?", (row["id"],))
    return {"id": session_id, "transcript": []}


# ------------------------------------------------------------ voicemail API

def list_voicemails(conn: sqlite3.Connection, user: dict[str, Any]) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM voicemails WHERE user_id=? ORDER BY created_at DESC LIMIT 20",
        (user["id"],),
    ).fetchall()
    return [voicemail_json(dict(r)) for r in rows]


def mark_voicemail(conn: sqlite3.Connection, user: dict[str, Any], vid: str,
                   status: str) -> dict[str, Any]:
    if status not in ("heard", "replied"):
        raise ApiError(400, "VALIDATION_ERROR", "Unknown voicemail status.")
    row = conn.execute("SELECT * FROM voicemails WHERE id=? AND user_id=?",
                       (vid, user["id"])).fetchone()
    if not row:
        raise ApiError(404, "NOT_FOUND", "Voicemail not found.")
    conn.execute("UPDATE voicemails SET status=? WHERE id=?", (status, vid))
    row = conn.execute("SELECT * FROM voicemails WHERE id=?", (vid,)).fetchone()
    return voicemail_json(dict(row))