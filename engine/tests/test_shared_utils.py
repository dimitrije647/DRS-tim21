"""Shared response, error, validation, pagination, serialisation and Redis key helpers."""

import pytest
from sqlalchemy import select

from app.models.enums import WaterType
from app.models.user import User
from app.schemas.location import serialize_location
from app.schemas.user import serialize_public_user, serialize_user
from app.utils.errors import ConflictError, NotFoundError
from app.utils.pagination import paginate
from app.utils.redis_keys import redis_key
from app.utils.responses import success_response
from app.utils.validation import get_json_object, parse_enum, require_fields
from tests.conftest import requires_postgres


@pytest.fixture
def utils_client(app):
    @app.post("/api/_test/validate")
    def validate():
        data = get_json_object()
        require_fields(data, "name", "water_type")
        return success_response({"water_type": parse_enum(WaterType, data["water_type"], "water_type")})

    @app.get("/api/_test/conflict")
    def conflict():
        raise ConflictError("Already favourited.", details={"location_id": 3})

    @app.get("/api/_test/missing")
    def missing():
        raise NotFoundError()

    @app.get("/api/_test/users")
    def users():
        items, meta = paginate(select(User).order_by(User.id))
        return success_response([user.id for user in items], meta=meta)

    return app.test_client()


def test_api_error_uses_standard_format(utils_client):
    response = utils_client.get("/api/_test/conflict")

    assert response.status_code == 409
    assert response.get_json() == {
        "error": {"code": "CONFLICT", "message": "Already favourited.", "details": {"location_id": 3}}
    }
    assert utils_client.get("/api/_test/missing").get_json()["error"]["code"] == "NOT_FOUND"


def test_validation_requires_json_object(utils_client):
    response = utils_client.post("/api/_test/validate", data="not json")

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "VALIDATION_ERROR"


def test_validation_reports_every_missing_field(utils_client):
    response = utils_client.post("/api/_test/validate", json={"name": "  "})

    assert response.status_code == 400
    assert response.get_json()["error"]["details"] == {
        "name": ["This field is required."],
        "water_type": ["This field is required."],
    }


def test_enum_validation(utils_client):
    ok = utils_client.post("/api/_test/validate", json={"name": "x", "water_type": "LAKE"})
    bad = utils_client.post("/api/_test/validate", json={"name": "x", "water_type": "OCEAN"})

    assert ok.get_json() == {"data": {"water_type": "LAKE"}}
    assert bad.status_code == 400
    assert "water_type" in bad.get_json()["error"]["details"]


@requires_postgres
def test_pagination_meta(utils_client, make_user):
    for _ in range(5):
        make_user()

    body = utils_client.get("/api/_test/users?page=2&per_page=2").get_json()

    assert body["data"] == [3, 4]
    assert body["meta"] == {"page": 2, "per_page": 2, "total": 5, "pages": 3}


@pytest.mark.parametrize("query", ["page=0", "per_page=101", "page=abc"])
def test_invalid_pagination_returns_400(utils_client, query):
    response = utils_client.get(f"/api/_test/users?{query}")

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "VALIDATION_ERROR"


@requires_postgres
def test_integrity_error_becomes_409(app, make_user):
    make_user(email="taken@test.example")

    @app.post("/api/_test/duplicate")
    def duplicate():
        make_user(email="taken@test.example")

    response = app.test_client().post("/api/_test/duplicate")

    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "CONFLICT"
    assert "uq_users_email" not in response.get_data(as_text=True)


@requires_postgres
def test_serializers_hide_private_fields(location, author_user):
    public = serialize_public_user(author_user)
    full = serialize_user(author_user)
    data = serialize_location(location)

    assert "email" not in public and "password_hash" not in full
    assert full["email"] == author_user.email
    assert data["author"] == public
    assert data["latitude"] == pytest.approx(44.7866)
    assert data["fish_species"][0]["name"] == "Northern pike"
    assert data["created_at"].endswith("+00:00")


def test_redis_key_convention():
    assert redis_key("weather", "forecast", 7) == "weather:forecast:7"
    assert redis_key("auth", "blocklist", "abc-123") == "auth:blocklist:abc-123"
    for bad in [("unknown", "x"), ("weather",), ("weather", "a:b"), ("weather", "a b"), ("weather", "")]:
        with pytest.raises(ValueError):
            redis_key(*bad)
