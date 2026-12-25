"""PostgreSQL constraints and ownership relationships for location interactions."""

from decimal import Decimal

import pytest
from sqlalchemy import delete, insert, select
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.catch import CatchRecord
from app.models.interactions import Comment, Favorite, Rating
from app.models.location import FishingLocation, FishSpecies
from app.models.user import User
from app.utils.time import utc_now
from tests.conftest import requires_postgres

pytestmark = requires_postgres

UNIQUE_PAIRS = [
    pytest.param(Rating, {"score": 4}, id="rating"),
    pytest.param(Favorite, {}, id="favorite"),
]
INTERACTIONS = [
    *UNIQUE_PAIRS,
    pytest.param(Comment, {"title": "Dawn", "content": "Good fishing"}, id="comment"),
]


def assert_rejected(model, sqlstate, **values):
    # Use a direct INSERT so ORM validation or identity-map conflicts cannot mask a missing constraint.
    with pytest.raises(IntegrityError) as error:
        db.session.execute(insert(model).values(**values))
    db.session.rollback()
    assert error.value.orig.sqlstate == sqlstate


@pytest.mark.parametrize("score", [1, 5])
def test_rating_persists_and_can_be_updated(location, angler_user, score):
    rating = Rating(user=angler_user, location=location, score=score)
    db.session.add(rating)
    db.session.commit()
    rating_id, created, updated = rating.id, rating.created_at, rating.updated_at
    db.session.remove()

    stored = db.session.get(Rating, rating_id)
    assert stored.score == score
    assert stored.user.ratings == stored.location.ratings == [stored]
    stored.score = 3
    db.session.commit()
    assert stored.created_at == created
    assert stored.updated_at > updated
    assert db.session.scalars(select(Rating.score)).all() == [3]


@pytest.mark.parametrize("score", [0, 6])
def test_rating_range(location, angler_user, score):
    assert_rejected(Rating, "23514", location_id=location.id, user_id=angler_user.id, score=score)


def test_rating_requires_score(location, angler_user):
    assert_rejected(Rating, "23502", location_id=location.id, user_id=angler_user.id)


@pytest.mark.parametrize("model, fields", UNIQUE_PAIRS)
def test_unique_only_per_pair(model, fields, location, make_location, author_user, angler_user, make_user):
    other_user = make_user()
    other_location = make_location(author_user)
    pair = {"user_id": angler_user.id, "location_id": location.id}
    db.session.add_all([
        model(**pair, **fields),
        model(user=other_user, location=location, **fields),
        model(user=angler_user, location=other_location, **fields),
    ])
    db.session.commit()

    assert_rejected(model, "23505", **pair, **fields)
    assert set(db.session.execute(select(model.user_id, model.location_id))) == {
        (angler_user.id, location.id),
        (other_user.id, location.id),
        (angler_user.id, other_location.id),
    }


def test_favorite_composite_identity_and_timestamp(location, angler_user):
    key = (angler_user.id, location.id)
    db.session.add(Favorite(user=angler_user, location=location))
    db.session.commit()
    db.session.remove()

    favorite = db.session.get(Favorite, key)
    assert favorite.created_at.utcoffset().total_seconds() == 0
    assert favorite.user.favorites == favorite.location.favorites == [favorite]


def test_multiple_comments_with_and_without_image(location, angler_user):
    for url in (None, "https://example.com/catch.jpg"):
        db.session.add(Comment(
            user=angler_user, location=location, title="Morning", content="Two carp", image_url=url
        ))
    db.session.commit()
    db.session.remove()

    comments = db.session.scalars(select(Comment).order_by(Comment.id)).all()
    assert [item.image_url for item in comments] == [None, "https://example.com/catch.jpg"]
    for item in comments:
        assert (item.title, item.content) == ("Morning", "Two carp")
        assert item.created_at and item.updated_at
        assert item in item.user.comments and item in item.location.comments


