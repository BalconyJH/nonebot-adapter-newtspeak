from __future__ import annotations

from collections import deque
from contextlib import asynccontextmanager
from dataclasses import dataclass
import json
from typing import TYPE_CHECKING, cast, override

import anyio
from nonebot.config import Env
from nonebot.drivers import Request, Timeout, WebSocket
from nonebot.exception import WebSocketClosed
import pytest

import nonebot
from nonebot.adapters.newtspeak import Adapter, Bot, Event
from nonebot.adapters.newtspeak import gateway as gateway_module
from nonebot.adapters.newtspeak.gateway import Gateway
from nonebot.adapters.newtspeak.model.gateway import (
    GatewayFrame,
    GatewayOpcode,
    ReadyPayload,
)

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from nonebot.adapters.newtspeak.config import ClientConfig
    from nonebot.adapters.newtspeak.model.base import JsonObject


@dataclass(frozen=True, slots=True)
class _WaitForSent:
    opcode: GatewayOpcode
    event: anyio.Event


@dataclass(frozen=True, slots=True)
class _BlockConnect:
    pass


@dataclass(frozen=True, slots=True)
class _FakeBot:
    self_id: str
    role_ids_by_guild: dict[str, set[str]]


class _FakeWebSocket(WebSocket):
    def __init__(
        self,
        *incoming: JsonObject | Exception | _WaitForSent,
    ) -> None:
        super().__init__(request=Request("GET", "wss://newtspeak.example/gateway"))
        self._incoming: deque[JsonObject | Exception | _WaitForSent] = deque(incoming)
        self._closed: bool = False
        self.sent_frames: list[GatewayFrame] = []
        self.close_calls: list[tuple[int, str]] = []
        self._waiters: list[_WaitForSent] = [
            item for item in incoming if isinstance(item, _WaitForSent)
        ]

    @property
    @override
    def closed(self) -> bool:
        return self._closed

    @override
    async def accept(self) -> None:
        return None

    @override
    async def close(self, code: int = 1000, reason: str = "") -> None:
        self._closed = True
        self.close_calls.append((code, reason))

    @override
    async def receive(self) -> str | bytes:
        return await self.receive_text()

    @override
    async def receive_text(self) -> str:
        while self._incoming:
            incoming = self._incoming.popleft()
            if isinstance(incoming, _WaitForSent):
                with anyio.fail_after(1):
                    await incoming.event.wait()
                continue
            if isinstance(incoming, Exception):
                if isinstance(incoming, WebSocketClosed):
                    self._closed = True
                raise incoming
            return json.dumps(incoming)
        raise WebSocketClosed(1000, "script exhausted")

    @override
    async def receive_bytes(self) -> bytes:
        raise AssertionError("binary receive is not expected")

    @override
    async def send_text(self, data: str) -> None:
        frame = GatewayFrame.model_validate_json(data)
        self.sent_frames.append(frame)
        for waiter in self._waiters:
            if waiter.opcode == frame.op:
                waiter.event.set()

    @override
    async def send_bytes(self, data: bytes) -> None:
        raise AssertionError(f"unexpected binary send: {data!r}")


class _SilentPeer(_FakeWebSocket):
    @override
    async def receive_text(self) -> str:
        if self._incoming:
            return await super().receive_text()
        await anyio.sleep_forever()
        raise AssertionError("unreachable")


class _HeartbeatSendFailureWebSocket(_SilentPeer):
    @override
    async def send_text(self, data: str) -> None:
        frame = GatewayFrame.model_validate_json(data)
        if frame.op == GatewayOpcode.HEARTBEAT:
            raise OSError("heartbeat write failed")
        await super().send_text(data)


class _HeartbeatCloseFailureWebSocket(_SilentPeer):
    @override
    async def close(self, code: int = 1000, reason: str = "") -> None:
        raise OSError(f"close failed: {code} {reason}")


