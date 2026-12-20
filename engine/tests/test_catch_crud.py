"""Catch diary CRUD and authorization tests."""

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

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
            "weight_kg": Decimal("3.500"),
            "length_cm": Decimal("55.0"),
            "caught_at": utc_now(),
            "notes": "Private note",
            **fields,
        }

        catch = CatchRecord(**values)

        db.session.add(catch)
        db.session.commit()

        return catch

    return _make


# ---------------- READ ----------------


def test_list_only_own_catches(
    client, angler_user, author_user,
    auth_headers, make_catch
):
    own = make_catch(angler_user)
    make_catch(author_user)

    response = client.get(
        "/api/catches",
        headers=auth_headers(angler_user),
    )

    assert response.status_code == 200

    data = response.get_json()

    assert len(data["data"]) == 1
    assert data["data"][0]["id"] == own.id
    assert data["meta"]["total"] == 1


def test_get_own_catch(
    client, angler_user, auth_headers, make_catch
):
    catch = make_catch(angler_user)

    response = client.get(
        f"/api/catches/{catch.id}",
        headers=auth_headers(angler_user),
    )

    assert response.status_code == 200
    assert response.get_json()["data"]["id"] == catch.id


def test_sort_and_pagination(
    client, angler_user, auth_headers, make_catch
):
    make_catch(
        angler_user,
        weight_kg=Decimal("1.000"),
    )

    heaviest = make_catch(
        angler_user,
        weight_kg=Decimal("8.000"),
    )

    response = client.get(
        "/api/catches",
        query_string={
            "sort": "-weight_kg",
            "page": 1,
            "per_page": 1,
        },
        headers=auth_headers(angler_user),
    )

    assert response.status_code == 200

    result = response.get_json()

    assert len(result["data"]) == 1
    assert result["data"][0]["id"] == heaviest.id
    assert result["meta"]["total"] == 2


def test_filter_by_location(
    client, angler_user, location,
    auth_headers, make_catch
):
    matching = make_catch(angler_user)
    make_catch(angler_user, location=None)

    response = client.get(
        "/api/catches",
        query_string={"location_id": location.id},
        headers=auth_headers(angler_user),
    )

    assert response.status_code == 200

    data = response.get_json()["data"]

    assert len(data) == 1
    assert data[0]["id"] == matching.id


def test_filter_by_date(
    client, angler_user, auth_headers, make_catch
):
    now = utc_now()

    make_catch(
        angler_user,
        caught_at=now - timedelta(days=10),
    )

    recent = make_catch(
        angler_user,
        caught_at=now - timedelta(days=1),
    )

    response = client.get(
        "/api/catches",
        query_string={
            "from": (now - timedelta(days=2)).isoformat(),
            "to": now.isoformat(),
        },
        headers=auth_headers(angler_user),
    )

    assert response.status_code == 200

    data = response.get_json()["data"]

    assert len(data) == 1
    assert data[0]["id"] == recent.id


@pytest.mark.parametrize(
    "query",
    [
        {"location_id": "-1"},
        {"fish_species_id": "abc"},
        {"sort": "invalid"},
        {"from": "invalid-date"},
        {"per_page": "0"},
    ],
)
def test_invalid_filters(
    client, angler_user, auth_headers, query
):
    response = client.get(
        "/api/catches",
        query_string=query,
        headers=auth_headers(angler_user),
    )

    assert response.status_code == 400


# ---------------- UPDATE ----------------


def test_update_own_catch(
    client, angler_user, auth_headers, make_catch
):
    catch = make_catch(angler_user)

    response = client.patch(
        f"/api/catches/{catch.id}",
        json={"weight_kg": 6.25},
        headers=auth_headers(angler_user),
    )

    assert response.status_code == 200

    data = response.get_json()["data"]

    assert data["weight_kg"] == 6.25
    assert data["notes"] == "Private note"
    assert data["user_id"] == angler_user.id


def test_invalid_update_does_not_change_catch(
    client, angler_user, auth_headers, make_catch
):
    catch = make_catch(angler_user)

    response = client.patch(
        f"/api/catches/{catch.id}",
        json={"weight_kg": -5},
        headers=auth_headers(angler_user),
    )

    assert response.status_code == 400
    assert catch.weight_kg == Decimal("3.500")


# ---------------- DELETE ----------------


def test_delete_own_catch(
    client, angler_user, auth_headers, make_catch
):
    catch = make_catch(angler_user)
    catch_id = catch.id

    response = client.delete(
        f"/api/catches/{catch_id}",
        headers=auth_headers(angler_user),
    )

    assert response.status_code == 204

    result = db.session.scalar(
        select(CatchRecord.id).where(
            CatchRecord.id == catch_id
        )
    )

    assert result is None


# ---------------- AUTHORIZATION ----------------


@pytest.mark.parametrize(
    "method",
    ["GET", "PATCH", "DELETE"],
)
def test_other_user_cannot_access_catch(
    client, angler_user, author_user,
    auth_headers, make_catch, method
):
    catch = make_catch(angler_user)

    response = client.open(
        f"/api/catches/{catch.id}",
        method=method,
        json={"weight_kg": 2.0},
        headers=auth_headers(author_user),
    )

    assert response.status_code == 403


def test_admin_can_read_without_private_notes(
    client, angler_user, admin_user,
    auth_headers, make_catch
):
    catch = make_catch(angler_user)

    response = client.get(
        f"/api/catches/{catch.id}",
        headers=auth_headers(admin_user),
    )

    assert response.status_code == 200
    assert response.get_json()["data"]["notes"] is None


def test_admin_can_update_and_delete(
    client, angler_user, admin_user,
    auth_headers, make_catch
):
    catch = make_catch(angler_user)
    catch_id = catch.id

    response = client.patch(
        f"/api/catches/{catch_id}",
        json={"weight_kg": 7.5},
        headers=auth_headers(admin_user),
    )

    assert response.status_code == 200
    assert response.get_json()["data"]["weight_kg"] == 7.5

    response = client.delete(
        f"/api/catches/{catch_id}",
        headers=auth_headers(admin_user),
    )

    assert response.status_code == 204


@pytest.mark.parametrize(
    "method",
    ["GET", "PATCH", "DELETE"],
)
def test_nonexistent_catch(
    client, angler_user, auth_headers, method
):
    response = client.open(
        "/api/catches/999999",
        method=method,
        headers=auth_headers(angler_user),
    )

    assert response.status_code == 404


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/catches"),
        ("GET", "/api/catches/1"),
        ("PATCH", "/api/catches/1"),
        ("DELETE", "/api/catches/1"),
    ],
)
def test_unauthenticated_access(client, method, path):

    response = client.open(
        path,
        method=method,
    )

    assert response.status_code == 401