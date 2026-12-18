from collections.abc import Mapping
from typing import Any, TypeVar, overload, override
from urllib.parse import urljoin, urlsplit

from nonebot.drivers import (
    Driver,
    HTTPClientMixin,
    Request,
    Response,
    WebSocketClientMixin,
)
from nonebot.utils import escape_tag
from pydantic import TypeAdapter, ValidationError

from nonebot import get_plugin_config
from nonebot.adapters import Adapter as BaseAdapter
from nonebot.adapters import Bot as BaseBot

from .api import get_api_handler
from .bot import Bot
from .config import ClientConfig, Config
from .event import Event, parse_event
from .exception import ActionFailed, NetworkError, RateLimitException, UnauthorizedException
from .gateway import Gateway
from .model.base import JsonObject, JsonValue, Query
from .model.gateway import ReadyPayload
from .utils import log

T = TypeVar("T")
_JSON_ADAPTER = TypeAdapter[JsonValue](JsonValue)

__all__ = ("Adapter",)


def _http_origin(url: str) -> tuple[str, str, int]:
    parsed = urlsplit(url)
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"} or parsed.hostname is None:
        raise ValueError("Upload URL must use HTTP or HTTPS")
    port = parsed.port
    if port is None:
        port = 443 if scheme == "https" else 80
    return scheme, parsed.hostname.lower(), port


