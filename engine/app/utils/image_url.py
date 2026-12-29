"""Syntactic validation for optional location and comment image references."""

import re
from ipaddress import IPv4Address, IPv6Address
from unicodedata import category
from urllib.parse import unquote, urlsplit


def _valid_host(host: str) -> bool:
    # Check the decoded host only. Keep the submitted reference for storage.
    decoded = unquote(host, errors="strict")
    # Check labels before IDNA can discard joiners or encode a leading mark.
    if "\u200c" in decoded or "\u200d" in decoded:
        return False
    for label in re.split(r"[.\u3002\uff0e\uff61]", decoded):
        if label and category(label[0]).startswith("M"):
            return False
    name = decoded.encode("idna").decode("ascii").removesuffix(".")
    labels = name.split(".")
    if len(name) > 253:
        return False
    # Browsers interpret numeric endings as IPv4, including ambiguous short forms.
    if re.fullmatch(r"[0-9]+|0[xX][0-9a-fA-F]*", labels[-1]):
        IPv4Address(name)
        return True
    for label in labels:
        if not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", label):
            return False
        if label.lower().startswith("xn--"):
            label.lower().encode("ascii").decode("idna")
    return True


def _valid_url(value: str) -> bool:
    # urlsplit silently removes some control characters, so check the raw text first.
    if re.search(r'[\s\x00-\x1f\x7f-\x9f\\<>"{}|^`]|%(?![0-9a-fA-F]{2})', value):
        return False
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.hostname or "@" in parts.netloc:
        return False
    if parts.netloc.endswith(":") or parts.port == 0:
        return False
    if "[" in parts.netloc:
        if not re.fullmatch(r"\[[0-9a-fA-F:.]+\](?::[0-9]+)?", parts.netloc):
            return False
        IPv6Address(parts.hostname)
        return True
    return _valid_host(parts.hostname)


def parse_image_url(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Must be a valid string.")
    value = value.strip()
    if not value:
        return None
    if len(value) > 500:
        raise ValueError("Must be at most 500 characters long.")
    try:
        value.encode("utf-8")
        if _valid_url(value):
            return value
    except ValueError:
        # URL, port, IP and Unicode parsing errors share the public field error.
        pass
    raise ValueError("Enter a valid absolute HTTP or HTTPS image URL without credentials.")
