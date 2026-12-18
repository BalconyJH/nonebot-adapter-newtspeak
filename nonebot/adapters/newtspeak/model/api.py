from datetime import datetime
from typing import Literal
from uuid import uuid4

from pydantic import Field

from .base import NewtSpeakModel, NewtSpeakRequest
from .common import (
    AttachmentPreview,
    CardPayload,
    Channel,
    Guild,
    GuildBanner,
    GuildMember,
    MessagePayload,
)

type GuildChannelType = Literal["TEXT", "VOICE", "CATEGORY"]


class StickerItemReference(NewtSpeakRequest):
    item_id: str


class CreateMessage(NewtSpeakRequest):
    content: str = ""
    card: CardPayload | None = None
    reply_to_id: str | None = None
    attachment_ids: list[str] = Field(default_factory=list)
    nonce: str = Field(default_factory=lambda: uuid4().hex)
    visible_to_user_ids: list[str] | None = None
    sticker_items: list[StickerItemReference] | None = None
    visible_role_ids: list[str] | None = None
    visible_user_ids: list[str] | None = None


class EditMessage(NewtSpeakRequest):
    content: str | None = None
    visible_role_ids: list[str] | None = None
    visible_user_ids: list[str] | None = None


class InteractionCallback(NewtSpeakRequest):
    token: str
    type: Literal["ack", "reply", "update_message"]
    content: str | None = None
    card: CardPayload | None = None
    ephemeral: bool | None = None


class CreateChannel(NewtSpeakRequest):
    name: str
    type: GuildChannelType
    topic: str = ""
    position: int = 0
    parent_id: str | None = None
    user_limit: int = 0
    rate_limit_per_user: int = 0
    rate_limit_exempt_role_ids: list[str] = Field(default_factory=list)
    password: str = ""
    voice_note: str = ""
    private: bool = False
    visible_role_ids: list[str] = Field(default_factory=list)


class UpdateChannel(NewtSpeakRequest):
    name: str | None = None
    topic: str | None = None
    parent_id: str | None = None
    user_limit: int | None = None
    rate_limit_per_user: int | None = None
    rate_limit_exempt_role_ids: list[str] | None = None
    allow_restricted_visibility: bool | None = None
    default_visible_role_ids: list[str] | None = None
    force_default_visibility: bool | None = None
    password: str | None = None
    locked: bool | None = None
    voice_note: str | None = None


class UpdateMember(NewtSpeakRequest):
    nickname: str


class CreateRole(NewtSpeakRequest):
    name: str
    permissions: int = 0
    position: int = 1
    color: str | None = None
    hoist: bool | None = None
    mentionable: bool | None = None


class UpdateRole(NewtSpeakRequest):
    name: str
    permissions: int = 0
    position: int = 1
    color: str | None = None
    hoist: bool | None = None
    mentionable: bool | None = None


class Overwrite(NewtSpeakRequest):
    type: Literal["ROLE", "MEMBER"]
    allow: int = 0
    deny: int = 0


class PresignAttachment(NewtSpeakRequest):
    filename: str
    size: int
    mime: str = "application/octet-stream"


class AttachmentUpload(NewtSpeakModel):
    attachment_id: str
    upload_url: str
    expires_at: datetime
    preview: AttachmentPreview | Literal[""] | None = None


class VoiceJoin(NewtSpeakRequest):
    guild_id: str
    channel_id: str
    self_mute: bool = False
    self_deaf: bool = False


class GuildListResponse(NewtSpeakModel):
    guilds: list[Guild] = Field(default_factory=list)


class GuildDetail(NewtSpeakModel):
    guild: Guild
    member_count: int
    banners: list[GuildBanner] = Field(default_factory=list)


class ChannelListResponse(NewtSpeakModel):
    channels: list[Channel] = Field(default_factory=list)


class ChannelDetail(NewtSpeakModel):
    channel: Channel
    permissions: int | str
    locked: bool
    unlocked: bool


class GuildMemberListResponse(NewtSpeakModel):
    members: list[GuildMember] = Field(default_factory=list)


class MessageListResponse(NewtSpeakModel):
    messages: list[MessagePayload] = Field(default_factory=list)


class ReactionUser(NewtSpeakModel):
    user_id: str
    username: str
    display_name: str = ""
    avatar_url: str = ""
    reacted_at: datetime


class ReactionUserListResponse(NewtSpeakModel):
    emoji: str
    users: list[ReactionUser] = Field(default_factory=list)


class PermissionProjection(NewtSpeakModel):
    guild_id: str
    permissions: int | str
    channel_id: str | None = None
    locked: bool | None = None
    unlocked: bool | None = None


class ApiError(NewtSpeakModel):
    code: str
    message: str


class ApiErrorResponse(NewtSpeakModel):
    error: ApiError
    retry_after: int | None = None


class InteractionAcknowledgement(NewtSpeakModel):
    status: Literal["ACKED"]
