# 开发与测试

默认使用 Python 3.12。安装 uv 后，在仓库根目录执行以下命令。

## 配置 prek

首次克隆后安装开发依赖，再在当前仓库启用提交钩子。已安装 prek 时可跳过第二行。

```sh
uv sync --locked --no-install-project
uv tool install prek
prek install
prek run --all-files
```

提交时，Ruff 只检查暂存的 Python 文件，报告问题但不改写文件；ty 和 Pyrefly 会在独立环境中对项目执行类型检查，不受 `--no-editable` 测试安装影响。
修改 `docs/`、`zensical.toml`、项目依赖、Python 版本或钩子配置时，
prek 会在独立环境中执行一次 Zensical 严格构建。文档检查不会替换开发环境里的 Ruff。

运行 `prek run` 可复查暂存内容，`prek run docs --all-files` 可单独检查文档。
更新锁文件后重新同步开发依赖。要移除当前仓库的提交钩子，运行 `prek uninstall`。

## 静态检查

```sh
uv sync --locked --no-install-project
uv run --no-sync ruff check
uv run --no-sync ruff format --check
uv run --no-sync ty check
uv run --no-sync pyrefly check
```

Pyrefly 和 ty 都检查适配器、示例和测试。检查前只安装依赖，
避免类型检查器将已安装的 wheel 和仓库源码视为两套不同的模型。
需要自动修复或格式化时，运行 `uv run --no-sync ruff check --fix` 和
`uv run --no-sync ruff format`。

## 运行测试

```sh
uv run --locked --no-editable pytest
uv run --locked --no-editable pytest -k gateway
uv run --locked --no-editable pytest --cov=nonebot.adapters.newtspeak --cov-branch --cov-report=term-missing --cov-report=xml
```

NoneBot 的 `nonebot.adapters` 是常规包。使用 `--no-editable` 将适配器安装到同一包目录。
修改 Python 源码后，uv 会根据缓存键重新构建项目。再次检查类型前重新执行
`uv sync --locked --no-install-project`。

默认测试无需真实令牌，异步测试由 pytest-asyncio 自动执行。
CI 使用从源码包构建的 wheel，在 Python 3.12、3.13、3.14 上执行测试和 noneload，
综合覆盖率最低要求为 85%。详见 [CI、Codecov 与发布](release.md)。

## 构建文档和发行包

```sh
uv run --isolated --locked --only-group docs zensical build --strict --clean
uv build --no-sources
uvx twine check --strict dist/*
```

运行 `uv run --isolated --locked --only-group docs zensical serve` 可在本地预览文档。

## 目录结构

| 路径 | 职责 |
| --- | --- |
| `nonebot/adapters/newtspeak/adapter.py` | 驱动检查、Bot 生命周期、API 分发和 HTTP 传输 |
| `gateway.py` | 鉴权、心跳、重连、会话恢复和事件序号 |
| `bot.py`、`methods/` | 消息处理及各领域的类型化接口 |
| `event.py`、`message.py` | 事件模型、消息段和协议字段转换 |
| `model/` | 请求、响应和网关数据结构 |
| `examples/bot.py` | 可直接运行的命令示例 |
| `tests/` | 模拟网关、请求编码、响应校验和 NoneBot 集成测试 |
| `docs/`、`zensical.toml` | 中文文档及导航 |