class Adapter(BaseAdapter):
    @override
    def __init__(self, driver: Driver, **kwargs: Any) -> None:
        super().__init__(driver, **kwargs)
        if not isinstance(driver, HTTPClientMixin):
            raise TypeError("NewtSpeak requires a NoneBot driver with HTTP client support")
        if not isinstance(driver, WebSocketClientMixin):
            raise TypeError("NewtSpeak requires a NoneBot driver with WebSocket client support")

        self.newtspeak_config: Config = get_plugin_config(Config)
        self.gateways: list[Gateway] = [
            Gateway(self, client) for client in self.newtspeak_config.newtspeak_clients
        ]
        self.on_ready(self._start_gateways)

    @classmethod
    @override
    def get_name(cls) -> str:
        return "NewtSpeak"

    async def _start_gateways(self) -> None:
        for gateway in self.gateways:
            self.driver.task_group.start_soon(gateway.run)

    @override
    async def _call_api(self, bot: BaseBot, api: str, **data: Any) -> Any:
        if not isinstance(bot, Bot):
            raise TypeError(f"Expected NewtSpeak Bot, got {type(bot).__name__}")
        log("DEBUG", f"Bot {bot.self_id} calling API <y>{api}</y>")
        handler = get_api_handler(api)
        return await handler(bot, **data)

    def _gateway_ready(
        self,
        client: ClientConfig,
        ready: ReadyPayload,
        role_ids_by_guild: dict[str, set[str]],
    ) -> Bot:
        return Bot(
            self,
            ready.user.id,
            client,
            role_ids_by_guild=role_ids_by_guild,
        )

    def _gateway_resumed(
        self,
        client: ClientConfig,
        self_id: str,
        role_ids_by_guild: dict[str, set[str]],
    ) -> Bot:
        return Bot(
            self,
            self_id,
            client,
            role_ids_by_guild=role_ids_by_guild,
        )

    async def _gateway_dispatch(
        self,
        bot: Bot,
        event_type: str,
        payload: JsonObject,
        sequence: int | None,
    ) -> None:
        event = parse_event(
            event_type,
            payload,
            self_id=bot.self_id,
            sequence=sequence,
            role_ids_by_guild=bot._role_ids_by_guild,
        )
        bot._update_gateway_state(event)
        self.driver.task_group.start_soon(self._handle_event, bot, event)

    @staticmethod
    async def _handle_event(bot: Bot, event: Event) -> None:
        # An exception escaping the driver's task group cancels every gateway.
        try:
            await bot.handle_event(event)
        except Exception as exc:
            log(
                "ERROR",
                f"Bot {escape_tag(bot.self_id)} failed to handle {escape_tag(event.event_type)} ({type(exc).__name__})",
            )

    def _gateway_disconnect(self, bot: Bot) -> None:
        if self.bots.get(bot.self_id) is bot:
            self.bot_disconnect(bot)

    @overload
    async def request_api(
        self,
        client: ClientConfig,
        method: str,
        path: str,
        *,
        query: Query | None = None,
        body: JsonValue = None,
        response_type: TypeAdapter[T],
    ) -> T: ...

    @overload
    async def request_api(
        self,
        client: ClientConfig,
        method: str,
        path: str,
        *,
        query: Query | None = None,
        body: JsonValue = None,
        response_type: None = None,
    ) -> JsonValue: ...

    async def request_api(
        self,
        client: ClientConfig,
        method: str,
        path: str,
        *,
        query: Query | None = None,
        body: JsonValue = None,
        response_type: TypeAdapter[T] | None = None,
    ) -> T | JsonValue:
        request = Request(
            method,
            f"{client.api_base_url}{path}",
            params=query,
            headers={
                "Accept": "application/json",
                "Authorization": f"Bot {client.token_value}",
            },
            json=body,
            timeout=float(client.api_timeout),
        )
        response = await self._request(request)
        payload = self._decode_response(response)
        if response_type is None:
            return payload
        try:
            return response_type.validate_python(payload)
        except ValidationError as error:
            raise NetworkError(f"Invalid response for {method.upper()} {path}: {error}") from error

    @overload
    async def upload_api(
        self,
        client: ClientConfig,
        method: str,
        path: str,
        content: bytes,
        *,
        filename: str,
        content_type: str = "application/octet-stream",
        fields: Mapping[str, str] | None = None,
        response_type: TypeAdapter[T],
    ) -> T: ...

    @overload
    async def upload_api(
        self,
        client: ClientConfig,
        method: str,
        path: str,
        content: bytes,
        *,
        filename: str,
        content_type: str = "application/octet-stream",
        fields: Mapping[str, str] | None = None,
        response_type: None = None,
    ) -> JsonValue: ...

    async def upload_api(
        self,
        client: ClientConfig,
        method: str,
        path: str,
        content: bytes,
        *,
        filename: str,
        content_type: str = "application/octet-stream",
        fields: Mapping[str, str] | None = None,
        response_type: TypeAdapter[T] | None = None,
    ) -> T | JsonValue:
        request = Request(
            method,
            f"{client.api_base_url}{path}",
            headers={
                "Accept": "application/json",
                "Authorization": f"Bot {client.token_value}",
            },
            data=dict(fields) if fields is not None else None,
            files={"file": (filename, content, content_type)},
            timeout=float(client.api_timeout),
        )
        payload = self._decode_response(await self._request(request))
        if response_type is None:
            return payload
        try:
            return response_type.validate_python(payload)
        except ValidationError as error:
            raise NetworkError(f"Invalid response for {method.upper()} {path}: {error}") from error

    @overload
    async def upload_content(
        self,
        client: ClientConfig,
        upload_url: str,
        content: bytes,
        *,
        content_type: str = "application/octet-stream",
        response_type: TypeAdapter[T],
    ) -> T: ...

    @overload
    async def upload_content(
        self,
        client: ClientConfig,
        upload_url: str,
        content: bytes,
        *,
        content_type: str = "application/octet-stream",
        response_type: None = None,
    ) -> JsonValue: ...

    async def upload_content(
        self,
        client: ClientConfig,
        upload_url: str,
        content: bytes,
        *,
        content_type: str = "application/octet-stream",
        response_type: TypeAdapter[T] | None = None,
    ) -> T | JsonValue:
        base_url = str(client.base_url)
        resolved_url = urljoin(base_url, upload_url)
        try:
            same_origin = _http_origin(resolved_url) == _http_origin(base_url)
        except ValueError as error:
            raise NetworkError("Invalid upload URL") from error

        headers = {"Content-Type": content_type}
        if same_origin:
            headers["Authorization"] = f"Bot {client.token_value}"
        request = Request(
            "PUT",
            resolved_url,
            headers=headers,
            content=content,
            timeout=float(client.api_timeout),
        )
        payload = self._decode_response(await self._request(request))
        if response_type is None:
            return payload
        try:
            return response_type.validate_python(payload)
        except ValidationError as error:
            raise NetworkError(f"Invalid upload response: {error}") from error

    async def _request(self, request: Request) -> Response:
        try:
            return await self.request(request)
        except Exception as error:
            raise NetworkError(f"{request.method} {request.url.path} failed: {error}") from error

    @staticmethod
    def _decode_response(response: Response) -> JsonValue:
        payload: JsonValue = None
        if response.content is not None and response.content:
            try:
                payload = _JSON_ADAPTER.validate_json(response.content)
            except ValidationError as error:
                raise NetworkError(f"HTTP {response.status_code} returned invalid JSON") from error

        if 200 <= response.status_code < 300:
            return payload

        code: str | None = None
        message = f"HTTP {response.status_code}"
        retry_after = Adapter._retry_after(response)
        if isinstance(payload, dict):
            if retry_after is None:
                raw_retry = payload.get("retry_after")
                if isinstance(raw_retry, (int, float)):
                    retry_after = float(raw_retry)
            error_body = payload.get("error")
            if isinstance(error_body, dict):
                raw_code = error_body.get("code")
                raw_message = error_body.get("message")
                if isinstance(raw_code, str):
                    code = raw_code
                if isinstance(raw_message, str):
                    message = raw_message
        if response.status_code == 401:
            raise UnauthorizedException(response.status_code, code, message, retry_after)
        if response.status_code == 429:
            raise RateLimitException(response.status_code, code, message, retry_after)
        raise ActionFailed(response.status_code, code, message, retry_after)

    @staticmethod
    def _retry_after(response: Response) -> float | None:
        raw_value = response.headers.get("Retry-After")
        if raw_value is None:
            return None
        try:
            return float(raw_value)
        except ValueError:
            return None
