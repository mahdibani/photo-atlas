"""Main FastAPI application for the Photo Location Analytics REST service."""

import asyncio
from functools import lru_cache
import logging
from typing import Annotated

from fastapi import Depends, FastAPI, Path, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from aggregator import (
    GroupBy,
    aggregate_global_statistics,
    aggregate_photographer_statistics,
)
from clients import LocationGrpcClient, PhotoServiceClient, PhotographerServiceClient
from config import settings
from exceptions import InvalidParameterError, PhotographerNotFoundError, ServiceError
from semantic import TextEmbedder, build_semantic_groups

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.api_title,
    version=settings.api_version,
    description="Stateless REST API providing geographic statistics for photos.",
)


def get_photographer_client() -> PhotographerServiceClient:
    return PhotographerServiceClient(settings)


def get_photo_client() -> PhotoServiceClient:
    return PhotoServiceClient(settings)


def get_location_grpc_client() -> LocationGrpcClient:
    return LocationGrpcClient(settings)


@lru_cache(maxsize=1)
def get_embedder() -> TextEmbedder:
    # One shared embedder: the model is loaded once, not on every request.
    return TextEmbedder(settings.embedding_model_path)


def _head_or_json(request: Request, payload: dict) -> Response:
    headers = {"X-Total-Count": str(payload["total_groups"])}
    if request.method == "HEAD":
        return Response(
            status_code=status.HTTP_200_OK,
            media_type="application/json",
            headers=headers,
        )
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content=payload,
        headers=headers,
    )


@app.exception_handler(ServiceError)
async def service_error_handler(request: Request, exc: ServiceError) -> Response:
    if request.method == "HEAD":
        return Response(status_code=exc.status_code, media_type="application/json")
    return JSONResponse(status_code=exc.status_code, content=exc.to_dict())


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request, exc: RequestValidationError
) -> Response:
    errors = exc.errors()
    first = errors[0] if errors else {}
    loc = ".".join(str(part) for part in first.get("loc", []) if part != "query")
    msg = first.get("msg", "Invalid request parameter")
    detail = f"{loc}: {msg}" if loc else msg
    err = InvalidParameterError(detail)
    if request.method == "HEAD":
        return Response(status_code=err.status_code, media_type="application/json")
    return JSONResponse(status_code=err.status_code, content=err.to_dict())


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> Response:
    headers = dict(exc.headers) if exc.headers else {}
    if exc.status_code == status.HTTP_405_METHOD_NOT_ALLOWED:
        headers.setdefault("Allow", "GET, HEAD")
        code = "METHOD_NOT_ALLOWED"
    elif exc.status_code == status.HTTP_404_NOT_FOUND:
        code = "NOT_FOUND"
    else:
        code = "HTTP_ERROR"
    if request.method == "HEAD":
        return Response(
            status_code=exc.status_code,
            media_type="application/json",
            headers=headers,
        )
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": code, "message": str(exc.detail)}},
        headers=headers,
    )


@app.get("/health", status_code=status.HTTP_200_OK, tags=["health"])
async def health() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "healthy"}


@app.api_route(
    "/api/v1/locations/statistics",
    methods=["GET", "HEAD"],
    status_code=status.HTTP_200_OK,
    tags=["statistics"],
)
async def get_global_location_statistics(
    request: Request,
    group_by: Annotated[GroupBy, Query(description="Geographic level: city, country, or continent")],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    photographer_client: PhotographerServiceClient = Depends(get_photographer_client),
    photo_client: PhotoServiceClient = Depends(get_photo_client),
    location_client: LocationGrpcClient = Depends(get_location_grpc_client),
) -> Response:
    """Return geographic statistics across all photographers."""
    photographers = await photographer_client.list_all_photographers()

    photo_ids_per_photographer = await asyncio.gather(
        *(photo_client.list_photographer_photos(dn) for dn in photographers)
    )

    photo_refs: list[tuple[str, int]] = []
    for dn, pids in zip(photographers, photo_ids_per_photographer):
        for pid in pids:
            photo_refs.append((dn, pid))

    locations = await asyncio.gather(
        *(photo_client.get_photo_location(dn, pid) for dn, pid in photo_refs)
    )

    classified = await location_client.classify_locations(list(locations))
    records = [(dn, loc) for (dn, _), loc in zip(photo_refs, classified)]

    payload = aggregate_global_statistics(
        records=records,
        group_by=group_by,
        limit=limit,
        offset=offset,
    )
    return _head_or_json(request, payload)


@app.api_route(
    "/api/v1/photographers/{photographer_id}/locations/statistics",
    methods=["GET", "HEAD"],
    status_code=status.HTTP_200_OK,
    tags=["statistics"],
)
async def get_photographer_location_statistics(
    request: Request,
    photographer_id: Annotated[str, Path(min_length=1, max_length=16)],
    group_by: Annotated[GroupBy, Query(description="Geographic level: city, country, or continent")],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    photographer_client: PhotographerServiceClient = Depends(get_photographer_client),
    photo_client: PhotoServiceClient = Depends(get_photo_client),
    location_client: LocationGrpcClient = Depends(get_location_grpc_client),
) -> Response:
    """Return geographic statistics for a single photographer."""
    if not photographer_id.strip():
        raise InvalidParameterError("photographer_id must not be blank.")

    exists = await photographer_client.photographer_exists(photographer_id)
    if not exists:
        raise PhotographerNotFoundError(photographer_id)

    photo_ids = await photo_client.list_photographer_photos(photographer_id)
    locations = await asyncio.gather(
        *(photo_client.get_photo_location(photographer_id, pid) for pid in photo_ids)
    )
    classified = await location_client.classify_locations(list(locations))

    payload = aggregate_photographer_statistics(
        photographer_id=photographer_id,
        records=classified,
        group_by=group_by,
        limit=limit,
        offset=offset,
    )
    return _head_or_json(request, payload)


@app.api_route(
    "/api/v1/photographers/{photographer_id}/semantic-groups",
    methods=["GET", "HEAD"],
    status_code=status.HTTP_200_OK,
    tags=["semantic"],
)
async def get_photographer_semantic_groups(
    request: Request,
    photographer_id: Annotated[str, Path(min_length=1, max_length=16)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    photographer_client: PhotographerServiceClient = Depends(get_photographer_client),
    photo_client: PhotoServiceClient = Depends(get_photo_client),
    embedder: TextEmbedder = Depends(get_embedder),
) -> Response:
    """Group a photographer's photos by the meaning of their title and comment."""
    if not photographer_id.strip():
        raise InvalidParameterError("photographer_id must not be blank.")

    if not await photographer_client.photographer_exists(photographer_id):
        raise PhotographerNotFoundError(photographer_id)

    photo_ids = await photo_client.list_photographer_photos(photographer_id)
    photos = await asyncio.gather(
        *(photo_client.get_photo_description(photographer_id, pid) for pid in photo_ids)
    )

    payload = build_semantic_groups(
        photographer_id=photographer_id,
        photos=list(photos),
        embedder=embedder,
        threshold=settings.semantic_similarity_threshold,
        limit=limit,
        offset=offset,
    )
    return _head_or_json(request, payload)
