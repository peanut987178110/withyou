"""Avatars: her four ids, your photo, and the rules around both."""
from __future__ import annotations

import json
import struct
import zlib

import pytest

from conftest import make_companion, register


def png(width: int = 8, height: int = 8, colour: tuple[int, int, int] = (89, 104, 239)) -> bytes:
    """A real (tiny) PNG, so the magic-number sniffer has something to read."""
    def chunk(kind: bytes, payload: bytes) -> bytes:
        body = kind + payload
        return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    raw = b""
    for _ in range(height):
        raw += b"\x00" + bytes(colour) * width
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b""))


# ------------------------------------------------------------- her look

def test_meta_offers_every_part_of_the_face(client):
    opts = client.get("/api/v1/meta").json()["data"]["avatar_options"]
    assert len(opts["hair"]) >= 4
    assert len(opts["hair_color"]) >= 4
    assert len(opts["skin"]) >= 4
    assert len(opts["bg"]) >= 4
    # Every colour option carries the two stops the CSS needs.
    for entry in opts["hair_color"] + opts["skin"]:
        assert entry["from"] and entry["to"]


def test_a_new_companion_arrives_with_a_face(client):
    user = register(client)
    comp = make_companion(client, user["headers"])
    avatar = comp["companion"].get("avatar")
    assert isinstance(avatar, dict)
    for field in ("hair", "hair_color", "skin", "bg"):
        assert avatar.get(field)


def test_creation_accepts_a_chosen_face(client):
    user = register(client)
    res = client.post("/api/v1/companions", headers=user["headers"],
                      json={"name": "Nova", "traits": ["Playful"],
                            "avatar": {"hair": "curls", "hair_color": "plum",
                                       "skin": "deep", "bg": "dusk"}})
    assert res.status_code == 201, res.text
    avatar = res.json()["data"]["companion"]["avatar"]
    assert avatar == {"hair": "curls", "hair_color": "plum",
                      "skin": "deep", "bg": "dusk"}


def test_one_field_does_not_reset_the_rest(client):
    user = register(client)
    comp = make_companion(client, user["headers"])
    res = client.patch(f"/api/v1/companions/{comp['companion_id']}",
                       headers=user["headers"], json={"avatar": {"hair": "bun"}})
    assert res.status_code == 200, res.text
    avatar = res.json()["data"]["companion"]["avatar"]
    assert avatar["hair"] == "bun"
    # The others are what they were; the client sent only one.
    assert avatar["skin"] == comp["companion"]["avatar"]["skin"]
    assert avatar["bg"] == comp["companion"]["avatar"]["bg"]


def test_unknown_values_fall_back_instead_of_failing(client):
    user = register(client)
    comp = make_companion(client, user["headers"])
    res = client.patch(f"/api/v1/companions/{comp['companion_id']}",
                       headers=user["headers"],
                       json={"avatar": {"hair": "mohawk", "skin": "green"}})
    assert res.status_code == 200, res.text
    avatar = res.json()["data"]["companion"]["avatar"]
    assert avatar["hair"] != "mohawk"
    assert avatar["skin"] != "green"


def test_patch_still_respects_the_version_gate(client):
    user = register(client)
    comp = make_companion(client, user["headers"])
    res = client.patch(f"/api/v1/companions/{comp['companion_id']}",
                       headers=user["headers"],
                       json={"avatar": {"hair": "long"}, "version": 999})
    assert res.status_code == 409
    assert res.json()["code"] == "CONFLICT"


# ------------------------------------------------------------ your photo

def test_avatar_starts_as_initials(client):
    user = register(client)
    me = client.get("/api/v1/auth/me", headers=user["headers"]).json()["data"]["user"]
    assert me["avatar"] in ({}, {"kind": "initials"}, None) or me["avatar"].get("kind") == "initials"


def test_uploading_a_photo_stores_a_key_not_a_blob(client):
    user = register(client)
    res = client.post("/api/v1/auth/avatar", headers=user["headers"], content=png())
    assert res.status_code == 201, res.text
    avatar = res.json()["data"]["avatar"]
    assert avatar["kind"] == "photo"
    assert avatar["key"].endswith(".png")
    assert avatar["url"].endswith(avatar["key"])

    me = client.get("/api/v1/auth/me", headers=user["headers"]).json()["data"]["user"]
    assert me["avatar"]["key"] == avatar["key"]
    # The row holds a key, not the image.
    assert len(json.dumps(me["avatar"])) < 400


