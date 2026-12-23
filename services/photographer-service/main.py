"""REST API of the photographers."""

from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from pymongo import AsyncMongoClient
from pymongo.errors import ConnectionFailure

import config
from identity import CurrentUser
from models import Profile, ProfileLink, ProfilePage
from store import AlreadyExists, ProfileStore


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Runs once: connect before the first request, disconnect after the last one."""
    async with AsyncMongoClient(config.MONGO_URL, serverSelectionTimeoutMS=3000) as client:
        app.state.store = ProfileStore(client, config.DATABASE_NAME)
        await app.state.store.prepare()
        yield


app = FastAPI(title="Photographer Service", version="1.0.0", lifespan=lifespan)


def store(request: Request) -> ProfileStore:
    return request.app.state.store


@app.exception_handler(ConnectionFailure)
async def database_unavailable(request: Request, exc: ConnectionFailure) -> JSONResponse:
    return JSONResponse({"detail": "The database is unavailable"}, status.HTTP_503_SERVICE_UNAVAILABLE)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "healthy"}


@app.post("/photographers", status_code=status.HTTP_201_CREATED)
async def create(profile: Profile, user: CurrentUser, request: Request, response: Response) -> Profile:
    """Create the profile of the current user."""
    try:
        await store(request).create(profile, user)
    except AlreadyExists:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This name is taken, or you already have a profile"
        ) from None
    response.headers["Location"] = f"/photographers/{profile.display_name}"
    return profile


@app.get("/photographers")
async def list_all(
    user: CurrentUser,
    request: Request,
    response: Response,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
) -> ProfilePage:
    # One more than asked, to know whether there is a next page.
    names = await store(request).names(offset, limit + 1)
    total = await store(request).count()
    response.headers["X-Total-Count"] = str(total)
    return ProfilePage(
        items=[ProfileLink(display_name=n, link=f"/photographers/{n}") for n in names[:limit]],
        has_more=len(names) > limit,
        total_count=total,
    )


# Declared before /photographers/{display_name}, otherwise "me" would be read as a name.
@app.get("/photographers/me")
async def read_mine(user: CurrentUser, request: Request) -> Profile:
    profile = await store(request).get_by_owner(user)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "You have no profile yet")
    return profile


@app.get("/photographers/{display_name}")
async def read(display_name: str, request: Request) -> Profile:
    return await _existing(display_name, request)


@app.put("/photographers/{display_name}")
async def replace(display_name: str, profile: Profile, user: CurrentUser, request: Request) -> Profile:
    """Replace a profile. Only its owner may do it."""
    if profile.display_name != display_name:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A profile cannot be renamed")
    await _existing(display_name, request)
    if not await store(request).replace(profile, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This is not your profile")
    return profile


@app.delete("/photographers/{display_name}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(display_name: str, user: CurrentUser, request: Request) -> None:
    """Delete a profile. Only its owner may do it."""
    await _existing(display_name, request)
    if not await store(request).delete(display_name, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This is not your profile")


async def _existing(display_name: str, request: Request) -> Profile:
    profile = await store(request).get(display_name)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Photographer '{display_name}' was not found")
    return profile
