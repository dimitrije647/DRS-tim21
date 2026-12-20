"""Public location catch feed tests."""

from datetime import timedelta
from decimal import Decimal

import pytest

from app.extensions import db
from app.models.catch import CatchRecord
from app.utils.time import utc_now
from tests.conftest import requires_postgres

pytestmark = requires_postgres


@pytest.fixture
def make_catch(database, fish_species, location):

    def _make(user, **fields):

        values = {
            "user": user,
            "fish_species": fish_species,
            "location": location,
            "weight_kg": Decimal("4.500"),
            "length_cm": Decimal("60.0"),
            "caught_at": utc_now(),
            "notes": "Private notes",
            "image_url": "https://example.com/fish.jpg",
            **fields,
        }

        catch = CatchRecord(**values)

        db.session.add(catch)
        db.session.commit()

        return catch

    return _make


def test_returns_only_catches_at_location(
    client, angler_user, location,
    author_user, make_location, make_catch
):
    matching = make_catch(angler_user)

    other_location = make_location(author_user)

    make_catch(
        angler_user,
        location=other_location,
    )

    response = client.get(
        f"/api/locations/{location.id}/catches"
    )

    assert response.status_code == 200

    result = response.get_json()
    data = result["data"]

    assert len(data) == 1
    assert data[0]["catch_id"] == matching.id
    assert data[0]["image_url"] == matching.image_url
    assert "notes" not in data[0]
    assert "email" not in data[0]["angler"]
    assert result["meta"]["total"] == 1


def test_catches_sorted_by_date_and_paginated(
    client, angler_user, location, make_catch
):
    now = utc_now()

    make_catch(
        angler_user,
        caught_at=now - timedelta(days=2),
    )

    latest = make_catch(
        angler_user,
        caught_at=now - timedelta(days=1),
    )

    response = client.get(
        f"/api/locations/{location.id}/catches",
        query_string={
            "page": 1,
            "per_page": 1,
        },
    )

    assert response.status_code == 200

    result = response.get_json()

    assert len(result["data"]) == 1
    assert result["data"][0]["catch_id"] == latest.id
    assert result["meta"]["total"] == 2


def test_location_without_catches(
    client, location
):
    response = client.get(
        f"/api/locations/{location.id}/catches"
    )

    assert response.status_code == 200
    assert response.get_json()["data"] == []


def test_nonexistent_location(client, database):

    response = client.get(
        "/api/locations/999999/catches"
    )

    assert response.status_code == 404


def test_invalid_pagination(client, location):

    response = client.get(
        f"/api/locations/{location.id}/catches",
        query_string={"per_page": 0},
    )

    assert response.status_code == 400