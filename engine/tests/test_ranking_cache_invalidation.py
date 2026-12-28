"""Production writes and post-commit ranking invalidation on PostgreSQL and Redis DB 15."""
import json
from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from redis.exceptions import ConnectionError, TimeoutError
from sqlalchemy import event, select
from sqlalchemy.exc import OperationalError

from app.extensions import db
from app.models.enums import UserRole
from app.models.interactions import Favorite, Rating
from app.models.location import FishingLocation
from app.services import author_service, dev_seed, location_service, rating_service
from app.services import ranking_cache as cache
from app.utils.time import utc_now
from tests.conftest import requires_postgres, requires_redis
from tests.test_auth import payload as registration
from tests.test_create_location import payload as new_location

pytestmark = [requires_postgres, requires_redis]
LOC = "/api/locations"
POPULAR = LOC + "/popular"
TOP = "/api/authors/top"
P_FLAG = "POPULAR_LOCATIONS_CACHE_ENABLED"
T_FLAG = "TOP_AUTHORS_CACHE_ENABLED"


@pytest.fixture(params=[(False, False), (True, False), (False, True), (True, True)])
def flags(request, app, monkeypatch):
    popular, authors = request.param
    monkeypatch.setitem(app.config, P_FLAG, popular)
    monkeypatch.setitem(app.config, T_FLAG, authors)


@pytest.fixture
def enabled(app, monkeypatch):
    for flag in (P_FLAG, T_FLAG):
        monkeypatch.setitem(app.config, flag, True)
        monkeypatch.setitem(app.config, flag.replace("ENABLED", "TTL_SECONDS"), 600)


@pytest.fixture
def voter(angler_user, auth_headers):
    return auth_headers(angler_user)


def snapshot(redis, keys):
    return [(redis.get(k), redis.pexpiretime(k)) for k in keys]


def guarded_executor(execute, trace, expected_keys):
    """Reject unexpected ranking DELs before sending even the first key to Redis."""
    def as_bytes(value):
        if isinstance(value, str):
            return value.encode()
        if isinstance(value, bytes):
            return value
        raise AssertionError("Unsupported Redis argument type")

    expected = tuple(map(as_bytes, expected_keys))

    def record(command, *args, **kwargs):
        if as_bytes(command).upper() == b"DEL" and any(
            as_bytes(key).startswith((b"locations:", b"authors:")) for key in args
        ):
            if trace != ["commit"] or tuple(map(as_bytes, args)) != expected:
                raise AssertionError("Unexpected ranking deletion")
            trace.append(expected_keys)
        return execute(command, *args, **kwargs)

    return record


@pytest.mark.parametrize("args", [
    ("authors:test:private", "authors:test:private:build"),
    (b"authors:test:private", b"authors:test:private:build"),
    ("authors:test:private", b"authors:test:private:build"),
])
def test_guard_accepts_equivalent_keys_only_after_commit(args):
    execute = Mock()
    keys = (b"authors:test:private", "authors:test:private:build")
    trace = []
    record = guarded_executor(execute, trace, keys)
    with pytest.raises(AssertionError, match="Unexpected ranking deletion"):
        record(b"DEL", *args)
    execute.assert_not_called()
    trace.append("commit")
    record(b"DEL", *args)
    assert trace == ["commit", keys]
    execute.assert_called_once_with(b"DEL", *args)


def test_guard_rejects_integer_list_before_dispatch():
    execute = Mock()
    key = b"authors:test:private"
    record = guarded_executor(execute, ["commit"], (key,))
    with pytest.raises(AssertionError, match="Unsupported Redis argument type"):
        record("DEL", list(key))
    execute.assert_not_called()


@pytest.mark.parametrize("args", [
    ("authors:test:private", b"authors:top:build"),
    ("authors:test:private", "authors:test:private:build", b"locations:popular"),
    (b"authors:test:private:build", "authors:test:private"),
    ("authors:test:private",),
])
def test_guard_rejects_wrong_first_deletion_before_dispatch(args):
    execute = Mock()
    keys = ("authors:test:private", "authors:test:private:build")
    record = guarded_executor(execute, ["commit"], keys)
    with pytest.raises(AssertionError, match="Unexpected ranking deletion"):
        record("DEL", *args)
    execute.assert_not_called()


