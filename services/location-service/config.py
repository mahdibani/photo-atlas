"""Configuration for the Location Classification gRPC service."""

import os
from dataclasses import dataclass
from pathlib import Path

# Default aliases file, next to this module (works in Docker and in tests).
DEFAULT_ALIASES_PATH = str(Path(__file__).resolve().parent / "data" / "country_aliases.json")


@dataclass(frozen=True)
class Settings:
    """Service configuration loaded from environment variables."""

    grpc_port: int
    country_aliases_path: str
    max_concurrent_requests: int
    max_batch_size: int = 1000
    max_location_bytes: int = 256

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            grpc_port=int(os.getenv("GRPC_PORT", "50052")),
            country_aliases_path=os.getenv("COUNTRY_ALIASES_PATH", DEFAULT_ALIASES_PATH),
            max_concurrent_requests=int(os.getenv("MAX_CONCURRENT_REQUESTS", "64")),
        )


settings = Settings.from_env()
