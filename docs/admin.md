# 服务器管理

管理调用使用当前机器人的令牌。插件应分别校验命令发起人、目标服务器和操作范围。
`get_permissions` 与 `get_channel_permissions` 查询的是机器人自己的权限，
不能据此判断发出命令的成员是否有权执行管理操作。

## 查询当前频道

下面的命令仅允许 NoneBot 配置的超级用户在服务器频道使用。
它读取频道列表和当前频道的权限，并将结果仅发给请求者。

```python
from nonebot import on_command
from nonebot.permission import SUPERUSER
from nonebot.adapters.newtspeak import Bot, MessageEvent

inspect_channel = on_command("channelinfo", permission=SUPERUSER)


@inspect_channel.handle()
async def channel_info(bot: Bot, event: MessageEvent) -> None:
    if event.is_private:
        return
    guild_id = event.data.guild_id
    channel_id = event.data.channel_id
    channels = await bot.get_channels(guild_id)
    access = await bot.get_channel_permissions(guild_id, channel_id)
    await bot.send_ephemeral(
        channel_id,
        event.get_user_id(),
        f"频道数 {len(channels)}，机器人权限值 {access.permissions}",
    )
```

## 限制发言与审计

以下片段用于已完成授权的异步处理函数。先确认目标成员和频道属于同一服务器。
示例会实际限制成员在指定频道发言，建议在测试服务器验证。

```python
from nonebot.adapters.newtspeak.model import CreateRestriction, RestrictionDenyRequest

restriction = await bot.create_restriction(
    guild_id,
    CreateRestriction(
        target_user_id=user_id,
        scope="TEXT_CHANNEL",
        channel_id=channel_id,
        deny=RestrictionDenyRequest(send_text=True),
        kind="SANCTION",
        reason="重复刷屏",
    ),
)
audit = await bot.get_audit_logs(guild_id, actor_id=bot.self_id, limit=10)
```

使用 `get_restrictions` 按用户、频道、范围和生效状态检索限制。
核对记录后可用 `lift_restriction` 解除。
写操作超时时先查服务端状态，避免重复执行。异常字段和更多方法见 [Bot API](api.md)。
