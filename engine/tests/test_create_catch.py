"""Tests for POST /api/catches."""

from datetime import timedelta
from decimal import Decimal

import pytest

from app.extensions import db
from app.models.catch import CatchRecord
from app.utils.time import utc_now
from tests.conftest import requires_postgres

pytestmark = requires_postgres


@pytest.fixture
def payload(location, fish_species):

    return {
        "location_id": location.id,
        "fish_species_id": fish_species.id,
        "weight_kg": 4.25,
        "length_cm": 62.5,
        "caught_at": utc_now().isoformat(),
        "notes": "My first catch",
    }


def test_create_catch(
    client,
    angler_user,
    author_user,
    auth_headers,
    payload,
):
    # The server must ignore a client-supplied owner ID.
    payload["user_id"] = author_user.id

    response = client.post(
        "/api/catches",
        json=payload,
        headers=auth_headers(angler_user),
    )

    assert response.status_code == 201

    data = response.get_json()["data"]

    assert data["user_id"] == angler_user.id
    assert data["weight_kg"] == 4.25
    assert data["notes"] == "My first catch"
    assert data["location"]["id"] == payload["location_id"]

    catch = db.session.get(CatchRecord, data["id"])

    assert catch is not None
    assert catch.user_id == angler_user.id
    assert catch.weight_kg == Decimal("4.250")


def test_create_catch_without_optional_fields(
    client,
    angler_user,
    fish_species,
    auth_headers,
):
    response = client.post(
        "/api/catches",
        json={
            "fish_species_id": fish_species.id,
            "weight_kg": 2.5,
            "caught_at": utc_now().isoformat(),
        },
        headers=auth_headers(angler_user),
    )

    assert response.status_code == 201

    data = response.get_json()["data"]

    assert data["location"] is None
    assert data["length_cm"] is None
    assert data["notes"] is None
    assert data["image_url"] is None


def test_unauthenticated_user_cannot_create_catch(
    client,
):
    response = client.post(
        "/api/catches",
        json={},
    )

    assert response.status_code == 401


def test_missing_required_fields(
    client, angler_user, auth_headers
):
    response = client.post(
        "/api/catches",
        json={},
        headers=auth_headers(angler_user),
    )

    assert response.status_code == 400

    details = response.get_json()["error"]["details"]

    assert "fish_species_id" in details
    assert "weight_kg" in details
    assert "caught_at" in details


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("weight_kg", 0),
        ("weight_kg", -5),
        ("weight_kg", 1000),
        ("weight_kg", 1.1234),
        ("weight_kg", True),
        ("length_cm", -10),
        ("fish_species_id", 999999),
        ("location_id", 999999),
        ("caught_at", "invalid-date"),
        ("caught_at", "2026-01-01T12:00:00"),
        ("notes", "x" * 2001),
        ("image_url", "x" * 501),
    ],
)
def test_invalid_catch_data(
    client,
    angler_user,
    auth_headers,
    payload,
    field,
    value,
):
    payload[field] = value

    response = client.post(
        "/api/catches",
        json=payload,
        headers=auth_headers(angler_user),
    )

    assert response.status_code == 400

    details = response.get_json()["error"]["details"]

    assert field in details


def test_future_catch_date_is_rejected(
    client,
    angler_user,
    auth_headers,
    payload,
):
    payload["caught_at"] = (
        utc_now() + timedelta(days=1)
    ).isoformat()

    response = client.post(
        "/api/catches",
        json=payload,
        headers=auth_headers(angler_user),
    )

    assert response.status_code == 400
    assert "caught_at" in response.get_json()["error"]["details"]