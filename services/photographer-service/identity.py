"""Who sends the request.

The API gateway checks the token, then adds the header X-Userinfo: the claims of
the user, as JSON encoded in Base64. Only the gateway and the other services may
reach this service, so the header is trusted.
"""

import base64
import binascii
import json
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status


def current_user(x_userinfo: Annotated[str | None, Header()] = None) -> str:
    """Return the claim "sub": the stable identifier of the user."""
    try:
        claims = json.loads(base64.b64decode(x_userinfo or "", validate=True))
        sub = claims["sub"]
    except (binascii.Error, ValueError, KeyError, TypeError):
        sub = None
    if not isinstance(sub, str) or not sub:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing or invalid identity")
    return sub


CurrentUser = Annotated[str, Depends(current_user)]
