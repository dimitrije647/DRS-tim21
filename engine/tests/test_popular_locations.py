"""PostgreSQL integration tests for public location rankings."""

from datetime import timedelta

import pytest
from sqlalchemy import event

from app.models.catch import CatchRecord
from app.models.interactions import Comment, Favorite, Rating
from app.models.location import FishSpecies
from app.schemas.location import serialize_location
from app.services import favorite_service, location_service, rating_service
from app.utils.time import utc_now

URL = "/api/locations/popular"


def _ids(client, suffix=""):
    response = client.get(URL + suffix)
    assert response.status_code == 200
    return [item["id"] for item in response.get_json()["data"]]


def _measured_get(database, client, suffix=""):
    database.session.remove()
    statements = []

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(database.engine, "before_cursor_execute", record)
    try:
        response = client.get(URL + suffix)
    finally:
        event.remove(database.engine, "before_cursor_execute", record)
    return response, len(statements)


def test_empty(database, client):
    response, queries = _measured_get(database, client)
    assert queries == 1
    assert response.status_code == 200
    assert response.get_json() == {"data": []}


@pytest.mark.parametrize("raw", [
    "", "0", "-1", "51", "1.5", "abc", "1&limit=1", "1&limit=2", "%20", "9" * 5000,
    "１", "%2B1",
])
def test_invalid_limit(database, client, raw):
    response, queries = _measured_get(database, client, "?limit=" + raw)
    assert queries == 0
    assert response.status_code == 400
    error = response.get_json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert "limit" in error["details"]


def test_limits_and_query_count(database, client, make_location, author_user, angler_user):
    now = utc_now()
    ids = [make_location(author_user, created_at=now).id for _ in range(51)]
    favorite_service.set_favorite(ids[0], angler_user.id, enabled=True)
    expected = [ids[0], *reversed(ids[1:])]
    assert _ids(client, "?page=2&sort=name&q=missing") == expected[:10]
    assert _ids(client, "?limit=0005") == expected[:5]
    assert _ids(client, "?limit=" + "0" * 5000 + "50") == expected[:50]
    for limit in (1, 50):
        response, queries = _measured_get(database, client, f"?limit={limit}")
        assert queries == 2
        assert response.status_code == 200
        assert [item["id"] for item in response.get_json()["data"]] == expected[:limit]


def test_public_contract(client, make_location, author_user, fish_species, angler_user, auth_headers):
    saved = make_location(author_user, fish_species=[fish_species, FishSpecies(name="Carp")])
    other = make_location(author_user)
    favorite_service.set_favorite(saved.id, angler_user.id, enabled=True)
    expected = {"data": [serialize_location(saved), serialize_location(other)]}
    for headers in ({}, auth_headers(angler_user)):
        response = client.get(URL + "?limit=50", headers=headers)
        assert response.status_code == 200
        assert response.get_json() == expected
    item = expected["data"][0]
    assert item["average_rating"] is None and item["rating_count"] == 0
    assert set(item["author"]) == {"id", "first_name", "last_name", "role", "profile_image_url"}
    assert len(item["fish_species"]) == 2
    assert not {"popularity_score", "favorite_count", "rank"}.intersection(item)
    assert client.get(f"/api/locations/{saved.id}").get_json() == {"data": item}
    page = client.get("/api/locations?sort=name&per_page=1&tag=test").get_json()
    assert page["meta"]["total"] == 2 and page["data"] == [item]


def test_exact_support_and_independent_counts(database, client, make_location, author_user, make_user):
    users = [make_user().id for _ in range(4)]

    def add(scores, favorites=0):
        location_id = make_location(author_user).id
        database.session.add_all([
            Rating(location_id=location_id, user_id=user, score=score)
            for user, score in zip(users, scores)
        ])
        database.session.add_all([
            Favorite(location_id=location_id, user_id=user) for user in users[:favorites]
        ])
        database.session.commit()
        return location_id

    combined = add([5, 4, 4], 2)  # 6 points. Using 4.33 for ranking would give 5.99.
    rival = add([5, 5, 5])
    many = add([4, 4, 4])
    single = add([5])
    saved = add([], 2)
    neutral = add([3])
    negative = add([1, 2])
    fresh = add([])
    expected = [combined, rival, many, saved, single, neutral, fresh, negative]
    assert _ids(client) == _ids(client) == expected
    first = client.get(URL).get_json()["data"][0]
    assert (first["average_rating"], first["rating_count"]) == (4.33, 3)
    rows = database.session.execute(location_service._popular_location_query()).all()
    assert [row.popularity_score for row in rows] == [6, 6, 3, 2, 2, 0, 0, -3]


def test_zero_interactions_and_unrelated_activity(
    database, client, make_location, author_user, angler_user, fish_species,
):
    now = utc_now()
    first = make_location(author_user, created_at=now).id
    second = make_location(author_user, created_at=now).id
    older = make_location(author_user, created_at=now - timedelta(days=1)).id
    assert _ids(client) == [second, first, older]
    database.session.add_all([
        Comment(location_id=older, user_id=angler_user.id, title="Trip", content="Great"),
        CatchRecord(location_id=older, user_id=angler_user.id, caught_at=now,
                    fish_species_id=fish_species.id, weight_kg=2),
    ])
    database.session.commit()
    assert _ids(client) == [second, first, older]


def test_mutations(database, client, make_location, author_user, angler_user):
    older = make_location(author_user).id
    newer = make_location(author_user)
    latest = newer.id
    user = angler_user.id
    assert _ids(client) == [latest, older]
    rating_service.save_rating(older, user, {"score": 5})
    assert _ids(client) == [older, latest]
    rating_service.save_rating(older, user, {"score": 1})
    assert _ids(client) == [latest, older]
    assert client.get(URL).get_json()["data"][1]["rating_count"] == 1
    rating_service.delete_rating(older, user)
    assert client.get(URL).get_json()["data"][1]["rating_count"] == 0
    for enabled in (True, True, False, False, True):
        favorite_service.set_favorite(older, user, enabled=enabled)
        assert _ids(client) == ([older, latest] if enabled else [latest, older])
    rating_service.save_rating(older, user, {"score": 4})
    database.session.delete(angler_user)
    database.session.commit()
    assert _ids(client) == [latest, older]
    location_service.delete_location(newer)
    assert _ids(client) == [older]
