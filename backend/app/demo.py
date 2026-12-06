"""Public demo mode: anyone can open the link and get their own throwaway account.

Serving the same instance to strangers changes three things that are fine on
localhost and are not fine on the open internet:

1. **Accounts pile up.** Registration has no cost, so a visitor (or a script)
   can mint accounts until the disk fills. Guests therefore expire, and the
   number of live guests is capped.
2. **Every request is from "somebody else".** Localhost dev never needed rate
   limits; a public URL does. The limits live here, not in a proxy, because a
   quick tunnel gives us no configurable edge.
3. **`request.client.host` is the tunnel, not the visitor.** Behind cloudflared
   every request arrives from 127.0.0.1, so a per-IP limit keyed on that would
   be one global limit. `client_ip()` honours the forwarded headers only when
   `WITHYOU_TRUST_PROXY=1`, so a bare deployment cannot be spoofed by a header.

Nothing here is a security boundary for real users — guest accounts are marked
`is_guest` and are purged on a timer. A real deployment would put auth, quota
and abuse handling in front of an identity service instead.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from collections import defaultdict, deque
from typing import Any

from . import content, locales
from .core import connect, ensure_memory_settings, new_id, now_iso

DEMO_MODE = os.environ.get("WITHYOU_DEMO", "0") == "1"
TRUST_PROXY = os.environ.get("WITHYOU_TRUST_PROXY", "0") == "1"

# A guest account is disposable by design: long enough for a real session,
# short enough that the instance stays roughly the size of its traffic.
GUEST_TTL_HOURS = int(os.environ.get("WITHYOU_GUEST_TTL_HOURS", "12"))
MAX_GUESTS = int(os.environ.get("WITHYOU_MAX_GUESTS", "400"))

# Same story for uploaded audio: 30 days is the promise to a real user, but a
# guest never comes back, so their files go with the account.
GONE_AFTER = f"-{GUEST_TTL_HOURS} hours"

_GUEST_EMAIL = "guest+{token}@demo.withyou.local"
_NAME_POOL = ["Mia", "Noor", "Iris", "Sora", "Lena", "June", "Ava", "Nina", "Rae", "Yuna"]
_TRAIT_POOL = [
    ["Warm", "Curious", "Calm"],
    ["Playful", "Witty"],
    ["Gentle", "Dreamy"],
    ["Grounded", "Direct"],
    ["Encouraging", "Curious"],
]


# --------------------------------------------------------------- rate limits

_lock = threading.Lock()
_hits: dict[str, deque[float]] = defaultdict(deque)


def client_ip(request: Any) -> str:
    """Best-effort caller address.

    Forwarded headers are only believed when the deployment says a proxy is in
    front of it. Trusting them unconditionally would let anyone reset their own
    quota by sending a header, which is worse than having no limit at all.
    """
    if TRUST_PROXY:
        for header in ("cf-connecting-ip", "x-forwarded-for", "x-real-ip"):
            raw = request.headers.get(header)
            if raw:
                return raw.split(",")[0].strip()
    client = getattr(request, "client", None)
    return getattr(client, "host", "") or "unknown"


def allow(key: str, limit: int, window_seconds: float) -> bool:
    """Sliding-window limiter. In-process only — a single uvicorn worker.

    Deliberately not distributed: the demo is one process, and a shared store
    for it would be more moving parts than the thing being protected.
    """
    now = time.monotonic()
    with _lock:
        bucket = _hits[key]
        cutoff = now - window_seconds
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            return False
        bucket.append(now)
        return True


def reset_limits() -> None:
    """Tests call this; a live instance never does."""
    with _lock:
        _hits.clear()


# ------------------------------------------------------------------- guests

def _voice_profile(traits: list[str]) -> str:
    preset = content.VOICE_PRESETS.get(traits[0] if traits else "Warm",
                                       content.VOICE_PRESETS["Warm"])
    return json.dumps({"voice_id": "", "rate": preset["rate"],
                       "pitch": preset["pitch"], "style": preset["style"]})


def guest_count(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) AS n FROM users WHERE is_guest=1 AND status='active'"
                       ).fetchone()
    return int(row["n"]) if row else 0


def create_guest(conn: sqlite3.Connection, locale: str = "en") -> dict[str, Any]:
    """A working companion, not an empty shell.

    A stranger who lands on "create your companion" and has to pick a name
    before writing a single word never sees the product. The guest arrives with
    a companion, two memories and a short conversation, so the first screen is
    already alive — and every one of those is theirs alone.
    """
    from .core import hash_password  # local: keeps this module importable in tests

    token = os.urandom(8).hex()
    uid = new_id("usr")
    name_idx = int(token, 16) % len(_NAME_POOL)
    traits = _TRAIT_POOL[name_idx % len(_TRAIT_POOL)]
    partner = _NAME_POOL[name_idx]

    conn.execute(
        "INSERT INTO users(id,email,password_hash,display_name,created_at,age_verified,region,"
        "xp,lumen,onboarded,locale,tz_offset_minutes,is_guest) VALUES (?,?,?,?,?,1,?,?,?,1,?,0,1)",
        (uid, _GUEST_EMAIL.format(token=token), hash_password(os.urandom(16).hex()),
         "Guest", now_iso(), "US", 40, 20, locale),
    )
    ensure_memory_settings(conn, uid)

    cid = new_id("cmp")
    conn.execute(
        "INSERT INTO companions(id,user_id,name,traits,relationship_type,energy,intent,"
        "wardrobe_item,room_id,version,created_at,voice_profile)"
        " VALUES (?,?,?,?,?,60,'talk','linen_soft','sunlit',1,?,?)",
        (cid, uid, partner, json.dumps(traits), "friend", now_iso(), _voice_profile(traits)),
    )
    conv = new_id("conv")
    conn.execute(
        "INSERT INTO conversations(id,user_id,companion_id,created_at,last_at) VALUES (?,?,?,?,?)",
        (conv, uid, cid, now_iso(), now_iso()),
    )
    turns = [
        ("assistant", content.LINES["F001"].format(name=partner)),
    ]
    # The seeded conversation and memories follow the visitor's language. They
    # used to be English whatever the interface said, so a Chinese guest met a
    # Chinese screen containing "You like listening to jazz on rainy days." —
    # the fastest way to look broken on the first screen they ever see.
    seeded = locales.seed(locale)
    for i, text in enumerate(seeded.get("turns") or []):
        turns.append(("user" if i == 0 else "assistant", text))
    for role, text in turns:
        conn.execute(
            "INSERT INTO messages(id,conversation_id,user_id,role,content,status,created_at)"
            " VALUES (?,?,?,?,?,'completed',?)",
            (new_id("msg"), conv, uid, role, text, now_iso()),
        )
    for i, text in enumerate(seeded.get("memories") or []):
        conn.execute(
            "INSERT INTO memories(id,user_id,companion_id,text,category,status,version,"
            "source_date,created_at) VALUES (?,?,?,?,?,'confirmed',1,?,?)",
            (new_id("mem"), uid, cid, text, "preference" if i == 0 else "general",
             now_iso(), now_iso()),
        )
    return {"user_id": uid, "companion_id": cid, "conversation_id": conv, "name": partner}


def _user_tables(conn: sqlite3.Connection) -> list[str]:
    """Every table with a `user_id` column.

    Derived from the schema rather than hard-coded: this module was written
    after voice/call tables existed, and a hand-written list would silently
    leave a guest's call audio behind the next time a table is added.
    """
    names = [r["name"] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    out = []
    for name in names:
        cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({name})")]
        if "user_id" in cols:
            out.append(name)
    return out


def purge_guest(conn: sqlite3.Connection, user_id: str) -> int:
    """Hard-delete a guest's rows. No tombstone: nobody will ask for them back."""
    removed = 0
    # `message_events` is keyed by message, not by user, so the schema-derived
    # sweep above does not reach it. Without this line a guest's stream events
    # outlive the guest forever — the real delete job does the same thing.
    conn.execute(
        "DELETE FROM message_events WHERE message_id IN"
        " (SELECT id FROM messages WHERE user_id=?)", (user_id,))
    for table in _user_tables(conn):
        cur = conn.execute(f"DELETE FROM {table} WHERE user_id=?", (user_id,))
        removed += cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
    conn.execute("DELETE FROM users WHERE id=? AND is_guest=1", (user_id,))
    return removed