class _FakeAdapter:
    def __init__(
        self,
        *websockets: _FakeWebSocket | Exception | _BlockConnect,
    ) -> None:
        self._websockets: deque[_FakeWebSocket | Exception | _BlockConnect] = deque(websockets)
        self.requests: list[Request] = []
        self.timeline: list[str] = []
        self.dispatches: list[tuple[str, JsonObject, int | None]] = []
        self.role_maps: list[dict[str, set[str]]] = []

    @asynccontextmanager
    async def websocket(self, request: Request) -> AsyncGenerator[WebSocket, None]:
        self.requests.append(request)
        if not self._websockets:
            raise AssertionError("gateway opened an unexpected WebSocket")
        websocket = self._websockets.popleft()
        if isinstance(websocket, Exception):
            raise websocket
        if isinstance(websocket, _BlockConnect):
            await anyio.sleep_forever()
        yield cast("WebSocket", websocket)

    def _gateway_ready(
        self,
        client: ClientConfig,
        ready: ReadyPayload,
        role_ids_by_guild: dict[str, set[str]],
    ) -> Bot:
        assert client.token_value
        self.role_maps.append(role_ids_by_guild)
        return cast(
            "Bot",
            cast("object", _FakeBot(ready.user.id, role_ids_by_guild)),
        )

    def _gateway_resumed(
        self,
        client: ClientConfig,
        self_id: str,
        role_ids_by_guild: dict[str, set[str]],
    ) -> Bot:
        assert client.token_value
        self.role_maps.append(role_ids_by_guild)
        return cast(
            "Bot",
            cast("object", _FakeBot(self_id, role_ids_by_guild)),
        )

    def bot_connect(self, bot: Bot) -> None:
        self.timeline.append(f"connect:{bot.self_id}")

    async def _gateway_dispatch(
        self,
        bot: Bot,
        event_type: str,
        payload: JsonObject,
        sequence: int | None,
    ) -> None:
        self.timeline.append(f"dispatch:{sequence}")
        self.dispatches.append((event_type, payload, sequence))
        assert bot.self_id == "bot-1"

    def _gateway_disconnect(self, bot: Bot) -> None:
        self.timeline.append(f"disconnect:{bot.self_id}")


def _gateway(adapter: _FakeAdapter, client: ClientConfig) -> Gateway:
    return Gateway(cast("Adapter", cast("object", adapter)), client)


def _hello(heartbeat_interval_ms: int = 60_000) -> JsonObject:
    return {
        "op": "HELLO",
        "d": {"heartbeat_interval_ms": heartbeat_interval_ms},
    }


def _ready() -> JsonObject:
    timestamp = "2026-08-29T00:00:00Z"
    return {
        "op": "READY",
        "d": {
            "session_id": "session-1",
            "user": {
                "id": "bot-1",
                "username": "test-bot",
                "is_bot": True,
                "created_at": timestamp,
                "updated_at": timestamp,
            },
            "guilds": [
                {
                    "guild": {
                        "id": "guild-1",
                        "name": "NewtSpeak",
                        "owner_user_id": "owner-1",
                        "created_at": timestamp,
                        "updated_at": timestamp,
                    },
                    "member": {
                        "id": "member-bot",
                        "guild_id": "guild-1",
                        "user_id": "bot-1",
                        "created_at": timestamp,
                        "role_ids": ["role-1"],
                    },
                }
            ],
        },
    }


def _dispatch(sequence: int) -> JsonObject:
    return {
        "op": "DISPATCH",
        "t": "MESSAGE_DELETE",
        "s": sequence,
        "d": {
            "id": f"message-{sequence}",
            "guild_id": "guild-1",
            "channel_id": "channel-1",
        },
    }


def _sent_payload(frame: GatewayFrame) -> JsonObject:
    assert isinstance(frame.d, dict)
    return frame.d


async def test_gateway_identifies_heartbeats_and_dispatches(
    client_config: ClientConfig,
) -> None:
    websocket = _FakeWebSocket(
        _hello(1),
        _ready(),
        _WaitForSent(GatewayOpcode.HEARTBEAT, anyio.Event()),
        {"op": "HEARTBEAT_ACK"},
        _dispatch(1),
        WebSocketClosed(1000, "done"),
    )
    adapter = _FakeAdapter(websocket)
    gateway = _gateway(adapter, client_config)

    with pytest.raises(WebSocketClosed, match="done"):
        await gateway._run_socket()

    assert websocket.sent_frames[0].op == GatewayOpcode.IDENTIFY
    assert _sent_payload(websocket.sent_frames[0]) == {"token": client_config.token_value}
    assert any(frame.op == GatewayOpcode.HEARTBEAT for frame in websocket.sent_frames)
    assert isinstance(adapter.requests[0].timeout, Timeout)
    assert adapter.requests[0].timeout.total is None
    assert adapter.requests[0].timeout.connect is None
    assert adapter.requests[0].timeout.read is None
    assert adapter.requests[0].timeout.close == float(client_config.gateway_timeout)
    assert adapter.dispatches == [
        (
            "MESSAGE_DELETE",
            {
                "id": "message-1",
                "guild_id": "guild-1",
                "channel_id": "channel-1",
            },
            1,
        )
    ]
    assert adapter.timeline == [
        "connect:bot-1",
        "dispatch:1",
        "disconnect:bot-1",
    ]


