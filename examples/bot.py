from pathlib import Path

import nonebot
from nonebot import on_command
from nonebot.adapters.newtspeak import Adapter, Bot, MessageEvent

nonebot.init(_env_file=Path(__file__).resolve().parents[1] / ".env")
nonebot.get_driver().register_adapter(Adapter)

ping = on_command("ping")


@ping.handle()
async def handle_ping(bot: Bot, event: MessageEvent) -> None:
    await bot.send(event, "pong", reply=True)


if __name__ == "__main__":
    nonebot.run()
