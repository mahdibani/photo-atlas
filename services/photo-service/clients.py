"""Clients of photographer-service (HTTP) and tags-service (gRPC)."""

import logging
from urllib.parse import quote

import grpc
import httpx
from fastapi import HTTPException, status

import tags_pb2
import tags_pb2_grpc

logger = logging.getLogger(__name__)


class PhotographerClient:
    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http

    async def exists(self, display_name: str) -> bool:
        response = await self._get(f"/photographers/{quote(display_name, safe='')}")
        return response.status_code == status.HTTP_200_OK

    async def name_of(self, userinfo: str) -> str | None:
        """Name of the profile of this user, or None if the user has no profile."""
        response = await self._get("/photographers/me", {"X-Userinfo": userinfo})
        if response.status_code == status.HTTP_401_UNAUTHORIZED:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing or invalid identity")
        if response.status_code == status.HTTP_404_NOT_FOUND:
            return None
        return response.json()["display_name"]

    async def _get(self, path: str, headers: dict[str, str] | None = None) -> httpx.Response:
        try:
            response = await self._http.get(path, headers=headers)
        except httpx.RequestError as exc:
            logger.error("photographer-service cannot be reached: %r", exc)
            response = None
        if response is None or response.status_code >= 500:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The photographer service is unavailable")
        return response


class TagsClient:
    def __init__(self, channel: grpc.aio.Channel, timeout: float) -> None:
        self._stub = tags_pb2_grpc.TaggerStub(channel)
        self._timeout = timeout

    async def tags_of(self, image: bytes) -> list[str]:
        """Tags are not essential: without them, the upload still works."""
        try:
            response = await self._stub.TagImage(tags_pb2.TagImageRequest(image=image), timeout=self._timeout)
        except grpc.aio.AioRpcError as exc:
            logger.warning("photo stored without tags: %s %s", exc.code().name, exc.details())
            return []
        return list(response.tags)
