"""Photos in MongoDB. The image and its description are in the same document."""

from datetime import datetime, timezone

from pymongo import AsyncMongoClient, ReturnDocument

from models import Attributes, Description

NO_IMAGE = {"image": 0, "_id": 0}


class PhotoStore:
    def __init__(self, client: AsyncMongoClient, database: str) -> None:
        self._photos = client[database]["photos"]
        self._counters = client[database]["counters"]

    async def prepare(self) -> None:
        await self._photos.create_index([("display_name", 1), ("photo_id", 1)], unique=True)

    async def add(self, display_name: str, image: bytes, media_type: str, tags: list[str]) -> int:
        """Store a photo and return its number: 1, 2, 3... for each photographer."""
        # $inc is atomic: two uploads at the same time never get the same number.
        counter = await self._counters.find_one_and_update(
            {"_id": display_name},
            {"$inc": {"last_id": 1}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        await self._photos.insert_one(
            {
                "display_name": display_name,
                "photo_id": counter["last_id"],
                "image": image,
                "media_type": media_type,
                "tags": tags,
                "created_at": datetime.now(timezone.utc),
                **Description().model_dump(),
            }
        )
        return counter["last_id"]

    async def ids(self, display_name: str, offset: int, limit: int) -> list[int]:
        cursor = self._photos.find({"display_name": display_name}, {"photo_id": 1})
        return [p["photo_id"] async for p in cursor.sort("photo_id").skip(offset).limit(limit)]

    async def count(self, display_name: str) -> int:
        return await self._photos.count_documents({"display_name": display_name})

    async def image(self, display_name: str, photo_id: int) -> tuple[bytes, str] | None:
        photo = await self._photos.find_one(_key(display_name, photo_id), {"image": 1, "media_type": 1})
        return (photo["image"], photo["media_type"]) if photo else None

    async def attributes(self, display_name: str, photo_id: int) -> Attributes | None:
        photo = await self._photos.find_one(_key(display_name, photo_id), NO_IMAGE)
        return Attributes(**photo) if photo else None

    async def describe(self, display_name: str, photo_id: int, description: Description) -> Attributes | None:
        photo = await self._photos.find_one_and_update(
            _key(display_name, photo_id),
            {"$set": description.model_dump()},
            projection=NO_IMAGE,
            return_document=ReturnDocument.AFTER,
        )
        return Attributes(**photo) if photo else None

    async def delete(self, display_name: str, photo_id: int) -> bool:
        return (await self._photos.delete_one(_key(display_name, photo_id))).deleted_count == 1


def _key(display_name: str, photo_id: int) -> dict:
    return {"display_name": display_name, "photo_id": photo_id}
