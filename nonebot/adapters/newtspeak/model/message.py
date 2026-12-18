from .base import NewtSpeakModel

__all__ = (
    "AttachmentContentUpload",
    "MessageStreamAppendResult",
    "UploadLimit",
)


class AttachmentContentUpload(NewtSpeakModel):
    attachment_id: str
    size: int
    uploaded: bool
    width: int | None = None
    height: int | None = None


class UploadLimit(NewtSpeakModel):
    guild_id: str
    effective_bytes: int


class MessageStreamAppendResult(NewtSpeakModel):
    seq: int
    content_length: int
