from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

from nonebug import App
from pydantic import TypeAdapter
import pytest

import nonebot
from nonebot.adapters.newtspeak.adapter import Adapter
from nonebot.adapters.newtspeak.api import get_api_handler
from nonebot.adapters.newtspeak.bot import Bot
from nonebot.adapters.newtspeak.config import ClientConfig
from nonebot.adapters.newtspeak.exception import ApiNotAvailable
from nonebot.adapters.newtspeak.model.base import JsonValue, Query
from nonebot.adapters.newtspeak.model.voice import (
    CreateVoicePack,
    ReportVoiceIceFailed,
    ReportVoiceIceFailure,
    ReportVoiceRtt,
    SetChannelVoicePackConfig,
    StageUser,
    UpdateGuildVoicePackConfig,
    UpdateSelfVoiceState,
    UpdateVoicePack,
    UpdateVoiceStage,
    VoicePack,
    VoiceRttSample,
)


async def _exercise_voice_pack_api_contracts(bot: Bot) -> None:
    assert (await bot.get_voice_packs("guild-1"))[0].id == "pack-1"
    assert isinstance(
        await bot.create_voice_pack("guild-1", CreateVoicePack(name="Arrival")),
        VoicePack,
    )
    await bot.update_voice_pack(
        "guild-1",
        "pack-1",
        UpdateVoicePack(enabled=False),
    )
    assert (await bot.delete_voice_pack("guild-1", "pack-1")).deleted
    assert (await bot.select_voice_pack("guild-1", "pack-1")).selected
    assert await bot.get_current_voice_pack("guild-1") is None
    assert not (await bot.clear_current_voice_pack("guild-1")).selected
    assert (await bot.get_guild_voice_pack_config("guild-1")).enabled
    await bot.update_guild_voice_pack_config(
        "guild-1",
        UpdateGuildVoicePackConfig(enabled=True),
    )
    assert not (await bot.get_channel_voice_pack_config("guild-1", "channel-1")).allowed
    await bot.set_channel_voice_pack_config(
        "guild-1",
        "channel-1",
        SetChannelVoicePackConfig(allowed=False),
    )
    assert (
        await bot.update_self_voice_state(UpdateSelfVoiceState(guild_id="guild-1", self_mute=True))
    ).self_mute


async def _exercise_voice_diagnostics_api_contracts(bot: Bot) -> None:
    assert (await bot.get_voice_nodes("guild-1"))[0].region == "ap-east"
    assert (await bot.get_voice_public_key()).algorithm == "EdDSA"
    assert (
        await bot.report_voice_rtt(
            ReportVoiceRtt(samples=[VoiceRttSample(node_id="node-1", rtt_ms=12.5)])
        )
    ).stored == 1
    assert (await bot.report_voice_ice_failed(ReportVoiceIceFailed(guild_id="guild-1"))).reported
    assert (await bot.report_voice_ice_failure(ReportVoiceIceFailure(node_id="node-1"))).recorded
    assert (await bot.acknowledge_voice_migration("migration-1")).acknowledged


async def _exercise_stage_api_contracts(bot: Bot) -> None:
    assert (await bot.get_voice_stage("channel-1")).mode == "STAGE"
    await bot.update_voice_stage(
        "channel-1",
        UpdateVoiceStage(mode="STAGE", max_speakers=10),
    )
    assert (await bot.get_stage_queue("channel-1")).queue[0].position == 1
    await bot.remove_stage_queue_user("channel-1", "user-2")
    assert (await bot.apply_to_stage("channel-1")).status == "QUEUED"
    await bot.cancel_stage_application("channel-1")
    assert (
        await bot.bring_stage_user_up("channel-1", StageUser(user_id="user-2"))
    ).status == "SPEAKER"
    assert (
        await bot.bring_stage_user_down(
            "channel-1",
            StageUser(user_id="user-2"),
        )
    ).status == "AUDIENCE"
    assert (await bot.leave_stage("channel-1")).status == "AUDIENCE"
    assert (await bot.start_screen_share("channel-1")).quality == "720p"
    await bot.stop_screen_share("channel-1")
    await bot.stop_user_screen_share(
        "channel-1",
        StageUser(user_id="user-2"),
    )
    assert (await bot.get_screen_quota("guild-1")).used == 1


