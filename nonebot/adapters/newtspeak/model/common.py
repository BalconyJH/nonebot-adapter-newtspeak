from datetime import datetime
from typing import Literal

from pydantic import Field

from .base import JsonObject, NewtSpeakModel

type ChannelType = Literal["TEXT", "VOICE", "CATEGORY", "DM", "GROUP_DM"]
type MessageType = Literal[
    "DEFAULT",
    "SYSTEM",
    "STICKER",
    "SYSTEM_ADMIN",
    "SYSTEM_RECIPIENT_ADD",
    "SYSTEM_RECIPIENT_REMOVE",
    "SYSTEM_CHANNEL_NAME_CHANGE",
]
type ButtonStyle = Literal["primary", "secondary", "success", "danger"]
type ButtonSize = Literal["xs", "sm", "md", "lg"]
type AttachmentPreview = Literal["image", "audio", "video", "pdf"]


class BotProfile(NewtSpeakModel):
    id: str
    user_id: str
    owner_user_id: str
    name: str
    home_guild_id: str | None = None
    description: str = ""
    avatar_url: str = ""
    created_at: datetime
    updated_at: datetime


class User(NewtSpeakModel):
    id: str
    username: str
    is_bot: bool = False
    display_name: str = ""
    bio: str = ""
    avatar_url: str = ""
    avatar_animated: bool = False
    banner_url: str = ""
    accent_color: str = ""
    email: str | None = None
    system_admin: bool = False
    disabled_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class CurrentBot(NewtSpeakModel):
    bot: BotProfile
    user: User


class Guild(NewtSpeakModel):
    id: str
    name: str
    owner_user_id: str
    description: str = ""
    icon_url: str = ""
    banner_url: str = ""
    restriction_badge_visible: bool = True
    restriction_reason_required: bool = True
    default_channel_id: str | None = None
    created_at: datetime
    updated_at: datetime


class GuildMember(NewtSpeakModel):
    member_id: str
    user_id: str
    username: str
    nickname: str = ""
    is_bot: bool = False
    is_owner: bool = False
    role_ids: list[str] = Field(default_factory=list)


class Member(NewtSpeakModel):
    id: str
    guild_id: str
    user_id: str
    nickname: str = ""
    name_style_role_id: str | None = None
    created_at: datetime
    role_ids: list[str] = Field(default_factory=list)


class MemberRole(NewtSpeakModel):
    member_id: str
    role_id: str


class Role(NewtSpeakModel):
    id: str
    guild_id: str
    name: str
    permissions: int
    position: int
    is_everyone: bool = False
    style: JsonObject | str = Field(default_factory=dict)
    color: str = ""
    hoist: bool = False
    mentionable: bool = False
    managed: bool = False
    created_at: datetime
    updated_at: datetime


class Channel(NewtSpeakModel):
    id: str
    guild_id: str
    name: str
    type: ChannelType
    topic: str = ""
    position: int = 0
    parent_id: str | None = None
    user_limit: int = 0
    rate_limit_per_user: int = 0
    rate_limit_exempt_role_ids: list[str] = Field(default_factory=list)
    allow_restricted_visibility: bool = True
    default_visible_role_ids: list[str] = Field(default_factory=list)
    force_default_visibility: bool = False
    locked: bool = False
    voice_note: str = ""
    created_at: datetime
    updated_at: datetime


class ChannelOverwrite(NewtSpeakModel):
    id: str
    channel_id: str
    type: Literal["ROLE", "MEMBER"]
    target_id: str
    allow: int = 0
    deny: int = 0
    created_at: datetime
    updated_at: datetime


class ChannelOverwriteView(NewtSpeakModel):
    id: str
    channel_id: str
    type: Literal["ROLE", "MEMBER"]
    target_id: str
    target_name: str
    allow: int = 0
    deny: int = 0
    allow_str: str
    deny_str: str


class Attachment(NewtSpeakModel):
    id: str
    filename: str
    mime: str
    size: int
    download_url: str
    width: int | None = None
    height: int | None = None
    preview: AttachmentPreview | None = None


class ReactionSummary(NewtSpeakModel):
    emoji: str
    count: int
    me: bool | None = None


class CardField(NewtSpeakModel):
    name: str
    value: str
    inline: bool | None = None


class CardButtonVisibility(NewtSpeakModel):
    users: list[str] = Field(default_factory=list)
    roles: list[str] = Field(default_factory=list)


class CardButton(NewtSpeakModel):
    label: str
    url: str | None = None
    custom_id: str | None = None
    style: ButtonStyle | None = None
    size: ButtonSize | None = None
    disabled: bool | None = None
    row: int | None = None
    visible_to: CardButtonVisibility | None = None


class Card(NewtSpeakModel):
    title: str | None = None
    description: str | None = None
    color: str | None = None
    fields: list[CardField] | None = None
    buttons: list[CardButton] | None = None
    footer: str | None = None


type CardPayload = Card | JsonObject


class StickerItem(NewtSpeakModel):
    item_id: str
    pack_id: str
    mark: str
    kind: Literal["emote", "sticker"] = "sticker"
    animated: bool = False
    asset_url: str = ""
    width: int | None = None
    height: int | None = None


class MessagePayload(NewtSpeakModel):
    id: str
    guild_id: str
    channel_id: str
    author_id: str
    content: str
    created_at: datetime
    type: MessageType = "DEFAULT"
    reply_to_id: str | None = None
    edit_count: int = 0
    edited_at: datetime | None = None
    nonce: str | None = None
    mentions: list[str] = Field(default_factory=list)
    mention_roles: list[str] = Field(default_factory=list)
    mention_everyone: bool = False
    card: CardPayload | None = None
    stream_status: str | None = None
    sticker_items: list[StickerItem] = Field(default_factory=list)
    visible_to: list[str] = Field(default_factory=list)
    visible_role_ids: list[str] = Field(default_factory=list)
    visible_user_ids: list[str] = Field(default_factory=list)
    deleted_at: datetime | None = None
    author_username: str | None = None
    author_is_bot: bool = False
    attachments: list[Attachment] = Field(default_factory=list)
    reactions: list[ReactionSummary] = Field(default_factory=list)


class VoiceJoinResult(NewtSpeakModel):
    token: str
    node_id: str
    room_id: str
    advertise_wss_url: str
    caps: list[str] = Field(default_factory=list)
    session_id: str
    expires_at: int
    sfu_endpoint: str | None = None
    ice_servers: list[JsonObject] = Field(default_factory=list)


class GuildBanner(NewtSpeakModel):
    id: str
    guild_id: str
    url: str
    position: int = 0
    created_at: datetime
    updated_at: datetime
