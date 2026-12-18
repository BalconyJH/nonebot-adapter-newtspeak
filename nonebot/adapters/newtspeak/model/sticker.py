from datetime import datetime
from typing import Literal

from pydantic import Field

from .base import NewtSpeakModel, NewtSpeakRequest

type StickerKind = Literal["emote", "sticker"]
type StickerPackScope = Literal["account", "guild"]
type StickerPackStatus = Literal[
    "active",
    "soft_deleted",
    "soft_deleted_expired",
    "globally_banned",
    "purged",
]
type StickerItemStatus = Literal["active", "purged"]
type StickerLibraryStatus = Literal["active", "hidden"]


class CreateStickerPack(NewtSpeakRequest):
    name: str = Field(min_length=1, max_length=100)
    kind: StickerKind
    scope: StickerPackScope
    description: str = ""
    guild_id: str | None = None
    allow_browse_full: bool | None = None


class UpdateStickerPack(NewtSpeakRequest):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = None
    allow_browse_full: bool | None = None
    cover_item_id: str | None = None
    clear_cover: bool = False
    clear_custom_cover: bool = False


class UpdateStickerItem(NewtSpeakRequest):
    name: str | None = Field(default=None, min_length=1)
    sort_order: int | None = None


class CopyStickerItem(NewtSpeakRequest):
    source_item_id: str
    name: str = ""


class BanGuildStickerPack(NewtSpeakRequest):
    reason: str = ""


class StickerItemView(NewtSpeakModel):
    id: str
    pack_id: str
    kind: StickerKind
    name: str
    content_hash: str
    mark: str
    asset_id: str
    asset_url: str
    width: int
    height: int
    animated: bool
    sort_order: int
    status: StickerItemStatus
    created_at: datetime
    updated_at: datetime
    source_item_id: str | None = None
    source_pack_id: str | None = None


class StickerPack(NewtSpeakModel):
    id: str
    owner_user_id: str
    scope: StickerPackScope
    kind: StickerKind
    name: str
    cover_custom: bool
    allow_browse_full: bool
    status: StickerPackStatus
    created_at: datetime
    updated_at: datetime
    guild_id: str | None = None
    description: str = ""
    cover_item_id: str | None = None
    cover_asset_id: str | None = None
    cover_url: str = ""
    soft_deleted_at: datetime | None = None
    restore_deadline: datetime | None = None
    item_count: int = 0
    items: list[StickerItemView] = Field(default_factory=list)


class StickerPackList(NewtSpeakModel):
    packs: list[StickerPack] = Field(default_factory=list)


class StickerLibraryEntry(NewtSpeakModel):
    pack_id: str
    status: StickerLibraryStatus
    installed_at: datetime
    sort_order: int = 0
    pack: StickerPack | None = None


class StickerLibrary(NewtSpeakModel):
    library: list[StickerLibraryEntry] = Field(default_factory=list)


class AvailableStickers(NewtSpeakModel):
    packs: list[StickerPack] = Field(default_factory=list)
    items: list[StickerItemView] = Field(default_factory=list)


class StickerPackPreview(NewtSpeakModel):
    pack: StickerPack
    can_install: bool
    can_copy: bool
    is_owner: bool
    already_installed: bool


class GuildStickerPackBan(NewtSpeakModel):
    guild_id: str
    pack_id: str
    banned_by: str
    created_at: datetime
    reason: str = ""


class GuildStickerPackBanList(NewtSpeakModel):
    bans: list[GuildStickerPackBan] = Field(default_factory=list)


__all__ = (
    "AvailableStickers",
    "BanGuildStickerPack",
    "CopyStickerItem",
    "CreateStickerPack",
    "GuildStickerPackBan",
    "GuildStickerPackBanList",
    "StickerItemStatus",
    "StickerItemView",
    "StickerKind",
    "StickerLibrary",
    "StickerLibraryEntry",
    "StickerLibraryStatus",
    "StickerPack",
    "StickerPackList",
    "StickerPackPreview",
    "StickerPackScope",
    "StickerPackStatus",
    "UpdateStickerItem",
    "UpdateStickerPack",
)
