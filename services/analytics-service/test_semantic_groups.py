"""Tests for the semantic grouping of photos (title + comment)."""

import os
from pathlib import Path

import pytest

from conftest import FakePhotographerClient
from exceptions import UpstreamBadGatewayError
from main import app, get_embedder, get_photo_client
from semantic import PhotoDescription, TextEmbedder, cosine, group_by_meaning

# Each topic is one direction of a 3-dimensional space.
_TOPICS = {
    "sea": ["sunset", "beach", "sea", "waves", "ocean"],
    "city": ["city", "street", "streets", "downtown", "traffic"],
    "animal": ["cat", "dog", "pet"],
}


class FakeEmbedder:
    """Deterministic embedder: counts the topic words found in each text."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            words = text.lower().replace(".", " ").split()
            vectors.append([float(sum(w in keywords for w in words)) for keywords in _TOPICS.values()])
        return vectors


class FakeDescribedPhotoClient:
    def __init__(self, galleries=None, error=None):
        self._galleries = galleries if galleries is not None else {
            "alice": {
                0: ("Sunset on the beach", ""),
                1: ("City streets", "at night"),
                2: ("Waves", "the sea at sunset"),
                3: ("", ""),
                4: ("Downtown", "traffic in the city"),
            },
            "bob": {},
        }
        self._error = error

    async def list_photographer_photos(self, display_name: str) -> list[int]:
        return sorted(self._galleries.get(display_name, {}).keys())

    async def get_photo_description(self, display_name: str, photo_id: int) -> PhotoDescription:
        if self._error is not None:
            raise self._error
        title, comment = self._galleries[display_name][photo_id]
        return PhotoDescription(photo_id=photo_id, title=title, comment=comment)


@pytest.fixture
def semantic_clients(override_clients):
    override_clients(photographer=FakePhotographerClient(), photo=FakeDescribedPhotoClient())
    app.dependency_overrides[get_embedder] = lambda: FakeEmbedder()


def test_cosine():
    assert cosine([1.0, 0.0], [2.0, 0.0]) == pytest.approx(1.0)
    assert cosine([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert cosine([0.0, 0.0], [1.0, 0.0]) == 0.0


def test_group_by_meaning_uses_threshold():
    vectors = [[1.0, 0.0], [0.9, 0.1], [0.0, 1.0]]
    assert group_by_meaning(vectors, threshold=0.5) == [[0, 1], [2]]
    # A threshold above every similarity keeps each vector alone.
    assert group_by_meaning(vectors, threshold=1.01) == [[0], [1], [2]]
    assert group_by_meaning([], threshold=0.5) == []


def test_photo_description_text_joins_title_and_comment():
    assert PhotoDescription(0, "Sunset", "on the beach").text == "Sunset. on the beach"
    assert PhotoDescription(0, " ", "").text == ""


@pytest.mark.asyncio
async def test_semantic_groups_nominal(async_client, semantic_clients):
    resp = await async_client.get("/api/v1/photographers/alice/semantic-groups")
    assert resp.status_code == 200
    body = resp.json()
    assert resp.headers["X-Total-Count"] == "2"
    assert body["total_photos"] == 5
    assert body["described_photos"] == 4
    assert body["undescribed_photo_ids"] == [3]
    groups = {tuple(p["photo_id"] for p in g["photos"]) for g in body["groups"]}
    assert groups == {(0, 2), (1, 4)}
    for group in body["groups"]:
        assert group["photo_count"] == 2
        assert group["label"] in {p["title"] for p in group["photos"]}


@pytest.mark.asyncio
async def test_semantic_groups_pagination_and_head(async_client, semantic_clients):
    resp = await async_client.get("/api/v1/photographers/alice/semantic-groups?limit=1&offset=1")
    assert resp.status_code == 200
    assert resp.headers["X-Total-Count"] == "2"
    assert len(resp.json()["groups"]) == 1

    head = await async_client.head("/api/v1/photographers/alice/semantic-groups")
    assert head.status_code == 200
    assert head.headers["X-Total-Count"] == "2"
    assert head.content == b""


@pytest.mark.asyncio
async def test_semantic_groups_empty_gallery(async_client, semantic_clients):
    resp = await async_client.get("/api/v1/photographers/bob/semantic-groups")
    assert resp.status_code == 200
    assert resp.json()["total_groups"] == 0
    assert resp.json()["groups"] == []


@pytest.mark.asyncio
async def test_semantic_groups_unknown_photographer(async_client, semantic_clients):
    resp = await async_client.get("/api/v1/photographers/nobody/semantic-groups")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "PHOTOGRAPHER_NOT_FOUND"


@pytest.mark.asyncio
async def test_semantic_groups_invalid_limit(async_client, semantic_clients):
    resp = await async_client.get("/api/v1/photographers/alice/semantic-groups?limit=0")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "INVALID_PARAMETER"


@pytest.mark.asyncio
async def test_semantic_groups_upstream_error(async_client, override_clients, semantic_clients):
    override_clients(photo=FakeDescribedPhotoClient(error=UpstreamBadGatewayError("boom")))
    resp = await async_client.get("/api/v1/photographers/alice/semantic-groups")
    assert resp.status_code == 502


@pytest.mark.asyncio
async def test_semantic_groups_model_unavailable(async_client, semantic_clients, tmp_path):
    app.dependency_overrides[get_embedder] = lambda: TextEmbedder(str(tmp_path / "missing"))
    resp = await async_client.get("/api/v1/photographers/alice/semantic-groups")
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "EMBEDDING_UNAVAILABLE"


def test_real_model_groups_similar_descriptions():
    """Runs only where the model is installed (Docker image), skipped in CI."""
    pytest.importorskip("model2vec")
    model_path = os.getenv("EMBEDDING_MODEL_PATH", "/app/model")
    if not Path(model_path).is_dir():
        pytest.skip("embedding model not downloaded")
    vectors = TextEmbedder(model_path).embed(
        [
            "Sunset over the beach",
            "Busy streets of Tokyo at night",
            "Sun going down at the ocean",
            "City lights and traffic downtown",
        ]
    )
    assert group_by_meaning(vectors, threshold=0.4) == [[0, 2], [1, 3]]