@pytest.mark.parametrize("extra", [
    ("locations:popular", "locations:popular:build"),
    (b"authors:top", b"authors:top:build"),
    ("locations:unexpected",),
    ("authors:test:private", "authors:test:private:build"),
])
def test_guard_refuses_extra_deletion_before_dispatch(extra):
    # No live client here, even if this protection regresses.
    execute = Mock()
    keys = ("authors:test:private", "authors:test:private:build")
    record = guarded_executor(execute, ["commit"], keys)
    record("DEL", *keys)
    with pytest.raises(AssertionError, match="Unexpected ranking deletion"):
        record("DEL", *extra)
    execute.assert_called_once_with("DEL", *keys)
    record("DEL", "auth:test")
    execute.assert_called_with("DEL", "auth:test")


@contextmanager
def expect_write(real_rankings, affected=4, committed=True):
    """Check the real command, its order relative to commit and the untouched keys."""
    redis, keys = real_rankings
    for i, key in enumerate(keys):
        redis.set(key, f"before-{i}", ex=30)
    before = snapshot(redis, keys)
    trace = []
    commit, execute = db.session.commit, redis.execute_command

    def commit_then_record():
        commit()
        trace.append("commit")

    # Count SQL inside the production invalidation call only.
    sql = []
    invalidate = cache.invalidate

    def observe(*args):
        def record_sql(*params):
            sql.append(params[2])
        event.listen(db.engine, "before_cursor_execute", record_sql)
        try:
            invalidate(*args)
        finally:
            event.remove(db.engine, "before_cursor_execute", record_sql)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(db.session, "commit", commit_then_record)
        patch.setattr(redis, "execute_command", guarded_executor(execute, trace, keys[:affected]))
        patch.setattr(cache, "invalidate", observe)
        yield
    expected = ["commit"] if committed else []
    if affected:
        expected.append(keys[:affected])
    assert trace == expected and not sql
    assert snapshot(redis, keys) == [(None, -2)] * affected + before[affected:]


def test_locations(client, real_rankings, flags, author_user, auth_headers, new_location):
    headers = auth_headers(author_user)
    with expect_write(real_rankings):
        response = client.post(LOC, json=new_location, headers=headers)
        assert response.status_code == 201
    uid = response.json["data"]["id"]
    for _ in range(2):  # changed, then unchanged
        with expect_write(real_rankings):
            response = client.patch(f"{LOC}/{uid}", json={"name": "River bend"}, headers=headers)
            assert response.status_code == 200 and response.json["data"]["name"] == "River bend"
    with expect_write(real_rankings):
        assert client.delete(f"{LOC}/{uid}", headers=headers).status_code == 204
    assert db.session.get(FishingLocation, uid) is None


def test_ratings(client, real_rankings, flags, location, voter):
    url = f"{LOC}/{location.id}/ratings/me"
    previous = None
    for score in (2, 5, 5):
        with expect_write(real_rankings):
            response = client.put(url, json={"score": score}, headers=voter)
            assert response.status_code == 200
        data = response.json["data"]
        assert data["score"] == db.session.scalar(select(Rating.score)) == score
        if previous and previous["score"] == score:
            assert data == previous
        previous = data
    with expect_write(real_rankings):
        assert client.delete(url, headers=voter).status_code == 204
    assert db.session.scalar(select(Rating.id)) is None


def test_favorites(client, real_rankings, flags, location, voter):
    url = f"{LOC}/{location.id}/favorite"
    for put in (True, True, False, False):
        with expect_write(real_rankings, 2):
            request = client.put if put else client.delete
            assert request(url, headers=voter).status_code == 204
        assert (db.session.scalar(select(Favorite.user_id)) is not None) == put


def test_seed(real_rankings, flags):
    for first in (True, False):
        with expect_write(real_rankings):
            result = dev_seed.seed_development_data()
        assert bool(result.created["locations"]) == first
        assert db.session.scalar(select(FishingLocation.id))


