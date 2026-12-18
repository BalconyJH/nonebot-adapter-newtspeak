from datetime import datetime
from typing import Literal

from pydantic import Field

from .base import NewtSpeakModel, NewtSpeakRequest
from .common import Guild, GuildBanner

__all__ = (
    "ChannelPosition",
    "ChannelUnlockResult",
    "ChannelUnlockStatus",
    "GuildAssetUpload",
    "GuildBannerAdd",
    "GuildBannerCollection",
    "GuildBannerList",
    "InviteGuildPreview",
    "InviteInfo",
    "InviteNotice",
    "InvitePreview",
    "ReorderGuildBanners",
    "RolePosition",
    "UnlockChannel",
    "UpdateGuild",
    "UpdateOwnNameStyle",
)


class ChannelPosition(NewtSpeakRequest):
    id: str
    position: int = Field(ge=0)
    parent_id: str | None = None


class RolePosition(NewtSpeakRequest):
    id: str
    position: int = Field(ge=1)


class UnlockChannel(NewtSpeakRequest):
    password: str = Field(min_length=1, max_length=64)


class ReorderGuildBanners(NewtSpeakRequest):
    banner_ids: list[str] = Field(min_length=1)


class UpdateGuild(NewtSpeakRequest):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=1024)
    restriction_badge_visible: bool | None = None
    restriction_reason_required: bool | None = None
    default_channel_id: str | None = None


class UpdateOwnNameStyle(NewtSpeakRequest):
    role_id: str | None


class ChannelUnlockResult(NewtSpeakModel):
    channel_id: str
    unlocked: bool
    already: bool | None = None


class ChannelUnlockStatus(NewtSpeakModel):
    channel_id: str
    locked: bool
    unlocked: bool


class GuildAssetUpload(NewtSpeakModel):
    url: str
    guild: Guild


class GuildBannerList(NewtSpeakModel):
    guild_id: str
    banners: list[GuildBanner] = Field(default_factory=list)
    limit: int


class GuildBannerAdd(NewtSpeakModel):
    banner: GuildBanner
    banners: list[GuildBanner] = Field(default_factory=list)


class GuildBannerCollection(NewtSpeakModel):
    banners: list[GuildBanner] = Field(default_factory=list)


class InviteGuildPreview(NewtSpeakModel):
    id: str
    name: str
    icon: str | None = None
    member_count: int


class InviteInfo(NewtSpeakModel):
    code: str
    expires_at: datetime | None = None
    max_uses: int
    uses: int
    guild: InviteGuildPreview


class InviteNotice(NewtSpeakModel):
    kind: Literal["ANNOUNCEMENT", "NOTICE", "AGREEMENT"]
    title: str
    body: str


class InvitePreview(NewtSpeakModel):
    code: str
    expires_at: datetime | None = None
    guild: InviteGuildPreview
    description: str
    notices: list[InviteNotice] = Field(default_factory=list)
    already_member: bool
    banned: bool
