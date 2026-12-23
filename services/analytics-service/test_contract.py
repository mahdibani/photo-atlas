"""Each service is built alone, so each one has its own copy of the gRPC contract."""

from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent


def test_contract_is_the_same_as_in_location_service():
    original = HERE.parent / "location-service" / "proto" / "location.proto"
    if not original.is_file():
        pytest.skip("location-service sources not available (e.g. inside the Docker image)")
    copy = HERE / "proto" / "location.proto"
    assert copy.read_text(encoding="utf-8") == original.read_text(encoding="utf-8")
