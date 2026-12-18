from datetime import datetime
from enum import IntEnum, StrEnum
from typing import Literal

from pydantic import Field

from .base import JsonObject, JsonValue, NewtSpeakModel, NewtSpeakRequest
from .common import (
    Channel,
    Guild,
    GuildBanner,
    Member,
    MessagePayload,
    Role,
    User,
)


class GatewayOpcode(StrEnum):
    HELLO = "HELLO"
    IDENTIFY = "IDENTIFY"
    RESUME = "RESUME"
    READY = "READY"
    RESUMED = "RESUMED"
    HEARTBEAT = "HEARTBEAT"
    HEARTBEAT_ACK = "HEARTBEAT_ACK"
    DISPATCH = "DISPATCH"
    INVALID_SESSION = "INVALID_SESSION"
    PRESENCE = "PRESENCE"
    PRESENCE_UPDATE = "PRESENCE_UPDATE"


class GatewayCloseCode(IntEnum):
    HEARTBEAT_DEAD = 4000
    IDENTIFY_TIMEOUT = 4001
    AUTHENTICATION_FAILED = 4003
    SESSION_REPLACED = 4006
    SLOW_CONSUMER = 4008
    INVALID_SESSION = 4009
    SESSION_REVOKED = 4010


class GatewayFrame(NewtSpeakModel):
    op: GatewayOpcode
    t: str | None = None
    s: int | None = None
    d: JsonValue | None = None


class HelloPayload(NewtSpeakModel):
    heartbeat_interval_ms: int


class PresenceActivityTimestamps(NewtSpeakModel):
    start: int | None = None
    end: int | None = None


class PresenceActivityAssets(NewtSpeakModel):
    large_image: str | None = None
    large_text: str | None = None
    small_image: str | None = None
    small_text: str | None = None


class PresenceActivity(NewtSpeakModel):
    type: str
    name: str
    source: str
    details: str | None = None
    state: str | None = None
    application_id: str | None = None
    url: str | None = None
    assets: PresenceActivityAssets | None = None
    timestamps: PresenceActivityTimestamps | None = None


class PresenceActivityTimestampsRequest(NewtSpeakRequest):
    start: int | None = None
    end: int | None = None


class PresenceActivityAssetsRequest(NewtSpeakRequest):
    large_image: str | None = None
    large_text: str | None = None
    small_image: str | None = None
    small_text: str | None = None


class PresenceActivityRequest(NewtSpeakRequest):
    type: str
    name: str
    source: str
    details: str | None = None
    state: str | None = None
    application_id: str | None = None
    url: str | None = None
    assets: PresenceActivityAssetsRequest | None = None
    timestamps: PresenceActivityTimestampsRequest | None = None


type PresenceStatus = Literal["online", "idle", "dnd", "invisible", "offline"]


class IdentifyPayload(NewtSpeakRequest):
    token: str
    status: PresenceStatus | None = None
    custom_text: str | None = None
    custom_emoji: str | None = None
    custom_expires_at: datetime | None = None
    activities: list[PresenceActivityRequest] | None = None


class ResumePayload(NewtSpeakRequest):
    token: str
    session_id: str
    last_seq: int


class PresenceUpdateRequest(NewtSpeakRequest):
    status: PresenceStatus
    custom_text: str = ""
    custom_emoji: str = ""
    custom_expires_at: datetime | None = None
    activities: list[PresenceActivityRequest] | None = None


class VoiceConfig(NewtSpeakModel):
    mode: str
    max_speakers: int
    request_to_speak_enabled: bool


class ChannelSnapshot(Channel):
    voice_config: VoiceConfig | None = None
    last_message_id: str = "0"


class VoiceState(NewtSpeakModel):
    id: str
    guild_id: str
    user_id: str
    channel_id: str | None = None
    node_id: str | None = None
    room_id: str | None = None
    voice_session_id: str | None = None
    self_mute: bool = False
    self_deaf: bool = False
    server_mute: bool = False
    server_deaf: bool = False
    connected: bool = False
    joined_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class Presence(NewtSpeakModel):
    user_id: str
    status: PresenceStatus
    custom_text: str | None = None
    custom_emoji: str | None = None
    custom_expires_at: datetime | None = None
    activities: list[PresenceActivity] = Field(default_factory=list)


class ReadState(NewtSpeakModel):
    channel_id: str
    last_read_message_id: str
    mention_count: int
    last_message_id: str
    unread_count: int


