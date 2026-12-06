"""Account, authentication and age/region attestation."""
from __future__ import annotations

import json
import re
from typing import Any

from fastapi import APIRouter, Request

from .. import billing, content, demo, image_store, locales, reply_engine, services
from ..core import (
    API_PREFIX, ApiError, connect, create_session, daily_reply_limit, day_bucket,
    ensure_memory_settings, hash_password, is_plus, new_id, now_iso, public_user,
    require_user, revoke_sessions, user_from_token, verify_password, bearer_token,
)
from .common import body, ok

router = APIRouter(prefix="/auth", tags=["auth"])
account_router = APIRouter(tags=["account"])

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
REGIONS = ["US", "GB", "CA", "AU", "CN", "SG", "DE", "FR", "IN", "JP", "OTHER"]


def _validate_credentials(payload: dict[str, Any], *, registering: bool) -> tuple[str, str]:
    email = str(payload.get("email") or "").strip().lower()
    password = str(payload.get("password") or "")
    if not EMAIL_RE.match(email):
        raise ApiError(400, "VALIDATION_ERROR", "Enter a valid email address.")
    if len(password) < 6:
        raise ApiError(400, "VALIDATION_ERROR", "Password must be at least 6 characters.")
    return email, password


@router.post("/register", status_code=201)
async def register(request: Request):
    payload = await body(request)
    email, password = _validate_credentials(payload, registering=True)
    display_name = str(payload.get("display_name") or "").strip()[:40]
    with connect() as conn:
        exists = conn.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if exists:
            raise ApiError(409, "EMAIL_IN_USE", "An account with this email already exists.")
        user_id = new_id("usr")
        conn.execute(
            "INSERT INTO users(id,email,password_hash,display_name,created_at,locale,tz_offset_minutes)"
            " VALUES (?,?,?,?,?,?,?)",
            (user_id, email, hash_password(password), display_name or email.split("@")[0],
             now_iso(), locales.normalise(payload.get("locale")),
             int(payload.get("tz_offset_minutes") or 0)),
        )
        ensure_memory_settings(conn, user_id)
        token = create_session(conn, user_id)
        user = dict(conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone())
    return ok(request, {"token": token, "user": public_user(user)})


@router.post("/login")
async def login(request: Request):
    payload = await body(request)
    email = str(payload.get("email") or "").strip().lower()
    password = str(payload.get("password") or "")
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            raise ApiError(401, "INVALID_CREDENTIALS", "Email or password is incorrect.")
        if row["status"] == "deleted":
            raise ApiError(410, "RESOURCE_DELETED", "This account has been deleted.")
        if row["status"] == "deleting":
            raise ApiError(403, "ACCOUNT_DELETING", "This account is being deleted.")
        token = create_session(conn, row["id"])
        user = dict(row)
    return ok(request, {"token": token, "user": public_user(user)})


@router.post("/demo", status_code=201)
async def demo_guest(request: Request):
    """Mint a throwaway account and let the visitor straight in.

    This is the whole point of demo mode: a public URL where a stranger can see
    the product without inventing an email or learning that `demo1234` exists.
    The account is real — its own companion, memories and conversation — and it
    is thrown away on a timer. Outside demo mode the route does not exist, so a
    production build does not ship an unauthenticated account factory.
    """
    if not demo.DEMO_MODE:
        raise ApiError(404, "NOT_FOUND", "Not found.")
    payload = await body(request)
    if not demo.allow(f"guest:{demo.client_ip(request)}", limit=8, window_seconds=3600):
        raise ApiError(429, "RATE_LIMITED",
                       "Too many demo sessions from this address. Try again later.",
                       {"retry_after": 600})
    # Cheap enough to run inline, and running it here means an abandoned guest
    # is collected by the next visitor rather than by a scheduler that a laptop
    # demo would have to remember to keep alive.
    demo.housekeeping()
    with connect() as conn:
        guest = demo.create_guest(conn, locales.normalise(payload.get("locale")))
        token = create_session(conn, guest["user_id"])
        user = dict(conn.execute("SELECT * FROM users WHERE id=?", (guest["user_id"],)).fetchone())
    return ok(request, {
        "token": token,
        "user": public_user(user),
        "companion_name": guest["name"],
        "guest": True,
        "expires_in_hours": demo.GUEST_TTL_HOURS,
    }, "created", 201)


@router.post("/refresh")
async def refresh(request: Request):
    user = require_user(request)
    old = bearer_token(request)
    with connect() as conn:
        revoke_sessions(conn, user["id"], keep=None)
        token = create_session(conn, user["id"])
    return ok(request, {"token": token, "user": public_user(user)})


@router.post("/logout")
async def logout(request: Request):
    user = require_user(request)
    token = bearer_token(request)
    with connect() as conn:
        conn.execute("UPDATE sessions SET revoked=1 WHERE token=? AND user_id=?",
                     (token, user["id"]))
    return ok(request, {"revoked": True})


