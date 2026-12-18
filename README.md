<p align="center">
  <img src="docs/assets/mark.svg" width="180" height="180" alt="NoneBot × NewtSpeak">
</p>

<div align="center">

# NoneBot Adapter NewtSpeak

[![PyPI 版本](https://img.shields.io/pypi/v/nonebot-adapter-newtspeak?logo=pypi&logoColor=white)](https://pypi.org/project/nonebot-adapter-newtspeak/)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)](#快速开始)
[![NoneBot 2.5+](https://img.shields.io/badge/NoneBot-2.5%2B-EA5252)](https://nonebot.dev/)
[![CI 状态](https://img.shields.io/github/actions/workflow/status/BalconyJH/nonebot-adapter-newtspeak/ci.yml?branch=main&label=CI&logo=githubactions&logoColor=white)](https://github.com/BalconyJH/nonebot-adapter-newtspeak/actions/workflows/ci.yml?query=branch%3Amain)
[![Codecov 覆盖率](https://img.shields.io/codecov/c/github/BalconyJH/nonebot-adapter-newtspeak/main?label=Codecov&logo=codecov&logoColor=white)](https://app.codecov.io/gh/BalconyJH/nonebot-adapter-newtspeak)
[![MIT 许可证](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[![类型检查 ty 和 Pyrefly](https://img.shields.io/badge/types-ty%20%2B%20Pyrefly-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![格式检查 Ruff](https://img.shields.io/badge/format-Ruff-654FF0?logo=ruff&logoColor=white)](.github/workflows/ci.yml)
[![文档部署](https://img.shields.io/github/deployments/BalconyJH/nonebot-adapter-newtspeak/github-pages?label=docs&logo=githubpages&logoColor=white)](https://balconyjh.github.io/nonebot-adapter-newtspeak/)
[![本地检查：prek](https://img.shields.io/badge/hooks-prek-F05032?logo=git&logoColor=white)](.pre-commit-config.yaml)

让 NoneBot2 接入 NewtSpeak，回复频道消息和私聊，处理按钮交互，管理服务器。

[在线文档](https://balconyjh.github.io/nonebot-adapter-newtspeak/) · [安装与运行](#快速开始) · [配置与 Docker 部署](docs/configuration.md) · [消息收发](docs/messages.md) · [服务器管理](docs/admin.md) · [插件 API](docs/api.md)

</div>

## NewtSpeak 支持范围

| 场景 | 支持的操作 |
| --- | --- |
| 消息收发 | 引用回复、提及、卡片、附件、贴纸、表情回应、流式回复 |
| 按钮交互 | 确认操作、发送临时回复、更新原消息 |
| 服务器管理 | 管理频道、成员、角色、权限、邀请和封禁，查询审计日志 |
| 语音与舞台 | 查询语音状态、移动成员、管理舞台队列和屏幕共享 |

机器人通过 WebSocket 接收事件，通过 HTTP 调用 Bot API，无需运行桌面客户端。
支持多账号、断线重连和会话恢复。语音相关接口只控制会话，不传输音视频。

## 快速开始

### 1. 安装

需要 Python 3.12+ 和 NoneBot 2（版本号 `>=2.5.0,<3`）。在已有的 NoneBot 项目中安装适配器及驱动。

```sh
uv add "nonebot-adapter-newtspeak[drivers]"
```

如果现有驱动已同时支持 HTTP 和 WebSocket 客户端，可以省略 `[drivers]`。

要直接运行示例，在本仓库根目录复制 [`.env.example`](.env.example) 为 `.env`，按下一步填写配置，
然后运行 `uv run --locked --no-editable python examples/bot.py`。
[示例机器人](examples/bot.py) 已注册 `/ping` 命令，也可以用 [Docker 部署](docs/configuration.md)。

### 2. 配置机器人

从 NewtSpeak 实例控制台取得 Bot Token，确保机器人可以在测试频道收发消息。
在项目的 `.env` 中填入实例地址和令牌。已有兼容驱动时保留原来的 `DRIVER`。

```dotenv
DRIVER=~httpx+~websockets
NEWTSPEAK_CLIENTS=[{"base_url":"https://newt.example.com","token":"newtbot_replace_me"}]
```

`base_url` 填实例根地址，适配器会自动追加 `/bot-api/v1`。
连接多个机器人时，在数组中为每个账号添加一个对象。`self_id` 取自网关返回的用户 ID，无需手动填写。

### 3. 注册适配器并验证收发

在项目入口的 `nonebot.init()` 之后、`nonebot.run()` 之前加入以下代码。

```python
import nonebot
from nonebot import on_command
from nonebot.adapters.newtspeak import Adapter, Bot, MessageEvent

nonebot.get_driver().register_adapter(Adapter)
ping = on_command("ping")


@ping.handle()
async def handle_ping(bot: Bot, event: MessageEvent) -> None:
    await bot.send(event, "pong", reply=True)
```

启动后，看到 `Gateway authenticated as` 就可以用另一个账号在频道或私聊中发送 `/ping`。
机器人会引用这条消息回复 `pong`，默认忽略自己发出的消息。
如果没有收到回复，请检查[驱动、网关连接和频道权限](docs/configuration.md#排查步骤)。

## 在插件中使用

在上面的处理函数中，`event.data.channel_id` 是当前频道 ID，`event.get_user_id()` 是发送者 ID。

| 目标 | 调用示例 |
| --- | --- |
| 只让命令发起人看到回复 | `await bot.send_ephemeral(event.data.channel_id, event.get_user_id(), "已收到")` |
| 给原消息添加表情 | `await bot.add_reaction(event.data.channel_id, event.message_id, "👍")` |
| 列出服务器频道 | `await bot.get_channels(event.data.guild_id)` |
| 查询机器人在当前频道的权限 | `await bot.get_channel_permissions(event.data.guild_id, event.data.channel_id)` |

服务器管理命令应先排除私聊，再校验发起人的权限。`get_channel_permissions` 查询的是机器人自身的权限。

更多示例见[附件与流式回复](docs/messages.md)、[网关与按钮事件](docs/events.md)和[服务器管理](docs/admin.md)。

## 开发

安装开发依赖后，用 [prek](.pre-commit-config.yaml) 在提交前检查 Python 代码和文档。

```sh
uv sync --locked --no-install-project
uv tool install prek
prek install
prek run --all-files
```

```sh
uv run --locked --no-editable pytest
uv run --isolated --locked --only-group docs zensical serve
```

默认分支的文档变更通过 CI 后会自动部署到 GitHub Pages。首次启用和手动部署见[文档部署](docs/release.md#文档部署)。

[开发与测试](docs/development.md) · [CI 与发布](docs/release.md) · [更新记录](docs/changelog.md)

## 致谢

- [NoneBot2](https://github.com/nonebot/nonebot2) 提供了机器人框架和适配器接口。
- [Newt-Server](https://github.com/NewtSpeak/Newt-Server) 和 [NewtBotSdk](https://github.com/NewtSpeak/NewtBotSdk) 提供了协议实现和接口参考。
- 项目图标参考了 Newt 客户端标志中的蝾螈，沿用 [NoneBot Adapter TeamSpeak](https://github.com/BalconyJH/nonebot-adapter-teamspeak) 的 NoneBot 红色圆框。

## 许可证

本项目采用 [MIT 许可证](LICENSE)。
