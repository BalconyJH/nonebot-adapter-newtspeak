from pathlib import Path

from anyio import Path as AsyncPath
from pydantic import TypeAdapter

from nonebot.adapters.newtspeak.api import api_method
from nonebot.adapters.newtspeak.model.sticker import (
    AvailableStickers,
    BanGuildStickerPack,
    CopyStickerItem,
    CreateStickerPack,
    GuildStickerPackBan,
    GuildStickerPackBanList,
    StickerItemView,
    StickerKind,
    StickerLibrary,
    StickerLibraryEntry,
    StickerPack,
    StickerPackList,
    StickerPackPreview,
    UpdateStickerItem,
    UpdateStickerPack,
)

from .base import _ApiMethodsBase, _model_body

_AVAILABLE_STICKERS_ADAPTER = TypeAdapter(AvailableStickers)
_GUILD_STICKER_PACK_BAN_ADAPTER = TypeAdapter(GuildStickerPackBan)
_GUILD_STICKER_PACK_BAN_LIST_ADAPTER = TypeAdapter(GuildStickerPackBanList)
_STICKER_ITEM_ADAPTER = TypeAdapter(StickerItemView)
_STICKER_LIBRARY_ADAPTER = TypeAdapter(StickerLibrary)
_STICKER_LIBRARY_ENTRY_ADAPTER = TypeAdapter(StickerLibraryEntry)
_STICKER_PACK_ADAPTER = TypeAdapter(StickerPack)
_STICKER_PACK_LIST_ADAPTER = TypeAdapter(StickerPackList)
_STICKER_PACK_PREVIEW_ADAPTER = TypeAdapter(StickerPackPreview)


