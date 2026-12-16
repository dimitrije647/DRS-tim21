"""Public fish species listing."""

from flask import Blueprint

from app.schemas.location import serialize_fish_species
from app.services import fish_species_service
from app.utils.responses import success_response

bp = Blueprint("fish_species", __name__, url_prefix="/api/fish-species")


@bp.get("")
def list_fish_species():
    species = fish_species_service.list_fish_species()
    return success_response([serialize_fish_species(item) for item in species])
