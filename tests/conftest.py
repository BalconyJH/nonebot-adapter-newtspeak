from datetime import UTC, datetime
from uuid import uuid4

from nonebug import NONEBOT_INIT_KWARGS
from pydantic import AnyHttpUrl, SecretStr
import pytest

from nonebot.adapters.newtspeak.config import ClientConfig
from nonebot.adapters.newtspeak.model.common import (
    Attachment,
    Card,
    MessagePayload,
    StickerItem,
)


def pytest_configure(config: pytest.Config) -> None:
    config.stash[NONEBOT_INIT_KWARGS] = {
        "driver": "~httpx+~websockets",
        "_env_file": (),
        "log_level": "WARNING",
    }


@pytest.fixture
def client_config() -> ClientConfig:
    return ClientConfig(
        base_url=AnyHttpUrl("https://newtspeak.example"),
        token=SecretStr(f"newtbot_{uuid4().hex}"),
    )


@pytest.fixture
def message_payload() -> MessagePayload:
    timestamp = datetime(2026, 8, 29, tzinfo=UTC)
    return MessagePayload(
        id="message-1",
        guild_id="guild-1",
        channel_id="channel-1",
        author_id="user-1",
        content="hello <@bot-1> <@&role-1> @everyone @here",
        created_at=timestamp,
        reply_to_id="message-0",
        mentions=["bot-1"],
        mention_roles=["role-1"],
        mention_everyone=True,
        card=Card(title="Status"),
        attachments=[
            Attachment(
                id="attachment-1",
                filename="report.txt",
                mime="text/plain",
                size=12,
                download_url="https://newtspeak.example/report.txt",
            )
        ],
        sticker_items=[
            StickerItem(
                item_id="sticker-1",
                pack_id="pack-1",
                mark=":newt:",
            )
        ],
    )
