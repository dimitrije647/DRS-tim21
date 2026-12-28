"""Public author profiles and published locations."""

from flask import Blueprint, request

from app.schemas.author import serialize_author_profile
from app.schemas.location import serialize_location
from app.services import author_service, location_service
from app.services.rating_service import rating_summaries
from app.utils.responses import success_response

bp = Blueprint("authors", __name__, url_prefix="/api/authors")


@bp.get("/top")
def list_top_authors():
    authors = author_service.list_top_authors(request.args)
    return success_response([
        serialize_author_profile(author, stats, catch) for author, stats, catch in authors
    ])


@bp.get("/<user_id>")
def get_author_profile(user_id: str):
    author = author_service.get_author(user_id)
    stats = author_service.author_statistics(author.id)
    catch = author_service.largest_catch(author.id) if stats.location_count else None
    return success_response(serialize_author_profile(author, stats, catch))


@bp.get("/<user_id>/locations")
def list_author_locations(user_id: str):
    author = author_service.get_author(user_id)
    # Only paginate() reads query parameters. The path alone determines ownership.
    locations, meta = location_service.list_locations({
        "author_id": str(author.id), "sort": "-created_at",
    })
    summaries = rating_summaries([location.id for location in locations])
    return success_response(
        [serialize_location(location, summaries.get(location.id)) for location in locations],
        meta=meta,
    )
