"""Public author leaderboard on isolated PostgreSQL."""

from datetime import timedelta

import pytest
from sqlalchemy import event

from app.extensions import db
from app.models.catch import CatchRecord
from app.models.enums import UserRole
from app.models.interactions import Comment, Favorite, Rating
from app.services import author_service, location_service, rating_service
from app.utils.time import utc_now

URL = "/api/authors/top"
PUBLIC = {"id", "first_name", "last_name", "role", "profile_image_url"}


def top(client, suffix="", **kwargs):
    response = client.get(URL + suffix, **kwargs)
    assert response.status_code == 200
    assert set(response.json) == {"data"}
    return response.json["data"]


def ids(items):
    return [item["id"] for item in items]


def measured(client, suffix=""):
    db.session.expire_all()
    statements = []

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(db.engine, "before_cursor_execute", record)
    try:
        response = client.get(URL + suffix)
    finally:
        event.remove(db.engine, "before_cursor_execute", record)
    return response, len(statements)


def catch(user_id, location_id, species_id, weight, when=None):
    entry = CatchRecord(
        user_id=user_id, location_id=location_id, fish_species_id=species_id,
        weight_kg=weight, caught_at=when or utc_now(), notes="private", image_url="private.jpg",
    )
    db.session.add(entry)
    db.session.flush()
    return entry


@pytest.mark.parametrize("raw", [
    "", "0", "000", "-1", "51", "1.5", "abc", "%20", "１", "1&limit=1", "1&limit=2",
    pytest.param("9" * 5000, id="oversized"),
])
def test_invalid_limit(client, database, raw):
    response, queries = measured(client, "?limit=" + raw)
    assert queries == 0
    assert response.status_code == 400
    assert response.json["error"]["code"] == "VALIDATION_ERROR"
    assert "limit" in response.json["error"]["details"]


def test_eligibility_and_routes(client, author_user, admin_user, angler_user, make_location):
    response, queries = measured(client)
    assert queries == 1 and response.status_code == 200 and response.json == {"data": []}
    path = f"/api/authors/{author_user.id}"
    assert client.get(path).json["data"]["location_count"] == 0
    for suffix in ("abc", "0", "top/locations"):
        assert client.get("/api/authors/" + suffix).status_code == 404
    invalid = make_location(angler_user)
    rating_service.save_rating(invalid.id, author_user.id, {"score": 5})
    assert top(client) == []
    make_location(author_user)
    make_location(admin_user)
    assert ids(top(client)) == sorted([admin_user.id, author_user.id])
    make_location(admin_user)
    response, queries = measured(client, "?limit=50")
    assert queries == 2
    assert ids(response.json["data"]) == [admin_user.id, author_user.id]
    assert all(a["average_rating"] is None and a["rating_count"] == 0
               and a["largest_catch"] is None for a in response.json["data"])
    page = client.get(f"/api/authors/{admin_user.id}/locations?page=2&per_page=1").json
    assert len(page["data"]) == 1 and page["meta"]["total"] == 2


def test_global_limits_and_queries(client, make_user, make_location, angler_user, fish_species):
    authors = []
    winners = {}
    for _ in range(51):
        author = make_user(UserRole.AUTHOR)
        loc = make_location(author)
        authors.append(author.id)
        angler = make_user(UserRole.ANGLER)
        winner = catch(angler.id, loc.id, fish_species.id, 2)
        winners[author.id] = (winner.id, angler.id)
    db.session.commit()
    rating_service.save_rating(loc.id, angler_user.id, {"score": 1})
    expected = [authors[-1], *authors[:-1]]
    assert ids(top(client, "?page=3&sort=name")) == expected[:10]
    assert ids(top(client, "?limit=0005")) == expected[:5]
    assert [user.id for user, _ in author_service.ranked_authors(5)] == expected[:5]
    for limit in (1, 5, 50):
        response, queries = measured(client, f"?limit={limit}")
        assert queries == 2 and response.status_code == 200
        items = response.json["data"]
        assert ids(items) == expected[:limit]
        for item in items:
            record = item["largest_catch"]
            assert set(record["angler"]) == PUBLIC
            assert (record["catch_id"], record["angler"]["id"]) == winners[item["id"]]


