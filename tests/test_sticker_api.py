from collections.abc import Mapping
from datetime import UTC, datetime
from inspect import get_annotations
from pathlib import Path
from typing import TypeVar

from pydantic import TypeAdapter, ValidationError
import pytest

import nonebot
from nonebot.adapters import Bot as BaseBot
from nonebot.adapters.newtspeak.adapter import Adapter
from nonebot.adapters.newtspeak.api import get_api_handler
from nonebot.adapters.newtspeak.bot import Bot
from nonebot.adapters.newtspeak.config import ClientConfig
from nonebot.adapters.newtspeak.methods.sticker import _StickerApiMethods
from nonebot.adapters.newtspeak.model.base import JsonObject, JsonValue, Query
from nonebot.adapters.newtspeak.model.sticker import (
    AvailableStickers,
    CopyStickerItem,
    CreateStickerPack,
    GuildStickerPackBan,
    GuildStickerPackBanList,
    StickerItemView,
    StickerLibrary,
    StickerLibraryEntry,
    StickerPack,
    StickerPackList,
    StickerPackPreview,
    UpdateStickerItem,
    UpdateStickerPack,
)

T = TypeVar("T")
_TIMESTAMP = datetime(2026, 8, 29, tzinfo=UTC)


def _item_payload(item_id: str = "item-1") -> JsonObject:
    return {
        "id": item_id,
        "pack_id": "pack-1",
        "kind": "sticker",
        "name": "Wave",
        "content_hash": "a" * 64,
        "mark": "e_aaaaaaaaaaaa",
        "asset_id": "asset-1",
        "asset_url": "/public-assets/stickers/asset.webp",
        "width": 512,
        "height": 512,
        "animated": False,
        "sort_order": 3,
        "status": "active",
        "created_at": _TIMESTAMP.isoformat(),
        "updated_at": _TIMESTAMP.isoformat(),
    }


def _pack_payload(*, status: str = "active") -> JsonObject:
    return {
        "id": "pack-1",
        "owner_user_id": "user-1",
        "scope": "account",
        "kind": "sticker",
        "name": "Newts",
        "cover_custom": False,
        "allow_browse_full": True,
        "status": status,
        "item_count": 1,
        "items": [_item_payload()],
        "created_at": _TIMESTAMP.isoformat(),
        "updated_at": _TIMESTAMP.isoformat(),
    }


def _library_entry_payload() -> JsonObject:
    return {
        "pack_id": "pack-1",
        "status": "active",
        "installed_at": _TIMESTAMP.isoformat(),
        "sort_order": 0,
        "pack": _pack_payload(),
    }


def _ban_payload() -> JsonObject:
    return {
        "guild_id": "guild-1",
        "pack_id": "pack-1",
        "banned_by": "user-1",
        "reason": "spam",
        "created_at": _TIMESTAMP.isoformat(),
    }


