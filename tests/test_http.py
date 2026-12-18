"""Test the wire format through Bot.call_api without contacting a server."""

from collections import deque
import json
from pathlib import Path
from typing import cast

from nonebot.config import Env
from nonebot.drivers import Request, Response, httpx, none
from pydantic import TypeAdapter, ValidationError
import pytest

import nonebot
from nonebot.adapters import Bot as BaseBot
from nonebot.adapters.newtspeak import Adapter, Bot, MessageSegment
from nonebot.adapters.newtspeak.api import api_method, get_api_handler
from nonebot.adapters.newtspeak.config import ClientConfig
from nonebot.adapters.newtspeak.event import InteractionCreateEvent, MessageEvent, parse_event
from nonebot.adapters.newtspeak.exception import (
    ActionFailed,
    ApiNotAvailable,
    NetworkError,
    RateLimitException,
    UnauthorizedException,
    UnsupportedMessageSegment,
)
from nonebot.adapters.newtspeak.model.api import CreateChannel, Overwrite
from nonebot.adapters.newtspeak.model.common import MessagePayload
from nonebot.adapters.newtspeak.model.resource import UpdateGuild


class Transport:
    def __init__(self, client: ClientConfig, monkeypatch: pytest.MonkeyPatch) -> None:
        adapter = Adapter(nonebot.get_driver())
        self.bot = Bot(adapter, "bot-1", client)
        self.requests: list[Request] = []
        self.responses: deque[Response] = deque()
        monkeypatch.setattr(adapter, "request", self.request)

    def reply(self, *payloads: object) -> None:
        self.responses.extend(Response(200, content=json.dumps(payload)) for payload in payloads)

    async def request(self, request: Request) -> Response:
        self.requests.append(request)
        return self.responses.popleft()


@pytest.fixture
def http(client_config: ClientConfig, monkeypatch: pytest.MonkeyPatch) -> Transport:
    return Transport(client_config, monkeypatch)


def test_missing_driver_capabilities() -> None:
    env = Env(_env_file=())
    config = nonebot.get_driver().config
    with pytest.raises(TypeError, match="HTTP client"):
        Adapter(none.Driver(env, config))
    with pytest.raises(TypeError, match="WebSocket client"):
        Adapter(httpx.Driver(env, config))


async def test_foreign_objects_rejected_before_api_dispatch(http: Transport) -> None:
    adapter = http.bot.newtspeak_adapter
    with pytest.raises(TypeError, match="Expected NewtSpeak Adapter"):
        Bot(cast(Adapter, object()), "bad", http.bot.client)
    with pytest.raises(TypeError, match="Expected NewtSpeak Bot"):
        await adapter._call_api(cast(BaseBot, object()), "get_message")
    with pytest.raises(ApiNotAvailable) as missing:
        await http.bot.call_api("not_registered")
    assert "not_registered" in repr(missing.value)
    assert not hasattr(http.bot, "not_registered")
    with pytest.raises(AttributeError):
        _ = http.bot.not_registered
    assert not http.requests


def test_invalid_registration_cannot_replace_an_api() -> None:
    original = get_api_handler("get_message")
    with pytest.raises(RuntimeError, match=r"Duplicate.*get_message"):
        api_method(Bot.get_message)
    assert get_api_handler("get_message") is original

    class Unnamed:
        async def __call__(self, bot: Bot) -> str:
            return bot.self_id

    with pytest.raises(TypeError, match="named functions"):
        api_method(Unnamed())


@pytest.mark.parametrize(
    ("content", "retry"),
    [
        (b"", None),
        (b'["offline"]', None),
        (b'{"error":"denied","retry_after":"soon"}', None),
        (b'{"error":{"message":[],"code":123},"retry_after":0}', 0.0),
    ],
)
def test_error_fallback_when_headers_or_body_are_malformed(
    content: bytes, retry: float | None
) -> None:
    response = Response(429, content=content, headers={"Retry-After": "invalid"})
    with pytest.raises(RateLimitException) as caught:
        Adapter._decode_response(response)
    error = caught.value
    assert isinstance(error, ActionFailed)
    assert (error.status_code, error.code, error.message) == (429, None, "HTTP 429")
    assert error.retry_after == retry
    assert ("retry_after=" in repr(error)) == (retry is not None)


def test_unauthorized_response_raises_unauthorized_exception() -> None:
    response = Response(
        401,
        content=b'{"error":{"code":"UNAUTHORIZED","message":"invalid token"}}',
    )
    with pytest.raises(UnauthorizedException) as caught:
        Adapter._decode_response(response)
    error = caught.value
    assert isinstance(error, ActionFailed)
    assert (error.status_code, error.code, error.message) == (401, "UNAUTHORIZED", "invalid token")


