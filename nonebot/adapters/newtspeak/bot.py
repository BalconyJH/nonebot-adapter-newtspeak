from collections.abc import Iterable, Mapping
from pathlib import Path
import re
from types import TracebackType
from typing import Any, Self, cast, override
from urllib.parse import quote
from uuid import uuid4

from anyio import CancelScope
from anyio import Path as AsyncPath
from nonebot.message import handle_event
from nonebot.utils import escape_tag
from pydantic import TypeAdapter

from nonebot.adapters import Event as BaseEvent
from nonebot.adapters import Message as BaseMessage
from nonebot.adapters import MessageSegment as BaseMessageSegment

from . import adapter as adapter_module
from .api import api_method
from .config import ClientConfig
from .event import (
    Event,
    GuildCreateEvent,
    GuildDeleteEvent,
    GuildMemberRemoveEvent,
    GuildMemberUpdateEvent,
    GuildRoleDeleteEvent,
    InteractionCreateEvent,
    MessageEvent,
)
from .exception import UnsupportedMessageSegment
from .message import Message, MessageSegment, _canonical_id
from .methods.base import _model_body
from .methods.moderation import _ModerationApiMethods
from .methods.resource import _ResourceApiMethods
from .methods.sticker import _StickerApiMethods
from .methods.voice import _VoiceApiMethods
from .model.api import (
    AttachmentUpload,
    ChannelDetail,
    ChannelListResponse,
    CreateChannel,
    CreateRole,
    EditMessage,
    GuildDetail,
    GuildListResponse,
    GuildMemberListResponse,
    InteractionAcknowledgement,
    InteractionCallback,
    MessageListResponse,
    Overwrite,
    PermissionProjection,
    PresignAttachment,
    ReactionUser,
    ReactionUserListResponse,
    UpdateChannel,
    UpdateMember,
    UpdateRole,
    VoiceJoin,
)
from .model.base import JsonObject, JsonValue, Query
from .model.common import (
    Card,
    CardPayload,
    Channel,
    ChannelOverwrite,
    ChannelOverwriteView,
    CurrentBot,
    Guild,
    GuildMember,
    Member,
    MemberRole,
    MessagePayload,
    Role,
    VoiceJoinResult,
)
from .model.message import (
    AttachmentContentUpload,
    MessageStreamAppendResult,
    UploadLimit,
)
from .model.moderation import (
    CreateGuildBan,
    CreateInvite,
    GuildBan,
    GuildInvite,
    InviteRecord,
)
from .model.resource import UpdateGuild
from .model.voice import (
    VoiceLeaveResult,
    VoiceStateListResponse,
    VoiceStateView,
    VoiceTokenRefresh,
)
from .utils import log

_CURRENT_BOT_ADAPTER = TypeAdapter(CurrentBot)
_GUILD_ADAPTER = TypeAdapter(Guild)
_GUILD_DETAIL_ADAPTER = TypeAdapter(GuildDetail)
_GUILD_LIST_ADAPTER = TypeAdapter(GuildListResponse)
_CHANNEL_ADAPTER = TypeAdapter(Channel)
_CHANNEL_DETAIL_ADAPTER = TypeAdapter(ChannelDetail)
_CHANNEL_LIST_ADAPTER = TypeAdapter(ChannelListResponse)
_MEMBER_ADAPTER = TypeAdapter(GuildMember)
_MEMBER_LIST_ADAPTER = TypeAdapter(GuildMemberListResponse)
_MEMBER_MODEL_ADAPTER = TypeAdapter(Member)
_MEMBER_ROLE_ADAPTER = TypeAdapter(MemberRole)
_ROLE_ADAPTER = TypeAdapter(Role)
_ROLE_LIST_ADAPTER = TypeAdapter(list[Role])
_OVERWRITE_ADAPTER = TypeAdapter(ChannelOverwrite)
_OVERWRITE_LIST_ADAPTER = TypeAdapter(list[ChannelOverwriteView])
_MESSAGE_ADAPTER = TypeAdapter(MessagePayload)
_MESSAGE_LIST_ADAPTER = TypeAdapter(MessageListResponse)
_REACTION_USERS_ADAPTER = TypeAdapter(ReactionUserListResponse)
_PERMISSION_ADAPTER = TypeAdapter(PermissionProjection)
_VOICE_JOIN_ADAPTER = TypeAdapter(VoiceJoinResult)
_INTERACTION_ACK_ADAPTER = TypeAdapter(InteractionAcknowledgement)
_ATTACHMENT_UPLOAD_ADAPTER = TypeAdapter(AttachmentUpload)
_ATTACHMENT_CONTENT_ADAPTER = TypeAdapter(AttachmentContentUpload | None)
_UPLOAD_LIMIT_ADAPTER = TypeAdapter(UploadLimit)
_STREAM_APPEND_ADAPTER = TypeAdapter(MessageStreamAppendResult)
_GUILD_BAN_ADAPTER = TypeAdapter(GuildBan)
_GUILD_BAN_LIST_ADAPTER = TypeAdapter(list[GuildBan])
_INVITE_RECORD_ADAPTER = TypeAdapter(InviteRecord)
_GUILD_INVITE_LIST_ADAPTER = TypeAdapter(list[GuildInvite])
_VOICE_LEAVE_ADAPTER = TypeAdapter(VoiceLeaveResult)
_VOICE_TOKEN_REFRESH_ADAPTER = TypeAdapter(VoiceTokenRefresh)
_VOICE_STATE_LIST_ADAPTER = TypeAdapter(VoiceStateListResponse)