def test_the_photo_comes_back_out_of_the_public_url(client):
    user = register(client)
    avatar = client.post("/api/v1/auth/avatar", headers=user["headers"],
                         content=png()).json()["data"]["avatar"]
    res = client.get(avatar["url"])
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("image/png")
    assert res.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_the_public_url_does_not_need_a_token_but_does_need_the_key(client):
    user = register(client)
    avatar = client.post("/api/v1/auth/avatar", headers=user["headers"],
                         content=png()).json()["data"]["avatar"]
    assert client.get(avatar["url"]).status_code == 200          # no Authorization
    assert client.get("/api/v1/avatars/not-a-key.png").status_code == 404
    assert client.get("/api/v1/avatars/" + "a" * 24 + ".png").status_code == 404


def test_a_file_that_is_not_an_image_is_refused(client):
    user = register(client)
    res = client.post("/api/v1/auth/avatar", headers=user["headers"],
                      content=b"PK\x03\x04 this is a zip, not a photo")
    assert res.status_code == 400
    assert res.json()["code"] == "UNSUPPORTED_IMAGE"


def test_the_header_cannot_make_a_zip_into_a_photo(client):
    user = register(client)
    res = client.post("/api/v1/auth/avatar", headers={**user["headers"],
                                                      "Content-Type": "image/jpeg"},
                      content=b"not an image at all")
    assert res.status_code == 400


def test_an_oversized_photo_is_refused_before_it_is_written(client):
    from app import image_store

    user = register(client)
    big = png() + b"\x00" * (image_store.MAX_BYTES + 1)
    res = client.post("/api/v1/auth/avatar", headers=user["headers"], content=big)
    assert res.status_code == 413
    assert res.json()["code"] == "IMAGE_TOO_LARGE"


def test_replacing_a_photo_deletes_the_old_file(client):
    from app import image_store

    user = register(client)
    first = client.post("/api/v1/auth/avatar", headers=user["headers"],
                        content=png()).json()["data"]["avatar"]
    assert image_store.open_bytes(first["key"]) is not None
    second = client.post("/api/v1/auth/avatar", headers=user["headers"],
                         content=png(colour=(200, 120, 90))).json()["data"]["avatar"]
    assert image_store.open_bytes(second["key"]) is not None
    assert image_store.open_bytes(first["key"]) is None


def test_switching_to_a_drawn_face_removes_the_photo(client):
    from app import image_store

    user = register(client)
    photo = client.post("/api/v1/auth/avatar", headers=user["headers"],
                        content=png()).json()["data"]["avatar"]
    res = client.patch("/api/v1/auth/avatar", headers=user["headers"],
                       json={"kind": "drawn", "hair": "bun", "skin": "olive"})
    assert res.status_code == 200, res.text
    me = client.get("/api/v1/auth/me", headers=user["headers"]).json()["data"]["user"]
    assert me["avatar"]["kind"] == "drawn"
    assert me["avatar"]["hair"] == "bun"
    assert image_store.open_bytes(photo["key"]) is None


def test_going_back_to_initials_is_allowed(client):
    user = register(client)
    client.post("/api/v1/auth/avatar", headers=user["headers"], content=png())
    res = client.patch("/api/v1/auth/avatar", headers=user["headers"],
                       json={"kind": "initials"})
    assert res.status_code == 200
    assert res.json()["data"]["avatar"]["kind"] == "initials"


def test_an_unknown_kind_is_rejected(client):
    user = register(client)
    res = client.patch("/api/v1/auth/avatar", headers=user["headers"],
                       json={"kind": "hologram"})
    assert res.status_code == 400
    assert res.json()["code"] == "VALIDATION_ERROR"


def test_a_photo_key_from_someone_else_can_be_selected_only_if_it_exists(client):
    """The key is the capability, so a made-up one must not be accepted."""
    user = register(client)
    res = client.patch("/api/v1/auth/avatar", headers=user["headers"],
                       json={"kind": "photo", "key": "b" * 24 + ".png"})
    assert res.status_code == 404
