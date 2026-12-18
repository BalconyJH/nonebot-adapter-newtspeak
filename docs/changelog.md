# Changelog

This project follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed

- Use uv directly for development and group test tools with development dependencies.
- Report branch and line coverage to Codecov through GitHub OIDC.
- Use Pyrefly and ty in strict mode for the adapter, examples and tests.
- Test the wheel built from the sdist on Python 3.12 through 3.14.
- Select CI jobs by changed paths and publish verified distributions to
  PyPI and GitHub Releases on matching version tags.
- Require Python 3.12 or later. Moved the source package to
  `nonebot/adapters/newtspeak` without changing the public import path.
- Ignore self-authored messages by default. Set `ignore_self` to false for
  echo events.
- Validate client configuration and isolate duplicate logins and
  event handler failures.
- Support initial presence via `status` and `custom_text`. Added a runnable
  example, Compose deployment and Chinese documentation.

### Added

- Added typed Bot APIs for resources, restrictions, audit logs, read state, voice
  packs, stages, screen sharing, and stickers.
- Added strict outbound request models, multipart form fields, and an 85% test
  coverage threshold.

### Fixed

- Fixed command parsing in replies, role mentions, default role positions,
  sticker sending, and stream finalization.
- Fixed Gateway receive timeouts and role
  state after session resumption.
- Strictly separated outbound Gateway DTOs from inbound models and rejected
  server-unsupported direct-message channel types during channel creation.
- Added nonebug's asynchronous pytest runner, removing cold-start and test
  collection order dependencies.
- Added concrete event types for stable Ban, Presence, and Voice Gateway payloads.
- Rebuild the non-editable wheel when adapter sources change.

### Security

- Pinned the noneload action and restricted coverage upload credentials to the upload job.

## [0.1.0] - 2026-08-29

### Added

- Implemented the NoneBot Adapter, Bot, Event, and Message interfaces for the
  NewtSpeak Bot API.
- Added typed HTTP APIs, Gateway heartbeats, and disconnected session resumption.
- Added messages, reactions, streaming messages, button interactions, resources,
  and core voice capabilities.
- Added Ruff, Basedpyright, Ty, pytest, Zensical, prek, and noneload quality gates.

[Unreleased]: https://github.com/BalconyJH/nonebot-adapter-newtspeak/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/BalconyJH/nonebot-adapter-newtspeak/releases/tag/v0.1.0
