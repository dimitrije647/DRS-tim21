"""Standard JSON response helpers (see docs/API.md)."""

from typing import Any

from flask import jsonify

from app.utils.time import to_iso, utc_now


def utc_now_iso() -> str:
    return to_iso(utc_now())


def success_response(data: Any = None, status: int = 200, meta: dict | None = None):
    """{"data": ..., "meta": {...}} — meta is used for pagination."""
    body: dict[str, Any] = {"data": data}
    if meta:
        body["meta"] = meta
    return jsonify(body), status


def no_content_response():
    """204 No Content (e.g. after DELETE or idempotent PUT/DELETE toggles)."""
    return "", 204


def error_response(code: str, message: str, status: int, details: Any = None):
    """{"error": {"code": ..., "message": ..., "details": ...}}"""
    error: dict[str, Any] = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return jsonify({"error": error}), status


def health_response(
    service: str,
    *,
    ok: bool,
    details: dict | None = None,
    error_code: str | None = None,
    message: str | None = None,
):
    """Health checks return 200 when healthy and 503 when a dependency is unavailable."""
    body: dict[str, Any] = {
        "status": "ok" if ok else "error",
        "service": service,
        "timestamp": utc_now_iso(),
    }
    if details:
        body["details"] = details
    if not ok:
        body["error"] = {"code": error_code or "DEPENDENCY_UNAVAILABLE", "message": message or ""}
    return jsonify(body), 200 if ok else 503
