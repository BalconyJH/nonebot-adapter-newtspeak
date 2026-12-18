from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from anyio import Path as AsyncPath
from pydantic import TypeAdapter

from nonebot.adapters.newtspeak.api import api_method
from nonebot.adapters.newtspeak.model.common import Guild, Member
from nonebot.adapters.newtspeak.model.resource import (
    ChannelPosition,
    ChannelUnlockResult,
    ChannelUnlockStatus,
    GuildAssetUpload,
    GuildBannerAdd,
    GuildBannerCollection,
    GuildBannerList,
    InviteInfo,
    InvitePreview,
    ReorderGuildBanners,
    RolePosition,
    UnlockChannel,
    UpdateOwnNameStyle,
)

from .base import _ApiMethodsBase, _model_body

if TYPE_CHECKING:
    from nonebot.adapters.newtspeak.model.base import JsonValue

_CHANNEL_UNLOCK_RESULT_ADAPTER = TypeAdapter(ChannelUnlockResult)
_CHANNEL_UNLOCK_STATUS_ADAPTER = TypeAdapter(ChannelUnlockStatus)
_GUILD_ADAPTER = TypeAdapter(Guild)
_GUILD_ASSET_UPLOAD_ADAPTER = TypeAdapter(GuildAssetUpload)
_GUILD_BANNER_LIST_ADAPTER = TypeAdapter(GuildBannerList)
_GUILD_BANNER_ADD_ADAPTER = TypeAdapter(GuildBannerAdd)
_GUILD_BANNER_COLLECTION_ADAPTER = TypeAdapter(GuildBannerCollection)
_INVITE_INFO_ADAPTER = TypeAdapter(InviteInfo)
_INVITE_PREVIEW_ADAPTER = TypeAdapter(InvitePreview)
_MEMBER_ADAPTER = TypeAdapter(Member)

__all__: tuple[str, ...] = ()


