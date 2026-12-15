"""Redis key naming convention: ``<namespace>:<part>:<part>...`` (docs/REDIS.md).

    redis_key("weather", "forecast", location_id)   -> "weather:forecast:7"
    redis_key("auth", "blocklist", jti)              -> "auth:blocklist:<jti>"

Each namespace has one owner, who is responsible for its TTLs and invalidation.
"""

NAMESPACES = {
    "auth": "Luka",
    "users": "Luka",
    "locations": "Milos",
    "authors": "Milos",
    "catches": "Dusan",
    "stats": "Dusan",
    "reports": "Dusan",
    "weather": "Dimitrije",
}


def redis_key(namespace: str, *parts: object) -> str:
    if namespace not in NAMESPACES:
        raise ValueError(f"Unknown Redis namespace {namespace!r}. Add it to NAMESPACES first.")
    if not parts:
        raise ValueError("A Redis key needs at least one part after the namespace.")
    cleaned = []
    for part in parts:
        value = str(part)
        if not value or any(char.isspace() for char in value) or ":" in value:
            raise ValueError(f"Invalid Redis key part {value!r} (empty, whitespace or ':').")
        cleaned.append(value)
    return ":".join([namespace, *cleaned])
