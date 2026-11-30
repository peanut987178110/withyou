"""Billing v2.3: tiers, text quota, voice minutes, packs, carry-over.

Everything that turns usage into money lives here, so the rules are stated
once and the call, the chat and the quota page all read the same numbers.

Three principles from the v2.3 requirement, plus the corrections made when
it was reviewed against its own guardrails (see docs/计费需求_v2.3_修订版):

1. Charge only for what costs something. Silence, connecting, ringing and
   crisis conversations are free. A call is billed on its *voiced* seconds.
2. Control cost in engineering, not by blocking people. Paid tiers have a
   daily *soft* cap on text: past it, replies move to a lighter model and a
   shorter context; nobody is refused.
3. Never trust the client with money. Elapsed time comes from the server's
   clock; the voiced seconds a client reports are clamped to that time and
   floored by what the server itself knows was spoken.

Every number below is a default. `config_overrides` in the database can change
any of them, and the switches can turn the degradations off, without a release.
"""
from __future__ import annotations

import json
import math
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from .core import ApiError, new_id

# ------------------------------------------------------------------- config

DEFAULTS: dict[str, Any] = {
    "tiers": {
        # `voice_minutes`: monthly allowance. `call_cap_minutes`: one call, in
        # voiced minutes for adults. `text_daily`: replies per local day —
        # a hard limit on free, a soft limit (downgrade, never refuse) on paid.
        "free": {"voice_minutes": 15, "call_cap_minutes": 10, "text_daily": 50,
                 "text_mode": "hard", "carry_ratio": 0.0,
                 "price_month_cents": 0, "price_year_cents": 0},
        "plus": {"voice_minutes": 200, "call_cap_minutes": 30, "text_daily": 300,
                 "text_mode": "soft", "carry_ratio": 0.5,
                 "price_month_cents": 999, "price_year_cents": 5999},
        # Reviewed: the requirement said 800 minutes. At the 1.2¢/min voice
        # guardrail that is 52% margin monthly and 4% yearly when used in full,
        # and Pro buyers are, by definition, the ones who use it in full.
        "pro": {"voice_minutes": 500, "call_cap_minutes": 60, "text_daily": 600,
                "text_mode": "soft", "carry_ratio": 0.5,
                "price_month_cents": 1999, "price_year_cents": 11999},
    },
    "pack_minutes": 30,
    "pack_price_cents": 199,
    "pack_refund_days": 7,
    "bill_min_seconds": 10,
    "overdraft_seconds": 30,
    "heartbeat_timeout_seconds": 30,
    "connect_grace_seconds": 5,
    "minor_cap_seconds": 300,
    "warn_ratio": 0.10,
    # Server-side lower bound on how long the companion spoke. Deliberately
    # fast (20 chars/s) so the floor never over-charges a user.
    "floor_seconds_per_char": 0.05,
    # Reply profiles for the text soft cap.
    "standard_context_tokens": 4000,
    "light_context_tokens": 1200,
    "light_history_turns": 4,
    # Cost guardrails (estimates; re-price against the real models).
    "cost_voice_cents_per_minute": 1.2,
    "cost_text_cents": 0.18,
    "cost_text_light_cents": 0.03,
    "margin_floor": 0.65,
    # Switches. Every degradation can be turned off remotely.
    "switch_text_downgrade": True,
    "switch_cost_guard": True,
    "switch_overdraft_grace": True,
    "switch_pack_gate": True,
}

PRODUCT_TIERS = {
    "withyou_plus_monthly": ("plus", "month"),
    "withyou_plus_yearly": ("plus", "year"),
    "withyou_pro_monthly": ("pro", "month"),
    "withyou_pro_yearly": ("pro", "year"),
}

_cache: dict[str, Any] = {"at": 0.0, "values": {}}
_CACHE_TTL = 2.0


