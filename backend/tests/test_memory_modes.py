"""Memory v2.4 — automatic save, ask mode, undo, and the upgrade path.

The design rule under test: ordinary facts the allow-list covers are saved the
moment they come up and shown with an inline undo chip; everything else waits
for the user's yes; and an undo sticks for 30 days.
"""
from __future__ import annotations

import sqlite3
import uuid

import pytest

from conftest import make_companion, register, send, wait_message


def _events(done: dict, kind: str) -> list[dict]:
    return [e["payload"] for e in done["events"] if e["type"] == kind]


def _memories(client, headers) -> list[dict]:
    return client.get("/api/v1/memories", headers=headers).json()["data"]["items"]


# --------------------------------------------------------------- auto save

def test_auto_mode_saves_allow_listed_fact(client):
    user = register(client)
    comp = make_companion(client, user["headers"])
    res = send(client, user["headers"], comp["conversation_id"],
               "I really love jazz and rainy afternoons with a book.")
    done = wait_message(client, user["headers"], res["message_id"])

    saved = _events(done, "memory.saved")
    assert len(saved) == 1, done["events"]
    assert saved[0]["category"] == "preference"
    assert saved[0]["text"] == "You enjoy jazz and rainy afternoons with a book."
    assert _events(done, "memory.proposed") == []

    items = _memories(client, user["headers"])
    assert [m["id"] for m in items] == [saved[0]["id"]]
    assert items[0]["status"] == "confirmed"


def test_auto_mode_holds_category_outside_the_allow_list(client):
    user = register(client)
    comp = make_companion(client, user["headers"])
    res = send(client, user["headers"], comp["conversation_id"], "I live in Lisbon.")
    done = wait_message(client, user["headers"], res["message_id"])

    assert _events(done, "memory.saved") == []
    waiting = _events(done, "memory.proposed")
    assert len(waiting) == 1
    assert waiting[0]["category"] == "location"
    assert _memories(client, user["headers"]) == []

    # The proposal is still actionable: confirming it creates the memory.
    out = client.post(f"/api/v1/memory-proposals/{waiting[0]['id']}/decision",
                      json={"decision": "confirm"}, headers=user["headers"])
    assert out.status_code == 200
    assert [m["text"] for m in _memories(client, user["headers"])] == ["You live in Lisbon."]


def test_ask_mode_holds_everything_until_confirmed(client):
    user = register(client)
    comp = make_companion(client, user["headers"])
    patched = client.patch("/api/v1/settings/memory", json={"confirm_mode": "ask"},
                           headers=user["headers"])
    assert patched.status_code == 200
    assert patched.json()["data"]["confirm_mode"] == "ask"

    res = send(client, user["headers"], comp["conversation_id"], "I love jazz.")
    done = wait_message(client, user["headers"], res["message_id"])
    assert _events(done, "memory.saved") == []
    waiting = _events(done, "memory.proposed")
    assert len(waiting) == 1, done["events"]
    assert _memories(client, user["headers"]) == []

    client.post(f"/api/v1/memory-proposals/{waiting[0]['id']}/decision",
                json={"decision": "confirm"}, headers=user["headers"])
    assert len(_memories(client, user["headers"])) == 1


def test_extraction_off_creates_neither_saved_nor_proposed(client):
    user = register(client)
    comp = make_companion(client, user["headers"])
    client.patch("/api/v1/settings/memory", json={"extraction_enabled": False},
                 headers=user["headers"])
    res = send(client, user["headers"], comp["conversation_id"],
               "I really love jazz and rainy mornings.")
    done = wait_message(client, user["headers"], res["message_id"])
    assert done["status"] == "completed"
    assert _events(done, "memory.saved") == []
    assert _events(done, "memory.proposed") == []
    assert _memories(client, user["headers"]) == []


# -------------------------------------------------------------------- undo

def test_undo_suppresses_the_same_fact_on_the_next_mention(client):
    user = register(client)
    comp = make_companion(client, user["headers"])
    res = send(client, user["headers"], comp["conversation_id"], "I love jazz.")
    done = wait_message(client, user["headers"], res["message_id"])
    saved = _events(done, "memory.saved")
    assert len(saved) == 1
    mid = saved[0]["id"]

    gone = client.delete(f"/api/v1/memories/{mid}", headers=user["headers"])
    assert gone.status_code == 202
    assert gone.json()["data"]["read_blocked"] is True
    assert mid not in [m["id"] for m in _memories(client, user["headers"])]

    # Saying it again must not quietly re-save what was just undone.
    res = send(client, user["headers"], comp["conversation_id"], "I love jazz.")
    done = wait_message(client, user["headers"], res["message_id"])
    assert _events(done, "memory.saved") == []
    assert _events(done, "memory.proposed") == []
    assert mid not in [m["id"] for m in _memories(client, user["headers"])]


