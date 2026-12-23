"""Tests for the Photo Location Analytics REST service."""

import importlib.util
from pathlib import Path
import sys

import grpc
import pytest

from clients import LocationGrpcClient
from config import Settings
from conftest import FakeLocationGrpcClient, FakePhotoClient, FakePhotographerClient
from exceptions import (
    UpstreamBadGatewayError,
    UpstreamTimeoutError,
    UpstreamUnavailableError,
)


@pytest.mark.asyncio
async def test_health(async_client):
    resp = await async_client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "healthy"}


@pytest.mark.asyncio
async def test_global_statistics_by_country(async_client):
    resp = await async_client.get("/api/v1/locations/statistics?group_by=country")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/json")
    assert resp.headers["x-total-count"] == "4"

    body = resp.json()
    assert body["group_by"] == "country"
    assert body["total_photos"] == 7
    assert body["classified_photos"] == 5
    assert body["unclassified_photos"] == 2
    assert body["total_groups"] == 4
    assert body["limit"] == 20
    assert body["offset"] == 0
    assert body["groups"] == [
        {"name": "France", "photo_count": 2, "unique_photographers": 2},
        {"name": "Egypt", "photo_count": 1, "unique_photographers": 1},
        {"name": "Tunisia", "photo_count": 1, "unique_photographers": 1},
        {"name": "United States", "photo_count": 1, "unique_photographers": 1},
    ]


@pytest.mark.asyncio
async def test_global_statistics_by_city_keeps_same_names_separate(async_client):
    resp = await async_client.get("/api/v1/locations/statistics?group_by=city")
    assert resp.status_code == 200
    groups = resp.json()["groups"]
    assert {"name": "Alexandria", "country": "Egypt", "photo_count": 1, "unique_photographers": 1} in groups
    assert {"name": "Alexandria", "country": "United States", "photo_count": 1, "unique_photographers": 1} in groups


@pytest.mark.asyncio
async def test_global_statistics_by_continent_and_pagination(async_client):
    resp = await async_client.get(
        "/api/v1/locations/statistics?group_by=continent&limit=1&offset=1"
    )
    assert resp.status_code == 200
    assert resp.headers["x-total-count"] == "3"
    body = resp.json()
    assert body["total_groups"] == 3
    assert body["limit"] == 1
    assert body["offset"] == 1
    assert body["groups"] == [
        {"name": "Europe", "photo_count": 2, "unique_photographers": 2}
    ]

    empty_page = await async_client.get(
        "/api/v1/locations/statistics?group_by=continent&limit=10&offset=99"
    )
    assert empty_page.status_code == 200
    assert empty_page.headers["x-total-count"] == "3"
    assert empty_page.json()["groups"] == []


@pytest.mark.asyncio
async def test_head_global_statistics(async_client):
    resp = await async_client.head("/api/v1/locations/statistics?group_by=country")
    assert resp.status_code == 200
    assert resp.headers["x-total-count"] == "4"
    assert resp.content == b""

    err_resp = await async_client.head("/api/v1/locations/statistics")
    assert err_resp.status_code == 400
    assert err_resp.content == b""


@pytest.mark.asyncio
async def test_photographer_statistics_nominal(async_client):
    resp = await async_client.get(
        "/api/v1/photographers/alice/locations/statistics?group_by=country"
    )
    assert resp.status_code == 200
    assert resp.headers["x-total-count"] == "3"
    body = resp.json()
    assert body["photographer_id"] == "alice"
    assert body["total_photos"] == 4
    assert body["classified_photos"] == 3
    assert body["unclassified_photos"] == 1
    assert body["groups"] == [
        {"name": "Egypt", "photo_count": 1, "percentage": 33.33},
        {"name": "France", "photo_count": 1, "percentage": 33.33},
        {"name": "Tunisia", "photo_count": 1, "percentage": 33.33},
    ]


