"""Demo mode: the public guest door, its limits, and its cleanup."""
from __future__ import annotations

import json

import pytest

from conftest import CLIENT, make_companion, register, send, wait_message


def _demo(client, monkeypatch, *, on=True):
    from app import demo

    monkeypatch.setattr(demo, "DEMO_MODE", on)
    demo.reset_limits()
    return client.post("/api/v1/auth/demo", json={"locale": "en"})


# ---------------------------------------------------------------- the door

def test_demo_door_is_closed_unless_the_deployment_says_otherwise(client, monkeypatch):
    res = _demo(client, monkeypatch, on=False)
    assert res.status_code == 404
    assert res.json()["code"] == "NOT_FOUND"


def test_meta_tells_the_client_whether_the_door_exists(client, monkeypatch):
    from app import demo

    monkeypatch.setattr(demo, "DEMO_MODE", False)
    assert client.get("/api/v1/meta").json()["data"]["demo"]["enabled"] is False
    monkeypatch.setattr(demo, "DEMO_MODE", True)
    block = client.get("/api/v1/meta").json()["data"]["demo"]
    assert block["enabled"] is True
    assert block["guest_ttl_hours"] >= 1


def test_guest_gets_a_living_account_not_an_empty_shell(client, monkeypatch):
    res = _demo(client, monkeypatch)
    assert res.status_code == 201, res.text
    data = res.json()["data"]
    assert data["guest"] is True
    assert data["token"]
    assert data["user"]["is_guest"] is True
    assert data["user"]["age_verified"] is True
    assert data["companion_name"]

    headers = {"Authorization": f"Bearer {data['token']}"}
    me = client.get("/api/v1/auth/me", headers=headers).json()["data"]
    # A companion and a conversation already exist: the visitor lands in chat.
    assert me["companion"]["name"] == data["companion_name"]
    assert me["user"]["onboarded"] is True

    conv = me["conversation_id"]
    assert conv
    history = client.get(f"/api/v1/conversations/{conv}/messages", headers=headers).json()
    assert len(history["data"]["items"]) >= 3
    memories = client.get("/api/v1/memories", headers=headers).json()["data"]
    assert len(memories["items"]) >= 2


def test_guest_companion_carries_a_voice_profile(client, monkeypatch):
    data = _demo(client, monkeypatch).json()["data"]
    headers = {"Authorization": f"Bearer {data['token']}"}
    me = client.get("/api/v1/auth/me", headers=headers).json()["data"]
    profile = me["companion"].get("voice_profile")
    assert profile is not None
    assert "rate" in profile and "pitch" in profile


def test_guest_can_talk_back(client, monkeypatch):
    data = _demo(client, monkeypatch).json()["data"]
    headers = {"Authorization": f"Bearer {data['token']}"}
    me = client.get("/api/v1/auth/me", headers=headers).json()["data"]
    conv = me["conversation_id"]
    sent = send(client, headers, conv, "I had a long day.")
    reply = wait_message(client, headers, sent["message_id"])
    assert reply["status"] == "completed"
    assert reply["content"]


# -------------------------------------------------------------- the limits

def test_one_address_cannot_mint_accounts_forever(client, monkeypatch):
    from app import demo

    monkeypatch.setattr(demo, "DEMO_MODE", True)
    demo.reset_limits()
    codes = [client.post("/api/v1/auth/demo", json={}).status_code for _ in range(10)]
    assert codes[:8] == [201] * 8
    assert codes[8:] == [429, 429]
    body = client.post("/api/v1/auth/demo", json={}).json()
    assert body["code"] == "RATE_LIMITED"
    assert body["data"]["retry_after"] > 0


def test_throttle_does_not_leak_between_addresses(client, monkeypatch):
    from app import demo

    monkeypatch.setattr(demo, "DEMO_MODE", True)
    demo.reset_limits()
    assert demo.allow("guest:1.1.1.1", 2, 60)
    assert demo.allow("guest:1.1.1.1", 2, 60)
    assert not demo.allow("guest:1.1.1.1", 2, 60)
    # Somebody else still gets in.
    assert demo.allow("guest:2.2.2.2", 2, 60)


def test_forwarded_headers_are_only_believed_when_a_proxy_is_declared(monkeypatch):
    from app import demo

    class Req:
        headers = {"x-forwarded-for": "9.9.9.9, 10.0.0.1", "cf-connecting-ip": "9.9.9.9"}
        client = type("C", (), {"host": "127.0.0.1"})()

    monkeypatch.setattr(demo, "TRUST_PROXY", False)
    assert demo.client_ip(Req()) == "127.0.0.1"
    monkeypatch.setattr(demo, "TRUST_PROXY", True)
    assert demo.client_ip(Req()) == "9.9.9.9"


