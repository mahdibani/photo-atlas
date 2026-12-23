from pathlib import Path

import httpx
import pytest

import config
from conftest import as_user, picture, use_photographer_service

ERIC, ALICE, NOBODY = as_user("sub-eric"), as_user("sub-alice"), as_user("sub-without-profile")
DESCRIPTION = {"title": "Summer swim", "comment": "warm water", "location": "Barcelona, Spain"}


def upload(client, headers=ERIC, image=None, gallery="eric"):
    return client.post(f"/gallery/{gallery}", files={"file": ("a.jpg", image or picture())}, headers=headers)


@pytest.mark.parametrize("kind", ["JPEG", "PNG"])
def test_upload_then_read(client, kind):
    created = upload(client, image=picture(kind))
    assert created.status_code == 201
    assert created.headers["Location"] == "/photo/eric/1"
    image = client.get("/photo/eric/1")
    assert image.content == picture(kind)
    assert image.headers["Content-Type"] == f"image/{kind.lower()}"
    attributes = client.get("/photo/eric/1/attributes").json()
    assert attributes["tags"] == ["landscape", "blue"]
    assert attributes["title"] == attributes["comment"] == attributes["location"] == ""


def test_describe(client):
    upload(client)
    assert client.put("/photo/eric/1/attributes", json=DESCRIPTION, headers=ERIC).status_code == 200
    attributes = client.get("/photo/eric/1/attributes").json()
    assert {key: attributes[key] for key in DESCRIPTION} == DESCRIPTION
    assert attributes["tags"] == ["landscape", "blue"]


def test_pages(client):
    for _ in range(3):
        upload(client)
    first = client.get("/gallery/eric?limit=2")
    assert [p["photo_id"] for p in first.json()["items"]] == [1, 2]
    assert first.json()["has_more"] is True
    assert first.headers["X-Total-Count"] == "3"
    assert client.get("/gallery/eric?limit=2&offset=2").json()["has_more"] is False


def test_galleries_are_separate(client):
    upload(client)
    assert upload(client, ALICE, gallery="alice").json()["photo_id"] == 1
    assert client.get("/gallery/alice").json()["total_count"] == 1


def test_a_number_is_never_used_twice(client):
    upload(client)
    assert client.delete("/photo/eric/1", headers=ERIC).status_code == 204
    assert client.get("/photo/eric/1").status_code == 404
    assert upload(client).json()["photo_id"] == 2


@pytest.mark.parametrize("user, expected", [({}, 401), (ALICE, 403), (NOBODY, 403)])
def test_only_the_owner_can_change_a_gallery(client, user, expected):
    upload(client)
    assert upload(client, user).status_code == expected
    assert client.put("/photo/eric/1/attributes", json=DESCRIPTION, headers=user).status_code == expected
    assert client.delete("/photo/eric/1", headers=user).status_code == expected
    assert client.get("/gallery/eric").json()["total_count"] == 1
    assert client.get("/photo/eric/1/attributes").json()["title"] == ""


@pytest.mark.parametrize("image", [b"not an image", b"<svg onload=alert(1)>", picture()[:100]])
def test_refuses_invalid_images(client, image):
    assert upload(client, image=image).status_code == 400


def test_refuses_large_images(client):
    assert upload(client, image=b"x" * (config.MAX_IMAGE_BYTES + 1)).status_code == 413


def test_not_found(client):
    assert client.get("/gallery/nobody").status_code == 404
    assert client.get("/photo/eric/1").status_code == 404
    assert client.get("/photo/eric/1/attributes").status_code == 404
    assert client.put("/photo/eric/1/attributes", json=DESCRIPTION, headers=ERIC).status_code == 404
    assert client.delete("/photo/eric/1", headers=ERIC).status_code == 404


def test_upload_works_without_the_tags_service(client, tags_server):
    tags_server.stop(0).wait()
    assert upload(client).status_code == 201
    assert client.get("/photo/eric/1/attributes").json()["tags"] == []


def test_photographer_service_down(client):
    def down(request):
        raise httpx.ConnectError("down")

    use_photographer_service(down)
    assert client.get("/gallery/eric").status_code == 503
    assert upload(client).status_code == 503


def test_contract_is_the_same_as_in_tags_service():
    here = Path(__file__).resolve().parent
    original = here.parent / "tags-service" / "proto" / "tags.proto"
    if not original.is_file():
        pytest.skip("tags-service sources not available (e.g. inside the Docker image)")
    assert (here / "proto" / "tags.proto").read_text() == original.read_text()
