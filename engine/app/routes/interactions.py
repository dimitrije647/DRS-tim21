"""Location rating endpoints."""

from flask import Blueprint

from app.schemas.rating import serialize_rating
from app.services import rating_service
from app.utils.auth import get_current_user, login_required
from app.utils.responses import no_content_response, success_response
from app.utils.validation import get_json_object

bp = Blueprint("interactions", __name__, url_prefix="/api/locations")


@bp.get("/<int:location_id>/ratings")
def list_ratings(location_id: int):
    ratings, meta = rating_service.list_ratings(location_id)
    return success_response([serialize_rating(rating) for rating in ratings], meta=meta)


@bp.get("/<int:location_id>/ratings/me")
@login_required
def get_my_rating(location_id: int):
    rating = rating_service.get_my_rating(location_id, get_current_user().id)
    return success_response(serialize_rating(rating) if rating is not None else None)


@bp.put("/<int:location_id>/ratings/me")
@login_required
def rate_location(location_id: int):
    saved = rating_service.save_rating(location_id, get_current_user().id, get_json_object())
    return success_response(saved)


@bp.delete("/<int:location_id>/ratings/me")
@login_required
def delete_my_rating(location_id: int):
    rating_service.delete_rating(location_id, get_current_user().id)
    return no_content_response()
