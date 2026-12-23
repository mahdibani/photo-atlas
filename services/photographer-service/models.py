"""Representations sent and received by the API."""

from typing import Annotated

from pydantic import BaseModel, StringConstraints, field_validator

# Used in URLs, so only simple characters are allowed.
DisplayName = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,16}$")]
PersonName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
Interest = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]

RESERVED_NAMES = {"me"}  # /photographers/me is the profile of the current user


class Profile(BaseModel):
    display_name: DisplayName
    first_name: PersonName
    last_name: PersonName
    interests: list[Interest] = []

    @field_validator("display_name")
    @classmethod
    def refuse_reserved_names(cls, value: str) -> str:
        if value.lower() in RESERVED_NAMES:
            raise ValueError("this name is reserved")
        return value


class ProfileLink(BaseModel):
    display_name: str
    link: str


class ProfilePage(BaseModel):
    items: list[ProfileLink]
    has_more: bool
    total_count: int
