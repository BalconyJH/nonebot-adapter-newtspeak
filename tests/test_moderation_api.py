from datetime import UTC, datetime, timedelta
from typing import TypeVar

from pydantic import TypeAdapter, ValidationError
import pytest

import nonebot
from nonebot.adapters.newtspeak.adapter import Adapter
from nonebot.adapters.newtspeak.bot import Bot
from nonebot.adapters.newtspeak.config import ClientConfig
from nonebot.adapters.newtspeak.model.base import JsonValue
from nonebot.adapters.newtspeak.model.moderation import (
    AuditLogPage,
    CreateRestriction,
    MessageEditHistory,
    ReadStateRecord,
    Restriction,
    RestrictionDenyRequest,
    UpdateRestriction,
    UpdateServerVoiceState,
    VoiceDisconnectResult,
    VoiceMoveResult,
    VoiceState,
)

T = TypeVar("T")


def make_bot(client: ClientConfig) -> tuple[Adapter, Bot]:
    adapter = Adapter(nonebot.get_driver())
    return adapter, Bot(adapter, "bot-1", client)


def restriction_payload(timestamp: datetime) -> dict[str, JsonValue]:
    return {
        "id": "restriction-1",
        "guild_id": "guild-1",
        "target_user_id": "user-1",
        "scope": "TEXT_CHANNEL",
        "channel_id": "channel-1",
        "deny": {
            "view_text": False,
            "send_text": True,
            "listen_voice": False,
            "speak_voice": False,
        },
        "kind": "SANCTION",
        "reason": "spam",
        "expires_at": timestamp.isoformat(),
        "created_by": "moderator-1",
        "created_at": timestamp.isoformat(),
        "active": True,
    }


