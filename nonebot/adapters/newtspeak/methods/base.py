from collections.abc import Mapping
from typing import Protocol, TypeVar, cast

from pydantic import TypeAdapter

from nonebot.adapters import Bot as BaseBot
from nonebot.adapters.newtspeak.config import ClientConfig
from nonebot.adapters.newtspeak.model.base import JsonObject, JsonValue, NewtSpeakModel, Query

T = TypeVar("T")
_JSON_OBJECT_ADAPTER = TypeAdapter[JsonObject](JsonObject)


class _AdapterProtocol(Protocol):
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


class _ApiMethodsBase(BaseBot):
    client: ClientConfig

    @property
    def _api_adapter(self) -> _AdapterProtocol:
        return cast("_AdapterProtocol", self.adapter)

    async def _request_model(
        self,
        method: str,
        path: str,
        response_type: TypeAdapter[T],
        *,
        query: Query | None = None,
        body: JsonValue = None,
    ) -> T:
        return await self._api_adapter.request_api(
            self.client,
            method,
            path,
            query=query,
            body=body,
            response_type=response_type,
        )

    async def _request_empty(
        self,
        method: str,
        path: str,
        *,
        query: Query | None = None,
        body: JsonValue = None,
    ) -> None:
        await self._api_adapter.request_api(
            self.client,
            method,
            path,
            query=query,
            body=body,
            response_type=TypeAdapter(JsonValue),
        )

    async def _upload_model(
        self,
        method: str,
        path: str,
        content: bytes,
        response_type: TypeAdapter[T],
        *,
        filename: str,
        content_type: str = "application/octet-stream",
        fields: Mapping[str, str] | None = None,
    ) -> T:
        return await self._api_adapter.upload_api(
            self.client,
            method,
            path,
            content,
            filename=filename,
            content_type=content_type,
            fields=fields,
            response_type=response_type,
        )


def _model_body(
    model: NewtSpeakModel,
    *,
    include_defaults: bool = False,
    exclude_none: bool = False,
) -> JsonObject:
    return _JSON_OBJECT_ADAPTER.validate_python(
        model.model_dump(
            mode="json",
            exclude_unset=not include_defaults,
            exclude_none=exclude_none,
        )
    )
