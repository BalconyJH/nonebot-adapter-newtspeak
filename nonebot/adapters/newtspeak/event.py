from __future__ import annotations

from datetime import UTC, datetime
from typing import override

from nonebot.compat import model_dump, type_validate_python
from nonebot.utils import escape_tag
from pydantic import Field, TypeAdapter, ValidationError

from nonebot.adapters import Event as BaseEvent

from .message import Message, MessageSegment, _canonical_id
from .model.base import JsonObject
from .model.common import MessagePayload
from .model.gateway import (
    ChannelCreatePayload,
    ChannelDeletePayload,
    ChannelUpdatePayload,
    GuildBanPayload,
    GuildCreatePayload,
    GuildDeletePayload,
    GuildMemberAddPayload,
    GuildMemberRemovePayload,
    GuildMemberUpdatePayload,
    GuildRoleCreatePayload,
    GuildRoleDeletePayload,
    GuildRoleUpdatePayload,
    GuildUpdatePayload,
    InteractionPayload,
    MessageDeletePayload,
    MessageStreamDeltaPayload,
    PermissionsUpdatePayload,
    PresenceUpdatePayload,
    ReactionPayload,
    TypingPayload,
    VoiceCapsUpdatePayload,
    VoiceChannelStatusPayload,
    VoiceMovePayload,
    VoiceStatePayload,
)

__all__ = (
    "ChannelCreateEvent",
    "ChannelDeleteEvent",
    "ChannelUpdateEvent",
    "Event",
    "GuildBanAddEvent",
    "GuildBanRemoveEvent",
    "GuildCreateEvent",
    "GuildDeleteEvent",
    "GuildMemberAddEvent",
    "GuildMemberRemoveEvent",
    "GuildMemberUpdateEvent",
    "GuildRoleCreateEvent",
    "GuildRoleDeleteEvent",
    "GuildRoleUpdateEvent",
    "GuildUpdateEvent",
    "InteractionCreateEvent",
    "MessageCreateEvent",
    "MessageDeleteEvent",
    "MessageEvent",
    "MessageReactionAddEvent",
    "MessageReactionRemoveEvent",
    "MessageStreamDeltaEvent",
    "MessageStreamEndEvent",
    "MessageStreamStartEvent",
    "MessageUpdateEvent",
    "NoticeEvent",
    "PermissionsUpdateEvent",
    "PresenceUpdateEvent",
    "RawNoticeEvent",
    "TypingStartEvent",
    "VoiceCapsUpdateEvent",
    "VoiceChannelStatusEvent",
    "VoiceMoveEvent",
    "VoiceStateUpdateEvent",
    "parse_event",
)

_JSON_OBJECT_ADAPTER = TypeAdapter(JsonObject)
_VOICE_STATE_ADAPTER = TypeAdapter(VoiceStatePayload)
_NIL_UUID = "00000000-0000-0000-0000-000000000000"


def _session_id(
    *,
    guild_id: str,
    channel_id: str | None = None,
    user_id: str | None = None,
    role_id: str | None = None,
) -> str:
    parts = [] if guild_id == _NIL_UUID else [f"guild:{guild_id}"]
    if channel_id is not None:
        parts.append(f"channel:{channel_id}")
    if user_id is not None:
        parts.append(f"user:{user_id}")
    if role_id is not None:
        parts.append(f"role:{role_id}")
    return ":".join(parts)


def _event_time(payload: object) -> datetime:
    for attr in ("created_at", "event_at", "timestamp"):
        value = getattr(payload, attr, None)
        if isinstance(value, datetime):
            return value
    return datetime.now(UTC)


class Event(BaseEvent):
    """Base event emitted by the NewtSpeak gateway."""

    event_type: str
    self_id: str
    sequence: int | None = None
    time: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @override
    def get_type(self) -> str:
        return ""

    @override
    def get_event_name(self) -> str:
        return self.event_type

    @override
    def get_event_description(self) -> str:
        return escape_tag(str(model_dump(self)))

    @override
    def get_user_id(self) -> str:
        raise ValueError(f"{self.event_type} does not have a user ID")

    @override
    def get_session_id(self) -> str:
        raise ValueError(f"{self.event_type} does not have a session ID")

    @override
    def get_message(self) -> Message:
        raise ValueError(f"{self.event_type} does not have a message")

    @override
    def is_tome(self) -> bool:
        return False


class NoticeEvent(Event):
    """Base class for non-message dispatches."""

    @override
    def get_type(self) -> str:
        return "notice"


