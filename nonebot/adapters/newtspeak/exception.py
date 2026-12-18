from typing import override

from nonebot.exception import ActionFailed as BaseActionFailed
from nonebot.exception import AdapterException
from nonebot.exception import ApiNotAvailable as BaseApiNotAvailable
from nonebot.exception import NetworkError as BaseNetworkError

ADAPTER_NAME = "NewtSpeak"

__all__ = (
    "ActionFailed",
    "ApiNotAvailable",
    "NetworkError",
    "NewtSpeakAdapterException",
    "RateLimitException",
    "UnauthorizedException",
    "UnsupportedMessageSegment",
)


class NewtSpeakAdapterException(AdapterException):
    def __init__(self, *args: object) -> None:
        super().__init__(ADAPTER_NAME, *args)


class ApiNotAvailable(BaseApiNotAvailable, NewtSpeakAdapterException):
    def __init__(self, api: str) -> None:
        super().__init__()
        self.api = api

    @override
    def __repr__(self) -> str:
        return f"ApiNotAvailable(api={self.api!r})"


class NetworkError(BaseNetworkError, NewtSpeakAdapterException):
    def __init__(self, message: str) -> None:
        super().__init__()
        self.message = message

    @override
    def __repr__(self) -> str:
        return f"NetworkError(message={self.message!r})"


class ActionFailed(BaseActionFailed, NewtSpeakAdapterException):
    def __init__(
        self,
        status_code: int,
        code: str | None,
        message: str,
        retry_after: float | None = None,
    ) -> None:
        super().__init__()
        self.status_code = status_code
        self.code = code
        self.message = message
        self.retry_after = retry_after

    @override
    def __repr__(self) -> str:
        details = f"status_code={self.status_code}, code={self.code!r}"
        if self.retry_after is not None:
            details = f"{details}, retry_after={self.retry_after}"
        return f"ActionFailed({details}, message={self.message!r})"


class UnauthorizedException(ActionFailed):
    pass


class RateLimitException(ActionFailed):
    pass


class UnsupportedMessageSegment(NewtSpeakAdapterException):
    def __init__(self, segment_type: str, reason: str | None = None) -> None:
        super().__init__()
        self.segment_type = segment_type
        self.reason = reason

    @override
    def __repr__(self) -> str:
        reason = f", reason={self.reason!r}" if self.reason is not None and self.reason else ""
        return f"UnsupportedMessageSegment(segment_type={self.segment_type!r}{reason})"
