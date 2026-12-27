"""Personal favorites through the API on isolated PostgreSQL and Redis."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal
from threading import Barrier

import pytest
from sqlalchemy import delete, event, select

from app.extensions import db
from app.models.catch import CatchRecord
from app.models.enums import UserRole
from app.models.interactions import Comment, Favorite, Rating
from app.models.location import FishingLocation
from app.utils.time import to_iso, utc_now
from tests.conftest import requires_postgres, requires_redis

pytestmark = [requires_postgres, requires_redis]
COLLECTION = "/api/users/me/favorites"
STATUS = f"{COLLECTION}/status"


@pytest.fixture
def url(location):
    return f"/api/locations/{location.id}/favorite"


@pytest.fixture
def headers(auth_headers, angler_user):
    return auth_headers(angler_user)


@contextmanager
def listen(target, name, callback):
    event.listen(target, name, callback)
    try:
        yield
    finally:
        event.remove(target, name, callback)


@pytest.mark.parametrize("method", ["GET", "PUT", "DELETE", "STATUS"])
def test_authentication(client, url, method, headers, angler_user, auth_headers):
    expired = auth_headers(angler_user, expires_delta=timedelta(minutes=-1))
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    for credentials, code in [
        ({}, "AUTHORIZATION_REQUIRED"),
        ({"Authorization": "Bearer invalid"}, "INVALID_TOKEN"),
        (expired, "TOKEN_EXPIRED"),
        (headers, "TOKEN_REVOKED"),
    ]:
        path = {"GET": COLLECTION, "STATUS": f"{STATUS}?location_ids=1"}.get(method, url)
        response = client.open(path, method="GET" if method == "STATUS" else method,
                               headers=credentials)
        assert response.status_code == 401
        assert response.json["error"]["code"] == code


@pytest.mark.parametrize("role", [UserRole.ANGLER, UserRole.AUTHOR, UserRole.ADMIN])
def test_personal_collection(client, url, location, role, make_user, author_user, auth_headers):
    user = author_user if role == UserRole.AUTHOR else make_user(role)
    other = make_user()
    headers = auth_headers(user)
    spoof = {"user_id": other.id, "location_id": location.id + 1}
    key = (user.id, location.id)
    empty = {"data": [], "meta": {"page": 1, "per_page": 20, "total": 0, "pages": 0}}
    assert client.put(url, headers=auth_headers(other)).status_code == 204
    assert client.get(COLLECTION, headers=headers, query_string=spoof).json == empty

    response = client.put(url, headers=headers, json=spoof)
    assert (response.status_code, response.data) == (204, b"")
    original = db.session.get(Favorite, key).created_at
    assert client.put(url, headers=headers).status_code == 204
    page = client.get(COLLECTION, headers=headers)
    assert page.status_code == 200
    assert page.json["meta"]["total"] == 1
    assert page.json["data"] == [{
        "created_at": to_iso(original),
        "location": client.get(f"/api/locations/{location.id}").json["data"],
    }]

    for _ in range(2):
        response = client.delete(url, headers=headers, json=spoof)
        assert (response.status_code, response.data) == (204, b"")
    assert client.get(COLLECTION, headers=headers).json == empty
    assert db.session.get(Favorite, (other.id, location.id)) is not None


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_missing_location(client, headers, method):
    response = client.open("/api/locations/999/favorite", method=method, headers=headers)
    assert response.status_code == 404
    assert response.json["error"]["code"] == "NOT_FOUND"


@pytest.mark.parametrize("query", ["page=0", "page=x", "per_page=-1", "per_page=101"])
def test_invalid_page(client, headers, query):
    response = client.get(f"{COLLECTION}?{query}", headers=headers)
    assert response.status_code == 400
    assert response.json["error"]["code"] == "VALIDATION_ERROR"


def test_favorite_order_and_queries(client, headers, make_location, make_user, angler_user,
                                    admin_user, fish_species):
    first, second, third = [make_location(make_user(UserRole.AUTHOR)) for _ in range(3)]
    now = utc_now()
    ids = [first.id, third.id, second.id]
    db.session.add_all([
        Favorite(user=angler_user, location=first, created_at=now),
        Favorite(user=angler_user, location=second, created_at=now - timedelta(days=1)),
        Favorite(user=angler_user, location=third, created_at=now - timedelta(days=1)),
        Rating(user=angler_user, location=first, score=4),
        Rating(user=admin_user, location=first, score=5),
    ])
    db.session.commit()

    def page(size, number=1):
        db.session.remove()
        queries = []

        def record(conn, cursor, statement, parameters, context, executemany):
            queries.append(statement)

        with listen(db.engine, "before_cursor_execute", record):
            response = client.get(f"{COLLECTION}?page={number}&per_page={size}", headers=headers)
        assert response.status_code == 200
        return response.json, len(queries)

    single, count = page(1)
    full, full_count = page(100)
    assert count == full_count
    assert single["data"] == full["data"][:1]
    locations = [item["location"] for item in full["data"]]
    assert [item["id"] for item in locations] == ids
    assert [(item["average_rating"], item["rating_count"]) for item in locations] == [
        (4.5, 2), (None, 0), (None, 0)
    ]
    for item in locations:
        assert set(item["author"]) == {"id", "first_name", "last_name", "role", "profile_image_url"}
        assert item["fish_species"]
    assert page(2, 2)[0] == {
        "data": full["data"][2:], "meta": {"page": 2, "per_page": 2, "total": 3, "pages": 2}
    }
    assert page(2, 3)[0] == {
        "data": [], "meta": {"page": 3, "per_page": 2, "total": 3, "pages": 2}
    }


def test_delete_preserves_related_data(client, url, headers, location, angler_user, fish_species,
                                       author_user, make_location):
    other = make_location(author_user)
    db.session.add_all([
        Favorite(user=angler_user, location=other),
        Rating(user=angler_user, location=location, score=3),
        Comment(user=angler_user, location=location, title="Lake", content="Nice"),
        CatchRecord(user=angler_user, location=location, fish_species=fish_species,
                    weight_kg=Decimal("1.0"), caught_at=utc_now()),
    ])
    db.session.commit()
    detail = f"/api/locations/{location.id}"
    before = client.get(detail).json["data"]
    assert client.put(url, headers=headers).status_code == 204
    assert client.delete(url, headers=headers).status_code == 204
    assert client.get(detail).json["data"] == before
    assert client.get(COLLECTION, headers=headers).json["data"][0]["location"]["id"] == other.id
    assert db.session.scalar(select(CatchRecord)).location_id == location.id
    assert db.session.scalar(select(Comment)).user == angler_user


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_rollback_and_retry(client, headers, url, method):
    if method == "DELETE":
        assert client.put(url, headers=headers).status_code == 204

    def fail(session):
        raise RuntimeError("Simulated commit failure")

    with listen(db.session(), "before_commit", fail):
        assert client.open(url, method=method, headers=headers).status_code == 500
    assert bool(db.session.scalar(select(Favorite))) == (method == "DELETE")
    assert client.open(url, method=method, headers=headers).status_code == 204
    assert bool(db.session.scalar(select(Favorite))) == (method == "PUT")


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_concurrent_writes(app, client, headers, url, method):
    if method == "DELETE":
        assert client.put(url, headers=headers).status_code == 204
    barrier = Barrier(2, timeout=10)
    writers = set()

    def synchronize(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith(("INSERT INTO favorite_locations", "DELETE FROM favorite_locations")):
            writers.add(conn)
            barrier.wait()

    def write():
        with app.test_client() as worker:
            return worker.open(url, method=method, headers=headers).status_code

    with listen(db.engine, "before_cursor_execute", synchronize):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(write) for _ in range(2)]
            assert [job.result() for job in results] == [204, 204]
    assert len(writers) == 2
    assert len(db.session.scalars(select(Favorite)).all()) == (1 if method == "PUT" else 0)


def test_location_deleted_between_lookup_and_insert(client, headers, url, location):
    location_id = location.id

    def remove_location(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("INSERT INTO favorite_locations"):
            with db.engine.begin() as other:
                other.execute(delete(FishingLocation).where(FishingLocation.id == location_id))

    with listen(db.engine, "before_cursor_execute", remove_location):
        response = client.put(url, headers=headers)
    assert response.status_code == 409
    assert response.json["error"]["code"] == "CONFLICT"
    assert db.session.scalar(select(Favorite)) is None


@pytest.mark.parametrize("query", [
    "", "location_ids", "location_ids=", "location_ids=1&location_ids=2",
    *[f"location_ids={value}" for value in (
        ",1", "1,", "1,,2", "0", "-1", "1.2", "a", "1, 2", "1e3", "１２",
        "2147483648", "9" * 5000, ",".join(["1"] * 101), ",".join(map(str, range(1, 102))),
    )],
])
def test_invalid_status_batch(client, headers, query):
    response = client.get(f"{STATUS}?{query}", headers=headers)
    assert response.status_code == 400
    assert response.json["error"]["code"] == "VALIDATION_ERROR"
    assert "location_ids" in response.json["error"]["details"]


@pytest.mark.parametrize("role", list(UserRole))
def test_personal_status(client, location, url, make_user, auth_headers, role):
    other = make_user()
    mine = auth_headers(make_user(role))
    key = str(location.id)
    path = f"{STATUS}?location_ids={key},0{key},{key}&user_id={other.id}"
    assert client.put(url, headers=auth_headers(other)).status_code == 204
    assert client.get(path, headers=mine).json["data"][key] is False
    assert client.put(url, headers=mine).status_code == 204
    result = client.get(path, headers=mine)
    assert result.status_code == 200
    assert result.json == {"data": {key: True}}
    assert result.json["data"][key] is True
    assert client.delete(url, headers=mine).status_code == 204
    assert client.get(path, headers=mine).json["data"][key] is False
    assert client.get(path, headers=auth_headers(other)).json["data"][key] is True


def test_status_beyond_first_page_and_batch_cost(client, headers, make_location, author_user,
                                                 angler_user):
    locations = [make_location(author_user) for _ in range(21)]
    db.session.add_all(Favorite(location=item, user=angler_user) for item in locations)
    db.session.commit()
    ids = [str(item.id) for item in locations]
    first = client.get(COLLECTION, headers=headers).json
    visible = {str(item["location"]["id"]) for item in first["data"]}
    hidden, = set(ids) - visible

    def batch(keys):
        db.session.remove()
        queries = []

        def record(conn, cursor, statement, parameters, context, executemany):
            queries.append(statement)

        with listen(db.engine, "before_cursor_execute", record):
            response = client.get(STATUS, query_string={"location_ids": ",".join(keys)},
                                  headers=headers)
        assert response.status_code == 200
        assert sum("favorite_locations" in sql for sql in queries) == 1
        assert response.json == {"data": {key: key in ids for key in keys}}
        return len(queries)

    assert batch([hidden]) == batch(ids + list(map(str, range(100, 178))) + ["2147483647"])
