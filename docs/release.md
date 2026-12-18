# CI 与发布

## 任务选择

分支推送和拉取请求由 `.github/ci-plan.sh` 选择检查。拉取请求按共同祖先计算差异。
同一拉取请求的新提交会取消上一轮检查。分支推送各自检查对应的提交范围。

| 变更 | 运行的任务 |
| --- | --- |
| 文档、Markdown、`zensical.toml` | 严格构建文档 |
| Python 测试 | 静态检查、构建源码包和 wheel、pytest、noneload |
| 适配器源码、示例 | 上述 Python 检查和 Docker 检查 |
| Dockerfile、Compose、环境模板 | 校验 Compose、构建镜像并加载示例 |
| 依赖、打包配置、工作流、未知路径或历史缺失 | 全量检查 |
| `v*` 标签推送、手动运行 | 全量检查，真实服务器测试仅在手动勾选时执行 |

建议在分支保护中将 **CI Pass** 设为必需检查。它核对计划和执行结果，
必选任务失败、取消或被跳过都会阻止发布。每周的依赖审计独立运行。
Dependabot 每周检查 GitHub Actions、Docker 和 uv 的依赖更新。

## Codecov 覆盖率

三个 Python 版本分别收集行覆盖率和分支覆盖率。每个任务检查 85% 的综合覆盖率门槛，
将已安装 wheel 的文件路径还原为仓库中的 `nonebot/adapters/newtspeak/`，
并将 `coverage.xml` 保存为对应版本的构件。

测试矩阵成功后，**Upload Python coverage** 收集三份报告并通过 GitHub OIDC
上传到 [Codecov](https://codecov.io/gh/BalconyJH/nonebot-adapter-newtspeak)。
首次使用时在 Codecov 中启用该仓库。只有上传任务申请 `id-token: write` 用于覆盖率认证，
无需配置 `CODECOV_TOKEN`。来自 fork 或 Dependabot 的拉取请求只生成报告，不执行上传。

上传失败会标记该任务失败。上传结果独立于 **CI Pass** 和发布门禁。
覆盖率低于门槛会直接导致 pytest 任务失败。

## 手动验证服务器

为 GitHub Environment `newtspeak` 设置以下两个 Secrets。

| 名称 | 内容 |
| --- | --- |
| `NEWTSPEAK_TEST_URL` | 测试实例根地址，不带 `/bot-api/v1` |
| `NEWTSPEAK_TEST_TOKEN` | 专用测试机器人的 Token |

在 Actions 中选择 **CI → Run workflow**，选择可信分支并启用 `live`。
测试登录网关并调用 `get_current_bot()`，检查两边的用户 ID 一致后断开。
它不发送频道消息。请使用独立测试账号，避免顶替正在运行的机器人会话。

本地已设置这两个环境变量时，可用以下命令单独验证。

```sh
uv run --locked --no-editable pytest -q tests/test_live.py
```

## 文档部署

文档站地址为 [NoneBot NewtSpeak](https://balconyjh.github.io/nonebot-adapter-newtspeak/)。

1. 在仓库的 **Settings → Pages → Build and deployment** 中将 **Source** 设为 **GitHub Actions**。
2. 首次部署或需要重新发布时，进入 **Actions → CI → Run workflow**，选择默认分支，
   勾选 `deploy_docs` 后运行。保留 `live` 关闭即可，无需测试机器人令牌。
3. 等待 **Build documentation** 和 **CI Pass** 成功，在 **Deploy GitHub Pages**
   中打开部署地址。若为 `github-pages` 环境配置了审批，还需等待审批通过。

后续推送到默认分支时，只要任务计划包含文档构建，CI 就会自动部署。
拉取请求、标签推送、其他分支及未勾选 `deploy_docs` 的手动运行不会部署文档。
手动要求部署时，若 Pages 未启用或选错分支，构建任务会提示检查设置。

构建使用锁定的文档依赖，严格检查通过后上传 `site/`。
部署前会比较默认分支最新的文档、配置和锁文件，避免旧构建覆盖新内容。
本地可按[开发指南](development.md)复现构建。

## 首次配置 PyPI

在 PyPI 为 `nonebot-adapter-newtspeak` 配置 GitHub Trusted Publisher。
仓库所有者与仓库名填实际发布仓库，工作流文件填 `ci.yml`，环境名填 `pypi`。
在 GitHub 中创建同名环境并设置允许发布的标签范围。
工作流使用 OIDC 获取发布凭据，无需保存长期 PyPI Token。

## 发布新版本

1. 更新 `pyproject.toml` 里的版本号和 `docs/changelog.md`，运行 `uv lock`。
2. 执行[本地检查](development.md)，确认源码包、通用 wheel 和文档都能构建。
3. 将版本变更合并到发布分支，切到准备发布的提交并确认工作区干净。
4. 确认要公开发布后，创建并推送与版本号一致的标签。

```sh
version=$(uv version --short)
git tag -a "v$version" -m "Release v$version"
git push origin "v$version"
```

标签必须等于 `v` 加项目版本号。CI 从源码包构建一个
`py3-none-any.whl`，检查安装、导入和 `py.typed`，再将同一份 wheel
交给 Python 3.12、3.13、3.14 上的 pytest 和 noneload。

全部必选任务通过后，发布任务核对一个源码包和一个 wheel，再上传到 PyPI。
PyPI 步骤成功后才创建 GitHub Release，附上这两份文件并自动生成发布说明。
手动运行工作流不会发布 Python 包或创建 GitHub Release。PyPI 上传允许跳过已有文件，不能覆盖同版本文件。
若需要更换已经发布的内容，请更新版本并使用新标签。
