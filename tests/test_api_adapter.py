from datetime import UTC, datetime
from uuid import uuid4

from nonebot.drivers import Request, Response
from nonebug import App
from pydantic import TypeAdapter
import pytest

import nonebot
from nonebot.adapters.newtspeak.adapter import Adapter
from nonebot.adapters.newtspeak.bot import Bot
from nonebot.adapters.newtspeak.config import ClientConfig
from nonebot.adapters.newtspeak.event import InteractionCreateEvent
from nonebot.adapters.newtspeak.exception import ActionFailed, NetworkError
from nonebot.adapters.newtspeak.model.api import (
    ChannelDetail,
    CreateRole,
    GuildDetail,
    UpdateChannel,
    UpdateMember,
    UpdateRole,
)
from nonebot.adapters.newtspeak.model.base import JsonValue
from nonebot.adapters.newtspeak.model.common import (
    Channel,
    Guild,
    Member,
    MessagePayload,
    Role,
)
from nonebot.adapters.newtspeak.model.gateway import (
    InteractionMember,
    InteractionPayload,
)


async def test_typed_bot_method_uses_nonebot_api_hooks(
    app: App,
    client_config: ClientConfig,
    message_payload: MessagePayload,
) -> None:
    async with app.test_api() as context:
        adapter = context.create_adapter(base=Adapter)
        bot = context.create_bot(
            base=Bot,
            adapter=adapter,
            self_id="bot-1",
            client=client_config,
        )
        _ = context.should_call_api(
            "get_message",
            {"channel_id": "channel-1", "message_id": "message-1"},
            result=message_payload,
            adapter=adapter,
        )

        result = await bot.get_message(
            channel_id="channel-1",
            message_id="message-1",
        )

        assert result is message_payload


