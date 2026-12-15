"""JWT identity convention, current-user resolution and authorization helpers."""

from datetime import timedelta

import pytest
from flask_jwt_extended import decode_token

from app.extensions import db
from app.models.enums import UserRole
from app.models.location import FishingLocation
from app.utils.auth import (
    create_access_token_for,
    ensure_owner,
    ensure_owner_or_admin,
    get_current_user,
    get_current_user_optional,
    get_or_404,
    login_required,
    resolve_user_from_token,
    roles_required,
)
from app.utils.responses import success_response
from tests.conftest import requires_postgres

pytestmark = requires_postgres


@pytest.fixture
def protected_app(app):
    """Test-only routes exercising the helpers (never part of the real API)."""

    @app.get("/api/_test/me")
    @login_required
    def me():
        return success_response({"id": get_current_user().id})

    @app.get("/api/_test/optional")
    def optional():
        user = get_current_user_optional()
        return success_response({"id": user.id if user else None})

    @app.get("/api/_test/authors-only")
    @roles_required(UserRole.AUTHOR, UserRole.ADMIN)
    def authors_only():
        return success_response({"ok": True})

    @app.get("/api/_test/admins-only")
    @roles_required(UserRole.ADMIN)
    def admins_only():
        return success_response({"ok": True})

    @app.patch("/api/_test/locations/<int:location_id>")
    @login_required
    def edit_location(location_id):
        location = get_or_404(FishingLocation, location_id, "Fishing location not found.")
        ensure_owner_or_admin(location.author_id)
        return success_response({"id": location.id})

    @app.patch("/api/_test/strict/<int:location_id>")
    @login_required
    def strict(location_id):
        location = get_or_404(FishingLocation, location_id)
        ensure_owner(location.author_id)
        return success_response({"id": location.id})

    return app


@pytest.fixture
def protected_client(protected_app):
    return protected_app.test_client()


def test_token_follows_identity_convention(author_user):
    token = create_access_token_for(author_user)
    payload = decode_token(token)

    assert payload["sub"] == str(author_user.id)
    assert payload["role"] == "AUTHOR"
    assert payload["type"] == "access"


def test_missing_token_returns_401(protected_client):
    response = protected_client.get("/api/_test/me")

    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "AUTHORIZATION_REQUIRED"


def test_current_user_is_resolved_from_token(protected_client, angler_user, auth_headers):
    response = protected_client.get("/api/_test/me", headers=auth_headers(angler_user))

    assert response.status_code == 200
    assert response.get_json() == {"data": {"id": angler_user.id}}


def test_optional_user_on_public_endpoint(protected_client, angler_user, auth_headers):
    anonymous = protected_client.get("/api/_test/optional").get_json()
    signed_in = protected_client.get(
        "/api/_test/optional", headers=auth_headers(angler_user)
    ).get_json()

    assert anonymous == {"data": {"id": None}}
    assert signed_in == {"data": {"id": angler_user.id}}


def test_invalid_token_returns_401(protected_client):
    response = protected_client.get("/api/_test/me", headers={"Authorization": "Bearer nonsense"})

    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "INVALID_TOKEN"


def test_expired_token_returns_401(protected_client, angler_user, auth_headers):
    headers = auth_headers(angler_user, expires_delta=timedelta(seconds=-1))

    response = protected_client.get("/api/_test/me", headers=headers)

    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "TOKEN_EXPIRED"


def test_token_of_deleted_user_is_rejected(protected_client, make_user, auth_headers):
    user = make_user()
    headers = auth_headers(user)
    db.session.delete(user)
    db.session.commit()

    response = protected_client.get("/api/_test/me", headers=headers)

    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "INVALID_TOKEN"


@pytest.mark.parametrize(
    ("role", "expected"),
    [(UserRole.ANGLER, 403), (UserRole.AUTHOR, 200), (UserRole.ADMIN, 200)],
)
def test_roles_required(protected_client, make_user, auth_headers, role, expected):
    response = protected_client.get("/api/_test/authors-only", headers=auth_headers(make_user(role)))

    assert response.status_code == expected
    if expected == 403:
        assert response.get_json()["error"]["code"] == "FORBIDDEN"


def test_roles_are_not_hierarchical(protected_client, author_user, auth_headers):
    response = protected_client.get("/api/_test/admins-only", headers=auth_headers(author_user))

    assert response.status_code == 403


def test_role_is_read_from_database_not_token(protected_client, angler_user, auth_headers):
    headers = auth_headers(angler_user)  # token says ANGLER
    angler_user.role = UserRole.AUTHOR  # e.g. verification request approved
    db.session.commit()

    response = protected_client.get("/api/_test/authors-only", headers=headers)

    assert response.status_code == 200


def test_ownership_owner_admin_and_others(
    protected_client, location, author_user, make_user, admin_user, auth_headers
):
    url = f"/api/_test/locations/{location.id}"
    other_author = make_user(UserRole.AUTHOR)

    assert protected_client.patch(url, headers=auth_headers(author_user)).status_code == 200
    assert protected_client.patch(url, headers=auth_headers(admin_user)).status_code == 200
    denied = protected_client.patch(url, headers=auth_headers(other_author))
    assert denied.status_code == 403
    assert denied.get_json()["error"]["code"] == "FORBIDDEN"


def test_strict_ownership_excludes_admins(protected_client, location, admin_user, author_user, auth_headers):
    url = f"/api/_test/strict/{location.id}"

    assert protected_client.patch(url, headers=auth_headers(author_user)).status_code == 200
    assert protected_client.patch(url, headers=auth_headers(admin_user)).status_code == 403


def test_get_or_404(protected_client, admin_user, auth_headers):
    response = protected_client.patch("/api/_test/locations/999", headers=auth_headers(admin_user))

    assert response.status_code == 404
    assert response.get_json()["error"] == {
        "code": "NOT_FOUND",
        "message": "Fishing location not found.",
    }


def test_resolve_user_from_token(app, angler_user):
    good = create_access_token_for(angler_user)
    expired = create_access_token_for(angler_user, expires_delta=timedelta(seconds=-1))

    assert resolve_user_from_token(good) == angler_user
    assert resolve_user_from_token(expired) is None
    assert resolve_user_from_token("not-a-jwt") is None
