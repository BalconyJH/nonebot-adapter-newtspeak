from datetime import datetime
from typing import Literal

from pydantic import Field

from .base import NewtSpeakModel, NewtSpeakRequest
from .gateway import VoiceState

type VoicePackKind = Literal["STANDARD", "RARE"]
type VoicePackScope = Literal["SAME_CHANNEL", "GUILD_ONLINE"]
type VoicePackTrigger = Literal["FIRST_GUILD_JOIN", "CHANNEL_JOIN"]
type StageMode = Literal["FREE_DISCUSSION", "STAGE"]
type StageQueueSource = Literal["USER_APPLY", "CAPACITY_QUEUE", "ADMIN"]
type ScreenQuality = Literal["480p", "720p", "1080p"]

__all__ = (
    "ChannelVoicePackConfig",
    "CreateVoicePack",
    "CurrentVoicePackResponse",
    "GuildVoicePackConfig",
    "ReportVoiceIceFailed",
    "ReportVoiceIceFailure",
    "ReportVoiceRtt",
    "ScreenQuality",
    "ScreenQuota",
    "ScreenShareReservation",
    "SetChannelVoicePackConfig",
    "StageApplyResult",
    "StageAudienceResult",
    "StageChannelConfig",
    "StageMode",
    "StageQueue",
    "StageQueueDetail",
    "StageQueueEntry",
    "StageQueueSource",
    "StageSpeakerResult",
    "StageUser",
    "StartScreenShare",
    "UpdateGuildVoicePackConfig",
    "UpdateSelfVoiceState",
    "UpdateVoicePack",
    "UpdateVoiceStage",
    "VoiceIceFailedResult",
    "VoiceIceFailureResult",
    "VoiceLeaveResult",
    "VoiceMigrationAcknowledgement",
    "VoiceNode",
    "VoiceNodeListResponse",
    "VoicePack",
    "VoicePackDeleteResult",
    "VoicePackKind",
    "VoicePackListResponse",
    "VoicePackScope",
    "VoicePackSelectionResult",
    "VoicePackTrigger",
    "VoicePackView",
    "VoicePublicKey",
    "VoicePublicKeyEntry",
    "VoiceRttReportResult",
    "VoiceRttSample",
    "VoiceStageView",
    "VoiceStateListResponse",
    "VoiceStateView",
    "VoiceTokenRefresh",
)


class CreateVoicePack(NewtSpeakRequest):
    name: str
    kind: VoicePackKind = "STANDARD"
    allowed_role_ids: list[str] = Field(default_factory=list)
    enabled: bool | None = None
    duration_ms: int = 0


class UpdateVoicePack(NewtSpeakRequest):
    name: str | None = None
    kind: VoicePackKind | None = None
    allowed_role_ids: list[str] | None = None
    enabled: bool | None = None
    duration_ms: int | None = None


class UpdateGuildVoicePackConfig(NewtSpeakRequest):
    enabled: bool | None = None
    audio_url: str | None = None
    scope: VoicePackScope | None = None
    trigger: VoicePackTrigger | None = None


class SetChannelVoicePackConfig(NewtSpeakRequest):
    allowed: bool


class UpdateSelfVoiceState(NewtSpeakRequest):
    guild_id: str
    self_mute: bool | None = None
    self_deaf: bool | None = None


class VoiceRttSample(NewtSpeakRequest):
    node_id: str
    rtt_ms: float
    measured_at: datetime | None = None


class ReportVoiceRtt(NewtSpeakRequest):
    samples: list[VoiceRttSample]


class ReportVoiceIceFailed(NewtSpeakRequest):
    guild_id: str


class ReportVoiceIceFailure(NewtSpeakRequest):
    node_id: str
    session_id: str | None = None
    detail: str = ""


class UpdateVoiceStage(NewtSpeakRequest):
    mode: StageMode | None = None
    max_speakers: int | None = None
    request_to_speak_enabled: bool | None = None
    allow_co_mod_change_mode: bool | None = None
    co_moderator_ids: list[str] | None = None
    max_concurrent_screens: int | None = None


class StageUser(NewtSpeakRequest):
    user_id: str


class StartScreenShare(NewtSpeakRequest):
    quality: ScreenQuality | None = None


