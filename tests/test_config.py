from uuid import uuid4

from pydantic import ValidationError
import pytest

from nonebot.adapters.newtspeak.config import ClientConfig, Config


@pytest.mark.parametrize(
    "invalid",
    [
        {"token": ""},
        {"token": "a b"},
        {"api_timeout": float("inf")},
        {"gateway_timeout": 0},
        {"status": "missing"},
        {"unknown": True},
        {"base_url": "https://host/bot-api/v1/"},
        {"base_url": "https://host/?key=value"},
        {"base_url": "https://host/#config"},
        {"base_url": "https://user:pass@host"},
    ],
)
def test_invalid_client(invalid: dict[str, object]) -> None:
    secret = uuid4().hex
    with pytest.raises(ValidationError) as error:
        Config.model_validate(
            {"newtspeak_clients": [{"base_url": "https://host", "token": secret, **invalid}]}
        )
    assert secret not in str(error.value)


def test_clients() -> None:
    secret = uuid4().hex
    first = {"base_url": "http://host:8080/newt/", "token": secret}
    second = {**first, "base_url": "http://host:8080/newt"}
    with pytest.raises(ValidationError, match="Duplicate") as error:
        Config.model_validate({"newtspeak_clients": [first, second]})
    assert secret not in str(error.value)
    second["token"] = uuid4().hex
    config = Config.model_validate({"newtspeak_clients": [first, second]})
    assert secret not in repr(config)
    client = config.newtspeak_clients[0]
    assert client.gateway_url == "ws://host:8080/newt/bot-api/v1/gateway"
    assert client.ignore_self
    assert client == ClientConfig.model_validate(first)