def test_undo_of_a_confirmed_proposal_is_also_remembered(client):
    user = register(client)
    comp = make_companion(client, user["headers"])
    client.patch("/api/v1/settings/memory", json={"confirm_mode": "ask"},
                 headers=user["headers"])
    res = send(client, user["headers"], comp["conversation_id"], "I work at Acme.")
    done = wait_message(client, user["headers"], res["message_id"])
    pid = _events(done, "memory.proposed")[0]["id"]
    client.post(f"/api/v1/memory-proposals/{pid}/decision",
                json={"decision": "confirm"}, headers=user["headers"])
    mid = _memories(client, user["headers"])[0]["id"]
    client.delete(f"/api/v1/memories/{mid}", headers=user["headers"])

    res = send(client, user["headers"], comp["conversation_id"], "I work at Acme.")
    done = wait_message(client, user["headers"], res["message_id"])
    assert _events(done, "memory.proposed") == []
    assert _memories(client, user["headers"]) == []


# ---------------------------------------------------------------- settings

def test_confirm_mode_rejects_unknown_value(client):
    user = register(client)
    before = client.get("/api/v1/settings/memory", headers=user["headers"]).json()["data"]
    res = client.patch("/api/v1/settings/memory", json={"confirm_mode": "sometimes"},
                       headers=user["headers"])
    assert res.status_code == 400
    assert res.json()["code"] == "VALIDATION_ERROR"
    after = client.get("/api/v1/settings/memory", headers=user["headers"]).json()["data"]
    assert after["confirm_mode"] == "auto"
    assert after["version"] == before["version"]


def test_confirm_mode_change_bumps_version_and_conflicts_on_stale(client):
    user = register(client)
    current = client.get("/api/v1/settings/memory", headers=user["headers"]).json()["data"]
    first = client.patch("/api/v1/settings/memory",
                         json={"confirm_mode": "ask", "version": current["version"]},
                         headers=user["headers"])
    assert first.status_code == 200
    assert first.json()["data"]["version"] == current["version"] + 1
    stale = client.patch("/api/v1/settings/memory",
                         json={"confirm_mode": "auto", "version": current["version"]},
                         headers=user["headers"])
    assert stale.status_code == 409
    assert stale.json()["code"] == "CONFLICT"


def test_settings_default_is_auto_with_retention_of_old_switches(client):
    user = register(client)
    settings = client.get("/api/v1/settings/memory", headers=user["headers"]).json()["data"]
    assert settings["confirm_mode"] == "auto"
    assert settings["extraction_enabled"] is True
    assert settings["retrieval_enabled"] is True


# --------------------------------------------------------------- migration

def test_init_db_adds_v24_columns_to_an_old_database(client, tmp_path, monkeypatch):
    """An upgraded install keeps its rows and gains the two new columns."""
    from app import core

    db = tmp_path / "old.db"
    conn = sqlite3.connect(db)
    conn.executescript(
        """
        CREATE TABLE memory_settings (
          user_id TEXT PRIMARY KEY,
          extraction_enabled INTEGER NOT NULL DEFAULT 1,
          retrieval_enabled INTEGER NOT NULL DEFAULT 1,
          version INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE memory_proposals (
          id TEXT PRIMARY KEY,
          user_id TEXT NOT NULL,
          companion_id TEXT NOT NULL,
          text TEXT NOT NULL,
          category TEXT NOT NULL,
          source_message_id TEXT,
          status TEXT NOT NULL DEFAULT 'proposed',
          created_at TEXT NOT NULL,
          expires_at TEXT
        );
        INSERT INTO memory_settings(user_id, version) VALUES ('u-old', 4);
        """
    )
    conn.commit()
    conn.close()

    monkeypatch.setattr(core, "DB_PATH", str(db))
    core.init_db()

    conn = sqlite3.connect(db)
    settings_cols = {r[1] for r in conn.execute("PRAGMA table_info(memory_settings)")}
    proposal_cols = {r[1] for r in conn.execute("PRAGMA table_info(memory_proposals)")}
    assert "confirm_mode" in settings_cols
    assert "memory_id" in proposal_cols
    assert conn.execute(
        "SELECT confirm_mode, version FROM memory_settings WHERE user_id='u-old'"
    ).fetchone() == ("auto", 4)
    conn.close()


# ------------------------------------------------------- session only

def _location_proposal(client, headers: str, conversation_id: str) -> dict:
    res = send(client, headers, conversation_id, "I live in Lisbon.")
    done = wait_message(client, headers, res["message_id"])
    waiting = _events(done, "memory.proposed")
    assert len(waiting) == 1, done["events"]
    return waiting[0]


