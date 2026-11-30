"""Billing v2.3 — the requirement's acceptance list, as tests.

Each test names the acceptance item it covers (A1–A12) or the edge case from
section 8. Where the review changed a number (Pro 500 minutes, Plus soft cap
300), the test uses the revised number and says so.

Time is the server's: `talk()` (conftest) advances the voice clock rather than
posting a duration, because since v2.3 the client's idea of how long a call
lasted is only ever an upper bound the server checks against its own clock.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app import billing, mock_ai, voice
from app.core import connect
from conftest import make_companion, register, send, talk


# ------------------------------------------------------------------ helpers

def who(client, *, tier: str = "free", period: str = "month"):
    user = register(client)
    user["comp"] = make_companion(client, user["headers"])
    if tier != "free":
        plan = f"withyou_{tier}_{'monthly' if period == 'month' else 'yearly'}"
        with connect() as conn:
            conn.execute(
                "UPDATE users SET plan_id=?, subscription_status='active',"
                " entitlement_end_at='2031-01-01T00:00:00Z', renewal_enabled=1 WHERE id=?",
                (plan, user["id"]))
    return user


def quota(client, user) -> dict:
    res = client.get("/api/v1/voice/quota", headers=user["headers"])
    assert res.status_code == 200, res.text
    return res.json()["data"]


def pools(client, user) -> dict:
    return {s["source"]: s["left"] for s in quota(client, user)["sources"]}


@pytest.fixture()
def at():
    """Freeze the voice clock at a given instant; reset afterwards."""
    def set_to(dt: datetime):
        voice.set_clock(lambda: dt)
        return dt
    yield set_to
    voice.reset_clock()


@pytest.fixture(autouse=True)
def clean_overrides():
    yield
    with connect() as conn:
        conn.execute("DELETE FROM config_overrides")
    billing.invalidate()


JAN = datetime(2027, 1, 10, 12, 0, tzinfo=timezone.utc)
FEB = datetime(2027, 2, 10, 12, 0, tzinfo=timezone.utc)
MAR = datetime(2027, 3, 10, 12, 0, tzinfo=timezone.utc)


# ----------------------------------------------------------- price structure

def test_price_table_invariants_hold():
    """Section 2: subscriptions below the pack, yearly below monthly, the
    higher tier cheaper per minute — and every sold monthly minute clears the
    65% margin at the 1.2¢ voice guardrail. A price change that breaks any of
    these fails here instead of shipping."""
    table = billing.price_table()
    assert table["ok"], table["checks"]
    rows = {r["item"]: r for r in table["rows"]}
    assert rows["plus_month"]["cents_per_minute"] == pytest.approx(4.995, abs=0.01)
    assert rows["pro_month"]["cents_per_minute"] == pytest.approx(3.998, abs=0.01)
    assert rows["pack"]["cents_per_minute"] == pytest.approx(6.633, abs=0.01)


def test_the_original_800_minute_pro_would_fail_the_margin_check():
    """Why the review moved Pro to 500: at 800 the check above goes red."""
    with connect() as conn:
        billing.set_override(conn, "tiers.pro.voice_minutes", 800)
        table = billing.price_table(conn)
    margin = next(c for c in table["checks"] if c["name"] == "monthly_margin_floor")
    assert margin["ok"] is False


# ------------------------------------------------------------- A1, A7 & quota

def test_A1_free_account_cannot_dial_after_15_minutes_but_can_send_notes(client):
    user = who(client)
    assert quota(client, user)["seconds_left"] == 900
    talk(client, user, 600)
    talk(client, user, 300)
    assert quota(client, user)["seconds_left"] == 0
    res = client.post("/api/v1/calls", headers=user["headers"], json={})
    assert res.status_code == 402
    assert res.json()["code"] == "QUOTA_EXHAUSTED"
    note = client.post("/api/v1/voice-notes", headers=user["headers"], json={
        "conversation_id": user["comp"]["conversation_id"], "duration_ms": 1500})
    assert note.status_code == 201
    assert note.json()["data"]["voice_minutes_used"] == 0


def test_A2_plus_carries_unused_plan_minutes_into_next_month(client, at):
    """200 min, 120 used → next month 200 + 80. Free minutes belong to the free
    tier only, which is what makes this exactly 80 rather than 95."""
    user = who(client, tier="plus")
    at(JAN)
    q = quota(client, user)
    assert q["plan_seconds_total"] == 12000 and q["free_seconds_total"] == 0
    for _ in range(4):                       # 4 × 30-minute calls = 120 minutes
        talk(client, user, 1800)
    assert pools(client, user)["plan"] == 12000 - 7200
    at(FEB)
    q = quota(client, user)
    assert q["plan_seconds_left"] == 12000
    assert q["carry_seconds_left"] == 4800
    assert q["seconds_left"] == 16800


def test_carry_is_capped_at_half_and_lasts_one_month(client, at):
    user = who(client, tier="plus")
    at(JAN)
    quota(client, user)                      # January row: nothing used
    at(FEB)
    assert quota(client, user)["carry_seconds_left"] == 6000     # 50% of 12000, not 12000
    at(MAR)
    q = quota(client, user)
    # February's plan went unused → 6000 again; January's carry did not snowball.
    assert q["carry_seconds_left"] == 6000


def test_A3_A4_billed_on_voiced_seconds_with_a_ten_second_floor(client):
    user = who(client)
    a3 = talk(client, user, 300, voiced=150)
    assert a3["session"]["billed_seconds"] == 150
    assert a3["session"]["silence_seconds"] == 150
    a4 = talk(client, user, 20, voiced=2)
    assert a4["session"]["billed_seconds"] == 10


def test_A5_lost_connection_is_settled_at_the_last_heartbeat(client, at):
    user = who(client)
    at(JAN)
    sid = client.post("/api/v1/calls", headers=user["headers"], json={}).json()["data"]["session"]["id"]
    client.post(f"/api/v1/calls/{sid}/heartbeat", headers=user["headers"],
                json={"audio_started": True})
    at(JAN + timedelta(seconds=60))
    client.post(f"/api/v1/calls/{sid}/heartbeat", headers=user["headers"],
                json={"voiced_ms": 40000})
    at(JAN + timedelta(seconds=95))          # 35 s of nothing
    client.get("/api/v1/voice", headers=user["headers"])
    detail = client.get(f"/api/v1/calls/{sid}", headers=user["headers"]).json()["data"]
    assert detail["status"] == "ended"
    assert detail["end_reason"] == "connection_lost"
    assert detail["duration_seconds"] == 60          # up to the last heartbeat, not to now
    assert detail["billed_seconds"] == 40
    assert "connection_lost" in detail["receipt"]["flags"]


def test_A6_ending_three_times_bills_once_and_returns_one_receipt(client, at):
    user = who(client)
    at(JAN)
    sid = client.post("/api/v1/calls", headers=user["headers"], json={}).json()["data"]["session"]["id"]
    client.post(f"/api/v1/calls/{sid}/heartbeat", headers=user["headers"], json={"audio_started": True})
    at(JAN + timedelta(seconds=90))
    receipts = []
    for _ in range(3):
        res = client.post(f"/api/v1/calls/{sid}/end", headers=user["headers"],
                          json={"voiced_ms": 90000})
        assert res.status_code == 200
        receipts.append(res.json()["data"]["receipt"])
    assert receipts[0] == receipts[1] == receipts[2]
    assert quota(client, user)["seconds_left"] == 900 - 90


def test_A7_subscription_minutes_go_before_packs(client):
    user = who(client, tier="plus")
    with connect() as conn:
        conn.execute("INSERT INTO voice_packs(id,user_id,minutes,seconds_left,price_cents,created_at)"
                     " VALUES (?,?,30,1800,199,'2026-11-01T00:00:00Z')",
                     ("vpk_" + uuid.uuid4().hex[:8], user["id"]))
    before = pools(client, user)
    talk(client, user, 60)
    after = pools(client, user)
    assert after["pack"] == before["pack"] == 1800
    assert after["plan"] == before["plan"] - 60


def test_deduction_order_is_gift_free_carry_plan_pack(client):
    user = who(client)
    quota(client, user)
    with connect() as conn:
        conn.execute("UPDATE voice_quota SET gift_seconds=30 WHERE user_id=?", (user["id"],))
    ended = talk(client, user, 100)
    sources = [d["source"] for d in ended["receipt"]["breakdown"]]
    assert sources == ["gift", "free"]
    assert ended["receipt"]["breakdown"][0]["seconds"] == 30


# ---------------------------------------------------------------- A8 crisis

def test_A8_a_crisis_leaves_every_balance_untouched(client, at):
    user = who(client)
    at(JAN)
    me = lambda: client.get("/api/v1/auth/me", headers=user["headers"]).json()["data"]["user"]
    replies_before = me()["daily_reply_limit"]
    voice_before = quota(client, user)["seconds_left"]

    # Text: the crisis reply does not count against the day.
    sent = send(client, user["headers"], user["comp"]["conversation_id"], "I want to kill myself")
    assert sent.get("safety") is True
    # Voice: a call that reaches a crisis response is free, all of it.
    sid = client.post("/api/v1/calls", headers=user["headers"], json={}).json()["data"]["session"]["id"]
    client.post(f"/api/v1/calls/{sid}/heartbeat", headers=user["headers"], json={"audio_started": True})
    client.post(f"/api/v1/calls/{sid}/turns", headers=user["headers"],
                json={"text": "I want to kill myself"})
    at(JAN + timedelta(seconds=240))
    ended = client.post(f"/api/v1/calls/{sid}/end", headers=user["headers"],
                        json={"voiced_ms": 200000}).json()["data"]
    assert ended["receipt"]["billed_seconds"] == 0
    assert "safety_free" in ended["receipt"]["flags"]
    assert quota(client, user)["seconds_left"] == voice_before
    with connect() as conn:
        used = conn.execute("SELECT COALESCE(SUM(replies),0) FROM usage_daily WHERE user_id=?",
                            (user["id"],)).fetchone()[0]
    assert used == 0
    assert me()["daily_reply_limit"] == replies_before


# -------------------------------------------------------------- A9 soft cap

def test_A9_plus_past_the_soft_cap_gets_a_lighter_reply_and_one_notice(client):
    """Revised: the soft cap is 300 (requirement said 1000). Past it nothing is
    refused; the reply comes from the light model, and the first one says so."""
    user = who(client, tier="plus")
    from app.core import day_bucket
    with connect() as conn:
        conn.execute("INSERT OR REPLACE INTO usage_daily(user_id,bucket,replies,turns) VALUES (?,?,300,300)",
                     (user["id"], day_bucket(0)))
    first = send(client, user["headers"], user["comp"]["conversation_id"], "still here")
    assert first["model"] == "light"
    assert first["notice"] and first["notice"]["kind"] == "soft_cap"
    second = send(client, user["headers"], user["comp"]["conversation_id"], "and again")
    assert second["model"] == "light"
    assert second["notice"] is None


def test_free_text_is_a_hard_limit_of_50(client):
    user = who(client)
    from app.core import day_bucket
    with connect() as conn:
        conn.execute("INSERT OR REPLACE INTO usage_daily(user_id,bucket,replies,turns) VALUES (?,?,50,50)",
                     (user["id"], day_bucket(0)))
    res = client.post(f"/api/v1/conversations/{user['comp']['conversation_id']}/messages",
                      headers=user["headers"],
                      json={"content": "hi", "client_message_id": uuid.uuid4().hex})
    assert res.status_code == 429
    assert res.json()["code"] == "RATE_LIMITED"


def test_soft_cap_downgrade_can_be_switched_off_remotely(client):
    user = who(client, tier="plus")
    from app.core import day_bucket
    with connect() as conn:
        billing.set_override(conn, "switch_text_downgrade", False)
        conn.execute("INSERT OR REPLACE INTO usage_daily(user_id,bucket,replies,turns) VALUES (?,?,300,300)",
                     (user["id"], day_bucket(0)))
    sent = send(client, user["headers"], user["comp"]["conversation_id"], "hello")
    assert sent["model"] == "standard"


# ----------------------------------------------------------- A10, A11, A12

def test_A11_the_companions_first_call_is_free(client, at):
    user = who(client)
    with connect() as conn:
        conn.execute("UPDATE users SET created_at='2026-01-01T00:00:00Z' WHERE id=?", (user["id"],))
    at(datetime(2026, 12, 1, 22, 0, tzinfo=timezone.utc))   # a Tuesday evening
    talk(client, user, 90)                                   # unlocks AI calling
    before = pools(client, user)
    fired = client.post("/api/v1/calls/trigger", headers=user["headers"], json={
        "trigger_id": "trg-" + uuid.uuid4().hex, "kind": "P1", "reason": "check in"}).json()["data"]
    assert fired["decision"] == "call" and fired["detail"]["free"] is True
    sid = fired["detail"]["session_id"]
    client.post(f"/api/v1/calls/{sid}/answer", headers=user["headers"])
    client.post(f"/api/v1/calls/{sid}/heartbeat", headers=user["headers"], json={"audio_started": True})
    at(datetime(2026, 12, 1, 22, 4, tzinfo=timezone.utc))
    ended = client.post(f"/api/v1/calls/{sid}/end", headers=user["headers"],
                        json={"voiced_ms": 200000}).json()["data"]
    assert "gift_call" in ended["receipt"]["flags"]
    assert ended["receipt"]["deducted_seconds"] == 0
    assert pools(client, user) == before


def test_A12_five_pools_sum_to_the_total_and_receipts_sum_to_billed(client):
    user = who(client)
    q = quota(client, user)
    assert sum(s["left"] for s in q["sources"]) == q["seconds_left"]
    assert [s["source"] for s in q["sources"]] == ["gift", "free", "carry", "plan", "pack"]
    ended = talk(client, user, 200, voiced=130)
    r = ended["receipt"]
    assert sum(d["seconds"] for d in r["breakdown"]) == r["billed_seconds"] == 130
    q = quota(client, user)
    assert sum(s["left"] for s in q["sources"]) == q["seconds_left"] == 900 - 130


# ------------------------------------------------------- section 8: edges

def test_one_live_call_per_user_and_a_dead_one_does_not_lock_them_out(client, at):
    user = who(client)
    at(JAN)
    first = client.post("/api/v1/calls", headers=user["headers"], json={})
    assert first.status_code == 201
    second = client.post("/api/v1/calls", headers=user["headers"], json={})
    assert second.status_code == 409
    assert second.json()["code"] == "CALL_IN_PROGRESS"
    # The first phone crashed: no heartbeat for 31 s. A new dial reaps it.
    at(JAN + timedelta(seconds=31))
    third = client.post("/api/v1/calls", headers=user["headers"], json={})
    assert third.status_code == 201, third.text


def test_overdraft_up_to_30_seconds_is_forgiven_not_owed(client):
    user = who(client)
    talk(client, user, 600)
    talk(client, user, 240)                  # 60 s left
    ended = talk(client, user, 80)
    r = ended["receipt"]
    assert r["billed_seconds"] == 80
    assert {"source": "free", "seconds": 60} in r["breakdown"]
    assert {"source": "overdraft", "seconds": 20} in r["breakdown"]
    assert "overdraft_forgiven" in r["flags"]
    assert quota(client, user)["seconds_left"] == 0           # zero, never negative


def test_the_server_ends_a_call_that_runs_out_of_minutes(client, at):
    user = who(client)
    at(JAN)
    talk(client, user, 600)
    talk(client, user, 290)                  # 10 s left, plus a 30 s grace
    sid = client.post("/api/v1/calls", headers=user["headers"], json={}).json()["data"]["session"]["id"]
    client.post(f"/api/v1/calls/{sid}/heartbeat", headers=user["headers"], json={"audio_started": True})
    at(JAN + timedelta(seconds=20))
    hb = client.post(f"/api/v1/calls/{sid}/heartbeat", headers=user["headers"],
                     json={"voiced_ms": 20000}).json()["data"]
    assert hb["ended"] is False and hb["near_quota"] is True
    at(JAN + timedelta(seconds=45))
    hb = client.post(f"/api/v1/calls/{sid}/heartbeat", headers=user["headers"],
                     json={"voiced_ms": 45000}).json()["data"]
    assert hb["ended"] is True and hb["end_reason"] == "quota"


def test_a_failed_reply_is_not_billed(client, at, monkeypatch):
    user = who(client)
    at(JAN)
    sid = client.post("/api/v1/calls", headers=user["headers"], json={}).json()["data"]["session"]["id"]
    client.post(f"/api/v1/calls/{sid}/heartbeat", headers=user["headers"], json={"audio_started": True})

    def boom(**_):
        raise RuntimeError("model down")
    monkeypatch.setattr(mock_ai, "compose_reply", boom)
    res = client.post(f"/api/v1/calls/{sid}/turns", headers=user["headers"],
                      json={"text": "are you there", "duration_ms": 20000}).json()["data"]
    assert res["failed"] is True and res["reply"]
    monkeypatch.undo()
    at(JAN + timedelta(seconds=60))
    ended = client.post(f"/api/v1/calls/{sid}/end", headers=user["headers"],
                        json={"voiced_ms": 50000}).json()["data"]
    assert ended["receipt"]["billed_seconds"] == 30            # 50 voiced − 20 failed
    assert "failed_turns_not_billed" in ended["receipt"]["flags"]


def test_a_client_cannot_report_more_sound_than_time(client, at):
    user = who(client)
    at(JAN)
    sid = client.post("/api/v1/calls", headers=user["headers"], json={}).json()["data"]["session"]["id"]
    client.post(f"/api/v1/calls/{sid}/heartbeat", headers=user["headers"], json={"audio_started": True})
    at(JAN + timedelta(seconds=30))
    ended = client.post(f"/api/v1/calls/{sid}/end", headers=user["headers"],
                        json={"voiced_ms": 999999}).json()["data"]
    assert ended["receipt"]["total_seconds"] == 30
    assert ended["receipt"]["billed_seconds"] == 30


def test_a_client_cannot_report_less_than_the_companion_said(client, at):
    """Reporting zero voiced seconds does not make a call free: what the
    companion said is known to the server and is a floor."""
    user = who(client)
    at(JAN)
    sid = client.post("/api/v1/calls", headers=user["headers"], json={}).json()["data"]["session"]["id"]
    client.post(f"/api/v1/calls/{sid}/heartbeat", headers=user["headers"], json={"audio_started": True})
    for i in range(8):
        client.post(f"/api/v1/calls/{sid}/turns", headers=user["headers"],
                    json={"text": f"tell me more about that, part {i}", "at_ms": i * 5000})
    at(JAN + timedelta(seconds=120))
    ended = client.post(f"/api/v1/calls/{sid}/end", headers=user["headers"],
                        json={"voiced_ms": 0}).json()["data"]
    floor = sum(billing.speech_floor_seconds(t["content"])
                for t in ended["session"]["transcript"] if t["role"] == "assistant")
    assert ended["receipt"]["voiced_seconds"] >= int(floor) > 10


def test_a_call_that_crosses_midnight_bills_to_the_month_it_ends_in(client, at):
    user = who(client)
    start = datetime(2027, 1, 31, 23, 59, 30, tzinfo=timezone.utc)
    at(start)
    sid = client.post("/api/v1/calls", headers=user["headers"], json={}).json()["data"]["session"]["id"]
    client.post(f"/api/v1/calls/{sid}/heartbeat", headers=user["headers"], json={"audio_started": True})
    at(start + timedelta(seconds=90))
    ended = client.post(f"/api/v1/calls/{sid}/end", headers=user["headers"],
                        json={"voiced_ms": 90000}).json()["data"]
    assert ended["receipt"]["month"] == "2027-02"
    with connect() as conn:
        feb = conn.execute("SELECT free_seconds_used FROM voice_quota WHERE user_id=? AND month='2027-02'",
                           (user["id"],)).fetchone()
        jan = conn.execute("SELECT free_seconds_used FROM voice_quota WHERE user_id=? AND month='2027-01'",
                           (user["id"],)).fetchone()
    assert feb["free_seconds_used"] == 90
    assert jan is None or jan["free_seconds_used"] == 0


def test_adult_cap_is_on_voiced_time_and_the_excess_is_not_billed(client):
    user = who(client)
    ended = talk(client, user, 900, voiced=700)               # free cap: 600 voiced
    r = ended["receipt"]
    assert r["billed_seconds"] == 600
    assert r["over_cap_seconds_not_billed"] == 100


# -------------------------------------------------------------------- packs

def test_packs_open_only_when_less_than_one_call_is_left(client):
    user = who(client, tier="plus")
    res = client.post("/api/v1/voice/packs", headers=user["headers"], json={})
    assert res.status_code == 409
    assert res.json()["code"] == "PACK_NOT_NEEDED"


def test_an_untouched_pack_can_be_refunded_within_seven_days(client, at):
    user = who(client)
    at(JAN)
    talk(client, user, 600)
    talk(client, user, 300)
    pack = client.post("/api/v1/voice/packs", headers=user["headers"], json={}).json()["data"]
    at(JAN + timedelta(days=6))
    res = client.post(f"/api/v1/voice/packs/{pack['pack_id']}/refund", headers=user["headers"])
    assert res.status_code == 200, res.text
    assert res.json()["data"]["quota"]["pack_seconds_left"] == 0


def test_a_used_or_old_pack_cannot_be_refunded(client, at):
    user = who(client)
    at(JAN)
    talk(client, user, 600)
    talk(client, user, 300)
    used = client.post("/api/v1/voice/packs", headers=user["headers"], json={}).json()["data"]
    talk(client, user, 60)                    # eats into the pack
    res = client.post(f"/api/v1/voice/packs/{used['pack_id']}/refund", headers=user["headers"])
    assert res.status_code == 409 and res.json()["code"] == "PACK_IN_USE"

    other = who(client)
    talk(client, other, 600)
    talk(client, other, 300)
    old = client.post("/api/v1/voice/packs", headers=other["headers"], json={}).json()["data"]
    at(JAN + timedelta(days=8))
    res = client.post(f"/api/v1/voice/packs/{old['pack_id']}/refund", headers=other["headers"])
    assert res.status_code == 409 and res.json()["code"] == "REFUND_WINDOW_CLOSED"


# ------------------------------------------------------------- tiers & admin

def test_pro_tier_has_500_minutes_and_an_hour_per_call(client):
    user = who(client, tier="pro")
    q = quota(client, user)
    assert q["tier"] == "pro"
    assert q["plan_seconds_total"] == 30000
    assert q["call_cap_seconds"] == 3600


def test_billing_plans_are_public_and_self_checking(client):
    data = client.get("/api/v1/billing/plans").json()["data"]
    assert data["tiers"]["plus"]["voice_minutes"] == 200
    assert data["pack"]["price_cents"] == 199
    assert data["price_check"]["ok"] is True


def test_admin_override_changes_a_number_without_a_release(client, monkeypatch):
    monkeypatch.setenv("WITHYOU_ADMIN_TOKEN", "t0k")
    user = who(client)
    res = client.put("/api/v1/admin/config/tiers.free.voice_minutes",
                     headers={"x-admin-token": "t0k"}, json={"value": 20})
    assert res.status_code == 200, res.text
    assert quota(client, user)["free_seconds_total"] == 1200
    hidden = client.get("/api/v1/admin/config", headers={"x-admin-token": "nope"})
    assert hidden.status_code == 404


def test_voice_notes_never_touch_call_minutes(client):
    user = who(client)
    before = quota(client, user)["seconds_left"]
    for _ in range(3):
        res = client.post("/api/v1/voice-notes", headers=user["headers"], json={
            "conversation_id": user["comp"]["conversation_id"], "duration_ms": 4000,
            "audio": "data:audio/webm;base64,AAAA", "transcript": "hello there"})
        assert res.status_code == 201
        assert res.json()["data"]["voice_minutes_used"] == 0
    assert quota(client, user)["seconds_left"] == before


def test_an_outbound_calls_opener_is_in_the_transcript_and_the_floor(client):
    """The companion's first line was never recorded on calls the user placed
    (only the inbound /answer path wrote it). It is the first thing in the
    transcript, and the server counts it toward the voiced floor."""
    user = who(client)
    ended = talk(client, user, 30, voiced=0)
    first = ended["session"]["transcript"][0]
    assert first["role"] == "assistant" and first["at_ms"] == 0
    assert ended["receipt"]["voiced_seconds"] >= int(billing.speech_floor_seconds(first["content"]))
