"""Who is calling the API.

Deployed, the browser signs in with Google through Firebase and sends the ID
token it gets; the API checks the token's signature with Google before trusting
the user id inside it. On a developer's machine with SITING_LOCAL_ADMIN=1 there
is no sign-in, and every request is the user "local".
"""

import os
from dataclasses import dataclass
from functools import lru_cache

from fastapi import Header, HTTPException

PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT", "aibuilder2026")


@dataclass(frozen=True)
class User:
    uid: str
    name: str | None = None
    email: str | None = None


LOCAL = User(uid="local", name="You (this machine)")


@lru_cache
def _firebase():
    import firebase_admin

    return firebase_admin.initialize_app(options={"projectId": PROJECT})


def current_user(authorization: str | None = Header(default=None)) -> User:
    if os.environ.get("SITING_LOCAL_ADMIN") == "1":
        return LOCAL
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Sign in with Google to do this")
    from firebase_admin import auth

    try:
        claims = auth.verify_id_token(authorization.removeprefix("Bearer "), app=_firebase())
    except Exception:  # expired, forged or for another project: all the same to the caller
        raise HTTPException(401, "Your sign-in has expired or is not valid; sign in again")
    return User(uid=claims["uid"], name=claims.get("name"), email=claims.get("email"))
