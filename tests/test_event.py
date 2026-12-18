from copy import deepcopy

from nonebot.matcher import matchers
from nonebot.params import Command
from pydantic import TypeAdapter
import pytest

import nonebot
from nonebot import on_command
from nonebot.adapters.newtspeak.adapter import Adapter
from nonebot.adapters.newtspeak.bot import Bot
from nonebot.adapters.newtspeak.config import ClientConfig
from nonebot.adapters.newtspeak.event import (
    Event,
    GuildBanAddEvent,
    GuildMemberRemoveEvent,
    MessageCreateEvent,
    PresenceUpdateEvent,
    RawNoticeEvent,
    VoiceCapsUpdateEvent,
    VoiceChannelStatusEvent,
    VoiceMoveEvent,
    VoiceStateUpdateEvent,
    parse_event,
)
from nonebot.adapters.newtspeak.model.base import JsonObject
from nonebot.adapters.newtspeak.model.common import MessagePayload

_JSON_OBJECT_ADAPTER = TypeAdapter(JsonObject)


def test_parse_known_event_without_mutating_input(
    message_payload: MessagePayload,
) -> None:
    raw = _JSON_OBJECT_ADAPTER.validate_python(message_payload.model_dump(mode="json"))
    original = deepcopy(raw)

    event = parse_event("MESSAGE_CREATE", raw, "bot-1", 7)

    assert isinstance(event, MessageCreateEvent)
    assert raw == original
    assert event.sequence == 7
    assert event.time == message_payload.created_at
    assert event.reply is None
    assert event.message_id == "message-1"
    assert event.get_user_id() == "user-1"
    assert event.get_session_id() == ("guild:guild-1:channel:channel-1:user:user-1")
    assert event.is_tome()
    assert event.message is not event.original_message
    assert event.message == event.original_message
    assert event.original_message[0].type == "reply"
    assert event.reply_to.data == {"message_id": "message-1"}


def test_parse_unknown_event_preserves_raw_payload() -> None:
    raw: JsonObject = {
        "guild_id": "guild-1",
        "nested": {"future": [1, True, None]},
    }
    original = deepcopy(raw)

    event = parse_event("FUTURE_EVENT", raw, "bot-1", 8)

    assert isinstance(event, RawNoticeEvent)
    assert event.event_type == "FUTURE_EVENT"
    assert event.sequence == 8
    assert event.time.tzinfo is not None
    assert event.data == original
    assert raw == original


def test_known_event_with_new_removal_reason_is_typed() -> None:
    event = parse_event(
        "GUILD_MEMBER_REMOVE",
        {
            "guild_id": "guild-1",
            "member_id": "member-1",
            "user_id": "user-1",
            "reason": "bot_deleted",
            "event_at": "2026-08-29T00:00:00Z",
        },
        "bot-1",
        9,
    )

    assert isinstance(event, GuildMemberRemoveEvent)
    assert event.data.reason == "bot_deleted"
    assert event.time == event.data.event_at


def test_known_event_with_incompatible_payload_falls_back_to_raw() -> None:
    event = parse_event("GUILD_MEMBER_REMOVE", {"future": True}, "bot-1", 10)

    assert isinstance(event, RawNoticeEvent)
    assert event.event_type == "GUILD_MEMBER_REMOVE"
    assert event.data == {"future": True}


def test_private_message_is_always_addressed_to_bot(
    message_payload: MessagePayload,
) -> None:
    private_payload = message_payload.model_copy(
        update={
            "guild_id": "00000000-0000-0000-0000-000000000000",
            "mentions": [],
            "mention_everyone": False,
        }
    )

    event = parse_event(
        "MESSAGE_CREATE",
        _JSON_OBJECT_ADAPTER.validate_python(private_payload.model_dump(mode="json")),
        "bot-1",
        11,
    )

    assert isinstance(event, MessageCreateEvent)
    assert event.is_private
    assert event.is_tome()
    assert event.get_session_id() == "channel:channel-1:user:user-1"


