# 快速开始

准备 Python 3.12 或以上版本、uv 和一个已获准访问测试频道的机器人。
从 NewtSpeak 实例控制台取得 Bot Token，保存在本地环境文件中。

## 从仓库启动示例

在仓库根目录执行以下命令。已有 `.env` 时直接编辑，保留原有配置。

```sh
cp -n .env.example .env
```

编辑 `.env`，把示例域名和令牌替换为实际值。

```dotenv
DRIVER=~httpx+~websockets
NEWTSPEAK_CLIENTS=[{"base_url":"https://newt.example.com","token":"newtbot_replace_me"}]
```

```sh
uv run --locked --no-editable python examples/bot.py
```

看到 `Gateway authenticated as` 后，用另一个账号发送 `/ping`。
示例会在同一频道引用这条消息并回复 `pong`。使用 Ctrl+C 退出。

## 接入现有项目

```sh
uv add "nonebot-adapter-newtspeak[drivers]"
```

驱动已支持 HTTP 和 WebSocket 客户端时，可以只安装
`nonebot-adapter-newtspeak`。沿用上面的账号配置。
以下是完整入口，已有初始化和启动逻辑时只需添加注册与命令部分。

```python
import nonebot
from nonebot import on_command
from nonebot.adapters.newtspeak import Adapter, Bot, MessageEvent

nonebot.init()
nonebot.get_driver().register_adapter(Adapter)
ping = on_command("ping")


@ping.handle()
async def handle_ping(bot: Bot, event: MessageEvent) -> None:
    await bot.send(event, "pong", reply=True)


nonebot.run()
```

要让命令仅在私聊或被提及时触发，可改用
`on_command("ping", rule=to_me())`，并从 `nonebot.rule` 导入 `to_me`。
[事件文档](events.md) 列出了其他可触发该规则的情况。
