from __future__ import annotations

from typing import TYPE_CHECKING, get_type_hints

import pytest

from nonebot.adapters.newtspeak.exception import UnsupportedMessageSegment
from nonebot.adapters.newtspeak.message import (
    AttachmentSegment,
    CardSegment,
    Mention,
    MentionEveryone,
    MentionHere,
    MentionRole,
    Message,
    MessageSegment,
    Reply,
    StickerSegment,
    Text,
)
from nonebot.adapters.newtspeak.model.api import CreateMessage, StickerItemReference
from nonebot.adapters.newtspeak.model.common import Card, MessagePayload, StickerItem

if TYPE_CHECKING:
    from nonebot.adapters.newtspeak.model.base import JsonObject


def test_public_message_annotations_are_runtime_resolvable() -> None:
    assert get_type_hints(Message.__init__)["return"] is type(None)
    assert get_type_hints(Message.from_payload)["return"] is Message
    assert get_type_hints(Message.to_message_create)["return"] is CreateMessage
    assert get_type_hints(MessageSegment.text)["return"] is Text
    assert get_type_hints(MessageSegment.mention)["return"] is Mention
    assert get_type_hints(MessageSegment.mention_role)["return"] is MentionRole
    assert get_type_hints(MessageSegment.mention_everyone)["return"] is MentionEveryone
    assert get_type_hints(MessageSegment.mention_here)["return"] is MentionHere
    assert get_type_hints(MessageSegment.reply)["return"] is Reply
    assert get_type_hints(MessageSegment.card)["return"] is CardSegment
    assert get_type_hints(MessageSegment.attachment)["return"] is AttachmentSegment
    assert get_type_hints(MessageSegment.sticker)["return"] is StickerSegment


def test_message_from_payload(message_payload: MessagePayload) -> None:
    message = Message.from_payload(message_payload)

    assert [segment.type for segment in message] == [
        "reply",
        "text",
        "mention",
        "text",
        "mention_role",
        "text",
        "mention_everyone",
        "text",
        "mention_here",
        "card",
        "attachment",
        "sticker",
    ]
    assert message[0].data == {"message_id": "message-0"}
    assert str(message[2]) == "<@bot-1>"
    assert str(message[4]) == "<@&role-1>"
    assert message[-2].data["id"] == "attachment-1"
    assert message[-1].data["item_id"] == "sticker-1"


def test_message_uses_resolved_mention_metadata(
    message_payload: MessagePayload,
) -> None:
    content = "<@unknown> <@bot-1> <@&unknown> <@&role-1> @everyone @here"
    payload = message_payload.model_copy(
        update={
            "content": content,
            "mentions": ["bot-1"],
            "mention_roles": ["role-1"],
            "mention_everyone": False,
        }
    )

    message = Message.from_payload(payload)
    content_segments = message.exclude("reply", "card", "attachment", "sticker")

    assert str(content_segments) == content
    assert [segment.type for segment in message].count("mention") == 1
    assert [segment.type for segment in message].count("mention_role") == 1
    assert not any(segment.type in {"mention_everyone", "mention_here"} for segment in message)


def test_broadcast_does_not_validate_unresolved_mentions(
    message_payload: MessagePayload,
) -> None:
    payload = message_payload.model_copy(
        update={
            "content": "<@unknown> @everyone",
            "mentions": [],
            "mention_roles": [],
            "mention_everyone": True,
        }
    )

    message = Message.from_payload(payload)

    assert str(message.exclude("reply", "card", "attachment", "sticker")) == (
        "<@unknown> @everyone"
    )
    assert [segment.type for segment in message].count("mention") == 0
    assert [segment.type for segment in message].count("mention_everyone") == 1


def test_mentions_follow_server_uuid_and_broadcast_normalization(
    message_payload: MessagePayload,
) -> None:
    user_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    role_id = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
    payload = message_payload.model_copy(
        update={
            "content": (
                "<@AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA> "
                "<@&BBBBBBBB-BBBB-4BBB-8BBB-BBBBBBBBBBBB> "
                "@everyone_suffix"
            ),
            "mentions": [user_id],
            "mention_roles": [role_id],
            "mention_everyone": True,
            "reply_to_id": None,
            "card": None,
            "attachments": [],
            "sticker_items": [],
        }
    )

    message = Message.from_payload(payload)

    assert message["mention", 0].data["user_id"] == user_id
    assert message["mention_role", 0].data["role_id"] == role_id
    assert message["mention_everyone", 0].type == "mention_everyone"
    assert str(message) == f"<@{user_id}> <@&{role_id}> @everyone_suffix"


