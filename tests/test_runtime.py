from datetime import UTC, datetime
from inspect import isfunction
from typing import get_type_hints

import anyio
from anyio.lowlevel import checkpoint
import pytest

import nonebot
from nonebot.adapters.newtspeak.adapter import Adapter
from nonebot.adapters.newtspeak.bot import Bot, MessageStream
from nonebot.adapters.newtspeak.config import ClientConfig
from nonebot.adapters.newtspeak.event import (
    GuildMemberUpdateEvent,
    GuildRoleDeleteEvent,
    parse_event,
)
from nonebot.adapters.newtspeak.message import Message, MessageSegment
from nonebot.adapters.newtspeak.model.common import MessagePayload


def test_public_annotations_are_runtime_resolvable() -> None:
    bot_callables = (
        member
        for name in dir(Bot)
        if not name.startswith("_")
        and isfunction(member := getattr(Bot, name))
        and member.__module__.startswith("nonebot.adapters.newtspeak")
    )
    supporting_callables = (
        Bot.__init__,
        Bot.newtspeak_adapter.fget,
        Message.__init__,
        MessageSegment.card,
        MessageStream.__aexit__,
    )

    for callable_ in (*bot_callables, *supporting_callables):
        assert get_type_hints(callable_)


async def test_message_stream_ends_on_exception(
    client_config: ClientConfig,
    message_payload: MessagePayload,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot = Bot(Adapter(nonebot.get_driver()), "bot-1", client_config)
    calls: list[tuple[str | None, object]] = []

    async def end_message_stream(
        channel_id: str,
        message_id: str,
        *,
        content: str | None = None,
        card: object = None,
    ) -> MessagePayload:
        assert channel_id == message_payload.channel_id
        assert message_id == message_payload.id
        calls.append((content, card))
        return message_payload

    monkeypatch.setattr(bot, "end_message_stream", end_message_stream)
    stream = MessageStream(bot, message_payload)

    with pytest.raises(RuntimeError, match="handler failed"):
        async with stream:
            raise RuntimeError("handler failed")

    assert stream.ended
    assert calls == [(None, None)]


async def test_message_stream_ends_when_owner_is_cancelled(
    client_config: ClientConfig,
    message_payload: MessagePayload,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot = Bot(Adapter(nonebot.get_driver()), "bot-1", client_config)
    calls: list[tuple[str | None, object]] = []

    async def end_message_stream(
        channel_id: str,
        message_id: str,
        *,
        content: str | None = None,
        card: object = None,
    ) -> MessagePayload:
        assert channel_id == message_payload.channel_id
        assert message_id == message_payload.id
        await checkpoint()
        calls.append((content, card))
        return message_payload

    monkeypatch.setattr(bot, "end_message_stream", end_message_stream)
    stream = MessageStream(bot, message_payload)

    with anyio.CancelScope() as cancel_scope:
        async with stream:
            cancel_scope.cancel()
            await anyio.sleep_forever()

    assert stream.ended
    assert calls == [(None, None)]


def test_bot_role_state_tracks_member_and_role_dispatches(
    client_config: ClientConfig,
) -> None:
    state = {"guild-1": {"role-1"}}
    bot = Bot(
        Adapter(nonebot.get_driver()),
        "bot-1",
        client_config,
        role_ids_by_guild=state,
    )
    timestamp = datetime(2026, 8, 29, tzinfo=UTC).isoformat()
    member_update = parse_event(
        "GUILD_MEMBER_UPDATE",
        {
            "guild_id": "guild-1",
            "member": {
                "id": "member-1",
                "guild_id": "guild-1",
                "user_id": "bot-1",
                "created_at": timestamp,
            },
            "role_ids": ["role-2"],
            "event_at": timestamp,
        },
        "bot-1",
        1,
    )
    assert isinstance(member_update, GuildMemberUpdateEvent)

    bot._update_gateway_state(member_update)

    assert state == {"guild-1": {"role-2"}}

    role_delete = parse_event(
        "GUILD_ROLE_DELETE",
        {
            "guild_id": "guild-1",
            "role_id": "role-2",
            "event_at": timestamp,
        },
        "bot-1",
        2,
    )
    assert isinstance(role_delete, GuildRoleDeleteEvent)

    bot._update_gateway_state(role_delete)

    assert state == {"guild-1": set()}


async def test_self_message_and_handler_failure(
    client_config: ClientConfig,
    message_payload: MessagePayload,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter = Adapter(nonebot.get_driver())
    author = message_payload.author_id
    event = parse_event("MESSAGE_CREATE", message_payload.model_dump(mode="json"), author, 1)
    attempts: list[str] = []

    async def handler(bot: Bot, _event: object) -> None:
        attempts.append(bot.self_id)
        raise RuntimeError("plugin failure")

    monkeypatch.setattr("nonebot.adapters.newtspeak.bot.handle_event", handler)
    await adapter._handle_event(Bot(adapter, author, client_config), event)
    assert not attempts
    opted_in = client_config.model_copy(update={"ignore_self": False})
    await adapter._handle_event(Bot(adapter, author, opted_in), event)
    await adapter._handle_event(Bot(adapter, "other", client_config), event)
    assert attempts == [author, "other"]
