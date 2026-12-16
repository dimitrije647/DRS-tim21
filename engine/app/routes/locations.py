"""Public fishing location endpoints."""

from flask import Blueprint, request

from app.schemas.location import serialize_location
from app.services import location_service
from app.utils.responses import success_response

bp = Blueprint("locations", __name__, url_prefix="/api/locations")


@bp.get("")
def list_locations():
    locations, meta = location_service.list_locations(request.args)
    return success_response([serialize_location(location) for location in locations], meta=meta)


@bp.get("/<int:location_id>")
def get_location(location_id: int):
    location = location_service.get_location(location_id)
    return success_response(serialize_location(location))
