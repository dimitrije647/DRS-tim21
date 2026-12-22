"""Registration, login and logout (Luka)."""

import re
from datetime import date
from functools import cache
from typing import Any

from flask import current_app
from redis.exceptions import RedisError
from sqlalchemy import select
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, redis_client
from app.models.enums import Gender, UserRole
from app.models.user import User, normalize_email
from app.services import login_attempts
from app.utils.auth import create_access_token_for
from app.utils.errors import ApiError, ConflictError, UnauthorizedError, ValidationError
from app.utils.redis_keys import redis_key
from app.utils.time import utc_now
from app.utils.validation import REQUIRED_MESSAGE, parse_enum, require_fields

# Maximum lengths match the columns in app/models/user.py.
_TEXT_LIMITS = {
    "first_name": 80,
    "last_name": 80,
    "country": 80,
    "street": 120,
    "street_number": 20,
}
_EMAIL_MAX_LENGTH = 255
_PASSWORD_MIN_LENGTH = 8
# Upper bound so nobody can make the server hash megabytes of "password".
_PASSWORD_MAX_LENGTH = 128
# Deliberately simple: one "@", no whitespace, a dot in the domain part.
_EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")

_REGISTER_FIELDS = (*_TEXT_LIMITS, "email", "password", "date_of_birth", "gender")


def _is_clean_text(value: object) -> bool:
    """A string PostgreSQL can store: no NUL byte and no broken Unicode."""
    if not isinstance(value, str) or "\x00" in value:
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _validate_registration(data: dict[str, Any]) -> dict[str, Any]:
    """Check every field and report all problems at once (see utils/validation.py).

    Only the fields listed here are read, so extra keys in the request
    (``role``, ``id``, ``password_hash`` ...) can never reach the model.
    """
    errors: dict[str, list[str]] = {}
    values: dict[str, Any] = {}
    try:
        require_fields(data, *_REGISTER_FIELDS)
    except ValidationError as exc:
        errors.update(exc.details)

    for field, limit in _TEXT_LIMITS.items():
        if field in errors:
            continue
        value = data[field]
        if not _is_clean_text(value):
            errors[field] = ["Must be a valid string."]
        elif len(value.strip()) > limit:
            errors[field] = [f"Must be at most {limit} characters long."]
        else:
            values[field] = value.strip()

    if "email" not in errors:
        email = data["email"]
        if not _is_clean_text(email) or not _EMAIL_PATTERN.fullmatch(email.strip()):
            errors["email"] = ["Must be a valid email address."]
        elif len(email.strip()) > _EMAIL_MAX_LENGTH:
            errors["email"] = [f"Must be at most {_EMAIL_MAX_LENGTH} characters long."]
        else:
            values["email"] = normalize_email(email)

    if "password" not in errors:
        password = data["password"]
        if not _is_clean_text(password):
            errors["password"] = ["Must be a valid string."]
        elif not _PASSWORD_MIN_LENGTH <= len(password) <= _PASSWORD_MAX_LENGTH:
            errors["password"] = [
                f"Must be between {_PASSWORD_MIN_LENGTH} and {_PASSWORD_MAX_LENGTH} characters long."
            ]
        elif not (any(c.isalpha() for c in password) and any(c.isdigit() for c in password)):
            errors["password"] = ["Must contain at least one letter and one digit."]
        else:
            values["password"] = password

    if "date_of_birth" not in errors:
        raw = data["date_of_birth"]
        try:
            if not isinstance(raw, str) or not _DATE_PATTERN.fullmatch(raw):
                raise ValueError
            born = date.fromisoformat(raw)
        except ValueError:
            errors["date_of_birth"] = ["Must be a date in the format YYYY-MM-DD."]
        else:
            if not date(1900, 1, 1) <= born < utc_now().date():
                errors["date_of_birth"] = ["Must be a date in the past."]
            else:
                values["date_of_birth"] = born

    if "gender" not in errors:
        try:
            if not isinstance(data["gender"], str):
                raise ValidationError(details={"gender": ["Must be a string."]})
            values["gender"] = parse_enum(Gender, data["gender"], "gender")
        except ValidationError as exc:
            errors.update(exc.details)

    if errors:
        raise ValidationError(details=errors)
    return values