async def test_transport_errors_preserve_cause_and_do_not_retry_writes(
    http: Transport, monkeypatch: pytest.MonkeyPatch
) -> None:
    requests: list[Request] = []
    failure = TimeoutError("write timed out")

    async def fail(request: Request) -> Response:
        requests.append(request)
        raise failure

    monkeypatch.setattr(http.bot.newtspeak_adapter, "request", fail)
    with pytest.raises(NetworkError, match="POST /bot-api/v1/channels/c/messages") as caught:
        await http.bot.send_message("c", "once")
    assert caught.value.__cause__ is failure
    assert http.bot.client.token_value not in repr(caught.value)
    assert len(requests) == 1


async def test_malformed_json_and_wrong_response_models(http: Transport) -> None:
    http.responses.append(Response(502, content=b"<html>Bad Gateway</html>"))
    http.reply({}, {}, {})
    bot = http.bot
    with pytest.raises(NetworkError, match="502 returned invalid JSON") as malformed:
        await bot.request("GET", "/health")
    with pytest.raises(NetworkError, match="GET /channels/c/messages/m") as invalid:
        await bot.get_message("c", "m")
    with pytest.raises(NetworkError, match="POST /file") as upload:
        await bot.newtspeak_adapter.upload_api(
            bot.client, "POST", "/file", b"x", filename="x", response_type=TypeAdapter(int)
        )
    with pytest.raises(NetworkError, match="Invalid upload response") as put:
        await bot.newtspeak_adapter.upload_content(
            bot.client, "/file", b"x", response_type=TypeAdapter(int)
        )
    for error in (malformed, invalid, upload, put):
        assert isinstance(error.value.__cause__, ValidationError)


async def test_raw_api_and_multipart_preserve_fields(http: Transport, tmp_path: Path) -> None:
    bot = http.bot
    http.reply([1, None], {"size": 0})
    assert await bot.request("POST", "/future", query={"limit": 0}, body={"items": []}) == [1, None]
    path = tmp_path / "empty.txt"
    path.write_bytes(b"")
    assert await bot.upload_path(
        "POST", "/file", path, fields={"count": "0"}, content_type="text/plain"
    ) == {"size": 0}
    raw, upload = http.requests
    for req in (raw, upload):
        assert req.headers["Authorization"] == f"Bot {bot.client.token_value}"
        assert req.headers["Accept"] == "application/json"
    assert raw.json == {"items": []}
    assert dict(raw.url.query) == {"limit": "0"}
    assert upload.files == [("file", ("empty.txt", b"", "text/plain"))]
    assert upload.data == {"count": "0"}
    with pytest.raises(FileNotFoundError):
        await bot.upload_path("POST", "/file", tmp_path / "absent")
    assert len(http.requests) == 2


@pytest.mark.parametrize(
    ("url", "authenticated"),
    [
        ("https://NEWTSPEAK.example:443/file", True),
        ("//newtspeak.example:8443/file", False),
        ("http://newtspeak.example/file", False),
        ("https://newtspeak.example.other.test/file", False),
    ],
)
async def test_upload_origin_checks_scheme_host_and_port(
    http: Transport, url: str, authenticated: bool
) -> None:
    http.reply(0)
    bot = http.bot
    result = await bot.newtspeak_adapter.upload_content(
        bot.client, url, b"", response_type=TypeAdapter(int)
    )
    assert result == 0
    assert ("Authorization" in http.requests[0].headers) is authenticated


async def test_optional_filters_preserve_zero_and_false(http: Transport) -> None:
    bot = http.bot
    http.reply([], [], {"has_more": False}, {}, {}, {}, {})
    assert await bot.get_restrictions("g") == []
    assert await bot.get_restrictions("g", active=False) == []
    assert not (await bot.get_audit_logs("g")).has_more
    assert await bot.get_messages("c") == []
    assert await bot.get_messages("c", before="m", limit=0) == []
    assert await bot.search_messages("a + b") == []
    assert await bot.search_messages("字", guild_id="g", channel_id="c", limit=1) == []
    http.reply({})
    assert await bot.get_messages("c", after="m") == []
    assert [dict(req.url.query) for req in http.requests] == [
        {},
        {"active": "false"},
        {},
        {},
        {"before": "m", "limit": "0"},
        {"q": "a + b"},
        {"q": "字", "guild_id": "g", "channel_id": "c", "limit": "1"},
        {"after": "m"},
    ]


async def test_invite_defaults_are_distinct_from_zero(http: Transport) -> None:
    record = {
        "id": "i",
        "guild_id": "g",
        "code": "invite",
        "created_by": "bot-1",
        "expires_at": None,
        "max_uses": 0,
        "uses": 0,
        "created_at": "2026-01-01T00:00:00Z",
    }
    http.reply(record, record)
    await http.bot.create_invite("g")
    await http.bot.create_invite("g", ttl_seconds=0, max_uses=0)
    assert [req.json for req in http.requests] == [{}, {"ttl_seconds": 0, "max_uses": 0}]