def test_unrelated(client, real_rankings, flags, location, voter, fish_species, registration):
    with expect_write(real_rankings, 0):
        assert client.post("/api/auth/register", json=registration).status_code == 201
    for url, detail, body, change in [
        (f"{LOC}/{location.id}/comments", "/api/comments",
         {"title": "Dawn", "content": "Carp"}, {"content": "Updated"}),
        ("/api/catches", "/api/catches", {"location_id": location.id, "fish_species_id": fish_species.id,
         "weight_kg": 3, "caught_at": utc_now().isoformat()}, {"weight_kg": 5}),
    ]:
        with expect_write(real_rankings, 0):
            response = client.post(url, json=body, headers=voter)
            assert response.status_code == 201
        item = f"{detail}/{response.json['data']['id']}"
        with expect_write(real_rankings, 0):
            assert client.patch(item, json=change, headers=voter).status_code == 200
        with expect_write(real_rankings, 0):
            assert client.delete(item, headers=voter).status_code == 204


def test_rejected_requests(client, real_rankings, location, author_user, auth_headers, voter):
    owner = auth_headers(author_user)
    url = f"{LOC}/{location.id}"
    ratings = url + "/ratings/me"
    for request, path, headers, body, status in [
        (client.post, LOC, owner, {}, 400),
        (client.patch, url, voter, {"name": "Test"}, 403),
        (client.delete, url, {}, None, 401),
        (client.put, ratings, owner, {"score": 3}, 403),
        (client.put, ratings, voter, {"score": 6}, 400),
        (client.delete, ratings, voter, None, 404),
        (client.delete, LOC + "/2147483647", owner, None, 404),
    ]:
        with expect_write(real_rankings, 0, committed=False):
            assert request(path, headers=headers, json=body).status_code == status


@pytest.mark.parametrize("stage", ["scalars", "commit", "flush"])
def test_failed_transaction(real_rankings, location, angler_user, stage):
    uid, lid = angler_user.id, location.id
    failure = OperationalError("injected", {}, None)
    with expect_write(real_rankings, 0, committed=False):
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(db.session, stage, Mock(side_effect=failure))
            with pytest.raises(OperationalError) as caught:
                if stage == "flush":
                    dev_seed.seed_development_data()
                else:
                    rating_service.save_rating(lid, uid, {"score": 5})
            assert caught.value is failure
        if stage == "flush":
            db.session.rollback()
        assert not db.session().in_transaction()
    assert db.session.scalar(select(Rating.id)) is None


def test_author_only_primitive(real_rankings):
    redis, keys = real_rankings
    for key in keys:
        redis.set(key, "test", ex=30)
    before = snapshot(redis, keys[:2])
    with pytest.MonkeyPatch.context() as patch:
        delete = Mock(wraps=redis.delete)
        patch.setattr(redis, "delete", delete)
        cache.invalidate_top_authors()
        delete.assert_called_once_with(*keys[2:])
    assert not redis.exists(*keys[2:]) and snapshot(redis, keys[:2]) == before


def check_rankings(client, real_rankings):
    """Compare canonical payloads and full HTTP responses to uncached SQL results."""
    redis, (popular, _, top, _) = real_rankings
    db.session.remove()
    rows = db.session.execute(location_service._popular_location_query().limit(50)).all()
    ranked = author_service.ranked_authors(50)
    expected = [{"id": row[0].id, "score": row[3]} for row in rows]
    aggregates = [author_service._top_entry(user, stats) for user, stats in ranked]
    with pytest.MonkeyPatch.context() as patch:
        from flask import current_app
        for flag in (P_FLAG, T_FLAG):
            patch.setitem(current_app.config, flag, False)
        reference = [client.get(path + "?limit=50").json for path in (POPULAR, TOP)]
    for i, (path, key, entries) in enumerate(((POPULAR, popular, expected), (TOP, top, aggregates))):
        db.session.remove()
        response = client.get(path + "?limit=1")
        assert response.status_code == 200 and response.json == {"data": reference[i]["data"][:1]}
        assert json.loads(redis.get(key)) == entries and 590 <= redis.ttl(key) <= 600
        deadline = redis.pexpiretime(key)
        assert client.get(path + "?limit=50").json == reference[i]
        assert redis.pexpiretime(key) == deadline
    assert all("is_favorite" not in item for item in reference[0]["data"])
    return [[item["id"] for item in result["data"]] for result in reference]