async def test_gateway_buffers_resume_replay_until_resumed(
    client_config: ClientConfig,
) -> None:
    initial = _FakeWebSocket(
        _hello(),
        _ready(),
        _dispatch(1),
        WebSocketClosed(1001, "reconnect"),
    )
    resumed = _FakeWebSocket(
        _hello(),
        _dispatch(2),
        {"op": "RESUMED"},
        WebSocketClosed(1000, "done"),
    )
    adapter = _FakeAdapter(initial, resumed)
    gateway = _gateway(adapter, client_config)

    with pytest.raises(WebSocketClosed):
        await gateway._run_socket()
    with pytest.raises(WebSocketClosed):
        await gateway._run_socket()

    assert resumed.sent_frames[0].op == GatewayOpcode.RESUME
    assert _sent_payload(resumed.sent_frames[0]) == {
        "token": client_config.token_value,
        "session_id": "session-1",
        "last_seq": 1,
    }
    assert [dispatch[2] for dispatch in adapter.dispatches] == [1, 2]
    assert adapter.role_maps[0] is adapter.role_maps[1]
    assert adapter.role_maps[1] == {"guild-1": {"role-1"}}
    assert adapter.timeline == [
        "connect:bot-1",
        "dispatch:1",
        "disconnect:bot-1",
        "connect:bot-1",
        "dispatch:2",
        "disconnect:bot-1",
    ]