async def test_message_routing_and_explicit_empty_edit(
    http: Transport, message_payload: MessagePayload
) -> None:
    bot = http.bot
    data = message_payload.model_dump(mode="json")
    event = parse_event("MESSAGE_CREATE", data, bot.self_id, 1)
    assert isinstance(event, MessageEvent)
    http.reply(data, data, data, data)
    assert (await bot.send(event, "answer", reply=True)).model_dump(mode="json") == data
    await bot.send_ephemeral("c", "recipient", "secret")
    await bot.edit_message("c", "m", content="")
    await bot.send_card("c", {"title": "Title"})
    reply, private, edit, card = http.requests
    assert reply.json["reply_to_id"] == message_payload.id
    assert private.json["visible_to_user_ids"] == ["recipient"]
    assert edit.json == {"content": ""}
    assert card.json["card"]["title"] == "Title"


async def test_invalid_messages_never_reach_driver(http: Transport) -> None:
    bot = http.bot
    notice = parse_event("FUTURE", {}, bot.self_id, 1)
    with pytest.raises(TypeError, match="Cannot send to FUTURE"):
        await bot.send(notice, "text")
    with pytest.raises(TypeError, match="Cannot send bytes"):
        await bot.send(notice, cast(str, cast(object, b"bytes")))
    with pytest.raises(ValueError, match="different reply target"):
        await bot.send_message("c", MessageSegment.reply("first"), reply_to_id="second")
    with pytest.raises(ValueError, match="at least one"):
        await bot.edit_message("c", "m")
    assert not http.requests


async def test_reaction_escape_and_empty_responses(http: Transport) -> None:
    emoji = "a/b?#"
    http.reply(None, None, {"emoji": emoji}, None, None)
    await http.bot.add_reaction("c", "m", emoji)
    await http.bot.remove_reaction("c", "m", emoji)
    assert await http.bot.get_reaction_users("c", "m", emoji) == []
    await http.bot.delete_message("c", "m")
    await http.bot.send_typing("c")
    path = "/bot-api/v1/channels/c/messages/m"
    reaction = path + "/reactions/a%2Fb%3F%23"
    assert [(r.method, r.url.raw_path) for r in http.requests] == [
        ("PUT", reaction + "/@me"),
        ("DELETE", reaction + "/@me"),
        ("GET", reaction),
        ("DELETE", path),
        ("POST", "/bot-api/v1/channels/c/typing"),
    ]


async def test_stream_end_is_idempotent_and_append_after_end_is_rejected(
    http: Transport, message_payload: MessagePayload
) -> None:
    http.reply(message_payload.model_dump(mode="json"), message_payload.model_dump(mode="json"))
    async with await http.bot.start_message_stream("c", nonce="fixed") as stream:
        result = await stream.end()
        assert await stream.end(content="ignored") is result
    with pytest.raises(RuntimeError, match="already ended"):
        await stream.append("late")
    assert [r.json for r in http.requests] == [{"content": "", "nonce": "fixed"}, {}]


async def test_interaction_rejects_unsupported_payloads_before_callback(
    http: Transport, message_payload: MessagePayload
) -> None:
    event = parse_event(
        "INTERACTION_CREATE",
        {
            "id": "click",
            "token": "callback",
            "guild_id": "g",
            "channel_id": "c",
            "message_id": "m",
            "custom_id": "approve",
            "member": {"user_id": "member", "username": "alex"},
            "expires_at": "2026-01-01T00:00:00Z",
        },
        http.bot.self_id,
        1,
    )
    assert isinstance(event, InteractionCreateEvent)
    assert event.get_session_id() == "guild:g:channel:c:user:member"
    assert event.get_user_id() == "member"
    for segment in (
        MessageSegment.reply("m"),
        MessageSegment.attachment("file"),
        MessageSegment.sticker("s"),
    ):
        with pytest.raises(UnsupportedMessageSegment) as caught:
            await http.bot.send(event, segment)
        assert caught.value.segment_type == "interaction"
        assert "text and one card" in repr(caught.value)
    assert not http.requests
    http.reply({"status": "ACKED"})
    assert (await http.bot.acknowledge_interaction(event)).status == "ACKED"
    assert http.requests[0].json == {"type": "ack", "token": "callback"}
    http.reply(message_payload.model_dump(mode="json"))
    await http.bot.update_interaction_message(event, content="")
    assert http.requests[-1].json == {
        "type": "update_message",
        "token": "callback",
        "content": "",
        "card": None,
    }


