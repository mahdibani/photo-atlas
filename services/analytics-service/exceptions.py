"""Custom exceptions and structured error responses for Photo Location Analytics."""

from fastapi import status


class ServiceError(Exception):
    """Base error mapped to the documented JSON error envelope."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        super().__init__(message)

    def to_dict(self) -> dict[str, dict[str, str]]:
        return {"error": {"code": self.code, "message": self.message}}


class InvalidParameterError(ServiceError):
    def __init__(self, message: str) -> None:
        super().__init__(status.HTTP_400_BAD_REQUEST, "INVALID_PARAMETER", message)


class PhotographerNotFoundError(ServiceError):
    def __init__(self, photographer_id: str) -> None:
        super().__init__(
            status.HTTP_404_NOT_FOUND,
            "PHOTOGRAPHER_NOT_FOUND",
            f"Photographer '{photographer_id}' was not found.",
        )


class UpstreamBadGatewayError(ServiceError):
    def __init__(self, message: str) -> None:
        super().__init__(status.HTTP_502_BAD_GATEWAY, "UPSTREAM_BAD_GATEWAY", message)


class UpstreamUnavailableError(ServiceError):
    def __init__(self, message: str) -> None:
        super().__init__(
            status.HTTP_503_SERVICE_UNAVAILABLE, "UPSTREAM_UNAVAILABLE", message
        )


class UpstreamTimeoutError(ServiceError):
    def __init__(self, message: str) -> None:
        super().__init__(status.HTTP_504_GATEWAY_TIMEOUT, "UPSTREAM_TIMEOUT", message)


class EmbeddingUnavailableError(ServiceError):
    def __init__(self, message: str) -> None:
        super().__init__(
            status.HTTP_503_SERVICE_UNAVAILABLE, "EMBEDDING_UNAVAILABLE", message
        )