class RawNoticeEvent(NoticeEvent):
    """An unknown gateway dispatch preserved without interpretation."""

    data: JsonObject

    @override
    def get_event_description(self) -> str:
        return escape_tag(f"Raw gateway event {self.event_type}")


class MessageEvent(Event):
    """A NewtSpeak message dispatch consumable by NoneBot matchers."""

    data: MessagePayload
    message: Message
    original_message: Message
    reply: MessagePayload | None = None
    to_me: bool = False

    @property
    def message_id(self) -> str:
        return self.data.id

    @property
    def is_private(self) -> bool:
        return self.data.guild_id == _NIL_UUID

    @property
    def reply_to(self) -> MessageSegment:
        return MessageSegment.reply(self.data.id)

    @override
    def get_type(self) -> str:
        return "message"

    @override
    def get_message(self) -> Message:
        return self.message

    @override
    def get_user_id(self) -> str:
        return self.data.author_id

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            channel_id=self.data.channel_id,
            user_id=self.data.author_id,
        )

    @override
    def get_event_description(self) -> str:
        description = (
            f"Message {self.data.id} from {self.data.author_id} "
            f"in {self.data.channel_id}: {self.message}"
        )
        return escape_tag(description)

    @override
    def is_tome(self) -> bool:
        return self.to_me


class MessageCreateEvent(MessageEvent):
    """A newly created message."""


class MessagePayloadNoticeEvent(NoticeEvent):
    """Base notice carrying a complete message view."""

    data: MessagePayload

    @override
    def get_user_id(self) -> str:
        return self.data.author_id

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            channel_id=self.data.channel_id,
            user_id=self.data.author_id,
        )


class MessageUpdateEvent(MessagePayloadNoticeEvent):
    """A message was updated."""


class MessageDeleteEvent(NoticeEvent):
    """A message was deleted."""

    data: MessageDeletePayload

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            channel_id=self.data.channel_id,
        )


class ReactionEvent(NoticeEvent):
    """Base class for message reaction changes."""

    data: ReactionPayload

    @override
    def get_user_id(self) -> str:
        return self.data.user_id

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            channel_id=self.data.channel_id,
            user_id=self.data.user_id,
        )


class MessageReactionAddEvent(ReactionEvent):
    """A reaction was added to a message."""


class MessageReactionRemoveEvent(ReactionEvent):
    """A reaction was removed from a message."""


class MessageStreamStartEvent(MessagePayloadNoticeEvent):
    """A streaming message was created."""


class MessageStreamDeltaEvent(NoticeEvent):
    """A content fragment was appended to a streaming message."""

    data: MessageStreamDeltaPayload

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            channel_id=self.data.channel_id,
        )


class MessageStreamEndEvent(MessagePayloadNoticeEvent):
    """A streaming message reached its final state."""


class TypingStartEvent(NoticeEvent):
    """A member started typing in a channel."""

    data: TypingPayload

    @override
    def get_user_id(self) -> str:
        return self.data.user_id

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            channel_id=self.data.channel_id,
            user_id=self.data.user_id,
        )


class InteractionCreateEvent(NoticeEvent):
    """A member invoked a custom message component."""

    data: InteractionPayload

    @override
    def get_user_id(self) -> str:
        return self.data.member.user_id

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            channel_id=self.data.channel_id,
            user_id=self.data.member.user_id,
        )

    @override
    def get_event_description(self) -> str:
        return escape_tag(
            f"Interaction {self.data.id} from {self.data.member.user_id} "
            f"in {self.data.channel_id}: {self.data.custom_id}"
        )


class GuildCreateEvent(NoticeEvent):
    """A guild became available to the bot."""

    data: GuildCreatePayload

    @override
    def get_session_id(self) -> str:
        return _session_id(guild_id=self.data.guild.id)


class GuildUpdateEvent(NoticeEvent):
    """A guild was updated."""

    data: GuildUpdatePayload

    @override
    def get_session_id(self) -> str:
        return _session_id(guild_id=self.data.guild.id)


class GuildDeleteEvent(NoticeEvent):
    """A guild was deleted or became unavailable."""

    data: GuildDeletePayload

    @override
    def get_session_id(self) -> str:
        return _session_id(guild_id=self.data.guild_id)


class ChannelCreateEvent(NoticeEvent):
    """A channel became visible to the bot."""

    data: ChannelCreatePayload

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            channel_id=self.data.id,
        )


