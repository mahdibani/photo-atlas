"""Profiles in MongoDB.

A document is a profile, with the display name as _id and the owner (the claim
"sub" of the user who created it). The owner never leaves this service.
"""

from pymongo import AsyncMongoClient
from pymongo.errors import DuplicateKeyError

from models import Profile

ACTIVE = {"deleted": {"$ne": True}}


class AlreadyExists(Exception):
    """The name is taken, or the user already has a profile."""


class ProfileStore:
    def __init__(self, client: AsyncMongoClient, database: str) -> None:
        self._profiles = client[database]["profiles"]

    async def prepare(self) -> None:
        """One profile per user. Deleted profiles have no owner, so they do not count."""
        await self._profiles.create_index(
            "owner", unique=True, partialFilterExpression={"owner": {"$exists": True}}
        )

    async def create(self, profile: Profile, owner: str) -> None:
        document = {"_id": profile.display_name, "owner": owner, **_fields(profile)}
        try:
            await self._profiles.insert_one(document)
        except DuplicateKeyError as exc:
            raise AlreadyExists from exc

    async def get(self, display_name: str) -> Profile | None:
        return _profile(await self._profiles.find_one({"_id": display_name, **ACTIVE}))

    async def get_by_owner(self, owner: str) -> Profile | None:
        return _profile(await self._profiles.find_one({"owner": owner}))

    async def names(self, offset: int, limit: int) -> list[str]:
        cursor = self._profiles.find(ACTIVE, {"_id": 1}).sort("_id").skip(offset).limit(limit)
        return [document["_id"] async for document in cursor]

    async def count(self) -> int:
        return await self._profiles.count_documents(ACTIVE)

    async def replace(self, profile: Profile, owner: str) -> bool:
        """Return False if this owner has no profile with this name."""
        result = await self._profiles.update_one(
            {"_id": profile.display_name, "owner": owner}, {"$set": _fields(profile)}
        )
        return result.matched_count == 1

    async def delete(self, display_name: str, owner: str) -> bool:
        """Erase the personal data but keep the name reserved.

        Otherwise somebody else could take the name and become the owner of the
        photos that are still in the gallery.
        """
        result = await self._profiles.replace_one(
            {"_id": display_name, "owner": owner}, {"deleted": True}
        )
        return result.matched_count == 1


def _fields(profile: Profile) -> dict:
    return profile.model_dump(exclude={"display_name"})


def _profile(document: dict | None) -> Profile | None:
    if document is None:
        return None
    return Profile(display_name=document["_id"], **{k: document[k] for k in ("first_name", "last_name", "interests")})
