"""Comment API integration tests on isolated PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal
from queue import Queue
from threading import Event
from time import monotonic, sleep
from unittest.mock import patch

import pytest
from sqlalchemy import event, select, text

from app.extensions import db
from app.models.catch import CatchRecord
from app.models.interactions import Comment, Favorite, Rating
from app.models.location import FishingLocation
from app.models.user import User
from app.utils.time import utc_now
from tests.conftest import requires_postgres

pytestmark = requires_postgres
BODY = {"title": "Dawn", "content": "Carp", "image_url": "https://example.org/catch.jpg"}
SPOOF = {"id": 999, "user_id": 999, "location_id": 999, "created_at": "x", "updated_at": "x"}


@contextmanager
def event_guard(target, name, callback):
    event.listen(target, name, callback)
    try:
        yield
    finally:
        event.remove(target, name, callback)


@pytest.fixture
def url(location):
    return f"/api/locations/{location.id}/comments"


@pytest.fixture
def headers(angler_user, auth_headers):
    return auth_headers(angler_user)


@pytest.fixture
def saved(client, url, headers):
    response = client.post(url, headers=headers, json=BODY)
    assert response.status_code == 201
    return response.json["data"]


@pytest.fixture
def path(saved):
    return f"/api/comments/{saved['id']}"


def test_response_schema(client, url, headers, location, angler_user):
    def check(item):
        assert set(item) == {
            "id", "location_id", "user_id", "user", "title", "content",
            "image_url", "created_at", "updated_at",
        }
        assert item["location_id"] == location.id
        assert item["user_id"] == item["user"]["id"] == angler_user.id
        assert set(item["user"]) == {"id", "first_name", "last_name", "role", "profile_image_url"}

    created = client.post(url, headers=headers, json=BODY).json["data"]
    check(created)
    path = f"/api/comments/{created['id']}"
    updated = client.patch(path, headers=headers, json={"content": "Evening"}).json["data"]
    check(updated)
    check(client.get(url).json["data"][0])


def test_empty(client, url):
    response = client.get(url)
    assert response.status_code == 200
    assert response.json == {"data": [], "meta": {"page": 1, "per_page": 20, "total": 0, "pages": 0}}


@pytest.mark.parametrize("query", ["page=0", "page=x", "per_page=-1", "per_page=101"])
def test_pagination_errors(client, url, query):
    response = client.get(f"{url}?{query}")
    assert response.status_code == 400
    assert query.split("=")[0] in response.json["error"]["details"]


def test_pages_and_query_count(client, url, location, make_user, make_location, author_user):
    other = make_location(author_user)
    users = [make_user() for _ in range(4)]
    now = utc_now()
    for i, user in enumerate(users):
        db.session.add(Comment(user=user, location=other if i == 3 else location,
                               title=str(i), content="Fish", created_at=now - timedelta(days=i == 2)))
    db.session.commit()

    def fetch(size):
        db.session.remove()
        queries = []

        def record(*args):
            queries.append(args[2])

        with event_guard(db.engine, "before_cursor_execute", record):
            response = client.get(f"{url}?per_page={size}")
        assert response.status_code == 200
        assert response.json["meta"]["total"] == 3
        return response.json["data"], len(queries)

    first, count = fetch(1)
    items, full_count = fetch(3)
    assert count == full_count
    assert first == items[:1]
    assert [item["title"] for item in items] == ["1", "0", "2"]
    assert client.get(f"{url}?page=2&per_page=2").json["data"] == items[2:]
    assert set(items[0]["user"]) == {"id", "first_name", "last_name", "role", "profile_image_url"}
    assert items[0]["user"]["id"] == items[0]["user_id"]


@pytest.mark.parametrize("role", ["angler_user", "author_user", "admin_user"])
def test_create_twice_including_location_owner(client, url, location, role, request, auth_headers):
    user = request.getfixturevalue(role)
    headers = auth_headers(user)
    items = []
    for extra in ({}, {"image_url": None}):
        body = {**SPOOF, "title": "  Dawn  ", "content": "  Рыба\n  🐟 ", **extra}
        response = client.post(url, headers=headers, json=body)
        assert response.status_code == 201
        item = response.json["data"]
        assert item["user_id"] == item["user"]["id"] == user.id
        assert item["location_id"] == location.id
        assert item["title"] == "Dawn" and item["content"] == "Рыба\n  🐟"
        assert item["image_url"] is None
        assert all(item[key] != value for key, value in SPOOF.items())
        items.append(item)
    assert items[0]["id"] != items[1]["id"]
    assert client.get(url).json["data"] == items[::-1]


@pytest.mark.parametrize("method", ["POST", "PATCH", "DELETE"])
@pytest.mark.parametrize("credentials", [{}, {"Authorization": "Bearer invalid"}])
def test_auth(client, url, path, saved, method, credentials):
    target = url if method == "POST" else path
    assert client.open(target, method=method, headers=credentials, json=BODY).status_code == 401
    assert client.get(url).json["data"] == [saved]


@pytest.mark.parametrize("method", ["GET", "POST", "PATCH", "DELETE"])
def test_missing(client, headers, method):
    target = "/api/locations/999/comments" if method in ("GET", "POST") else "/api/comments/999"
    assert client.open(target, method=method, headers=headers, json=BODY).status_code == 404


def test_required(client, url, headers):
    response = client.post(url, headers=headers, json={})
    assert response.status_code == 400
    assert set(response.json["error"]["details"]) == {"title", "content"}


@pytest.mark.parametrize("method", ["POST", "PATCH"])
def test_invalid_input(client, url, headers, path, saved, method):
    target = url if method == "POST" else path
    for body in ("null", "[]", '"text"', "{"):
        response = client.open(target, method=method, headers=headers, data=body,
                               content_type="application/json")
        assert response.status_code == 400
    for field in BODY:
        invalid = [False, 42, [], {}, "bad\x00", "\ud800"]
        if field != "image_url":
            invalid.extend([None, "", " \n "])
        if field == "content":
            invalid.append("a" * 2001)
        if field == "image_url":
            invalid.extend(["https://example.org/".ljust(501, "x"), "https://user@host/photo"])
        for value in invalid:
            body = {**BODY, "title": "Changed", field: value}
            response = client.open(target, method=method, headers=headers, json=body)
            assert response.status_code == 400, (field, value)
            assert field in response.json["error"]["details"]
    assert client.get(url).json["data"] == [saved]


def test_invalid_image_does_not_publish(client, url, headers):
    with patch("app.services.comment_service.publish_comment") as publish:
        response = client.post(url, headers=headers, json=BODY | {"image_url": "data:image/png,abc"})
    assert response.status_code == 400
    assert response.json["error"]["code"] == "VALIDATION_ERROR"
    assert set(response.json["error"]["details"]) == {"image_url"}
    publish.assert_not_called()
    assert client.get(url).json["data"] == []


def test_legacy_image_replacement(client, url, path, saved, headers):
    db.session.get(Comment, saved["id"]).image_url = "/legacy.jpg"
    db.session.commit()
    response = client.patch(path, headers=headers, json={"content": "Updated"})
    assert response.status_code == 200
    assert response.json["data"]["image_url"] == "/legacy.jpg"
    image = "https://example.org/a%20b?x=1#view"
    for value, expected in [(image, image), ("  ", None)]:
        assert client.patch(path, headers=headers, json={"image_url": value}).status_code == 200
        assert client.get(url).json["data"][0]["image_url"] == expected


def test_limits(client, url, headers):
    body = {"title": "a" * 2001, "content": "b" * 2000, "image_url": "https://example.org/".ljust(500, "x")}
    response = client.post(url, headers=headers, json={k: f" {v} " for k, v in body.items()})
    assert response.status_code == 201
    assert body.items() <= response.json["data"].items()


def test_patch(client, url, headers, path, saved):
    response = client.patch(path, headers=headers, json={**SPOOF, "content": " New "})
    assert response.status_code == 200
    item = response.json["data"]
    assert item["updated_at"] > saved["updated_at"]
    assert item == {**saved, "content": "New", "updated_at": item["updated_at"]}
    assert client.patch(path, headers=headers, json=SPOOF).json["data"] == item
    cleared = client.patch(path, headers=headers, json={"image_url": None, "title": "Dusk"})
    assert cleared.json["data"]["image_url"] is None
    assert cleared.json["data"]["title"] == "Dusk"
    assert client.get(url).json["data"] == [cleared.json["data"]]


def test_only_author(client, url, path, saved, make_user, author_user, admin_user, auth_headers):
    for user in (make_user(), author_user, admin_user):
        headers = auth_headers(user)
        assert client.patch(path, headers=headers, json={"title": "No"}).status_code == 403
        assert client.delete(path, headers=headers).status_code == 403
    assert client.get(url).json["data"] == [saved]


def test_delete(client, url, path, saved, headers, location, angler_user, fish_species):
    other = client.post(url, headers=headers, json=BODY).json["data"]
    db.session.add_all([
        Favorite(user=angler_user, location=location),
        Rating(user=angler_user, location=location, score=5),
        CatchRecord(user=angler_user, location=location, fish_species=fish_species,
                    weight_kg=Decimal("1.0"), caught_at=utc_now()),
    ])
    db.session.commit()
    response = client.delete(path, headers=headers)
    assert response.status_code == 204 and response.data == b""
    assert client.delete(path, headers=headers).status_code == 404
    db.session.remove()
    assert client.get(url).json["data"] == [other]
    assert db.session.get(User, saved["user_id"])
    assert db.session.get(FishingLocation, saved["location_id"])
    for model in (Favorite, Rating, CatchRecord):
        assert db.session.scalar(select(model.location_id)) == saved["location_id"]


@pytest.mark.parametrize("method", ["POST", "PATCH", "DELETE"])
def test_rollback(client, url, path, saved, headers, method):
    def fail(session):
        session.flush()
        raise RuntimeError("Simulated commit failure")

    target = url if method == "POST" else path
    with event_guard(db.session(), "before_commit", fail):
        response = client.open(target, method=method, headers=headers, json={**BODY, "title": "Lost"})
    assert response.status_code == 500
    assert client.get(url).json["data"] == [saved]
    assert client.patch(path, headers=headers, json={"title": "Retry"}).status_code == 200


@pytest.mark.parametrize("method,owner,status", [
    ("PATCH", True, 400),
    ("PATCH", False, 403),
    ("DELETE", False, 403),
])
def test_rejected_write_releases_lock(client, path, saved, headers, admin_user, auth_headers,
                                      method, owner, status):
    credentials = headers if owner else auth_headers(admin_user)
    response = client.open(path, method=method, headers=credentials, json={"title": ""})
    assert response.status_code == status
    assert not db.session().in_transaction()
    with db.engine.begin() as other:
        query = select(Comment.title).where(Comment.id == saved["id"]).with_for_update(nowait=True)
        assert other.scalar(query) == saved["title"]
    assert client.patch(path, headers=headers, json={"title": "Retry"}).status_code == 200


@pytest.mark.parametrize("first,second,expected", [
    ("PATCH", "DELETE", (200, 204)),
    ("DELETE", "PATCH", (204, 404)),
    ("PATCH", "PATCH", (200, 200)),
    ("DELETE", "DELETE", (204, 404)),
])
def test_overlapping_writes(app, client, url, path, saved, headers, first, second, expected):
    unrelated = client.post(url, headers=headers, json=BODY).json["data"]
    locked = Event()
    release = Event()
    pids = Queue()

    def pause_after_lock(conn, cursor, statement, *args):
        if "FOR UPDATE" in statement and "location_comments" in statement:
            locked.set()
            assert release.wait(15), "Timed out waiting to release first writer"

    def write(method, leader):
        with app.app_context():
            conn = db.session.connection()
            conn.exec_driver_sql("SET LOCAL statement_timeout = '15s'")
            pids.put(conn.scalar(text("SELECT pg_backend_pid()")))
            if leader:
                event.listen(conn, "after_cursor_execute", pause_after_lock)
            else:
                # Keep a stale instance in the identity map during the second request.
                cached = db.session.get(Comment, saved["id"])
                assert cached.title == saved["title"]
            body = {"title": "Dusk"} if leader else {"content": "Evening"}
            return app.test_client().open(path, method=method, headers=headers, json={**SPOOF, **body})

    with ThreadPoolExecutor(max_workers=2) as pool, db.engine.begin() as monitor:
        monitor.exec_driver_sql("SET LOCAL statement_timeout = '5s'")
        try:
            a = pool.submit(write, first, True)
            assert locked.wait(5), "First request did not lock the comment"
            holder = pids.get(timeout=2)
            # The first request must leave the sibling comment available.
            sibling = select(Comment.id).where(Comment.id == unrelated["id"]).with_for_update(nowait=True)
            assert monitor.scalar(sibling) == unrelated["id"]
            b = pool.submit(write, second, False)
            waiter = pids.get(timeout=5)
            # Observe a real PostgreSQL lock wait before allowing the first commit.
            deadline = monotonic() + 5
            while holder not in monitor.scalar(text("SELECT pg_blocking_pids(:pid)"), {"pid": waiter}):
                assert not b.done() and monotonic() < deadline, "Second request did not block"
                sleep(0.01)
        finally:
            release.set()
        responses = a.result(timeout=20), b.result(timeout=20)

    assert tuple(r.status_code for r in responses) == expected
    items = client.get(url).json["data"]
    assert unrelated in items
    if first == "PATCH":
        initial = responses[0].json["data"]
        assert initial == {**saved, "title": "Dusk", "updated_at": initial["updated_at"]}
    if first == second == "PATCH":
        final = responses[1].json["data"]
        assert final == {**initial, "content": "Evening", "updated_at": final["updated_at"]}
        assert final in items
    else:
        assert items == [unrelated]