class GuildSnapshot(NewtSpeakModel):
    guild: Guild
    channels: list[ChannelSnapshot] = Field(default_factory=list)
    roles: list[Role] = Field(default_factory=list)
    banners: list[GuildBanner] = Field(default_factory=list)
    member: Member
    voice_states: list[VoiceState] = Field(default_factory=list)
    presences: list[Presence] = Field(default_factory=list)


class ReadyPayload(NewtSpeakModel):
    session_id: str
    user: User
    guild_ids: list[str] = Field(default_factory=list)
    guilds: list[GuildSnapshot] = Field(default_factory=list)
    presences: list[Presence] = Field(default_factory=list)
    read_states: list[ReadState] = Field(default_factory=list)
    relationships: JsonValue | None = None
    privacy: JsonValue | None = None
    private_channels: JsonValue | None = None
    notification_unread_count: int = 0


class MessageDeletePayload(NewtSpeakModel):
    id: str
    channel_id: str
    guild_id: str


class ReactionPayload(NewtSpeakModel):
    message_id: str
    channel_id: str
    guild_id: str
    user_id: str
    emoji: str


class TypingPayload(NewtSpeakModel):
    channel_id: str
    guild_id: str
    user_id: str
    timestamp: datetime


class MessageStreamDeltaPayload(NewtSpeakModel):
    id: str
    channel_id: str
    guild_id: str
    delta: str
    seq: int


class InteractionMember(NewtSpeakModel):
    user_id: str
    username: str
    roles: list[str] = Field(default_factory=list)


class InteractionPayload(NewtSpeakModel):
    id: str
    token: str
    guild_id: str
    channel_id: str
    message_id: str
    custom_id: str
    member: InteractionMember
    expires_at: datetime
    event_at: datetime | None = None


class GuildCreatePayload(GuildSnapshot):
    event_at: datetime


class GuildUpdatePayload(NewtSpeakModel):
    guild: Guild
    banners: list[GuildBanner] | None = None
    event_at: datetime


class GuildDeletePayload(NewtSpeakModel):
    guild_id: str
    event_at: datetime


class ChannelPayload(ChannelSnapshot):
    event_at: datetime


class ChannelCreatePayload(ChannelPayload):
    pass


class ChannelUpdatePayload(ChannelPayload):
    pass


class ChannelDeletePayload(NewtSpeakModel):
    guild_id: str
    channel_id: str
    event_at: datetime


class GuildMemberAddPayload(NewtSpeakModel):
    guild_id: str
    member: Member
    user: User
    event_at: datetime


class GuildMemberUpdatePayload(NewtSpeakModel):
    guild_id: str
    member: Member
    role_ids: list[str] = Field(default_factory=list)
    event_at: datetime


class GuildMemberRemovePayload(NewtSpeakModel):
    guild_id: str
    member_id: str
    user_id: str
    reason: str
    event_at: datetime


class GuildRolePayload(NewtSpeakModel):
    guild_id: str
    role: Role
    event_at: datetime


class GuildRoleCreatePayload(GuildRolePayload):
    pass


class GuildRoleUpdatePayload(GuildRolePayload):
    pass


class GuildRoleDeletePayload(NewtSpeakModel):
    guild_id: str
    role_id: str
    event_at: datetime


class PermissionsUpdatePayload(NewtSpeakModel):
    guild_id: str
    channel_id: str
    event_at: datetime


class GuildBanPayload(NewtSpeakModel):
    guild_id: str
    user_id: str
    reason: str | None = None
    event_at: datetime


class PresenceUpdatePayload(Presence):
    event_at: datetime


class VoiceStateUpdatePayload(VoiceState):
    username: str | None = None
    display_name: str | None = None
    avatar_url: str | None = None
    nickname: str | None = None
    reason: str | None = None


class StageVoiceStateUpdatePayload(NewtSpeakModel):
    guild_id: str
    channel_id: str
    user_id: str
    stage_role: str
    capacity_muted: bool
    self_stream: bool


type VoiceStatePayload = VoiceStateUpdatePayload | StageVoiceStateUpdatePayload


class VoiceCapsUpdatePayload(NewtSpeakModel):
    guild_id: str
    channel_id: str
    user_id: str
    caps: list[str] = Field(default_factory=list)


class VoiceChannelStatusPayload(NewtSpeakModel):
    guild_id: str
    channel_id: str
    user_count: int
    mode: str
    event_at: datetime


class VoiceMovePayload(NewtSpeakModel):
    guild_id: str
    from_channel_id: str
    to_channel_id: str
    moved_by: str


class RawDispatchPayload(NewtSpeakModel):
    data: JsonObject = Field(default_factory=dict)


type DispatchPayload = MessagePayload | JsonObject
