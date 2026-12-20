"""Tests for the CatchRecord database model."""

from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.catch import CatchRecord
from app.utils.time import utc_now
from tests.conftest import requires_postgres

pytestmark = requires_postgres


def create_catch(user, species, location=None, **fields):

    values = {
        "user": user,
        "fish_species": species,
        "location": location,
        "weight_kg": Decimal("4.250"),
        "length_cm": Decimal("62.5"),
        "caught_at": utc_now(),
        "notes": "Test catch",
        **fields,
    }

    catch = CatchRecord(**values)

    db.session.add(catch)
    db.session.commit()

    return catch


def test_catch_can_be_created(
    angler_user, fish_species, location
):
    catch = create_catch(
        angler_user,
        fish_species,
        location,
    )

    assert catch.id is not None
    assert catch.user_id == angler_user.id
    assert catch.location_id == location.id
    assert catch.fish_species_id == fish_species.id
    assert catch.weight_kg == Decimal("4.250")
    assert catch.created_at is not None


def test_catch_ownership(
    angler_user, author_user, fish_species
):
    catch = create_catch(angler_user, fish_species)

    assert catch.is_owned_by(angler_user)
    assert not catch.is_owned_by(author_user)


@pytest.mark.parametrize("weight", ["0", "-2"])
def test_invalid_weight_is_rejected(
    angler_user, fish_species, weight
):
    with pytest.raises(IntegrityError):
        create_catch(
            angler_user,
            fish_species,
            weight_kg=Decimal(weight),
        )

    db.session.rollback()


@pytest.mark.parametrize("length", ["0", "-10"])
def test_invalid_length_is_rejected(
    angler_user, fish_species, length
):
    with pytest.raises(IntegrityError):
        create_catch(
            angler_user,
            fish_species,
            length_cm=Decimal(length),
        )

    db.session.rollback()


def test_deleting_location_preserves_catch(
    angler_user, fish_species, location
):
    catch = create_catch(
        angler_user,
        fish_species,
        location,
    )

    catch_id = catch.id

    db.session.delete(location)
    db.session.commit()

    saved = db.session.get(CatchRecord, catch_id)

    assert saved is not None
    assert saved.location_id is None


def test_deleting_user_removes_catch(
    angler_user, fish_species
):
    catch = create_catch(
        angler_user,
        fish_species,
    )

    catch_id = catch.id

    db.session.delete(angler_user)
    db.session.commit()

    result = db.session.scalar(
        select(CatchRecord.id).where(
            CatchRecord.id == catch_id
        )
    )

    assert result is None


def test_referenced_species_cannot_be_deleted(
    angler_user, fish_species
):
    create_catch(angler_user, fish_species)

    db.session.delete(fish_species)

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()