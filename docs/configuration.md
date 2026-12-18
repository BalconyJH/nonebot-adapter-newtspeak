# 配置与 Docker 部署

## 账号配置

`NEWTSPEAK_CLIENTS` 是 JSON 数组。留空数组时不会建立连接。
每个账号各自维护网关、会话序号和角色缓存。

```dotenv
DRIVER=~httpx+~websockets
NEWTSPEAK_CLIENTS=[{"base_url":"https://one.example.com","token":"newtbot_one","status":"idle","custom_text":"值班中"},{"base_url":"https://two.example.com/newt","token":"newtbot_two","api_timeout":20}]
```

| 字段 | 默认值 | 说明 |
| --- | --- | --- |
| `base_url` | 必填 | HTTP(S) 实例地址，可包含反向代理路径前缀 |
| `token` | 必填 | 控制台签发的令牌，不加 `Bot` 前缀，不含空白字符 |
| `status` | 省略 | 首次鉴权使用的状态，可选 `online`、`idle`、`dnd`、`invisible`、`offline` |
| `custom_text` | 省略 | 首次鉴权携带的自定义状态文字 |
| `ignore_self` | `true` | 跳过当前机器人自己发出的新消息 |
| `api_timeout` | `15` | HTTP 请求超时秒数 |
| `gateway_timeout` | `30` | WebSocket 建连和关闭超时秒数 |

超时必须是有限正数。账号对象会拒绝未知字段和重复的实例、令牌组合。
不同账号还需有不同的用户 ID。发生 ID 冲突时保留先连接的机器人。
状态配置随 `IDENTIFY` 发送，恢复会话时沿用原状态。

例如，`https://two.example.com/newt` 对应以下两个地址。

- HTTP 接口为 `https://two.example.com/newt/bot-api/v1`。
- WebSocket 网关为 `wss://two.example.com/newt/bot-api/v1/gateway`。

请勿把用户名、密码、查询参数、片段或 `/bot-api/v1` 写进实例地址。
HTTP 请求使用 `Authorization: Bot <token>`，网关通过鉴权帧传递令牌。
外部连接建议使用 HTTPS。不要提交 `.env` 或分享含令牌的调试输出。

## Docker Compose

在仓库根目录准备 `.env`，使用上面的一行式 JSON，不要给数组再套引号。
需要支持 `env_file.format: raw` 的 Compose 版本。
镜像以普通用户运行示例机器人，只需出站连接。

```sh
cp -n .env.example .env
# 编辑 .env 后启动
docker compose up -d --build
docker compose logs -f bot
```

实例运行在宿主机上时，可使用 `http://host.docker.internal:端口`，
并确保服务监听容器可达的地址。容器里的 `localhost` 指向容器自身。
修改配置后运行 `docker compose up -d --force-recreate`，停止并移除容器用
`docker compose down`。

### 接入已有 Docker 网络

当 NewtSpeak 服务和机器人由不同的 Compose 项目管理时，复制
`.env.docker.example` 到 `.env`，填写 `NEWTSPEAK_NETWORK`、服务地址和令牌。
例如，实例在已有网络 `newtspeak_default` 中使用服务名 `newtspeak`、容器端口
`8080` 时，可将 `base_url` 设为 `http://newtspeak:8080`。
服务名和端口需要按实际部署调整。

```sh
docker compose -f compose.yaml -f compose.network.yaml config --quiet
docker compose -f compose.yaml -f compose.network.yaml up -d --build
```

后续查看日志、重建和停止时也使用同一组 `-f` 参数。
外部网络需提前存在，Compose 不会创建或删除它。

## 排查步骤

| 现象 | 检查方式 |
| --- | --- |
| 启动时报缺少 HTTP 或 WebSocket 客户端 | 安装 `drivers` 可选依赖并核对 `DRIVER` |
| 进程启动但没有鉴权日志 | 确认环境文件路径、数组非空和环境变量覆盖关系 |
| 网关不断重连 | 检查实例前缀、证书、代理的 WebSocket 升级支持和网络连通性 |
| 关闭码 4003、4006、4010 | 分别检查令牌错误、其他进程顶替会话、会话撤销，修复后重启 |
| 收到消息但没有回复 | 用其他账号测试，核对命令前缀、频道发言权限和日志中的 HTTP 错误 |

其他断线和会话恢复规则见[网关与事件](events.md)。
