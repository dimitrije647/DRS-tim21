"""Top Authors integration checks against isolated PostgreSQL and Redis."""
import json
from datetime import timedelta
from unittest.mock import Mock

import pytest
from redis.exceptions import ConnectionError, TimeoutError
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from werkzeug.datastructures import MultiDict

from app.extensions import db
from app.models.catch import CatchRecord
from app.models.enums import UserRole
from app.models.interactions import Rating
from app.models.location import FishingLocation, FishSpecies
from app.models.user import User
from app.services import author_service as authors
from app.services import ranking_cache as cache
from app.utils.time import to_iso, utc_now
from tests.conftest import requires_postgres, requires_redis
from tests.test_top_authors import PUBLIC, URL, catch, ids, top

pytestmark = [requires_postgres, requires_redis]
FLAG = "TOP_AUTHORS_CACHE_ENABLED"
TTL = "TOP_AUTHORS_CACHE_TTL_SECONDS"


@pytest.fixture
def isolated(app, real_rankings, monkeypatch):
    redis, keys = real_rankings
    monkeypatch.setitem(app.config, FLAG, True)
    monkeypatch.setitem(app.config, TTL, 600)
    return redis, *keys[2:]


def measure(client, redis, expected, suffix="", status=200):
    db.session.remove()
    statements = []
    commands = Mock(wraps=redis.execute_command)

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(" ".join(statement.lower().split()))

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(redis, "execute_command", commands)
        event.listen(db.engine, "before_cursor_execute", record)
        try:
            response = client.get(URL + suffix)
        finally:
            event.remove(db.engine, "before_cursor_execute", record)
    assert response.status_code == status
    assert (len(statements), commands.call_count) == expected
    return response.json.get("data"), statements


def entry(uid, mean=None, ratings=0, locations=1):
    return dict(id=uid, average_rating_hundredths=mean, rating_count=ratings, location_count=locations)


def test_disabled_and_invalid(client, app, isolated, location, monkeypatch):
    redis, key, _ = isolated
    redis.set(key, "[]", ex=60)
    for suffix in ("?limit=0", "?limit=51", "?limit=1&limit=2", "?limit=a"):
        measure(client, redis, (0, 0), suffix, 400)
    monkeypatch.setitem(app.config, FLAG, False)
    assert len(measure(client, redis, (2, 0))[0]) == 1


def test_canonical(client, isolated, make_user, make_location, angler_user, monkeypatch):
    redis, key, build = isolated
    expected = []
    for _ in range(51):
        loc = make_location(make_user(UserRole.AUTHOR))
        expected.append(loc.author_id)
    db.session.add(Rating(location_id=loc.id, user_id=angler_user.id, score=1))
    db.session.commit()
    expected = [expected[-1], *expected[:49]]
    catches = Mock(wraps=authors._largest_catches_by_author)
    monkeypatch.setattr(authors, "_largest_catches_by_author", catches)
    cold, _ = measure(client, redis, (2, 3), "?limit=1")
    catches.assert_called_once_with(expected[:1])
    assert ids(cold) == expected[:1]
    assert json.loads(redis.get(key)) == [
        entry(expected[0], 100, 1), *[entry(uid) for uid in expected[1:]],
    ]
    assert not redis.exists(build) and 595 <= redis.ttl(key) <= 600
    redis.expire(key, 60)
    deadline = redis.pexpiretime(key)
    for name in ("ranked_authors", "_statistics_query"):
        monkeypatch.setattr(authors, name, Mock(side_effect=AssertionError(name)))
    for limit in (1, 5, 10, 50):
        suffix = "" if limit == 10 else f"?limit={limit}"
        items, (users, winners) = measure(client, redis, (2, 1), suffix)
        assert ids(items) == expected[:limit] and items[0] == cold[0]
        assert "exists" in users and "users.id in" in users and "users.role in" in users
        assert "fishing_locations.author_id = users.id" in users
        assert "where fishing_locations.author_id in" in winners and "row_number()" in winners
        assert all(term not in users + winners for term in ("location_ratings", "avg(", "count("))
        catches.assert_called_with(expected[:limit])
        assert redis.pexpiretime(key) == deadline


def test_empty_and_expiry(client, app, isolated, monkeypatch):
    redis, key, _ = isolated
    monkeypatch.setitem(app.config, TTL, 90)
    assert measure(client, redis, (1, 3))[0] == []
    assert redis.get(key) == "[]" and 85 <= redis.ttl(key) <= 90
    assert measure(client, redis, (0, 1))[0] == []
    redis.pexpireat(key, 1)
    assert measure(client, redis, (1, 3))[0] == []


