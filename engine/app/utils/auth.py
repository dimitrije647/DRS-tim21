"""Shared JWT identity, current-user and authorization helpers.

JWT identity convention
-----------------------
- ``sub`` (identity) is the user id **as a string**, e.g. "42".
- An extra ``role`` claim is included for the client UI only. Authorization on
  the server always uses the role stored in the database (``current_user.role``),
  so role changes take effect immediately.
- ``create_access_token_for(user)`` is the only place tokens are created; the
  real login endpoint (Luka) and the test/dev tooling all use it.

Usage in routes
---------------
    @bp.post("")
    @roles_required(UserRole.AUTHOR, UserRole.ADMIN)
    def create_location():
        user = get_current_user()
        ...

    @bp.patch("/<int:location_id>")
    @login_required
    def update_location(location_id):
        location = get_or_404(FishingLocation, location_id)
        ensure_owner_or_admin(location.author_id)
        ...

Roles are not hierarchical: list every allowed role explicitly.
"""

from collections.abc import Callable
from datetime import timedelta
from functools import wraps
from typing import Any

from flask_jwt_extended import (
    JWTManager,
    create_access_token,
    current_user,
    decode_token,
    jwt_required,
    verify_jwt_in_request,
)
from flask_jwt_extended import get_current_user as jwt_current_user
from flask_jwt_extended.internal_utils import verify_token_not_blocklisted
from flask import current_app
from jwt import get_unverified_header
from redis.exceptions import RedisError

from app.extensions import db, redis_client
from app.models.enums import UserRole
from app.models.user import User
from app.utils.errors import ApiError, ForbiddenError, NotFoundError
from app.utils.redis_keys import redis_key

# Any authenticated user (valid access token for an existing account).
login_required = jwt_required()


def register_jwt_callbacks(jwt: JWTManager) -> None:
    @jwt.user_identity_loader
    def user_identity(user: User | int | str) -> str:
        return str(user.id if isinstance(user, User) else user)

    @jwt.user_lookup_loader
    def load_user(_header: dict, payload: dict) -> User | None:
        try:
            return db.session.get(User, int(payload["sub"]))
        except (KeyError, TypeError, ValueError):
            return None

    @jwt.token_in_blocklist_loader
    def is_token_revoked(_header: dict, payload: dict) -> bool:
        """Runs for every authenticated request: has this token been logged out?

        Logout stores ``auth:blocklist:<jti>`` in Redis (app/services/auth_service.py).
        If Redis cannot be reached the request is refused with 503 instead of
        accepting a token that may have been revoked (fail closed, docs/REDIS.md).
        """
        try:
            return bool(redis_client.client.exists(redis_key("auth", "blocklist", payload["jti"])))
        except RedisError as exc:
            current_app.logger.error("Token blocklist check failed, Redis unavailable: %s", exc)
            raise ApiError(
                "Authentication is temporarily unavailable.",
                code="DEPENDENCY_UNAVAILABLE",
                status=503,
            ) from exc


def create_access_token_for(user: User, expires_delta: timedelta | None = None) -> str:
    """Create an access token following the identity convention above."""
    return create_access_token(
        identity=user,
        additional_claims={"role": user.role.value},
        expires_delta=expires_delta,  # None = JWT_ACCESS_TOKEN_EXPIRES
    )


def get_current_user() -> User:
    """The authenticated user. Use only inside @login_required / @roles_required routes."""
    return current_user._get_current_object()


def get_current_user_optional() -> User | None:
    """The user if a valid token was sent, otherwise None (for public endpoints).

    An invalid or expired token is still rejected with 401.
    """
    verify_jwt_in_request(optional=True)
    return jwt_current_user()


def roles_required(*roles: UserRole) -> Callable:
    """Require a valid token and one of the given roles (checked against the database)."""
    if not roles:
        raise ValueError("roles_required() needs at least one role.")

    def decorator(view: Callable) -> Callable:
        @wraps(view)
        def wrapper(*args: Any, **kwargs: Any):
            verify_jwt_in_request()
            if get_current_user().role not in roles:
                raise ForbiddenError()
            return view(*args, **kwargs)

        return wrapper

    return decorator


def is_owner_or_admin(owner_id: int, user: User | None = None) -> bool:
    user = user or get_current_user()
    return user.role == UserRole.ADMIN or user.id == owner_id


def ensure_owner_or_admin(owner_id: int, user: User | None = None) -> None:
    """Resource ownership rule: the owner may modify it, and so may an ADMIN."""
    if not is_owner_or_admin(owner_id, user):
        raise ForbiddenError("Only the owner or an administrator can do this.")


def ensure_owner(owner_id: int, user: User | None = None) -> None:
    """Strict ownership (e.g. editing your own comment): administrators are not exempt."""
    user = user or get_current_user()
    if user.id != owner_id:
        raise ForbiddenError("Only the owner can do this.")


def get_or_404[M](model: type[M], object_id: int, message: str | None = None) -> M:
    instance = db.session.get(model, object_id)
    if instance is None:
        raise NotFoundError(message)
    return instance


def resolve_user_from_token(token: str) -> User | None:
    """Validate an access token outside an HTTP request (Socket.IO connect).

    Returns None for any invalid, expired, revoked or non-access token, or when
    the user no longer exists. Uses the same blocklist check as HTTP requests.
    """
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            return None
        verify_token_not_blocklisted(get_unverified_header(token), payload)
        return db.session.get(User, int(payload["sub"]))
    except Exception:  # any JWT/decoding error means "not authenticated"
        return None
