"""Author-only location creation through the HTTP API."""

from unittest.mock import patch

import pytest
from sqlalchemy import select

from app.models.location import FishingLocation, FishSpecies, location_fish_species


@pytest.fixture
def payload(fish_species):
    return {
        "name": "North shore",
        "latitude": 44.123456,
        "longitude": -20.654321,
        "water_type": "LAKE",
        "fish_species_ids": [fish_species.id],
        "recommended_season": "SPRING",
        "recommended_time_of_day": "DAWN",
        "recommended_duration_hours": 3.5,
        "difficulty": "EASY",
        "recommended_anglers": 3,
    }


@pytest.fixture
def headers(author_user, auth_headers):
    return auth_headers(author_user)


def assert_no_location(database):
    assert database.session.scalar(select(FishingLocation.id)) is None
    assert database.session.execute(select(location_fish_species)).first() is None


def test_create_and_reload_location(client, database, payload, headers, author_user, fish_species):
    carp = FishSpecies(name="Carp")
    database.session.add(carp)
    database.session.commit()
    ids = [carp.id, fish_species.id]
    owner = author_user.id
    payload.update(
        description="Beside the bridge",
        equipment_and_bait="Rod and worms",
        fishing_technique="Float",
        image_url="https://example.com/shore.jpg",
        tags=["  Fly  Fishing ", "FLY fishing", " ", "Boat"],
        fish_species_ids=[*ids, carp.id],
    )

    response = client.post("/api/locations", headers=headers, json=payload)

    assert response.status_code == 201
    created = response.get_json()["data"]
    assert created["author"]["id"] == owner
    assert [item["id"] for item in created["fish_species"]] == ids
    assert created["tags"] == ["fly fishing", "boat"]
    for field in payload.keys() - {"tags", "fish_species_ids"}:
        assert created[field] == payload[field]
    database.session.remove()
    assert client.get(f"/api/locations/{created['id']}").get_json()["data"] == created


def test_invalid_image_has_no_side_effects(client, database, headers, payload):
    with patch("app.services.ranking_cache.invalidate_both_rankings") as invalidate:
        response = client.post("/api/locations", headers=headers, json=payload | {"image_url": "/old.jpg"})
    assert response.status_code == 400
    assert response.json["error"]["code"] == "VALIDATION_ERROR"
    assert set(response.json["error"]["details"]) == {"image_url"}
    invalidate.assert_not_called()
    assert_no_location(database)


def test_owner_from_token_only(client, headers, author_user, admin_user, payload):
    payload.update(author_id=admin_user.id, author={"id": admin_user.id}, name="  Pond  ")
    response = client.post("/api/locations", headers=headers, json=payload)
    assert response.status_code == 201
    data = response.get_json()["data"]
    assert data["author"]["id"] == author_user.id
    assert data["name"] == "Pond"
    assert data["tags"] == []
    assert data["image_url"] is None


@pytest.mark.parametrize("user", [None, "angler_user", "admin_user"])
def test_creation_requires_author(client, database, request, user, auth_headers, payload):
    headers = auth_headers(request.getfixturevalue(user)) if user else {}
    response = client.post("/api/locations", json=payload, headers=headers)
    assert response.status_code == (403 if user else 401)
    assert_no_location(database)


def test_missing_fields_reported_together(client, database, headers, payload):
    response = client.post("/api/locations", json={}, headers=headers)
    assert response.status_code == 400
    assert set(response.get_json()["error"]["details"]) == set(payload)
    assert_no_location(database)


@pytest.mark.parametrize("body", ["[]", "null", "{invalid"])
def test_invalid_body(client, database, headers, body):
    response = client.post("/api/locations", data=body, content_type="application/json", headers=headers)
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "VALIDATION_ERROR"
    assert_no_location(database)


@pytest.mark.parametrize(
    "invalid",
    [
        {"name": "  ", "latitude": 91, "longitude": -181},
        {"name": "x" * 121, "fishing_technique": "x" * 201, "image_url": "x" * 501},
        {"description": 1, "equipment_and_bait": [], "image_url": False, "fishing_technique": {}},
        {"water_type": "BAY", "difficulty": "LOW", "recommended_season": "X",
         "recommended_time_of_day": []},
        {"latitude": True, "longitude": "20", "recommended_duration_hours": False,
         "recommended_anglers": True},
        {"latitude": float("nan"), "longitude": float("inf"), "recommended_duration_hours": 0},
        {"latitude": 1.1234567, "longitude": 0.0000001, "recommended_duration_hours": 2.01},
        {"recommended_anglers": 51, "recommended_duration_hours": 721},
        {"recommended_anglers": 0, "recommended_duration_hours": -1},
        {"recommended_anglers": 1.5, "description": "bad\x00text"},
        {"fish_species_ids": []},
        {"fish_species_ids": [True]},
        {"fish_species_ids": [1, 999999]},
        {"fish_species_ids": [0, -1]},
        {"fish_species_ids": "1"},
        {"tags": [None]},
        {"tags": "lake"},
        {"tags": ["x" * 41]},
        {"tags": ["a"] * 11},
    ],
)
def test_invalid_fields_never_insert(client, database, headers, payload, invalid):
    response = client.post("/api/locations", json=payload | invalid, headers=headers)
    assert response.status_code == 400
    error = response.get_json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert set(error["details"]) == set(invalid)
    assert_no_location(database)