class _StickerApiMethods(_ApiMethodsBase):
    @api_method
    async def get_own_sticker_packs(self) -> StickerPackList:
        return await self._request_model(
            "GET",
            "/users/@me/sticker-packs",
            _STICKER_PACK_LIST_ADAPTER,
        )

    @api_method
    async def create_sticker_pack(self, request: CreateStickerPack) -> StickerPack:
        return await self._request_model(
            "POST",
            "/users/@me/sticker-packs",
            _STICKER_PACK_ADAPTER,
            body=_model_body(request),
        )

    @api_method
    async def update_sticker_pack(
        self,
        pack_id: str,
        update: UpdateStickerPack,
    ) -> StickerPack:
        return await self._request_model(
            "PATCH",
            f"/users/@me/sticker-packs/{pack_id}",
            _STICKER_PACK_ADAPTER,
            body=_model_body(update),
        )

    @api_method
    async def delete_sticker_pack(self, pack_id: str) -> StickerPack:
        return await self._request_model(
            "DELETE",
            f"/users/@me/sticker-packs/{pack_id}",
            _STICKER_PACK_ADAPTER,
        )

    @api_method
    async def restore_sticker_pack(self, pack_id: str) -> StickerPack:
        return await self._request_model(
            "POST",
            f"/users/@me/sticker-packs/{pack_id}/restore",
            _STICKER_PACK_ADAPTER,
        )

    @api_method
    async def upload_sticker_pack_cover(
        self,
        pack_id: str,
        content: bytes,
        *,
        filename: str = "cover.bin",
        content_type: str = "application/octet-stream",
    ) -> StickerPack:
        return await self._upload_model(
            "PUT",
            f"/users/@me/sticker-packs/{pack_id}/cover",
            content,
            _STICKER_PACK_ADAPTER,
            filename=filename,
            content_type=content_type,
        )

    async def upload_sticker_pack_cover_path(
        self,
        pack_id: str,
        file_path: str | Path,
        *,
        content_type: str = "application/octet-stream",
    ) -> StickerPack:
        local_path = AsyncPath(file_path)
        return await self.upload_sticker_pack_cover(
            pack_id,
            await local_path.read_bytes(),
            filename=local_path.name,
            content_type=content_type,
        )

    @api_method
    async def delete_sticker_pack_cover(self, pack_id: str) -> StickerPack:
        return await self._request_model(
            "DELETE",
            f"/users/@me/sticker-packs/{pack_id}/cover",
            _STICKER_PACK_ADAPTER,
        )

    @api_method
    async def upload_sticker_item(
        self,
        pack_id: str,
        content: bytes,
        *,
        name: str | None = None,
        sort_order: int | None = None,
        filename: str = "sticker.bin",
        content_type: str = "application/octet-stream",
    ) -> StickerItemView:
        fields: dict[str, str] = {}
        if name is not None:
            fields["name"] = name
        if sort_order is not None:
            fields["sort_order"] = str(sort_order)
        return await self._upload_model(
            "POST",
            f"/users/@me/sticker-packs/{pack_id}/items",
            content,
            _STICKER_ITEM_ADAPTER,
            filename=filename,
            content_type=content_type,
            fields=fields or None,
        )

    async def upload_sticker_item_path(
        self,
        pack_id: str,
        file_path: str | Path,
        *,
        name: str | None = None,
        sort_order: int | None = None,
        content_type: str = "application/octet-stream",
    ) -> StickerItemView:
        local_path = AsyncPath(file_path)
        return await self.upload_sticker_item(
            pack_id,
            await local_path.read_bytes(),
            name=name,
            sort_order=sort_order,
            filename=local_path.name,
            content_type=content_type,
        )

    @api_method
    async def update_sticker_item(
        self,
        pack_id: str,
        item_id: str,
        update: UpdateStickerItem,
    ) -> StickerItemView:
        return await self._request_model(
            "PATCH",
            f"/users/@me/sticker-packs/{pack_id}/items/{item_id}",
            _STICKER_ITEM_ADAPTER,
            body=_model_body(update),
        )

    @api_method
    async def delete_sticker_item(self, pack_id: str, item_id: str) -> None:
        await self._request_empty(
            "DELETE",
            f"/users/@me/sticker-packs/{pack_id}/items/{item_id}",
        )

    @api_method
    async def copy_sticker_item(
        self,
        pack_id: str,
        request: CopyStickerItem,
    ) -> StickerItemView:
        return await self._request_model(
            "POST",
            f"/users/@me/sticker-packs/{pack_id}/items/copy",
            _STICKER_ITEM_ADAPTER,
            body=_model_body(request),
        )

    @api_method
    async def get_sticker_library(
        self,
        *,
        include_hidden: bool = False,
    ) -> StickerLibrary:
        query = {"include_hidden": "true"} if include_hidden else None
        return await self._request_model(
            "GET",
            "/users/@me/sticker-library",
            _STICKER_LIBRARY_ADAPTER,
            query=query,
        )

    @api_method
    async def install_sticker_pack(
        self,
        pack_id: str,
        *,
        guild_id: str | None = None,
    ) -> StickerLibraryEntry:
        query = {"guild_id": guild_id} if guild_id is not None else None
        return await self._request_model(
            "PUT",
            f"/users/@me/sticker-library/{pack_id}",
            _STICKER_LIBRARY_ENTRY_ADAPTER,
            query=query,
        )

    @api_method
    async def uninstall_sticker_pack(self, pack_id: str) -> None:
        await self._request_empty(
            "DELETE",
            f"/users/@me/sticker-library/{pack_id}",
        )

    @api_method
    async def get_available_stickers(
        self,
        *,
        guild_id: str | None = None,
        kind: StickerKind | None = None,
    ) -> AvailableStickers:
        query: dict[str, str] = {}
        if guild_id is not None:
            query["guild_id"] = guild_id
        if kind is not None:
            query["kind"] = kind
        return await self._request_model(
            "GET",
            "/users/@me/sticker-available",
            _AVAILABLE_STICKERS_ADAPTER,
            query=query or None,
        )

    @api_method
    async def get_sticker_pack(
        self,
        pack_id: str,
        *,
        guild_id: str | None = None,
        item_id: str | None = None,
    ) -> StickerPackPreview:
        query: dict[str, str] = {}
        if guild_id is not None:
            query["guild_id"] = guild_id
        if item_id is not None:
            query["item_id"] = item_id
        return await self._request_model(
            "GET",
            f"/sticker-packs/{pack_id}",
            _STICKER_PACK_PREVIEW_ADAPTER,
            query=query or None,
        )

    @api_method
    async def get_sticker_item(self, item_id: str) -> StickerItemView:
        return await self._request_model(
            "GET",
            f"/sticker-items/{item_id}",
            _STICKER_ITEM_ADAPTER,
        )

    @api_method
    async def get_guild_sticker_pack_bans(
        self,
        guild_id: str,
    ) -> GuildStickerPackBanList:
        return await self._request_model(
            "GET",
            f"/guilds/{guild_id}/sticker-pack-bans",
            _GUILD_STICKER_PACK_BAN_LIST_ADAPTER,
        )

    @api_method
    async def ban_guild_sticker_pack(
        self,
        guild_id: str,
        pack_id: str,
        *,
        reason: str = "",
    ) -> GuildStickerPackBan:
        return await self._request_model(
            "PUT",
            f"/guilds/{guild_id}/sticker-pack-bans/{pack_id}",
            _GUILD_STICKER_PACK_BAN_ADAPTER,
            body=_model_body(BanGuildStickerPack(reason=reason)),
        )

    @api_method
    async def unban_guild_sticker_pack(self, guild_id: str, pack_id: str) -> None:
        await self._request_empty(
            "DELETE",
            f"/guilds/{guild_id}/sticker-pack-bans/{pack_id}",
        )


__all__: tuple[str, ...] = ()
