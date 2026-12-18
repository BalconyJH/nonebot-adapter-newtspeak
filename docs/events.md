# 网关与事件

## 消息与通知

只有网关的 `DISPATCH` 帧进入事件解析。新消息触发 `message`，
编辑、删除、按钮交互等触发 `notice`。具体事件类从
`nonebot.adapters.newtspeak.event` 导入。

| 事件 | 用途 |
| --- | --- |
| `MESSAGE_CREATE` | `MessageCreateEvent`，可以用 `MessageEvent` 接收 |
| `MESSAGE_UPDATE`、`MESSAGE_DELETE` | 编辑或删除消息 |
| `MESSAGE_REACTION_ADD`、`MESSAGE_REACTION_REMOVE` | 添加或取消表情回应 |
| `MESSAGE_STREAM_START`、`MESSAGE_STREAM_DELTA`、`MESSAGE_STREAM_END` | 跟踪流式消息 |
| `TYPING_START`、`INTERACTION_CREATE` | 正在输入、组件交互 |
| `GUILD_*`、`CHANNEL_*` | 服务器、频道、成员、角色及封禁变更 |
| `PERMISSIONS_UPDATE`、`PRESENCE_UPDATE` | 权限和在线状态变化 |
| `VOICE_STATE_UPDATE`、`VOICE_CAPS_UPDATE` | 语音状态与能力 |
| `VOICE_CHANNEL_STATUS`、`VOICE_MOVE` | 频道状态和移动 |

未知事件或已知事件的数据校验失败时，适配器生成 `RawNoticeEvent`。
原始事件名和 JSON 对象分别保存在 `event.event_type` 和 `event.data`。
避免直接记录完整载荷，交互事件可能包含令牌。

## 命令匹配

- `event.data` 包含完整消息，`event.original_message` 保留初始消息段。
  匹配器使用的 `event.message` 会移除引用段，方便识别引用中的命令。
- `event.is_private` 判断私聊。私聊、直接提及、提及机器人持有的角色、
  全员提及或开头匹配昵称时，`event.is_tome()` 可以为真。
- `event.get_user_id()` 返回发送者 ID，`event.message_id` 返回消息 ID。
  会话按频道和用户区分，服务器消息还包含服务器 ID。
- 默认过滤当前机器人自己的新消息。关闭 `ignore_self` 后，
  应避免在收到自己发出的内容时再次触发回复。

## 响应按钮

下面的处理函数只响应 `custom_id` 等于 `confirm` 的按钮。
`bot.send` 对交互事件默认发送临时回复。

```python
from nonebot import on_notice
from nonebot.adapters.newtspeak import Bot
from nonebot.adapters.newtspeak.event import InteractionCreateEvent

confirm = on_notice()


@confirm.handle()
async def handle_confirm(bot: Bot, event: InteractionCreateEvent) -> None:
    if event.data.custom_id == "confirm":
        await bot.send(event, "已确认")
```

## 连接恢复

网关先发送 `HELLO`，适配器发送 `IDENTIFY`，收到 `READY` 后注册机器人。
心跳按服务端指定的间隔发送，下一次心跳前未收到确认时会重连。
失败后从 1 秒开始退避，最长等待 30 秒。

断线后，适配器在 60 秒的本地窗口内尝试用会话 ID 和最后处理的序号恢复。
收到 `RESUMED` 后再投递暂存的补发事件。序号不连续时重新连接，
会话失效或超过窗口时重新鉴权。角色缓存来自初次快照和后续变更事件，
恢复成功时保留。进程重启后不会沿用旧会话。
