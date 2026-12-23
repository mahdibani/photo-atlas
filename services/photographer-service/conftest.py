"""The tests use a real MongoDB, with a new database for each test."""

import base64
import json
import os
import uuid

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

import config
from main import app

config.MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")


@pytest.fixture
def client(monkeypatch):
    name = f"test_{uuid.uuid4().hex}"
    monkeypatch.setattr(config, "DATABASE_NAME", name)
    with TestClient(app) as test_client:
        yield test_client
    with MongoClient(config.MONGO_URL) as mongo:
        mongo.drop_database(name)


def as_user(sub: str) -> dict[str, str]:
    """The header that the gateway adds for this user."""
    return {"X-Userinfo": base64.b64encode(json.dumps({"sub": sub}).encode()).decode()}


def profile(name: str, **changes) -> dict:
    return {"display_name": name, "first_name": "Eric", "last_name": "Martin", "interests": ["travel"], **changes}
