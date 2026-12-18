from datetime import UTC, datetime

from pydantic import TypeAdapter
import pytest

import nonebot
from nonebot.adapters.newtspeak.adapter import Adapter
from nonebot.adapters.newtspeak.bot import Bot, MessageStream
from nonebot.adapters.newtspeak.config import ClientConfig
from nonebot.adapters.newtspeak.model.api import AttachmentUpload
from nonebot.adapters.newtspeak.model.base import JsonValue, Query
from nonebot.adapters.newtspeak.model.common import (
    Card,
    MessagePayload,
    VoiceJoinResult,
)
from nonebot.adapters.newtspeak.model.message import (
    AttachmentContentUpload,
    MessageStreamAppendResult,
    UploadLimit,
)
from nonebot.adapters.newtspeak.model.voice import (
    VoiceLeaveResult,
    VoiceStateView,
    VoiceTokenRefresh,
)


async def test_attachment_stream_and_voice_api_contracts(
    client_config: ClientConfig,
    message_payload: MessagePayload,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter = Adapter(nonebot.get_driver())
    bot = Bot(adapter, "bot-1", client_config)
    timestamp = datetime(2026, 8, 29, tzinfo=UTC).isoformat()
    responses: dict[tuple[str, str], JsonValue] = {
        ("POST", "/channels/channel-1/attachments/presign"): {
            "attachment_id": "attachment-1",
            "upload_url": "https://objects.example/upload",
            "expires_at": timestamp,
            "preview": "",
        },
        ("GET", "/guilds/guild-1/upload-limit"): {
            "guild_id": "guild-1",
            "effective_bytes": 16_777_216,
        },
        ("POST", "/channels/channel-1/messages/stream"): message_payload.model_dump(mode="json"),
        ("POST", "/channels/channel-1/messages/message-1/stream"): {
            "seq": 2,
            "content_length": 11,
        },
        ("POST", "/channels/channel-1/messages/message-1/stream/end"): {
            **message_payload.model_dump(mode="json"),
            "content": "complete",
        },
        ("POST", "/voice/join"): {
            "token": "voice-token",
            "node_id": "node-1",
            "room_id": "channel-1",
            "advertise_wss_url": "wss://voice.example/ws",
            "caps": ["audio"],
            "session_id": "session-1",
            "expires_at": 1_788_000_000,
        },
        ("POST", "/voice/leave"): {"left": True},
        ("POST", "/voice/refresh-token"): {
            "token": "refreshed-token",
            "caps": ["audio", "screen"],
            "expires_at": 1_788_000_300,
            "node_id": "node-1",
        },
        ("GET", "/guilds/guild-1/channels/channel-1/voice-states"): {
            "voice_states": [
                {
                    "id": "state-1",
                    "guild_id": "guild-1",
                    "user_id": "user-1",
                    "channel_id": "channel-1",
                    "node_id": "node-1",
                    "room_id": "channel-1",
                    "voice_session_id": "session-1",
                    "connected": True,
                    "joined_at": timestamp,
                    "created_at": timestamp,
                    "updated_at": timestamp,
                    "username": "akashina",
                    "display_name": "Akashina",
                    "avatar_url": "https://cdn.example/avatar.png",
                    "nickname": "Aka",
                }
            ]
        },
    }
    request_calls: list[tuple[str, str, Query | None, JsonValue]] = []
    upload_calls: list[tuple[str, bytes, str]] = []

    async def request_api(
        client: ClientConfig,
        method: str,
        path: str,
        *,
        query: Query | None = None,
        body: JsonValue = None,
        response_type: TypeAdapter[object],
    ) -> object:
        assert client is client_config
        request_calls.append((method, path, query, body))
        return response_type.validate_python(responses[(method, path)])

    async def upload_content(
        client: ClientConfig,
        upload_url: str,
        content: bytes,
        *,
        content_type: str = "application/octet-stream",
        response_type: TypeAdapter[object],
    ) -> object:
        assert client is client_config
        upload_calls.append((upload_url, content, content_type))
        return response_type.validate_python(
            {
                "attachment_id": "attachment-1",
                "size": len(content),
                "uploaded": True,
            }
        )

    monkeypatch.setattr(adapter, "request_api", request_api)
    monkeypatch.setattr(adapter, "upload_content", upload_content)

    presigned = await bot.presign_attachment(
        "channel-1",
        filename="report.bin",
        size=7,
    )
    uploaded = await bot.upload_attachment_content(
        presigned.upload_url,
        b"payload",
        content_type="application/octet-stream",
    )
    upload_limit = await bot.get_upload_limit("guild-1")
    stream = await bot.start_message_stream(
        "channel-1",
        content="hello",
        reply_to_id="message-0",
        nonce="nonce-1",
    )
    appended = await stream.append(" world")
    ended = await stream.end(content="complete", card=Card(title="Done"))
    joined = await bot.join_voice(
        "guild-1",
        "channel-1",
        self_mute=True,
    )
    left = await bot.leave_voice("guild-1")
    refreshed = await bot.refresh_voice_token("guild-1")
    voice_states = await bot.get_voice_states("guild-1", "channel-1")

    assert isinstance(presigned, AttachmentUpload)
    assert isinstance(uploaded, AttachmentContentUpload)
    assert isinstance(upload_limit, UploadLimit)
    assert isinstance(stream, MessageStream)
    assert isinstance(appended, MessageStreamAppendResult)
    assert isinstance(ended, MessagePayload)
    assert isinstance(joined, VoiceJoinResult)
    assert isinstance(left, VoiceLeaveResult)
    assert isinstance(refreshed, VoiceTokenRefresh)
    assert isinstance(voice_states[0], VoiceStateView)
    assert stream.ended
    assert upload_calls == [
        ("https://objects.example/upload", b"payload", "application/octet-stream")
    ]
    assert request_calls == [
        (
            "POST",
            "/channels/channel-1/attachments/presign",
            None,
            {
                "filename": "report.bin",
                "size": 7,
                "mime": "application/octet-stream",
            },
        ),
        ("GET", "/guilds/guild-1/upload-limit", None, None),
        (
            "POST",
            "/channels/channel-1/messages/stream",
            None,
            {
                "content": "hello",
                "nonce": "nonce-1",
                "reply_to_id": "message-0",
            },
        ),
        (
            "POST",
            "/channels/channel-1/messages/message-1/stream",
            None,
            {"delta": " world"},
        ),
        (
            "POST",
            "/channels/channel-1/messages/message-1/stream/end",
            None,
            {"content": "complete", "card": {"title": "Done"}},
        ),
        (
            "POST",
            "/voice/join",
            None,
            {
                "guild_id": "guild-1",
                "channel_id": "channel-1",
                "self_mute": True,
                "self_deaf": False,
            },
        ),
        ("POST", "/voice/leave", None, {"guild_id": "guild-1"}),
        ("POST", "/voice/refresh-token", None, {"guild_id": "guild-1"}),
        (
            "GET",
            "/guilds/guild-1/channels/channel-1/voice-states",
            None,
            None,
        ),
    ]