class _ResourceApiMethods(_ApiMethodsBase):
    @api_method
    async def reorder_channels(
        self,
        guild_id: str,
        entries: Iterable[ChannelPosition],
    ) -> None:
        body: list[JsonValue] = [_model_body(entry) for entry in entries]
        await self._request_empty(
            "PATCH",
            f"/guilds/{guild_id}/channels",
            body=body,
        )

    @api_method
    async def unlock_channel(
        self,
        channel_id: str,
        password: str,
    ) -> ChannelUnlockResult:
        return await self._request_model(
            "POST",
            f"/channels/{channel_id}/unlock",
            _CHANNEL_UNLOCK_RESULT_ADAPTER,
            body=_model_body(UnlockChannel(password=password)),
        )

    @api_method
    async def get_channel_unlock_status(
        self,
        channel_id: str,
    ) -> ChannelUnlockStatus:
        return await self._request_model(
            "GET",
            f"/channels/{channel_id}/unlock-status",
            _CHANNEL_UNLOCK_STATUS_ADAPTER,
        )

    @api_method
    async def reorder_roles(
        self,
        guild_id: str,
        entries: Iterable[RolePosition],
    ) -> None:
        body: list[JsonValue] = [_model_body(entry) for entry in entries]
        await self._request_empty(
            "PATCH",
            f"/guilds/{guild_id}/roles",
            body=body,
        )

    @api_method
    async def upload_guild_icon(
        self,
        guild_id: str,
        content: bytes,
        *,
        filename: str = "icon.png",
        content_type: str = "application/octet-stream",
    ) -> GuildAssetUpload:
        return await self._upload_model(
            "POST",
            f"/guilds/{guild_id}/icon",
            content,
            _GUILD_ASSET_UPLOAD_ADAPTER,
            filename=filename,
            content_type=content_type,
        )

    async def upload_guild_icon_path(
        self,
        guild_id: str,
        file_path: str | Path,
        *,
        content_type: str = "application/octet-stream",
    ) -> GuildAssetUpload:
        local_path = AsyncPath(file_path)
        return await self.upload_guild_icon(
            guild_id,
            await local_path.read_bytes(),
            filename=local_path.name,
            content_type=content_type,
        )

    @api_method
    async def delete_guild_icon(self, guild_id: str) -> Guild:
        return await self._request_model(
            "DELETE",
            f"/guilds/{guild_id}/icon",
            _GUILD_ADAPTER,
        )

    @api_method
    async def upload_guild_banner(
        self,
        guild_id: str,
        content: bytes,
        *,
        filename: str = "banner.png",
        content_type: str = "application/octet-stream",
    ) -> GuildAssetUpload:
        return await self._upload_model(
            "POST",
            f"/guilds/{guild_id}/banner",
            content,
            _GUILD_ASSET_UPLOAD_ADAPTER,
            filename=filename,
            content_type=content_type,
        )

    async def upload_guild_banner_path(
        self,
        guild_id: str,
        file_path: str | Path,
        *,
        content_type: str = "application/octet-stream",
    ) -> GuildAssetUpload:
        local_path = AsyncPath(file_path)
        return await self.upload_guild_banner(
            guild_id,
            await local_path.read_bytes(),
            filename=local_path.name,
            content_type=content_type,
        )

    @api_method
    async def delete_guild_banner(self, guild_id: str) -> Guild:
        return await self._request_model(
            "DELETE",
            f"/guilds/{guild_id}/banner",
            _GUILD_ADAPTER,
        )

    @api_method
    async def get_guild_banners(self, guild_id: str) -> GuildBannerList:
        return await self._request_model(
            "GET",
            f"/guilds/{guild_id}/banners",
            _GUILD_BANNER_LIST_ADAPTER,
        )

    @api_method
    async def add_guild_banner(
        self,
        guild_id: str,
        content: bytes,
        *,
        filename: str = "banner.png",
        content_type: str = "application/octet-stream",
    ) -> GuildBannerAdd:
        return await self._upload_model(
            "POST",
            f"/guilds/{guild_id}/banners",
            content,
            _GUILD_BANNER_ADD_ADAPTER,
            filename=filename,
            content_type=content_type,
        )

    async def add_guild_banner_path(
        self,
        guild_id: str,
        file_path: str | Path,
        *,
        content_type: str = "application/octet-stream",
    ) -> GuildBannerAdd:
        local_path = AsyncPath(file_path)
        return await self.add_guild_banner(
            guild_id,
            await local_path.read_bytes(),
            filename=local_path.name,
            content_type=content_type,
        )

    @api_method
    async def reorder_guild_banners(
        self,
        guild_id: str,
        update: ReorderGuildBanners,
    ) -> GuildBannerCollection:
        return await self._request_model(
            "PATCH",
            f"/guilds/{guild_id}/banners",
            _GUILD_BANNER_COLLECTION_ADAPTER,
            body=_model_body(update),
        )

    @api_method
    async def remove_guild_banner(
        self,
        guild_id: str,
        banner_id: str,
    ) -> GuildBannerCollection:
        return await self._request_model(
            "DELETE",
            f"/guilds/{guild_id}/banners/{banner_id}",
            _GUILD_BANNER_COLLECTION_ADAPTER,
        )

    @api_method
    async def update_own_name_style(
        self,
        guild_id: str,
        update: UpdateOwnNameStyle,
    ) -> Member:
        return await self._request_model(
            "PATCH",
            f"/guilds/{guild_id}/members/@me/name-style",
            _MEMBER_ADAPTER,
            body=_model_body(update),
        )

    @api_method
    async def get_invite(self, code: str) -> InviteInfo:
        return await self._request_model(
            "GET",
            f"/invites/{code}",
            _INVITE_INFO_ADAPTER,
        )

    @api_method
    async def preview_invite(self, code: str) -> InvitePreview:
        return await self._request_model(
            "GET",
            f"/invites/{code}/preview",
            _INVITE_PREVIEW_ADAPTER,
        )

    @api_method
    async def delete_guild_invite(self, guild_id: str, code: str) -> None:
        await self._request_empty(
            "DELETE",
            f"/guilds/{guild_id}/invites/{code}",
        )
