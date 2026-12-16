"""Location deletion by the original publisher only."""

import pytest
from sqlalchemy import select

from app.models.enums import UserRole
from app.models.location import FishingLocation, FishSpecies, location_fish_species
from app.models.user import User
from app.services.dev_seed import seed_development_data


def test_delete_only_target_and_its_links(
    client, database, make_location, author_user, fish_species, auth_headers
):
    carp = FishSpecies(name="Carp")
    target = make_location(author_user, fish_species=[fish_species, carp])
    other = make_location(author_user)
    target_id, other_id, owner_id = target.id, other.id, author_user.id
    shared_id, carp_id = fish_species.id, carp.id
    url = f"/api/locations/{target_id}"
    headers = auth_headers(author_user)

    response = client.delete(url, headers=headers)

    assert response.status_code == 204
    assert response.data == b""
    database.session.remove()
    assert database.session.get(FishingLocation, target_id) is None
    assert database.session.get(User, owner_id) is not None
    assert set(database.session.scalars(select(FishSpecies.id))) == {shared_id, carp_id}
    assert database.session.get(FishingLocation, other_id).author_id == owner_id
    assert database.session.execute(select(location_fish_species)).all() == [(other_id, shared_id)]
    assert client.get(url).status_code == 404
    assert client.delete(url, headers=headers).status_code == 404


@pytest.mark.parametrize("role", [None, UserRole.AUTHOR, UserRole.ADMIN, UserRole.ANGLER])
def test_unauthorized_delete_preserves_location(
    client, database, location, make_user, auth_headers, role
):
    url = f"/api/locations/{location.id}"
    headers = auth_headers(make_user(role)) if role else {}
    before = client.get(url).get_json()

    response = client.delete(url, headers=headers)

    assert response.status_code == (403 if role else 401)
    assert response.get_json()["error"]["code"] == ("FORBIDDEN" if role else "AUTHORIZATION_REQUIRED")
    database.session.remove()
    assert client.get(url).get_json() == before


def test_admin_can_delete_own_seeded_location(client, database, auth_headers):
    seed_development_data()
    admin = database.session.scalar(select(User).where(User.role == UserRole.ADMIN))
    url = f"/api/locations/{admin.locations[0].id}"

    assert client.delete(url, headers=auth_headers(admin)).status_code == 204
    database.session.remove()
    assert client.get(url).status_code == 404


def test_delete_missing_location(client, author_user, auth_headers):
    response = client.delete("/api/locations/999999", headers=auth_headers(author_user))
    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "NOT_FOUND"
