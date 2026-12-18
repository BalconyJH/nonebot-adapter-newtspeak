# 消息收发

在命令处理函数中用 `await bot.send(event, "收到", reply=True)` 引用回复。
已知目标频道时用 `await bot.send_message(channel_id, "收到")` 主动发送。
以下片段都在异步函数中运行，假设已有 `bot` 和对应资源 ID。

## 消息段

NewtSpeak 把内容、引用和附件保存在同一个消息对象中。
适配器将这些字段映射为 NoneBot 消息段，同时保留完整的 `MessagePayload`。

| 消息段 | 接收 | 发送 | 协议字段 |
| --- | --- | --- | --- |
| `text` | 支持 | 支持 | `content` |
| `mention` | 支持 | 支持 | `<@user_id>` in `content` |
| `mention_role` | 支持 | 支持 | `<@&role_id>` in `content` |
| `mention_everyone` / `mention_here` | 支持 | 支持 | `@everyone` / `@here` |
| `reply` | 支持 | 支持 | `reply_to_id` |
| `card` | 支持 | 支持 | `card` |
| `attachment` | 支持 | 支持 | `attachments` / `attachment_ids` |
| `sticker` | 支持 | 支持 | `sticker_items` |

每条消息最多包含一个引用和一张卡片。贴纸消息只能有一张贴纸，
不能与正文、卡片或附件混发。未知消息段和非法组合会抛出异常。

## 卡片与可见范围

```python
from nonebot.adapters.newtspeak import Message, MessageSegment
from nonebot.adapters.newtspeak.model import Card

message = Message("Build complete")
message += MessageSegment.card(Card(title="Status", description="Success"))
await bot.send_message(channel_id, message)
```

临时消息只对指定用户可见。

```python
await bot.send_ephemeral(channel_id, user_id, "Visible only to you")
```

普通消息可以同时指定角色和用户，实际可见范围取两个列表的并集。

```python
await bot.send_message(
    channel_id,
    "Internal notice",
    visible_role_ids=[moderator_role_id],
    visible_user_ids=[owner_user_id],
)

await bot.edit_message(
    channel_id,
    message_id,
    visible_role_ids=[],
    visible_user_ids=[owner_user_id],
)
```

## 附件上传

先申请上传地址，再上传文件内容，最后发送附件 ID。
请直接传入服务端返回的完整地址。适配器解析地址后，仅向与实例同源的上传目标
附加机器人令牌。跨域预签名地址使用自身携带的授权信息。

```python
content = b"report contents"
upload = await bot.presign_attachment(
    channel_id,
    filename="report.txt",
    size=len(content),
    mime="text/plain",
)
await bot.upload_attachment_content(
    upload.upload_url,
    content,
    content_type="text/plain",
)
await bot.send_message(
    channel_id,
    MessageSegment.attachment(upload.attachment_id),
)
```

## 流式回复

创建消息后逐段追加内容，也可以主动调用
`await stream.end(content="最终结果")` 指定最终正文。

```python
stream = await bot.start_message_stream(channel_id, content="Generating")
async with stream:
    await stream.append("First part")
    await stream.append("Second part")
```

离开上下文时，若消息尚未结束，适配器会尝试结束流。处理函数抛出的异常会继续向上传播。