def test_precision(client, isolated, make_location, make_user, angler_user, auth_headers):
    redis, key, _ = isolated
    make_user(UserRole.AUTHOR)
    make_location(angler_user)
    expected = []
    for i, scores in enumerate(([5], [5, 5, 4], [5, 4, 4], [5]+[4]*13, [5]+[4]*14, [1], [])):
        user = make_user(UserRole.ADMIN if i == 0 else UserRole.AUTHOR)
        for score in scores:
            loc = make_location(user)
            db.session.add(Rating(location_id=loc.id, user_id=angler_user.id, score=score))
        make_location(user)
        expected.append(entry(user.id, [500, 467, 433, 407, 407, 100, None][i],
                              len(scores), len(scores) + 1))
    assert [u.id for u, _ in authors.ranked_authors(50)] == ids(expected)
    cold = top(client)
    assert json.loads(redis.get(key)) == expected
    warm = top(client, headers=auth_headers(angler_user))
    assert cold == warm and ids(warm) == ids(expected)
    assert [x["average_rating"] for x in warm] == [5, 4.67, 4.33, 4.07, 4.07, 1, None]
    assert [x["rating_count"] for x in warm] == [1, 3, 3, 14, 15, 1, 0]
    assert all(set(x) == PUBLIC | {"created_at", "location_count", "average_rating",
                                   "rating_count", "largest_catch"} for x in warm)


def test_hundredths_without_float_truncation(client, isolated, author_user, angler_user, make_location):
    redis, key, _ = isolated
    for score in [3] * 11 + [2] * 9:
        loc = make_location(author_user)
        db.session.add(Rating(location_id=loc.id, user_id=angler_user.id, score=score))
    db.session.commit()
    assert authors.ranked_authors(1)[0][1].average_rating == 2.55
    assert measure(client, redis, (2, 3))[0][0]["average_rating"] == 2.55
    assert json.loads(redis.get(key))[0]["average_rating_hundredths"] == 255
    assert measure(client, redis, (2, 1))[0][0]["average_rating"] == 2.55


def test_fresh_details(client, isolated, author_user, location, angler_user, fish_species):
    assert top(client)[0]["largest_catch"] is None
    author_user.first_name, author_user.last_name = "Updated", "Publisher"
    author_user.profile_image_url = "new.jpg"
    author_user.role = UserRole.ADMIN
    author_user.created_at -= timedelta(days=1)
    now = utc_now()
    args = (angler_user.id, location.id, fish_species.id)
    later = catch(*args, 9, now + timedelta(days=1))
    winner = catch(*args, 9, now)
    tied = catch(*args, 9, now)
    db.session.commit()
    registered = to_iso(author_user.created_at)
    later_id, winner_id, tied_id = later.id, winner.id, tied.id
    redis = isolated[0]
    item = measure(client, redis, (2, 1))[0][0]
    assert item["first_name"] == "Updated" and item["last_name"] == "Publisher"
    assert item["role"] == "ADMIN" and item["profile_image_url"] == "new.jpg"
    assert item["created_at"] == registered
    assert item["largest_catch"]["catch_id"] == winner_id
    db.session.get(CatchRecord, later_id).weight_kg = 10
    db.session.get(User, args[0]).first_name = "Changed"
    db.session.get(FishingLocation, args[1]).name = "New lake"
    db.session.get(FishSpecies, args[2]).name = "New species"
    db.session.commit()
    record = measure(client, redis, (2, 1))[0][0]["largest_catch"]
    assert record["catch_id"] == later_id and record["angler"]["first_name"] == "Changed"
    assert record["location"]["name"] == "New lake" and record["fish_species"]["name"] == "New species"
    db.session.delete(db.session.get(CatchRecord, later_id))
    db.session.delete(db.session.get(CatchRecord, winner_id))
    db.session.commit()
    assert measure(client, redis, (2, 1))[0][0]["largest_catch"]["catch_id"] == tied_id


@pytest.mark.parametrize("change", ["delete", "role", "last", "empty"])
def test_recovery(client, isolated, make_location, make_user, change, monkeypatch):
    redis, key, _ = isolated
    users = [make_user(UserRole.AUTHOR) for _ in range(1 if change == "empty" else 3)]
    pubs = [make_location(user) for user in users]
    before = ids(top(client))
    target = len(users) // 2
    if change == "role":
        users[target].role = UserRole.ANGLER
    else:
        db.session.delete(pubs[target])
        db.session.flush()
        if change == "delete":
            db.session.delete(users[target])
    db.session.commit()
    if target:
        assert ids(top(client, "?limit=1")) == before[:1]
        assert ids(json.loads(redis.get(key))) == before
    before.pop(target)
    catches = Mock(wraps=authors._largest_catches_by_author)
    monkeypatch.setattr(authors, "_largest_catches_by_author", catches)
    items, _ = measure(client, redis, (3 if before else 2, 3))
    assert ids(items) == ids(json.loads(redis.get(key))) == before
    catches.assert_called_once_with(before)


