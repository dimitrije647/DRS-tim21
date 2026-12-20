"""Catch diary endpoints."""

from flask import Blueprint, request
from app.schemas.catch import (
    serialize_catch,
    serialize_record_catch,
)
from app.services import catch_service
from app.utils.auth import (
    ensure_owner_or_admin,
    get_current_user,
    login_required,
)
from app.utils.responses import (
    no_content_response,
    success_response,
)
from app.utils.validation import get_json_object


bp = Blueprint(
    "catches",
    __name__,
    url_prefix="/api/catches",
)


@bp.post("")
@login_required
def create_catch():

    catch = catch_service.create_catch(
        get_current_user(),
        get_json_object(),
    )

    return success_response(
        serialize_catch(catch),
        status=201,
    )


@bp.get("")
@login_required
def list_catches():

    catches, meta = catch_service.list_catches(
        get_current_user(),
        request.args,
    )

    return success_response(
        [serialize_catch(catch) for catch in catches],
        meta=meta,
    )


@bp.get("/<int:catch_id>")
@login_required
def get_catch(catch_id: int):

    catch = catch_service.get_catch(catch_id)

    user = get_current_user()

    ensure_owner_or_admin(catch.user_id, user)

    return success_response(
        serialize_catch(
            catch,
            include_notes=catch.user_id == user.id,
        )
    )


@bp.patch("/<int:catch_id>")
@login_required
def update_catch(catch_id: int):

    catch = catch_service.get_catch(catch_id)

    user = get_current_user()

    ensure_owner_or_admin(catch.user_id, user)

    catch = catch_service.update_catch(
        catch,
        get_json_object(),
    )

    return success_response(
        serialize_catch(
            catch,
            include_notes=catch.user_id == user.id,
        )
    )


@bp.delete("/<int:catch_id>")
@login_required
def delete_catch(catch_id: int):

    catch = catch_service.get_catch(catch_id)

    ensure_owner_or_admin(catch.user_id)

    catch_service.delete_catch(catch)

    return no_content_response()

@bp.get("/records")
def list_record_catches():

    records = catch_service.list_record_catches(
        request.args
    )

    return success_response(
        [serialize_record_catch(catch) for catch in records]
    )