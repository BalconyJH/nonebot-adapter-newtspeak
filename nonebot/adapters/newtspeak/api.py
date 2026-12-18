from collections.abc import Awaitable, Callable
from functools import wraps
from inspect import signature
from typing import Concatenate, Protocol, cast

from .exception import ApiNotAvailable


class ApiCaller(Protocol):
    async def call_api(self, api: str, **data: object) -> object: ...


ApiHandler = Callable[..., Awaitable[object]]
_API_HANDLERS: dict[str, ApiHandler] = {}

__all__: tuple[str, ...] = ()


def api_method[B: ApiCaller, R, **P](
    func: Callable[Concatenate[B, P], Awaitable[R]],
) -> Callable[Concatenate[B, P], Awaitable[R]]:
    """Route a typed Bot method through NoneBot's API hook pipeline."""

    name = getattr(func, "__name__", None)
    if not isinstance(name, str):
        raise TypeError("NewtSpeak API implementations must be named functions")
    if name in _API_HANDLERS:
        raise RuntimeError(f"Duplicate NewtSpeak API method: {name}")
    _API_HANDLERS[name] = cast("ApiHandler", func)
    method_signature = signature(func)

    @wraps(func)
    async def wrapped(bot: B, *args: P.args, **kwargs: P.kwargs) -> R:
        bound = method_signature.bind(bot, *args, **kwargs)
        bound.apply_defaults()
        data = dict(bound.arguments)
        del data["self"]
        return cast("R", await bot.call_api(name, **data))

    return wrapped


def get_api_handler(name: str) -> ApiHandler:
    try:
        return _API_HANDLERS[name]
    except KeyError as error:
        raise ApiNotAvailable(name) from error