class ChannelUpdateEvent(NoticeEvent):
    """A channel was updated."""

    data: ChannelUpdatePayload

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            channel_id=self.data.id,
        )


class ChannelDeleteEvent(NoticeEvent):
    """A channel was deleted or became unavailable."""

    data: ChannelDeletePayload

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            channel_id=self.data.channel_id,
        )


class GuildMemberAddEvent(NoticeEvent):
    """A member joined a guild."""

    data: GuildMemberAddPayload

    @override
    def get_user_id(self) -> str:
        return self.data.user.id

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            user_id=self.data.user.id,
        )


class GuildMemberUpdateEvent(NoticeEvent):
    """A guild member was updated."""

    data: GuildMemberUpdatePayload

    @override
    def get_user_id(self) -> str:
        return self.data.member.user_id

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            user_id=self.data.member.user_id,
        )


class GuildMemberRemoveEvent(NoticeEvent):
    """A member left or was removed from a guild."""

    data: GuildMemberRemovePayload

    @override
    def get_user_id(self) -> str:
        return self.data.user_id

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            user_id=self.data.user_id,
        )


class GuildRoleCreateEvent(NoticeEvent):
    """A guild role was created."""

    data: GuildRoleCreatePayload

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            role_id=self.data.role.id,
        )


class GuildRoleUpdateEvent(NoticeEvent):
    """A guild role was updated."""

    data: GuildRoleUpdatePayload

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            role_id=self.data.role.id,
        )


class GuildRoleDeleteEvent(NoticeEvent):
    """A guild role was deleted."""

    data: GuildRoleDeletePayload

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            role_id=self.data.role_id,
        )


class PermissionsUpdateEvent(NoticeEvent):
    """Channel permissions changed."""

    data: PermissionsUpdatePayload

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            channel_id=self.data.channel_id,
        )


class GuildBanEvent(NoticeEvent):
    data: GuildBanPayload

    @override
    def get_user_id(self) -> str:
        return self.data.user_id

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            user_id=self.data.user_id,
        )


class GuildBanAddEvent(GuildBanEvent):
    """A user was banned from a guild."""


class GuildBanRemoveEvent(GuildBanEvent):
    """A user's guild ban was removed."""


class PresenceUpdateEvent(NoticeEvent):
    """A user's presence changed."""

    data: PresenceUpdatePayload

    @override
    def get_user_id(self) -> str:
        return self.data.user_id

    @override
    def get_session_id(self) -> str:
        return _session_id(guild_id=_NIL_UUID, user_id=self.data.user_id)


class VoiceStateUpdateEvent(NoticeEvent):
    """A user's voice or stage state changed."""

    data: VoiceStatePayload

    @override
    def get_user_id(self) -> str:
        return self.data.user_id

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            channel_id=self.data.channel_id,
            user_id=self.data.user_id,
        )


class VoiceCapsUpdateEvent(NoticeEvent):
    """A user's effective voice capabilities changed."""

    data: VoiceCapsUpdatePayload

    @override
    def get_user_id(self) -> str:
        return self.data.user_id

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            channel_id=self.data.channel_id,
            user_id=self.data.user_id,
        )


class VoiceChannelStatusEvent(NoticeEvent):
    """A voice channel's occupancy or mode changed."""

    data: VoiceChannelStatusPayload

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            channel_id=self.data.channel_id,
        )


class VoiceMoveEvent(NoticeEvent):
    """The current user was moved between voice channels."""

    data: VoiceMovePayload

    @override
    def get_user_id(self) -> str:
        return self.data.moved_by

    @override
    def get_session_id(self) -> str:
        return _session_id(
            guild_id=self.data.guild_id,
            channel_id=self.data.to_channel_id,
        )


