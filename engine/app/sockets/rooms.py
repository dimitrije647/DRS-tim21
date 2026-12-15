"""Socket.IO room names (docs/WEBSOCKET.md). Always use these helpers."""

ADMINS_ROOM = "admins"


def user_room(user_id: int) -> str:
    """Private room of one user; every authenticated connection of that user joins it."""
    return f"user:{user_id}"


def location_room(location_id: int) -> str:
    """Followers of a location who subscribed with `location:subscribe`."""
    return f"location:{location_id}"
