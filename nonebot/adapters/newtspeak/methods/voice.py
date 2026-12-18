from pathlib import Path

from anyio import Path as AsyncPath
from pydantic import TypeAdapter

from nonebot.adapters.newtspeak.api import api_method
from nonebot.adapters.newtspeak.model.voice import (
    ChannelVoicePackConfig,
    CreateVoicePack,
    CurrentVoicePackResponse,
    GuildVoicePackConfig,
    ReportVoiceIceFailed,
    ReportVoiceIceFailure,
    ReportVoiceRtt,
    ScreenQuota,
    ScreenShareReservation,
    SetChannelVoicePackConfig,
    StageApplyResult,
    StageAudienceResult,
    StageChannelConfig,
    StageQueue,
    StageSpeakerResult,
    StageUser,
    StartScreenShare,
    UpdateGuildVoicePackConfig,
    UpdateSelfVoiceState,
    UpdateVoicePack,
    UpdateVoiceStage,
    VoiceIceFailedResult,
    VoiceIceFailureResult,
    VoiceMigrationAcknowledgement,
    VoiceNode,
    VoiceNodeListResponse,
    VoicePack,
    VoicePackDeleteResult,
    VoicePackListResponse,
    VoicePackSelectionResult,
    VoicePackView,
    VoicePublicKey,
    VoiceRttReportResult,
    VoiceStageView,
    VoiceState,
)

from .base import _ApiMethodsBase, _model_body

_VOICE_PACK_ADAPTER = TypeAdapter(VoicePack)
_VOICE_PACK_LIST_ADAPTER = TypeAdapter(VoicePackListResponse)
_VOICE_PACK_DELETE_ADAPTER = TypeAdapter(VoicePackDeleteResult)
_VOICE_PACK_SELECTION_ADAPTER = TypeAdapter(VoicePackSelectionResult)
_CURRENT_VOICE_PACK_ADAPTER = TypeAdapter(CurrentVoicePackResponse)
_GUILD_VOICE_PACK_CONFIG_ADAPTER = TypeAdapter(GuildVoicePackConfig)
_CHANNEL_VOICE_PACK_CONFIG_ADAPTER = TypeAdapter(ChannelVoicePackConfig)
_VOICE_STATE_ADAPTER = TypeAdapter(VoiceState)
_VOICE_NODE_LIST_ADAPTER = TypeAdapter(VoiceNodeListResponse)
_VOICE_PUBLIC_KEY_ADAPTER = TypeAdapter(VoicePublicKey)
_VOICE_RTT_RESULT_ADAPTER = TypeAdapter(VoiceRttReportResult)
_VOICE_ICE_FAILED_ADAPTER = TypeAdapter(VoiceIceFailedResult)
_VOICE_ICE_FAILURE_ADAPTER = TypeAdapter(VoiceIceFailureResult)
_VOICE_MIGRATION_ACK_ADAPTER = TypeAdapter(VoiceMigrationAcknowledgement)
_VOICE_STAGE_VIEW_ADAPTER = TypeAdapter(VoiceStageView)
_STAGE_CONFIG_ADAPTER = TypeAdapter(StageChannelConfig)
_STAGE_QUEUE_ADAPTER = TypeAdapter(StageQueue)
_STAGE_APPLY_ADAPTER = TypeAdapter(StageApplyResult)
_STAGE_SPEAKER_ADAPTER = TypeAdapter(StageSpeakerResult)
_STAGE_AUDIENCE_ADAPTER = TypeAdapter(StageAudienceResult)
_SCREEN_RESERVATION_ADAPTER = TypeAdapter(ScreenShareReservation)
_SCREEN_QUOTA_ADAPTER = TypeAdapter(ScreenQuota)