async def test_gateway_invalid_session_falls_back_and_terminal_close_stops(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    initial = _FakeWebSocket(
        _hello(),
        _ready(),
        WebSocketClosed(1001, "reconnect"),
    )
    rejected_resume = _FakeWebSocket(
        _hello(),
        WebSocketClosed(4009, "invalid session"),
    )
    fresh_identify = _FakeWebSocket(
        _hello(),
        WebSocketClosed(4003, "bad credential"),
    )
    adapter = _FakeAdapter(initial, rejected_resume, fresh_identify)
    gateway = _gateway(adapter, client_config)
    monkeypatch.setattr(
        gateway_module,
        "_INITIAL_RECONNECT_DELAY_SECONDS",
        0.0,
    )

    await gateway.run()

    assert initial.sent_frames[0].op == GatewayOpcode.IDENTIFY
    assert rejected_resume.sent_frames[0].op == GatewayOpcode.RESUME
    assert fresh_identify.sent_frames[0].op == GatewayOpcode.IDENTIFY


async def test_gateway_session_replaced_is_terminal(
    client_config: ClientConfig,
) -> None:
    replaced = _FakeWebSocket(
        _hello(),
        _ready(),
        WebSocketClosed(4006, "session replaced"),
    )
    adapter = _FakeAdapter(replaced)

    await _gateway(adapter, client_config).run()

    assert len(adapter.requests) == 1
    assert adapter.timeline == ["connect:bot-1", "disconnect:bot-1"]


async def test_gateway_heartbeat_send_failure_ends_blocked_receive(
    client_config: ClientConfig,
) -> None:
    websocket = _HeartbeatSendFailureWebSocket(_hello(1), _ready())
    adapter = _FakeAdapter(websocket)

    with anyio.fail_after(1), pytest.raises(gateway_module._SocketSendError):
        await _gateway(adapter, client_config)._run_socket()

    assert adapter.timeline == ["connect:bot-1", "disconnect:bot-1"]


async def test_gateway_heartbeat_close_failure_ends_blocked_receive(
    client_config: ClientConfig,
) -> None:
    websocket = _HeartbeatCloseFailureWebSocket(_hello(1), _ready())
    adapter = _FakeAdapter(websocket)

    with anyio.fail_after(1), pytest.raises(gateway_module._SocketSendError):
        await _gateway(adapter, client_config)._run_socket()

    assert adapter.timeline == ["connect:bot-1", "disconnect:bot-1"]


async def test_gateway_retries_websocket_handshake_failure(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    terminal = _FakeWebSocket(
        _hello(),
        WebSocketClosed(4003, "bad credential"),
    )
    adapter = _FakeAdapter(RuntimeError("proxy handshake failed"), terminal)
    gateway = _gateway(adapter, client_config)
    monkeypatch.setattr(
        gateway_module,
        "_INITIAL_RECONNECT_DELAY_SECONDS",
        0.0,
    )

    await gateway.run()

    assert len(adapter.requests) == 2
    assert terminal.sent_frames[0].op == GatewayOpcode.IDENTIFY


async def test_gateway_bounds_websocket_handshake(
    client_config: ClientConfig,
) -> None:
    client = client_config.model_copy(update={"gateway_timeout": 0.01})
    adapter = _FakeAdapter(_BlockConnect())

    with anyio.fail_after(1), pytest.raises(gateway_module._SocketConnectError):
        await _gateway(adapter, client)._run_socket()

    assert len(adapter.requests) == 1


async def test_gateway_retries_asyncio_receive_timeout(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    timed_out = _FakeWebSocket(
        _hello(),
        _ready(),
        TimeoutError(),
    )
    terminal = _FakeWebSocket(
        _hello(),
        WebSocketClosed(4003, "bad credential"),
    )
    adapter = _FakeAdapter(timed_out, terminal)
    gateway = _gateway(adapter, client_config)
    monkeypatch.setattr(
        gateway_module,
        "_INITIAL_RECONNECT_DELAY_SECONDS",
        0.0,
    )

    await gateway.run()

    assert len(adapter.requests) == 2
    assert timed_out.sent_frames[0].op == GatewayOpcode.IDENTIFY
    assert terminal.sent_frames[0].op == GatewayOpcode.RESUME
    assert _sent_payload(terminal.sent_frames[0]) == {
        "token": client_config.token_value,
        "session_id": "session-1",
        "last_seq": 0,
    }


async def test_gateway_initial_presence(client_config: ClientConfig) -> None:
    websocket = _FakeWebSocket(_hello(), WebSocketClosed(4003, "stop"))
    client = client_config.model_copy(update={"status": "idle", "custom_text": "away"})
    await _gateway(_FakeAdapter(websocket), client).run()
    assert _sent_payload(websocket.sent_frames[0]) == {
        "token": client.token_value,
        "status": "idle",
        "custom_text": "away",
    }


async def test_duplicate_bot_leaves_original_connected(
    client_config: ClientConfig, monkeypatch: pytest.MonkeyPatch
) -> None:

    adapter = Adapter(nonebot.get_driver())
    original = Bot(adapter, "bot-1", client_config)
    adapter.bot_connect(original)
    try:
        socket = _FakeWebSocket(_hello(), _ready())
        monkeypatch.setattr(adapter, "websocket", _FakeAdapter(socket).websocket)
        with anyio.fail_after(1):
            await Gateway(adapter, client_config).run()
        assert adapter.driver.bots["bot-1"] is original
    finally:
        adapter.bot_disconnect(original)


@pytest.mark.parametrize(
    "frames",
    [
        pytest.param([_ready()], id="missing-hello"),
        pytest.param([{"op": "HELLO", "d": {}}], id="missing-interval"),
        pytest.param([_hello(0)], id="zero-interval"),
        pytest.param([_hello(-1)], id="negative-interval"),
        pytest.param([_hello(), {"op": 3}], id="non-string-op"),
        pytest.param([_hello(), {"op": "READY", "s": []}], id="invalid-frame"),
        pytest.param([_hello(), {"op": "READY", "d": {}}], id="invalid-ready"),
        pytest.param([_hello(), _ready(), _ready()], id="duplicate-ready"),
        pytest.param([_hello(), {"op": "RESUMED"}], id="unsolicited-resume"),
        pytest.param([_hello(), _dispatch(1)], id="premature-dispatch"),
        pytest.param([_hello(), _hello()], id="second-hello"),
        pytest.param([_hello(), {"op": "HEARTBEAT_ACK", "d": {}}], id="ack-with-data"),
        pytest.param([_hello(), _ready(), _dispatch(0)], id="non-positive-sequence"),
        pytest.param([_hello(), _ready(), {**_dispatch(1), "t": ""}], id="empty-event"),
        pytest.param([_hello(), _ready(), {**_dispatch(1), "d": []}], id="invalid-body"),
    ],
)
async def test_reject_invalid_handshake_and_dispatch(
    client_config: ClientConfig, frames: list[JsonObject]
) -> None:
    adapter = _FakeAdapter(_FakeWebSocket(*frames))
    gateway = _gateway(adapter, client_config)
    with pytest.raises(gateway_module._GatewayProtocolError):
        await gateway._run_socket()
    assert adapter.dispatches == []
    expected = ["connect:bot-1", "disconnect:bot-1"] if _ready() in frames[1:] else []
    assert adapter.timeline == expected


async def test_bad_json_reconnects_and_future_frames_do_not_break_dispatch(
    client_config: ClientConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    class BrokenSocket(_FakeWebSocket):
        @override
        async def receive_text(self) -> str:
            return '{"op":'

    good = _FakeWebSocket(
        _hello(),
        {"op": "FUTURE_OPCODE"},
        _ready(),
        {"op": "PRESENCE"},
        _dispatch(1),
        WebSocketClosed(4010, "revoked"),
    )
    adapter = _FakeAdapter(BrokenSocket(), good)
    monkeypatch.setattr(gateway_module, "_INITIAL_RECONNECT_DELAY_SECONDS", 0.0)
    with anyio.fail_after(2):
        await _gateway(adapter, client_config).run()
    assert len(adapter.requests) == 2
    assert adapter.timeline == ["connect:bot-1", "dispatch:1", "disconnect:bot-1"]


@pytest.mark.parametrize("bad_sequence", [1, 3], ids=["duplicate", "gap"])
async def test_sequence_error_then_invalid_session_discards_buffer_and_reidentifies(
    client_config: ClientConfig, monkeypatch: pytest.MonkeyPatch, bad_sequence: int
) -> None:
    first = _FakeWebSocket(_hello(), _ready(), _dispatch(1), _dispatch(bad_sequence))
    retry = _FakeWebSocket(_hello(), _dispatch(2), {"op": "INVALID_SESSION"})
    fresh = _FakeWebSocket(_hello(), _ready(), _dispatch(1), WebSocketClosed(4003, "stop"))
    adapter = _FakeAdapter(first, retry, fresh)
    monkeypatch.setattr(gateway_module, "_INITIAL_RECONNECT_DELAY_SECONDS", 0.0)
    with anyio.fail_after(2):
        await _gateway(adapter, client_config).run()
    assert retry.sent_frames[0].op == GatewayOpcode.RESUME
    assert _sent_payload(retry.sent_frames[0])["last_seq"] == 1
    assert fresh.sent_frames[0].op == GatewayOpcode.IDENTIFY
    assert [seq for _, _, seq in adapter.dispatches] == [1, 1]


@pytest.mark.parametrize(
    ("elapsed", "expected"), [(59.99, GatewayOpcode.RESUME), (60, GatewayOpcode.IDENTIFY)]
)
async def test_session_expiry_boundary(
    client_config: ClientConfig,
    monkeypatch: pytest.MonkeyPatch,
    elapsed: float,
    expected: GatewayOpcode,
) -> None:
    first = _FakeWebSocket(_hello(), _ready(), _dispatch(1))
    retry = _FakeWebSocket(_hello(), WebSocketClosed(4003, "stop"))
    gateway = _gateway(_FakeAdapter(first, retry), client_config)
    now = 100.0
    monkeypatch.setattr(anyio, "current_time", lambda: now)
    with pytest.raises(WebSocketClosed):
        await gateway._run_socket()
    now += elapsed
    with anyio.fail_after(2):
        await gateway.run()
    assert retry.sent_frames[0].op == expected
    payload = _sent_payload(retry.sent_frames[0])
    if expected == GatewayOpcode.RESUME:
        assert payload["last_seq"] == 1
        assert payload["session_id"] == "session-1"
    else:
        assert payload == {"token": client_config.token_value}


async def test_missing_heartbeat_ack_closes_socket(client_config: ClientConfig) -> None:
    peer = _SilentPeer(_hello(1), _ready())
    adapter = _FakeAdapter(peer)
    with (
        anyio.fail_after(1),
        pytest.raises(gateway_module._ReconnectError, match="acknowledgement"),
    ):
        await _gateway(adapter, client_config)._run_socket()
    assert peer.close_calls == [(4000, "heartbeat acknowledgement timeout")]
    assert [f.op for f in peer.sent_frames] == [GatewayOpcode.IDENTIFY, GatewayOpcode.HEARTBEAT]
    assert adapter.timeline[-1] == "disconnect:bot-1"


async def test_send_preserves_terminal_close_code(client_config: ClientConfig) -> None:
    class Revoked(_FakeWebSocket):
        @override
        async def send_text(self, data: str) -> None:
            raise WebSocketClosed(4010, "revoked")

    adapter = _FakeAdapter(Revoked(_hello()))
    with anyio.fail_after(2):
        await _gateway(adapter, client_config).run()
    assert len(adapter.requests) == 1
    assert adapter.timeline == []


async def test_adapter_dispatches_replay_and_ignores_stale_disconnect(
    client_config: ClientConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = type(nonebot.get_driver())(Env(_env_file=()), nonebot.get_driver().config)
    adapter = Adapter(driver)
    initial = _FakeWebSocket(_hello(), _ready(), WebSocketClosed(1001, "retry"))
    resumed = _SilentPeer(_hello(), _dispatch(1), {"op": "RESUMED"})
    monkeypatch.setattr(adapter, "websocket", _FakeAdapter(initial, resumed).websocket)
    monkeypatch.setattr(gateway_module, "_INITIAL_RECONNECT_DELAY_SECONDS", 0.0)
    adapter.gateways = [Gateway(adapter, client_config)]
    connections: list[Bot] = []
    dispatched: list[Event] = []
    delivered = anyio.Event()
    connect = adapter.bot_connect

    def record(bot: Bot) -> None:
        connections.append(bot)
        connect(bot)

    async def capture(bot: Bot, event: Event) -> None:
        assert bot is connections[-1]
        dispatched.append(event)
        delivered.set()

    monkeypatch.setattr(adapter, "bot_connect", record)
    monkeypatch.setattr("nonebot.adapters.newtspeak.bot.handle_event", capture)
    with anyio.fail_after(2):
        async with driver._lifespan:
            await delivered.wait()
            old, current = connections
            assert old is not current
            adapter._gateway_disconnect(old)
            assert driver.bots["bot-1"] is current
            assert current._role_ids_by_guild == {"guild-1": {"role-1"}}
            assert [(e.event_type, e.sequence) for e in dispatched] == [("MESSAGE_DELETE", 1)]
    assert driver.bots == {}
    assert adapter.bots == {}


async def test_failed_registration_is_not_misclassified_as_duplicate(
    client_config: ClientConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    adapter = Adapter(nonebot.get_driver())
    socket = _FakeWebSocket(_hello(), _ready())
    monkeypatch.setattr(adapter, "websocket", _FakeAdapter(socket).websocket)

    def fail(bot: Bot) -> None:
        raise RuntimeError("driver not ready")

    monkeypatch.setattr(adapter, "bot_connect", fail)
    with pytest.raises(RuntimeError, match="driver not ready"):
        await Gateway(adapter, client_config)._run_socket()
    assert not adapter.bots


async def test_late_dispatch_before_resume_cannot_advance_sequence(
    client_config: ClientConfig,
) -> None:
    adapter = _FakeAdapter(_FakeWebSocket(_hello(), _ready(), _dispatch(1)))
    gateway = _gateway(adapter, client_config)
    with pytest.raises(WebSocketClosed):
        await gateway._run_socket()
    with pytest.raises(gateway_module._GatewayProtocolError):
        await gateway._dispatch(GatewayFrame.model_validate(_dispatch(2)))
    assert gateway._last_seq == 1
    assert not gateway._pending_dispatches


async def test_receive_loop_completion_cancels_heartbeat(
    client_config: ClientConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A clean stop before READY must cancel the heartbeat without disconnecting a bot.
    adapter = _FakeAdapter(_FakeWebSocket(_hello()))
    gateway = _gateway(adapter, client_config)
    started = anyio.Event()
    stopped = anyio.Event()

    async def receive(socket: WebSocket) -> None:
        await started.wait()

    async def heartbeat(socket: WebSocket, interval: float) -> None:
        try:
            started.set()
            await anyio.sleep_forever()
        finally:
            stopped.set()

    monkeypatch.setattr(gateway, "_receive_loop", receive)
    monkeypatch.setattr(gateway, "_heartbeat_loop", heartbeat)
    with anyio.fail_after(1):
        await gateway._run_socket()
    assert stopped.is_set()
    assert not adapter.timeline
