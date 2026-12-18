from datetime import datetime
from typing import Literal

from pydantic import Field

from .base import JsonValue, NewtSpeakModel, NewtSpeakRequest
from .voice import VoiceState

type RestrictionScope = Literal[
    "TEXT_CHANNEL",
    "VOICE_CHANNEL",
    "GUILD_ALL_TEXT",
    "GUILD_ALL_VOICE",
]
type RestrictionKind = Literal["SANCTION", "CHANNEL_BAN"]


class RestrictionDenyRequest(NewtSpeakRequest):
    view_text: bool = False
    send_text: bool = False
    listen_voice: bool = False
    speak_voice: bool = False


class CreateRestriction(NewtSpeakRequest):
    target_user_id: str
    scope: RestrictionScope
    deny: RestrictionDenyRequest
    kind: RestrictionKind
    channel_id: str | None = None
    reason: str = ""
    expires_at: datetime | None = None


class UpdateRestriction(NewtSpeakRequest):
    reason: str | None = None
    expires_at: datetime | None = None


class RestrictionDeny(NewtSpeakModel):
    view_text: bool = False
    send_text: bool = False
    listen_voice: bool = False
    speak_voice: bool = False


class Restriction(NewtSpeakModel):
    id: str
    guild_id: str
    target_user_id: str
    scope: RestrictionScope
    deny: RestrictionDeny
    kind: RestrictionKind
    expires_at: datetime | None
    created_at: datetime
    active: bool
    channel_id: str | None = None
    reason: str | None = None
    created_by: str | None = None
    lifted_at: datetime | None = None
    lifted_by: str | None = None


class AuditEntry(NewtSpeakModel):
    id: str
    actor_id: str | None
    actor_type: str
    guild_id: str | None
    action: str
    target_type: str
    target_id: str
    detail: JsonValue
    created_at: datetime
    reversible: bool
    undo_status: str
    actor_username: str | None = None
    guild_name: str | None = None
    action_label: str | None = None
    target_summary: str | None = None
    undo_hint: str | None = None
    undo_of_id: str | None = None
    undone_by_id: str | None = None
    undone_at: datetime | None = None
    before_state: JsonValue | None = None
    after_state: JsonValue | None = None


class AuditLogPage(NewtSpeakModel):
    items: list[AuditEntry] = Field(default_factory=list)
    next_cursor: str | None = None
    has_more: bool


class CreateGuildBan(NewtSpeakRequest):
    reason: str = ""


class GuildBan(NewtSpeakModel):
    id: str
    guild_id: str
    user_id: str
    reason: str = ""
    created_by: str
    created_at: datetime


class CreateInvite(NewtSpeakRequest):
    ttl_seconds: int | None = None
    max_uses: int | None = None


class InviteRecord(NewtSpeakModel):
    id: str
    guild_id: str
    code: str
    created_by: str
    expires_at: datetime | None
    max_uses: int
    uses: int
    created_at: datetime


class GuildInvite(InviteRecord):
    share_url: str
    deep_link: str


class DisconnectVoiceUser(NewtSpeakRequest):
    user_id: str


class MoveVoiceUser(NewtSpeakRequest):
    user_id: str
    channel_id: str


class UpdateServerVoiceState(NewtSpeakRequest):
    server_mute: bool | None = None
    server_deaf: bool | None = None


class VoiceDisconnectResult(NewtSpeakModel):
    disconnected: bool


class VoiceMoveResult(NewtSpeakModel):
    moved: bool
    reason: str | None = None
    to_channel_id: str | None = None


class MessageEdit(NewtSpeakModel):
    id: str
    message_id: str
    version: int
    content: str
    editor_id: str
    edited_at: datetime


class MessageEditHistory(NewtSpeakModel):
    edits: list[MessageEdit] = Field(default_factory=list)
    edit_count: int


class AcknowledgeChannel(NewtSpeakRequest):
    message_id: str | int


class ReadStateRecord(NewtSpeakModel):
    user_id: str
    channel_id: str
    guild_id: str
    last_read_message_id: str
    mention_count: int
    updated_at: datetime


class ReadStateView(ReadStateRecord):
    last_message_id: str


class ReadStateList(NewtSpeakModel):
    read_states: list[ReadStateView] = Field(default_factory=list)


__all__ = (
    "AcknowledgeChannel",
    "AuditEntry",
    "AuditLogPage",
    "CreateGuildBan",
    "CreateInvite",
    "CreateRestriction",
    "DisconnectVoiceUser",
    "GuildBan",
    "GuildInvite",
    "InviteRecord",
    "MessageEdit",
    "MessageEditHistory",
    "MoveVoiceUser",
    "ReadStateList",
    "ReadStateRecord",
    "ReadStateView",
    "Restriction",
    "RestrictionDeny",
    "RestrictionDenyRequest",
    "RestrictionKind",
    "RestrictionScope",
    "UpdateRestriction",
    "UpdateServerVoiceState",
    "VoiceDisconnectResult",
    "VoiceMoveResult",
    "VoiceState",
)
