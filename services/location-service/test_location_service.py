"""Tests for the Location Classification gRPC service."""

import grpc
import pytest

import location_pb2


@pytest.mark.asyncio
async def test_classify_city_and_country_nominal(grpc_stub):
    resp = await grpc_stub.ClassifyLocations(
        location_pb2.ClassifyLocationsRequest(
            locations=["Paris, France", "Tunis, Tunisia", "Tokyo, Japan"]
        )
    )
    assert len(resp.results) == 3

    assert resp.results[0].original == "Paris, France"
    assert resp.results[0].city == "Paris"
    assert resp.results[0].country == "France"
    assert resp.results[0].continent == "Europe"
    assert resp.results[0].status == location_pb2.CLASSIFIED

    assert resp.results[1].city == "Tunis"
    assert resp.results[1].country == "Tunisia"
    assert resp.results[1].continent == "Africa"
    assert resp.results[1].status == location_pb2.CLASSIFIED

    assert resp.results[2].city == "Tokyo"
    assert resp.results[2].country == "Japan"
    assert resp.results[2].continent == "Asia"
    assert resp.results[2].status == location_pb2.CLASSIFIED


@pytest.mark.asyncio
async def test_classify_normalizes_whitespace_and_case_preserving_original(grpc_stub):
    raw = "  paris ,  FRANCE  "
    resp = await grpc_stub.ClassifyLocations(
        location_pb2.ClassifyLocationsRequest(locations=[raw])
    )
    assert len(resp.results) == 1
    r = resp.results[0]
    assert r.original == raw
    assert r.city == "Paris"
    assert r.country == "France"
    assert r.continent == "Europe"
    assert r.status == location_pb2.CLASSIFIED


@pytest.mark.asyncio
async def test_classify_country_aliases_and_country_or_continent_only(grpc_stub):
    resp = await grpc_stub.ClassifyLocations(
        location_pb2.ClassifyLocationsRequest(
            locations=["New York, USA", "London, UK", "France", "Africa"]
        )
    )
    assert [r.status for r in resp.results] == [
        location_pb2.CLASSIFIED,
        location_pb2.CLASSIFIED,
        location_pb2.CLASSIFIED,
        location_pb2.CLASSIFIED,
    ]
    assert resp.results[0].country == "United States"
    assert resp.results[0].continent == "North America"
    assert resp.results[1].country == "United Kingdom"
    assert resp.results[2].city == ""
    assert resp.results[2].country == "France"
    assert resp.results[2].continent == "Europe"
    assert resp.results[3].city == ""
    assert resp.results[3].country == ""
    assert resp.results[3].continent == "Africa"


@pytest.mark.asyncio
async def test_classify_ambiguous_and_unresolved_do_not_fail_batch(grpc_stub):
    resp = await grpc_stub.ClassifyLocations(
        location_pb2.ClassifyLocationsRequest(
            locations=[
                "Springfield",
                "Alexandria",
                "Alexandria, Egypt",
                "Unknown place",
                "",
                "   ",
            ]
        )
    )
    assert len(resp.results) == 6
    assert resp.results[0].status == location_pb2.AMBIGUOUS
    assert resp.results[1].status == location_pb2.AMBIGUOUS
    assert resp.results[2].status == location_pb2.CLASSIFIED
    assert resp.results[2].city == "Alexandria"
    assert resp.results[2].country == "Egypt"
    assert resp.results[3].status == location_pb2.UNRESOLVED
    assert resp.results[4].status == location_pb2.UNRESOLVED
    assert resp.results[5].status == location_pb2.UNRESOLVED


@pytest.mark.asyncio
async def test_classify_empty_batch_returns_empty_results(grpc_stub):
    resp = await grpc_stub.ClassifyLocations(
        location_pb2.ClassifyLocationsRequest(locations=[])
    )
    assert list(resp.results) == []


@pytest.mark.asyncio
async def test_classify_batch_exceeding_1000_returns_invalid_argument(grpc_stub):
    with pytest.raises(grpc.aio.AioRpcError) as exc_info:
        await grpc_stub.ClassifyLocations(
            location_pb2.ClassifyLocationsRequest(locations=["Paris, France"] * 1001)
        )
    assert exc_info.value.code() == grpc.StatusCode.INVALID_ARGUMENT


@pytest.mark.asyncio
async def test_classify_oversized_location_returns_invalid_argument(grpc_stub):
    oversized = "a" * 257
    with pytest.raises(grpc.aio.AioRpcError) as exc_info:
        await grpc_stub.ClassifyLocations(
            location_pb2.ClassifyLocationsRequest(locations=[oversized])
        )
    assert exc_info.value.code() == grpc.StatusCode.INVALID_ARGUMENT


@pytest.mark.asyncio
async def test_classify_unavailable_dataset_returns_unavailable(unavailable_grpc_stub):
    with pytest.raises(grpc.aio.AioRpcError) as exc_info:
        await unavailable_grpc_stub.ClassifyLocations(
            location_pb2.ClassifyLocationsRequest(locations=["Paris, France"])
        )
    assert exc_info.value.code() == grpc.StatusCode.UNAVAILABLE


@pytest.mark.asyncio
async def test_classify_resource_exhausted(exhausted_grpc_stub):
    with pytest.raises(grpc.aio.AioRpcError) as exc_info:
        await exhausted_grpc_stub.ClassifyLocations(
            location_pb2.ClassifyLocationsRequest(locations=["Paris, France"])
        )
    assert exc_info.value.code() == grpc.StatusCode.RESOURCE_EXHAUSTED


@pytest.mark.asyncio
async def test_check_health_ready(grpc_stub):
    resp = await grpc_stub.CheckHealth(location_pb2.HealthCheckRequest())
    assert resp.ready is True


@pytest.mark.asyncio
async def test_check_health_unavailable_dataset(unavailable_grpc_stub):
    resp = await unavailable_grpc_stub.CheckHealth(location_pb2.HealthCheckRequest())
    assert resp.ready is False


@pytest.mark.asyncio
async def test_classify_city_with_us_state(grpc_stub):
    """A US state (name or code) can replace the country after the city."""
    resp = await grpc_stub.ClassifyLocations(
        location_pb2.ClassifyLocationsRequest(
            locations=["Sheridan, Wyoming", "Sheridan, WY", "Atlanta, Georgia", "Springfield, USA"]
        )
    )
    for result in resp.results[:3]:
        assert result.country == "United States"
        assert result.continent == "North America"
        assert result.status == location_pb2.CLASSIFIED
    assert resp.results[0].city == "Sheridan"
    assert resp.results[1].city == "Sheridan"
    # Georgia is also a country, but Atlanta is only in the US state.
    assert resp.results[2].city == "Atlanta"
    # Several Springfields in the US: still ambiguous, never guessed.
    assert resp.results[3].status == location_pb2.AMBIGUOUS


@pytest.mark.asyncio
async def test_classify_french_country_names(grpc_stub):
    """French country names come from the aliases file; accents are optional."""
    resp = await grpc_stub.ClassifyLocations(
        location_pb2.ClassifyLocationsRequest(
            locations=["Thuwal, Arabie Saoudite", "Berlin, Allemagne", "Sfax, Tunisie"]
        )
    )
    # Thuwal is below the dataset's 15,000-inhabitant threshold: country only.
    assert resp.results[0].city == ""
    assert resp.results[0].country == "Saudi Arabia"
    assert resp.results[0].continent == "Asia"
    assert resp.results[1].city == "Berlin"
    assert resp.results[1].country == "Germany"
    assert resp.results[2].city == "Sfax"
    assert resp.results[2].country == "Tunisia"
