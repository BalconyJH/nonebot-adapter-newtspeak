"""Opt-in identity check for a dedicated NewtSpeak test bot."""

import os
from typing import override

import anyio
import pytest

import nonebot
from nonebot.adapters import Bot as BaseBot
from nonebot.adapters.newtspeak import Adapter, Bot
from nonebot.adapters.newtspeak.config import ClientConfig
from nonebot.adapters.newtspeak.gateway import Gateway


@pytest.mark.skipif(
    not os.getenv("NEWTSPEAK_TEST_URL", "") or not os.getenv("NEWTSPEAK_TEST_TOKEN", ""),
    reason="requires a dedicated NewtSpeak bot",
)
async def test_gateway_and_rest_identity() -> None:
    client = ClientConfig.model_validate(
        {
            "base_url": os.environ["NEWTSPEAK_TEST_URL"],
            "token": os.environ["NEWTSPEAK_TEST_TOKEN"],
        }
    )
    connected = anyio.Event()

    class LiveAdapter(Adapter):
        @override
        def bot_connect(self, bot: BaseBot) -> None:
            super().bot_connect(bot)
            connected.set()

    adapter = LiveAdapter(nonebot.get_driver())
    gateway = Gateway(adapter, client)
    with anyio.fail_after(45):
        async with anyio.create_task_group() as tasks:
            tasks.start_soon(gateway._run_socket)
            await connected.wait()
            bot = next(iter(adapter.bots.values()))
            assert isinstance(bot, Bot)
            profile = await bot.get_current_bot()
            assert profile.user.id == profile.bot.user_id == bot.self_id
            tasks.cancel_scope.cancel()
    assert not adapter.bots