class VoicePack(NewtSpeakModel):
    id: str
    guild_id: str
    name: str
    audio_url: str
    duration_ms: int
    size_bytes: int
    kind: VoicePackKind
    allowed_role_ids: list[str] = Field(default_factory=list)
    enabled: bool
    created_by: str
    created_at: datetime
    updated_at: datetime


class VoicePackView(VoicePack):
    available: bool
    selected: bool


class VoicePackListResponse(NewtSpeakModel):
    voice_packs: list[VoicePackView] = Field(default_factory=list)


class VoicePackDeleteResult(NewtSpeakModel):
    deleted: bool


class VoicePackSelectionResult(NewtSpeakModel):
    selected: bool
    pack_id: str | None = None


class CurrentVoicePackResponse(NewtSpeakModel):
    selection: VoicePackView | None = None


class GuildVoicePackConfig(NewtSpeakModel):
    guild_id: str
    enabled: bool
    audio_url: str
    scope: VoicePackScope
    trigger: VoicePackTrigger
    created_at: datetime
    updated_at: datetime


class ChannelVoicePackConfig(NewtSpeakModel):
    channel_id: str
    guild_id: str
    allowed: bool
    created_at: datetime
    updated_at: datetime


class VoiceStateView(VoiceState):
    username: str
    display_name: str
    avatar_url: str
    nickname: str


class VoiceStateListResponse(NewtSpeakModel):
    voice_states: list[VoiceStateView] = Field(default_factory=list)


class VoiceLeaveResult(NewtSpeakModel):
    left: bool


class VoiceTokenRefresh(NewtSpeakModel):
    token: str
    caps: list[str] = Field(default_factory=list)
    expires_at: int
    node_id: str


class VoiceNode(NewtSpeakModel):
    node_id: str
    rtt_probe_url: str
    region: str


class VoiceNodeListResponse(NewtSpeakModel):
    nodes: list[VoiceNode] = Field(default_factory=list)


class VoicePublicKeyEntry(NewtSpeakModel):
    kid: str
    public_key_base64: str
    public_key_pem: str


class VoicePublicKey(NewtSpeakModel):
    algorithm: Literal["EdDSA"]
    keys: list[VoicePublicKeyEntry] = Field(default_factory=list)
    token_ttl_seconds: int


class VoiceRttReportResult(NewtSpeakModel):
    stored: int
    ttl_seconds: int


class VoiceIceFailedResult(NewtSpeakModel):
    reported: bool
    reason: Literal["THROTTLED"] | None = None


class VoiceIceFailureResult(NewtSpeakModel):
    recorded: bool
    reason: Literal["NOT_ON_NODE", "STALE_SESSION", "DUPLICATE"] | None = None
    reporters: int | None = None
    node_down_declared: bool | None = None


class VoiceMigrationAcknowledgement(NewtSpeakModel):
    acknowledged: bool


class VoiceStageView(NewtSpeakModel):
    channel_id: str
    mode: StageMode
    max_speakers: int
    request_to_speak_enabled: bool
    allow_co_mod_change_mode: bool
    co_moderator_ids: list[str] = Field(default_factory=list)
    max_concurrent_screens: int


class StageChannelConfig(NewtSpeakModel):
    channel_id: str
    guild_id: str
    mode: StageMode
    max_speakers: int
    request_to_speak_enabled: bool
    allow_co_mod_change_mode: bool
    created_at: datetime
    updated_at: datetime


class StageQueueEntry(NewtSpeakModel):
    position: int
    user_id: str
    name: str


class StageQueueDetail(NewtSpeakModel):
    position: int
    user_id: str
    source: StageQueueSource
    requested_at: datetime


class StageQueue(NewtSpeakModel):
    channel_id: str
    queue: list[StageQueueEntry] = Field(default_factory=list)
    queue_extended: list[StageQueueDetail] | None = None


class StageApplyResult(NewtSpeakModel):
    status: Literal["QUEUED"]
    idempotent: bool


class StageSpeakerResult(NewtSpeakModel):
    status: Literal["SPEAKER"]
    idempotent: bool | None = None


class StageAudienceResult(NewtSpeakModel):
    status: Literal["AUDIENCE"]


class ScreenShareReservation(NewtSpeakModel):
    slot_id: str
    state: Literal["RESERVED"]
    quality: ScreenQuality
    reservation_expires_at: datetime


class ScreenQuota(NewtSpeakModel):
    base_limit: int
    dynamic_enabled: bool
    dynamic_cap: int
    effective_limit: int
    used: int