# --------------------------------------------------------------- your avatar
# Three states, stored as one JSON object on the user row:
#   {"kind":"initials"}                     the default, initials in a circle
#   {"kind":"drawn", hair, hair_color, skin, bg}
#   {"kind":"photo", key, url}              an uploaded picture
#
# The photo bytes never enter this column — only the key. See image_store for
# why, and for how the public image URL works without a token.

def _avatar_payload(raw: Any) -> dict[str, Any]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            raw = {}
    if not isinstance(raw, dict) or not raw:
        return {"kind": "initials"}
    kind = raw.get("kind")
    if kind == "photo" and isinstance(raw.get("key"), str):
        return {"kind": "photo", "key": raw["key"], "url": raw.get("url") or
                f"{API_PREFIX}/avatars/{raw['key']}"}
    if kind == "drawn":
        return {"kind": "drawn", **content.normalise_avatar(raw)}
    return {"kind": "initials"}


@router.post("/avatar", status_code=201)
async def upload_avatar(request: Request):
    """Take a photo as raw bytes, downscaled by the client before it gets here.

    Same reasoning as the voice-note upload: a JPEG is binary, and base64 would
    inflate it by a third for no gain. The type is decided by the magic number,
    not the `Content-Type` header — this file is served back to browsers.
    """
    user = require_user(request)
    data = await request.body()
    if not data:
        raise ApiError(400, "VALIDATION_ERROR", "The image was empty.")
    if len(data) > image_store.MAX_BYTES:
        raise ApiError(413, "IMAGE_TOO_LARGE", "That photo is too large to keep.")
    try:
        stored = image_store.save(user["id"], data)
    except ValueError as exc:
        raise ApiError(400, "UNSUPPORTED_IMAGE",
                       "Use a JPEG, PNG or WebP image.") from exc

    previous = None
    with connect() as conn:
        row = conn.execute("SELECT avatar FROM users WHERE id=?", (user["id"],)).fetchone()
        old = _avatar_payload(row["avatar"] if row else None)
        if old.get("kind") == "photo":
            previous = old.get("key")
        payload = {"kind": "photo", "key": stored["key"], "url": stored["url"]}
        conn.execute("UPDATE users SET avatar=? WHERE id=?",
                     (json.dumps(payload, ensure_ascii=False), user["id"]))
    # Replacing a photo removes the old file; leaving it behind would keep every
    # picture the person ever tried, forever.
    if previous and previous != stored["key"]:
        image_store.delete(previous)
    return ok(request, {"avatar": payload, "bytes": stored["bytes"]}, "created", 201)


@router.patch("/avatar")
async def set_avatar(request: Request):
    """Pick a drawn look, or go back to initials. Photos go through POST."""
    user = require_user(request)
    payload = await body(request)
    kind = str(payload.get("kind") or "").strip()
    if kind == "initials":
        new = {"kind": "initials"}
    elif kind == "drawn":
        new = {"kind": "drawn", **content.normalise_avatar(payload)}
    elif kind == "photo":
        # Re-selecting a photo the account already has, without re-uploading.
        key = str(payload.get("key") or "")
        if not image_store.KEY_RE.match(key):
            raise ApiError(400, "VALIDATION_ERROR", "Unknown photo.")
        if image_store.open_bytes(key) is None:
            raise ApiError(404, "NOT_FOUND", "That photo is no longer stored.")
        new = {"kind": "photo", "key": key, "url": f"{API_PREFIX}/avatars/{key}"}
    else:
        raise ApiError(400, "VALIDATION_ERROR",
                       "Choose `drawn`, `photo` or `initials`.")

    previous = None
    with connect() as conn:
        row = conn.execute("SELECT avatar FROM users WHERE id=?", (user["id"],)).fetchone()
        old = _avatar_payload(row["avatar"] if row else None)
        if old.get("kind") == "photo" and new.get("key") != old.get("key"):
            previous = old.get("key")
        conn.execute("UPDATE users SET avatar=? WHERE id=?",
                     (json.dumps(new, ensure_ascii=False), user["id"]))
    if previous:
        image_store.delete(previous)
    return ok(request, {"avatar": new})


@account_router.get("/avatars/{key}")
async def avatar_image(key: str):
    """Serve a profile photo.

    Unauthenticated on purpose: `<img src>` cannot send an Authorization header,
    and this app has no cookie session. The defence is the key — 24 random hex
    characters, unlisted, and only reachable if someone was given the URL. That
    is the same trade every CDN-backed avatar makes.
    """
    found = image_store.open_bytes(key)
    if not found:
        raise ApiError(404, "NOT_FOUND", "Image not found.")
    data, mime = found
    from fastapi.responses import Response
    return Response(content=data, media_type=mime,
                    headers={"Cache-Control": "public, max-age=31536000, immutable"})


