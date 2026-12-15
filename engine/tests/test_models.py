"""Shared models: constraints, relationships, password hashing."""

from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.enums import UserRole
from app.models.location import FishingLocation, location_fish_species
from app.models.user import User
from tests.conftest import TEST_PASSWORD, requires_postgres

pytestmark = requires_postgres


def test_password_is_hashed_and_verifiable(angler_user):
    assert angler_user.password_hash != TEST_PASSWORD
    assert TEST_PASSWORD not in angler_user.password_hash
    assert angler_user.password_hash.startswith("scrypt:")
    assert angler_user.check_password(TEST_PASSWORD)
    assert not angler_user.check_password("wrong password")
    assert "password" not in repr(angler_user).lower()


def test_empty_password_is_rejected(angler_user):
    with pytest.raises(ValueError):
        angler_user.set_password("")


def test_role_defaults_to_angler_in_application_and_database(database, make_user):
    user = make_user()
    assert user.role == UserRole.ANGLER

    db.session.execute(
        text(
            "INSERT INTO users (first_name, last_name, email, password_hash, date_of_birth,"
            " gender, country, street, street_number)"
            " VALUES ('Raw', 'Insert', 'raw@test.example', 'x', '1990-01-01', 'OTHER',"
            " 'Serbia', 'Street', '1')"
        )
    )
    role = db.session.scalar(text("SELECT role FROM users WHERE email = 'raw@test.example'"))
    assert role == "ANGLER"


def test_email_is_normalised_and_unique_case_insensitively(make_user):
    user = make_user(email="  Mixed.Case@Test.Example ")
    assert user.email == "mixed.case@test.example"

    with pytest.raises(IntegrityError):
        make_user(email="MIXED.CASE@test.example")
    db.session.rollback()


def test_database_rejects_non_lowercase_email(database):
    with pytest.raises(IntegrityError):
        db.session.execute(
            text(
                "INSERT INTO users (first_name, last_name, email, password_hash, date_of_birth,"
                " gender, country, street, street_number)"
                " VALUES ('A', 'B', 'UPPER@test.example', 'x', '1990-01-01', 'OTHER', 'RS', 'S', '1')"
            )
        )
    db.session.rollback()


def test_database_rejects_unknown_role(database):
    with pytest.raises(IntegrityError):
        db.session.execute(
            text(
                "INSERT INTO users (first_name, last_name, email, password_hash, date_of_birth,"
                " gender, country, street, street_number, role)"
                " VALUES ('A', 'B', 'role@test.example', 'x', '1990-01-01', 'OTHER', 'RS', 'S',"
                " '1', 'SUPERUSER')"
            )
        )
    db.session.rollback()


def test_user_location_relationships(author_user, location, fish_species):
    assert location.author is author_user
    assert author_user.locations == [location]
    assert location.fish_species == [fish_species]
    assert location.is_owned_by(author_user)


@pytest.mark.parametrize(
    ("latitude", "longitude"),
    [("90.000001", "0"), ("-90.000001", "0"), ("0", "180.000001"), ("0", "-180.000001")],
)
def test_coordinates_outside_range_are_rejected(make_location, author_user, latitude, longitude):
    with pytest.raises(IntegrityError):
        make_location(author_user, latitude=Decimal(latitude), longitude=Decimal(longitude))
    db.session.rollback()


def test_coordinate_boundaries_are_accepted(make_location, author_user):
    location = make_location(author_user, latitude=Decimal("-90"), longitude=Decimal("180"))
    assert location.id is not None


def test_location_requires_existing_author(make_location, author_user):
    with pytest.raises(IntegrityError):
        make_location(author=None, author_id=999_999)
    db.session.rollback()


def test_author_with_locations_cannot_be_deleted(author_user, location):
    db.session.delete(author_user)
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_deleting_location_removes_species_links_but_keeps_species(location, fish_species):
    db.session.delete(location)
    db.session.commit()

    links = db.session.execute(select(location_fish_species)).all()
    assert links == []
    assert db.session.get(type(fish_species), fish_species.id) is not None


def test_tags_are_normalised(make_location, author_user):
    location = make_location(author_user, tags=["  Night   Fishing ", "night fishing", "", "Boat"])
    assert location.tags == ["night fishing", "boat"]


def test_too_many_tags_are_rejected(author_user):
    with pytest.raises(ValueError):
        FishingLocation(author=author_user, tags=[f"tag{i}" for i in range(11)])


def test_timestamps_are_utc_and_updated(make_location, author_user):
    location = make_location(author_user)
    created, updated = location.created_at, location.updated_at
    assert created.utcoffset().total_seconds() == 0

    location.name = "Renamed"
    db.session.commit()
    assert location.updated_at > updated
    assert location.created_at == created


def test_users_table_never_exposes_plaintext(database, make_user):
    make_user(password="VerySecret123!")
    stored = db.session.scalars(select(User.password_hash)).all()
    assert all("VerySecret123!" not in value for value in stored)
