"""Public author profiles and publication lists on isolated PostgreSQL."""

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import event

from app.extensions import db
from app.models.catch import CatchRecord
from app.models.enums import UserRole
from app.models.interactions import Rating
from app.utils.time import to_iso, utc_now
from tests.conftest import requires_postgres

pytestmark = requires_postgres
PUBLIC_KEYS = {"id", "first_name", "last_name", "role", "profile_image_url"}


def profile(client, author):
    response = client.get(f"/api/authors/{author.id}")
    assert response.status_code == 200
    assert set(response.json) == {"data"}
    return response.json["data"]


def record(angler, location, species, weight, caught_at=None):
    catch = CatchRecord(
        user=angler, location=location, fish_species=species, weight_kg=Decimal(str(weight)),
        caught_at=caught_at or utc_now(), notes="private diary", image_url="diary.jpg",
    )
    db.session.add(catch)
    db.session.flush()
    return catch


@pytest.mark.parametrize("role", [UserRole.AUTHOR, UserRole.ADMIN])
def test_public_empty_profile_and_locations(client, make_user, role):
    author = make_user(role)
    assert profile(client, author) == {
        "id": author.id, "first_name": author.first_name, "last_name": author.last_name,
        "role": role.value, "profile_image_url": None, "created_at": to_iso(author.created_at),
        "location_count": 0, "average_rating": None, "rating_count": 0, "largest_catch": None,
    }
    response = client.get(f"/api/authors/{author.id}/locations")
    assert response.status_code == 200
    assert response.json == {
        "data": [], "meta": {"page": 1, "per_page": 20, "total": 0, "pages": 0},
    }


@pytest.mark.parametrize("suffix", ["", "/locations"])
@pytest.mark.parametrize("invalid", ["0", "-1", "abc", "1.2", "2147483648", "9" * 5000],
                         ids=["zero", "negative", "text", "decimal", "overflow", "long"])
def test_invalid_author_id(client, database, invalid, suffix):
    response = client.get(f"/api/authors/{invalid}{suffix}")
    assert response.status_code == 404
    assert response.json["error"]["code"] == "NOT_FOUND"


@pytest.mark.parametrize("suffix", ["", "/locations"])
def test_ineligible_and_missing_are_indistinguishable(client, angler_user, make_location, suffix):
    make_location(angler_user)  # Even historical ownership does not grant eligibility.
    ineligible = client.get(f"/api/authors/{angler_user.id}{suffix}")
    missing = client.get(f"/api/authors/2147483647{suffix}")
    assert ineligible.status_code == missing.status_code == 404
    assert ineligible.json == missing.json


def test_admin_publication(client, admin_user, make_location):
    location = make_location(admin_user)
    data = profile(client, admin_user)
    assert data["location_count"] == 1
    assert data["average_rating"] is None and data["rating_count"] == 0
    assert data["largest_catch"] is None
    response = client.get(f"/api/authors/{admin_user.id}/locations")
    assert response.status_code == 200
    assert [item["id"] for item in response.json["data"]] == [location.id]


def test_individual_score_average_and_isolation(
    client, author_user, admin_user, make_location, make_user, fish_species,
):
    first, second, _ = [make_location(author_user) for _ in range(3)]
    other = make_location(admin_user)
    users = [make_user() for _ in range(3)]
    for user in users:
        db.session.add(Rating(location=first, user=user, score=5))
    db.session.add(Rating(location=second, user=users[0], score=1))
    db.session.add(Rating(location=other, user=users[1], score=1))
    for weight in [2, 4, 6]:
        record(users[0], first, fish_species, weight)
    db.session.commit()
    data = profile(client, author_user)
    assert data["location_count"] == 3
    assert data["rating_count"] == 4
    assert data["average_rating"] == 4.0  # (5+5+5+1)/4, not (5+1)/2.


def test_rating_changes_and_rounding(client, author_user, location, make_user):
    ratings = []
    for score in [4, 5, 5]:
        ratings.append(Rating(location_id=location.id, user_id=make_user().id, score=score))
    db.session.add_all(ratings)
    db.session.commit()
    assert profile(client, author_user)["average_rating"] == 4.67
    ratings[0].score = 3
    db.session.commit()
    assert profile(client, author_user)["average_rating"] == 4.33
    for rating in ratings:
        db.session.delete(rating)
    db.session.commit()
    data = profile(client, author_user)
    assert data["rating_count"] == 0 and data["average_rating"] is None