__all__ = ("Bot", "MessageStream")


def _card_body(card: CardPayload) -> JsonObject:
    return _model_body(card) if isinstance(card, Card) else card


async def _check_reply(bot: "Bot", event: MessageEvent) -> None:
    reply_to_id = event.data.reply_to_id
    if reply_to_id is None:
        for segment in event.message:
            if segment.type == "reply":
                raw_id = segment.data.get("message_id")
                if isinstance(raw_id, str) and raw_id:
                    reply_to_id = raw_id
                    break
    if "reply" in event.message:
        event.message = event.message.exclude("reply")
        if event.message and event.message[0].is_text():
            text = str(event.message[0].data.get("text", "")).lstrip()
            if text:
                event.message[0].data["text"] = text
            else:
                event.message.pop(0)
        if not event.message:
            event.message.append(MessageSegment.text(""))
    if reply_to_id is None:
        return
    if event.reply is None:
        try:
            event.reply = await bot.get_message(event.data.channel_id, reply_to_id)
        except Exception as exc:
            log(
                "DEBUG",
                f"Bot {escape_tag(bot.self_id)} failed to fetch replied message "
                f"{escape_tag(reply_to_id)}: {escape_tag(str(exc))}",
            )
            return
    if _canonical_id(event.reply.author_id) == _canonical_id(bot.self_id):
        event.to_me = True


def _check_at_me(bot: "Bot", event: MessageEvent) -> None:
    self_id = _canonical_id(bot.self_id)
    bot_role_ids = {
        _canonical_id(role_id) for role_id in bot._role_ids_by_guild.get(event.data.guild_id, set())
    }

    def is_at_me(segment: MessageSegment) -> bool:
        if segment.type == "mention":
            user_id = segment.data.get("user_id")
            return isinstance(user_id, str) and _canonical_id(user_id) == self_id
        if segment.type == "mention_role":
            role_id = segment.data.get("role_id")
            return isinstance(role_id, str) and _canonical_id(role_id) in bot_role_ids
        return False

    while event.message and is_at_me(event.message[0]):
        event.to_me = True
        event.message.pop(0)
        if event.message and event.message[0].is_text():
            text = str(event.message[0].data.get("text", "")).lstrip()
            if text:
                event.message[0].data["text"] = text
            else:
                event.message.pop(0)

    if event.message:
        index = -1
        if (
            event.message[index].is_text()
            and not str(event.message[index].data.get("text", "")).strip()
        ):
            index -= 1
        if len(event.message) >= abs(index) and is_at_me(event.message[index]):
            event.to_me = True
            del event.message[index:]

    if not event.message:
        event.message.append(MessageSegment.text(""))


def _check_nickname(bot: "Bot", event: MessageEvent) -> None:
    if not event.message or not event.message[0].is_text():
        return
    nicknames = {re.escape(name) for name in bot.config.nickname}
    if not nicknames:
        return
    text = str(event.message[0].data.get("text", ""))
    match = re.match(
        rf"(?:{'|'.join(nicknames)})(?:[\s,\uFF0C]+|$)",
        text,
        flags=re.IGNORECASE,
    )
    if match is not None:
        event.to_me = True
        event.message[0].data["text"] = text[match.end() :]