async def test_restriction_methods_use_typed_contract(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, bot = make_bot(client_config)
    timestamp = datetime(2026, 8, 29, 12, tzinfo=UTC)
    payload = restriction_payload(timestamp)
    calls: list[tuple[str, str, object, JsonValue]] = []

    async def request_api(
        client: ClientConfig,
        method: str,
        path: str,
        *,
        query: object = None,
        body: JsonValue = None,
        response_type: TypeAdapter[T],
    ) -> T:
        assert client is client_config
        calls.append((method, path, query, body))
        if method == "DELETE":
            response: JsonValue = None
        elif path.endswith("/@me") or (method == "GET" and path.endswith("restrictions")):
            response = [payload]
        else:
            response = payload
        return response_type.validate_python(response)

    monkeypatch.setattr(adapter, "request_api", request_api)
    create = CreateRestriction(
        target_user_id="user-1",
        scope="TEXT_CHANNEL",
        channel_id="channel-1",
        deny=RestrictionDenyRequest(send_text=True),
        kind="SANCTION",
        reason="spam",
        expires_at=timestamp,
    )

    created = await bot.create_restriction("guild-1", create)
    listed = await bot.get_restrictions(
        "guild-1",
        user_id="user-1",
        channel_id="channel-1",
        scope="TEXT_CHANNEL",
        active=False,
    )
    detail = await bot.get_restriction("guild-1", "restriction-1")
    mine = await bot.get_my_restrictions("guild-1")
    updated = await bot.update_restriction(
        "guild-1",
        "restriction-1",
        UpdateRestriction(expires_at=None),
    )
    await bot.lift_restriction("guild-1", "restriction-1")

    assert isinstance(created, Restriction)
    assert listed[0].deny.send_text is True
    assert detail.id == "restriction-1"
    assert mine[0].target_user_id == "user-1"
    assert updated.active is True
    assert calls == [
        (
            "POST",
            "/guilds/guild-1/restrictions",
            None,
            {
                "target_user_id": "user-1",
                "scope": "TEXT_CHANNEL",
                "deny": {"send_text": True},
                "kind": "SANCTION",
                "channel_id": "channel-1",
                "reason": "spam",
                "expires_at": "2026-08-29T12:00:00Z",
            },
        ),
        (
            "GET",
            "/guilds/guild-1/restrictions",
            {
                "user_id": "user-1",
                "channel_id": "channel-1",
                "scope": "TEXT_CHANNEL",
                "active": "false",
            },
            None,
        ),
        (
            "GET",
            "/guilds/guild-1/restrictions/restriction-1",
            None,
            None,
        ),
        ("GET", "/guilds/guild-1/restrictions/@me", None, None),
        (
            "PATCH",
            "/guilds/guild-1/restrictions/restriction-1",
            None,
            {"expires_at": None},
        ),
        (
            "DELETE",
            "/guilds/guild-1/restrictions/restriction-1",
            None,
            None,
        ),
    ]


def test_restriction_request_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        CreateRestriction.model_validate(
            {
                "target_user_id": "user-1",
                "scope": "TEXT_CHANNEL",
                "deny": {"send_text": True},
                "kind": "SANCTION",
                "unknown": True,
            }
        )


async def test_audit_logs_parse_server_envelope(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, bot = make_bot(client_config)
    since = datetime(2026, 8, 28, tzinfo=UTC)
    until = since + timedelta(days=1)
    calls: list[tuple[str, str, object, JsonValue]] = []
    response: JsonValue = {
        "items": [
            {
                "id": "audit-1",
                "actor_id": "moderator-1",
                "actor_type": "guild_admin",
                "guild_id": "guild-1",
                "action": "restriction.create",
                "target_type": "restriction",
                "target_id": "restriction-1",
                "detail": {"reason": "spam"},
                "created_at": until.isoformat(),
                "reversible": False,
                "undo_status": "irreversible",
                "before_state": {"active": False},
                "after_state": {"active": True},
            }
        ],
        "next_cursor": "cursor-2",
        "has_more": True,
    }

    async def request_api(
        client: ClientConfig,
        method: str,
        path: str,
        *,
        query: object = None,
        body: JsonValue = None,
        response_type: TypeAdapter[T],
    ) -> T:
        assert client is client_config
        calls.append((method, path, query, body))
        return response_type.validate_python(response)

    monkeypatch.setattr(adapter, "request_api", request_api)

    page = await bot.get_audit_logs(
        "guild-1",
        actor_id="moderator-1",
        action="restriction.",
        target_type="restriction",
        undo_status="irreversible",
        since=since,
        until=until,
        limit=25,
        before="cursor-1",
        include_state=True,
    )
    assert isinstance(page, AuditLogPage)
    assert page.items[0].after_state == {"active": True}
    assert calls == [
        (
            "GET",
            "/guilds/guild-1/audit-logs",
            {
                "actor_id": "moderator-1",
                "action": "restriction.",
                "target_type": "restriction",
                "undo_status": "irreversible",
                "since": since.isoformat(),
                "until": until.isoformat(),
                "limit": 25,
                "before": "cursor-1",
                "include_state": 1,
            },
            None,
        ),
    ]


async def test_voice_admin_methods_return_server_results(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, bot = make_bot(client_config)
    timestamp = datetime(2026, 8, 29, tzinfo=UTC)
    calls: list[tuple[str, str, JsonValue]] = []

    async def request_api(
        client: ClientConfig,
        method: str,
        path: str,
        *,
        query: object = None,
        body: JsonValue = None,
        response_type: TypeAdapter[T],
    ) -> T:
        assert client is client_config
        assert query is None
        calls.append((method, path, body))
        if path.endswith("/disconnect"):
            response: JsonValue = {"disconnected": True}
        elif path.endswith("/move"):
            response = {"moved": True, "to_channel_id": "voice-2"}
        else:
            response = {
                "id": "voice-state-1",
                "guild_id": "guild-1",
                "user_id": "user-1",
                "channel_id": "voice-2",
                "self_mute": False,
                "self_deaf": False,
                "server_mute": True,
                "server_deaf": False,
                "connected": True,
                "created_at": timestamp.isoformat(),
                "updated_at": timestamp.isoformat(),
            }
        return response_type.validate_python(response)

    monkeypatch.setattr(adapter, "request_api", request_api)

    disconnected = await bot.voice_disconnect("guild-1", "user-1")
    moved = await bot.voice_move("guild-1", "user-1", "voice-2")
    state = await bot.update_voice_state(
        "guild-1",
        "user-1",
        UpdateServerVoiceState(server_mute=True),
    )

    assert isinstance(disconnected, VoiceDisconnectResult)
    assert isinstance(moved, VoiceMoveResult)
    assert isinstance(state, VoiceState)
    assert state.server_mute is True
    assert calls == [
        (
            "POST",
            "/guilds/guild-1/voice/disconnect",
            {"user_id": "user-1"},
        ),
        (
            "POST",
            "/guilds/guild-1/voice/move",
            {"user_id": "user-1", "channel_id": "voice-2"},
        ),
        (
            "PATCH",
            "/guilds/guild-1/voice/states/user-1",
            {"server_mute": True},
        ),
    ]


async def test_message_edit_and_read_state_methods(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, bot = make_bot(client_config)
    timestamp = datetime(2026, 8, 29, tzinfo=UTC)
    calls: list[tuple[str, str, object, JsonValue]] = []
    read_state: dict[str, JsonValue] = {
        "user_id": "user-1",
        "channel_id": "channel-1",
        "guild_id": "guild-1",
        "last_read_message_id": "42",
        "mention_count": 0,
        "updated_at": timestamp.isoformat(),
    }

    async def request_api(
        client: ClientConfig,
        method: str,
        path: str,
        *,
        query: object = None,
        body: JsonValue = None,
        response_type: TypeAdapter[T],
    ) -> T:
        assert client is client_config
        calls.append((method, path, query, body))
        if path.endswith("/edits"):
            response: JsonValue = {
                "edits": [
                    {
                        "id": "edit-1",
                        "message_id": "42",
                        "version": 1,
                        "content": "before",
                        "editor_id": "user-1",
                        "edited_at": timestamp.isoformat(),
                    }
                ],
                "edit_count": 1,
            }
        elif path.endswith("/messages/42/ack"):
            response = read_state
        elif path == "/users/@me/read-states":
            response = {"read_states": [{**read_state, "last_message_id": "50"}]}
        else:
            response = None
        return response_type.validate_python(response)

    monkeypatch.setattr(adapter, "request_api", request_api)

    history = await bot.list_edits("channel-1", "42")
    acknowledged = await bot.ack_message("channel-1", "42")
    await bot.ack_channel("channel-1", "42")
    await bot.ack_guild("guild-1")
    states = await bot.get_read_states("guild-1")

    assert isinstance(history, MessageEditHistory)
    assert history.edits[0].message_id == "42"
    assert isinstance(acknowledged, ReadStateRecord)
    assert states[0].last_message_id == "50"
    assert calls == [
        (
            "GET",
            "/channels/channel-1/messages/42/edits",
            None,
            None,
        ),
        (
            "POST",
            "/channels/channel-1/messages/42/ack",
            None,
            None,
        ),
        ("POST", "/channels/channel-1/ack", None, {"message_id": "42"}),
        ("POST", "/guilds/guild-1/ack", None, None),
        (
            "GET",
            "/users/@me/read-states",
            {"guild_id": "guild-1"},
            None,
        ),
    ]