def test_public_catch_is_location_based(
    client, author_user, admin_user, angler_user, make_location, fish_species,
):
    first, second = make_location(author_user), make_location(author_user)
    other = make_location(admin_user)
    author_user.profile_image_url = "author.jpg"
    own = record(author_user, first, fish_species, 4)
    best = record(angler_user, second, fish_species, "8.125")
    record(author_user, other, fish_species, 25)
    record(angler_user, other, fish_species, 26)
    record(author_user, None, fish_species, 30)
    db.session.commit()
    data = profile(client, author_user)
    assert data["profile_image_url"] == "author.jpg"
    assert data["largest_catch"] == {
        "catch_id": best.id, "weight_kg": 8.125, "length_cm": None,
        "caught_at": to_iso(best.caught_at),
        "fish_species": {"id": fish_species.id, "name": fish_species.name,
                         "scientific_name": fish_species.scientific_name},
        "angler": {"id": angler_user.id, "first_name": angler_user.first_name,
                   "last_name": angler_user.last_name, "role": "ANGLER", "profile_image_url": None},
        "location": {"id": second.id, "name": second.name, "latitude": float(second.latitude),
                     "longitude": float(second.longitude)},
    }
    own.weight_kg = Decimal("10.5")
    db.session.commit()
    assert profile(client, author_user)["largest_catch"]["catch_id"] == own.id
    db.session.delete(own)
    db.session.commit()
    assert profile(client, author_user)["largest_catch"]["catch_id"] == best.id
    db.session.add(Rating(location=second, user=angler_user, score=5))
    db.session.commit()
    assert profile(client, author_user)["rating_count"] == 1
    db.session.delete(second)
    db.session.commit()
    db.session.refresh(best)
    assert best.location_id is None
    data = profile(client, author_user)
    assert data["largest_catch"] is None and data["location_count"] == 1
    assert data["rating_count"] == 0 and data["average_rating"] is None


def test_weight_ties(client, author_user, angler_user, location, fish_species):
    now = utc_now()
    earlier = now - timedelta(days=1)
    record(angler_user, location, fish_species, 5, now)
    winner = record(author_user, location, fish_species, 5, earlier)
    record(angler_user, location, fish_species, 5, earlier)
    db.session.commit()
    assert profile(client, author_user)["largest_catch"]["catch_id"] == winner.id


def test_publication_pages(client, author_user, admin_user, angler_user, make_location):
    now = utc_now()
    first = make_location(author_user, created_at=now)
    second = make_location(author_user, created_at=now)
    older = make_location(author_user, created_at=now - timedelta(days=1))
    make_location(admin_user)
    db.session.add(Rating(location=second, user=angler_user, score=4))
    db.session.commit()
    url = f"/api/authors/{author_user.id}/locations"
    response = client.get(url, query_string={
        "author_id": admin_user.id, "q": "no match", "sort": "created_at", "per_page": 2,
    })
    assert response.status_code == 200
    assert response.json["meta"] == {"page": 1, "per_page": 2, "total": 3, "pages": 2}
    rated, unrated = response.json["data"]
    assert rated == client.get(f"/api/locations/{second.id}").json["data"]
    assert set(rated["author"]) == PUBLIC_KEYS
    assert rated["author"]["id"] == author_user.id
    assert rated["average_rating"] == 4 and rated["rating_count"] == 1
    assert unrated["id"] == first.id
    assert unrated["average_rating"] is None and unrated["rating_count"] == 0
    page = client.get(url + "?page=2&per_page=2").json
    assert [item["id"] for item in page["data"]] == [older.id]
    assert client.get(url + "?page=3&per_page=2").json == {
        "data": [], "meta": {"page": 3, "per_page": 2, "total": 3, "pages": 2},
    }
    assert client.get(url + "?per_page=100").json["meta"]["per_page"] == 100


@pytest.mark.parametrize("query", ["page=0", "page=-1", "page=x", "per_page=0",
                                   "per_page=-1", "per_page=x", "per_page=101"])
def test_invalid_pagination(client, author_user, query):
    response = client.get(f"/api/authors/{author_user.id}/locations?{query}")
    assert response.status_code == 400
    assert response.json["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize("size", [1, 12])
def test_bounded_queries(client, author_user, angler_user, make_location, fish_species, size):
    for _ in range(size):
        location = make_location(author_user)
        db.session.add(Rating(location=location, user=angler_user, score=5))
        record(angler_user, location, fish_species, 7)
    db.session.commit()
    url = f"/api/authors/{author_user.id}"

    def measure(path):
        db.session.remove()
        queries = []

        def capture(conn, cursor, statement, params, context, many):
            queries.append(statement)

        event.listen(db.engine, "before_cursor_execute", capture)
        try:
            response = client.get(path)
        finally:
            event.remove(db.engine, "before_cursor_execute", capture)
        assert response.status_code == 200
        print(f"{path}: {len(queries)} statements for {size} locations")
        return response.json["data"], queries

    data, queries = measure(url)
    assert data["location_count"] == data["rating_count"] == size
    assert len(queries) <= 3, queries
    items, queries = measure(f"{url}/locations?per_page={size}")
    assert len(items) == size
    assert len(queries) <= 5, queries
    assert sum("location_ratings" in query for query in queries) == 1
