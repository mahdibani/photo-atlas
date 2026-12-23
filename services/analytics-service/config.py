"""Configuration for the Photo Location Analytics REST service."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Service configuration loaded from environment variables."""

    api_title: str = "Photo Location Analytics Service"
    api_version: str = "1.0.0"
    photographer_host: str = os.getenv("PHOTOGRAPHER_HOST", "photographer")
    photographer_port: int = int(os.getenv("PHOTOGRAPHER_PORT", "8000"))
    photo_host: str = os.getenv("PHOTO_HOST", "photo")
    photo_port: int = int(os.getenv("PHOTO_PORT", "8000"))
    location_grpc_host: str = os.getenv("LOCATION_GRPC_HOST", "location")
    location_grpc_port: int = int(os.getenv("LOCATION_GRPC_PORT", "50052"))
    # Identity sent to the photographer service on internal calls (see clients.py).
    service_identity: str = os.getenv("SERVICE_IDENTITY", "analytics-service")
    http_timeout_seconds: float = float(os.getenv("HTTP_TIMEOUT_SECONDS", "5.0"))
    grpc_timeout_seconds: float = float(os.getenv("GRPC_TIMEOUT_SECONDS", "5.0"))
    embedding_model_path: str = os.getenv("EMBEDDING_MODEL_PATH", "/app/model")
    semantic_similarity_threshold: float = float(
        os.getenv("SEMANTIC_SIMILARITY_THRESHOLD", "0.4")
    )

    @property
    def photographer_base_url(self) -> str:
        return f"http://{self.photographer_host}:{self.photographer_port}"

    @property
    def photo_base_url(self) -> str:
        return f"http://{self.photo_host}:{self.photo_port}"

    @property
    def location_grpc_target(self) -> str:
        return f"{self.location_grpc_host}:{self.location_grpc_port}"


settings = Settings()