async def test_reply_metadata_does_not_block_nonebot_commands(
    message_payload: MessagePayload,
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot = Bot(
        Adapter(nonebot.get_driver()),
        "bot-1",
        client_config,
        role_ids_by_guild={"guild-1": {"bot-role"}},
    )
    monkeypatch.setattr(bot.config, "nickname", {"Newt"})

    replied_message = message_payload.model_copy(update={"id": "message-0", "author_id": "user-2"})

    async def fake_get_message(channel_id: str, message_id: str) -> MessagePayload:
        assert channel_id == "channel-1"
        assert message_id == "message-0"
        return replied_message

    monkeypatch.setattr(bot, "get_message", fake_get_message)

    commands: list[tuple[str, ...]] = []
    command_matcher = on_command("ping", priority=99)

    @command_matcher.handle()
    async def capture_command(command: tuple[str, ...] = Command()) -> None:
        commands.append(command)

    cases: list[tuple[str, str | None, list[str], list[str]]] = [
        ("/ping", None, [], []),
        ("/ping", "message-0", [], []),
        ("Newt /ping", "message-0", [], []),
        ("Newt\uff0c/ping", "message-0", [], []),
        ("<@bot-1> /ping", "message-0", ["bot-1"], []),
        ("<@&bot-role> /ping", "message-0", [], ["bot-role"]),
    ]
    events: list[MessageCreateEvent] = []
    try:
        for sequence, (content, reply_to_id, mentions, mention_roles) in enumerate(cases, start=12):
            payload = message_payload.model_copy(
                update={
                    "content": content,
                    "reply_to_id": reply_to_id,
                    "mentions": mentions,
                    "mention_roles": mention_roles,
                    "mention_everyone": False,
                    "card": None,
                    "attachments": [],
                    "sticker_items": [],
                }
            )
            event = parse_event(
                "MESSAGE_CREATE",
                _JSON_OBJECT_ADAPTER.validate_python(payload.model_dump(mode="json")),
                "bot-1",
                sequence,
                role_ids_by_guild=bot._role_ids_by_guild,
            )
            assert isinstance(event, MessageCreateEvent)
            events.append(event)

            await bot.handle_event(event)

            assert str(event.message) == "/ping"
            assert str(event.original_message.exclude("reply")) == content
            assert ("reply" in event.original_message) is (reply_to_id is not None)
    finally:
        matchers[command_matcher.priority].remove(command_matcher)

    assert commands == [("ping",)] * len(cases)
    assert all("reply" not in event.message for event in events)
    assert events[0].reply is None
    assert all(event.reply == replied_message for event in events[1:])


async def test_check_reply_sets_to_me_and_tolerates_fetch_failure(
    message_payload: MessagePayload,
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot = Bot(Adapter(nonebot.get_driver()), "bot-1", client_config)

    base = message_payload.model_copy(
        update={
            "content": "hello",
            "reply_to_id": "message-0",
            "mentions": [],
            "mention_roles": [],
            "mention_everyone": False,
            "card": None,
            "attachments": [],
            "sticker_items": [],
        }
    )

    bot_authored = message_payload.model_copy(update={"id": "message-0", "author_id": "bot-1"})

    async def get_bot_message(_channel_id: str, _message_id: str) -> MessagePayload:
        return bot_authored

    monkeypatch.setattr(bot, "get_message", get_bot_message)
    event_to_bot = parse_event(
        "MESSAGE_CREATE",
        _JSON_OBJECT_ADAPTER.validate_python(base.model_dump(mode="json")),
        "bot-1",
        20,
    )
    assert isinstance(event_to_bot, MessageCreateEvent)
    assert not event_to_bot.is_tome()
    await bot.handle_event(event_to_bot)
    assert event_to_bot.reply == bot_authored
    assert event_to_bot.is_tome()
    assert "reply" not in event_to_bot.message

    user_authored = message_payload.model_copy(update={"id": "message-0", "author_id": "user-2"})

    async def get_user_message(_channel_id: str, _message_id: str) -> MessagePayload:
        return user_authored

    monkeypatch.setattr(bot, "get_message", get_user_message)
    event_to_user = parse_event(
        "MESSAGE_CREATE",
        _JSON_OBJECT_ADAPTER.validate_python(base.model_dump(mode="json")),
        "bot-1",
        21,
    )
    assert isinstance(event_to_user, MessageCreateEvent)
    await bot.handle_event(event_to_user)
    assert event_to_user.reply == user_authored
    assert not event_to_user.is_tome()

    async def fail_get_message(_channel_id: str, _message_id: str) -> MessagePayload:
        raise RuntimeError("deleted")

    monkeypatch.setattr(bot, "get_message", fail_get_message)
    event_missing = parse_event(
        "MESSAGE_CREATE",
        _JSON_OBJECT_ADAPTER.validate_python(base.model_dump(mode="json")),
        "bot-1",
        22,
    )
    assert isinstance(event_missing, MessageCreateEvent)
    await bot.handle_event(event_missing)
    assert event_missing.reply is None
    assert not event_missing.is_tome()
    assert "reply" not in event_missing.message


def test_role_mention_marks_message_to_me(
    message_payload: MessagePayload,
) -> None:
    payload = message_payload.model_copy(
        update={
            "content": "<@&role-1> /ping",
            "mentions": [],
            "mention_roles": ["role-1"],
            "mention_everyone": False,
        }
    )

    event = parse_event(
        "MESSAGE_CREATE",
        _JSON_OBJECT_ADAPTER.validate_python(payload.model_dump(mode="json")),
        "bot-1",
        13,
        role_ids_by_guild={"guild-1": {"role-1"}},
    )

    assert isinstance(event, MessageCreateEvent)
    assert event.is_tome()


def test_stable_gateway_payloads_use_typed_notice_events() -> None:
    timestamp = "2026-08-29T00:00:00Z"
    cases: list[tuple[str, JsonObject, type[Event]]] = [
        (
            "GUILD_BAN_ADD",
            {
                "guild_id": "guild-1",
                "user_id": "user-1",
                "reason": "spam",
                "event_at": timestamp,
            },
            GuildBanAddEvent,
        ),
        (
            "PRESENCE_UPDATE",
            {
                "user_id": "user-1",
                "status": "online",
                "event_at": timestamp,
            },
            PresenceUpdateEvent,
        ),
        (
            "VOICE_STATE_UPDATE",
            {
                "guild_id": "guild-1",
                "channel_id": "channel-1",
                "user_id": "user-1",
                "stage_role": "SPEAKER",
                "capacity_muted": False,
                "self_stream": False,
            },
            VoiceStateUpdateEvent,
        ),
        (
            "VOICE_CAPS_UPDATE",
            {
                "guild_id": "guild-1",
                "channel_id": "channel-1",
                "user_id": "user-1",
                "caps": ["speak"],
            },
            VoiceCapsUpdateEvent,
        ),
        (
            "VOICE_CHANNEL_STATUS",
            {
                "guild_id": "guild-1",
                "channel_id": "channel-1",
                "user_count": 2,
                "mode": "STAGE",
                "event_at": timestamp,
            },
            VoiceChannelStatusEvent,
        ),
        (
            "VOICE_MOVE",
            {
                "guild_id": "guild-1",
                "from_channel_id": "channel-1",
                "to_channel_id": "channel-2",
                "moved_by": "admin-1",
            },
            VoiceMoveEvent,
        ),
    ]

    sessions = {
        "GUILD_BAN_ADD": "guild:guild-1:user:user-1",
        "PRESENCE_UPDATE": "user:user-1",
        "VOICE_STATE_UPDATE": "guild:guild-1:channel:channel-1:user:user-1",
        "VOICE_CAPS_UPDATE": "guild:guild-1:channel:channel-1:user:user-1",
        "VOICE_CHANNEL_STATUS": "guild:guild-1:channel:channel-1",
        "VOICE_MOVE": "guild:guild-1:channel:channel-2",
    }
    for sequence, (event_type, payload, event_class) in enumerate(cases, start=20):
        event = parse_event(event_type, payload, "bot-1", sequence)

        assert isinstance(event, event_class)
        assert event.get_session_id() == sessions[event_type]
        if event_type != "VOICE_CHANNEL_STATUS":
            assert event.get_user_id() == ("admin-1" if event_type == "VOICE_MOVE" else "user-1")


@pytest.mark.parametrize(
    ("content", "expected", "to_me"),
    [
        ("<@bot-1>", "", True),
        ("<@bot-1>   <@bot-1>  /ping", "/ping", True),
        ("/ping <@bot-1>  ", "/ping ", True),
        ("<@other> hello", "<@other> hello", False),
        ("   ", "   ", False),
        ("Newtish /ping", "Newtish /ping", False),
        ("nEwT， /ping", "/ping", True),
    ],
)
async def test_addressing_only_strips_matching_boundaries(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
    content: str,
    expected: str,
    to_me: bool,
) -> None:
    bot = Bot(Adapter(nonebot.get_driver()), "bot-1", client_config)
    monkeypatch.setattr(bot.config, "nickname", {"Newt"})
    event = parse_event(
        "MESSAGE_CREATE",
        {
            "id": "msg",
            "guild_id": "guild",
            "channel_id": "channel",
            "author_id": "user",
            "content": content,
            "mentions": [uid for uid in ("bot-1", "other") if f"<@{uid}>" in content],
            "created_at": "2026-01-01T00:00:00Z",
        },
        bot.self_id,
        1,
    )
    assert isinstance(event, MessageCreateEvent)

    delivered: list[tuple[Bot, Event]] = []

    async def capture(received_bot: Bot, received: Event) -> None:
        delivered.append((received_bot, received))

    monkeypatch.setattr("nonebot.adapters.newtspeak.bot.handle_event", capture)
    await bot.handle_event(event)
    assert delivered == [(bot, event)]
    assert event.message
    assert str(event.get_message()) == expected
    assert event.is_tome() is to_me
    assert str(event.original_message) == content
    assert event.data.content == content


def test_raw_notice_does_not_imply_a_message_or_identity() -> None:
    event = parse_event("UNKNOWN", {"private": "secret"}, "bot-1", 1)
    assert isinstance(event, RawNoticeEvent)
    assert event.get_type() == "notice"
    assert not event.is_tome()
    assert event.get_event_description() == "Raw gateway event UNKNOWN"
    with pytest.raises(ValueError, match="user ID"):
        event.get_user_id()
    with pytest.raises(ValueError, match="session ID"):
        event.get_session_id()
    with pytest.raises(ValueError, match="message"):
        event.get_message()


def test_guild_role_cache_is_scoped_to_bot_membership(client_config: ClientConfig) -> None:
    timestamp = "2026-01-01T00:00:00Z"
    state = {"other": {"unrelated"}}
    bot = Bot(Adapter(nonebot.get_driver()), "bot-1", client_config, role_ids_by_guild=state)

    def dispatch(name: str, payload: JsonObject) -> Event:
        event = parse_event(name, {"event_at": timestamp, **payload}, bot.self_id, 1)
        assert not isinstance(event, RawNoticeEvent)
        bot._update_gateway_state(event)
        return event

    guild: JsonObject = {
        "id": "g",
        "name": "Guild",
        "owner_user_id": "owner",
        "created_at": timestamp,
        "updated_at": timestamp,
    }
    member: JsonObject = {
        "id": "m",
        "guild_id": "g",
        "user_id": "bot-1",
        "role_ids": ["r"],
        "created_at": timestamp,
    }
    foreign: JsonObject = {**member, "user_id": "someone", "role_ids": []}
    created = dispatch("GUILD_CREATE", {"guild": guild, "member": member})
    assert created.get_session_id() == "guild:g"
    assert state["g"] == {"r"}
    dispatch("GUILD_CREATE", {"guild": guild, "member": foreign})
    dispatch("GUILD_MEMBER_UPDATE", {"guild_id": "g", "member": foreign, "role_ids": []})
    removed: JsonObject = {
        "guild_id": "g",
        "member_id": "m",
        "user_id": "someone",
        "reason": "left",
    }
    notice = dispatch("GUILD_MEMBER_REMOVE", removed)
    assert notice.get_user_id() == "someone"
    assert notice.get_session_id() == "guild:g:user:someone"
    deletion = dispatch("GUILD_ROLE_DELETE", {"guild_id": "missing", "role_id": "r"})
    assert deletion.get_session_id() == "guild:missing:role:r"
    assert state == {"other": {"unrelated"}, "g": {"r"}}
    dispatch("GUILD_MEMBER_REMOVE", {**removed, "user_id": "bot-1"})
    assert state == {"other": {"unrelated"}}
    dispatch("GUILD_DELETE", {"guild_id": "other"})
    assert state == {}


def test_notice_sessions_keep_channel_user_and_role_scopes_separate(
    message_payload: MessagePayload,
) -> None:
    stamp = "2026-08-29T00:00:00Z"
    dates: JsonObject = {"created_at": stamp, "updated_at": stamp}
    user: JsonObject = {"id": "u", "username": "Alex", **dates}
    guild: JsonObject = {"id": "g", "name": "Guild", "owner_user_id": "u", **dates}
    member: JsonObject = {"id": "m", "guild_id": "g", "user_id": "u", "created_at": stamp}
    role: JsonObject = {
        "id": "r",
        "guild_id": "g",
        "name": "Mod",
        "position": 0,
        "permissions": 0,
        **dates,
    }
    channel: JsonObject = {"id": "c", "guild_id": "g", "type": "TEXT", "name": "room", **dates}
    scope: JsonObject = {"guild_id": "g", "channel_id": "c"}
    cases: list[tuple[str, JsonObject, str, str | None]] = [
        (
            "MESSAGE_UPDATE",
            message_payload.model_dump(mode="json"),
            "guild:guild-1:channel:channel-1:user:user-1",
            "user-1",
        ),
        ("MESSAGE_DELETE", {**scope, "id": "msg"}, "guild:g:channel:c", None),
        (
            "MESSAGE_REACTION_REMOVE",
            {**scope, "user_id": "u", "emoji": "ok", "message_id": "msg"},
            "guild:g:channel:c:user:u",
            "u",
        ),
        (
            "MESSAGE_STREAM_DELTA",
            {**scope, "id": "msg", "delta": "a", "seq": 1},
            "guild:g:channel:c",
            None,
        ),
        (
            "TYPING_START",
            {**scope, "user_id": "u", "timestamp": stamp},
            "guild:g:channel:c:user:u",
            "u",
        ),
        ("GUILD_UPDATE", {"guild": guild}, "guild:g", None),
        ("GUILD_DELETE", {"guild_id": "g"}, "guild:g", None),
        ("CHANNEL_CREATE", channel, "guild:g:channel:c", None),
        ("CHANNEL_UPDATE", channel, "guild:g:channel:c", None),
        ("CHANNEL_DELETE", scope, "guild:g:channel:c", None),
        ("PERMISSIONS_UPDATE", scope, "guild:g:channel:c", None),
        (
            "GUILD_MEMBER_ADD",
            {"guild_id": "g", "member": member, "user": user},
            "guild:g:user:u",
            "u",
        ),
        ("GUILD_MEMBER_UPDATE", {"guild_id": "g", "member": member}, "guild:g:user:u", "u"),
        ("GUILD_ROLE_CREATE", {"guild_id": "g", "role": role}, "guild:g:role:r", None),
        ("GUILD_ROLE_UPDATE", {"guild_id": "g", "role": role}, "guild:g:role:r", None),
    ]
    for name, payload, session_id, user_id in cases:
        event = parse_event(name, {"event_at": stamp, **payload}, "bot", 1)
        assert not isinstance(event, RawNoticeEvent), name
        assert event.get_session_id() == session_id, name
        if user_id is None:
            with pytest.raises(ValueError, match="user ID"):
                event.get_user_id()
        else:
            assert event.get_user_id() == user_id, name


def test_base_event_escapes_logger_tags() -> None:
    event = Event(event_type="<red>test", self_id="bot")
    assert event.get_type() == ""
    assert r"\<red>test" in event.get_event_description()
