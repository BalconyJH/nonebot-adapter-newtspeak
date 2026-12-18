from collections.abc import Iterable
import re
from typing import cast, override
from uuid import UUID

from nonebot.adapters import Message as BaseMessage
from nonebot.adapters import MessageSegment as BaseMessageSegment

from .exception import UnsupportedMessageSegment
from .model.api import CreateMessage, StickerItemReference
from .model.base import JsonObject
from .model.common import Attachment, Card, CardPayload, MessagePayload, StickerItem

_MENTION_PATTERN = re.compile(
    r"<@&(?P<role>[^>\s]+)>|<@(?P<user>[^>\s]+)>|"
    r"(?P<broadcast>@everyone|@here)"
)

__all__ = (
    "AttachmentSegment",
    "CardSegment",
    "Mention",
    "MentionEveryone",
    "MentionHere",
    "MentionRole",
    "Message",
    "MessageSegment",
    "Reply",
    "StickerSegment",
    "Text",
)


def _canonical_id(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError:
        return value


def _model_data(
    model: Attachment | Card | StickerItem | StickerItemReference,
) -> JsonObject:
    return cast("JsonObject", model.model_dump(mode="json", exclude_none=True))


def _wire_text(segment: "MessageSegment") -> str | None:
    data = cast("JsonObject", segment.data)
    rendered: str | None = None
    if segment.type == "text":
        rendered = cast("str", data["text"])
    elif segment.type == "mention":
        rendered = f"<@{cast('str', data['user_id'])}>"
    elif segment.type == "mention_role":
        rendered = f"<@&{cast('str', data['role_id'])}>"
    elif segment.type == "mention_everyone":
        rendered = "@everyone"
    elif segment.type == "mention_here":
        rendered = "@here"
    return rendered


class MessageSegment(BaseMessageSegment["Message"]):
    @classmethod
    @override
    def get_message_class(cls) -> type["Message"]:
        return Message

    @override
    def __str__(self) -> str:
        if (wire_text := _wire_text(self)) is not None:
            return wire_text
        if self.type == "card":
            return "[card]"
        data = cast("JsonObject", self.data)
        identifiers = {
            "reply": ("message_id", "reply"),
            "attachment": ("id", "attachment"),
            "sticker": ("item_id", "sticker"),
        }
        if descriptor := identifiers.get(self.type):
            key, label = descriptor
            return f"[{label}: {data[key]}]"
        return f"[{self.type}]"

    @override
    def is_text(self) -> bool:
        return self.type == "text"

    @staticmethod
    def text(text: str) -> "Text":
        return Text("text", {"text": text})

    @staticmethod
    def mention(user_id: str) -> "Mention":
        return Mention("mention", {"user_id": user_id})

    @staticmethod
    def mention_role(role_id: str) -> "MentionRole":
        return MentionRole("mention_role", {"role_id": role_id})

    @staticmethod
    def mention_everyone() -> "MentionEveryone":
        return MentionEveryone("mention_everyone", {})

    @staticmethod
    def mention_here() -> "MentionHere":
        return MentionHere("mention_here", {})

    @staticmethod
    def reply(message_id: str) -> "Reply":
        return Reply("reply", {"message_id": message_id})

    @staticmethod
    def card(card: Card | JsonObject) -> "CardSegment":
        payload = _model_data(card) if isinstance(card, Card) else card
        return CardSegment("card", {"card": payload})

    @staticmethod
    def attachment(attachment: str | Attachment) -> "AttachmentSegment":
        data: JsonObject = (
            {"id": attachment} if isinstance(attachment, str) else _model_data(attachment)
        )
        return AttachmentSegment("attachment", data)

    @staticmethod
    def sticker(
        sticker: str | StickerItem | StickerItemReference,
    ) -> "StickerSegment":
        data = {"item_id": sticker} if isinstance(sticker, str) else _model_data(sticker)
        return StickerSegment("sticker", data)


class Text(MessageSegment):
    @override
    def __str__(self) -> str:
        return cast("str", self.data["text"])

    @override
    def is_text(self) -> bool:
        return True


class Mention(MessageSegment):
    @override
    def __str__(self) -> str:
        return f"<@{cast('str', self.data['user_id'])}>"


class MentionRole(MessageSegment):
    @override
    def __str__(self) -> str:
        return f"<@&{cast('str', self.data['role_id'])}>"


class MentionEveryone(MessageSegment):
    @override
    def __str__(self) -> str:
        return "@everyone"


class MentionHere(MessageSegment):
    @override
    def __str__(self) -> str:
        return "@here"


class Reply(MessageSegment):
    @override
    def __str__(self) -> str:
        return f"[reply: {cast('str', self.data['message_id'])}]"


class CardSegment(MessageSegment):
    @override
    def __str__(self) -> str:
        return "[card]"


class AttachmentSegment(MessageSegment):
    @override
    def __str__(self) -> str:
        return f"[attachment: {cast('str', self.data['id'])}]"


class StickerSegment(MessageSegment):
    @override
    def __str__(self) -> str:
        return f"[sticker: {cast('str', self.data['item_id'])}]"


class Message(BaseMessage[MessageSegment]):
    def __init__(
        self,
        message: (str | Iterable[MessageSegment] | MessageSegment | MessagePayload | None) = None,
    ) -> None:
        if isinstance(message, MessagePayload):
            super().__init__(self._segments_from_payload(message))
            return
        super().__init__(message)

    @classmethod
    @override
    def get_segment_class(cls) -> type[MessageSegment]:
        return MessageSegment

    @staticmethod
    @override
    def _construct(msg: str) -> Iterable[MessageSegment]:
        return [MessageSegment.text(msg)]

    @classmethod
    def from_payload(cls, payload: MessagePayload) -> "Message":
        return cls(payload)

    @staticmethod
    def _parse_content(payload: MessagePayload) -> list[MessageSegment]:
        content = payload.content
        mentioned_users = {_canonical_id(user_id) for user_id in payload.mentions}
        mentioned_roles = {_canonical_id(role_id) for role_id in payload.mention_roles}
        segments: list[MessageSegment] = []
        cursor = 0
        for match in _MENTION_PATTERN.finditer(content):
            segment: MessageSegment | None = None
            if (user_id := match.group("user")) and (
                canonical_user_id := _canonical_id(user_id)
            ) in mentioned_users:
                segment = MessageSegment.mention(canonical_user_id)
            elif (role_id := match.group("role")) and (
                canonical_role_id := _canonical_id(role_id)
            ) in mentioned_roles:
                segment = MessageSegment.mention_role(canonical_role_id)
            elif (broadcast := match.group("broadcast")) is not None and payload.mention_everyone:
                segment = (
                    MessageSegment.mention_everyone()
                    if broadcast == "@everyone"
                    else MessageSegment.mention_here()
                )
            if segment is None:
                continue
            if match.start() > cursor:
                segments.append(MessageSegment.text(content[cursor : match.start()]))
            segments.append(segment)
            cursor = match.end()
        if cursor < len(content):
            segments.append(MessageSegment.text(content[cursor:]))
        return segments

    @classmethod
    def _segments_from_payload(cls, payload: MessagePayload) -> list[MessageSegment]:
        segments: list[MessageSegment] = []
        if payload.reply_to_id is not None:
            segments.append(MessageSegment.reply(payload.reply_to_id))
        segments.extend(cls._parse_content(payload))
        if payload.card is not None:
            segments.append(MessageSegment.card(payload.card))
        segments.extend(MessageSegment.attachment(attachment) for attachment in payload.attachments)
        segments.extend(MessageSegment.sticker(sticker) for sticker in payload.sticker_items)
        return segments

    def to_message_create(
        self,
        *,
        nonce: str | None = None,
        visible_to_user_ids: list[str] | None = None,
        visible_role_ids: list[str] | None = None,
        visible_user_ids: list[str] | None = None,
    ) -> CreateMessage:
        content: list[str] = []
        reply_to_id: str | None = None
        card: CardPayload | None = None
        attachment_ids: list[str] = []
        sticker_items: list[StickerItemReference] = []

        for segment in self:
            data = cast("JsonObject", segment.data)
            if (wire_text := _wire_text(segment)) is not None:
                content.append(wire_text)
            elif segment.type == "reply":
                if reply_to_id is not None:
                    raise ValueError("NewtSpeak messages support only one reply segment")
                reply_to_id = cast("str", data["message_id"])
            elif segment.type == "card":
                if card is not None:
                    raise ValueError("NewtSpeak messages support only one card segment")
                card = cast("JsonObject", data["card"])
            elif segment.type == "attachment":
                attachment_ids.append(cast("str", data["id"]))
            elif segment.type == "sticker":
                sticker_items.append(StickerItemReference(item_id=cast("str", data["item_id"])))
            else:
                raise UnsupportedMessageSegment(segment.type)

        if len(sticker_items) > 1:
            raise ValueError("NewtSpeak messages support exactly one sticker segment")
        if sticker_items and ("".join(content).strip() or card is not None or attachment_ids):
            raise ValueError(
                "NewtSpeak sticker messages cannot include content, cards, or attachments"
            )

        request = CreateMessage(
            content="".join(content),
            card=card,
            reply_to_id=reply_to_id,
            attachment_ids=attachment_ids,
            sticker_items=sticker_items or None,
            visible_to_user_ids=visible_to_user_ids,
            visible_role_ids=visible_role_ids,
            visible_user_ids=visible_user_ids,
        )
        if nonce is not None:
            request = request.model_copy(update={"nonce": nonce})
        return request
