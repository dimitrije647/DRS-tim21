"""Location ratings through the HTTP API on isolated PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from decimal import Decimal
from threading import Barrier

import pytest
from sqlalchemy import event, select

from app.extensions import db
from app.models.catch import CatchRecord
from app.models.enums import UserRole
from app.models.interactions import Comment, Favorite, Rating
from app.models.location import FishingLocation
from app.models.user import User
from app.utils.time import utc_now
from tests.conftest import requires_postgres

pytestmark = requires_postgres


@pytest.fixture
def url(location):
    return f"/api/locations/{location.id}/ratings"


@pytest.fixture
def headers(angler_user, auth_headers):
    return auth_headers(angler_user)


def put_score(client, url, headers, score):
    response = client.put(f"{url}/me", headers=headers, json={"score": score})
    assert response.status_code == 200
    return response.get_json()["data"]


def test_empty_ratings(client, url):
    response = client.get(url)
    assert response.status_code == 200
    assert response.get_json() == {
        "data": [], "meta": {"page": 1, "per_page": 20, "total": 0, "pages": 0},
    }


def test_public_page_order_and_privacy(client, url, location, make_user, author_user, make_location):
    other = make_location(author_user)
    users = [make_user() for _ in range(3)]
    now = utc_now()
    rows = [
        Rating(location=location, user=users[0], score=2, created_at=now),
        Rating(location=location, user=users[1], score=4, created_at=now),
        Rating(location=location, user=users[2], score=3, created_at=now - timedelta(days=1)),
        Rating(location=other, user=users[0], score=1, created_at=now),
    ]
    db.session.add_all(rows)
    db.session.commit()
    first = client.get(url, query_string={"per_page": 2}).get_json()
    second = client.get(url, query_string={"page": 2, "per_page": 2}).get_json()
    assert first["meta"] == {"page": 1, "per_page": 2, "total": 3, "pages": 2}
    assert [r["id"] for r in first["data"] + second["data"]] == [rows[i].id for i in (1, 0, 2)]
    item = first["data"][0]
    assert set(item) == {"id", "user_id", "location_id", "score", "created_at", "updated_at", "user"}
    assert item["user_id"] == users[1].id
    assert item["user"] == {
        "id": users[1].id, "first_name": users[1].first_name, "last_name": users[1].last_name,
        "role": users[1].role.value, "profile_image_url": None,
    }


@pytest.mark.parametrize("query", ["page=0", "per_page=101", "page=bad"])
def test_bad_pagination(client, url, query):
    response = client.get(f"{url}?{query}")
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize("method", ["GET", "PUT", "DELETE"])
def test_missing_location(client, headers, method):
    path = "/api/locations/999999/ratings"
    if method != "GET":
        path += "/me"
    response = client.open(path, method=method, headers=headers, json={"score": 3})
    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "NOT_FOUND"


def test_my_rating_missing_location(client, headers):
    response = client.get("/api/locations/999999/ratings/me", headers=headers)
    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "NOT_FOUND"


def test_my_rating_lifecycle(client, url, headers):
    def read():
        response = client.get(f"{url}/me", headers=headers)
        assert response.status_code == 200
        return response.get_json()

    assert read() == {"data": None}
    assert db.session.scalar(select(Rating)) is None
    for score in (2, 5):
        saved = put_score(client, url, headers, score)
        assert read() == {"data": saved}
    assert client.delete(f"{url}/me", headers=headers).status_code == 204
    assert read() == {"data": None}


def test_my_rating_is_scoped_and_read_only(client, url, headers, admin_user, author_user,
                                          auth_headers, make_location):
    other = make_location(author_user)
    put_score(client, f"/api/locations/{other.id}/ratings", headers, 1)
    admin = auth_headers(admin_user)
    theirs = put_score(client, url, admin, 4)
    path = f"{url}/me?user_id={admin_user.id}"
    assert client.get(path, headers=headers).get_json() == {"data": None}
    mine = put_score(client, url, headers, 3)
    snapshot = select(Rating.__table__).order_by(Rating.id)
    before = db.session.execute(snapshot).all()
    assert client.get(path, headers=headers).get_json() == {"data": mine}
    assert client.get(path, headers=admin).get_json() == {"data": theirs}
    assert client.get(path, headers=auth_headers(author_user)).get_json() == {"data": None}
    assert db.session.execute(snapshot).all() == before


@pytest.mark.parametrize("method", ["GET", "PUT", "DELETE"])
@pytest.mark.parametrize("credentials", [{}, {"Authorization": "Bearer invalid"}])
def test_authentication_required(client, url, method, credentials):
    response = client.open(f"{url}/me", method=method, headers=credentials, json={"score": 3})
    assert response.status_code == 401
    assert response.get_json()["error"]["code"] in {"AUTHORIZATION_REQUIRED", "INVALID_TOKEN"}
    assert db.session.scalar(select(Rating)) is None


@pytest.mark.parametrize("role", list(UserRole))
def test_any_role_can_rate_another_location(client, url, role, make_user, auth_headers):
    user = make_user(role)
    item = put_score(client, url, auth_headers(user), 5)
    assert item["user_id"] == user.id
    assert item["user"]["role"] == role.value
    assert item["score"] == 5
    assert client.get(url).get_json()["data"] == [item]


@pytest.mark.parametrize("role", list(UserRole))
def test_owner_cannot_rate(client, make_user, make_location, auth_headers, role):
    owner = make_user(role)
    target = make_location(owner)
    response = client.put(
        f"/api/locations/{target.id}/ratings/me", headers=auth_headers(owner), json={"score": 5}
    )
    assert response.status_code == 403
    assert response.get_json()["error"]["code"] == "FORBIDDEN"
    assert db.session.scalar(select(Rating)) is None


def test_upsert_preserves_identity_and_ignores_spoofing(client, url, location, headers, angler_user):
    spoof = {
        "id": 888, "location_id": 999, "user_id": location.author_id, "user": {"id": 888},
        "created_at": "2000-01-01", "updated_at": "2000-01-01",
    }
    created = client.put(f"{url}/me", headers=headers, json={**spoof, "score": 1}).get_json()["data"]
    assert created["id"] != 888
    assert created["location_id"] == location.id
    assert created["user_id"] == created["user"]["id"] == angler_user.id
    assert created["score"] == 1
    assert created["created_at"] != spoof["created_at"]
    updated = client.put(f"{url}/me", headers=headers, json={**spoof, "score": 5}).get_json()["data"]
    assert updated == {**created, "score": 5, "updated_at": updated["updated_at"]}
    assert datetime.fromisoformat(updated["updated_at"]) > datetime.fromisoformat(created["updated_at"])
    assert put_score(client, url, headers, 5) == updated
    assert db.session.scalars(select(Rating.score)).all() == [5]


@pytest.mark.parametrize("score", [None, True, False, 0, 6, -1, 1.5, 3.0, "4", "bad", "", [], {}])
def test_invalid_score_preserves_existing_rating(client, url, headers, score):
    before = put_score(client, url, headers, 4)
    response = client.put(f"{url}/me", headers=headers, json={"score": score})
    assert response.status_code == 400
    error = response.get_json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert "score" in error["details"]
    assert client.get(url).get_json()["data"] == [before]


@pytest.mark.parametrize("body", ["{}", "null", "[]", "{invalid", ""])
def test_invalid_body(client, url, headers, body):
    response = client.put(f"{url}/me", headers=headers, data=body, content_type="application/json")
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "VALIDATION_ERROR"
    assert db.session.scalar(select(Rating)) is None


def test_concurrent_first_puts(app, url, headers):
    # Synchronize separate request sessions immediately before PostgreSQL receives the writes.
    barrier = Barrier(2, timeout=10)
    writers = set()

    def synchronize(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("INSERT INTO location_ratings"):
            writers.add(conn)
            barrier.wait()

    def rate(score):
        with app.test_client() as client:
            return put_score(client, url, headers, score)

    engine = db.engine
    event.listen(engine, "before_cursor_execute", synchronize)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = pool.map(rate, [1, 5])
    finally:
        event.remove(engine, "before_cursor_execute", synchronize)
    assert len(writers) == 2
    assert first["score"] == 1 and second["score"] == 5
    assert first["id"] == second["id"]
    assert first["created_at"] == second["created_at"]
    assert db.session.scalars(select(Rating.id)).all() == [first["id"]]


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_failed_commit_rolls_back_and_session_can_be_reused(client, url, headers, method):
    before = put_score(client, url, headers, 3)

    def fail_commit(session):
        raise RuntimeError("Simulated commit failure")

    session = db.session()
    event.listen(session, "before_commit", fail_commit)
    try:
        response = client.open(f"{url}/me", method=method, headers=headers, json={"score": 1})
    finally:
        event.remove(session, "before_commit", fail_commit)
    assert response.status_code == 500
    assert response.get_json()["error"]["code"] == "INTERNAL_SERVER_ERROR"
    assert client.get(url).get_json()["data"] == [before]
    assert put_score(client, url, headers, 4)["score"] == 4


def test_delete_only_my_rating(client, url, location, headers, angler_user, admin_user,
                               auth_headers, fish_species, make_location, author_user):
    other = make_location(author_user)
    mine = put_score(client, url, headers, 4)
    admin = auth_headers(admin_user)
    response = client.delete(f"{url}/me", headers=admin, json={"user_id": angler_user.id})
    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "NOT_FOUND"
    assert client.get(url).get_json()["data"] == [mine]
    theirs = put_score(client, url, admin, 1)
    other_url = f"/api/locations/{other.id}/ratings"
    unrelated = put_score(client, other_url, headers, 2)
    db.session.add_all([
        Comment(user=angler_user, location=location, title="Test", content="Fishing"),
        Favorite(user=angler_user, location=location),
        CatchRecord(user=angler_user, location=location, fish_species=fish_species,
                    weight_kg=Decimal("1.0"), caught_at=utc_now()),
    ])
    db.session.commit()
    response = client.delete(f"{url}/me", headers=headers, json={"user_id": admin_user.id})
    assert response.status_code == 204 and response.data == b""
    assert client.delete(f"{url}/me", headers=headers).status_code == 404
    db.session.remove()
    assert client.get(url).get_json()["data"] == [theirs]
    assert client.get(other_url).get_json()["data"] == [unrelated]
    assert db.session.get(User, mine["user_id"])
    assert db.session.get(FishingLocation, mine["location_id"])
    for model in (Comment, Favorite, CatchRecord):
        assert db.session.scalar(select(model.location_id)) == mine["location_id"]


def test_aggregates_through_mutations(client, url, location, headers, author_user,
                                     make_user, auth_headers, make_location):
    path = f"/api/locations/{location.id}"
    other = make_location(author_user, name="Other")

    def check(average, count):
        detail = client.get(path).get_json()["data"]
        listed = {item["id"]: item for item in client.get("/api/locations").get_json()["data"]}
        assert listed[location.id] == detail
        assert (detail["average_rating"], detail["rating_count"]) == (average, count)
        assert listed[other.id]["average_rating"] is None
        assert listed[other.id]["rating_count"] == 0

    check(None, 0)
    put_score(client, url, headers, 1)
    check(1, 1)
    others = [auth_headers(make_user()) for _ in range(2)]
    for credentials in others:
        put_score(client, url, credentials, 5)
    check(3.67, 3)
    patch = client.patch(path, headers=auth_headers(author_user), json={"name": "Updated"})
    assert patch.get_json()["data"]["average_rating"] == 3.67
    put_score(client, url, headers, 2)
    check(4, 3)
    assert client.delete(f"{url}/me", headers=headers).status_code == 204
    check(5, 2)
    for credentials in others:
        assert client.delete(f"{url}/me", headers=credentials).status_code == 204
    check(None, 0)


def test_constant_queries_for_locations_and_ratings(client, location, make_location,
                                                    make_user, author_user):
    url = f"/api/locations/{location.id}/ratings"
    locations = [location] + [make_location(author_user) for _ in range(4)]
    make_location(author_user, name="Excluded")
    users = [make_user() for _ in locations]
    db.session.add_all([
        Rating(user=user, location=target, score=4)
        for target in locations for user in users
    ])
    db.session.commit()
    engine = db.engine

    def fetch(path, size):
        db.session.remove()
        queries = []

        def count(conn, cursor, statement, parameters, context, executemany):
            queries.append(statement)

        event.listen(engine, "before_cursor_execute", count)
        try:
            response = client.get(path, query_string={"per_page": size, "q": "Test", "sort": "name"})
        finally:
            event.remove(engine, "before_cursor_execute", count)
        assert response.status_code == 200
        body = response.get_json()
        assert body["meta"]["total"] == 5
        assert len(body["data"]) == size
        return len(queries)

    for path in ("/api/locations", url):
        assert fetch(path, 1) == fetch(path, 5)
