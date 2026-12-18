# Repository Guide

This document is the single source of truth for repository layout, development commands, testing, adapter API conventions, documentation, and changelog rules for both human contributors and coding agents. Keep documented workflows synchronized with structural changes, and run the applicable lint, type-check, test, and documentation commands before submitting or handing work back.

For user-facing setup, deployment, and release instructions, see [README.md](README.md), [docs/development.md](docs/development.md), and [docs/release.md](docs/release.md).

## Repository Layout

| Path | Purpose |
| --- | --- |
| `nonebot/adapters/newtspeak/` | Core adapter package: `adapter.py`, `bot.py`, `gateway.py`, `event.py`, `message.py`, `config.py`, `api.py`, `exception.py`, `utils.py`, and `py.typed`. |
| `nonebot/adapters/newtspeak/methods/` | Domain-grouped Bot API mixins (`base.py`, `resource.py`, `moderation.py`, `voice.py`, `sticker.py`). |
| `nonebot/adapters/newtspeak/model/` | Strictly separated Pydantic models for inbound payloads (`NewtSpeakModel`) and outbound requests (`NewtSpeakRequest`). |
| `tests/` | Offline unit, wire-format, gateway, event, and NoneBug integration tests, plus opt-in live server verification (`test_live.py`). |
| `examples/bot.py` | Minimal runnable NoneBot2 example bot registering `/ping`. |
| `docs/` and `zensical.toml` | Chinese user documentation site built with Zensical and deployed to GitHub Pages. |
| `.github/` | Path-based CI planner (`ci-plan.sh`), GitHub Actions workflows, and Dependabot configuration. |

## Development Workflow

This project targets Python 3.12+ and uses `uv` for dependency management and `prek` for pre-commit hooks.

```shell
uv sync --locked --no-install-project
uv run --no-sync ruff check
uv run --no-sync ruff format --check
uv run --isolated --locked --only-dev ty check
uv run --isolated --locked --only-dev pyrefly check
uv run --locked --no-editable pytest -q --cov=nonebot.adapters.newtspeak --cov-branch --cov-report=term-missing
uv run --isolated --locked --only-group docs zensical build --strict --clean
```

To auto-fix lint and formatting, preview docs, or verify distribution builds:

```shell
uv run --no-sync ruff check --fix
uv run --no-sync ruff format
uv run --isolated --locked --only-group docs zensical serve
uv build --no-sources
uvx twine check --strict dist/*
uvx --from actionlint-py==1.7.12.25 actionlint .github/workflows/*.yml
```

Pre-commit hooks are defined in `.pre-commit-config.yaml` and run Ruff, isolated `ty` / `pyrefly`, and strict Zensical builds:

```shell
prek install
prek run --all-files
```

### Non-Editable Packaging Constraint

`nonebot.adapters` is a regular package, not a PEP 420 namespace package.

- **Running tests** requires `uv run --locked --no-editable pytest` so the adapter is installed into the same `nonebot.adapters` package directory inside `.venv`.
- **Running type checkers directly against `.venv`** (`uv run --no-sync ty check` / `pyrefly check`) fails if the non-editable wheel is installed in `.venv`, because type checkers see duplicate model definitions from both `site-packages` and the repository tree. Either run them isolated (`uv run --isolated --locked --only-dev ty check` / `pyrefly check`) or re-run `uv sync --locked --no-install-project` first.
- CI builds the wheel from the sdist (`uv build --sdist` → `uv build --no-sources --wheel`) and tests that wheel across Python 3.12, 3.13, and 3.14 with both `pytest` and `noneload`.

## Testing

Tests live under `tests/` with shared fixtures in `tests/conftest.py` and `asyncio_mode = "auto"` configured in `pyproject.toml`.

### Test Design and Restraint

- Use `pytest` and the `monkeypatch` fixture. Never import `unittest` (banned via Ruff `TID251`).
- Test observable contracts: HTTP method/URL/query/JSON/multipart wire formats, Pydantic request/response validation, Gateway lifecycle and reconnect/resume state transitions, NoneBot event matching (`to_me`, command parsing, reply resolution), and exception mapping. Do not assert on private helper internals when public behavior already covers the contract.
- Audit existing test files (`test_config.py`, `test_message.py`, `test_event.py`, `test_gateway.py`, `test_http.py`, `test_api_adapter.py`, `test_runtime.py`, and domain API test files) before adding tests. Fold related input cases into existing parametrized tests instead of duplicating setup.
- Keep unit tests completely offline and deterministic. Mock `adapter.request` or `bot.get_message` whenever an event or API path would otherwise perform network I/O (including `Bot.handle_event` reply lookups).
- Maintain at least 85% combined line and branch coverage (`[tool.coverage.report] fail_under = 85`).
- Keep live server verification isolated in `tests/test_live.py`, skipped automatically unless `NEWTSPEAK_TEST_URL` and `NEWTSPEAK_TEST_TOKEN` are set.

## Adapter & API Conventions

