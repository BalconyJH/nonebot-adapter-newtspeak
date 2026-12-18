from __future__ import annotations

from contextlib import AsyncExitStack
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import anyio
from nonebot.drivers import Request, Timeout, WebSocket
from nonebot.exception import WebSocketClosed
from nonebot.utils import escape_tag, logger_wrapper
from pydantic import TypeAdapter, ValidationError

from .model.base import JsonObject
from .model.gateway import (
    GatewayCloseCode,
    GatewayFrame,
    GatewayOpcode,
    HelloPayload,
    IdentifyPayload,
    ReadyPayload,
    ResumePayload,
)

if TYPE_CHECKING:
    from .adapter import Adapter
    from .bot import Bot
    from .config import ClientConfig


_HELLO_TIMEOUT_SECONDS: Final = 10.0
_RESUME_WINDOW_SECONDS: Final = 60.0
_INITIAL_RECONNECT_DELAY_SECONDS: Final = 1.0
_MAX_RECONNECT_DELAY_SECONDS: Final = 30.0
_TERMINAL_CLOSE_CODES: Final = frozenset(
    {
        GatewayCloseCode.AUTHENTICATION_FAILED,
        GatewayCloseCode.SESSION_REPLACED,
        GatewayCloseCode.SESSION_REVOKED,
    }
)
_INVALID_SESSION_CLOSE_CODE: Final = GatewayCloseCode.INVALID_SESSION

_JSON_OBJECT_ADAPTER = TypeAdapter(JsonObject)
log = logger_wrapper("NewtSpeak")

__all__: tuple[str, ...] = ()


class _GatewayProtocolError(Exception):
    pass


class _SocketSendError(Exception):
    pass


class _SocketConnectError(Exception):
    pass


class _DuplicateBotError(Exception):
    pass


class _ReconnectError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class _Dispatch:
    event_type: str
    payload: JsonObject
    sequence: int


