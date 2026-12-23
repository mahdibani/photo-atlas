"""Representations sent and received by the API."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, StringConstraints


def _text(max_length: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, max_length=max_length)]


class Description(BaseModel):
    """What the photographer writes about a photo."""

    title: _text(100) = ""
    comment: _text(200) = ""
    location: _text(100) = ""


class Attributes(Description):
    photo_id: int
    display_name: str
    tags: list[str]
    created_at: datetime


class PhotoLink(BaseModel):
    photo_id: int
    link: str


class PhotoPage(BaseModel):
    items: list[PhotoLink]
    has_more: bool
    total_count: int
