"""Public fishing location catches endpoint."""

from flask import Blueprint

from app.schemas.catch import serialize_record_catch
from app.services.location_catch_service import (
    list_location_catches,
)
from app.utils.responses import success_response


bp = Blueprint(
    "location_catches",
    __name__,
    url_prefix="/api/locations",
)


@bp.get("/<int:location_id>/catches")
def get_location_catches(location_id: int):

    catches, meta = list_location_catches(location_id)

    data = [
        {
            **serialize_record_catch(catch),
            "image_url": catch.image_url,
        }
        for catch in catches
    ]

    return success_response(data, meta=meta)