"""Upstream HTTP and gRPC clients for Photo Location Analytics."""

import base64
from dataclasses import dataclass
import json

import grpc
import httpx

from config import Settings
from semantic import PhotoDescription
from exceptions import (
    UpstreamBadGatewayError,
    UpstreamTimeoutError,
    UpstreamUnavailableError,
)
import location_pb2
import location_pb2_grpc


@dataclass(frozen=True)
class ClassifiedLocation:
    """Typed representation of a LocationClassification gRPC result."""

    original: str
    city: str
    country: str
    continent: str
    classified: bool


def build_userinfo(sub: str) -> str:
    """Build an X-Userinfo header value: a JSON object encoded in Base64."""
    return base64.b64encode(json.dumps({"sub": sub}).encode("utf-8")).decode("ascii")


class PhotographerServiceClient:
    """Async HTTP client for the existing Photographer service."""

    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        self._base_url = settings.photographer_base_url
        # The photographer service requires X-Userinfo, normally added by APISIX.
        # This call stays inside the cluster and does not go through the gateway,
        # so the service states its own identity.
        self._headers = {"X-Userinfo": build_userinfo(settings.service_identity)}
        self._timeout = settings.http_timeout_seconds
        self._external_client = client

    async def _get(self, path: str, params: dict | None = None) -> httpx.Response:
        try:
            if self._external_client is not None:
                return await self._external_client.get(
                    f"{self._base_url}{path}",
                    params=params,
                    headers=self._headers,
                    timeout=self._timeout,
                )
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                return await client.get(
                    f"{self._base_url}{path}", params=params, headers=self._headers
                )
        except httpx.TimeoutException as exc:
            raise UpstreamTimeoutError(f"Photographer service timed out: {exc}") from exc
        except httpx.RequestError as exc:
            raise UpstreamUnavailableError(
                f"Photographer service is unavailable: {exc}"
            ) from exc

    async def photographer_exists(self, photographer_id: str) -> bool:
        resp = await self._get(f"/photographers/{photographer_id}")
        if resp.status_code == 200:
            return True
        if resp.status_code == 404:
            return False
        if resp.status_code == 503:
            raise UpstreamUnavailableError("Photographer service returned 503.")
        raise UpstreamBadGatewayError(
            f"Photographer service returned unexpected status {resp.status_code}."
        )

    async def list_all_photographers(self) -> list[str]:
        display_names: list[str] = []
        offset = 0
        limit = 100
        while True:
            resp = await self._get("/photographers", params={"offset": offset, "limit": limit})
            if resp.status_code == 503:
                raise UpstreamUnavailableError("Photographer service returned 503.")
            if resp.status_code != 200:
                raise UpstreamBadGatewayError(
                    f"Photographer service returned unexpected status {resp.status_code}."
                )
            try:
                payload = resp.json()
                items = payload["items"]
            except (ValueError, KeyError, TypeError) as exc:
                raise UpstreamBadGatewayError(
                    f"Invalid JSON from Photographer service: {exc}"
                ) from exc

            for item in items:
                if not isinstance(item, dict) or "display_name" not in item:
                    raise UpstreamBadGatewayError("Missing display_name in Photographer response.")
                display_names.append(item["display_name"])

            if not payload.get("has_more", False) or not items:
                break
            offset += len(items)
        return display_names


