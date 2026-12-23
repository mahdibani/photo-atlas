"""The tests use a real MongoDB and a real gRPC server. Only photographer-service is simulated."""

import base64
import json
import os
import uuid
from concurrent import futures
from io import BytesIO

import grpc
import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pymongo import MongoClient

import config
import tags_pb2
import tags_pb2_grpc
from clients import PhotographerClient
from main import app

config.MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")

PROFILES = {"sub-eric": "eric", "sub-alice": "alice"}


def photographer_service(request: httpx.Request) -> httpx.Response:
    if request.url.path != "/photographers/me":
        known = request.url.path.removeprefix("/photographers/") in PROFILES.values()
        return httpx.Response(200 if known else 404, json={})
    sub = json.loads(base64.b64decode(request.headers["X-Userinfo"]))["sub"]
    if sub not in PROFILES:
        return httpx.Response(404, json={})
    return httpx.Response(200, json={"display_name": PROFILES[sub]})


class Tagger(tags_pb2_grpc.TaggerServicer):
    def TagImage(self, request, context):
        return tags_pb2.TagImageResponse(tags=["landscape", "blue"])


@pytest.fixture
def tags_server(monkeypatch):
    server = grpc.server(futures.ThreadPoolExecutor(1), options=[("grpc.max_receive_message_length", 11 << 20)])
    tags_pb2_grpc.add_TaggerServicer_to_server(Tagger(), server)
    port = server.add_insecure_port("127.0.0.1:0")
    server.start()
    monkeypatch.setattr(config, "TAGS_TARGET", f"127.0.0.1:{port}")
    yield server
    server.stop(0)


@pytest.fixture
def client(monkeypatch, tags_server):
    name = f"test_{uuid.uuid4().hex}"
    monkeypatch.setattr(config, "DATABASE_NAME", name)
    with TestClient(app) as test_client:
        use_photographer_service(photographer_service)
        yield test_client
    with MongoClient(config.MONGO_URL) as mongo:
        mongo.drop_database(name)


def use_photographer_service(handler) -> None:
    http = httpx.AsyncClient(base_url="http://photographer", transport=httpx.MockTransport(handler))
    app.state.photographers = PhotographerClient(http)


def as_user(sub: str) -> dict[str, str]:
    """The header that the gateway adds for this user."""
    return {"X-Userinfo": base64.b64encode(json.dumps({"sub": sub}).encode()).decode()}


def picture(kind: str = "JPEG") -> bytes:
    file = BytesIO()
    Image.new("RGB", (30, 20), "blue").save(file, kind)
    return file.getvalue()