class MessageStream:
    """A server-side streaming message owned by one Bot."""

    def __init__(self, bot: "Bot", message: MessagePayload) -> None:
        self.bot = bot
        self.message: MessagePayload = message
        self.channel_id: str = message.channel_id
        self.id: str = message.id
        self.ended: bool = False

    async def append(self, delta: str) -> MessageStreamAppendResult:
        if self.ended:
            raise RuntimeError("Message stream has already ended")
        return await self.bot.append_message_stream(self.channel_id, self.id, delta)

    async def end(
        self,
        *,
        content: str | None = None,
        card: CardPayload | None = None,
    ) -> MessagePayload:
        if self.ended:
            return self.message
        self.message = await self.bot.end_message_stream(
            self.channel_id,
            self.id,
            content=content,
            card=card,
        )
        self.ended = True
        return self.message

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if not self.ended:
            with CancelScope(shield=True):
                await self.end()


class Bot(
    _ResourceApiMethods,
    _ModerationApiMethods,
    _VoiceApiMethods,
    _StickerApiMethods,
):
    adapter: "adapter_module.Adapter"  # ty: ignore[incompatible-mutable-override]  # pyrefly: ignore[bad-override-mutable-attribute]

    def __init__(
        self,
        adapter: "adapter_module.Adapter",
        self_id: str,
        client: ClientConfig,
        *,
        role_ids_by_guild: dict[str, set[str]] | None = None,
    ) -> None:
        if not isinstance(adapter, adapter_module.Adapter):
            raise TypeError(f"Expected NewtSpeak Adapter, got {type(adapter).__name__}")
        super().__init__(adapter, self_id)
        self.client = client
        self._role_ids_by_guild = role_ids_by_guild if role_ids_by_guild is not None else {}

    @override
    def __getattr__(self, name: str) -> Any:
        raise AttributeError(f"'{type(self).__name__}' object has no attribute {name!r}")

    @property
    def newtspeak_adapter(self) -> "adapter_module.Adapter":
        return self.adapter

    async def handle_event(self, event: Event) -> None:
        if isinstance(event, MessageEvent):
            if self.client.ignore_self and _canonical_id(event.get_user_id()) == _canonical_id(
                self.self_id
            ):
                return
            await _check_reply(self, event)
            _check_at_me(self, event)
            _check_nickname(self, event)
        await handle_event(self, event)

    def _update_gateway_state(self, event: Event) -> None:
        if isinstance(event, GuildCreateEvent):
            if event.data.member.user_id == self.self_id:
                self._role_ids_by_guild[event.data.guild.id] = set(event.data.member.role_ids)
        elif isinstance(event, GuildMemberUpdateEvent):
            if event.data.member.user_id == self.self_id:
                self._role_ids_by_guild[event.data.guild_id] = set(event.data.role_ids)
        elif isinstance(event, GuildRoleDeleteEvent):
            role_ids = self._role_ids_by_guild.get(event.data.guild_id)
            if role_ids is not None:
                role_ids.discard(event.data.role_id)
        elif isinstance(event, (GuildDeleteEvent, GuildMemberRemoveEvent)) and (
            not isinstance(event, GuildMemberRemoveEvent) or event.data.user_id == self.self_id
        ):
            self._role_ids_by_guild.pop(event.data.guild_id, None)

    @override
    async def send(
        self,
        event: BaseEvent,
        message: str | BaseMessage[Any] | BaseMessageSegment[Any],
        **kwargs: Any,
    ) -> MessagePayload:
        if not isinstance(message, (str, Message, MessageSegment)):
            raise TypeError(f"Cannot send {type(message).__name__} through NewtSpeak")
        if isinstance(event, InteractionCreateEvent):
            return await self.reply_interaction(
                event,
                message,
                ephemeral=cast("bool", kwargs.get("ephemeral", True)),
            )
        if not isinstance(event, MessageEvent):
            raise TypeError(f"Cannot send to {event.get_event_name()}")
        reply_to_id = event.message_id if kwargs.get("reply") else None
        visible_to_user_ids = cast("Iterable[str] | None", kwargs.get("visible_to_user_ids"))
        visible_role_ids = cast("Iterable[str] | None", kwargs.get("visible_role_ids"))
        visible_user_ids = cast("Iterable[str] | None", kwargs.get("visible_user_ids"))
        return await self.send_message(
            event.data.channel_id,
            message,
            reply_to_id=reply_to_id,
            visible_to_user_ids=visible_to_user_ids,
            visible_role_ids=visible_role_ids,
            visible_user_ids=visible_user_ids,
        )

    @api_method
    async def request(
        self,
        method: str,
        path: str,
        *,
        query: Query | None = None,
        body: JsonValue = None,
    ) -> JsonValue:
        return await self.newtspeak_adapter.request_api(
            self.client,
            method,
            path,
            query=query,
            body=body,
        )

    @api_method
    async def get_current_bot(self) -> CurrentBot:
        return await self.newtspeak_adapter.request_api(
            self.client, "GET", "/me", response_type=_CURRENT_BOT_ADAPTER
        )

    @api_method
    async def get_guilds(self) -> list[Guild]:
        response = await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            "/guilds",
            response_type=_GUILD_LIST_ADAPTER,
        )
        return response.guilds

    @api_method
    async def get_guild(self, guild_id: str) -> GuildDetail:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            f"/guilds/{guild_id}",
            response_type=_GUILD_DETAIL_ADAPTER,
        )

    @api_method
    async def update_guild(self, guild_id: str, update: UpdateGuild) -> Guild:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "PATCH",
            f"/guilds/{guild_id}",
            body=_model_body(update),
            response_type=_GUILD_ADAPTER,
        )

    @api_method
    async def get_channels(self, guild_id: str) -> list[Channel]:
        response = await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            f"/guilds/{guild_id}/channels",
            response_type=_CHANNEL_LIST_ADAPTER,
        )
        return response.channels

    @api_method
    async def get_channel(self, channel_id: str) -> ChannelDetail:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            f"/channels/{channel_id}",
            response_type=_CHANNEL_DETAIL_ADAPTER,
        )

    @api_method
    async def create_channel(self, guild_id: str, channel: CreateChannel) -> Channel:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "POST",
            f"/guilds/{guild_id}/channels",
            body=_model_body(channel),
            response_type=_CHANNEL_ADAPTER,
        )

    @api_method
    async def update_channel(self, channel_id: str, update: UpdateChannel) -> Channel:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "PATCH",
            f"/channels/{channel_id}",
            body=_model_body(update),
            response_type=_CHANNEL_ADAPTER,
        )

    @api_method
    async def delete_channel(self, channel_id: str) -> None:
        await self.newtspeak_adapter.request_api(self.client, "DELETE", f"/channels/{channel_id}")

    @api_method
    async def get_members(self, guild_id: str) -> list[GuildMember]:
        response = await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            f"/guilds/{guild_id}/members",
            response_type=_MEMBER_LIST_ADAPTER,
        )
        return response.members

    @api_method
    async def get_member(self, guild_id: str, member_id: str) -> GuildMember:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            f"/guilds/{guild_id}/members/{member_id}",
            response_type=_MEMBER_ADAPTER,
        )

    @api_method
    async def update_member(self, guild_id: str, member_id: str, update: UpdateMember) -> Member:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "PATCH",
            f"/guilds/{guild_id}/members/{member_id}",
            body=_model_body(update),
            response_type=_MEMBER_MODEL_ADAPTER,
        )

    @api_method
    async def kick_member(self, guild_id: str, member_id: str) -> None:
        await self.newtspeak_adapter.request_api(
            self.client,
            "DELETE",
            f"/guilds/{guild_id}/members/{member_id}",
        )

    @api_method
    async def leave_guild(self, guild_id: str) -> None:
        await self.newtspeak_adapter.request_api(
            self.client, "DELETE", f"/guilds/{guild_id}/members/@me"
        )

    @api_method
    async def get_permissions(self, guild_id: str) -> PermissionProjection:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            f"/guilds/{guild_id}/permissions/@me",
            response_type=_PERMISSION_ADAPTER,
        )

    @api_method
    async def get_channel_permissions(self, guild_id: str, channel_id: str) -> PermissionProjection:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            f"/guilds/{guild_id}/channels/{channel_id}/permissions/@me",
            response_type=_PERMISSION_ADAPTER,
        )

    @api_method
    async def get_roles(self, guild_id: str) -> list[Role]:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            f"/guilds/{guild_id}/roles",
            response_type=_ROLE_LIST_ADAPTER,
        )

    @api_method
    async def get_role(self, guild_id: str, role_id: str) -> Role:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            f"/guilds/{guild_id}/roles/{role_id}",
            response_type=_ROLE_ADAPTER,
        )

    @api_method
    async def create_role(self, guild_id: str, role: CreateRole) -> Role:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "POST",
            f"/guilds/{guild_id}/roles",
            body=_model_body(role, include_defaults=True, exclude_none=True),
            response_type=_ROLE_ADAPTER,
        )

    @api_method
    async def update_role(self, guild_id: str, role_id: str, update: UpdateRole) -> Role:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "PATCH",
            f"/guilds/{guild_id}/roles/{role_id}",
            body=_model_body(update, include_defaults=True, exclude_none=True),
            response_type=_ROLE_ADAPTER,
        )

    @api_method
    async def delete_role(self, guild_id: str, role_id: str) -> None:
        await self.newtspeak_adapter.request_api(
            self.client, "DELETE", f"/guilds/{guild_id}/roles/{role_id}"
        )

    @api_method
    async def add_member_role(self, guild_id: str, member_id: str, role_id: str) -> MemberRole:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "PUT",
            f"/guilds/{guild_id}/members/{member_id}/roles/{role_id}",
            response_type=_MEMBER_ROLE_ADAPTER,
        )

    @api_method
    async def remove_member_role(self, guild_id: str, member_id: str, role_id: str) -> None:
        await self.newtspeak_adapter.request_api(
            self.client,
            "DELETE",
            f"/guilds/{guild_id}/members/{member_id}/roles/{role_id}",
        )

    @api_method
    async def get_channel_overwrites(
        self, guild_id: str, channel_id: str
    ) -> list[ChannelOverwriteView]:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            f"/guilds/{guild_id}/channels/{channel_id}/overwrites",
            response_type=_OVERWRITE_LIST_ADAPTER,
        )

    @api_method
    async def set_channel_overwrite(
        self,
        guild_id: str,
        channel_id: str,
        target_id: str,
        overwrite: Overwrite,
    ) -> ChannelOverwrite:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "PUT",
            f"/guilds/{guild_id}/channels/{channel_id}/overwrites/{target_id}",
            body=_model_body(overwrite),
            response_type=_OVERWRITE_ADAPTER,
        )

    @api_method
    async def delete_channel_overwrite(
        self,
        guild_id: str,
        channel_id: str,
        target_id: str,
        *,
        overwrite_type: str | None = None,
    ) -> None:
        query: Query | None = {"type": overwrite_type} if overwrite_type is not None else None
        await self.newtspeak_adapter.request_api(
            self.client,
            "DELETE",
            f"/guilds/{guild_id}/channels/{channel_id}/overwrites/{target_id}",
            query=query,
        )

    @api_method
    async def ban_user(self, guild_id: str, user_id: str, *, reason: str | None = None) -> GuildBan:
        request = CreateGuildBan.model_validate({} if reason is None else {"reason": reason})
        return await self.newtspeak_adapter.request_api(
            self.client,
            "PUT",
            f"/guilds/{guild_id}/bans/{user_id}",
            body=_model_body(request),
            response_type=_GUILD_BAN_ADAPTER,
        )

    @api_method
    async def unban_user(self, guild_id: str, user_id: str) -> None:
        await self.newtspeak_adapter.request_api(
            self.client, "DELETE", f"/guilds/{guild_id}/bans/{user_id}"
        )

    @api_method
    async def get_bans(self, guild_id: str) -> list[GuildBan]:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            f"/guilds/{guild_id}/bans",
            response_type=_GUILD_BAN_LIST_ADAPTER,
        )

    @api_method
    async def create_invite(
        self,
        guild_id: str,
        *,
        ttl_seconds: int | None = None,
        max_uses: int | None = None,
    ) -> InviteRecord:
        values: dict[str, int] = {}
        if ttl_seconds is not None:
            values["ttl_seconds"] = ttl_seconds
        if max_uses is not None:
            values["max_uses"] = max_uses
        request = CreateInvite.model_validate(values)
        return await self.newtspeak_adapter.request_api(
            self.client,
            "POST",
            f"/guilds/{guild_id}/invites",
            body=_model_body(request),
            response_type=_INVITE_RECORD_ADAPTER,
        )

    @api_method
    async def get_invites(self, guild_id: str) -> list[GuildInvite]:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            f"/guilds/{guild_id}/invites",
            response_type=_GUILD_INVITE_LIST_ADAPTER,
        )

    @api_method
    async def delete_invite(self, code: str) -> None:
        await self.newtspeak_adapter.request_api(self.client, "DELETE", f"/invites/{code}")

    @api_method
    async def send_message(
        self,
        channel_id: str,
        message: str | Message | MessageSegment,
        *,
        reply_to_id: str | None = None,
        visible_to_user_ids: Iterable[str] | None = None,
        visible_role_ids: Iterable[str] | None = None,
        visible_user_ids: Iterable[str] | None = None,
        nonce: str | None = None,
    ) -> MessagePayload:
        outgoing = message if isinstance(message, Message) else Message(message)
        request = outgoing.to_message_create()
        update: dict[str, object] = {"nonce": nonce or request.nonce}
        if reply_to_id is not None:
            if request.reply_to_id is not None and request.reply_to_id != reply_to_id:
                raise ValueError("Message contains a different reply target")
            update["reply_to_id"] = reply_to_id
        if visible_to_user_ids is not None:
            update["visible_to_user_ids"] = list(visible_to_user_ids)
        if visible_role_ids is not None:
            update["visible_role_ids"] = list(visible_role_ids)
        if visible_user_ids is not None:
            update["visible_user_ids"] = list(visible_user_ids)
        request = request.model_copy(update=update)
        return await self.newtspeak_adapter.request_api(
            self.client,
            "POST",
            f"/channels/{channel_id}/messages",
            body=_model_body(request),
            response_type=_MESSAGE_ADAPTER,
        )

    async def send_card(
        self,
        channel_id: str,
        card: CardPayload,
        *,
        content: str = "",
    ) -> MessagePayload:
        return await self.send_message(channel_id, Message(content) + MessageSegment.card(card))

    async def send_ephemeral(
        self,
        channel_id: str,
        user_id: str,
        message: str | Message | MessageSegment,
    ) -> MessagePayload:
        return await self.send_message(channel_id, message, visible_to_user_ids=[user_id])

    @api_method
    async def get_messages(
        self,
        channel_id: str,
        *,
        before: str | None = None,
        after: str | None = None,
        limit: int | None = None,
    ) -> list[MessagePayload]:
        query: dict[str, str | int] = {}
        if before is not None:
            query["before"] = before
        if after is not None:
            query["after"] = after
        if limit is not None:
            query["limit"] = limit
        response = await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            f"/channels/{channel_id}/messages",
            query=query,
            response_type=_MESSAGE_LIST_ADAPTER,
        )
        return response.messages

    @api_method
    async def get_message(self, channel_id: str, message_id: str) -> MessagePayload:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            f"/channels/{channel_id}/messages/{message_id}",
            response_type=_MESSAGE_ADAPTER,
        )

    @api_method
    async def edit_message(
        self,
        channel_id: str,
        message_id: str,
        content: str | None = None,
        *,
        visible_role_ids: Iterable[str] | None = None,
        visible_user_ids: Iterable[str] | None = None,
    ) -> MessagePayload:
        changes: dict[str, object] = {}
        if content is not None:
            changes["content"] = content
        if visible_role_ids is not None:
            changes["visible_role_ids"] = list(visible_role_ids)
        if visible_user_ids is not None:
            changes["visible_user_ids"] = list(visible_user_ids)
        if not changes:
            raise ValueError("Message edit requires at least one changed field")
        update = EditMessage.model_validate(changes)
        return await self.newtspeak_adapter.request_api(
            self.client,
            "PATCH",
            f"/channels/{channel_id}/messages/{message_id}",
            body=_model_body(update),
            response_type=_MESSAGE_ADAPTER,
        )

    @api_method
    async def delete_message(self, channel_id: str, message_id: str) -> None:
        await self.newtspeak_adapter.request_api(
            self.client,
            "DELETE",
            f"/channels/{channel_id}/messages/{message_id}",
        )

    @api_method
    async def add_reaction(self, channel_id: str, message_id: str, emoji: str) -> None:
        await self.newtspeak_adapter.request_api(
            self.client,
            "PUT",
            f"/channels/{channel_id}/messages/{message_id}/reactions/{quote(emoji, safe='')}/@me",
        )

    @api_method
    async def remove_reaction(self, channel_id: str, message_id: str, emoji: str) -> None:
        await self.newtspeak_adapter.request_api(
            self.client,
            "DELETE",
            f"/channels/{channel_id}/messages/{message_id}/reactions/{quote(emoji, safe='')}/@me",
        )

    @api_method
    async def get_reaction_users(
        self, channel_id: str, message_id: str, emoji: str
    ) -> list[ReactionUser]:
        response = await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            f"/channels/{channel_id}/messages/{message_id}/reactions/{quote(emoji, safe='')}",
            response_type=_REACTION_USERS_ADAPTER,
        )
        return response.users

    @api_method
    async def send_typing(self, channel_id: str) -> None:
        await self.newtspeak_adapter.request_api(
            self.client, "POST", f"/channels/{channel_id}/typing"
        )

    @api_method
    async def presign_attachment(
        self,
        channel_id: str,
        *,
        filename: str,
        size: int,
        mime: str = "application/octet-stream",
    ) -> AttachmentUpload:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "POST",
            f"/channels/{channel_id}/attachments/presign",
            body=_model_body(PresignAttachment(filename=filename, size=size, mime=mime)),
            response_type=_ATTACHMENT_UPLOAD_ADAPTER,
        )

    @api_method
    async def upload_attachment_content(
        self,
        upload_url: str,
        content: bytes,
        *,
        content_type: str = "application/octet-stream",
    ) -> AttachmentContentUpload | None:
        return await self.newtspeak_adapter.upload_content(
            self.client,
            upload_url,
            content,
            content_type=content_type,
            response_type=_ATTACHMENT_CONTENT_ADAPTER,
        )

    @api_method
    async def get_upload_limit(self, guild_id: str) -> UploadLimit:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            f"/guilds/{guild_id}/upload-limit",
            response_type=_UPLOAD_LIMIT_ADAPTER,
        )

    @api_method
    async def search_messages(
        self,
        query: str,
        *,
        guild_id: str | None = None,
        channel_id: str | None = None,
        limit: int | None = None,
    ) -> list[MessagePayload]:
        params: dict[str, str | int] = {"q": query}
        if guild_id is not None:
            params["guild_id"] = guild_id
        if channel_id is not None:
            params["channel_id"] = channel_id
        if limit is not None:
            params["limit"] = limit
        response = await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            "/search/messages",
            query=params,
            response_type=_MESSAGE_LIST_ADAPTER,
        )
        return response.messages

    @api_method
    async def start_message_stream(
        self,
        channel_id: str,
        *,
        content: str = "",
        reply_to_id: str | None = None,
        nonce: str | None = None,
    ) -> MessageStream:
        body: JsonObject = {"content": content, "nonce": nonce or uuid4().hex}
        if reply_to_id is not None:
            body["reply_to_id"] = reply_to_id
        message = await self.newtspeak_adapter.request_api(
            self.client,
            "POST",
            f"/channels/{channel_id}/messages/stream",
            body=body,
            response_type=_MESSAGE_ADAPTER,
        )
        return MessageStream(self, message)

    @api_method
    async def append_message_stream(
        self, channel_id: str, message_id: str, delta: str
    ) -> MessageStreamAppendResult:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "POST",
            f"/channels/{channel_id}/messages/{message_id}/stream",
            body={"delta": delta},
            response_type=_STREAM_APPEND_ADAPTER,
        )

    @api_method
    async def end_message_stream(
        self,
        channel_id: str,
        message_id: str,
        *,
        content: str | None = None,
        card: CardPayload | None = None,
    ) -> MessagePayload:
        body: JsonObject = {}
        if content is not None:
            body["content"] = content
        if card is not None:
            body["card"] = _card_body(card)
        return await self.newtspeak_adapter.request_api(
            self.client,
            "POST",
            f"/channels/{channel_id}/messages/{message_id}/stream/end",
            body=body,
            response_type=_MESSAGE_ADAPTER,
        )

    @api_method
    async def acknowledge_interaction(
        self, event: InteractionCreateEvent
    ) -> InteractionAcknowledgement:
        callback = InteractionCallback(token=event.data.token, type="ack")
        return await self.newtspeak_adapter.request_api(
            self.client,
            "POST",
            f"/interactions/{event.data.id}/callback",
            body=_model_body(callback),
            response_type=_INTERACTION_ACK_ADAPTER,
        )

    @api_method
    async def reply_interaction(
        self,
        event: InteractionCreateEvent,
        message: str | Message | MessageSegment,
        *,
        ephemeral: bool = True,
    ) -> MessagePayload:
        outgoing = message if isinstance(message, Message) else Message(message)
        request = outgoing.to_message_create()
        if (
            request.reply_to_id not in (None, "")
            or request.attachment_ids
            or (request.sticker_items is not None and request.sticker_items)
        ):
            raise UnsupportedMessageSegment(
                "interaction",
                "interaction replies support only text and one card",
            )
        callback = InteractionCallback(
            token=event.data.token,
            type="reply",
            content=request.content,
            card=request.card,
            ephemeral=ephemeral,
        )
        return await self.newtspeak_adapter.request_api(
            self.client,
            "POST",
            f"/interactions/{event.data.id}/callback",
            body=_model_body(callback),
            response_type=_MESSAGE_ADAPTER,
        )

    @api_method
    async def update_interaction_message(
        self,
        event: InteractionCreateEvent,
        *,
        content: str | None = None,
        card: CardPayload | None = None,
    ) -> MessagePayload:
        callback = InteractionCallback(
            token=event.data.token,
            type="update_message",
            content=content,
            card=card,
        )
        return await self.newtspeak_adapter.request_api(
            self.client,
            "POST",
            f"/interactions/{event.data.id}/callback",
            body=_model_body(callback),
            response_type=_MESSAGE_ADAPTER,
        )

    @api_method
    async def join_voice(
        self,
        guild_id: str,
        channel_id: str,
        *,
        self_mute: bool = False,
        self_deaf: bool = False,
    ) -> VoiceJoinResult:
        body = _model_body(
            VoiceJoin(
                guild_id=guild_id,
                channel_id=channel_id,
                self_mute=self_mute,
                self_deaf=self_deaf,
            )
        )
        return await self.newtspeak_adapter.request_api(
            self.client,
            "POST",
            "/voice/join",
            body=body,
            response_type=_VOICE_JOIN_ADAPTER,
        )

    @api_method
    async def leave_voice(self, guild_id: str) -> VoiceLeaveResult:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "POST",
            "/voice/leave",
            body={"guild_id": guild_id},
            response_type=_VOICE_LEAVE_ADAPTER,
        )

    @api_method
    async def refresh_voice_token(self, guild_id: str) -> VoiceTokenRefresh:
        return await self.newtspeak_adapter.request_api(
            self.client,
            "POST",
            "/voice/refresh-token",
            body={"guild_id": guild_id},
            response_type=_VOICE_TOKEN_REFRESH_ADAPTER,
        )

    @api_method
    async def get_voice_states(self, guild_id: str, channel_id: str) -> list[VoiceStateView]:
        response = await self.newtspeak_adapter.request_api(
            self.client,
            "GET",
            f"/guilds/{guild_id}/channels/{channel_id}/voice-states",
            response_type=_VOICE_STATE_LIST_ADAPTER,
        )
        return response.voice_states

    @api_method
    async def upload_file(
        self,
        method: str,
        path: str,
        content: bytes,
        *,
        filename: str,
        content_type: str = "application/octet-stream",
        fields: Mapping[str, str] | None = None,
    ) -> JsonValue:
        return await self.newtspeak_adapter.upload_api(
            self.client,
            method,
            path,
            content,
            filename=filename,
            content_type=content_type,
            fields=fields,
        )

    async def upload_path(
        self,
        method: str,
        path: str,
        file_path: str | Path,
        *,
        content_type: str = "application/octet-stream",
        fields: Mapping[str, str] | None = None,
    ) -> JsonValue:
        local_path = AsyncPath(file_path)
        return await self.upload_file(
            method,
            path,
            await local_path.read_bytes(),
            filename=local_path.name,
            content_type=content_type,
            fields=fields,
        )