class PhotoServiceClient:
    """Async HTTP client for the existing Photo service."""

    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        self._base_url = settings.photo_base_url
        self._timeout = settings.http_timeout_seconds
        self._external_client = client

    async def _get(self, path: str, params: dict | None = None) -> httpx.Response:
        try:
            if self._external_client is not None:
                return await self._external_client.get(
                    f"{self._base_url}{path}", params=params, timeout=self._timeout
                )
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                return await client.get(f"{self._base_url}{path}", params=params)
        except httpx.TimeoutException as exc:
            raise UpstreamTimeoutError(f"Photo service timed out: {exc}") from exc
        except httpx.RequestError as exc:
            raise UpstreamUnavailableError(f"Photo service is unavailable: {exc}") from exc

    async def list_photographer_photos(self, display_name: str) -> list[int]:
        photo_ids: list[int] = []
        offset = 0
        limit = 100
        while True:
            resp = await self._get(
                f"/gallery/{display_name}", params={"offset": offset, "limit": limit}
            )
            if resp.status_code == 404:
                return []
            if resp.status_code == 503:
                raise UpstreamUnavailableError("Photo service returned 503.")
            if resp.status_code != 200:
                raise UpstreamBadGatewayError(
                    f"Photo service returned unexpected status {resp.status_code}."
                )
            try:
                payload = resp.json()
                items = payload["items"]
            except (ValueError, KeyError, TypeError) as exc:
                raise UpstreamBadGatewayError(
                    f"Invalid JSON from Photo service: {exc}"
                ) from exc

            for item in items:
                if not isinstance(item, dict) or "photo_id" not in item:
                    raise UpstreamBadGatewayError("Missing photo_id in Photo gallery response.")
                photo_ids.append(int(item["photo_id"]))

            if not payload.get("has_more", False) or not items:
                break
            offset += len(items)
        return photo_ids

    async def get_photo_location(self, display_name: str, photo_id: int) -> str:
        resp = await self._get(f"/photo/{display_name}/{photo_id}/attributes")
        if resp.status_code == 503:
            raise UpstreamUnavailableError("Photo service returned 503.")
        if resp.status_code != 200:
            raise UpstreamBadGatewayError(
                f"Photo attributes returned unexpected status {resp.status_code}."
            )
        try:
            payload = resp.json()
            location = payload.get("location", "")
            if not isinstance(location, str):
                raise TypeError("location must be a string")
            return location
        except (ValueError, TypeError) as exc:
            raise UpstreamBadGatewayError(
                f"Invalid attributes JSON from Photo service: {exc}"
            ) from exc


    async def get_photo_description(self, display_name: str, photo_id: int) -> PhotoDescription:
        resp = await self._get(f"/photo/{display_name}/{photo_id}/attributes")
        if resp.status_code == 503:
            raise UpstreamUnavailableError("Photo service returned 503.")
        if resp.status_code != 200:
            raise UpstreamBadGatewayError(
                f"Photo attributes returned unexpected status {resp.status_code}."
            )
        try:
            payload = resp.json()
            title = payload.get("title", "") or ""
            comment = payload.get("comment", "") or ""
            if not isinstance(title, str) or not isinstance(comment, str):
                raise TypeError("title and comment must be strings")
        except (ValueError, TypeError, AttributeError) as exc:
            raise UpstreamBadGatewayError(
                f"Invalid attributes JSON from Photo service: {exc}"
            ) from exc
        return PhotoDescription(photo_id=photo_id, title=title, comment=comment)


class LocationGrpcClient:
    """Async gRPC client for the LocationClassifier service."""

    BATCH_SIZE = 1000

    def __init__(self, settings: Settings) -> None:
        self._target = settings.location_grpc_target
        self._timeout = settings.grpc_timeout_seconds

    async def classify_locations(self, locations: list[str]) -> list[ClassifiedLocation]:
        if not locations:
            return []

        results: list[ClassifiedLocation] = []
        async with grpc.aio.insecure_channel(self._target) as channel:
            stub = location_pb2_grpc.LocationClassifierStub(channel)
            for i in range(0, len(locations), self.BATCH_SIZE):
                batch = locations[i : i + self.BATCH_SIZE]
                try:
                    resp = await stub.ClassifyLocations(
                        location_pb2.ClassifyLocationsRequest(locations=batch),
                        timeout=self._timeout,
                    )
                except grpc.aio.AioRpcError as exc:
                    code = exc.code()
                    if code == grpc.StatusCode.DEADLINE_EXCEEDED:
                        raise UpstreamTimeoutError(
                            f"Location classification gRPC timed out: {exc.details()}"
                        ) from exc
                    if code in (
                        grpc.StatusCode.UNAVAILABLE,
                        grpc.StatusCode.RESOURCE_EXHAUSTED,
                    ):
                        raise UpstreamUnavailableError(
                            f"Location classification gRPC unavailable: {exc.details()}"
                        ) from exc
                    raise UpstreamBadGatewayError(
                        f"Location classification gRPC failed ({code.name}): {exc.details()}"
                    ) from exc

                for item in resp.results:
                    results.append(
                        ClassifiedLocation(
                            original=item.original,
                            city=item.city,
                            country=item.country,
                            continent=item.continent,
                            classified=(item.status == location_pb2.CLASSIFIED),
                        )
                    )
        return results