@pytest.mark.asyncio
async def test_photographer_statistics_zero_classified_photos(async_client, override_clients):
    override_clients(
        photographer=FakePhotographerClient(["empty_user"]),
        photo=FakePhotoClient({"empty_user": {0: "Unknown place"}}),
        location=FakeLocationGrpcClient(),
    )
    resp = await async_client.get(
        "/api/v1/photographers/empty_user/locations/statistics?group_by=country"
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_photos"] == 1
    assert body["classified_photos"] == 0
    assert body["unclassified_photos"] == 1
    assert body["total_groups"] == 0
    assert body["groups"] == []


@pytest.mark.asyncio
async def test_photographer_not_found_returns_404(async_client):
    resp = await async_client.get(
        "/api/v1/photographers/nobody/locations/statistics?group_by=country"
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "PHOTOGRAPHER_NOT_FOUND"

    head_resp = await async_client.head(
        "/api/v1/photographers/nobody/locations/statistics?group_by=country"
    )
    assert head_resp.status_code == 404
    assert head_resp.content == b""


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    [
        "/api/v1/locations/statistics",
        "/api/v1/locations/statistics?group_by=planet",
        "/api/v1/locations/statistics?group_by=country&limit=0",
        "/api/v1/locations/statistics?group_by=country&limit=101",
        "/api/v1/locations/statistics?group_by=country&offset=-1",
        "/api/v1/photographers/%20%20/locations/statistics?group_by=country",
    ],
)
async def test_validation_errors_return_400(async_client, url):
    resp = await async_client.get(url)
    assert resp.status_code == 400
    body = resp.json()
    assert body["error"]["code"] == "INVALID_PARAMETER"
    assert body["error"]["message"]


@pytest.mark.asyncio
async def test_method_not_allowed_returns_405_with_allow_header(async_client):
    resp = await async_client.post("/api/v1/locations/statistics?group_by=country")
    assert resp.status_code == 405
    assert "GET" in resp.headers["allow"]
    assert "HEAD" in resp.headers["allow"]
    assert resp.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "exc,expected_status,expected_code",
    [
        (UpstreamBadGatewayError("bad upstream"), 502, "UPSTREAM_BAD_GATEWAY"),
        (UpstreamUnavailableError("down"), 503, "UPSTREAM_UNAVAILABLE"),
        (UpstreamTimeoutError("timed out"), 504, "UPSTREAM_TIMEOUT"),
    ],
)
async def test_upstream_failures_map_to_documented_status_codes(
    async_client, override_clients, exc, expected_status, expected_code
):
    override_clients(location=FakeLocationGrpcClient(error=exc))
    resp = await async_client.get("/api/v1/locations/statistics?group_by=country")
    assert resp.status_code == expected_status
    assert resp.json()["error"]["code"] == expected_code

    override_clients(photographer=FakePhotographerClient(error=exc))
    resp2 = await async_client.get("/api/v1/locations/statistics?group_by=country")
    assert resp2.status_code == expected_status

    override_clients(photo=FakePhotoClient(error=exc))
    resp3 = await async_client.get("/api/v1/locations/statistics?group_by=country")
    assert resp3.status_code == expected_status


@pytest.mark.asyncio
async def test_real_grpc_integration_with_location_service(async_client, override_clients):
    """Verify end-to-end REST -> real gRPC LocationClassifier call."""
    grpc_service_dir = Path(__file__).resolve().parent.parent / "location-service"
    if not grpc_service_dir.is_dir():
        pytest.skip("location-service sources not available (e.g. inside the Docker image)")
    pytest.importorskip("geonamescache")
    sys.path.insert(0, str(grpc_service_dir))
    try:
        loc_config_spec = importlib.util.spec_from_file_location(
            "loc_svc_config", grpc_service_dir / "config.py"
        )
        loc_config = importlib.util.module_from_spec(loc_config_spec)
        loc_config_spec.loader.exec_module(loc_config)

        loc_server_spec = importlib.util.spec_from_file_location(
            "loc_svc_server", grpc_service_dir / "server.py"
        )
        loc_server = importlib.util.module_from_spec(loc_server_spec)
        loc_server_spec.loader.exec_module(loc_server)

        import location_pb2_grpc

        server = grpc.aio.server()
        servicer = loc_server.LocationClassifierServicer(
            loc_config.Settings(
                grpc_port=0,
                country_aliases_path=loc_config.DEFAULT_ALIASES_PATH,
                max_concurrent_requests=64,
            )
        )
        location_pb2_grpc.add_LocationClassifierServicer_to_server(servicer, server)
        port = server.add_insecure_port("127.0.0.1:0")
        await server.start()

        try:
            real_grpc_client = LocationGrpcClient(
                Settings(location_grpc_host="127.0.0.1", location_grpc_port=port)
            )
            override_clients(location=real_grpc_client)
            resp = await async_client.get("/api/v1/locations/statistics?group_by=country")
            assert resp.status_code == 200
            body = resp.json()
            assert body["classified_photos"] == 5
            assert body["unclassified_photos"] == 2
        finally:
            await server.stop(grace=0)
    finally:
        if str(grpc_service_dir) in sys.path:
            sys.path.remove(str(grpc_service_dir))