async def test_empty_server_collections(http: Transport) -> None:
    bot = http.bot
    http.reply({"guilds": []}, {"channels": []}, {"members": []}, [], [], [])
    assert await bot.get_guilds() == []
    assert await bot.get_channels("g") == []
    assert await bot.get_members("g") == []
    assert await bot.get_roles("g") == []
    assert await bot.get_invites("g") == []
    assert await bot.get_bans("g") == []
    assert [r.url.path for r in http.requests] == [
        "/bot-api/v1/guilds",
        *(
            f"/bot-api/v1/guilds/g/{resource}"
            for resource in ("channels", "members", "roles", "invites", "bans")
        ),
    ]


async def test_channel_permissions_preserve_bitmask_and_target_type(http: Transport) -> None:
    bot = http.bot
    mask = str(2**63)
    http.reply(
        {"guild_id": "g", "permissions": mask},
        {"guild_id": "g", "channel_id": "c", "permissions": 0, "locked": True},
    )
    assert (await bot.get_permissions("g")).permissions == mask
    access = await bot.get_channel_permissions("g", "c")
    assert access.locked is True and access.permissions == 0
    stamp = "2026-01-01T00:00:00Z"
    http.reply(
        {
            "id": "o",
            "target_id": "t",
            "type": "ROLE",
            "channel_id": "c",
            "deny": 4,
            "created_at": stamp,
            "updated_at": stamp,
        },
        None,
        None,
    )
    result = await bot.set_channel_overwrite("g", "c", "t", Overwrite(type="ROLE", deny=4))
    assert (result.allow, result.deny) == (0, 4)
    await bot.delete_channel_overwrite("g", "c", "t", overwrite_type="ROLE")
    await bot.delete_channel_overwrite("g", "c", "t")
    put, typed, untyped = http.requests[-3:]
    assert put.json == {"type": "ROLE", "deny": 4}
    assert (
        typed.url.path
        == untyped.url.path
        == put.url.path
        == "/bot-api/v1/guilds/g/channels/c/overwrites/t"
    )
    assert dict(typed.url.query) == {"type": "ROLE"}
    assert not untyped.url.query


async def test_ban_reason_omitted_vs_cleared(http: Transport) -> None:
    ban = {
        "id": "ban",
        "guild_id": "g",
        "user_id": "u",
        "created_by": "bot-1",
        "created_at": "2026-01-01T00:00:00Z",
    }
    http.reply(ban, ban, None)
    await http.bot.ban_user("g", "u")
    await http.bot.ban_user("g", "u", reason="")
    await http.bot.unban_user("g", "u")
    assert [(r.method, r.json) for r in http.requests] == [
        ("PUT", {}),
        ("PUT", {"reason": ""}),
        ("DELETE", None),
    ]
    assert all(r.url.path == "/bot-api/v1/guilds/g/bans/u" for r in http.requests)


@pytest.mark.parametrize(
    ("api", "params", "method", "path"),
    [
        ("get_current_bot", {}, "GET", "/me"),
        ("get_role", {"guild_id": "g", "role_id": "r"}, "GET", "/guilds/g/roles/r"),
        ("get_member", {"guild_id": "g", "member_id": "m"}, "GET", "/guilds/g/members/m"),
        (
            "update_guild",
            {"guild_id": "g", "update": UpdateGuild(default_channel_id=None)},
            "PATCH",
            "/guilds/g",
        ),
        (
            "create_channel",
            {"guild_id": "g", "channel": CreateChannel(name="dev", type="TEXT")},
            "POST",
            "/guilds/g/channels",
        ),
        ("delete_channel", {"channel_id": "c"}, "DELETE", "/channels/c"),
        ("leave_guild", {"guild_id": "g"}, "DELETE", "/guilds/g/members/@me"),
        ("kick_member", {"guild_id": "g", "member_id": "m"}, "DELETE", "/guilds/g/members/m"),
        ("delete_invite", {"code": "abc"}, "DELETE", "/invites/abc"),
        ("delete_role", {"guild_id": "g", "role_id": "r"}, "DELETE", "/guilds/g/roles/r"),
        (
            "add_member_role",
            {"guild_id": "g", "member_id": "m", "role_id": "r"},
            "PUT",
            "/guilds/g/members/m/roles/r",
        ),
        (
            "remove_member_role",
            {"guild_id": "g", "member_id": "m", "role_id": "r"},
            "DELETE",
            "/guilds/g/members/m/roles/r",
        ),
    ],
)
async def test_forbidden_resource_calls_keep_error_details_without_retry(
    http: Transport, api: str, params: dict[str, object], method: str, path: str
) -> None:
    http.responses.append(
        Response(403, content=b'{"error":{"code":"FORBIDDEN","message":"no access"}}')
    )
    with pytest.raises(ActionFailed) as denied:
        await http.bot.call_api(api, **params)
    assert (denied.value.status_code, denied.value.code, denied.value.message) == (
        403,
        "FORBIDDEN",
        "no access",
    )
    [request] = http.requests
    assert (request.method, request.url.path) == (method, f"/bot-api/v1{path}")