@router.post("/attestation")
async def attestation(request: Request):
    user = require_user(request)
    payload = await body(request)
    age_ok = bool(payload.get("age_verified") or payload.get("is_adult"))
    region = str(payload.get("region") or "").upper()
    if not age_ok:
        raise ApiError(403, "AGE_REQUIRED", "WithYou is only available to adults (18+).")
    if region not in REGIONS:
        raise ApiError(400, "VALIDATION_ERROR", "Choose your region so we can show the right support.")
    with connect() as conn:
        conn.execute(
            "UPDATE users SET age_verified=1, region=?, locale=?, timezone=?, tz_offset_minutes=?"
            " WHERE id=?",
            (region, locales.normalise(payload.get("locale") or user.get("locale") or "en"),
             str(payload.get("timezone") or user.get("timezone") or "UTC"),
             int(payload.get("tz_offset_minutes") or 0), user["id"]),
        )
        fresh = dict(conn.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone())
    return ok(request, {"user": public_user(fresh)})


@router.get("/me")
async def me(request: Request):
    user = require_user(request)
    with connect() as conn:
        fresh = dict(conn.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone())
        settings = ensure_memory_settings(conn, user["id"])
        comp = conn.execute("SELECT * FROM companions WHERE user_id=?", (user["id"],)).fetchone()
        conv = None
        if comp:
            conv = conn.execute(
                "SELECT * FROM conversations WHERE user_id=? AND companion_id=?"
                " ORDER BY created_at DESC LIMIT 1", (user["id"], comp["id"])
            ).fetchone()
        companion = None
        if comp:
            companion = dict(comp)
            companion["traits"] = json.loads(companion["traits"] or "[]")
            # Both of these are JSON strings in the row and objects on the wire.
            # Missing this here meant the chat rendered her face from a string
            # and fell back to the default — the look saved, but never showed.
            for field in ("avatar", "voice_profile"):
                raw_field = companion.get(field)
                if isinstance(raw_field, str):
                    try:
                        companion[field] = json.loads(raw_field) if raw_field else {}
                    except json.JSONDecodeError:
                        companion[field] = {}
            companion["level"] = services.level_info(fresh["xp"])
        usage = conn.execute(
            "SELECT * FROM usage_daily WHERE user_id=? AND bucket=?",
            (user["id"], day_bucket(fresh["tz_offset_minutes"])),
        ).fetchone()
        wallet = {"xp": fresh["xp"], "lumen": fresh["lumen"],
                  "level": services.level_info(fresh["xp"]),
                  "plus": is_plus(fresh),
                  "daily_limit": daily_reply_limit(fresh),
                  # "hard" on free (the 51st reply is refused), "soft" on paid
                  # tiers (past it, replies get lighter but keep coming).
                  "daily_mode": billing.text_limit(fresh, conn)["mode"],
                  "tier": billing.tier_of(fresh),
                  "replies_today": usage["replies"] if usage else 0,
                  "turns_today": usage["turns"] if usage else 0}
        data = {
            "user": public_user(fresh),
            "companion": companion,
            "conversation_id": conv["id"] if conv else None,
            "memory_settings": {
                "extraction_enabled": bool(settings["extraction_enabled"]),
                "retrieval_enabled": bool(settings["retrieval_enabled"]),
                "version": settings["version"],
            },
            "wallet": wallet,
            "subscription": services.subscription_payload(fresh),
        }
    return ok(request, data)


@account_router.get("/meta")
async def meta(request: Request):
    return ok(request, {
        "product": "WithYou",
        "version": "2.1",
        "levels": content.LEVELS,
        "relationship_types": content.RELATIONSHIP_TYPES,
        "traits": content.TRAITS,
        "moods": content.MOODS,
        "activities": content.DAILY_ACTIVITIES,
        "products": content.PRODUCTS,
        "rooms": content.ROOMS,
        "shop_items": content.SHOP_ITEMS,
        "regions": REGIONS,
        "lines": content.LINES,
        "safety": {
            "note": "Demo resource set. Production uses a reviewed, region-approved resource KB.",
            "regions": list(content.CRISIS_RESOURCES.keys()),
        },
        "limits": {"message_chars": 4000, "memories_per_turn": 3},
        "context_budget": content.CONTEXT_BUDGET,
        # The wardrobe of the face. Sent with `/meta` so the picker renders the
        # same list the server will validate against, and so adding a hair
        # colour later is a server change rather than a client release.
        "avatar_options": {
            "hair": content.AVATAR_HAIR,
            "hair_color": content.AVATAR_HAIR_COLOR,
            "skin": content.AVATAR_SKIN,
            "bg": content.AVATAR_BG,
            "default": content.AVATAR_DEFAULT,
        },
        # Whether this deployment lets a stranger in without an account — and
        # for how long, so the landing page can say it rather than surprise
        # someone when their guest session disappears.
        "demo": demo.describe(),
        # Which reply channel this deployment is actually running. The client
        # shows it in About and uses it to decide whether it may promise a
        # companion that composes its own answers; a key is never included.
        "ai": reply_engine.describe(),
        # One real line per supported language, in that language, so the
        # language picker can preview what the companion actually sounds like
        # rather than only naming the locale. Drawn from the same pack the
        # reply engine uses — a preview built from separate demo copy could
        # promise a register the companion does not speak in.
        "locales": [
            {
                "code": code,
                "opener": locales.pack(code)["openers"][0],
                "call_opener": (locales.pack(code).get("call_openers") or [""])[0],
            }
            for code in locales.SUPPORTED
        ],
    })