def _assert_extended_voice_request_bodies(
    captured: list[tuple[str, str, Query | None, JsonValue]],
) -> None:
    request_bodies = {(method, path): body for method, path, _, body in captured}
    assert request_bodies[("POST", "/channels/channel-1/stage/bring-up")] == {"user_id": "user-2"}
    assert request_bodies[("POST", "/channels/channel-1/stage/bring-down")] == {"user_id": "user-2"}
    assert request_bodies[("PATCH", "/voice/state")] == {
        "guild_id": "guild-1",
        "self_mute": True,
    }
    assert request_bodies[("POST", "/voice/rtt")] == {
        "samples": [{"node_id": "node-1", "rtt_ms": 12.5}]
    }
    assert request_bodies[("POST", "/voice/ice-failed")] == {"guild_id": "guild-1"}
    assert request_bodies[("POST", "/voice/ice-failure")] == {"node_id": "node-1"}
    assert request_bodies[("POST", "/voice/migrations/migration-1/ack")] is None
    assert request_bodies[("PATCH", "/channels/channel-1/voice-stage")] == {
        "mode": "STAGE",
        "max_speakers": 10,
    }
    assert request_bodies[("POST", "/channels/channel-1/stage/apply")] == {}
    assert request_bodies[("POST", "/channels/channel-1/voice/screen/start")] == {}
    assert request_bodies[("POST", "/channels/channel-1/voice/screen/stop")] == {}
    assert request_bodies[("POST", "/channels/channel-1/voice/screen/stop-user")] == {
        "user_id": "user-2"
    }


