from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, override

from pydantic import TypeAdapter, ValidationError
import pytest

import nonebot
from nonebot.adapters import Bot as BaseBot
from nonebot.adapters import Event as BaseEvent
from nonebot.adapters import Message as BaseMessage
from nonebot.adapters import MessageSegment as BaseMessageSegment
from nonebot.adapters.newtspeak.adapter import Adapter
from nonebot.adapters.newtspeak.api import get_api_handler
from nonebot.adapters.newtspeak.config import ClientConfig
from nonebot.adapters.newtspeak.exception import ApiNotAvailable
from nonebot.adapters.newtspeak.methods.resource import _ResourceApiMethods
from nonebot.adapters.newtspeak.model.base import JsonObject, JsonValue, Query
from nonebot.adapters.newtspeak.model.common import Guild, Member
from nonebot.adapters.newtspeak.model.resource import (
    ChannelPosition,
    ChannelUnlockResult,
    ChannelUnlockStatus,
    GuildAssetUpload,
    GuildBannerAdd,
    GuildBannerCollection,
    GuildBannerList,
    InviteInfo,
    InvitePreview,
    ReorderGuildBanners,
    RolePosition,
    UpdateGuild,
    UpdateOwnNameStyle,
)

_TIMESTAMP = datetime(2026, 8, 29, tzinfo=UTC)


class _ResourceBot(_ResourceApiMethods):
    @override
    async def send(
        self,
        event: BaseEvent,
        message: str | BaseMessage[Any] | BaseMessageSegment[Any],
        **kwargs: Any,
    ) -> object:
        return event, message, kwargs


def _guild_payload(*, icon_url: str = "", banner_url: str = "") -> JsonObject:
    return {
        "id": "guild-1",
        "name": "NewtSpeak",
        "owner_user_id": "user-1",
        "icon_url": icon_url,
        "banner_url": banner_url,
        "created_at": _TIMESTAMP.isoformat(),
        "updated_at": _TIMESTAMP.isoformat(),
    }


def _banner_payload(banner_id: str, position: int) -> JsonObject:
    return {
        "id": banner_id,
        "guild_id": "guild-1",
        "url": f"/public-assets/profile/{banner_id}.png",
        "position": position,
        "created_at": _TIMESTAMP.isoformat(),
        "updated_at": _TIMESTAMP.isoformat(),
    }