@pytest.mark.parametrize("raw", [
    "{", "null", "{}", "[null]", "[{}]", b"\xff", "[" * 1500 + "]" * 1500,
    " " * cache.MAX_BYTES + "[]", None, '[{"id":1,"id":1,"rating_count":0,'
    '"location_count":1,"average_rating_hundredths":null}]',
    *[json.dumps(rows) for rows in [
        [entry(i) for i in range(1, 52)], [entry(1), entry(1)], [dict(entry(1), name="x")],
        [entry(1, 100)], [entry(1, None, 1)], [entry(1), entry(2, 300, 1)],
        [entry(1, 100, 1), entry(2, 200, 1)], [entry(2), entry(1)],
        [entry(1), entry(2, locations=2)],
    ]],
    *[json.dumps([entry(x)]) for x in (True, 0, -1, 2**31, 1.0, "1")],
    *[json.dumps([entry(1, x, 1)]) for x in (False, 99, 501, 400.0, float("nan"), "400")],
    *[json.dumps([entry(1, 400, x)]) for x in (True, -1, 2**63, 1.0)],
    *[json.dumps([entry(1, locations=x)]) for x in (True, 0, -1, 2**63, 1.0)],
], ids=lambda raw: "invalid")
def test_corrupt(client, isolated, location, raw):
    redis, key, _ = isolated
    uid = location.author_id
    if raw is None:
        redis.rpush(key, "wrong")
    else:
        redis.set(key, raw, ex=60)
    # Rejected before user hydration, even when the corrupt IDs don't exist.
    assert ids(measure(client, redis, (2, 3))[0]) == [uid]
    assert json.loads(redis.get(key)) == [entry(uid)]


@pytest.mark.parametrize("stage,error", [
    (1, ConnectionError), (1, TimeoutError), (2, ConnectionError), (3, TimeoutError),
])
def test_redis_errors(client, isolated, location, monkeypatch, stage, error, caplog):
    redis, key, _ = isolated
    original = redis.execute_command
    attempts = 0

    def fail(*args, **kwargs):
        nonlocal attempts
        attempts += 1
        if attempts == stage:
            raise error("private-value")
        return original(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(redis, "execute_command", fail)
        assert ids(top(client)) == [location.author_id]
    assert attempts == stage and not redis.exists(key)
    assert "private-value" not in caplog.text


@pytest.mark.parametrize("stage", ["rank", "users", "cold_catches", "warm_catches"])
def test_sql_errors(client, isolated, location, monkeypatch, stage):
    redis, key, build = isolated
    warm = stage in ("users", "warm_catches")
    if warm:
        top(client)
    failure = OperationalError("sql", {}, None)
    if stage == "users":
        monkeypatch.setattr(db.session, "scalars", Mock(side_effect=failure))
    else:
        name = "ranked_authors" if stage == "rank" else "_largest_catches_by_author"
        monkeypatch.setattr(authors, name, Mock(side_effect=failure))
    with pytest.raises(OperationalError) as caught:
        authors.list_top_authors(MultiDict())
    assert caught.value is failure and bool(redis.exists(key)) == warm
    assert not redis.exists(build)


def test_internal_consumers(client, isolated, author_user, admin_user, make_location,
                            make_user, monkeypatch):
    redis, key, _ = isolated
    first = make_location(author_user)
    second = make_location(author_user)
    other = make_location(admin_user)
    for _ in range(3):
        db.session.add(Rating(location_id=first.id, user_id=make_user().id, score=5))
    db.session.add(Rating(location_id=second.id, user_id=make_user().id, score=1))
    db.session.commit()
    cold = top(client)
    assert cold[0]["average_rating"] == 4 and cold[0]["rating_count"] == 4
    snapshot = redis.get(key)
    db.session.add(Rating(location_id=other.id, user_id=make_user().id, score=5))
    db.session.commit()
    uid = admin_user.id
    with monkeypatch.context() as patch:
        patch.setattr(redis, "execute_command", Mock(side_effect=AssertionError("Redis access")))
        assert authors.ranked_authors(5)[0][0].id == uid
        assert client.get(f"/api/authors/{uid}").json["data"]["average_rating"] == 5
    assert redis.get(key) == snapshot and top(client) == cold


def test_independent_rankings(client, app, isolated, location, monkeypatch):
    redis, key, build = isolated
    popular, lock = cache.POPULAR_KEY, cache.POPULAR_BUILD
    url = "/api/locations/popular"
    assert client.get(url).status_code == 200 and not redis.exists(popular)
    monkeypatch.setitem(app.config, "POPULAR_LOCATIONS_CACHE_ENABLED", True)
    monkeypatch.setitem(app.config, "POPULAR_LOCATIONS_CACHE_TTL_SECONDS", 83)
    token = cache.acquire(popular, lock, None)
    assert token and top(client) and redis.get(lock) == token
    assert 595 <= redis.ttl(key) <= 600
    saved = redis.get(key)
    cache.release(lock, token)
    assert client.get(url).status_code == 200 and redis.get(key) == saved
    assert 78 <= redis.ttl(popular) <= 83
    other = redis.get(popular)
    redis.set(key, "bad", ex=60)
    assert top(client) and redis.get(popular) == other
    redis.set(popular, "bad", ex=60)
    assert client.get(url).status_code == 200 and redis.get(key) == saved
    cache.invalidate(key, build)
    token = cache.acquire(key, build, None)
    assert token and top(client) and redis.get(build) == token and not redis.exists(key)
    redis.pexpireat(build, 1)
    assert top(client) and redis.exists(key)
    monkeypatch.setitem(app.config, FLAG, False)
    redis.set(key, "[]", ex=30)
    assert top(client) and redis.get(key) == "[]" and redis.get(popular) == other
