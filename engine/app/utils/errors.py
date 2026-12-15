"""Shared exceptions and error handlers.

Raise an ``ApiError`` subclass anywhere in a request (route, service, helper);
it becomes the standard JSON error response (docs/API.md):

    raise NotFoundError("Fishing location not found.")
    raise ValidationError(details={"latitude": ["Must be between -90 and 90."]})
"""

from typing import Any

from flask import Flask
from flask_jwt_extended import JWTManager
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException

from app.extensions import db
from app.utils.responses import error_response


class ApiError(Exception):
    status = 400
    code = "BAD_REQUEST"
    message = "The request could not be processed."

    def __init__(
        self,
        message: str | None = None,
        *,
        details: Any = None,
        code: str | None = None,
        status: int | None = None,
    ) -> None:
        super().__init__(message or self.message)
        self.message = message or self.message
        self.details = details
        if code:
            self.code = code
        if status:
            self.status = status


class ValidationError(ApiError):
    status = 400
    code = "VALIDATION_ERROR"
    message = "The submitted data is invalid."


class UnauthorizedError(ApiError):
    status = 401
    code = "AUTHORIZATION_REQUIRED"
    message = "Authentication is required."


class ForbiddenError(ApiError):
    status = 403
    code = "FORBIDDEN"
    message = "You do not have permission to perform this action."


class NotFoundError(ApiError):
    status = 404
    code = "NOT_FOUND"
    message = "The requested resource was not found."


class ConflictError(ApiError):
    status = 409
    code = "CONFLICT"
    message = "The request conflicts with existing data."


def _code_from_name(name: str) -> str:
    return name.upper().replace(" ", "_").replace("'", "")


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(ApiError)
    def handle_api_error(exc: ApiError):
        return error_response(exc.code, exc.message, exc.status, exc.details)

    @app.errorhandler(IntegrityError)
    def handle_integrity_error(exc: IntegrityError):
        # A unique/foreign-key/check constraint rejected the change. Services should
        # validate first; this is the safety net. Never expose the SQL to the client.
        db.session.rollback()
        app.logger.warning("Integrity error: %s", exc.orig)
        return error_response(ConflictError.code, ConflictError.message, ConflictError.status)

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc: HTTPException):
        return error_response(
            _code_from_name(exc.name), exc.description or exc.name, exc.code or 500
        )

    @app.errorhandler(Exception)
    def handle_unexpected_exception(exc: Exception):
        app.logger.exception("Unhandled exception: %s", exc)
        return error_response("INTERNAL_SERVER_ERROR", "An unexpected error occurred.", 500)


def register_jwt_handlers(jwt: JWTManager) -> None:
    """JWT failures use the same error format. Token blacklisting is added with auth."""

    @jwt.unauthorized_loader
    def missing_token(reason: str):
        return error_response("AUTHORIZATION_REQUIRED", reason, 401)

    @jwt.invalid_token_loader
    def invalid_token(reason: str):
        return error_response("INVALID_TOKEN", reason, 401)

    @jwt.expired_token_loader
    def expired_token(_header: dict, _payload: dict):
        return error_response("TOKEN_EXPIRED", "The access token has expired.", 401)

    @jwt.revoked_token_loader
    def revoked_token(_header: dict, _payload: dict):
        return error_response("TOKEN_REVOKED", "The access token has been revoked.", 401)

    @jwt.user_lookup_error_loader
    def unknown_user(_header: dict, _payload: dict):
        return error_response("INVALID_TOKEN", "The user of this token no longer exists.", 401)
