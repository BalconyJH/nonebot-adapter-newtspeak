# Changelog

This project follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.1] - 2026-12-18

### Added

- Added `utils.py` with a shared `log` wrapper for the adapter.
- Added `UnauthorizedException` (HTTP 401) and `RateLimitException` (HTTP 429) as `ActionFailed` subclasses.
- Added `Event.time` (UTC `datetime`) and `MessageEvent.reply` with automatic replied-message lookup and `to_me` detection in `Bot.handle_event`.
- Added concrete `MessageSegment` subclasses (`Text`, `Mention`, `MentionRole`, `MentionEveryone`, `MentionHere`, `Reply`, `CardSegment`, `AttachmentSegment`, `StickerSegment`).

### Changed

- Typed `Bot.adapter` directly as `Adapter` and disabled dynamic unknown-attribute forwarding in `Bot.__getattr__`.

## [0.1.0] - 2026-12-18

### Added

- Implemented the NoneBot Adapter, Bot, Event, and Message interfaces for the
  NewtSpeak Bot API.
- Added typed HTTP APIs, Gateway heartbeats, and disconnected session resumption.
- Added messages, reactions, streaming messages, button interactions, resources,
  and core voice capabilities.
- Added Ruff, Basedpyright, Ty, pytest, Zensical, prek, and noneload quality gates.

[Unreleased]: https://github.com/BalconyJH/nonebot-adapter-newtspeak/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/BalconyJH/nonebot-adapter-newtspeak/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/BalconyJH/nonebot-adapter-newtspeak/releases/tag/v0.1.0
