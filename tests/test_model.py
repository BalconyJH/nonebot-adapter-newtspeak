from pydantic import ValidationError
import pytest

from nonebot.adapters.newtspeak.model import (
    Channel,
    CreateChannel,
    CreateRole,
    GuildListResponse,
    IdentifyPayload,
    NewtSpeakRequest,
    PresenceActivityAssetsRequest,
    PresenceActivityRequest,
    PresenceActivityTimestampsRequest,
    PresenceUpdateRequest,
    ResumePayload,
    VoiceRttSample,
)


def test_request_models_reject_unknown_fields() -> None:
    with pytest.raises(ValidationError, match="future_field"):
        CreateRole.model_validate(
            {
                "name": "Moderator",
                "permissions": 8,
                "future_field": True,
            }
        )

    assert issubclass(CreateRole, NewtSpeakRequest)

    with pytest.raises(ValidationError, match="type"):
        CreateChannel.model_validate({"name": "Direct", "type": "DM"})


def test_response_models_allow_future_fields() -> None:
    response = GuildListResponse.model_validate(
        {
            "guilds": [],
            "next_cursor": "future-page",
        }
    )

    assert response.model_extra == {"next_cursor": "future-page"}

    channel = Channel.model_validate(
        {
            "id": "dm-1",
            "guild_id": "00000000-0000-0000-0000-000000000000",
            "name": "Direct",
            "type": "DM",
            "created_at": "2026-08-30T00:00:00Z",
            "updated_at": "2026-08-30T00:00:00Z",
        }
    )
    assert channel.type == "DM"


def test_nested_request_models_are_publicly_exported() -> None:
    sample = VoiceRttSample(node_id="node-1", rtt_ms=12.5)

    assert sample.node_id == "node-1"


@pytest.mark.parametrize(
    ("model", "payload"),
    [
        (IdentifyPayload, {"token": "token", "future_field": True}),
        (
            ResumePayload,
            {
                "token": "token",
                "session_id": "session-1",
                "last_seq": 1,
                "future_field": True,
            },
        ),
        (
            PresenceUpdateRequest,
            {"status": "online", "future_field": True},
        ),
        (
            PresenceActivityRequest,
            {
                "type": "PLAYING",
                "name": "NewtSpeak",
                "source": "bot",
                "future_field": True,
            },
        ),
        (
            PresenceActivityAssetsRequest,
            {"large_image": "asset-1", "future_field": True},
        ),
        (
            PresenceActivityTimestampsRequest,
            {"start": 1, "future_field": True},
        ),
    ],
)
def test_gateway_request_models_reject_unknown_fields(
    model: type[NewtSpeakRequest],
    payload: dict[str, object],
) -> None:
    with pytest.raises(ValidationError, match="future_field"):
        model.model_validate(payload)