def _load_overrides(conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    if time.monotonic() - _cache["at"] < _CACHE_TTL:
        return _cache["values"]
    values: dict[str, Any] = {}
    try:
        if conn is None:
            from .core import connect
            with connect() as c:
                rows = c.execute("SELECT key, value FROM config_overrides").fetchall()
        else:
            rows = conn.execute("SELECT key, value FROM config_overrides").fetchall()
        for row in rows:
            try:
                values[row["key"]] = json.loads(row["value"])
            except (json.JSONDecodeError, TypeError):
                continue
    except sqlite3.Error:
        values = {}
    _cache["at"] = time.monotonic()
    _cache["values"] = values
    return values


def invalidate() -> None:
    _cache["at"] = 0.0


def get(key: str, conn: sqlite3.Connection | None = None) -> Any:
    """Read a setting by dotted path: `tiers.plus.voice_minutes`."""
    overrides = _load_overrides(conn)
    if key in overrides:
        return overrides[key]
    node: Any = DEFAULTS
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            raise KeyError(key)
        node = node[part]
    # A nested override (`tiers.plus.voice_minutes`) must win over the parent.
    return node


def tier_cfg(tier: str, conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    base = dict(DEFAULTS["tiers"].get(tier) or DEFAULTS["tiers"]["free"])
    overrides = _load_overrides(conn)
    prefix = f"tiers.{tier}."
    for key, value in overrides.items():
        if key.startswith(prefix):
            base[key[len(prefix):]] = value
    return base


def set_override(conn: sqlite3.Connection, key: str, value: Any) -> dict[str, Any]:
    _validate_key(key)
    conn.execute(
        "INSERT INTO config_overrides(key, value, updated_at) VALUES (?,?,?)"
        " ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
        (key, json.dumps(value), _iso(_now())),
    )
    invalidate()
    return {"key": key, "value": value}


def clear_override(conn: sqlite3.Connection, key: str) -> None:
    conn.execute("DELETE FROM config_overrides WHERE key=?", (key,))
    invalidate()


def _validate_key(key: str) -> None:
    node: Any = DEFAULTS
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            raise ApiError(400, "VALIDATION_ERROR", f"Unknown setting: {key}")
        node = node[part]


def snapshot(conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    out = json.loads(json.dumps(DEFAULTS))
    for tier in out["tiers"]:
        out["tiers"][tier] = tier_cfg(tier, conn)
    for key, value in _load_overrides(conn).items():
        if not key.startswith("tiers."):
            out[key] = value
    return out


# -------------------------------------------------------------------- clock

def _now() -> datetime:
    # The voice module owns the clock seam the tests freeze; billing must see
    # the same time or a frozen test would bill against the real one.
    from . import voice
    return voice._now()


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _local(user: dict[str, Any], when: datetime | None = None) -> datetime:
    return (when or _now()) + timedelta(minutes=int(user.get("tz_offset_minutes") or 0))


def month_key(user: dict[str, Any], when: datetime | None = None) -> str:
    """Calendar month in the account's own time zone — the same clock that
    resets the daily text quota, so "this month" never disagrees with "today"."""
    return _local(user, when).strftime("%Y-%m")


def _prev_month(key: str) -> str:
    year, month = int(key[:4]), int(key[5:7])
    month -= 1
    if month == 0:
        year, month = year - 1, 12
    return f"{year:04d}-{month:02d}"


def _month_start_utc(user: dict[str, Any], key: str) -> datetime:
    local = datetime(int(key[:4]), int(key[5:7]), 1, tzinfo=timezone.utc)
    return local - timedelta(minutes=int(user.get("tz_offset_minutes") or 0))


# -------------------------------------------------------------------- tiers

def tier_of(user: dict[str, Any]) -> str:
    from .core import entitlement_live
    if not entitlement_live(user):
        return "free"
    plan = str(user.get("plan_id") or "")
    return PRODUCT_TIERS.get(plan, ("plus", "month"))[0]


def period_of(user: dict[str, Any]) -> str:
    return PRODUCT_TIERS.get(str(user.get("plan_id") or ""), ("free", "month"))[1]


def monthly_revenue_cents(user: dict[str, Any], conn=None) -> float:
    tier = tier_of(user)
    cfg = tier_cfg(tier, conn)
    if tier == "free":
        return 0.0
    if period_of(user) == "year":
        return cfg["price_year_cents"] / 12.0
    return float(cfg["price_month_cents"])


def price_table(conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    """The per-minute check the requirement asks to re-run on every price change.

    It is code, not a spreadsheet, so a price change that breaks an invariant
    fails a test instead of shipping.
    """
    cost = float(get("cost_voice_cents_per_minute", conn))
    floor = float(get("margin_floor", conn))
    rows = []
    for tier in ("plus", "pro"):
        cfg = tier_cfg(tier, conn)
        for period, months, price_key in (("month", 1, "price_month_cents"),
                                          ("year", 12, "price_year_cents")):
            minutes = cfg["voice_minutes"] * months
            per_min = cfg[price_key] / minutes
            rows.append({
                "item": f"{tier}_{period}", "tier": tier, "period": period,
                "price_cents": cfg[price_key], "minutes": minutes,
                "cents_per_minute": round(per_min, 3),
                "voice_margin_at_full_use": round(1 - cost / per_min, 3),
            })
    pack_per_min = get("pack_price_cents", conn) / get("pack_minutes", conn)
    rows.append({"item": "pack", "tier": None, "period": None,
                 "price_cents": get("pack_price_cents", conn),
                 "minutes": get("pack_minutes", conn),
                 "cents_per_minute": round(pack_per_min, 3),
                 "voice_margin_at_full_use": round(1 - cost / pack_per_min, 3)})

    by = {r["item"]: r for r in rows}
    checks = [
        ("subscriptions_below_pack",
         all(r["cents_per_minute"] < pack_per_min for r in rows if r["item"] != "pack")),
        ("yearly_below_monthly",
         all(by[f"{t}_year"]["cents_per_minute"] < by[f"{t}_month"]["cents_per_minute"]
             for t in ("plus", "pro"))),
        ("pro_below_plus",
         all(by[f"pro_{p}"]["cents_per_minute"] < by[f"plus_{p}"]["cents_per_minute"]
             for p in ("month", "year"))),
        # Margin is gated on monthly list prices and the pack. Yearly plans are
        # reported, not gated: they rely on under-use, which is a cohort fact
        # the tier-average guardrail measures, not something one row can prove.
        ("monthly_margin_floor",
         all(by[f"{t}_month"]["voice_margin_at_full_use"] >= floor for t in ("plus", "pro"))
         and by["pack"]["voice_margin_at_full_use"] >= floor),
    ]
    return {"rows": rows, "checks": [{"name": n, "ok": ok} for n, ok in checks],
            "ok": all(ok for _, ok in checks)}


# --------------------------------------------------------------- text quota

def text_limit(user: dict[str, Any], conn=None) -> dict[str, Any]:
    cfg = tier_cfg(tier_of(user), conn)
    return {"limit": int(cfg["text_daily"]), "mode": cfg["text_mode"]}


def reply_profile(conn: sqlite3.Connection, user: dict[str, Any],
                  replies_today: int) -> dict[str, Any]:
    """Which model and how much context the next reply gets.

    The soft cap is a cost control, not a gate: past it the reply is still
    produced, from a lighter model with the last few turns. The first such reply
    of the day carries a one-time notice; later ones do not.
    """
    lim = text_limit(user, conn)
    light = False
    reason = None
    if lim["mode"] == "soft" and replies_today >= lim["limit"] and get("switch_text_downgrade", conn):
        light, reason = True, "soft_cap"
    elif lim["mode"] == "soft" and get("switch_cost_guard", conn) and cost_guard(conn, user)["tripped"]:
        light, reason = True, "cost_guard"
    if light:
        return {"model": "light", "reason": reason,
                "context_tokens": int(get("light_context_tokens", conn)),
                "history_turns": int(get("light_history_turns", conn)),
                "memory_limit": 2}
    return {"model": "standard", "reason": None,
            "context_tokens": int(get("standard_context_tokens", conn)),
            "history_turns": 0, "memory_limit": 0}


# ------------------------------------------------------------- voice quota

SOURCES = ("gift", "free", "carry", "plan", "pack")


def _was_paid_through(conn: sqlite3.Connection, user: dict[str, Any], before: datetime) -> bool:
    """Did a live subscription exist before `before`? Used for carry-over when
    the user never opened voice last month and so has no row for it."""
    row = conn.execute(
        "SELECT MIN(created_at) FROM orders WHERE user_id=? AND status='verified'",
        (user["id"],),
    ).fetchone()
    first = _parse(row[0]) if row and row[0] else None
    return bool(first and first < before)


def quota_row(conn: sqlite3.Connection, user: dict[str, Any]) -> dict[str, Any]:
    """This month's row, created — and carried over into — on first touch.

    The requirement suggested a month-start job. A lazy, idempotent rollover
    does the same thing without the failure mode of a job that did not run:
    the first read of a new month computes the carry from the month before.
    """
    key = month_key(user)
    row = conn.execute("SELECT * FROM voice_quota WHERE user_id=? AND month=?",
                       (user["id"], key)).fetchone()
    tier = tier_of(user)
    plan_total = int(tier_cfg(tier, conn)["voice_minutes"] * 60) if tier != "free" else 0
    if row:
        out = dict(row)
        if out.get("tier") != tier or int(out.get("plan_seconds_total") or 0) != plan_total:
            conn.execute("UPDATE voice_quota SET tier=?, plan_seconds_total=? WHERE user_id=? AND month=?",
                         (tier, plan_total, user["id"], key))
            out["tier"], out["plan_seconds_total"] = tier, plan_total
        return out

    carry = 0
    prev_key = _prev_month(key)
    prev = conn.execute("SELECT * FROM voice_quota WHERE user_id=? AND month=?",
                        (user["id"], prev_key)).fetchone()
    if prev is not None:
        prev = dict(prev)
        prev_tier = prev.get("tier") or "free"
        ratio = float(tier_cfg(prev_tier, conn)["carry_ratio"])
        prev_total = int(prev.get("plan_seconds_total") or 0)
        unused = max(0, prev_total - int(prev.get("plan_seconds_used") or 0))
        carry = min(unused, int(prev_total * ratio))
    elif tier != "free" and _was_paid_through(conn, user, _month_start_utc(user, key)):
        # Paid last month but never touched voice: the whole allowance went unused.
        ratio = float(tier_cfg(tier, conn)["carry_ratio"])
        carry = int(plan_total * ratio)

    conn.execute(
        "INSERT INTO voice_quota(user_id, month, created_at, tier, plan_seconds_total,"
        " carry_seconds, carry_from) VALUES (?,?,?,?,?,?,?)",
        (user["id"], key, _iso(_now()), tier, plan_total, carry, prev_key if carry else None),
    )
    if carry:
        track(conn, user["id"], "carry_granted", {"seconds": carry, "from": prev_key})
    return dict(conn.execute("SELECT * FROM voice_quota WHERE user_id=? AND month=?",
                             (user["id"], key)).fetchone())


def _packs(conn: sqlite3.Connection, user_id: str) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM voice_packs WHERE user_id=? AND refunded_at IS NULL ORDER BY created_at, id",
        (user_id,)).fetchall()]


def balances(conn: sqlite3.Connection, user: dict[str, Any]) -> dict[str, Any]:
    """The five pools, each with total and remaining seconds.

    Free minutes belong to the free tier only. That is what makes the
    requirement's own example hold (a Plus user who used 120 of 200 minutes
    carries exactly 80), and it is what the quota page shows, so the page and
    the deduction can no longer disagree.
    """
    row = quota_row(conn, user)
    tier = row.get("tier") or tier_of(user)
    free_total = int(tier_cfg("free", conn)["voice_minutes"] * 60) if tier == "free" else 0
    packs = _packs(conn, user["id"])
    pools = {
        "gift": (int(row.get("gift_seconds") or 0), int(row.get("gift_seconds_used") or 0)),
        "free": (free_total, int(row.get("free_seconds_used") or 0)),
        "carry": (int(row.get("carry_seconds") or 0), int(row.get("carry_seconds_used") or 0)),
        "plan": (int(row.get("plan_seconds_total") or 0), int(row.get("plan_seconds_used") or 0)),
        "pack": (sum(int(p["minutes"]) * 60 for p in packs),
                 sum(int(p["minutes"]) * 60 - int(p["seconds_left"]) for p in packs)),
    }
    out = {name: {"total": total, "left": max(0, total - used)} for name, (total, used) in pools.items()}
    return {"month": row["month"], "tier": tier, "pools": out,
            "seconds_left": sum(p["left"] for p in out.values()), "row": row}


def spend(conn: sqlite3.Connection, user: dict[str, Any], seconds: int, *,
          allow_overdraft: bool = True) -> dict[str, Any]:
    """Deduct `seconds`, in the one order the receipt and the page both use:

        gift → free → carry (last month) → plan (this month) → pack (FIFO)

    From what is most likely to expire and least likely to have been paid for,
    to what never expires and was bought outright. The breakdown it returns is
    what the receipt shows, and it always sums to `seconds`: a shortfall within
    the overdraft grace is a line of its own ("not charged"), never a debt.
    """
    bal = balances(conn, user)
    row = bal["row"]
    pools = bal["pools"]
    need = max(0, int(seconds))
    detail: list[dict[str, Any]] = []
    used = {k: 0 for k in SOURCES}
    for source in SOURCES:
        take = min(need, pools[source]["left"])
        if take:
            used[source] = take
            detail.append({"source": source, "seconds": take})
            need -= take

    conn.execute(
        "UPDATE voice_quota SET gift_seconds_used=gift_seconds_used+?,"
        " free_seconds_used=free_seconds_used+?, carry_seconds_used=carry_seconds_used+?,"
        " plan_seconds_used=plan_seconds_used+? WHERE user_id=? AND month=?",
        (used["gift"], used["free"], used["carry"], used["plan"], user["id"], row["month"]),
    )
    if used["pack"]:
        left = used["pack"]
        for pack in _packs(conn, user["id"]):
            if left <= 0:
                break
            take = min(left, int(pack["seconds_left"]))
            if take:
                conn.execute("UPDATE voice_packs SET seconds_left=seconds_left-? WHERE id=?",
                             (take, pack["id"]))
                left -= take

    forgiven = 0
    unbilled = 0
    if need:
        grace = int(get("overdraft_seconds", conn)) if (allow_overdraft and get("switch_overdraft_grace", conn)) else 0
        forgiven = min(need, grace)
        unbilled = need - forgiven
        if forgiven:
            detail.append({"source": "overdraft", "seconds": forgiven})
        if unbilled:
            detail.append({"source": "unbilled", "seconds": unbilled})
    return {"breakdown": detail, "deducted_seconds": sum(used.values()),
            "forgiven_seconds": forgiven, "unbilled_seconds": unbilled,
            "month": row["month"]}


def compute_bill(total_seconds: int, voiced_seconds: int, *,
                 min_seconds: int = 10) -> dict[str, int]:
    """B = min(max(A, 10), T). S = T − A is never billed.

    The floor exists so that an empty call cannot be used to hit the model for
    free; the min(…, T) keeps a five-second call from being charged ten.
    """
    total = max(0, int(total_seconds))
    voiced = max(0, min(int(voiced_seconds), total))
    billed = 0 if total == 0 else min(max(voiced, int(min_seconds)), total)
    return {"total": total, "voiced": voiced, "silence": total - voiced, "billed": billed}


# -------------------------------------------------------------------- packs

def pack_gate(conn: sqlite3.Connection, user: dict[str, Any]) -> dict[str, Any]:
    """Can this user buy a pack right now?

    The requirement said "only once the quota is used up". Combined with a
    30-second overdraft that meant: hit zero mid-call, then buy within thirty
    seconds or be cut off. The intent — don't sell packs to people who have
    plenty — is kept by allowing a purchase once less than one full call is
    left, which also lets the in-call low-minutes warning offer it.
    """
    bal = balances(conn, user)
    cap = call_cap(conn, user)["seconds"]
    if not get("switch_pack_gate", conn):
        return {"allowed": True, "reason": None, "seconds_left": bal["seconds_left"]}
    allowed = bal["seconds_left"] < cap
    return {"allowed": allowed, "reason": None if allowed else "enough_left",
            "seconds_left": bal["seconds_left"], "threshold_seconds": cap}


def buy_pack(conn: sqlite3.Connection, user: dict[str, Any]) -> dict[str, Any]:
    gate = pack_gate(conn, user)
    if not gate["allowed"]:
        raise ApiError(409, "PACK_NOT_NEEDED",
                       "You still have enough minutes for a full call. Packs open up when you're running low.",
                       {"seconds_left": gate["seconds_left"],
                        "threshold_seconds": gate.get("threshold_seconds")})
    minutes = int(get("pack_minutes", conn))
    price = int(get("pack_price_cents", conn))
    pack_id = new_id("vpk")
    conn.execute(
        "INSERT INTO voice_packs(id,user_id,minutes,seconds_left,price_cents,created_at)"
        " VALUES (?,?,?,?,?,?)",
        (pack_id, user["id"], minutes, minutes * 60, price, _iso(_now())),
    )
    track(conn, user["id"], "pack_purchased", {"pack_id": pack_id, "price_cents": price})
    return {"pack_id": pack_id, "minutes": minutes, "price_cents": price,
            "currency": "USD", "auto_renew": False, "expires": None,
            "seconds_added": minutes * 60,
            "refundable_until": _iso(_now() + timedelta(days=int(get("pack_refund_days", conn))))}


def refund_pack(conn: sqlite3.Connection, user: dict[str, Any], pack_id: str) -> dict[str, Any]:
    """Unused packs are refundable for 7 days; the minutes are void afterwards.

    "Unused" means untouched. Packs are consumed oldest-first, so the most
    recent one — the one someone is most likely to regret — stays refundable
    the longest.
    """
    row = conn.execute("SELECT * FROM voice_packs WHERE id=? AND user_id=?",
                       (pack_id, user["id"])).fetchone()
    if not row:
        raise ApiError(404, "NOT_FOUND", "Pack not found.")
    pack = dict(row)
    if pack.get("refunded_at"):
        return {"pack_id": pack_id, "refunded": True, "already": True}
    created = _parse(pack["created_at"])
    window = timedelta(days=int(get("pack_refund_days", conn)))
    if not created or _now() - created > window:
        raise ApiError(409, "REFUND_WINDOW_CLOSED", "Packs can be refunded within 7 days of purchase.")
    if int(pack["seconds_left"]) < int(pack["minutes"]) * 60:
        raise ApiError(409, "PACK_IN_USE", "This pack has already been used, so it can't be refunded.")
    conn.execute("UPDATE voice_packs SET seconds_left=0, refunded_at=? WHERE id=?",
                 (_iso(_now()), pack_id))
    track(conn, user["id"], "pack_refunded", {"pack_id": pack_id})
    return {"pack_id": pack_id, "refunded": True, "price_cents": pack["price_cents"]}


def packs_payload(conn: sqlite3.Connection, user: dict[str, Any]) -> list[dict[str, Any]]:
    window = timedelta(days=int(get("pack_refund_days", conn)))
    out = []
    for pack in _packs(conn, user["id"]):
        created = _parse(pack["created_at"])
        untouched = int(pack["seconds_left"]) == int(pack["minutes"]) * 60
        out.append({
            "id": pack["id"], "minutes": pack["minutes"], "seconds_left": pack["seconds_left"],
            "price_cents": pack["price_cents"], "created_at": pack["created_at"],
            "refundable": bool(untouched and created and _now() - created <= window),
        })
    return out


# ---------------------------------------------------------------- call caps

def call_cap(conn: sqlite3.Connection, user: dict[str, Any],
             settings: dict[str, Any] | None = None) -> dict[str, Any]:
    """How long one call may run, and in which unit.

    Adults are capped on *voiced* time — the same number the call screen shows,
    and the one that costs money. Minor mode is capped on wall-clock time,
    because there the point is time spent, not cost.
    """
    if settings and settings.get("minor_mode"):
        return {"seconds": int(get("minor_cap_seconds", conn)), "basis": "wall", "hard": True}
    cfg = tier_cfg(tier_of(user), conn)
    return {"seconds": int(cfg["call_cap_minutes"] * 60), "basis": "voiced", "hard": False}


def speech_floor_seconds(text: str, conn=None) -> float:
    """A conservative lower bound on how long `text` takes to say."""
    return len((text or "").strip()) * float(get("floor_seconds_per_char", conn))


# --------------------------------------------------------------- guardrails

def cost_guard(conn: sqlite3.Connection, user: dict[str, Any]) -> dict[str, Any]:
    """Estimated cost this month vs. what this user pays.

    The requirement framed the 65% floor per user and per month. Run the
    numbers and a Plus user who uses the voice allowance has ~20 full-cost
    replies a day left before tripping it, so as a *price* trigger it would
    always fire. Here it is what the requirement's own degradation list is for:
    when one user goes over, that user's synthesis moves to the device and the
    context shrinks. Re-pricing is decided on the tier average, in analytics.
    """
    tier = tier_of(user)
    revenue = monthly_revenue_cents(user, conn)
    if tier == "free" or revenue <= 0:
        return {"tripped": False, "cost_cents": 0.0, "budget_cents": 0.0}
    key = month_key(user)
    start = _month_start_utc(user, key)
    text = conn.execute(
        "SELECT COALESCE(SUM(replies),0), COALESCE(SUM(light_replies),0) FROM usage_daily"
        " WHERE user_id=? AND bucket>=?", (user["id"], key + "-01")).fetchone()
    replies, light = int(text[0] or 0), int(text[1] or 0)
    voice = conn.execute(
        "SELECT COALESCE(SUM(billed_seconds),0) FROM call_sessions WHERE user_id=?"
        " AND ended_at>=? AND COALESCE(quota_source,'') NOT IN ('gift')",
        (user["id"], _iso(start))).fetchone()
    voice_seconds = int(voice[0] or 0)
    cost = ((replies - light) * float(get("cost_text_cents", conn))
            + light * float(get("cost_text_light_cents", conn))
            + voice_seconds / 60.0 * float(get("cost_voice_cents_per_minute", conn)))
    budget = revenue * (1.0 - float(get("margin_floor", conn)))
    return {"tripped": cost > budget, "cost_cents": round(cost, 2),
            "budget_cents": round(budget, 2)}


# ---------------------------------------------------------------- analytics

def track(conn: sqlite3.Connection, user_id: str, kind: str, data: dict[str, Any] | None = None) -> None:
    """Append-only event log behind the metrics in section 10.

    Kept deliberately dumb — one row per event — so the analysis can be redone
    with different definitions later without having lost the raw facts.
    """
    try:
        conn.execute(
            "INSERT INTO billing_events(id,user_id,kind,data,created_at) VALUES (?,?,?,?,?)",
            (new_id("bev"), user_id, kind, json.dumps(data or {}, ensure_ascii=False), _iso(_now())),
        )
    except sqlite3.Error:
        pass
