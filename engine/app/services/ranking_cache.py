"""Best-effort Redis operations for ordered public rankings."""

import json
import secrets

from flask import current_app
from redis.client import NEVER_DECODE
from redis.exceptions import RedisError

from app.utils.redis_keys import redis_key

POPULAR_KEY = redis_key("locations", "popular")
POPULAR_BUILD = redis_key("locations", "popular", "build")
TOP_KEY = redis_key("authors", "top")
TOP_BUILD = redis_key("authors", "top", "build")

MAX_BYTES = 64 * 1024
BUILD_SECONDS = 30

# Remove wrong-type or oversized entries in the same operation that observes them.
_READ = """
local kind = redis.call('TYPE', KEYS[1]).ok
if kind == 'none' then return false end
if kind ~= 'string' or redis.call('STRLEN', KEYS[1]) > tonumber(ARGV[1]) then
    redis.call('DEL', KEYS[1])
    return false
end
return redis.call('GET', KEYS[1])
"""

# Recheck the observed miss or stale bytes atomically with acquiring ownership.
# Changed replacements are protected. Byte-identical generations are indistinguishable.
_ACQUIRE = """
local kind = redis.call('TYPE', KEYS[1]).ok
if kind ~= 'none' then
    if kind ~= 'string' or redis.call('STRLEN', KEYS[1]) > tonumber(ARGV[3]) then return 0 end
    if redis.call('GET', KEYS[1]) ~= ARGV[4] then return 0 end
end
if not redis.call('SET', KEYS[2], ARGV[1], 'NX', 'EX', ARGV[2]) then return 0 end
if kind == 'string' then redis.call('DEL', KEYS[1]) end
return 1
"""

_PUBLISH = """
if redis.call('GET', KEYS[2]) ~= ARGV[1] then return 0 end
local stored = redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[3], 'NX')
redis.call('DEL', KEYS[2])
return stored and 1 or 0
"""

_RELEASE = """
if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) end
return 0
"""


def read(key: str) -> bytes | None:
    """Return bounded raw bytes, including corrupt UTF-8, for exact comparison.

    RedisError propagates to the caller to distinguish an outage from a miss.
    """
    return current_app.extensions["redis"].execute_command(
        "EVAL", _READ, 1, key, MAX_BYTES, **{NEVER_DECODE: True}
    )


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def decode(raw: bytes) -> object:
    if len(raw) > MAX_BYTES:
        return None
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    except (ValueError, RecursionError):
        return None


def acquire(key: str, build: str, observed: bytes | None) -> str | None:
    token = secrets.token_hex(16)
    args = [token, BUILD_SECONDS, MAX_BYTES]
    if observed is not None:
        args.append(observed)
    if current_app.extensions["redis"].eval(_ACQUIRE, 2, key, build, *args):
        return token
    return None


def publish(key: str, build: str, token: str, entries: list[dict], ttl: int) -> bool:
    payload = json.dumps(entries, separators=(",", ":"), allow_nan=False)
    try:
        return bool(current_app.extensions["redis"].eval(_PUBLISH, 2, key, build, token, payload, ttl))
    except RedisError:
        current_app.logger.warning("Ranking cache publication failed")
        return False


def release(build: str, token: str) -> None:
    try:
        current_app.extensions["redis"].eval(_RELEASE, 1, build, token)
    except RedisError:
        current_app.logger.warning("Ranking cache build cleanup failed")


def invalidate(key: str, build: str, *other_pair: str) -> None:
    """After commit, revoke outstanding publication rights along with the data."""
    if len(other_pair) not in (0, 2):
        raise ValueError("Expected one or two ranking key pairs")
    try:
        current_app.extensions["redis"].delete(key, build, *other_pair)
    except RedisError:
        current_app.logger.warning("Ranking cache invalidation failed")


def invalidate_popular_locations() -> None:
    invalidate(POPULAR_KEY, POPULAR_BUILD)


def invalidate_top_authors() -> None:
    invalidate(TOP_KEY, TOP_BUILD)


def invalidate_both_rankings() -> None:
    invalidate(POPULAR_KEY, POPULAR_BUILD, TOP_KEY, TOP_BUILD)