def _resource_bot(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[_ResourceBot, Adapter]:
    adapter = Adapter(nonebot.get_driver())
    bot = _ResourceBot(adapter, "bot-1")
    bot.client = client_config

    async def call_registered_api(
        bot: BaseBot,
        api: str,
        **data: object,
    ) -> object:
        return await get_api_handler(api)(bot, **data)

    monkeypatch.setattr(adapter, "_call_api", call_registered_api)
    return bot, adapter


async def test_channel_and_role_resource_methods(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot, adapter = _resource_bot(client_config, monkeypatch)
    captured: list[tuple[str, str, JsonValue]] = []
    responses: dict[tuple[str, str], JsonValue] = {
        ("PATCH", "/guilds/guild-1/channels"): None,
        ("POST", "/channels/channel-1/unlock"): {
            "channel_id": "channel-1",
            "unlocked": True,
            "already": False,
        },
        ("GET", "/channels/channel-1/unlock-status"): {
            "channel_id": "channel-1",
            "locked": True,
            "unlocked": True,
        },
        ("PATCH", "/guilds/guild-1/roles"): None,
    }

    async def request_api[T](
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
        captured.append((method, path, body))
        return response_type.validate_python(responses[(method, path)])

    monkeypatch.setattr(adapter, "request_api", request_api)

    await bot.reorder_channels(
        "guild-1",
        [
            ChannelPosition(id="channel-1", position=2),
            ChannelPosition(id="channel-2", position=0, parent_id="category-1"),
        ],
    )
    unlocked = await bot.unlock_channel("channel-1", "correct horse")
    status = await bot.get_channel_unlock_status("channel-1")
    await bot.reorder_roles("guild-1", [RolePosition(id="role-1", position=3)])

    assert isinstance(unlocked, ChannelUnlockResult)
    assert unlocked.already is False
    assert isinstance(status, ChannelUnlockStatus)
    assert status.locked is True
    assert captured == [
        (
            "PATCH",
            "/guilds/guild-1/channels",
            [
                {"id": "channel-1", "position": 2},
                {
                    "id": "channel-2",
                    "position": 0,
                    "parent_id": "category-1",
                },
            ],
        ),
        (
            "POST",
            "/channels/channel-1/unlock",
            {"password": "correct horse"},
        ),
        ("GET", "/channels/channel-1/unlock-status", None),
        (
            "PATCH",
            "/guilds/guild-1/roles",
            [{"id": "role-1", "position": 3}],
        ),
    ]


async def test_guild_asset_methods_preserve_server_responses(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    bot, adapter = _resource_bot(client_config, monkeypatch)
    requests: list[tuple[str, str]] = []
    uploads: list[tuple[str, str, bytes, str, str]] = []

    async def request_api[T](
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
        assert body is None
        requests.append((method, path))
        return response_type.validate_python(_guild_payload())

    async def upload_api[T](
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
        assert fields is None
        uploads.append((method, path, content, filename, content_type))
        asset = "icon" if path.endswith("/icon") else "banner"
        return response_type.validate_python(
            {
                "url": f"/public-assets/profile/{filename}",
                "guild": _guild_payload(
                    icon_url=f"/{asset}" if asset == "icon" else "",
                    banner_url=f"/{asset}" if asset == "banner" else "",
                ),
            }
        )

    monkeypatch.setattr(adapter, "request_api", request_api)
    monkeypatch.setattr(adapter, "upload_api", upload_api)
    icon_path = tmp_path / "icon.webp"
    banner_path = tmp_path / "banner.gif"
    icon_path.write_bytes(b"path-icon")
    banner_path.write_bytes(b"path-banner")

    icon = await bot.upload_guild_icon(
        "guild-1",
        b"icon",
        filename="new-icon.png",
        content_type="image/png",
    )
    icon_from_path = await bot.upload_guild_icon_path(
        "guild-1", icon_path, content_type="image/webp"
    )
    banner = await bot.upload_guild_banner("guild-1", b"banner")
    banner_from_path = await bot.upload_guild_banner_path("guild-1", banner_path)
    icon_deleted = await bot.delete_guild_icon("guild-1")
    banner_deleted = await bot.delete_guild_banner("guild-1")

    assert all(
        isinstance(result, GuildAssetUpload)
        for result in (icon, icon_from_path, banner, banner_from_path)
    )
    assert isinstance(icon_deleted, Guild)
    assert isinstance(banner_deleted, Guild)
    assert requests == [
        ("DELETE", "/guilds/guild-1/icon"),
        ("DELETE", "/guilds/guild-1/banner"),
    ]
    assert uploads == [
        (
            "POST",
            "/guilds/guild-1/icon",
            b"icon",
            "new-icon.png",
            "image/png",
        ),
        (
            "POST",
            "/guilds/guild-1/icon",
            b"path-icon",
            "icon.webp",
            "image/webp",
        ),
        (
            "POST",
            "/guilds/guild-1/banner",
            b"banner",
            "banner.png",
            "application/octet-stream",
        ),
        (
            "POST",
            "/guilds/guild-1/banner",
            b"path-banner",
            "banner.gif",
            "application/octet-stream",
        ),
    ]


async def test_multi_banner_methods_use_typed_collection_responses(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    bot, adapter = _resource_bot(client_config, monkeypatch)
    banner_1 = _banner_payload("banner-1", 0)
    banner_2 = _banner_payload("banner-2", 1)
    requests: list[tuple[str, str, JsonValue]] = []
    uploads: list[tuple[str, bytes, str]] = []

    async def request_api[T](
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
        requests.append((method, path, body))
        if method == "GET":
            payload: JsonValue = {
                "guild_id": "guild-1",
                "banners": [banner_1],
                "limit": 10,
            }
        else:
            payload = {"banners": [banner_2, banner_1]}
        return response_type.validate_python(payload)

    async def upload_api[T](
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
        assert method == "POST"
        assert content_type == "application/octet-stream"
        assert fields is None
        uploads.append((path, content, filename))
        return response_type.validate_python({"banner": banner_2, "banners": [banner_1, banner_2]})

    monkeypatch.setattr(adapter, "request_api", request_api)
    monkeypatch.setattr(adapter, "upload_api", upload_api)
    file_path = tmp_path / "second.png"
    file_path.write_bytes(b"second")

    banners = await bot.get_guild_banners("guild-1")
    added = await bot.add_guild_banner("guild-1", b"first", filename="first.png")
    added_from_path = await bot.add_guild_banner_path("guild-1", file_path)
    reordered = await bot.reorder_guild_banners(
        "guild-1",
        ReorderGuildBanners(banner_ids=["banner-2", "banner-1"]),
    )
    removed = await bot.remove_guild_banner("guild-1", "banner-2")

    assert isinstance(banners, GuildBannerList)
    assert banners.limit == 10
    assert isinstance(added, GuildBannerAdd)
    assert isinstance(added_from_path, GuildBannerAdd)
    assert isinstance(reordered, GuildBannerCollection)
    assert isinstance(removed, GuildBannerCollection)
    assert uploads == [
        ("/guilds/guild-1/banners", b"first", "first.png"),
        ("/guilds/guild-1/banners", b"second", "second.png"),
    ]
    assert requests == [
        ("GET", "/guilds/guild-1/banners", None),
        (
            "PATCH",
            "/guilds/guild-1/banners",
            {"banner_ids": ["banner-2", "banner-1"]},
        ),
        ("DELETE", "/guilds/guild-1/banners/banner-2", None),
    ]


async def test_name_style_and_invite_methods_follow_bot_routes(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot, adapter = _resource_bot(client_config, monkeypatch)
    captured: list[tuple[str, str, JsonValue]] = []

    async def request_api[T](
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
        captured.append((method, path, body))
        if method == "PATCH":
            payload: JsonValue = {
                "id": "member-1",
                "guild_id": "guild-1",
                "user_id": "bot-1",
                "nickname": "NewtBot",
                "name_style_role_id": None,
                "created_at": _TIMESTAMP.isoformat(),
            }
        elif path.endswith("/preview"):
            payload = {
                "code": "invite-code",
                "expires_at": None,
                "guild": {
                    "id": "guild-1",
                    "name": "NewtSpeak",
                    "member_count": 42,
                },
                "description": "A focused engineering community",
                "notices": [
                    {
                        "kind": "AGREEMENT",
                        "title": "Code of conduct",
                        "body": "Be constructive.",
                    }
                ],
                "already_member": False,
                "banned": False,
            }
        elif method == "DELETE":
            payload = None
        else:
            payload = {
                "code": "invite-code",
                "expires_at": None,
                "max_uses": 0,
                "uses": 2,
                "guild": {
                    "id": "guild-1",
                    "name": "NewtSpeak",
                    "icon": None,
                    "member_count": 42,
                },
            }
        return response_type.validate_python(payload)

    monkeypatch.setattr(adapter, "request_api", request_api)

    member = await bot.update_own_name_style("guild-1", UpdateOwnNameStyle(role_id=None))
    invite_info = await bot.get_invite("invite-code")
    invite_preview = await bot.preview_invite("invite-code")
    await bot.delete_guild_invite("guild-1", "invite-code")

    assert isinstance(member, Member)
    assert member.name_style_role_id is None
    assert isinstance(invite_info, InviteInfo)
    assert invite_info.guild.member_count == 42
    assert isinstance(invite_preview, InvitePreview)
    assert invite_preview.notices[0].kind == "AGREEMENT"
    assert captured == [
        (
            "PATCH",
            "/guilds/guild-1/members/@me/name-style",
            {"role_id": None},
        ),
        ("GET", "/invites/invite-code", None),
        ("GET", "/invites/invite-code/preview", None),
        ("DELETE", "/guilds/guild-1/invites/invite-code", None),
    ]


def test_resource_request_models_reject_unknown_fields() -> None:
    update = UpdateGuild(
        default_channel_id="",
        restriction_badge_visible=False,
    )
    assert update.model_dump(exclude_unset=True) == {
        "restriction_badge_visible": False,
        "default_channel_id": "",
    }
    with pytest.raises(ValidationError):
        ChannelPosition.model_validate({"id": "channel-1", "position": 0, "future_field": 1})


@pytest.mark.parametrize(
    "method_name",
    [
        "upload_guild_icon_path",
        "upload_guild_banner_path",
        "add_guild_banner_path",
    ],
)
def test_path_upload_helpers_are_not_api_methods(method_name: str) -> None:
    with pytest.raises(ApiNotAvailable):
        get_api_handler(method_name)
