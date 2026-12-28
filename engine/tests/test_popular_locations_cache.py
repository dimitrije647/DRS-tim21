"""Ranking cache integration tests. Only private, per-test DB 15 keys are touched."""

import json
from unittest.mock import Mock

import pytest
from redis.exceptions import ConnectionError, ResponseError, TimeoutError
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from werkzeug.datastructures import MultiDict

from app.config import _positive_seconds
from app.extensions import db
from app.models.interactions import Favorite, Rating
from app.services import location_service as locations
from app.services import ranking_cache as cache
from tests.conftest import requires_postgres, requires_redis

pytestmark = [requires_postgres, requires_redis]
URL = "/api/locations/popular"


@pytest.fixture
def isolated(app, real_rankings, monkeypatch):
    redis, keys = real_rankings
    monkeypatch.setitem(app.config, "POPULAR_LOCATIONS_CACHE_ENABLED", True)
    return redis, *keys[:2]


def measured(client, redis, suffix=""):
    db.session.remove()
    statements, commands = [], []

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    original = redis.execute_command

    def trace(*args, **kwargs):
        commands.append(args[0])
        return original(*args, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(redis, "execute_command", trace)
        event.listen(db.engine, "before_cursor_execute", record)
        try:
            response = client.get(URL + suffix)
        finally:
            event.remove(db.engine, "before_cursor_execute", record)
    print(suffix, response.status_code, "SQL", len(statements), "Redis", commands)
    return response, statements, commands


def test_disabled_and_invalid(client, app, isolated, location, monkeypatch):
    redis, key, _ = isolated
    redis.set(key, "[]", ex=60)
    for suffix in ("?limit=0", "?limit=1&limit=2", "?limit=51"):
        response, sql, commands = measured(client, redis, suffix)
        assert response.status_code == 400 and not sql and not commands
    monkeypatch.setitem(app.config, "POPULAR_LOCATIONS_CACHE_ENABLED", False)
    response, sql, commands = measured(client, redis)
    assert response.status_code == 200 and len(response.json["data"]) == 1
    assert len(sql) == 2 and not commands


def test_canonical_ranking(client, isolated, make_location, author_user, angler_user, monkeypatch):
    redis, key, build = isolated
    monkeypatch.setitem(locations.current_app.config, "POPULAR_LOCATIONS_CACHE_TTL_SECONDS", 600)
    ids = [make_location(author_user).id for _ in range(51)]
    db.session.add(Favorite(location_id=ids[0], user_id=angler_user.id))
    db.session.commit()
    expected = [ids[0], *reversed(ids[1:])][:50]
    cold, sql, commands = measured(client, redis, "?limit=1")
    assert len(sql) == 2 and commands == ["EVAL"] * 3
    assert [i["id"] for i in cold.json["data"]] == expected[:1]
    assert json.loads(redis.get(key)) == [
        {"id": i, "score": int(i == ids[0])} for i in expected
    ]
    assert not redis.exists(build)
    assert 595 <= redis.ttl(key) <= 600
    redis.expire(key, 60)
    deadline = redis.pexpiretime(key)

    monkeypatch.setattr(locations, "_popular_location_query", lambda: pytest.fail("global ranking"))
    for limit in (1, 10, 50):
        response, sql, commands = measured(client, redis, "" if limit == 10 else f"?limit={limit}")
        assert len(sql) == 2 and commands == ["EVAL"]
        assert redis.pexpiretime(key) == deadline
        query = " ".join(sql[0].lower().split())
        assert "favorite_locations" not in query and "sum(" not in query
        assert query.index("where location_ratings.location_id in") < query.index("group by")
        assert [i["id"] for i in response.json["data"]] == expected[:limit]
        assert response.json["data"][0] == cold.json["data"][0]
        assert set(response.json) == {"data"}
        assert not {"score", "favorite_count", "popularity_score", "is_favorite"}.intersection(
            response.json["data"][0]
        )


def test_current_data_and_order(client, isolated, make_location, author_user, angler_user, fish_species):
    redis, key, _ = isolated
    a, b, c = [make_location(author_user) for _ in range(3)]
    db.session.add(Rating(location_id=b.id, user_id=angler_user.id, score=1))
    db.session.commit()
    ids = [c.id, a.id, b.id]
    assert client.get(URL).status_code == 200
    assert json.loads(redis.get(key)) == [
        {"id": c.id, "score": 0}, {"id": a.id, "score": 0}, {"id": b.id, "score": -2},
    ]
    c.description = "New details"
    author_user.first_name = "Updated"
    fish_species.name = "Updated species"
    db.session.add(Rating(location_id=c.id, user_id=angler_user.id, score=4))
    db.session.commit()
    response, sql, commands = measured(client, redis)
    assert len(sql) == 2 and len(commands) == 1
    first, second, third = response.json["data"]
    assert [first["id"], second["id"], third["id"]] == ids
    assert first["description"] == "New details" and first["author"]["first_name"] == "Updated"
    assert first["fish_species"][0]["name"] == "Updated species"
    assert (first["average_rating"], first["rating_count"]) == (4, 1)
    assert (second["average_rating"], second["rating_count"]) == (None, 0)
    assert first == client.get(f"/api/locations/{ids[0]}").json["data"]


def test_empty_and_expiry(client, isolated, app, monkeypatch):
    redis, key, _ = isolated
    monkeypatch.setitem(app.config, "POPULAR_LOCATIONS_CACHE_TTL_SECONDS", 93)
    cold, sql, commands = measured(client, redis)
    assert cold.json == {"data": []} and len(sql) == 1 and len(commands) == 3
    assert redis.get(key) == "[]" and 90 <= redis.ttl(key) <= 93
    redis.expire(key, 30)
    deadline = redis.pexpiretime(key)
    warm, sql, commands = measured(client, redis, "?limit=50")
    assert warm.json == cold.json and not sql and len(commands) == 1
    assert redis.pexpiretime(key) == deadline
    redis.pexpireat(key, 1)
    _, sql, commands = measured(client, redis)
    assert len(sql) == 1 and len(commands) == 3 and redis.ttl(key) > 30


@pytest.mark.parametrize("name", ["POPULAR_LOCATIONS_CACHE_TTL_SECONDS", "TOP_AUTHORS_CACHE_TTL_SECONDS"])
def test_ttl_setting(monkeypatch, name):
    monkeypatch.delenv(name, raising=False)
    assert _positive_seconds(name, 600) == 600
    for valid in (1, 600, 86400):
        monkeypatch.setenv(name, str(valid))
        assert _positive_seconds(name, 600) == valid
    for invalid in ("0", "-1", "1.5", "abc", "86401", "9" * 5000, "", "1_000"):
        monkeypatch.setenv(name, invalid)
        with pytest.raises(ValueError, match=rf"{name}.*1.*86400"):
            _positive_seconds(name, 600)


@pytest.mark.parametrize("raw", [
    "{", "null", "{}", "[null]", '[{"id":1}]', '[{"id":true,"score":1}]',
    '[{"id":1,"score":false}]', '[{"id":0,"score":1}]', '[{"id":2147483648,"score":1}]',
    '[{"id":1,"score":1.5}]', '[{"id":1,"score":NaN}]', '[{"id":1,"score":1,"score":2}]',
    '[{"id":1,"score":2},{"id":1,"score":1}]', '[{"id":1,"score":1},{"id":2,"score":2}]',
    '[{"id":1,"score":0,"private":true}]', '[{"id":1,"score":9223372036854775808}]',
    json.dumps([{"id": i, "score": 0} for i in range(1, 52)]),
    b"\xff", "[" * 1500 + "]" * 1500, "9" * 6000, " " * cache.MAX_BYTES + "[]", None,
], ids=[f"invalid-{i}" for i in range(22)])
def test_bad_entry(client, isolated, location, raw):
    redis, key, build = isolated
    if raw is None:
        redis.rpush(key, "wrong type")
        redis.expire(key, 30)
    else:
        redis.set(key, raw, ex=60)
    response = client.get(URL)
    assert response.status_code == 200
    assert [item["id"] for item in response.json["data"]] == [location.id]
    assert json.loads(redis.get(key)) == [{"id": location.id, "score": 0}]
    assert not redis.exists(build)

def test_missing_cached_location(client, isolated, make_location, author_user, monkeypatch):
    redis, key, _ = isolated
    ids = [make_location(author_user).id for _ in range(3)]
    redis.set(key, json.dumps([{"id": i, "score": 0} for i in (ids[0], 2147483647)]), ex=30)
    ranking = Mock(wraps=locations._popular_location_query)
    monkeypatch.setattr(locations, "_popular_location_query", ranking)
    response, sql, commands = measured(client, redis, "?limit=2")
    assert [item["id"] for item in response.json["data"]] == ids[::-1][:2]
    assert [entry["id"] for entry in json.loads(redis.get(key))] == ids[::-1]
    assert len(sql) == 4 and len(commands) == 3
    ranking.assert_called_once_with()


@pytest.mark.parametrize(("failure", "exc"), [
    (1, ConnectionError), (1, TimeoutError), (2, ConnectionError), (3, ResponseError),
])
def test_redis_failure(client, isolated, location, monkeypatch, caplog, failure, exc):
    redis, key, _ = isolated
    original = redis.execute_command
    attempts = 0

    def fail(*args, **kwargs):
        nonlocal attempts
        attempts += 1
        if attempts == failure:
            raise exc("private-redis-url")
        return original(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(redis, "execute_command", fail)
        response = client.get(URL)
    assert attempts == failure and response.status_code == 200
    assert response.json["data"][0]["id"] == location.id
    assert not redis.exists(key)
    assert "private-redis-url" not in caplog.text


@pytest.mark.parametrize("hit", [False, True])
def test_database_errors_propagate(isolated, location, hit, monkeypatch):
    redis, key, build = isolated
    if hit:
        redis.set(key, json.dumps([{"id": location.id, "score": 0}]), ex=60)
    monkeypatch.setattr(db.session, "execute", Mock(side_effect=OperationalError("sql", {}, None)))

    with pytest.raises(OperationalError):
        locations.list_popular_locations(MultiDict())
    assert not redis.exists(build)
    assert bool(redis.exists(key)) == hit


def test_build_ownership(client, isolated, location):
    redis, key, build = isolated
    old = cache.acquire(key, build, None)
    assert old and 0 < redis.ttl(build) <= 30
    assert cache.acquire(key, build, None) is None
    assert client.get(URL).json["data"][0]["id"] == location.id
    assert redis.get(build) == old and not redis.exists(key)
    redis.pexpireat(build, 1)
    assert not cache.publish(key, build, old, [], 60)
    new = cache.acquire(key, build, None)
    assert new and new != old
    cache.release(build, old)
    assert not cache.publish(key, build, old, [], 60)
    assert redis.get(build) == new
    assert cache.publish(key, build, new, [], 60)
    assert redis.get(key) == "[]" and not redis.exists(build)


def test_invalidation_revokes_publication(isolated):
    redis, key, build = isolated
    token = cache.acquire(key, build, None)
    redis.set(key, "[]", ex=60)
    cache.invalidate(key, build)
    assert not redis.exists(key, build)
    assert not cache.publish(key, build, token, [], 60)
    assert not redis.exists(key)


@pytest.mark.parametrize("stale", [None, b"invalid", "oversized", "list"])
def test_delayed_reader_preserves_replacement(isolated, stale):
    redis, key, build = isolated
    if stale == "list":
        redis.rpush(key, "wrong")
    elif stale == "oversized":
        redis.set(key, "x" * (cache.MAX_BYTES + 1), ex=60)
    elif stale is not None:
        redis.set(key, stale, ex=30)
    observed = cache.read(key)
    if stale in ("oversized", "list"):
        assert observed is None and not redis.exists(key)
    token = cache.acquire(key, build, observed)
    assert token and cache.acquire(key, build, observed) is None
    assert redis.get(build) == token
    assert cache.publish(key, build, token, [], 60)
    assert cache.acquire(key, build, observed) is None
    assert redis.get(key) == "[]" and not redis.exists(build)


@pytest.mark.parametrize("kind", ["oversized", "list"])
def test_unexpected_replacement(isolated, kind, monkeypatch):
    redis, key, build = isolated
    observed = cache.read(key)
    if kind == "list":
        redis.rpush(key, "wrong")
    else:
        redis.set(key, "x" * (cache.MAX_BYTES + 1), ex=60)
    assert cache.acquire(key, build, observed) is None
    assert not redis.exists(build)
    # Make even a discarded GET observable inside the real Lua execution.
    get = "redis.call('GET', KEYS[1])"
    assert get in cache._ACQUIRE
    monkeypatch.setattr(cache, "_ACQUIRE", cache._ACQUIRE.replace(get, "error('unexpected GET')"))
    redis.set(build, "newer", ex=30)
    assert cache.acquire(key, build, observed) is None
    assert redis.get(build) == "newer"
    if kind == "list":
        assert redis.lrange(key, 0, -1) == ["wrong"]
    else:
        assert redis.strlen(key) == cache.MAX_BYTES + 1


@pytest.mark.parametrize("script", [cache._ACQUIRE, cache._PUBLISH], ids=["acquire", "publish"])
def test_lost_reply(client, isolated, location, monkeypatch, script):
    redis, key, build = isolated
    original = redis.eval
    calls = []

    def lose_reply(lua, *args):
        calls.append(lua)
        result = original(lua, *args)
        if lua == script:
            assert result == 1
            raise TimeoutError()
        return result

    monkeypatch.setattr(redis, "eval", lose_reply)
    assert client.get(URL).json["data"][0]["id"] == location.id
    if script == cache._ACQUIRE:
        assert calls == [cache._ACQUIRE] and not redis.exists(key)
        assert 0 < redis.ttl(build) <= 30
    else:
        assert calls == [cache._ACQUIRE, cache._PUBLISH]
        assert json.loads(redis.get(key))[0]["id"] == location.id and not redis.exists(build)


@pytest.mark.parametrize("executed", [True, False])
def test_cleanup_timeout_preserves_database_error(isolated, monkeypatch, executed):
    redis, key, build = isolated
    original = redis.eval
    failure = OperationalError("sql", {}, None)

    def fail_release(lua, *args):
        if lua == cache._RELEASE:
            if executed:
                assert original(lua, *args) == 1
            raise TimeoutError()
        return original(lua, *args)

    monkeypatch.setattr(redis, "eval", fail_release)
    monkeypatch.setattr(db.session, "execute", Mock(side_effect=failure))
    with pytest.raises(OperationalError) as caught:
        locations.list_popular_locations(MultiDict())
    assert caught.value is failure and not redis.exists(key)
    if executed:
        assert not redis.exists(build)
    else:
        assert 0 < redis.ttl(build) <= 30
