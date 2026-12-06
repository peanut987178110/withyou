"""Profile photos on disk.

Same shape as `audio_store`, and for the same reason: a 512px photo is ~80 kB,
which is small enough to put in a JSON payload and still the wrong place for it.
Every `/auth/me` would carry it, every export would duplicate it, and a demo
with four hundred guests would build the whole set into memory on each request.

So a photo is a file plus a random key. The key goes in `users.avatar`, and the
image is served from an unguessable URL (`/avatars/<key>`) that needs no token —
which is what lets `<img src>` work at all, since this app authenticates with a
bearer header rather than a cookie.
"""
from __future__ import annotations

import hashlib
import os
import re
import uuid
from pathlib import Path
from typing import Any

from . import core

# The client downscales to 512px before uploading; 2 MB leaves room for a
# camera original that skipped that step and still refuses a video frame dump.
MAX_BYTES = int(os.environ.get("WITHYOU_AVATAR_MAX_BYTES", str(2 * 1024 * 1024)))

MIME_EXT = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}

# The key is generated here, never taken from a client. The regex guards the one
# place a key does come back from outside: the public image route.
KEY_RE = re.compile(r"^[0-9a-f]{24}\.(jpg|png|webp)$")


def root() -> Path:
    configured = os.environ.get("WITHYOU_AVATAR_DIR")
    if configured:
        return Path(configured)
    # Beside the database and the audio, so one backup covers the whole account.
    return Path(core.db_path()).parent / "avatars"


def sniff(data: bytes) -> str | None:
    """Identify an image by its first bytes, not by what the client claims.

    `Content-Type` is attacker-controlled on this route — anyone can post a
    zip with `image/jpeg` — and the file is then served back to a browser. The
    magic number is what decides; the header only chooses between formats we
    already know how to store.
    """
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def save(user_id: str, data: bytes) -> dict[str, Any]:
    mime = sniff(data)
    if mime is None:
        raise ValueError("Unsupported image format.")
    if not data:
        raise ValueError("The image was empty.")
    if len(data) > MAX_BYTES:
        raise ValueError("The image is too large.")

    ext = MIME_EXT[mime]
    key = f"{uuid.uuid4().hex[:24]}.{ext}"
    folder = root() / key[:2]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / key
    path.write_bytes(data)
    return {
        "key": key,
        "bytes": len(data),
        "mime": mime,
        "sha256": hashlib.sha256(data).hexdigest()[:16],
        "url": f"{core.API_PREFIX}/avatars/{key}",
    }


def open_bytes(key: str) -> tuple[bytes, str] | None:
    if not KEY_RE.match(key or ""):
        return None
    path = root() / key[:2] / key
    if not path.is_file():
        return None
    ext = key.rsplit(".", 1)[-1]
    mime = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[ext]
    return path.read_bytes(), mime


def delete(key: str) -> bool:
    if not KEY_RE.match(key or ""):
        return False
    path = root() / key[:2] / key
    try:
        path.unlink()
        return True
    except FileNotFoundError:
        return False