@pytest.mark.parametrize("field", ["title", "content"])
@pytest.mark.parametrize("value", [None, "", " \t\n"])
def test_comment_requires_nonblank_text(field, value, location, angler_user):
    fields = {"title": "Dawn", "content": "Carp", field: value}
    assert_rejected(
        Comment, "23502" if value is None else "23514",
        location_id=location.id, user_id=angler_user.id, **fields,
    )


@pytest.mark.parametrize("model, fields", INTERACTIONS)
@pytest.mark.parametrize("key", ["user_id", "location_id"])
@pytest.mark.parametrize("invalid_id", [None, -1])
def test_required_foreign_keys(model, fields, key, invalid_id, location, angler_user):
    ids = {"user_id": angler_user.id, "location_id": location.id, key: invalid_id}
    assert_rejected(model, "23502" if invalid_id is None else "23503", **ids, **fields)


def add_interactions(user, location):
    db.session.add_all([
        Rating(user=user, location=location, score=5),
        Comment(user=user, location=location, title="Dawn", content="Carp"),
        Favorite(user=user, location=location),
    ])
    db.session.commit()


@pytest.mark.parametrize("parent", ["location", "user"])
@pytest.mark.parametrize("mode", ["loaded", "unloaded", "direct"])
def test_parent_deletion(parent, mode, location, angler_user, make_location, author_user, make_user):
    other_location = make_location(author_user)
    other_user = make_user()
    add_interactions(angler_user, location)
    # Share one endpoint with the deleted pair to catch overly broad cascades.
    survivor = (angler_user, other_location) if parent == "location" else (other_user, location)
    add_interactions(*survivor)
    expected = (survivor[0].id, survivor[1].id)
    target = location if parent == "location" else angler_user
    model, key = type(target), target.id
    db.session.remove()

    if mode == "direct":
        db.session.execute(delete(model).where(model.id == key))
    else:
        target = db.session.get(model, key)
        if mode == "loaded":
            assert target.ratings and target.comments and target.favorites
        db.session.delete(target)
    db.session.commit()
    db.session.remove()

    assert db.session.get(model, key) is None
    for interaction in (Rating, Comment, Favorite):
        assert db.session.execute(select(interaction.user_id, interaction.location_id)).all() == [expected]


def test_location_delete_preserves_catch_user_and_species(location, angler_user, fish_species):
    add_interactions(angler_user, location)
    catch = CatchRecord(
        user=angler_user, location=location, fish_species=fish_species,
        weight_kg=Decimal("1.25"), caught_at=utc_now(),
    )
    db.session.add(catch)
    db.session.commit()
    catch_id, user_id, species_id = catch.id, angler_user.id, fish_species.id
    db.session.delete(location)
    db.session.commit()
    db.session.remove()

    stored = db.session.get(CatchRecord, catch_id)
    assert stored.location_id is None
    assert stored.user == db.session.get(User, user_id)
    assert stored.fish_species == db.session.get(FishSpecies, species_id)


def test_location_owner_deletion_still_restricted(location, author_user):
    add_interactions(author_user, location)
    with pytest.raises(IntegrityError) as error:
        db.session.execute(delete(User).where(User.id == author_user.id))
    db.session.rollback()
    assert error.value.orig.diag.constraint_name == "fk_fishing_locations_author_id_users"
    assert location.author == author_user
    assert author_user.ratings and author_user.comments and author_user.favorites


@pytest.mark.parametrize("model, fields", INTERACTIONS)
def test_interaction_deletion_preserves_parents(model, fields, location, angler_user):
    user_id, location_id = angler_user.id, location.id
    item = model(user=angler_user, location=location, **fields)
    db.session.add(item)
    db.session.commit()
    db.session.delete(item)
    db.session.commit()
    db.session.remove()

    assert db.session.scalar(select(model)) is None
    assert db.session.get(User, user_id) is not None
    assert db.session.get(FishingLocation, location_id) is not None