def sweep(conn: sqlite3.Connection, *, limit: int = 50) -> int:
    """Drop expired guests, oldest first. Returns how many accounts went."""
    rows = conn.execute(
        "SELECT id FROM users WHERE is_guest=1"
        " AND created_at < strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?) LIMIT ?",
        (GONE_AFTER, limit),
    ).fetchall()
    for row in rows:
        purge_guest(conn, row["id"])
    return len(rows)


def trim_to_cap(conn: sqlite3.Connection) -> int:
    """When the cap is hit, the oldest guests make room for the newest."""
    overflow = guest_count(conn) - MAX_GUESTS
    if overflow <= 0:
        return 0
    rows = conn.execute(
        "SELECT id FROM users WHERE is_guest=1 AND status='active'"
        " ORDER BY created_at ASC LIMIT ?", (overflow,),
    ).fetchall()
    for row in rows:
        purge_guest(conn, row["id"])
    return len(rows)


def housekeeping() -> None:
    """Run between guest creations; cheap enough to do inline."""
    with connect() as conn:
        sweep(conn)
        trim_to_cap(conn)


def repair_demo_accounts(conn: sqlite3.Connection) -> None:
    """A public visitor can edit or delete a fixed demo account.

    The seed only runs when the row is missing, so a deleted `alex@withyou.demo`
    would stay gone for the life of the database. In demo mode the sample
    accounts are part of the landing page, so bring them back on start.
    """
    conn.execute("UPDATE users SET status='active' WHERE email LIKE '%@withyou.demo'"
                 " AND status='deleted'")


# ---------------------------------------------------------------- meta block

def describe() -> dict[str, Any]:
    """What the front end needs to decide whether to offer the guest door."""
    return {
        "enabled": DEMO_MODE,
        "guest_ttl_hours": GUEST_TTL_HOURS,
        "max_guests": MAX_GUESTS,
    }
