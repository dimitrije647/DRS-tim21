"""Location rating and comment endpoints."""

from flask import Blueprint

from app.schemas.comment import serialize_comment
from app.schemas.rating import serialize_rating
from app.services import comment_service, rating_service
from app.utils.auth import get_current_user, login_required
from app.utils.responses import no_content_response, success_response
from app.utils.validation import get_json_object

bp = Blueprint("interactions", __name__, url_prefix="/api")


@bp.get("/locations/<int:location_id>/ratings")
def list_ratings(location_id: int):
    ratings, meta = rating_service.list_ratings(location_id)
    return success_response([serialize_rating(rating) for rating in ratings], meta=meta)


@bp.get("/locations/<int:location_id>/ratings/me")
@login_required
def get_my_rating(location_id: int):
    rating = rating_service.get_my_rating(location_id, get_current_user().id)
    return success_response(serialize_rating(rating) if rating is not None else None)


@bp.put("/locations/<int:location_id>/ratings/me")
@login_required
def rate_location(location_id: int):
    saved = rating_service.save_rating(location_id, get_current_user().id, get_json_object())
    return success_response(saved)


@bp.delete("/locations/<int:location_id>/ratings/me")
@login_required
def delete_my_rating(location_id: int):
    rating_service.delete_rating(location_id, get_current_user().id)
    return no_content_response()


@bp.get("/locations/<int:location_id>/comments")
def list_comments(location_id: int):
    comments, meta = comment_service.list_comments(location_id)
    return success_response([serialize_comment(item) for item in comments], meta=meta)


@bp.post("/locations/<int:location_id>/comments")
@login_required
def create_comment(location_id: int):
    saved = comment_service.create_comment(location_id, get_current_user().id, get_json_object())
    return success_response(saved, status=201)


@bp.patch("/comments/<int:comment_id>")
@login_required
def update_comment(comment_id: int):
    return success_response(comment_service.update_comment(comment_id, get_json_object()))


@bp.delete("/comments/<int:comment_id>")
@login_required
def delete_comment(comment_id: int):
    comment_service.delete_comment(comment_id)
    return no_content_response()