def test_session_only_lives_in_this_chat_and_never_becomes_a_memory(client):
    user = register(client)
    comp = make_companion(client, user["headers"])
    proposal = _location_proposal(client, user["headers"], comp["conversation_id"])

    out = client.post(f"/api/v1/memory-proposals/{proposal['id']}/decision",
                      json={"decision": "session_only"}, headers=user["headers"])
    assert out.status_code == 200, out.text
    assert out.json()["data"]["proposal_status"] == "session_only"
    assert out.json()["data"]["expires_at"]
    assert _memories(client, user["headers"]) == []

    listing = client.get("/api/v1/memories", headers=user["headers"]).json()["data"]
    assert [s["id"] for s in listing["session_items"]] == [proposal["id"]]
    assert listing["proposals"] == []

    # In the same chat she may bring it up without it becoming long-term.
    res = send(client, user["headers"], comp["conversation_id"],
               "Lisbon is lovely this time of year.")
    done = wait_message(client, user["headers"], res["message_id"])
    assert "Lisbon" in done["content"], done["content"]
    assert _memories(client, user["headers"]) == []


def test_session_only_is_gone_after_its_window(client):
    from app import core

    user = register(client)
    comp = make_companion(client, user["headers"])
    proposal = _location_proposal(client, user["headers"], comp["conversation_id"])
    client.post(f"/api/v1/memory-proposals/{proposal['id']}/decision",
                json={"decision": "session_only"}, headers=user["headers"])

    with core.connect() as conn:
        conn.execute("UPDATE memory_proposals SET expires_at=? WHERE id=?",
                     ("2000-01-01T00:00:00Z", proposal["id"]))

    res = send(client, user["headers"], comp["conversation_id"],
               "Lisbon is lovely this time of year.")
    done = wait_message(client, user["headers"], res["message_id"])
    assert "Lisbon" not in done["content"], done["content"]

    listing = client.get("/api/v1/memories", headers=user["headers"]).json()["data"]
    assert listing["session_items"] == []
    with core.connect() as conn:
        row = conn.execute("SELECT status FROM memory_proposals WHERE id=?",
                           (proposal["id"],)).fetchone()
    assert row["status"] == "expired"


# ------------------------------------------------------------- expiration

def test_a_pending_candidate_expires_after_its_week(client):
    from app import core

    user = register(client)
    comp = make_companion(client, user["headers"])
    proposal = _location_proposal(client, user["headers"], comp["conversation_id"])

    with core.connect() as conn:
        conn.execute("UPDATE memory_proposals SET expires_at=? WHERE id=?",
                     ("2000-01-01T00:00:00Z", proposal["id"]))

    listing = client.get("/api/v1/memories", headers=user["headers"]).json()["data"]
    assert listing["proposals"] == []
    with core.connect() as conn:
        row = conn.execute("SELECT status FROM memory_proposals WHERE id=?",
                           (proposal["id"],)).fetchone()
    assert row["status"] == "expired"

    # An expired candidate is not a rejection: saying it again may propose it
    # again, because the user never said no.
    res = send(client, user["headers"], comp["conversation_id"], "I live in Lisbon.")
    done = wait_message(client, user["headers"], res["message_id"])
    assert len(_events(done, "memory.proposed")) == 1


# --------------------------------------------------------- bounds & scope

def test_identity_facts_now_wait_for_confirmation(client):
    user = register(client)
    comp = make_companion(client, user["headers"])
    res = send(client, user["headers"], comp["conversation_id"], "I'm a nurse.")
    done = wait_message(client, user["headers"], res["message_id"])

    assert _events(done, "memory.saved") == [], done["events"]
    waiting = _events(done, "memory.proposed")
    assert len(waiting) == 1
    assert waiting[0]["category"] == "identity"
    assert _memories(client, user["headers"]) == []


def test_auto_save_stops_at_the_storage_cap(client, monkeypatch):
    from app import services

    monkeypatch.setattr(services, "MEMORY_MAX_ITEMS", 1)
    user = register(client)
    comp = make_companion(client, user["headers"])

    first = send(client, user["headers"], comp["conversation_id"], "I love jazz.")
    done = wait_message(client, user["headers"], first["message_id"])
    assert len(_events(done, "memory.saved")) == 1

    second = send(client, user["headers"], comp["conversation_id"], "I love coffee.")
    done = wait_message(client, user["headers"], second["message_id"])
    assert _events(done, "memory.saved") == []
    assert len(_events(done, "memory.proposed")) == 1
    assert len(_memories(client, user["headers"])) == 1


def test_retrieval_returns_a_bounded_newest_first_list(client, monkeypatch):
    from app import core, services

    monkeypatch.setattr(services, "MEMORY_CONTEXT_LIMIT", 2)
    user = register(client)
    comp = make_companion(client, user["headers"])
    for fact in ("I love jazz.", "I love coffee.", "I love tea."):
        res = send(client, user["headers"], comp["conversation_id"], fact)
        wait_message(client, user["headers"], res["message_id"])

    with core.connect() as conn:
        rows = services.confirmed_memories(conn, user["id"], comp["companion_id"])
    assert len(rows) == 2
    assert rows[0]["text"] == "You enjoy tea."
    assert rows[1]["text"] == "You enjoy coffee."