def test_end_to_end(client, real_rankings, enabled, make_location, make_user, author_user,
                    auth_headers, new_location, voter):
    redis, keys = real_rankings
    other = make_user(UserRole.AUTHOR)
    first, second = author_user.id, other.id
    owner = auth_headers(author_user)
    existing = make_location(other).id
    assert check_rankings(client, real_rankings) == [[existing], [second]]
    created = client.post(LOC, json=new_location, headers=owner).json["data"]["id"]
    assert not redis.exists(*keys)
    assert check_rankings(client, real_rankings) == [[created, existing], [first, second]]
    url = f"{LOC}/{created}"
    rating = url + "/ratings/me"
    favorite = url + "/favorite"
    assert client.put(f"{LOC}/{existing}/ratings/me", headers=voter, json={"score": 4}).status_code == 200
    check_rankings(client, real_rankings)
    for score, order in [(5, [[created, existing], [first, second]]),
                         (1, [[existing, created], [second, first]])]:
        assert client.put(rating, headers=voter, json={"score": score}).status_code == 200
        assert not redis.exists(*keys)
        assert check_rankings(client, real_rankings) == order
    assert client.delete(rating, headers=voter).status_code == 204
    assert not redis.exists(*keys)
    assert check_rankings(client, real_rankings) == [[existing, created], [second, first]]
    saved = snapshot(redis, keys[2:])
    for method, order in ((client.put, [created, existing]), (client.delete, [existing, created]),
                          (client.put, [created, existing])):
        assert method(favorite, headers=voter).status_code == 204
        assert not redis.exists(*keys[:2]) and snapshot(redis, keys[2:]) == saved
        assert check_rankings(client, real_rankings) == [order, [second, first]]
        assert snapshot(redis, keys[2:]) == saved
    assert client.put(rating, headers=voter, json={"score": 5}).status_code == 200
    check_rankings(client, real_rankings)
    assert client.delete(url, headers=owner).status_code == 204
    assert not redis.exists(*keys)
    assert db.session.scalar(select(Rating.id).where(Rating.location_id == created)) is None
    assert db.session.scalar(select(Favorite.user_id).where(Favorite.location_id == created)) is None
    assert check_rankings(client, real_rankings) == [[existing], [second]]


def test_reads_disabled_between_populations(app, client, real_rankings, enabled, location, voter):
    redis, keys = real_rankings
    url = f"{LOC}/{location.id}/ratings/me"
    check_rankings(client, real_rankings)
    with pytest.MonkeyPatch.context() as patch:
        for flag in (P_FLAG, T_FLAG):
            patch.setitem(app.config, flag, False)
        assert client.put(url, headers=voter, json={"score": 5}).status_code == 200
        assert not redis.exists(*keys)
    check_rankings(client, real_rankings)
    assert json.loads(redis.get(keys[0]))[0]["score"] == 2


