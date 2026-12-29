"""Owner-only partial updates and persistence."""

from datetime import datetime
from unittest.mock import patch

import pytest

from app.models.enums import UserRole
from app.models.location import FishSpecies


@pytest.fixture
def url(location):
    return f"/api/locations/{location.id}"


@pytest.fixture
def headers(author_user, auth_headers):
    return auth_headers(author_user)


def reload_location(client, database, url):
    database.session.remove()
    response = client.get(url)
    assert response.status_code == 200
    return response.get_json()["data"]


def test_partial_update_preserves_omitted_and_protected_fields(client, database, url, headers):
    before = client.get(url).get_json()["data"]
    response = client.patch(url, headers=headers, json={
        "name": "  New bank  ", "id": 999, "author_id": 999, "author": {"id": 999},
        "created_at": "2000-01-01", "updated_at": "2099-01-01", "unknown": True,
    })
    assert response.status_code == 200
    result = response.get_json()["data"]
    assert datetime.fromisoformat(result["updated_at"]) > datetime.fromisoformat(before["updated_at"])
    assert result["updated_at"] != "2099-01-01"
    assert result == before | {"name": "New bank", "updated_at": result["updated_at"]}
    assert reload_location(client, database, url) == result


def test_update_multiple_fields(client, database, url, headers):
    changes = {
        "latitude": -90, "longitude": 180, "water_type": "LAKE",
        "recommended_season": "WINTER", "recommended_time_of_day": "NIGHT",
        "recommended_duration_hours": 1.5, "recommended_anglers": 4, "difficulty": "HARD",
        "tags": [" Fly  Fishing ", "FLY fishing", " ", "Boat"],
    }
    response = client.patch(url, headers=headers, json=changes)
    assert response.status_code == 200
    result = reload_location(client, database, url)
    assert result == response.get_json()["data"]
    assert {key: result[key] for key in changes} == changes | {"tags": ["fly fishing", "boat"]}


def test_legacy_image_replacement(client, database, location, url, headers):
    location.image_url = "/legacy.jpg"
    database.session.commit()
    response = client.patch(url, headers=headers, json={"name": "Updated"})
    assert response.status_code == 200
    assert response.json["data"]["image_url"] == "/legacy.jpg"
    with patch("app.services.ranking_cache.invalidate_both_rankings") as invalidate:
        rejected = client.patch(url, headers=headers, json={"name": "Rejected", "image_url": "/legacy.jpg"})
    assert rejected.status_code == 400
    assert set(rejected.json["error"]["details"]) == {"image_url"}
    invalidate.assert_not_called()
    assert reload_location(client, database, url) == response.json["data"]
    image = "http://example.org:8080/a%20b.jpg?q=1#view"
    for value, expected in [(f" {image} ", image), ("  ", None)]:
        assert client.patch(url, headers=headers, json={"image_url": value}).status_code == 200
        assert reload_location(client, database, url)["image_url"] == expected


def test_clear_nullable_fields(client, database, make_location, author_user, headers):
    fields = dict(description="Bank", equipment_and_bait="Rod", fishing_technique="Float",
                  image_url="https://example.com/image.jpg")
    location = make_location(author_user, **fields)
    url = f"/api/locations/{location.id}"
    response = client.patch(url, headers=headers, json=dict.fromkeys(fields))
    assert response.status_code == 200
    result = reload_location(client, database, url)
    assert all(result[field] is None for field in fields)


def test_species_only_replacement_updates_timestamp(client, database, url, headers):
    carp = FishSpecies(name="Carp")
    database.session.add(carp)
    database.session.commit()
    before = client.get(url).get_json()["data"]
    response = client.patch(url, headers=headers, json={"fish_species_ids": [carp.id, carp.id]})
    assert response.status_code == 200
    result = response.get_json()["data"]
    assert [item["id"] for item in result["fish_species"]] == [carp.id]
    assert result["created_at"] == before["created_at"]
    assert datetime.fromisoformat(result["updated_at"]) > datetime.fromisoformat(before["updated_at"])
    assert reload_location(client, database, url) == result


def test_ignored_fields_do_not_touch_timestamp(client, database, url, headers):
    before = client.get(url).get_json()["data"]
    response = client.patch(url, headers=headers, json={"author_id": 999, "unknown": 1})
    assert response.status_code == 200
    assert reload_location(client, database, url) == before


@pytest.mark.parametrize("role", [None, UserRole.AUTHOR, UserRole.ADMIN, UserRole.ANGLER])
def test_only_owner_may_edit(client, database, url, make_user, auth_headers, role):
    before = client.get(url).get_json()["data"]
    credentials = auth_headers(make_user(role)) if role else {}
    response = client.patch(url, headers=credentials, json={"name": "Changed"})
    assert response.status_code == (403 if role else 401)
    assert reload_location(client, database, url) == before


def test_admin_can_edit_own_location(client, make_location, admin_user, auth_headers):
    location = make_location(admin_user)
    response = client.patch(
        f"/api/locations/{location.id}", headers=auth_headers(admin_user), json={"name": "Bank"}
    )
    assert response.status_code == 200
    assert response.get_json()["data"]["name"] == "Bank"


def test_missing_location_before_validation(client, headers):
    response = client.patch("/api/locations/999999", headers=headers, json=[])
    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "NOT_FOUND"


@pytest.mark.parametrize("body", ["null", "[]", "{bad"])
def test_invalid_body(client, database, url, headers, body):
    before = client.get(url).get_json()["data"]
    response = client.patch(url, headers=headers, data=body, content_type="application/json")
    assert response.status_code == 400
    assert reload_location(client, database, url) == before


@pytest.mark.parametrize("invalid", [
    {"name": " ", "latitude": 91, "longitude": -181},
    {"latitude": True, "longitude": 1.1234567, "recommended_duration_hours": 0.01},
    {"water_type": "BAY", "difficulty": "LOW", "recommended_season": "X",
     "recommended_time_of_day": "X"},
    {"recommended_anglers": False, "recommended_duration_hours": float("inf")},
    {"fish_species_ids": []},
    {"fish_species_ids": [999999]},
    {"fish_species_ids": [True]},
    {"tags": ["x" * 41]},
    {"tags": None, "image_url": "x" * 501, "fishing_technique": 1},
    dict.fromkeys(["name", "latitude", "longitude", "water_type", "recommended_season",
                   "recommended_time_of_day", "recommended_anglers", "recommended_duration_hours",
                   "difficulty", "fish_species_ids"]),
])
def test_invalid_patch_is_atomic(client, database, url, headers, invalid):
    before = client.get(url).get_json()["data"]
    response = client.patch(url, headers=headers, json={"description": "Changed"} | invalid)
    assert response.status_code == 400
    error = response.get_json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert set(error["details"]) == set(invalid)
    assert not database.session.dirty
    assert reload_location(client, database, url) == before