def _sticker_bot(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[Bot, Adapter]:
    adapter = Adapter(nonebot.get_driver())
    bot = Bot(adapter, "bot-1", client_config)

    async def call_registered_api(
        bot: BaseBot,
        api: str,
        **data: object,
    ) -> object:
        return await get_api_handler(api)(bot, **data)

    monkeypatch.setattr(adapter, "_call_api", call_registered_api)
    return bot, adapter


async def test_sticker_requests_are_strict() -> None:
    with pytest.raises(ValidationError):
        CreateStickerPack.model_validate(
            {
                "name": "Newts",
                "kind": "sticker",
                "scope": "account",
                "unknown": True,
            }
        )

    with pytest.raises(ValidationError):
        CreateStickerPack.model_validate({"name": "Newts", "kind": "emoji", "scope": "account"})


async def test_pack_routes_preserve_typed_server_bodies(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot, adapter = _sticker_bot(client_config, monkeypatch)
    calls: list[tuple[str, str, Query | None, JsonValue]] = []

    async def request_api(
        client: ClientConfig,
        method: str,
        path: str,
        *,
        query: Query | None = None,
        body: JsonValue = None,
        response_type: TypeAdapter[T],
    ) -> T:
        assert client is client_config
        calls.append((method, path, query, body))
        if path == "/users/@me/sticker-packs":
            payload: JsonValue = (
                {"packs": [_pack_payload()]} if method == "GET" else _pack_payload()
            )
        elif method == "DELETE" and not path.endswith("/cover"):
            payload = _pack_payload(status="soft_deleted")
        else:
            payload = _pack_payload()
        return response_type.validate_python(payload)

    monkeypatch.setattr(adapter, "request_api", request_api)

    packs = await bot.get_own_sticker_packs()
    created = await bot.create_sticker_pack(
        CreateStickerPack(name="Newts", kind="sticker", scope="account")
    )
    updated = await bot.update_sticker_pack(
        "pack-1",
        UpdateStickerPack(description="Updated", cover_item_id=None),
    )
    without_cover = await bot.delete_sticker_pack_cover("pack-1")
    assert without_cover.status == "active"
    deleted = await bot.delete_sticker_pack("pack-1")
    restored = await bot.restore_sticker_pack("pack-1")

    assert isinstance(packs, StickerPackList)
    assert isinstance(created, StickerPack)
    assert isinstance(updated.items[0], StickerItemView)
    assert deleted.status == "soft_deleted"
    assert restored.status == "active"
    assert calls == [
        ("GET", "/users/@me/sticker-packs", None, None),
        (
            "POST",
            "/users/@me/sticker-packs",
            None,
            {"name": "Newts", "kind": "sticker", "scope": "account"},
        ),
        (
            "PATCH",
            "/users/@me/sticker-packs/pack-1",
            None,
            {"description": "Updated", "cover_item_id": None},
        ),
        ("DELETE", "/users/@me/sticker-packs/pack-1/cover", None, None),
        ("DELETE", "/users/@me/sticker-packs/pack-1", None, None),
        ("POST", "/users/@me/sticker-packs/pack-1/restore", None, None),
    ]


async def test_sticker_uploads_use_exact_multipart_fields_and_path_hook(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    bot, adapter = _sticker_bot(client_config, monkeypatch)
    uploads: list[tuple[str, str, bytes, str, str, Mapping[str, str] | None]] = []
    api_calls: list[str] = []

    async def upload_api(
        client: ClientConfig,
        method: str,
        path: str,
        content: bytes,
        *,
        filename: str,
        content_type: str = "application/octet-stream",
        fields: Mapping[str, str] | None = None,
        response_type: TypeAdapter[T],
    ) -> T:
        assert client is client_config
        uploads.append((method, path, content, filename, content_type, fields))
        payload = _pack_payload() if path.endswith("/cover") else _item_payload()
        return response_type.validate_python(payload)

    original_call_api = adapter._call_api

    async def record_call_api(bot: BaseBot, api: str, **data: object) -> object:
        api_calls.append(api)
        return await original_call_api(bot, api, **data)

    monkeypatch.setattr(adapter, "upload_api", upload_api)
    monkeypatch.setattr(adapter, "_call_api", record_call_api)
    item_path = tmp_path / "wave.webp"
    item_path.write_bytes(b"path-item")

    cover = await bot.upload_sticker_pack_cover(
        "pack-1",
        b"cover",
        filename="cover.png",
        content_type="image/png",
    )
    item = await bot.upload_sticker_item(
        "pack-1",
        b"item",
        name="Wave",
        sort_order=3,
        filename="wave.webp",
        content_type="image/webp",
    )
    path_item = await bot.upload_sticker_item_path(
        "pack-1",
        item_path,
        name="Path Wave",
        sort_order=4,
        content_type="image/webp",
    )

    assert isinstance(cover, StickerPack)
    assert isinstance(item, StickerItemView)
    assert isinstance(path_item, StickerItemView)
    assert uploads == [
        (
            "PUT",
            "/users/@me/sticker-packs/pack-1/cover",
            b"cover",
            "cover.png",
            "image/png",
            None,
        ),
        (
            "POST",
            "/users/@me/sticker-packs/pack-1/items",
            b"item",
            "wave.webp",
            "image/webp",
            {"name": "Wave", "sort_order": "3"},
        ),
        (
            "POST",
            "/users/@me/sticker-packs/pack-1/items",
            b"path-item",
            "wave.webp",
            "image/webp",
            {"name": "Path Wave", "sort_order": "4"},
        ),
    ]
    assert "upload_sticker_item_path" not in api_calls
    assert api_calls[-1] == "upload_sticker_item"

    await bot.upload_sticker_pack_cover_path("pack-1", item_path, content_type="image/webp")
    assert uploads[-1][2:] == (b"path-item", "wave.webp", "image/webp", None)
    await bot.upload_sticker_item("pack-1", b"plain")
    assert uploads[-1][-1] is None
    await bot.upload_sticker_item("pack-1", b"first", sort_order=0)
    assert uploads[-1][-1] == {"sort_order": "0"}


async def test_item_library_preview_and_availability_routes(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot, adapter = _sticker_bot(client_config, monkeypatch)
    calls: list[tuple[str, str, Query | None, JsonValue]] = []

    async def request_api(
        client: ClientConfig,
        method: str,
        path: str,
        *,
        query: Query | None = None,
        body: JsonValue = None,
        response_type: TypeAdapter[T],
    ) -> T:
        assert client is client_config
        calls.append((method, path, query, body))
        if method == "DELETE":
            payload: JsonValue = None
        elif path == "/users/@me/sticker-library":
            payload = {"library": [_library_entry_payload()]}
        elif path.startswith("/users/@me/sticker-library/"):
            payload = _library_entry_payload()
        elif path == "/users/@me/sticker-available":
            payload = {"packs": [_pack_payload()], "items": [_item_payload()]}
        elif path.startswith("/sticker-packs/"):
            payload = {
                "pack": _pack_payload(),
                "can_install": True,
                "can_copy": True,
                "is_owner": False,
                "already_installed": False,
            }
        else:
            payload = _item_payload()
        return response_type.validate_python(payload)

    monkeypatch.setattr(adapter, "request_api", request_api)

    updated = await bot.update_sticker_item(
        "pack-1", "item-1", UpdateStickerItem(name="Hello", sort_order=5)
    )
    copied = await bot.copy_sticker_item(
        "pack-1", CopyStickerItem(source_item_id="item-2", name="Copy")
    )
    await bot.delete_sticker_item("pack-1", "item-1")
    library = await bot.get_sticker_library(include_hidden=True)
    installed = await bot.install_sticker_pack("pack-1", guild_id="guild-1")
    await bot.uninstall_sticker_pack("pack-1")
    available = await bot.get_available_stickers(guild_id="guild-1", kind="sticker")
    preview = await bot.get_sticker_pack("pack-1", guild_id="guild-1", item_id="item-1")
    detail = await bot.get_sticker_item("item-1")

    assert isinstance(updated, StickerItemView)
    assert isinstance(copied, StickerItemView)
    assert isinstance(library, StickerLibrary)
    assert isinstance(installed, StickerLibraryEntry)
    assert isinstance(available, AvailableStickers)
    assert isinstance(preview, StickerPackPreview)
    assert isinstance(detail, StickerItemView)
    assert calls == [
        (
            "PATCH",
            "/users/@me/sticker-packs/pack-1/items/item-1",
            None,
            {"name": "Hello", "sort_order": 5},
        ),
        (
            "POST",
            "/users/@me/sticker-packs/pack-1/items/copy",
            None,
            {"source_item_id": "item-2", "name": "Copy"},
        ),
        (
            "DELETE",
            "/users/@me/sticker-packs/pack-1/items/item-1",
            None,
            None,
        ),
        (
            "GET",
            "/users/@me/sticker-library",
            {"include_hidden": "true"},
            None,
        ),
        (
            "PUT",
            "/users/@me/sticker-library/pack-1",
            {"guild_id": "guild-1"},
            None,
        ),
        ("DELETE", "/users/@me/sticker-library/pack-1", None, None),
        (
            "GET",
            "/users/@me/sticker-available",
            {"guild_id": "guild-1", "kind": "sticker"},
            None,
        ),
        (
            "GET",
            "/sticker-packs/pack-1",
            {"guild_id": "guild-1", "item_id": "item-1"},
            None,
        ),
        ("GET", "/sticker-items/item-1", None, None),
    ]

    await bot.get_available_stickers()
    await bot.get_sticker_pack("pack-1")
    assert calls[-2:] == [
        ("GET", "/users/@me/sticker-available", None, None),
        ("GET", "/sticker-packs/pack-1", None, None),
    ]


async def test_guild_sticker_pack_ban_routes(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot, adapter = _sticker_bot(client_config, monkeypatch)
    calls: list[tuple[str, str, JsonValue]] = []

    async def request_api(
        client: ClientConfig,
        method: str,
        path: str,
        *,
        query: Query | None = None,
        body: JsonValue = None,
        response_type: TypeAdapter[T],
    ) -> T:
        assert client is client_config
        assert query is None
        calls.append((method, path, body))
        if method == "GET":
            payload: JsonValue = {"bans": [_ban_payload()]}
        elif method == "PUT":
            payload = _ban_payload()
        else:
            payload = None
        return response_type.validate_python(payload)

    monkeypatch.setattr(adapter, "request_api", request_api)

    bans = await bot.get_guild_sticker_pack_bans("guild-1")
    ban = await bot.ban_guild_sticker_pack("guild-1", "pack-1", reason="spam")
    await bot.unban_guild_sticker_pack("guild-1", "pack-1")

    assert isinstance(bans, GuildStickerPackBanList)
    assert isinstance(ban, GuildStickerPackBan)
    assert calls == [
        ("GET", "/guilds/guild-1/sticker-pack-bans", None),
        (
            "PUT",
            "/guilds/guild-1/sticker-pack-bans/pack-1",
            {"reason": "spam"},
        ),
        ("DELETE", "/guilds/guild-1/sticker-pack-bans/pack-1", None),
    ]


async def test_sticker_method_annotations_are_runtime_values() -> None:
    annotations = get_annotations(_StickerApiMethods.get_available_stickers)

    assert annotations["kind"] is not None
    assert annotations["return"] is AvailableStickers