@pytest.mark.parametrize("failure", ["connection", "timeout", "lost_reply"])
def test_redis_failure_and_recovery(client, real_rankings, enabled, location, voter, failure, caplog):
    redis, keys = real_rankings
    key, build, top, lock = keys
    lid = location.id
    old = cache.acquire(key, build, None)
    rows = db.session.execute(location_service._popular_location_query()).all()
    stale = [{"id": row[0].id, "score": row[3]} for row in rows]
    redis.set(top, "[]", ex=60)
    redis.set(lock, "private-token", ex=30)
    delete = redis.delete
    calls = []

    def interrupt(*args):
        calls.append(args)
        # Independent connection sees the committed rating before DEL.
        with db.engine.connect() as conn:
            assert conn.scalar(select(Rating.score).where(Rating.location_id == lid)) == 5
        if failure == "lost_reply":
            assert delete(*args) == 3
        exc = ConnectionError if failure == "connection" else TimeoutError
        raise exc("sensitive-url")

    url = f"{LOC}/{lid}/ratings/me"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(redis, "delete", interrupt)
        rollback = Mock(wraps=db.session.rollback)
        patch.setattr(db.session, "rollback", rollback)
        response = client.put(url, json={"score": 5}, headers=voter)
        assert response.status_code == 200 and response.json["data"]["score"] == 5
        rollback.assert_not_called()
    assert calls == [keys] and old
    assert "Ranking cache invalidation failed" in caplog.text
    assert all(secret not in caplog.text for secret in ("sensitive-url", "private-token", old))
    if failure == "lost_reply":
        assert not redis.exists(*keys)
        assert not cache.publish(key, build, old, stale, 600)
    else:
        assert 0 < redis.ttl(build) <= 30 and redis.get(top) == "[]"
        assert cache.publish(key, build, old, stale, 600)
        assert json.loads(redis.get(key)) == [{"id": lid, "score": 0}]
        assert 595 <= redis.ttl(key) <= 600 and not redis.exists(build)
        assert not cache.publish(key, build, old, stale, 600)
    assert client.put(url, json={"score": 4}, headers=voter).status_code == 200
    assert not redis.exists(*keys)
    check_rankings(client, real_rankings)


def test_revoked_replaced_and_delayed(client, real_rankings, enabled, location, voter):
    redis, (key, build, top, lock) = real_rankings
    url = f"{LOC}/{location.id}/ratings/me"
    observed = cache.read(key)
    assert observed is None
    old = cache.acquire(top, lock, None)
    stale = [author_service._top_entry(*pair) for pair in author_service.ranked_authors(50)]
    assert old and stale[0]["rating_count"] == 0
    assert client.put(url, json={"score": 5}, headers=voter).status_code == 200
    assert not redis.exists(lock) and not cache.publish(top, lock, old, stale, 600)
    new = cache.acquire(top, lock, None)
    cache.release(lock, old)
    assert new and redis.get(lock) == new and not cache.publish(top, lock, old, stale, 600)
    # Reader observed a miss before commit but acquired ownership afterwards.
    token = cache.acquire(key, build, observed)
    assert token
    location_service._rank_popular(50, token)
    assert json.loads(redis.get(key))[0]["score"] == 2


def test_overlapping_writers(real_rankings, location, angler_user, monkeypatch):
    redis, keys = real_rankings
    lid, uid = location.id, angler_user.id
    old = cache.acquire(*keys[:2], None)
    delete = redis.delete
    calls = []

    def interleave(*args):
        calls.append(args)
        if len(calls) == 1:
            # Writer A committed. B commits and invalidates before A sends DEL.
            rating_service.save_rating(lid, uid, {"score": 4})
        return delete(*args)

    monkeypatch.setattr(redis, "delete", interleave)
    rating_service.save_rating(lid, uid, {"score": 1})
    assert calls == [keys, keys] and not redis.exists(*keys)
    assert db.session.scalar(select(Rating.score)) == 4
    assert old and not cache.publish(*keys[:2], old, [], 600)


def test_inflight_hydration(app, client, real_rankings, enabled, make_user, make_location,
                            angler_user, monkeypatch):
    publications = [make_location(make_user(UserRole.AUTHOR)) for _ in range(2)]
    first, second = [loc.author_id for loc in publications]
    target = publications[1].id
    uid = angler_user.id
    assert check_rankings(client, real_rankings)[1] == [first, second]
    hydrate = author_service._hydrate_top

    def interleave(stats, limit):
        with app.app_context():  # separate Flask-SQLAlchemy session
            rating_service.save_rating(target, uid, {"score": 5})
        return hydrate(stats, limit)

    monkeypatch.setattr(author_service, "_hydrate_top", interleave)
    assert [item["id"] for item in client.get(TOP).json["data"]] == [first, second]
    assert not real_rankings[0].exists(*real_rankings[1])
    assert [item["id"] for item in client.get(TOP).json["data"]] == [second, first]
