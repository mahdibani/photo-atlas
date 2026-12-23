"""Configuration, read from environment variables."""

import os

MONGO_URL = os.getenv("MONGO_URL", "mongodb://mongo:27017")
DATABASE_NAME = os.getenv("DATABASE_NAME", "photos")
PHOTOGRAPHER_URL = os.getenv("PHOTOGRAPHER_URL", "http://photographer:8000")
TAGS_TARGET = os.getenv("TAGS_TARGET", "tags:50051")
TIMEOUT_SECONDS = float(os.getenv("TIMEOUT_SECONDS", "5"))

MAX_IMAGE_BYTES = 10 * 1024 * 1024  # a MongoDB document is limited to 16 MB
