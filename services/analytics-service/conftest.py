"""Pytest fixtures for analytics-service tests."""

from pathlib import Path
import sys

import httpx
import pytest
import pytest_asyncio

SERVICE_ROOT = Path(__file__).resolve().parent
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from clients import ClassifiedLocation  # noqa: E402
from main import (  # noqa: E402
    app,
    get_location_grpc_client,
    get_photo_client,
    get_photographer_client,
)


class FakePhotographerClient:
    def __init__(self, photographers: list[str] | None = None, error: Exception | None = None):
        self._photographers = photographers if photographers is not None else ["alice", "bob"]
        self._error = error

    async def photographer_exists(self, photographer_id: str) -> bool:
        if self._error is not None:
            raise self._error
        return photographer_id in self._photographers

    async def list_all_photographers(self) -> list[str]:
        if self._error is not None:
            raise self._error
        return list(self._photographers)


class FakePhotoClient:
    def __init__(
        self,
        galleries: dict[str, dict[int, str]] | None = None,
        error: Exception | None = None,
    ):
        self._galleries = galleries if galleries is not None else {
            "alice": {
                0: "Paris, France",
                1: "Tunis, Tunisia",
                2: "Alexandria, Egypt",
                3: "Unknown place",
            },
            "bob": {
                0: "Paris, France",
                1: "Alexandria, VA, United States",
                2: "Springfield",
            },
        }
        self._error = error

    async def list_photographer_photos(self, display_name: str) -> list[int]:
        if self._error is not None:
            raise self._error
        return sorted(self._galleries.get(display_name, {}).keys())

    async def get_photo_location(self, display_name: str, photo_id: int) -> str:
        if self._error is not None:
            raise self._error
        return self._galleries.get(display_name, {}).get(photo_id, "")


class FakeLocationGrpcClient:
    _TABLE = {
        "Paris, France": ClassifiedLocation("Paris, France", "Paris", "France", "Europe", True),
        "Tunis, Tunisia": ClassifiedLocation("Tunis, Tunisia", "Tunis", "Tunisia", "Africa", True),
        "Alexandria, Egypt": ClassifiedLocation(
            "Alexandria, Egypt", "Alexandria", "Egypt", "Africa", True
        ),
        "Alexandria, VA, United States": ClassifiedLocation(
            "Alexandria, VA, United States", "Alexandria", "United States", "North America", True
        ),
        "Springfield": ClassifiedLocation("Springfield", "", "", "", False),
        "Unknown place": ClassifiedLocation("Unknown place", "", "", "", False),
    }

    def __init__(self, error: Exception | None = None):
        self._error = error

    async def classify_locations(self, locations: list[str]) -> list[ClassifiedLocation]:
        if self._error is not None:
            raise self._error
        return [
            self._TABLE.get(
                loc, ClassifiedLocation(loc, "", "", "", False)
            )
            for loc in locations
        ]


@pytest.fixture
def override_clients():
    """Allow tests to override upstream dependency clients cleanly."""
    def _apply(
        photographer=None,
        photo=None,
        location=None,
    ):
        if photographer is not None:
            app.dependency_overrides[get_photographer_client] = lambda: photographer
        if photo is not None:
            app.dependency_overrides[get_photo_client] = lambda: photo
        if location is not None:
            app.dependency_overrides[get_location_grpc_client] = lambda: location

    _apply(
        photographer=FakePhotographerClient(),
        photo=FakePhotoClient(),
        location=FakeLocationGrpcClient(),
    )
    yield _apply
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def async_client(override_clients):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