class _VoiceApiMethods(_ApiMethodsBase):
    @api_method
    async def get_voice_packs(self, guild_id: str) -> list[VoicePackView]:
        response = await self._request_model(
            "GET",
            f"/guilds/{guild_id}/voice-packs",
            _VOICE_PACK_LIST_ADAPTER,
        )
        return response.voice_packs

    @api_method
    async def create_voice_pack(
        self,
        guild_id: str,
        voice_pack: CreateVoicePack,
    ) -> VoicePack:
        return await self._request_model(
            "POST",
            f"/guilds/{guild_id}/voice-packs",
            _VOICE_PACK_ADAPTER,
            body=_model_body(voice_pack),
        )

    @api_method
    async def update_voice_pack(
        self,
        guild_id: str,
        pack_id: str,
        update: UpdateVoicePack,
    ) -> VoicePack:
        return await self._request_model(
            "PATCH",
            f"/guilds/{guild_id}/voice-packs/{pack_id}",
            _VOICE_PACK_ADAPTER,
            body=_model_body(update),
        )

    @api_method
    async def delete_voice_pack(
        self,
        guild_id: str,
        pack_id: str,
    ) -> VoicePackDeleteResult:
        return await self._request_model(
            "DELETE",
            f"/guilds/{guild_id}/voice-packs/{pack_id}",
            _VOICE_PACK_DELETE_ADAPTER,
        )

    @api_method
    async def upload_voice_pack_audio(
        self,
        guild_id: str,
        pack_id: str,
        content: bytes,
        *,
        filename: str = "pack.ogg",
        content_type: str = "application/octet-stream",
        duration_ms: int | None = None,
    ) -> VoicePack:
        fields = None if duration_ms is None else {"duration_ms": str(duration_ms)}
        return await self._upload_model(
            "POST",
            f"/guilds/{guild_id}/voice-packs/{pack_id}/audio",
            content,
            _VOICE_PACK_ADAPTER,
            filename=filename,
            content_type=content_type,
            fields=fields,
        )

    async def upload_voice_pack_audio_path(
        self,
        guild_id: str,
        pack_id: str,
        file_path: str | Path,
        *,
        content_type: str = "application/octet-stream",
        duration_ms: int | None = None,
    ) -> VoicePack:
        local_path = AsyncPath(file_path)
        return await self.upload_voice_pack_audio(
            guild_id,
            pack_id,
            await local_path.read_bytes(),
            filename=local_path.name,
            content_type=content_type,
            duration_ms=duration_ms,
        )

    @api_method
    async def select_voice_pack(
        self,
        guild_id: str,
        pack_id: str,
    ) -> VoicePackSelectionResult:
        return await self._request_model(
            "PUT",
            f"/guilds/{guild_id}/voice-packs/{pack_id}/select",
            _VOICE_PACK_SELECTION_ADAPTER,
            body={},
        )

    @api_method
    async def get_current_voice_pack(
        self,
        guild_id: str,
    ) -> VoicePackView | None:
        response = await self._request_model(
            "GET",
            f"/guilds/{guild_id}/voice-packs/@me",
            _CURRENT_VOICE_PACK_ADAPTER,
        )
        return response.selection

    @api_method
    async def clear_current_voice_pack(
        self,
        guild_id: str,
    ) -> VoicePackSelectionResult:
        return await self._request_model(
            "DELETE",
            f"/guilds/{guild_id}/voice-packs/@me",
            _VOICE_PACK_SELECTION_ADAPTER,
        )

    @api_method
    async def get_guild_voice_pack_config(
        self,
        guild_id: str,
    ) -> GuildVoicePackConfig:
        return await self._request_model(
            "GET",
            f"/guilds/{guild_id}/voice-pack",
            _GUILD_VOICE_PACK_CONFIG_ADAPTER,
        )

    @api_method
    async def update_guild_voice_pack_config(
        self,
        guild_id: str,
        update: UpdateGuildVoicePackConfig,
    ) -> GuildVoicePackConfig:
        return await self._request_model(
            "PATCH",
            f"/guilds/{guild_id}/voice-pack",
            _GUILD_VOICE_PACK_CONFIG_ADAPTER,
            body=_model_body(update),
        )

    @api_method
    async def get_channel_voice_pack_config(
        self,
        guild_id: str,
        channel_id: str,
    ) -> ChannelVoicePackConfig:
        return await self._request_model(
            "GET",
            f"/guilds/{guild_id}/channels/{channel_id}/voice-pack",
            _CHANNEL_VOICE_PACK_CONFIG_ADAPTER,
        )

    @api_method
    async def set_channel_voice_pack_config(
        self,
        guild_id: str,
        channel_id: str,
        config: SetChannelVoicePackConfig,
    ) -> ChannelVoicePackConfig:
        return await self._request_model(
            "PUT",
            f"/guilds/{guild_id}/channels/{channel_id}/voice-pack",
            _CHANNEL_VOICE_PACK_CONFIG_ADAPTER,
            body=_model_body(config),
        )

    @api_method
    async def update_self_voice_state(
        self,
        update: UpdateSelfVoiceState,
    ) -> VoiceState:
        return await self._request_model(
            "PATCH",
            "/voice/state",
            _VOICE_STATE_ADAPTER,
            body=_model_body(update),
        )

    @api_method
    async def get_voice_nodes(self, guild_id: str) -> list[VoiceNode]:
        response = await self._request_model(
            "GET",
            f"/guilds/{guild_id}/voice/nodes",
            _VOICE_NODE_LIST_ADAPTER,
        )
        return response.nodes

    @api_method
    async def get_voice_public_key(self) -> VoicePublicKey:
        return await self._request_model(
            "GET",
            "/voice/public-key",
            _VOICE_PUBLIC_KEY_ADAPTER,
        )

    @api_method
    async def report_voice_rtt(
        self,
        report: ReportVoiceRtt,
    ) -> VoiceRttReportResult:
        return await self._request_model(
            "POST",
            "/voice/rtt",
            _VOICE_RTT_RESULT_ADAPTER,
            body=_model_body(report),
        )

    @api_method
    async def report_voice_ice_failed(
        self,
        report: ReportVoiceIceFailed,
    ) -> VoiceIceFailedResult:
        return await self._request_model(
            "POST",
            "/voice/ice-failed",
            _VOICE_ICE_FAILED_ADAPTER,
            body=_model_body(report),
        )

    @api_method
    async def report_voice_ice_failure(
        self,
        report: ReportVoiceIceFailure,
    ) -> VoiceIceFailureResult:
        return await self._request_model(
            "POST",
            "/voice/ice-failure",
            _VOICE_ICE_FAILURE_ADAPTER,
            body=_model_body(report),
        )

    @api_method
    async def acknowledge_voice_migration(
        self,
        migration_id: str,
    ) -> VoiceMigrationAcknowledgement:
        return await self._request_model(
            "POST",
            f"/voice/migrations/{migration_id}/ack",
            _VOICE_MIGRATION_ACK_ADAPTER,
        )

    @api_method
    async def get_voice_stage(self, channel_id: str) -> VoiceStageView:
        return await self._request_model(
            "GET",
            f"/channels/{channel_id}/voice-stage",
            _VOICE_STAGE_VIEW_ADAPTER,
        )

    @api_method
    async def update_voice_stage(
        self,
        channel_id: str,
        update: UpdateVoiceStage,
    ) -> StageChannelConfig:
        return await self._request_model(
            "PATCH",
            f"/channels/{channel_id}/voice-stage",
            _STAGE_CONFIG_ADAPTER,
            body=_model_body(update),
        )

    @api_method
    async def get_stage_queue(self, channel_id: str) -> StageQueue:
        return await self._request_model(
            "GET",
            f"/channels/{channel_id}/stage/queue",
            _STAGE_QUEUE_ADAPTER,
        )

    @api_method
    async def remove_stage_queue_user(
        self,
        channel_id: str,
        user_id: str,
    ) -> None:
        await self._request_empty(
            "DELETE",
            f"/channels/{channel_id}/stage/queue/{user_id}",
        )

    @api_method
    async def apply_to_stage(self, channel_id: str) -> StageApplyResult:
        return await self._request_model(
            "POST",
            f"/channels/{channel_id}/stage/apply",
            _STAGE_APPLY_ADAPTER,
            body={},
        )

    @api_method
    async def cancel_stage_application(self, channel_id: str) -> None:
        await self._request_empty(
            "DELETE",
            f"/channels/{channel_id}/stage/apply",
        )

    @api_method
    async def bring_stage_user_up(
        self,
        channel_id: str,
        user: StageUser,
    ) -> StageSpeakerResult:
        return await self._request_model(
            "POST",
            f"/channels/{channel_id}/stage/bring-up",
            _STAGE_SPEAKER_ADAPTER,
            body=_model_body(user),
        )

    @api_method
    async def bring_stage_user_down(
        self,
        channel_id: str,
        user: StageUser,
    ) -> StageAudienceResult:
        return await self._request_model(
            "POST",
            f"/channels/{channel_id}/stage/bring-down",
            _STAGE_AUDIENCE_ADAPTER,
            body=_model_body(user),
        )

    @api_method
    async def leave_stage(self, channel_id: str) -> StageAudienceResult:
        return await self._request_model(
            "POST",
            f"/channels/{channel_id}/stage/self-leave",
            _STAGE_AUDIENCE_ADAPTER,
            body={},
        )

    @api_method
    async def start_screen_share(
        self,
        channel_id: str,
        request: StartScreenShare | None = None,
    ) -> ScreenShareReservation:
        body = {} if request is None else _model_body(request)
        return await self._request_model(
            "POST",
            f"/channels/{channel_id}/voice/screen/start",
            _SCREEN_RESERVATION_ADAPTER,
            body=body,
        )

    @api_method
    async def stop_screen_share(self, channel_id: str) -> None:
        await self._request_empty(
            "POST",
            f"/channels/{channel_id}/voice/screen/stop",
            body={},
        )

    @api_method
    async def stop_user_screen_share(
        self,
        channel_id: str,
        user: StageUser,
    ) -> None:
        await self._request_empty(
            "POST",
            f"/channels/{channel_id}/voice/screen/stop-user",
            body=_model_body(user),
        )

    @api_method
    async def get_screen_quota(self, guild_id: str) -> ScreenQuota:
        return await self._request_model(
            "GET",
            f"/guilds/{guild_id}/screen-quota",
            _SCREEN_QUOTA_ADAPTER,
        )
