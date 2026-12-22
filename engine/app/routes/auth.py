"""Authentication endpoints (Luka): registration, login and logout."""

from flask import Blueprint
from flask_jwt_extended import get_jwt

from app.schemas.user import serialize_user
from app.services import auth_service
from app.utils.auth import login_required
from app.utils.responses import no_content_response, success_response
from app.utils.validation import get_json_object

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@bp.post("/register")
def register():
    user = auth_service.register_user(get_json_object())
    return success_response(serialize_user(user), status=201)


@bp.post("/login")
def login():
    result = auth_service.login(get_json_object())
    return success_response({**result, "user": serialize_user(result["user"])})


@bp.post("/logout")
@login_required
def logout():
    auth_service.logout(get_jwt())
    return no_content_response()
