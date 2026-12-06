"""Shared fixtures. Each test module gets a fresh SQLite file."""
from __future__ import annotations

import os
import sys
import tempfile
import time
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP = tempfile.mkdtemp(prefix="wy-test-")
os.environ["WITHYOU_DB"] = str(Path(TMP) / "test.db")
os.environ["WITHYOU_TEST"] = "1"
os.environ["WITHYOU_SEED"] = "0"
os.environ["WITHYOU_AI_MODE"] = "mock"
# Hermetic by construction: the generative channel is off for tests, so a key
# that happens to be in the developer's shell can never turn a test into a
# billed network call, and every assertion about wording stays deterministic.
# `tests/test_llm.py` exercises the generative path with a fake transport.
os.environ["WITHYOU_LLM"] = "off"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402

APP = create_app()
CLIENT = TestClient(APP)


def uid() -> str:
    return uuid.uuid4().hex[:8]


@pytest.fixture()
def client() -> TestClient:
    return CLIENT


def register(client: TestClient, *, verify: bool = True, region: str = "US",
             email: str | None = None) -> dict:
    email = email or f"user-{uid()}@example.test"
    res = client.post("/api/v1/auth/register",
                      json={"email": email, "password": "secret123", "display_name": "Tester"})
    assert res.status_code == 201, res.text
    token = res.json()["data"]["token"]
    headers = {"Authorization": f"Bearer {token}"}
    me = client.get("/api/v1/auth/me", headers=headers).json()["data"]["user"]
    if verify:
        res = client.post("/api/v1/auth/attestation",
                          json={"age_verified": True, "region": region,
                                "timezone": "UTC", "tz_offset_minutes": 0},
                          headers=headers)
        assert res.status_code == 200, res.text
    return {"id": me["id"], "email": email, "token": token, "headers": headers}


def make_companion(client: TestClient, headers: dict, name: str = "Mia") -> dict:
    res = client.post("/api/v1/companions",
                      json={"name": name, "traits": ["Warm", "Curious"],
                            "relationship_type": "friend", "intent": "talk", "energy": 60},
                      headers=headers)
    assert res.status_code in (200, 201), res.text
    return res.json()["data"]


def wait_message(client: TestClient, headers: dict, message_id: str, timeout: float = 12.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        res = client.get(f"/api/v1/messages/{message_id}", headers=headers)
        assert res.status_code == 200, res.text
        data = res.json()["data"]
        if data["status"] in ("completed", "blocked", "failed", "canceled"):
            return data
        time.sleep(0.15)
    raise AssertionError(f"message {message_id} never reached a terminal state")


def send(client: TestClient, headers: dict, conversation_id: str, text: str) -> dict:
    res = client.post(f"/api/v1/conversations/{conversation_id}/messages",
                      json={"content": text, "client_message_id": uuid.uuid4().hex},
                      headers=headers)
    assert res.status_code == 202, res.text
    return res.json()["data"]

def talk(client: TestClient, user: dict, total: int, voiced: int | None = None,
         *, end: dict | None = None, turns: list[str] | None = None) -> dict:
    """Make a real call of `total` server-seconds, `voiced` of them with sound.

    Since v2.3 the server owns the clock: the length of a call is what elapsed
    between the first utterance and the hang-up on *its* clock, and whatever
    the client claims is clamped to that. So a test can no longer just post
    `duration_seconds`; it has to let the time pass. This freezes the voice
    clock, starts the call, advances by `total`, reports `voiced`, and puts the
    previous clock back.
    """
    from datetime import timedelta

    from app import voice

    previous = voice._CLOCK
    t0 = voice._now()
    voice.set_clock(lambda: t0)
    try:
        res = client.post("/api/v1/calls", headers=user["headers"], json={})
        assert res.status_code == 201, res.text
        sid = res.json()["data"]["session"]["id"]
        hb = client.post(f"/api/v1/calls/{sid}/heartbeat", headers=user["headers"],
                         json={"audio_started": True, "voiced_ms": 0})
        assert hb.status_code == 200, hb.text
        for i, text in enumerate(turns or []):
            r = client.post(f"/api/v1/calls/{sid}/turns", headers=user["headers"],
                            json={"text": text, "at_ms": (i + 1) * 1000})
            assert r.status_code == 200, r.text
        voice.set_clock(lambda: t0 + timedelta(seconds=total))
        payload = {"voiced_ms": int((total if voiced is None else voiced) * 1000)}
        payload.update(end or {})
        res = client.post(f"/api/v1/calls/{sid}/end", headers=user["headers"], json=payload)
        assert res.status_code == 200, res.text
        data = res.json()["data"]
        data["session_id"] = sid
        return data
    finally:
        if previous is None:
            voice.reset_clock()
        else:
            voice.set_clock(previous)
