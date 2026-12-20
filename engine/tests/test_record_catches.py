"""Public record catches tests."""

from decimal import Decimal

import pytest

from app.extensions import db
from app.models.catch import CatchRecord
from app.models.location import FishSpecies
from app.utils.time import utc_now
from tests.conftest import requires_postgres

pytestmark = requires_postgres


@pytest.fixture
def second_species(database):

    species = FishSpecies(
        name="Common carp",
        scientific_name="Cyprinus carpio",
    )

    db.session.add(species)
    db.session.commit()

    return species


@pytest.fixture
def make_record(database, fish_species, location):

    def _make(user, weight, **fields):

        values = {
            "user": user,
            "fish_species": fish_species,
            "location": location,
            "weight_kg": Decimal(str(weight)),
            "length_cm": Decimal("60.0"),
            "caught_at": utc_now(),
            "notes": "Private information",
            **fields,
        }

        catch = CatchRecord(**values)

        db.session.add(catch)
        db.session.commit()

        return catch

    return _make


def test_heaviest_catch_per_species(
    client, angler_user, second_species, make_record
):
    make_record(angler_user, 3)

    heaviest = make_record(angler_user, 8)

    second = make_record(
        angler_user,
        5,
        fish_species=second_species,
    )

    response = client.get("/api/catches/records")

    assert response.status_code == 200

    records = response.get_json()["data"]

    assert len(records) == 2
    assert records[0]["catch_id"] == heaviest.id
    assert records[1]["catch_id"] == second.id

    # Public responses must not expose private data.
    assert "notes" not in records[0]
    assert "email" not in records[0]["angler"]


def test_records_filtered_by_location(
    client, angler_user, author_user,
    location, make_location, make_record
):
    matching = make_record(angler_user, 4)

    other_location = make_location(author_user)

    make_record(
        angler_user,
        9,
        location=other_location,
    )

    response = client.get(
        "/api/catches/records",
        query_string={"location_id": location.id},
    )

    assert response.status_code == 200

    data = response.get_json()["data"]

    assert len(data) == 1
    assert data[0]["catch_id"] == matching.id


def test_records_filtered_by_species(
    client, angler_user, fish_species,
    second_species, make_record
):
    matching = make_record(angler_user, 4)

    make_record(
        angler_user,
        9,
        fish_species=second_species,
    )

    response = client.get(
        "/api/catches/records",
        query_string={"fish_species_id": fish_species.id},
    )

    assert response.status_code == 200

    data = response.get_json()["data"]

    assert len(data) == 1
    assert data[0]["catch_id"] == matching.id


def test_records_limit(
    client, angler_user, second_species, make_record
):
    make_record(angler_user, 4)

    heaviest = make_record(
        angler_user,
        9,
        fish_species=second_species,
    )

    response = client.get(
        "/api/catches/records",
        query_string={"limit": 1},
    )

    assert response.status_code == 200

    data = response.get_json()["data"]

    assert len(data) == 1
    assert data[0]["catch_id"] == heaviest.id


def test_equal_weight_has_deterministic_winner(
    client, angler_user, make_record
):
    timestamp = utc_now()

    first = make_record(
        angler_user,
        5,
        caught_at=timestamp,
    )

    make_record(
        angler_user,
        5,
        caught_at=timestamp,
    )

    response = client.get("/api/catches/records")

    assert response.status_code == 200
    assert response.get_json()["data"][0]["catch_id"] == first.id


def test_empty_records(client, database):

    response = client.get("/api/catches/records")

    assert response.status_code == 200
    assert response.get_json()["data"] == []


@pytest.mark.parametrize(
    "query",
    [
        {"location_id": "-1"},
        {"fish_species_id": "abc"},
        {"limit": "0"},
        {"limit": "51"},
        {"limit": "invalid"},
    ],
)
def test_invalid_record_filters(client, database, query):

    response = client.get(
        "/api/catches/records",
        query_string=query,
    )

    assert response.status_code == 400