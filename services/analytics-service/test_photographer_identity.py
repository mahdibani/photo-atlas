"""Tests for the identity sent to the photographer service."""

import base64
import json

import httpx
import pytest

from clients import PhotographerServiceClient
from config import Settings
from exceptions import UpstreamBadGatewayError


def photographer_api(request: httpx.Request) -> httpx.Response:
    """Fake photographer service: 401 without X-Userinfo, like the real one."""
    userinfo = request.headers.get("X-Userinfo")
    if not userinfo or json.loads(base64.b64decode(userinfo))["sub"] != "analytics-service":
        return httpx.Response(401)
    return httpx.Response(200, json={"items": [{"display_name": "alice"}], "has_more": False})


@pytest.mark.asyncio
async def test_list_photographers_sends_service_identity():
    async with httpx.AsyncClient(transport=httpx.MockTransport(photographer_api)) as http:
        client = PhotographerServiceClient(Settings(), client=http)
        assert await client.list_all_photographers() == ["alice"]


@pytest.mark.asyncio
async def test_refused_identity_is_reported_as_bad_gateway():
    async with httpx.AsyncClient(transport=httpx.MockTransport(photographer_api)) as http:
        client = PhotographerServiceClient(Settings(service_identity="unknown"), client=http)
        with pytest.raises(UpstreamBadGatewayError):
            await client.list_all_photographers()
