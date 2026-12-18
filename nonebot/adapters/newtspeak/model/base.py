from collections.abc import Mapping
from typing import ClassVar

from pydantic import BaseModel, ConfigDict
from pydantic import JsonValue as JsonValue

type JsonObject = dict[str, JsonValue]
type QueryValue = str | int | float | list[str | int | float]
type Query = Mapping[str, QueryValue]


class NewtSpeakModel(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow")


class NewtSpeakRequest(NewtSpeakModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")