def test_custom_card_payload_round_trips(message_payload: MessagePayload) -> None:
    custom_card: JsonObject = {"title": 123, "footer": {"icon": "newt"}}
    raw = message_payload.model_dump(mode="json")
    raw["card"] = custom_card
    payload = MessagePayload.model_validate(raw)

    incoming = Message.from_payload(payload)
    outgoing = Message(MessageSegment.card(custom_card)).to_message_create()

    assert incoming["card", 0].data["card"] == custom_card
    assert outgoing.card == custom_card


def test_outgoing_message_aggregation() -> None:
    message = Message(
        [
            MessageSegment.text("hello "),
            MessageSegment.mention("user-1"),
            MessageSegment.mention_role("role-1"),
            MessageSegment.mention_everyone(),
            MessageSegment.mention_here(),
            MessageSegment.reply("message-0"),
            MessageSegment.card(Card(title="Status")),
            MessageSegment.attachment("attachment-1"),
        ]
    )

    request = message.to_message_create(
        nonce="nonce-1",
        visible_to_user_ids=["user-1"],
        visible_role_ids=["role-1"],
        visible_user_ids=["user-2"],
    )

    assert request.content == ("hello <@user-1><@&role-1>@everyone@here")
    assert request.reply_to_id == "message-0"
    assert request.card == {"title": "Status"}
    assert request.attachment_ids == ["attachment-1"]
    assert request.nonce == "nonce-1"
    assert request.visible_to_user_ids == ["user-1"]
    assert request.visible_role_ids == ["role-1"]
    assert request.visible_user_ids == ["user-2"]


def test_outgoing_sticker_message_uses_reference() -> None:
    request = Message(
        [
            MessageSegment.reply("message-0"),
            MessageSegment.sticker("123"),
        ]
    ).to_message_create()

    assert request.content == ""
    assert request.reply_to_id == "message-0"
    assert request.sticker_items == [StickerItemReference(item_id="123")]
    assert request.model_dump(mode="json", exclude_unset=True)["sticker_items"] == [
        {"item_id": "123"}
    ]


def test_incoming_sticker_can_be_sent_again() -> None:
    sticker = StickerItem(item_id="123", pack_id="pack-1", mark=":newt:")

    request = Message(MessageSegment.sticker(sticker)).to_message_create()

    assert request.sticker_items == [StickerItemReference(item_id="123")]


@pytest.mark.parametrize(
    ("message", "match"),
    [
        (
            Message(
                [
                    MessageSegment.reply("message-1"),
                    MessageSegment.reply("message-2"),
                ]
            ),
            "only one reply segment",
        ),
        (
            Message(
                [
                    MessageSegment.card(Card(title="First")),
                    MessageSegment.card(Card(title="Second")),
                ]
            ),
            "only one card segment",
        ),
        (
            Message(
                [
                    MessageSegment.sticker("123"),
                    MessageSegment.sticker("456"),
                ]
            ),
            "exactly one sticker segment",
        ),
        (
            Message(
                [
                    MessageSegment.text("caption"),
                    MessageSegment.sticker("123"),
                ]
            ),
            "cannot include content, cards, or attachments",
        ),
    ],
)
def test_outgoing_message_rejects_ambiguous_segments(
    message: Message,
    match: str,
) -> None:
    with pytest.raises(ValueError, match=match):
        _ = message.to_message_create()


def test_outgoing_message_rejects_unknown_segment() -> None:
    message = Message([MessageSegment("poll", {})])

    with pytest.raises(UnsupportedMessageSegment) as caught:
        _ = message.to_message_create()

    assert caught.value.segment_type == "poll"


def test_non_text_segments_have_safe_log_labels() -> None:
    assert MessageSegment.get_message_class() is Message
    assert Message.get_segment_class() is MessageSegment
    message = Message(
        [
            MessageSegment.reply("original"),
            MessageSegment.card({"title": "private details"}),
            MessageSegment.attachment("file"),
            MessageSegment.sticker("wave"),
            MessageSegment("future", {"secret": "hidden"}),
        ]
    )
    assert str(message) == "[reply: original][card][attachment: file][sticker: wave][future]"