This adapter follows the [NoneBot2 Adapter RFC (#2435)](https://github.com/nonebot/nonebot2/issues/2435) alongside strict static typing.

### Driver and Transport

- Do not depend directly on HTTP or WebSocket client libraries (such as `httpx` or `websockets`) in adapter runtime code. Perform all HTTP and WebSocket I/O through NoneBot's `HTTPClientMixin` and `WebSocketClientMixin` (`self.request()` and `self.websocket()`).
- Verify both driver mixins in `Adapter.__init__` and raise `TypeError` with a clear message when required capabilities are missing.
- Keep optional driver installation in `[project.optional-dependencies] drivers`.

### Exceptions and Logging

- Inherit all adapter exceptions from `NewtSpeakAdapterException` in `exception.py` (which subclasses `nonebot.exception.AdapterException`).
- Map transport, timeout, and malformed JSON/schema failures to `NetworkError`; HTTP `401` to `UnauthorizedException(ActionFailed)`; HTTP `429` to `RateLimitException(ActionFailed)`; other non-2xx responses to `ActionFailed`; unknown `call_api` names to `ApiNotAvailable`; and unsupported outbound segments to `UnsupportedMessageSegment`.
- Use the shared `log = logger_wrapper("NewtSpeak")` from `nonebot.adapters.newtspeak.utils` for all adapter logging. Escape untrusted dynamic text with `escape_tag` before logging.

### Events and Bot Handling

- Every `Event` carries a timezone-aware UTC `time: datetime` field, preferring payload timestamps (`created_at`, `event_at`, `timestamp`) and falling back to `datetime.now(UTC)`.
- `MessageEvent` exposes `message`, `original_message` (unmodified), `message_id`, `reply: MessagePayload | None`, and `to_me: bool`.
- `Bot.handle_event` ignores self-authored messages when `client.ignore_self` is true, then runs `_check_reply`, `_check_at_me`, and `_check_nickname` in order before delegating to `nonebot.message.handle_event`.
- `_check_reply` strips `reply` segments from `event.message`, fetches the replied message into `event.reply`, sets `event.to_me = True` when replying to the bot itself, and degrades gracefully (debug log only) if fetching fails.
- Isolate exceptions in `Adapter._handle_event` so a failing matcher never cancels the driver's task group or tears down active gateways.

### Bot APIs, Models, and Typing

- Expose every supported Bot API as an explicitly typed method on `Bot` (or a mixin in `methods/`) decorated with `@api_method`. Keep `Bot.adapter` typed as `Adapter`, and override `Bot.__getattr__` to raise `AttributeError` instead of forwarding unknown attribute lookups to `call_api`.
- Strictly separate inbound models (`NewtSpeakModel`) from outbound request DTOs (`NewtSpeakRequest`). Validate outbound payloads before sending and serialize via `_model_body(...)`.
- Use Python 3.12+ idioms consistently: PEP 695 `type` aliases, `@override`, `Self`, and `datetime.UTC`.
- Both `ty` (`all = "error"`) and `pyrefly` (`preset = "strict"`) must pass with zero errors. Avoid broad `# type: ignore` comments; use narrow, tool-specific suppressions only for unavoidable framework mismatches (such as `Bot.adapter` narrowing a mutable base attribute).

### Messages

- Represent every message segment kind as a dedicated subclass of `MessageSegment` (`Text`, `Mention`, `MentionRole`, `MentionEveryone`, `MentionHere`, `Reply`, `CardSegment`, `AttachmentSegment`, `StickerSegment`) constructed via static factory methods on `MessageSegment`.
- `MessageSegment.text(text)` must store `{"text": text}`.
- Parse platform mentions and broadcasts into dedicated segments in `Message.from_payload`, and serialize back to `CreateMessage` in `Message.to_message_create`.

### Exports and Visibility

- Define explicit `__all__` tuples in every public module and re-export primary entrypoints (`Adapter`, `Bot`, `Event`, `Message`, `MessageEvent`, `MessageSegment`) from `nonebot/adapters/newtspeak/__init__.py`.
- Prefix internal helpers, protocols, and adapters with `_` and keep them out of `__all__`.

## Documentation and Changelog

- User documentation in `docs/` is written in Chinese and validated with strict link and anchor checks in `zensical.toml`. Update `README.md`, `docs/`, and `zensical.toml` in the same change whenever public APIs, configuration options, or workflows change.
- Update `docs/changelog.md` in the same pull request for significant user-visible changes. Compare the final behavior against the latest release tag rather than recording the sequence of commits that produced it.
- Include public API migrations, new capabilities, correctness or compatibility changes, and meaningful performance improvements. Exclude pure tests, internal refactors, documentation, CI, tooling, and dependency maintenance unless they change supported or observable behavior.
- Keep the permanent `## [Unreleased]` section at the top. Group entries under `### Breaking changes`, `### Notable changes`, `### New features`, `### Improvements`, `### Performance improvements`, and `### Bug fixes` in that order, adding only categories that contain entries.
- Write one bullet per coherent user-visible behavior: name the affected public API and observable result, and provide migration steps for breaking changes. Omit PR/issue numbers, discarded intermediate designs, and implementation history.
- During release preparation, update `pyproject.toml`, run `uv lock`, insert `## [X.Y.Z]` without a date immediately below `## [Unreleased]`, move the accumulated entries into it, update the comparison links at the bottom, and push an annotated tag `vX.Y.Z` matching `uv version --short`. Add the actual UTC release date (`YYYY-MM-DD`) after the release; do not guess it in advance or remove `## [Unreleased]`.