def test_ranking_and_ties(client, make_user, make_location):
    voters = [make_user().id for _ in range(4)]

    def publisher(scores, extra=0):
        author = make_user(UserRole.AUTHOR)
        loc = make_location(author)
        for _ in range(extra):
            make_location(author)
        db.session.add_all([
            Rating(user_id=voter, location_id=loc.id, score=score)
            for voter, score in zip(voters, scores)
        ])
        db.session.commit()
        return author.id

    first = publisher([4, 4])
    second = publisher([4, 4])
    more_locations = publisher([4, 4], extra=1)
    more_ratings = publisher([4, 4, 4])
    many = publisher([5, 5, 5, 4])
    best = publisher([5])
    expected = [best, many, more_ratings, more_locations, first, second]
    assert ids(top(client)) == ids(top(client)) == expected


def test_rank_before_rounding(client, author_user, admin_user, angler_user, make_location):
    # 4 + 1/14 beats 4 + 1/15 even though both display 4.07.
    for author, count in [(author_user, 15), (admin_user, 14)]:
        for i in range(count):
            loc = make_location(author)
            db.session.add(Rating(location_id=loc.id, user_id=angler_user.id, score=5 if i == 0 else 4))
        db.session.commit()
    items = top(client)
    assert [(a["average_rating"], a["rating_count"]) for a in items] == [(4.07, 14), (4.07, 15)]


def test_public_profiles_and_catches(
    client, author_user, admin_user, angler_user, fish_species, make_user, make_location, auth_headers,
):
    a = make_location(author_user).id
    b = make_location(author_user).id
    make_location(author_user)
    other = make_location(admin_user).id
    voter = angler_user.id
    for user_id in [voter, make_user().id, make_user().id]:
        rating_service.save_rating(a, user_id, {"score": 5})
    rating_service.save_rating(b, voter, {"score": 1})
    rating_service.save_rating(other, voter, {"score": 4})
    before = top(client)
    assert ids(before) == [author_user.id, admin_user.id]
    now = utc_now()
    species = fish_species.id
    catch(voter, None, species, 100)
    later = catch(voter, a, species, 9, now + timedelta(days=1))
    winner = catch(voter, b, species, 9, now)
    tied = catch(voter, a, species, 9, now)
    runner_up = catch(voter, other, species, 20)
    db.session.add_all([
        Favorite(user_id=voter, location_id=other),
        Comment(user_id=voter, location_id=other, title="Trip", content="Great"),
    ])
    db.session.commit()
    items = top(client)
    assert ids(items) == ids(before)
    for user in (angler_user, author_user, admin_user):
        assert top(client, headers=auth_headers(user)) == items
    for item in items:
        assert set(item) == PUBLIC | {
            "created_at", "location_count", "rating_count", "average_rating", "largest_catch",
        }
        assert item == client.get(f"/api/authors/{item['id']}").json["data"]
        record = item["largest_catch"]
        assert set(record["angler"]) == PUBLIC and record["angler"]["id"] == voter
        assert "notes" not in record and "image_url" not in record
    first = items[0]
    assert (first["location_count"], first["rating_count"], first["average_rating"]) == (3, 4, 4)
    assert first["largest_catch"]["catch_id"] == winner.id
    assert items[1]["largest_catch"]["catch_id"] == runner_up.id
    later.weight_kg = 10
    db.session.commit()
    assert top(client)[0]["largest_catch"]["catch_id"] == later.id
    db.session.delete(later)
    db.session.delete(winner)
    db.session.commit()
    assert top(client)[0]["largest_catch"]["catch_id"] == tied.id


def test_mutations(client, author_user, admin_user, angler_user, make_location):
    first = make_location(author_user)
    other = make_location(admin_user)
    voter = angler_user.id
    rating_service.save_rating(other.id, author_user.id, {"score": 3})
    rating_service.save_rating(first.id, voter, {"score": 5})
    assert ids(top(client)) == [author_user.id, admin_user.id]
    rating_service.save_rating(first.id, voter, {"score": 2})
    last = top(client)[1]
    assert last["id"] == author_user.id and last["rating_count"] == 1
    rating_service.delete_rating(first.id, voter)
    assert top(client)[1]["average_rating"] is None
    rating_service.save_rating(first.id, voter, {"score": 5})
    db.session.delete(angler_user)
    db.session.commit()
    assert top(client)[1]["rating_count"] == 0
    extra = make_location(author_user)
    assert top(client)[1]["location_count"] == 2
    location_service.delete_location(extra)
    assert top(client)[1]["location_count"] == 1
    location_service.delete_location(first)
    assert ids(top(client)) == [admin_user.id]
