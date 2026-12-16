"""Public fishing location listing and details."""

from datetime import timedelta

import pytest

from app.models.enums import Difficulty, WaterType
from app.models.location import FishSpecies
from app.schemas.location import serialize_location
from app.utils.time import utc_now


def test_list_locations_newest_first(client, make_location, author_user, fish_species):
    now = utc_now()
    first = make_location(author_user, created_at=now)
    second = make_location(author_user, created_at=now)
    oldest = make_location(author_user, created_at=now - timedelta(days=1))

    response = client.get("/api/locations")

    assert response.status_code == 200
    body = response.get_json()
    assert body["meta"] == {"page": 1, "per_page": 20, "total": 3, "pages": 1}
    assert [item["id"] for item in body["data"]] == [second.id, first.id, oldest.id]
    item = body["data"][0]
    assert item["author"]["id"] == author_user.id
    assert "email" not in item["author"]
    assert [species["id"] for species in item["fish_species"]] == [fish_species.id]


def test_list_locations_second_page(client, make_location, author_user):
    now = utc_now()
    locations = [make_location(author_user, created_at=now) for _ in range(3)]

    response = client.get("/api/locations?page=2&per_page=2")

    assert response.status_code == 200
    body = response.get_json()
    assert body["meta"] == {"page": 2, "per_page": 2, "total": 3, "pages": 2}
    assert [item["id"] for item in body["data"]] == [locations[0].id]


def test_list_locations_empty(client, database):
    response = client.get("/api/locations")

    assert response.status_code == 200
    assert response.get_json() == {
        "data": [],
        "meta": {"page": 1, "per_page": 20, "total": 0, "pages": 0},
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [("page", "0"), ("page", "abc"), ("per_page", "-1"), ("per_page", "101"), ("per_page", "x")],
)
def test_list_locations_invalid_pagination(client, field, value):
    response = client.get("/api/locations", query_string={field: value})

    assert response.status_code == 400
    error = response.get_json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert field in error["details"]


def test_get_location_without_authentication(client, location, make_location, author_user):
    requested = make_location(author_user, description="Near the bridge", tags=["river"])

    response = client.get(f"/api/locations/{requested.id}")

    assert response.status_code == 200
    assert response.get_json() == {"data": serialize_location(requested)}


def test_get_location_public_author_and_species(client, location, author_user, fish_species):
    response = client.get(f"/api/locations/{location.id}")

    data = response.get_json()["data"]
    assert data["author"] == {
        "id": author_user.id,
        "first_name": author_user.first_name,
        "last_name": author_user.last_name,
        "role": author_user.role.value,
        "profile_image_url": author_user.profile_image_url,
    }
    assert data["fish_species"] == [
        {
            "id": fish_species.id,
            "name": fish_species.name,
            "scientific_name": fish_species.scientific_name,
        }
    ]


def test_get_missing_location(client, location):
    response = client.get(f"/api/locations/{location.id + 1}")

    assert response.status_code == 404
    assert response.get_json() == {
        "error": {"code": "NOT_FOUND", "message": "The requested resource was not found."}
    }


@pytest.mark.parametrize(
    "filters",
    [
        {"q": "rTH b"},
        {"q": "iEt s"},
        {"q": "100%_"},
        {"water_type": "LAKE"},
        {"difficulty": "HARD"},
        {"tag": "  Fly   FISHING "},
    ],
)
def test_location_filters(client, make_location, author_user, filters):
    match = make_location(
        author_user, name="North Bank", description="Quiet spot 100%_",
        water_type=WaterType.LAKE, difficulty=Difficulty.HARD, tags=["Fly fishing"],
    )
    make_location(author_user, description="10000", tags=["fly fishing only"])

    response = client.get("/api/locations", query_string=filters)

    assert response.status_code == 200
    assert [item["id"] for item in response.get_json()["data"]] == [match.id]


def test_filter_by_species_preserves_all_species(client, make_location, author_user, fish_species):
    carp = FishSpecies(name="Carp")
    match = make_location(author_user, fish_species=[fish_species, carp])
    make_location(author_user, fish_species=[carp])

    response = client.get("/api/locations", query_string={"fish_species_id": fish_species.id})

    assert response.status_code == 200
    body = response.get_json()
    assert body["meta"]["total"] == 1
    assert [item["id"] for item in body["data"]] == [match.id]
    assert len(body["data"][0]["fish_species"]) == 2


def test_combined_filters_before_pagination(client, make_location, author_user, admin_user):
    make_location(admin_user, name="Bank A")
    make_location(author_user, name="Bank B", tags=[])
    make_location(author_user, name="Cove")
    make_location(author_user, name="Bank D")
    make_location(author_user, name="Bank E")
    params = {
        "author_id": author_user.id, "tag": "test", "q": "bank",
        "sort": "name", "page": 2, "per_page": 1,
    }

    response = client.get("/api/locations", query_string=params)

    assert response.status_code == 200
    body = response.get_json()
    assert body["meta"] == {"page": 2, "per_page": 1, "total": 2, "pages": 2}
    assert [item["name"] for item in body["data"]] == ["Bank E"]


@pytest.mark.parametrize(
    ("sort", "order"),
    [
        ("name", [1, 2, 0]),
        ("-name", [0, 2, 1]),
        ("created_at", [2, 0, 1]),
        ("-created_at", [1, 0, 2]),
    ],
)
def test_location_sort_with_ties(client, make_location, author_user, sort, order):
    now = utc_now()
    locations = [
        make_location(author_user, name="West", created_at=now),
        make_location(author_user, name="East", created_at=now),
        make_location(author_user, name="East", created_at=now - timedelta(days=1)),
    ]

    response = client.get("/api/locations", query_string={"sort": sort})

    assert response.status_code == 200
    assert [item["id"] for item in response.get_json()["data"]] == [locations[i].id for i in order]


def test_search_no_matches(client, location):
    response = client.get("/api/locations?q=unmatched")

    assert response.status_code == 200
    assert response.get_json() == {
        "data": [],
        "meta": {"page": 1, "per_page": 20, "total": 0, "pages": 0},
    }


@pytest.mark.parametrize(
    "params",
    [
        {"water_type": "OCEAN", "difficulty": "EXTREME"},
        {"author_id": "0", "fish_species_id": "-1"},
        {"author_id": "abc", "fish_species_id": "1.5"},
        {"author_id": "2147483648"},
        {"sort": "unknown"},
        {"sort": "average_rating"},
        {"sort": "-average_rating"},
    ],
)
def test_invalid_location_filters(client, params):
    response = client.get("/api/locations", query_string=params)

    assert response.status_code == 400
    error = response.get_json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert set(error["details"]) == set(params)