async def test_extended_voice_and_stage_api_contracts(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter = Adapter(nonebot.get_driver())
    bot = Bot(adapter, "bot-1", client_config)
    timestamp = datetime(2026, 8, 29, tzinfo=UTC).isoformat()
    voice_pack: dict[str, JsonValue] = {
        "id": "pack-1",
        "guild_id": "guild-1",
        "name": "Arrival",
        "audio_url": "/audio.ogg",
        "duration_ms": 900,
        "size_bytes": 1024,
        "kind": "STANDARD",
        "allowed_role_ids": [],
        "enabled": True,
        "created_by": "user-1",
        "created_at": timestamp,
        "updated_at": timestamp,
    }
    voice_state: dict[str, JsonValue] = {
        "id": "state-1",
        "guild_id": "guild-1",
        "user_id": "bot-1",
        "channel_id": "channel-1",
        "node_id": "node-1",
        "room_id": "channel-1",
        "voice_session_id": "session-1",
        "self_mute": True,
        "self_deaf": False,
        "server_mute": False,
        "server_deaf": False,
        "connected": True,
        "joined_at": timestamp,
        "created_at": timestamp,
        "updated_at": timestamp,
    }
    guild_config: dict[str, JsonValue] = {
        "guild_id": "guild-1",
        "enabled": True,
        "audio_url": "/default.ogg",
        "scope": "SAME_CHANNEL",
        "trigger": "CHANNEL_JOIN",
        "created_at": timestamp,
        "updated_at": timestamp,
    }
    channel_config: dict[str, JsonValue] = {
        "channel_id": "channel-1",
        "guild_id": "guild-1",
        "allowed": False,
        "created_at": timestamp,
        "updated_at": timestamp,
    }
    stage_config: dict[str, JsonValue] = {
        "channel_id": "channel-1",
        "guild_id": "guild-1",
        "mode": "STAGE",
        "max_speakers": 10,
        "request_to_speak_enabled": True,
        "allow_co_mod_change_mode": True,
        "created_at": timestamp,
        "updated_at": timestamp,
    }
    responses: dict[tuple[str, str], JsonValue] = {
        ("GET", "/guilds/guild-1/voice-packs"): {
            "voice_packs": [{**voice_pack, "available": True, "selected": False}]
        },
        ("POST", "/guilds/guild-1/voice-packs"): voice_pack,
        ("PATCH", "/guilds/guild-1/voice-packs/pack-1"): voice_pack,
        ("DELETE", "/guilds/guild-1/voice-packs/pack-1"): {"deleted": True},
        ("PUT", "/guilds/guild-1/voice-packs/pack-1/select"): {
            "selected": True,
            "pack_id": "pack-1",
        },
        ("GET", "/guilds/guild-1/voice-packs/@me"): {"selection": None},
        ("DELETE", "/guilds/guild-1/voice-packs/@me"): {"selected": False},
        ("GET", "/guilds/guild-1/voice-pack"): guild_config,
        ("PATCH", "/guilds/guild-1/voice-pack"): guild_config,
        ("GET", "/guilds/guild-1/channels/channel-1/voice-pack"): channel_config,
        ("PUT", "/guilds/guild-1/channels/channel-1/voice-pack"): channel_config,
        ("PATCH", "/voice/state"): voice_state,
        ("GET", "/guilds/guild-1/voice/nodes"): {
            "nodes": [
                {
                    "node_id": "node-1",
                    "rtt_probe_url": "https://voice.example/rtt",
                    "region": "ap-east",
                }
            ]
        },
        ("GET", "/voice/public-key"): {
            "algorithm": "EdDSA",
            "keys": [
                {
                    "kid": "key-1",
                    "public_key_base64": "Zm9v",
                    "public_key_pem": "PUBLIC KEY",
                }
            ],
            "token_ttl_seconds": 300,
        },
        ("POST", "/voice/rtt"): {"stored": 1, "ttl_seconds": 60},
        ("POST", "/voice/ice-failed"): {"reported": True},
        ("POST", "/voice/ice-failure"): {
            "recorded": True,
            "reporters": 2,
            "node_down_declared": False,
        },
        ("POST", "/voice/migrations/migration-1/ack"): {"acknowledged": True},
        ("GET", "/channels/channel-1/voice-stage"): {
            "channel_id": "channel-1",
            "mode": "STAGE",
            "max_speakers": 10,
            "request_to_speak_enabled": True,
            "allow_co_mod_change_mode": True,
            "co_moderator_ids": ["user-2"],
            "max_concurrent_screens": 2,
        },
        ("PATCH", "/channels/channel-1/voice-stage"): stage_config,
        ("GET", "/channels/channel-1/stage/queue"): {
            "channel_id": "channel-1",
            "queue": [{"position": 1, "user_id": "user-2", "name": "Speaker"}],
        },
        ("DELETE", "/channels/channel-1/stage/queue/user-2"): None,
        ("POST", "/channels/channel-1/stage/apply"): {
            "status": "QUEUED",
            "idempotent": False,
        },
        ("DELETE", "/channels/channel-1/stage/apply"): None,
        ("POST", "/channels/channel-1/stage/bring-up"): {"status": "SPEAKER"},
        ("POST", "/channels/channel-1/stage/bring-down"): {"status": "AUDIENCE"},
        ("POST", "/channels/channel-1/stage/self-leave"): {"status": "AUDIENCE"},
        ("POST", "/channels/channel-1/voice/screen/start"): {
            "slot_id": "slot-1",
            "state": "RESERVED",
            "quality": "720p",
            "reservation_expires_at": timestamp,
        },
        ("POST", "/channels/channel-1/voice/screen/stop"): None,
        ("POST", "/channels/channel-1/voice/screen/stop-user"): None,
        ("GET", "/guilds/guild-1/screen-quota"): {
            "base_limit": 3,
            "dynamic_enabled": True,
            "dynamic_cap": 4,
            "effective_limit": 3,
            "used": 1,
        },
    }
    captured: list[tuple[str, str, Query | None, JsonValue]] = []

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
        captured.append((method, path, query, body))
        return response_type.validate_python(responses[(method, path)])

    monkeypatch.setattr(adapter, "request_api", request_api)

    await _exercise_voice_pack_api_contracts(bot)
    await _exercise_voice_diagnostics_api_contracts(bot)
    await _exercise_stage_api_contracts(bot)
    _assert_extended_voice_request_bodies(captured)


async def test_voice_pack_upload_preserves_fields(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    adapter = Adapter(nonebot.get_driver())
    bot = Bot(adapter, "bot-1", client_config)
    timestamp = datetime(2026, 8, 29, tzinfo=UTC)
    expected = VoicePack(
        id="pack-1",
        guild_id="guild-1",
        name="Arrival",
        audio_url="/audio.ogg",
        duration_ms=900,
        size_bytes=7,
        kind="STANDARD",
        created_by="user-1",
        enabled=True,
        created_at=timestamp,
        updated_at=timestamp,
    )
    captured: list[tuple[bytes, str, Mapping[str, str] | None]] = []

    async def upload_api(
        client: ClientConfig,
        method: str,
        path: str,
        content: bytes,
        *,
        filename: str,
        content_type: str = "application/octet-stream",
        fields: Mapping[str, str] | None = None,
        response_type: TypeAdapter[VoicePack],
    ) -> VoicePack:
        assert client is client_config
        assert method == "POST"
        assert path == "/guilds/guild-1/voice-packs/pack-1/audio"
        assert content_type == "audio/ogg"
        captured.append((content, filename, fields))
        return response_type.validate_python(expected)

    monkeypatch.setattr(adapter, "upload_api", upload_api)
    audio_path = tmp_path / "arrival.ogg"
    audio_path.write_bytes(b"payload")

    result = await bot.upload_voice_pack_audio_path(
        "guild-1",
        "pack-1",
        audio_path,
        content_type="audio/ogg",
        duration_ms=900,
    )

    assert result is expected
    assert captured == [(b"payload", "arrival.ogg", {"duration_ms": "900"})]


async def test_voice_pack_path_helper_uses_bytes_api_hook_once(
    app: App,
    client_config: ClientConfig,
    tmp_path: Path,
) -> None:
    expected = VoicePack(
        id="pack-1",
        guild_id="guild-1",
        name="Arrival",
        audio_url="/audio.ogg",
        duration_ms=900,
        size_bytes=7,
        kind="STANDARD",
        created_by="user-1",
        enabled=True,
        created_at=datetime(2026, 8, 29, tzinfo=UTC),
        updated_at=datetime(2026, 8, 29, tzinfo=UTC),
    )
    audio_path = tmp_path / "arrival.ogg"
    audio_path.write_bytes(b"payload")

    with pytest.raises(ApiNotAvailable):
        get_api_handler("upload_voice_pack_audio_path")

    async with app.test_api() as context:
        adapter = context.create_adapter(base=Adapter)
        bot = context.create_bot(
            base=Bot,
            adapter=adapter,
            self_id="bot-1",
            client=client_config,
        )
        _ = context.should_call_api(
            "upload_voice_pack_audio",
            {
                "guild_id": "guild-1",
                "pack_id": "pack-1",
                "content": b"payload",
                "filename": "arrival.ogg",
                "content_type": "audio/ogg",
                "duration_ms": 900,
            },
            result=expected,
            adapter=adapter,
        )

        result = await bot.upload_voice_pack_audio_path(
            "guild-1",
            "pack-1",
            audio_path,
            content_type="audio/ogg",
            duration_ms=900,
        )

        assert result is expected