# ------------------------------------------------------------- the cleanup

def test_expired_guests_are_collected_and_real_accounts_are_not(client, monkeypatch):
    from app import demo
    from app.core import connect, now_iso

    monkeypatch.setattr(demo, "DEMO_MODE", True)
    demo.reset_limits()
    guest = _demo(client, monkeypatch).json()["data"]
    real = register(client)

    with connect() as conn:
        conn.execute("UPDATE users SET created_at=? WHERE id=?",
                     ("2000-01-01T00:00:00Z", guest["user"]["id"]))
        removed = demo.sweep(conn)

    assert removed == 1
    with connect() as conn:
        assert conn.execute("SELECT id FROM users WHERE id=?",
                            (guest["user"]["id"],)).fetchone() is None
        assert conn.execute("SELECT id FROM users WHERE id=?",
                            (real["id"],)).fetchone() is not None
    # The guest's token died with the account.
    stale = client.get("/api/v1/auth/me",
                       headers={"Authorization": f"Bearer {guest['token']}"})
    assert stale.status_code == 401


def test_purge_clears_every_table_that_holds_the_guest(client, monkeypatch):
    from app import demo
    from app.core import connect

    monkeypatch.setattr(demo, "DEMO_MODE", True)
    demo.reset_limits()
    uid = _demo(client, monkeypatch).json()["data"]["user"]["id"]

    with connect() as conn:
        tables = demo._user_tables(conn)
        # The schema-derived list is the guard against a forgotten table.
        assert {"sessions", "companions", "conversations", "messages",
                "memories", "memory_settings"} <= set(tables)
        # Streaming events are keyed by message, not user, so they need their
        # own cleanup; prove the cascade actually reaches them.
        conn.execute(
            "INSERT INTO message_events(event_id,message_id,seq,type,payload,created_at)"
            " VALUES ('evt_guest_probe',"
            " (SELECT id FROM messages WHERE user_id=? LIMIT 1), 1, 'message.started', '{}',"
            " '2026-01-01T00:00:00Z')", (uid,))
        removed = demo.purge_guest(conn, uid)
        assert removed > 0
        orphans = conn.execute(
            "SELECT COUNT(*) AS n FROM message_events WHERE event_id='evt_guest_probe'"
        ).fetchone()["n"]
        assert orphans == 0, "guest stream events outlived the guest"
        for table in tables:
            left = conn.execute(f"SELECT COUNT(*) AS n FROM {table} WHERE user_id=?",
                                (uid,)).fetchone()["n"]
            assert left == 0, table
        assert conn.execute("SELECT id FROM users WHERE id=?", (uid,)).fetchone() is None


def test_the_cap_makes_room_by_dropping_the_oldest_guest(client, monkeypatch):
    from app import demo
    from app.core import connect

    monkeypatch.setattr(demo, "DEMO_MODE", True)
    demo.reset_limits()
    with connect() as conn:
        # The suite shares one database; start from a known guest count.
        for row in conn.execute("SELECT id FROM users WHERE is_guest=1").fetchall():
            demo.purge_guest(conn, row["id"])
    ids = [_demo(client, monkeypatch).json()["data"]["user"]["id"] for _ in range(3)]

    with connect() as conn:
        # Three timed guests, oldest first.
        for i, uid in enumerate(ids):
            conn.execute("UPDATE users SET created_at=? WHERE id=?",
                         (f"2026-01-0{i + 1}T00:00:00Z", uid))
        monkeypatch.setattr(demo, "MAX_GUESTS", 1)
        dropped = demo.trim_to_cap(conn)
        assert dropped == 2
        left = [r["id"] for r in conn.execute(
            "SELECT id FROM users WHERE is_guest=1 ORDER BY created_at")]
    assert left == [ids[-1]]


def test_a_visitor_cannot_take_the_sample_accounts_away(client, monkeypatch):
    from app import demo
    from app.core import connect, hash_password, new_id, now_iso

    with connect() as conn:
        email = "alex@withyou.demo"
        conn.execute("DELETE FROM users WHERE email=?", (email,))
        conn.execute(
            "INSERT INTO users(id,email,password_hash,display_name,created_at,age_verified,"
            "region,xp,lumen,onboarded,locale,status) VALUES (?,?,?,?,?,1,'US',0,0,1,'en','deleted')",
            (new_id("usr"), email, hash_password("demo1234"), "Alex", now_iso()))
        demo.repair_demo_accounts(conn)
        row = conn.execute("SELECT status FROM users WHERE email=?", (email,)).fetchone()
    assert row["status"] == "active"
