from datetime import datetime

from pydantic import TypeAdapter

from nonebot.adapters.newtspeak.api import api_method
from nonebot.adapters.newtspeak.model.moderation import (
    AcknowledgeChannel,
    AuditLogPage,
    CreateRestriction,
    DisconnectVoiceUser,
    MessageEditHistory,
    MoveVoiceUser,
    ReadStateList,
    ReadStateRecord,
    ReadStateView,
    Restriction,
    RestrictionScope,
    UpdateRestriction,
    UpdateServerVoiceState,
    VoiceDisconnectResult,
    VoiceMoveResult,
    VoiceState,
)

from .base import _ApiMethodsBase, _model_body

_RESTRICTION_ADAPTER = TypeAdapter(Restriction)
_RESTRICTION_LIST_ADAPTER = TypeAdapter(list[Restriction])
_AUDIT_LOG_PAGE_ADAPTER = TypeAdapter(AuditLogPage)
_VOICE_DISCONNECT_ADAPTER = TypeAdapter(VoiceDisconnectResult)
_VOICE_MOVE_ADAPTER = TypeAdapter(VoiceMoveResult)
_VOICE_STATE_ADAPTER = TypeAdapter(VoiceState)
_MESSAGE_EDIT_HISTORY_ADAPTER = TypeAdapter(MessageEditHistory)
_READ_STATE_ADAPTER = TypeAdapter(ReadStateRecord)
_READ_STATE_LIST_ADAPTER = TypeAdapter(ReadStateList)


class _ModerationApiMethods(_ApiMethodsBase):
    @api_method
    async def create_restriction(
        self,
        guild_id: str,
        restriction: CreateRestriction,
    ) -> Restriction:
        return await self._request_model(
            "POST",
            f"/guilds/{guild_id}/restrictions",
            _RESTRICTION_ADAPTER,
            body=_model_body(restriction),
        )

    @api_method
    async def get_restrictions(
        self,
        guild_id: str,
        *,
        user_id: str | None = None,
        channel_id: str | None = None,
        scope: RestrictionScope | None = None,
        active: bool | None = None,
    ) -> list[Restriction]:
        query: dict[str, str] = {}
        if user_id is not None:
            query["user_id"] = user_id
        if channel_id is not None:
            query["channel_id"] = channel_id
        if scope is not None:
            query["scope"] = scope
        if active is not None:
            query["active"] = "true" if active else "false"
        return await self._request_model(
            "GET",
            f"/guilds/{guild_id}/restrictions",
            _RESTRICTION_LIST_ADAPTER,
            query=query,
        )

    @api_method
    async def get_restriction(
        self,
        guild_id: str,
        restriction_id: str,
    ) -> Restriction:
        return await self._request_model(
            "GET",
            f"/guilds/{guild_id}/restrictions/{restriction_id}",
            _RESTRICTION_ADAPTER,
        )

    @api_method
    async def get_my_restrictions(self, guild_id: str) -> list[Restriction]:
        return await self._request_model(
            "GET",
            f"/guilds/{guild_id}/restrictions/@me",
            _RESTRICTION_LIST_ADAPTER,
        )

    @api_method
    async def update_restriction(
        self,
        guild_id: str,
        restriction_id: str,
        update: UpdateRestriction,
    ) -> Restriction:
        return await self._request_model(
            "PATCH",
            f"/guilds/{guild_id}/restrictions/{restriction_id}",
            _RESTRICTION_ADAPTER,
            body=_model_body(update),
        )

    @api_method
    async def lift_restriction(
        self,
        guild_id: str,
        restriction_id: str,
    ) -> None:
        await self._request_empty(
            "DELETE",
            f"/guilds/{guild_id}/restrictions/{restriction_id}",
        )

    @api_method
    async def get_audit_logs(
        self,
        guild_id: str,
        *,
        actor_id: str | None = None,
        action: str | None = None,
        target_type: str | None = None,
        undo_status: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int | None = None,
        before: str | None = None,
        include_state: bool = False,
    ) -> AuditLogPage:
        query: dict[str, str | int] = {}
        if actor_id is not None:
            query["actor_id"] = actor_id
        if action is not None:
            query["action"] = action
        if target_type is not None:
            query["target_type"] = target_type
        if undo_status is not None:
            query["undo_status"] = undo_status
        if since is not None:
            query["since"] = since.isoformat()
        if until is not None:
            query["until"] = until.isoformat()
        if limit is not None:
            query["limit"] = limit
        if before is not None:
            query["before"] = before
        if include_state:
            query["include_state"] = 1
        return await self._request_model(
            "GET",
            f"/guilds/{guild_id}/audit-logs",
            _AUDIT_LOG_PAGE_ADAPTER,
            query=query,
        )

    @api_method
    async def voice_disconnect(
        self,
        guild_id: str,
        user_id: str,
    ) -> VoiceDisconnectResult:
        return await self._request_model(
            "POST",
            f"/guilds/{guild_id}/voice/disconnect",
            _VOICE_DISCONNECT_ADAPTER,
            body=_model_body(DisconnectVoiceUser(user_id=user_id)),
        )

    @api_method
    async def voice_move(
        self,
        guild_id: str,
        user_id: str,
        channel_id: str,
    ) -> VoiceMoveResult:
        return await self._request_model(
            "POST",
            f"/guilds/{guild_id}/voice/move",
            _VOICE_MOVE_ADAPTER,
            body=_model_body(MoveVoiceUser(user_id=user_id, channel_id=channel_id)),
        )

    @api_method
    async def update_voice_state(
        self,
        guild_id: str,
        user_id: str,
        update: UpdateServerVoiceState,
    ) -> VoiceState:
        return await self._request_model(
            "PATCH",
            f"/guilds/{guild_id}/voice/states/{user_id}",
            _VOICE_STATE_ADAPTER,
            body=_model_body(update),
        )

    @api_method
    async def list_edits(
        self,
        channel_id: str,
        message_id: str,
    ) -> MessageEditHistory:
        return await self._request_model(
            "GET",
            f"/channels/{channel_id}/messages/{message_id}/edits",
            _MESSAGE_EDIT_HISTORY_ADAPTER,
        )

    @api_method
    async def ack_message(
        self,
        channel_id: str,
        message_id: str,
    ) -> ReadStateRecord:
        return await self._request_model(
            "POST",
            f"/channels/{channel_id}/messages/{message_id}/ack",
            _READ_STATE_ADAPTER,
        )

    @api_method
    async def ack_channel(self, channel_id: str, message_id: str | int) -> None:
        await self._request_empty(
            "POST",
            f"/channels/{channel_id}/ack",
            body=_model_body(AcknowledgeChannel(message_id=message_id)),
        )

    @api_method
    async def ack_guild(self, guild_id: str) -> None:
        await self._request_empty("POST", f"/guilds/{guild_id}/ack")

    @api_method
    async def get_read_states(self, guild_id: str | None = None) -> list[ReadStateView]:
        query = None if guild_id is None else {"guild_id": guild_id}
        response = await self._request_model(
            "GET",
            "/users/@me/read-states",
            _READ_STATE_LIST_ADAPTER,
            query=query,
        )
        return response.read_states


__all__: tuple[str, ...] = ()
