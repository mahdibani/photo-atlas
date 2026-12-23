import pytest

from conftest import as_user, profile

ERIC, ALICE = as_user("sub-eric"), as_user("sub-alice")


@pytest.fixture
def eric(client):
    assert client.post("/photographers", json=profile("eric"), headers=ERIC).status_code == 201


def test_create_then_read(client):
    created = client.post("/photographers", json=profile("eric"), headers=ERIC)
    assert created.status_code == 201
    assert created.headers["Location"] == "/photographers/eric"
    assert client.get(created.headers["Location"]).json() == profile("eric")
    assert client.get("/photographers/me", headers=ERIC).json() == profile("eric")


def test_the_owner_is_never_returned(client, eric):
    assert "sub-eric" not in client.get("/photographers/eric").text


def test_user_without_profile(client):
    assert client.get("/photographers/me", headers=ERIC).status_code == 404


def test_name_is_unique_and_one_profile_per_user(client, eric):
    assert client.post("/photographers", json=profile("eric"), headers=ALICE).status_code == 409
    assert client.post("/photographers", json=profile("eric2"), headers=ERIC).status_code == 409


@pytest.mark.parametrize("name", ["", "me", "a" * 17, "a/b", "a b"])
def test_invalid_names(client, name):
    assert client.post("/photographers", json=profile(name), headers=ERIC).status_code == 422


def test_pages(client):
    for name in ("carol", "alice", "bob"):
        client.post("/photographers", json=profile(name), headers=as_user(name))
    first = client.get("/photographers?limit=2", headers=ERIC)
    assert [p["display_name"] for p in first.json()["items"]] == ["alice", "bob"]
    assert first.json()["has_more"] is True
    assert first.headers["X-Total-Count"] == "3"
    last = client.get("/photographers?limit=2&offset=2", headers=ERIC).json()
    assert [p["display_name"] for p in last["items"]] == ["carol"]
    assert last["has_more"] is False


@pytest.mark.parametrize("header", [{}, {"X-Userinfo": "not base64!"}, {"X-Userinfo": "e30="}])
def test_identity_is_required(client, header):
    assert client.get("/photographers", headers=header).status_code == 401
    assert client.post("/photographers", json=profile("eric"), headers=header).status_code == 401


def test_only_the_owner_can_change_a_profile(client, eric):
    changed = profile("eric", interests=["street"])
    assert client.put("/photographers/eric", json=changed, headers=ALICE).status_code == 403
    assert client.get("/photographers/eric").json()["interests"] == ["travel"]
    assert client.put("/photographers/eric", json=changed, headers=ERIC).status_code == 200
    assert client.get("/photographers/eric").json()["interests"] == ["street"]


def test_a_profile_cannot_be_renamed(client, eric):
    assert client.put("/photographers/eric", json=profile("other"), headers=ERIC).status_code == 400


def test_only_the_owner_can_delete_a_profile(client, eric):
    assert client.delete("/photographers/eric", headers=ALICE).status_code == 403
    assert client.delete("/photographers/eric", headers=ERIC).status_code == 204
    assert client.get("/photographers/eric").status_code == 404


def test_a_deleted_name_cannot_be_taken(client, eric):
    client.delete("/photographers/eric", headers=ERIC)
    assert client.post("/photographers", json=profile("eric"), headers=ALICE).status_code == 409
    assert client.get("/photographers", headers=ALICE).json()["total_count"] == 0
    # The user can start again with another name.
    assert client.post("/photographers", json=profile("eric2"), headers=ERIC).status_code == 201
