"""Fishing location endpoints."""

from flask import Blueprint, request

from app.models.enums import UserRole
from app.models.location import FishingLocation
from app.schemas.location import serialize_location
from app.services import location_service
from app.services.rating_service import rating_summaries
from app.utils.auth import ensure_owner, get_current_user, login_required, roles_required
from app.utils.responses import no_content_response, success_response
from app.utils.validation import get_json_object

bp = Blueprint("locations", __name__, url_prefix="/api/locations")


def _location_response(location: FishingLocation):
    summary = rating_summaries([location.id]).get(location.id)
    return success_response(serialize_location(location, summary))


@bp.post("")
@roles_required(UserRole.AUTHOR)
def create_location():
    location = location_service.create_location(get_current_user(), get_json_object())
    return success_response(serialize_location(location), status=201)


@bp.get("")
def list_locations():
    locations, meta = location_service.list_locations(request.args)
    summaries = rating_summaries([location.id for location in locations])
    return success_response(
        [serialize_location(location, summaries.get(location.id)) for location in locations],
        meta=meta,
    )


@bp.get("/popular")
def list_popular_locations():
    ranked = location_service.list_popular_locations(request.args)
    return success_response([serialize_location(location, summary) for location, summary in ranked])


@bp.get("/<int:location_id>")
def get_location(location_id: int):
    location = location_service.get_location(location_id)
    return _location_response(location)


@bp.patch("/<int:location_id>")
@login_required
def update_location(location_id: int):
    location = location_service.get_location(location_id)
    ensure_owner(location.author_id)
    location_service.update_location(location, get_json_object())
    return _location_response(location)


@bp.delete("/<int:location_id>")
@login_required
def delete_location(location_id: int):
    location = location_service.get_location(location_id)
    ensure_owner(location.author_id)
    location_service.delete_location(location)
    return no_content_response()
