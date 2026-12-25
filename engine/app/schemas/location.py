"""Location and fish species serialisation — matches `FishingLocation` / `FishSpecies`
in client/src/types/location.ts and docs/openapi.yaml."""

from typing import Any

from app.models.location import FishingLocation, FishSpecies
from app.schemas.user import serialize_public_user
from app.utils.time import to_iso


def serialize_fish_species(species: FishSpecies) -> dict[str, Any]:
    return {
        "id": species.id,
        "name": species.name,
        "scientific_name": species.scientific_name,
    }


def serialize_location(
    location: FishingLocation, summary: tuple[float, int] | None = None
) -> dict[str, Any]:
    """A missing aggregate row means the location has no ratings."""
    average, count = summary or (None, 0)
    return {
        "id": location.id,
        "author": serialize_public_user(location.author),
        "name": location.name,
        "description": location.description,
        "latitude": float(location.latitude),
        "longitude": float(location.longitude),
        "water_type": location.water_type.value,
        "fish_species": [serialize_fish_species(species) for species in location.fish_species],
        "recommended_season": location.recommended_season.value,
        "recommended_time_of_day": location.recommended_time_of_day.value,
        "recommended_duration_hours": float(location.recommended_duration_hours),
        "difficulty": location.difficulty.value,
        "recommended_anglers": location.recommended_anglers,
        "equipment_and_bait": location.equipment_and_bait,
        "fishing_technique": location.fishing_technique,
        "image_url": location.image_url,
        "tags": list(location.tags),
        "average_rating": average,
        "rating_count": count,
        "created_at": to_iso(location.created_at),
        "updated_at": to_iso(location.updated_at),
    }