class Gateway:
    def __init__(self, adapter: Adapter, client: ClientConfig) -> None:
        self._adapter = adapter
        self._client = client
        self._session_id: str | None = None
        self._self_id: str | None = None
        self._last_seq: int | None = None
        self._resume_deadline: float | None = None
        self._bot: Bot | None = None
        self._resume_requested = False
        self._pending_dispatches: list[_Dispatch] = []
        self._authenticated = False
        self._heartbeat_acknowledged = True
        self._role_ids_by_guild: dict[str, set[str]] = {}

    async def run(self) -> None:
        reconnect_delay = _INITIAL_RECONNECT_DELAY_SECONDS

        while True:
            self._expire_session()
            failure = "Gateway connection ended"

            try:
                await self._run_socket()
            except _DuplicateBotError:
                log(
                    "ERROR",
                    f"Gateway stopped: bot {escape_tag(str(self._self_id))} is already connected",
                )
                return
            except WebSocketClosed as exc:
                if exc.code in _TERMINAL_CLOSE_CODES:
                    log(
                        "ERROR",
                        f"Gateway stopped after terminal close code {exc.code}",
                    )
                    return
                if exc.code == _INVALID_SESSION_CLOSE_CODE:
                    self._clear_session()
                failure = f"Gateway closed with code {exc.code}"
            except _GatewayProtocolError:
                failure = "Gateway received an invalid protocol frame"
            except _ReconnectError as exc:
                failure = f"Gateway reconnect requested ({exc})"
            except (
                _SocketSendError,
                _SocketConnectError,
                OSError,
            ) as exc:
                failure = f"Gateway connection failed ({type(exc).__name__})"

            if self._authenticated:
                reconnect_delay = _INITIAL_RECONNECT_DELAY_SECONDS

            log(
                "WARNING",
                f"{failure}; reconnecting in {reconnect_delay:g}s",
            )
            await anyio.sleep(reconnect_delay)
            reconnect_delay = min(
                reconnect_delay * 2,
                _MAX_RECONNECT_DELAY_SECONDS,
            )

    async def _run_socket(self) -> None:
        self._authenticated = False
        request = Request(
            "GET",
            self._client.gateway_url,
            timeout=Timeout(
                total=None,
                connect=None,
                read=None,
                close=float(self._client.gateway_timeout),
            ),
        )

        try:
            async with AsyncExitStack() as stack:
                try:
                    with anyio.fail_after(float(self._client.gateway_timeout)):
                        websocket = await stack.enter_async_context(
                            self._adapter.websocket(request)
                        )
                except Exception as exc:
                    raise _SocketConnectError from exc

                with anyio.fail_after(_HELLO_TIMEOUT_SECONDS):
                    hello_frame = await self._receive_frame(websocket)
                hello = self._parse_hello(hello_frame)

                await self._authenticate(websocket)
                self._heartbeat_acknowledged = True

                await self._run_socket_tasks(
                    websocket,
                    hello.heartbeat_interval_ms / 1000,
                )
        finally:
            self._mark_session_disconnected()
            bot = self._bot
            self._bot = None
            if bot is not None:
                self._adapter._gateway_disconnect(bot)

    async def _run_socket_tasks(
        self,
        websocket: WebSocket,
        heartbeat_interval_seconds: float,
    ) -> None:
        completed = anyio.Event()
        errors: list[Exception] = []

        async def receive() -> None:
            try:
                await self._receive_loop(websocket)
            except Exception as exc:
                errors.append(exc)
            finally:
                completed.set()

        async def heartbeat() -> None:
            try:
                await self._heartbeat_loop(
                    websocket,
                    heartbeat_interval_seconds,
                )
            except Exception as exc:
                errors.append(exc)
            finally:
                completed.set()

        async with anyio.create_task_group() as task_group:
            task_group.start_soon(receive)
            task_group.start_soon(heartbeat)
            await completed.wait()
            task_group.cancel_scope.cancel()

        if errors:
            raise errors[0]

    async def _authenticate(self, websocket: WebSocket) -> None:
        self._expire_session()
        self._pending_dispatches.clear()
        session_id = self._session_id
        self_id = self._self_id
        last_seq = self._last_seq

        if session_id is not None and self_id is not None and last_seq is not None:
            self._resume_requested = True
            payload = _JSON_OBJECT_ADAPTER.validate_python(
                ResumePayload(
                    token=self._client.token_value,
                    session_id=session_id,
                    last_seq=last_seq,
                ).model_dump(mode="json")
            )
            frame = GatewayFrame(op=GatewayOpcode.RESUME, d=payload)
        else:
            self._resume_requested = False
            payload = _JSON_OBJECT_ADAPTER.validate_python(
                IdentifyPayload(
                    token=self._client.token_value,
                    status=self._client.status,
                    custom_text=self._client.custom_text,
                ).model_dump(
                    mode="json",
                    exclude_none=True,
                )
            )
            frame = GatewayFrame(op=GatewayOpcode.IDENTIFY, d=payload)

        await self._send_frame(websocket, frame)

    async def _heartbeat_loop(
        self,
        websocket: WebSocket,
        interval_seconds: float,
    ) -> None:
        while True:
            await anyio.sleep(interval_seconds)
            if not self._heartbeat_acknowledged:
                try:
                    await websocket.close(
                        GatewayCloseCode.HEARTBEAT_DEAD,
                        "heartbeat acknowledgement timeout",
                    )
                except Exception as exc:
                    raise _SocketSendError from exc
                raise _ReconnectError("heartbeat acknowledgement timeout")

            self._heartbeat_acknowledged = False
            await self._send_frame(
                websocket,
                GatewayFrame(op=GatewayOpcode.HEARTBEAT),
            )

    async def _receive_loop(self, websocket: WebSocket) -> None:
        while True:
            frame = await self._receive_frame(websocket)

            if frame.op == GatewayOpcode.HEARTBEAT_ACK:
                self._validate_empty_control(frame)
                self._heartbeat_acknowledged = True
            elif frame.op == GatewayOpcode.READY:
                self._accept_ready(frame)
            elif frame.op == GatewayOpcode.RESUMED:
                await self._accept_resumed(frame)
            elif frame.op == GatewayOpcode.DISPATCH:
                await self._dispatch(frame)
            elif frame.op == GatewayOpcode.INVALID_SESSION:
                self._validate_empty_control(frame)
                self._clear_session()
                raise _ReconnectError("session invalidated")
            elif frame.op in {
                GatewayOpcode.HELLO,
                GatewayOpcode.IDENTIFY,
                GatewayOpcode.RESUME,
                GatewayOpcode.HEARTBEAT,
            }:
                raise _GatewayProtocolError

    async def _receive_frame(self, websocket: WebSocket) -> GatewayFrame:
        while True:
            raw = await websocket.receive_text()
            try:
                payload = _JSON_OBJECT_ADAPTER.validate_json(raw)
            except ValidationError as exc:
                raise _GatewayProtocolError from exc

            opcode_value = payload.get("op")
            if not isinstance(opcode_value, str):
                raise _GatewayProtocolError

            try:
                GatewayOpcode(opcode_value)
            except ValueError:
                continue

            try:
                return GatewayFrame.model_validate(payload)
            except ValidationError as exc:
                raise _GatewayProtocolError from exc

    async def _dispatch(self, frame: GatewayFrame) -> None:
        bot = self._bot
        last_seq = self._last_seq
        if last_seq is None:
            raise _GatewayProtocolError

        previous_seq = (
            self._pending_dispatches[-1].sequence if self._pending_dispatches else last_seq
        )
        dispatch = self._parse_dispatch(frame, previous_seq)

        if bot is None:
            if not self._resume_requested:
                raise _GatewayProtocolError
            self._pending_dispatches.append(dispatch)
            return

        await self._deliver_dispatch(bot, dispatch)

    def _parse_dispatch(
        self,
        frame: GatewayFrame,
        previous_seq: int,
    ) -> _Dispatch:
        event_type = frame.t
        sequence = frame.s
        if event_type is None or not event_type or sequence is None or sequence <= 0:
            raise _GatewayProtocolError
        try:
            payload = _JSON_OBJECT_ADAPTER.validate_python(frame.d)
        except ValidationError as exc:
            raise _GatewayProtocolError from exc

        if sequence != previous_seq + 1:
            raise _ReconnectError("dispatch sequence is not contiguous")
        return _Dispatch(event_type, payload, sequence)

    async def _deliver_dispatch(self, bot: Bot, dispatch: _Dispatch) -> None:
        await self._adapter._gateway_dispatch(
            bot,
            dispatch.event_type,
            dispatch.payload,
            dispatch.sequence,
        )
        self._last_seq = dispatch.sequence

    def _parse_hello(self, frame: GatewayFrame) -> HelloPayload:
        if frame.op != GatewayOpcode.HELLO or frame.t is not None or frame.s is not None:
            raise _GatewayProtocolError
        try:
            hello = HelloPayload.model_validate(frame.d)
        except ValidationError as exc:
            raise _GatewayProtocolError from exc
        if hello.heartbeat_interval_ms <= 0:
            raise _GatewayProtocolError
        return hello

    def _connect_bot(self, bot: Bot) -> None:
        try:
            self._adapter.bot_connect(bot)
        except RuntimeError as exc:
            if bot.self_id in self._adapter.driver.bots:
                raise _DuplicateBotError from exc
            raise
        self._bot = bot

    def _accept_ready(self, frame: GatewayFrame) -> None:
        if (
            self._resume_requested
            or self._bot is not None
            or frame.t is not None
            or frame.s is not None
        ):
            raise _GatewayProtocolError
        try:
            ready = ReadyPayload.model_validate(frame.d)
        except ValidationError as exc:
            raise _GatewayProtocolError from exc

        self._session_id = ready.session_id
        self._self_id = ready.user.id
        self._last_seq = 0
        self._resume_deadline = None
        self._role_ids_by_guild.clear()
        self._role_ids_by_guild.update(
            {snapshot.guild.id: set(snapshot.member.role_ids) for snapshot in ready.guilds}
        )

        bot = self._adapter._gateway_ready(
            self._client,
            ready,
            self._role_ids_by_guild,
        )
        self._connect_bot(bot)
        self._authenticated = True
        log("INFO", f"Gateway authenticated as {escape_tag(ready.user.id)}")

    async def _accept_resumed(self, frame: GatewayFrame) -> None:
        self._validate_empty_control(frame)
        self_id = self._self_id
        if not self._resume_requested or self._bot is not None or self_id is None:
            raise _GatewayProtocolError

        bot = self._adapter._gateway_resumed(
            self._client,
            self_id,
            self._role_ids_by_guild,
        )
        self._connect_bot(bot)
        self._resume_deadline = None
        self._authenticated = True
        log("INFO", f"Gateway session resumed for {escape_tag(self_id)}")

        pending_dispatches = self._pending_dispatches
        self._pending_dispatches = []
        for dispatch in pending_dispatches:
            await self._deliver_dispatch(bot, dispatch)

    @staticmethod
    def _validate_empty_control(frame: GatewayFrame) -> None:
        if frame.t is not None or frame.s is not None or frame.d is not None:
            raise _GatewayProtocolError

    @staticmethod
    async def _send_frame(websocket: WebSocket, frame: GatewayFrame) -> None:
        try:
            await websocket.send_text(frame.model_dump_json(exclude_none=True))
        except WebSocketClosed:
            raise
        except Exception as exc:
            raise _SocketSendError from exc

    def _expire_session(self) -> None:
        deadline = self._resume_deadline
        if deadline is not None and anyio.current_time() >= deadline:
            self._clear_session()

    def _mark_session_disconnected(self) -> None:
        if self._session_id is not None and self._resume_deadline is None:
            self._resume_deadline = anyio.current_time() + _RESUME_WINDOW_SECONDS

    def _clear_session(self) -> None:
        self._session_id = None
        self._self_id = None
        self._last_seq = None
        self._resume_deadline = None
        self._resume_requested = False
        self._pending_dispatches.clear()
        self._role_ids_by_guild.clear()
