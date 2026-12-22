"""Failed-login protection in Redis (Luka). Keys: docs/REDIS.md, namespace ``auth``.

    auth:failed_logins:<email hash>   counter of recent failed logins (TTL = window)
    auth:lockout:<email hash>         present while the email is locked (TTL = lock time)

Attempts are counted per email, not per user id, so guessing passwords for an
unknown email is limited in the same way and the response never reveals whether
an account exists. The key holds a SHA-256 hash of the normalised email: emails
are personal data (never stored in Redis) and may contain characters that are
not allowed in a key part.

If Redis is unavailable the counter fails open (logins still work, a warning is
logged); only the token blocklist fails closed (see app/utils/auth.py).
"""

import hashlib

from flask import current_app
from redis.exceptions import RedisError

from app.extensions import redis_client
from app.utils.redis_keys import redis_key

# Defaults required by the project specification: three failures, 15 minutes.
DEFAULT_MAX_FAILED_LOGINS = 3
DEFAULT_LOCKOUT_SECONDS = 15 * 60


def _limits() -> tuple[int, int]:
    config = current_app.config
    return (
        int(config.get("LOGIN_MAX_FAILED_ATTEMPTS", DEFAULT_MAX_FAILED_LOGINS)),
        int(config.get("LOGIN_LOCKOUT_SECONDS", DEFAULT_LOCKOUT_SECONDS)),
    )


def _keys(email: str) -> tuple[str, str]:
    digest = hashlib.sha256(email.encode("utf-8")).hexdigest()
    return redis_key("auth", "failed_logins", digest), redis_key("auth", "lockout", digest)


def seconds_until_unlocked(email: str) -> int:
    """Remaining lock time for this (normalised) email, or 0 when it is not locked."""
    _, lockout_key = _keys(email)
    try:
        ttl = redis_client.client.ttl(lockout_key)
    except RedisError as exc:
        current_app.logger.warning("Login lockout check skipped, Redis unavailable: %s", exc)
        return 0
    # TTL returns -2 when the key does not exist and -1 when it has no expiry.
    return max(int(ttl), 0)


def record_failure(email: str) -> int:
    """Count one failed login. Returns the lock time in seconds if the email is now locked."""
    failures_key, lockout_key = _keys(email)
    max_failures, lockout_seconds = _limits()
    client = redis_client.client
    try:
        # INCR and EXPIRE are sent together, so the counter can never be left without a TTL.
        pipeline = client.pipeline()
        pipeline.incr(failures_key)
        pipeline.expire(failures_key, lockout_seconds, nx=True)
        failures = pipeline.execute()[0]
        if failures < max_failures:
            return 0
        pipeline = client.pipeline()
        pipeline.set(lockout_key, "1", ex=lockout_seconds)
        pipeline.delete(failures_key)
        pipeline.execute()
        return lockout_seconds
    except RedisError as exc:
        current_app.logger.warning("Failed login not counted, Redis unavailable: %s", exc)
        return 0


def reset(email: str) -> None:
    """Forget earlier failures after a successful login."""
    failures_key, _ = _keys(email)
    try:
        redis_client.client.delete(failures_key)
    except RedisError as exc:
        current_app.logger.warning("Failed-login counter not reset, Redis unavailable: %s", exc)
