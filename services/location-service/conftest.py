"""Pytest fixtures for location-service tests."""

from pathlib import Path
import sys

import grpc
import pytest_asyncio

# Ensure service root is importable
SERVICE_ROOT = Path(__file__).resolve().parent
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from config import DEFAULT_ALIASES_PATH, Settings  # noqa: E402
import location_pb2_grpc  # noqa: E402
from server import LocationClassifierServicer  # noqa: E402


async def _start_test_server(svc_settings: Settings):
    server = grpc.aio.server()
    servicer = LocationClassifierServicer(svc_settings)
    location_pb2_grpc.add_LocationClassifierServicer_to_server(servicer, server)
    port = server.add_insecure_port("127.0.0.1:0")
    await server.start()
    channel = grpc.aio.insecure_channel(f"127.0.0.1:{port}")
    stub = location_pb2_grpc.LocationClassifierStub(channel)
    return server, channel, stub, servicer


@pytest_asyncio.fixture
async def grpc_stub():
    """Spin up an isolated gRPC server with the default dataset and aliases file."""
    svc_settings = Settings(
        grpc_port=0,
        country_aliases_path=DEFAULT_ALIASES_PATH,
        max_concurrent_requests=64,
    )
    server, channel, stub, _ = await _start_test_server(svc_settings)
    try:
        yield stub
    finally:
        await channel.close()
        await server.stop(grace=0)


@pytest_asyncio.fixture
async def unavailable_grpc_stub(tmp_path):
    """Spin up an isolated gRPC server whose aliases file is missing."""
    svc_settings = Settings(
        grpc_port=0,
        country_aliases_path=str(tmp_path / "missing.json"),
        max_concurrent_requests=64,
    )
    server, channel, stub, _ = await _start_test_server(svc_settings)
    try:
        yield stub
    finally:
        await channel.close()
        await server.stop(grace=0)


@pytest_asyncio.fixture
async def exhausted_grpc_stub():
    """Spin up an isolated gRPC server with max_concurrent_requests=0."""
    svc_settings = Settings(
        grpc_port=0,
        country_aliases_path=DEFAULT_ALIASES_PATH,
        max_concurrent_requests=0,
    )
    server, channel, stub, _ = await _start_test_server(svc_settings)
    try:
        yield stub
    finally:
        await channel.close()
        await server.stop(grace=0)
