# Bot API

适配器使用 NewtSpeak 的 `/bot-api/v1`。以下方法均在异步函数中用
`await bot.方法名(...)` 调用。请求模型拒绝未知字段，响应模型保留服务端新增字段。
网络调用经过 NoneBot 的 `CallingAPI` 和 `CalledAPI` 钩子，方便插件和 nonebug 拦截。

协议对照版本为
[Newt-Server `1f668f3`](https://github.com/NewtSpeak/Newt-Server/tree/1f668f3f27269bd6407cfeea5f1575a7d9bcfc45)
和 [NewtBotSdk `06cfa3b`](https://github.com/NewtSpeak/NewtBotSdk/tree/06cfa3b522cc155ee72399def8588b032a2ba934)。
签名按服务端接口设计。例如，名称样式只能为当前用户设置，确认语音迁移时必须提供有效参数。

## 服务器与资源

- **机器人与服务器**　`get_current_bot`, `get_guilds`, `get_guild`, `update_guild`
- **频道**　`get_channels`, `get_channel`, `create_channel`, `update_channel`,
  `delete_channel`, `reorder_channels`
- **频道解锁**　`unlock_channel`, `get_channel_unlock_status`
- **成员**　`get_members`, `get_member`, `update_member`, `kick_member`,
  `leave_guild`, `update_own_name_style`
- **角色**　`get_roles`, `get_role`, `create_role`, `update_role`, `delete_role`,
  `reorder_roles`, `add_member_role`, `remove_member_role`
- **权限**　`get_permissions`, `get_channel_permissions`,
  `get_channel_overwrites`, `set_channel_overwrite`, `delete_channel_overwrite`
- **图标和横幅**　`upload_guild_icon`, `delete_guild_icon`,
  `upload_guild_banner`, `delete_guild_banner`, `get_guild_banners`,
  `add_guild_banner`, `reorder_guild_banners`, `remove_guild_banner`

上传文件时可调用相应的 `*_path` 方法从本地读取内容，再通过同一字节上传接口发送。
更多示例见[服务器管理](admin.md)。

## 管理与邀请

- **封禁**　`ban_user`, `unban_user`, `get_bans`
- **邀请**　`create_invite`, `get_invites`, `get_invite`, `preview_invite`,
  `delete_invite`, `delete_guild_invite`
- **限制**　`create_restriction`, `get_restrictions`, `get_restriction`,
  `get_my_restrictions`, `update_restriction`, `lift_restriction`
- **审计日志**　`get_audit_logs`
- **语音管理**　`voice_disconnect`, `voice_move`, `update_voice_state`

`get_my_restrictions` 返回限制列表，单条详情则使用 `get_restriction`。
`get_audit_logs` 支持按操作者、动作、时间和游标筛选。

## 消息与已读状态

- **消息**　`send_message`, `send_card`, `send_ephemeral`, `get_messages`,
  `get_message`, `edit_message`, `delete_message`, `search_messages`
- **表情与输入状态**　`add_reaction`, `remove_reaction`, `get_reaction_users`,
  `send_typing`
- **编辑与已读**　`list_edits`, `ack_message`, `ack_channel`, `ack_guild`,
  `get_read_states`
- **附件**　`presign_attachment`, `upload_attachment_content`, `get_upload_limit`
- **流式消息**　`start_message_stream`, `append_message_stream`,
  `end_message_stream`
- **交互**　`acknowledge_interaction`, `reply_interaction`,
  `update_interaction_message`

调用 `ack_channel` 需要传入明确的 `message_id`。
`edit_message` 可单独更新正文、可见角色或用户列表，至少提供一项。
参见[消息收发](messages.md)和[交互事件](events.md)。

## 语音与舞台

- **会话**　`join_voice`, `leave_voice`, `refresh_voice_token`,
  `get_voice_states`, `update_self_voice_state`
- **节点与诊断**　`get_voice_nodes`, `get_voice_public_key`, `report_voice_rtt`,
  `report_voice_ice_failed`, `report_voice_ice_failure`,
  `acknowledge_voice_migration`
- **语音包**　`get_voice_packs`, `create_voice_pack`, `update_voice_pack`,
  `delete_voice_pack`, `upload_voice_pack_audio`, `select_voice_pack`,
  `get_current_voice_pack`, `clear_current_voice_pack`
- **语音包配置**　`get_guild_voice_pack_config`,
  `update_guild_voice_pack_config`, `get_channel_voice_pack_config`,
  `set_channel_voice_pack_config`
- **舞台**　`get_voice_stage`, `update_voice_stage`, `get_stage_queue`,
  `remove_stage_queue_user`, `apply_to_stage`, `cancel_stage_application`,
  `bring_stage_user_up`, `bring_stage_user_down`, `leave_stage`
- **屏幕共享**　`start_screen_share`, `stop_screen_share`,
  `stop_user_screen_share`, `get_screen_quota`

邀请或移下舞台时，使用 `StageUser` 指明目标用户。
`get_voice_stage` 和 `update_voice_stage` 分别使用与 GET、PATCH 对应的响应模型。
语音包上传允许附带 `duration_ms`。

## 贴纸

- **自有贴纸包**　`get_own_sticker_packs`, `create_sticker_pack`,
  `update_sticker_pack`, `delete_sticker_pack`, `restore_sticker_pack`
- **封面与贴纸**　`upload_sticker_pack_cover`, `delete_sticker_pack_cover`,
  `upload_sticker_item`, `update_sticker_item`, `delete_sticker_item`,
  `copy_sticker_item`
- **贴纸库**　`get_sticker_library`, `install_sticker_pack`,
  `uninstall_sticker_pack`, `get_available_stickers`
- **查询和服务器禁用**　`get_sticker_pack`, `get_sticker_item`,
  `get_guild_sticker_pack_bans`, `ban_guild_sticker_pack`,
  `unban_guild_sticker_pack`

上传贴纸时可以额外传入 `name` 和 `sort_order` 表单字段。

## 扩展接口和异常

对尚未封装的接口，使用 `request`、`upload_file` 或 `upload_path`。
传入以斜杠开头的相对 API 路径，返回值为 JSON。以查询当前机器人为例，
下面两行分别给出类型化响应与原始 JSON。

```python
profile = await bot.get_current_bot()
raw = await bot.request("GET", "/me")
```

异常类从 `nonebot.adapters.newtspeak.exception` 导入。

| 异常 | 处理建议 |
| --- | --- |
| `ApiNotAvailable` | 检查传给 `call_api` 的方法名 |
| `UnsupportedMessageSegment` | 检查消息段类型和组合 |
| `NetworkError` | 检查网络、JSON 格式和响应字段类型 |
| `ActionFailed` | 检查 `status_code`、`code`、`message` 和可选的 `retry_after` |

适配器不会自动重试写操作。遇到限流时，插件可记录等待时间并推迟后续请求。