_EVENT_SPECS: dict[str, tuple[type[Event], type[object]]] = {
    "MESSAGE_CREATE": (MessageCreateEvent, MessagePayload),
    "MESSAGE_UPDATE": (MessageUpdateEvent, MessagePayload),
    "MESSAGE_DELETE": (MessageDeleteEvent, MessageDeletePayload),
    "MESSAGE_REACTION_ADD": (MessageReactionAddEvent, ReactionPayload),
    "MESSAGE_REACTION_REMOVE": (MessageReactionRemoveEvent, ReactionPayload),
    "MESSAGE_STREAM_START": (MessageStreamStartEvent, MessagePayload),
    "MESSAGE_STREAM_DELTA": (
        MessageStreamDeltaEvent,
        MessageStreamDeltaPayload,
    ),
    "MESSAGE_STREAM_END": (MessageStreamEndEvent, MessagePayload),
    "TYPING_START": (TypingStartEvent, TypingPayload),
    "INTERACTION_CREATE": (InteractionCreateEvent, InteractionPayload),
    "GUILD_CREATE": (GuildCreateEvent, GuildCreatePayload),
    "GUILD_UPDATE": (GuildUpdateEvent, GuildUpdatePayload),
    "GUILD_DELETE": (GuildDeleteEvent, GuildDeletePayload),
    "CHANNEL_CREATE": (ChannelCreateEvent, ChannelCreatePayload),
    "CHANNEL_UPDATE": (ChannelUpdateEvent, ChannelUpdatePayload),
    "CHANNEL_DELETE": (ChannelDeleteEvent, ChannelDeletePayload),
    "GUILD_MEMBER_ADD": (GuildMemberAddEvent, GuildMemberAddPayload),
    "GUILD_MEMBER_UPDATE": (GuildMemberUpdateEvent, GuildMemberUpdatePayload),
    "GUILD_MEMBER_REMOVE": (GuildMemberRemoveEvent, GuildMemberRemovePayload),
    "GUILD_ROLE_CREATE": (GuildRoleCreateEvent, GuildRoleCreatePayload),
    "GUILD_ROLE_UPDATE": (GuildRoleUpdateEvent, GuildRoleUpdatePayload),
    "GUILD_ROLE_DELETE": (GuildRoleDeleteEvent, GuildRoleDeletePayload),
    "PERMISSIONS_UPDATE": (PermissionsUpdateEvent, PermissionsUpdatePayload),
    "GUILD_BAN_ADD": (GuildBanAddEvent, GuildBanPayload),
    "GUILD_BAN_REMOVE": (GuildBanRemoveEvent, GuildBanPayload),
    "PRESENCE_UPDATE": (PresenceUpdateEvent, PresenceUpdatePayload),
    "VOICE_STATE_UPDATE": (VoiceStateUpdateEvent, object),
    "VOICE_CAPS_UPDATE": (VoiceCapsUpdateEvent, VoiceCapsUpdatePayload),
    "VOICE_CHANNEL_STATUS": (
        VoiceChannelStatusEvent,
        VoiceChannelStatusPayload,
    ),
    "VOICE_MOVE": (VoiceMoveEvent, VoiceMovePayload),
}


def parse_event(
    event_type: str,
    data: JsonObject,
    self_id: str,
    sequence: int | None,
    *,
    role_ids_by_guild: dict[str, set[str]] | None = None,
) -> Event:
    """Validate a gateway dispatch and construct its NoneBot event."""
    event_spec = _EVENT_SPECS.get(event_type)
    if event_spec is None:
        return RawNoticeEvent(
            event_type=event_type,
            self_id=self_id,
            sequence=sequence,
            data=_JSON_OBJECT_ADAPTER.validate_python(data),
        )

    event_class, payload_class = event_spec
    try:
        if event_type == "MESSAGE_CREATE":
            payload = type_validate_python(MessagePayload, data)
            original_message = Message.from_payload(payload)
            message = original_message.copy()
            mentioned_roles = {_canonical_id(role_id) for role_id in payload.mention_roles}
            bot_role_ids = (
                role_ids_by_guild.get(payload.guild_id, set())
                if role_ids_by_guild is not None
                else set()
            )
            return MessageCreateEvent(
                event_type=event_type,
                self_id=self_id,
                sequence=sequence,
                time=payload.created_at,
                data=payload,
                message=message,
                original_message=original_message,
                to_me=(
                    payload.guild_id == _NIL_UUID
                    or _canonical_id(self_id)
                    in {_canonical_id(user_id) for user_id in payload.mentions}
                    or bool(mentioned_roles & {_canonical_id(role_id) for role_id in bot_role_ids})
                    or payload.mention_everyone
                ),
            )

        payload = (
            _VOICE_STATE_ADAPTER.validate_python(data)
            if event_type == "VOICE_STATE_UPDATE"
            else type_validate_python(payload_class, data)
        )
        return type_validate_python(
            event_class,
            {
                "event_type": event_type,
                "self_id": self_id,
                "sequence": sequence,
                "time": _event_time(payload),
                "data": payload,
            },
        )
    except ValidationError:
        return RawNoticeEvent(
            event_type=event_type,
            self_id=self_id,
            sequence=sequence,
            data=_JSON_OBJECT_ADAPTER.validate_python(data),
        )