async def test_update_channel_preserves_explicit_null(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter = Adapter(nonebot.get_driver())
    bot = Bot(adapter, "bot-1", client_config)
    timestamp = datetime(2026, 8, 29, tzinfo=UTC)
    channel = Channel(
        id="channel-1",
        guild_id="guild-1",
        name="general",
        type="TEXT",
        created_at=timestamp,
        updated_at=timestamp,
    )
    captured: list[object] = []

    async def request_api(
        client: ClientConfig,
        method: str,
        path: str,
        *,
        query: object = None,
        body: object = None,
        response_type: object = None,
    ) -> Channel:
        assert client is client_config
        assert method == "PATCH"
        assert path == "/channels/channel-1"
        assert query is None
        assert response_type is not None
        captured.append(body)
        return channel

    monkeypatch.setattr(adapter, "request_api", request_api)

    result = await bot.update_channel(
        channel_id="channel-1",
        update=UpdateChannel(parent_id=None),
    )

    assert result is channel
    assert captured == [{"parent_id": None}]


async def test_role_requests_include_protocol_defaults(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter = Adapter(nonebot.get_driver())
    bot = Bot(adapter, "bot-1", client_config)
    timestamp = datetime(2026, 8, 29, tzinfo=UTC)
    role = Role(
        id="role-1",
        guild_id="guild-1",
        name="Member",
        permissions=0,
        position=1,
        created_at=timestamp,
        updated_at=timestamp,
    )
    captured: list[object] = []

    async def request_api(
        client: ClientConfig,
        method: str,
        path: str,
        *,
        query: object = None,
        body: object = None,
        response_type: object = None,
    ) -> Role:
        assert client is client_config
        assert method in {"POST", "PATCH"}
        assert path.startswith("/guilds/guild-1/roles")
        assert query is None
        assert response_type is not None
        captured.append(body)
        return role

    monkeypatch.setattr(adapter, "request_api", request_api)

    await bot.create_role("guild-1", CreateRole(name="Member"))
    await bot.update_role("guild-1", "role-1", UpdateRole(name="Member"))

    assert captured == [
        {
            "name": "Member",
            "permissions": 0,
            "position": 1,
        },
        {
            "name": "Member",
            "permissions": 0,
            "position": 1,
        },
    ]


async def test_send_message_includes_generated_nonce(
    client_config: ClientConfig,
    message_payload: MessagePayload,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter = Adapter(nonebot.get_driver())
    bot = Bot(adapter, "bot-1", client_config)
    captured: list[JsonValue] = []

    async def request_api(
        client: ClientConfig,
        method: str,
        path: str,
        *,
        query: object = None,
        body: JsonValue = None,
        response_type: object = None,
    ) -> MessagePayload:
        assert client is client_config
        assert method == "POST"
        assert path == "/channels/channel-1/messages"
        assert query is None
        assert response_type is not None
        captured.append(body)
        return message_payload

    monkeypatch.setattr(adapter, "request_api", request_api)

    await bot.send_message("channel-1", "hello")

    assert isinstance(captured[0], dict)
    nonce = captured[0].get("nonce")
    assert isinstance(nonce, str) and nonce


async def test_message_visibility_is_exposed_for_send_and_edit(
    client_config: ClientConfig,
    message_payload: MessagePayload,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter = Adapter(nonebot.get_driver())
    bot = Bot(adapter, "bot-1", client_config)
    captured: list[JsonValue] = []

    async def request_api(
        client: ClientConfig,
        method: str,
        path: str,
        *,
        query: object = None,
        body: JsonValue = None,
        response_type: object = None,
    ) -> MessagePayload:
        assert client is client_config
        assert method in {"POST", "PATCH"}
        assert path.startswith("/channels/channel-1/messages")
        assert query is None
        assert response_type is not None
        captured.append(body)
        return message_payload

    monkeypatch.setattr(adapter, "request_api", request_api)

    await bot.send_message(
        "channel-1",
        "visible",
        visible_role_ids=["role-1"],
        visible_user_ids=["user-1"],
    )
    await bot.edit_message(
        "channel-1",
        "message-1",
        visible_role_ids=[],
        visible_user_ids=["user-2"],
    )

    assert isinstance(captured[0], dict)
    assert captured[0]["visible_role_ids"] == ["role-1"]
    assert captured[0]["visible_user_ids"] == ["user-1"]
    assert captured[1] == {
        "visible_role_ids": [],
        "visible_user_ids": ["user-2"],
    }


async def test_resource_detail_and_member_update_response_models(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter = Adapter(nonebot.get_driver())
    bot = Bot(adapter, "bot-1", client_config)
    timestamp = datetime(2026, 8, 29, tzinfo=UTC)
    guild = Guild(
        id="guild-1",
        name="NewtSpeak",
        owner_user_id="user-1",
        created_at=timestamp,
        updated_at=timestamp,
    )
    channel = Channel(
        id="channel-1",
        guild_id="guild-1",
        name="general",
        type="TEXT",
        created_at=timestamp,
        updated_at=timestamp,
    )
    member = Member(
        id="member-1",
        guild_id="guild-1",
        user_id="user-1",
        nickname="New Name",
        created_at=timestamp,
    )
    response_payloads: dict[str, JsonValue] = {
        "/guilds/guild-1": {
            "guild": guild.model_dump(mode="json"),
            "member_count": 3,
            "banners": [],
        },
        "/channels/channel-1": {
            "channel": channel.model_dump(mode="json"),
            "permissions": "1024",
            "locked": False,
            "unlocked": True,
        },
        "/guilds/guild-1/channels/channel-1/overwrites": [
            {
                "id": "overwrite-1",
                "channel_id": "channel-1",
                "type": "ROLE",
                "target_id": "role-1",
                "target_name": "Verified",
                "allow": 1024,
                "deny": 0,
                "allow_str": "1024",
                "deny_str": "0",
            }
        ],
        "/channels/channel-1/attachments/presign": {
            "attachment_id": "attachment-1",
            "upload_url": ("/bot-api/v1/attachments/attachment-1/content?token=upload-token"),
            "expires_at": timestamp.isoformat(),
            "preview": "",
        },
        "/guilds/guild-1/members/member-1": member.model_dump(mode="json"),
    }

    async def request_api(
        client: ClientConfig,
        method: str,
        path: str,
        *,
        query: object = None,
        body: JsonValue = None,
        response_type: TypeAdapter[object] | None = None,
    ) -> object:
        assert client is client_config
        assert query is None
        assert response_type is not None
        if method == "PATCH":
            assert body == {"nickname": "New Name"}
        elif path.endswith("/attachments/presign"):
            assert body == {
                "filename": "report.bin",
                "size": 7,
                "mime": "application/octet-stream",
            }
        return response_type.validate_python(response_payloads[path])

    monkeypatch.setattr(adapter, "request_api", request_api)

    guild_detail = await bot.get_guild("guild-1")
    channel_detail = await bot.get_channel("channel-1")
    overwrites = await bot.get_channel_overwrites("guild-1", "channel-1")
    upload = await bot.presign_attachment(
        "channel-1",
        filename="report.bin",
        size=7,
    )
    updated_member = await bot.update_member(
        "guild-1",
        "member-1",
        UpdateMember(nickname="New Name"),
    )

    assert isinstance(guild_detail, GuildDetail)
    assert guild_detail.guild == guild
    assert isinstance(channel_detail, ChannelDetail)
    assert channel_detail.channel == channel
    assert overwrites[0].target_name == "Verified"
    assert upload.preview == ""
    assert updated_member == member


async def test_upload_content_authenticates_only_same_origin_urls(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter = Adapter(nonebot.get_driver())
    requests: list[Request] = []

    async def request(request: Request) -> Response:
        requests.append(request)
        return Response(204)

    monkeypatch.setattr(adapter, "request", request)

    await adapter.upload_content(
        client_config,
        "/bot-api/v1/attachments/attachment-1/content?token=secret",
        b"payload",
    )
    await adapter.upload_content(
        client_config,
        "https://objects.example/upload?signature=secret",
        b"payload",
    )
    await adapter.upload_content(
        client_config,
        "//objects.example/network-path?signature=secret",
        b"payload",
    )
    await adapter.upload_content(
        client_config,
        "HTTPS://OBJECTS.EXAMPLE/case-insensitive?signature=secret",
        b"payload",
    )
    await adapter.upload_content(
        client_config,
        "https://newtspeak.example/bot-api/v1/attachments/attachment-2/content",
        b"payload",
    )

    assert str(requests[0].url) == (
        "https://newtspeak.example/bot-api/v1/attachments/attachment-1/content?token=secret"
    )
    assert requests[0].headers["Authorization"].startswith("Bot ")
    assert str(requests[1].url) == "https://objects.example/upload?signature=secret"
    assert "Authorization" not in requests[1].headers
    assert str(requests[2].url) == ("https://objects.example/network-path?signature=secret")
    assert "Authorization" not in requests[2].headers
    assert str(requests[3].url) == ("https://objects.example/case-insensitive?signature=secret")
    assert "Authorization" not in requests[3].headers
    assert str(requests[4].url) == (
        "https://newtspeak.example/bot-api/v1/attachments/attachment-2/content"
    )
    assert requests[4].headers["Authorization"].startswith("Bot ")


async def test_upload_content_rejects_non_http_url(
    client_config: ClientConfig,
) -> None:
    adapter = Adapter(nonebot.get_driver())

    with pytest.raises(NetworkError, match="Invalid upload URL"):
        await adapter.upload_content(
            client_config,
            "data:text/plain,payload",
            b"payload",
        )


async def test_bot_send_replies_to_interaction_callback(
    client_config: ClientConfig,
    message_payload: MessagePayload,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter = Adapter(nonebot.get_driver())
    bot = Bot(adapter, "bot-1", client_config)
    timestamp = datetime(2026, 8, 29, tzinfo=UTC)
    interaction_token = uuid4().hex
    event = InteractionCreateEvent(
        event_type="INTERACTION_CREATE",
        self_id="bot-1",
        data=InteractionPayload(
            id="interaction-1",
            token=interaction_token,
            guild_id="guild-1",
            channel_id="channel-1",
            message_id="message-1",
            custom_id="approve",
            member=InteractionMember(
                user_id="user-1",
                username="akashina",
            ),
            expires_at=timestamp,
        ),
    )
    captured: list[JsonValue] = []
    assert interaction_token not in event.get_event_description()

    async def request_api(
        client: ClientConfig,
        method: str,
        path: str,
        *,
        query: object = None,
        body: JsonValue = None,
        response_type: object = None,
    ) -> MessagePayload:
        assert client is client_config
        assert method == "POST"
        assert path == "/interactions/interaction-1/callback"
        assert query is None
        assert response_type is not None
        captured.append(body)
        return message_payload

    monkeypatch.setattr(adapter, "request_api", request_api)

    result = await bot.send(event, "approved")

    assert result is message_payload
    assert captured == [
        {
            "token": interaction_token,
            "type": "reply",
            "content": "approved",
            "card": None,
            "ephemeral": True,
        }
    ]


def test_adapter_decodes_success_and_no_content() -> None:
    assert Adapter._decode_response(Response(200, content=b'{"ok":true,"count":2}')) == {
        "ok": True,
        "count": 2,
    }
    assert Adapter._decode_response(Response(204)) is None


@pytest.mark.parametrize(
    ("headers", "content", "expected_retry_after"),
    [
        (
            {"Retry-After": "2.5"},
            b'{"error":{"code":"RATE_LIMITED","message":"slow down"}}',
            2.5,
        ),
        (
            {},
            b'{"error":{"code":"RATE_LIMITED","message":"slow down"},"retry_after":3}',
            3.0,
        ),
    ],
)
def test_adapter_maps_api_error_and_retry_after(
    headers: dict[str, str],
    content: bytes,
    expected_retry_after: float,
) -> None:
    with pytest.raises(ActionFailed) as caught:
        _ = Adapter._decode_response(Response(429, headers=headers, content=content))

    error = caught.value
    assert error.status_code == 429
    assert error.code == "RATE_LIMITED"
    assert error.message == "slow down"
    assert error.retry_after == expected_retry_after
