"""Who is calling the API.

Deployed, the browser signs in through Firebase and sends the ID token it gets;
the API checks the token's signature with Google before trusting the user id
inside it. The user flow signs in anonymously, invisibly (D47): the visitor sees
no login but still has an id, so runs stay private and limits count. Region builds
need a Google account. On a developer's machine with SITING_LOCAL_ADMIN=1 there is
no sign-in, and every request is the user "local".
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
    anonymous: bool = False  # signed in without an account (the user flow, D47)


# SITING_LOCAL_ADMIN_NAME names the developer, so builds and approvals started here record a person.
LOCAL = User(uid="local", name=os.environ.get("SITING_LOCAL_ADMIN_NAME") or "You (this machine)")


@lru_cache
def _firebase():
    import firebase_admin

    return firebase_admin.initialize_app(options={"projectId": PROJECT})


def optional_user(authorization: str | None = Header(default=None)) -> User | None:
    """The signed-in user, or None: for reads that are public (the sample run, D21)."""
    if os.environ.get("SITING_LOCAL_ADMIN") == "1":
        return LOCAL
    if not authorization:
        return None
    return current_user(authorization)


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
    provider = (claims.get("firebase") or {}).get("sign_in_provider")
    return User(uid=claims["uid"], name=claims.get("name"), email=claims.get("email"), anonymous=provider == "anonymous")


def google_user(authorization: str | None = Header(default=None)) -> User:
    """A visitor signed in with a Google account: what region builds need (D47)."""
    user = current_user(authorization)
    if user.anonymous:
        raise HTTPException(403, "Sign in with Google to build regions")
    return user