def register_user(data: dict[str, Any]) -> User:
    """Create an account. Every new user starts as ANGLER, whatever the request says."""
    values = _validate_registration(data)
    if db.session.scalar(select(User.id).where(User.email == values["email"])) is not None:
        message = "An account with this email already exists."
        raise ConflictError(message, details={"email": [message]})
    password = values.pop("password")
    user = User(role=UserRole.ANGLER, **values)
    user.set_password(password)  # only the salted hash is stored
    db.session.add(user)
    # If two requests register the same email at once, the unique constraint
    # rejects the second one and the shared IntegrityError handler answers 409.
    db.session.commit()
    return user


@cache
def _dummy_password_hash() -> str:
    return generate_password_hash("not-a-real-password")


def _credentials_match(user: User | None, password: str) -> bool:
    if len(password) > _PASSWORD_MAX_LENGTH:
        return False
    if user is None:
        # Do the same expensive hash check for an unknown email, so the response
        # time does not reveal which emails are registered.
        check_password_hash(_dummy_password_hash(), password)
        return False
    return user.check_password(password)


def login(data: dict[str, Any]) -> dict[str, Any]:
    """Check the credentials and return the token payload for LoginResponse."""
    email, password = data.get("email"), data.get("password")
    errors = {
        field: [REQUIRED_MESSAGE]
        for field, value in (("email", email), ("password", password))
        if not isinstance(value, str) or not value.strip()
    }
    if not errors and not (_is_clean_text(email) and len(email) <= _EMAIL_MAX_LENGTH + 20):
        errors["email"] = ["Must be a valid email address."]
    if errors:
        raise ValidationError(details=errors)
    email = normalize_email(email)

    # A locked email is refused before the password is even looked at, so the
    # lock cannot be used to keep guessing and a correct password does not lift it.
    _raise_if_locked(login_attempts.seconds_until_unlocked(email))

    user = db.session.scalar(select(User).where(User.email == email))
    if not _credentials_match(user, password):
        _raise_if_locked(login_attempts.record_failure(email))
        # The same answer for an unknown email and a wrong password.
        raise UnauthorizedError("Invalid email or password.", code="INVALID_CREDENTIALS")

    login_attempts.reset(email)
    return {
        "access_token": create_access_token_for(user),
        "token_type": "Bearer",
        # Stored as a number of seconds in app/config.py.
        "expires_in": int(current_app.config["JWT_ACCESS_TOKEN_EXPIRES"]),
        "user": user,
    }


def _raise_if_locked(retry_after_seconds: int) -> None:
    if retry_after_seconds > 0:
        raise ApiError(
            "Too many failed login attempts. Try again later.",
            code="TOO_MANY_REQUESTS",
            status=429,
            details={"retry_after_seconds": retry_after_seconds},
        )


def logout(jwt_payload: dict[str, Any]) -> None:
    """Revoke the token of the current request until it would have expired anyway.

    Only the token id (``jti``) is stored, never the token itself. The check is
    done for every request in app/utils/auth.py (``token_in_blocklist_loader``).
    """
    remaining = int(jwt_payload["exp"] - utc_now().timestamp())
    try:
        redis_client.client.set(
            redis_key("auth", "blocklist", jwt_payload["jti"]), "1", ex=max(remaining, 1)
        )
    except RedisError as exc:
        current_app.logger.error("Logout failed, Redis unavailable: %s", exc)
        raise ApiError(
            "Logout is temporarily unavailable.", code="DEPENDENCY_UNAVAILABLE", status=503
        ) from exc
