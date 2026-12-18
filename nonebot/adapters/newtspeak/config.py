from typing import ClassVar

from pydantic import (
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    Field,
    PositiveFloat,
    SecretStr,
    field_validator,
)

from .model.gateway import PresenceStatus

__all__ = ("ClientConfig", "Config")


class ClientConfig(BaseModel):
    """Connection settings for one NewtSpeak bot account."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid", allow_inf_nan=False, hide_input_in_errors=True
    )

    base_url: AnyHttpUrl
    token: SecretStr = Field(repr=False)
    status: PresenceStatus | None = None
    custom_text: str | None = None
    ignore_self: bool = True
    api_timeout: PositiveFloat = 15.0
    gateway_timeout: PositiveFloat = 30.0

    @field_validator("base_url")
    @classmethod
    def validate_url(cls, url: AnyHttpUrl) -> AnyHttpUrl:
        if any(part is not None for part in (url.username, url.password, url.query, url.fragment)):
            raise ValueError("base_url cannot contain credentials, query or fragment")
        if (url.path or "").rstrip("/").endswith("/bot-api/v1"):
            raise ValueError("Remove /bot-api/v1 from base_url")
        return url

    @field_validator("token")
    @classmethod
    def validate_token(cls, token: SecretStr) -> SecretStr:
        value = token.get_secret_value()
        if not value or any(char.isspace() for char in value):
            raise ValueError("Expected a non-empty bot token without whitespace")
        return token

    @property
    def api_base_url(self) -> str:
        return f"{str(self.base_url).rstrip('/')}/bot-api/v1"

    @property
    def gateway_url(self) -> str:
        api_url = self.api_base_url
        scheme = "wss" if api_url.startswith("https://") else "ws"
        return f"{scheme}{api_url[api_url.index('://') :]}/gateway"

    @property
    def token_value(self) -> str:
        return self.token.get_secret_value()


class Config(BaseModel):
    """NoneBot configuration owned by the NewtSpeak adapter."""

    model_config: ClassVar[ConfigDict] = ConfigDict(hide_input_in_errors=True)

    newtspeak_clients: list[ClientConfig] = Field(default_factory=list)

    @field_validator("newtspeak_clients")
    @classmethod
    def unique_clients(cls, clients: list[ClientConfig]) -> list[ClientConfig]:
        if len({(c.api_base_url, c.token) for c in clients}) != len(clients):
            raise ValueError("Duplicate NewtSpeak client for the same instance and token")
        return clients
