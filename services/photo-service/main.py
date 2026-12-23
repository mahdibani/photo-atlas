"""REST API of the photos."""

from contextlib import asynccontextmanager
from io import BytesIO
from typing import Annotated

import grpc
import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Path, Query, Request, Response, UploadFile, status
from fastapi.responses import JSONResponse
from PIL import Image
from pymongo import AsyncMongoClient
from pymongo.errors import ConnectionFailure

import config
from clients import PhotographerClient, TagsClient
from models import Attributes, Description, PhotoLink, PhotoPage
from store import PhotoStore


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Runs once: open the connections before the first request, close them at the end."""
    async with (
        AsyncMongoClient(config.MONGO_URL, serverSelectionTimeoutMS=3000) as mongo,
        httpx.AsyncClient(base_url=config.PHOTOGRAPHER_URL, timeout=config.TIMEOUT_SECONDS) as http,
        grpc.aio.insecure_channel(
            config.TAGS_TARGET,
            options=[("grpc.max_send_message_length", config.MAX_IMAGE_BYTES + 1024)],
        ) as channel,
    ):
        app.state.store = PhotoStore(mongo, config.DATABASE_NAME)
        app.state.photographers = PhotographerClient(http)
        app.state.tags = TagsClient(channel, config.TIMEOUT_SECONDS)
        await app.state.store.prepare()
        yield


app = FastAPI(title="Photo Service", version="1.0.0", lifespan=lifespan)


@app.exception_handler(ConnectionFailure)
async def database_unavailable(request: Request, exc: ConnectionFailure) -> JSONResponse:
    return JSONResponse({"detail": "The database is unavailable"}, status.HTTP_503_SERVICE_UNAVAILABLE)


def store(request: Request) -> PhotoStore:
    return request.app.state.store


async def require_owner(
    display_name: str, request: Request, x_userinfo: Annotated[str | None, Header()] = None
) -> None:
    """Only the owner of a gallery may change it.

    The gateway knows who the user is (X-Userinfo) but not who owns a gallery.
    photographer-service knows which profile belongs to this user.
    """
    if not x_userinfo:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing or invalid identity")
    if await request.app.state.photographers.name_of(x_userinfo) != display_name:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This is not your gallery")


Store = Annotated[PhotoStore, Depends(store)]
# MongoDB refuses numbers above 64 bits, so the limit is checked here.
PhotoId = Annotated[int, Path(ge=1, le=2**31 - 1)]
OWNER_ONLY = [Depends(require_owner)]


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "healthy"}


@app.get("/gallery/{display_name}")
async def list_photos(
    display_name: str,
    request: Request,
    response: Response,
    photos: Store,
    offset: Annotated[int, Query(ge=0, le=2**31 - 1)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
) -> PhotoPage:
    if not await request.app.state.photographers.exists(display_name):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Photographer '{display_name}' was not found")
    # One more than asked, to know whether there is a next page.
    ids = await photos.ids(display_name, offset, limit + 1)
    total = await photos.count(display_name)
    response.headers["X-Total-Count"] = str(total)
    return PhotoPage(
        items=[PhotoLink(photo_id=i, link=f"/photo/{display_name}/{i}") for i in ids[:limit]],
        has_more=len(ids) > limit,
        total_count=total,
    )


@app.post("/gallery/{display_name}", status_code=status.HTTP_201_CREATED, dependencies=OWNER_ONLY)
async def upload(
    display_name: str, file: UploadFile, request: Request, response: Response, photos: Store
) -> PhotoLink:
    image = await file.read(config.MAX_IMAGE_BYTES + 1)
    if len(image) > config.MAX_IMAGE_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "The image is larger than 10 MB")
    media_type = _media_type(image)
    tags = await request.app.state.tags.tags_of(image)
    photo_id = await photos.add(display_name, image, media_type, tags)
    link = f"/photo/{display_name}/{photo_id}"
    response.headers["Location"] = link
    return PhotoLink(photo_id=photo_id, link=link)


@app.get("/photo/{display_name}/{photo_id}")
async def read_image(display_name: str, photo_id: PhotoId, photos: Store) -> Response:
    image, media_type = _found(await photos.image(display_name, photo_id))
    # nosniff: the browser must treat the file as an image, whatever it contains.
    return Response(image, media_type=media_type, headers={"X-Content-Type-Options": "nosniff"})


@app.get("/photo/{display_name}/{photo_id}/attributes")
async def read_attributes(display_name: str, photo_id: PhotoId, photos: Store) -> Attributes:
    return _found(await photos.attributes(display_name, photo_id))


@app.put("/photo/{display_name}/{photo_id}/attributes", dependencies=OWNER_ONLY)
async def replace_description(
    display_name: str, photo_id: PhotoId, description: Description, photos: Store
) -> Attributes:
    """Replace title, comment and location. A field that is not sent becomes empty."""
    return _found(await photos.describe(display_name, photo_id, description))


@app.delete(
    "/photo/{display_name}/{photo_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=OWNER_ONLY
)
async def delete(display_name: str, photo_id: PhotoId, photos: Store) -> None:
    _found(await photos.delete(display_name, photo_id) or None)


def _found(value):
    if value is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This photo was not found")
    return value


def _media_type(image: bytes) -> str:
    """Look at the content, not at the name or type announced by the client."""
    try:
        with Image.open(BytesIO(image), formats=["JPEG", "PNG"]) as picture:
            picture.verify()
            return Image.MIME[picture.format]
    except Exception:  # Pillow raises many kinds of errors for a damaged file
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The file is not a valid JPEG or PNG image") from None
