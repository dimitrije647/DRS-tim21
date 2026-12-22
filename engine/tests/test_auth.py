"""Registration, login, failed-login lockout and logout through the HTTP API."""

import pytest
from flask_jwt_extended import decode_token
from sqlalchemy import func, select

from app.models.enums import UserRole
from app.models.user import User
from app.services import login_attempts
from app.utils.auth import resolve_user_from_token
from tests.conftest import TEST_PASSWORD, UNREACHABLE_REDIS_URL, requires_postgres, requires_redis

pytestmark = [requires_postgres, requires_redis]

REGISTER_URL = "/api/auth/register"
LOGIN_URL = "/api/auth/login"
LOGOUT_URL = "/api/auth/logout"


@pytest.fixture(autouse=True)
def clean_auth_keys(app):
    """Every test starts and ends without auth keys in the test Redis database."""
    redis = app.extensions["redis"]

    def _clean():
        keys = list(redis.scan_iter(match="auth:*"))
        if keys:
            redis.delete(*keys)

    _clean()
    yield redis
    _clean()


@pytest.fixture
def payload():
    return {
        "first_name": "Petar",
        "last_name": "Petrović",
        "email": "petar@test.example",
        "password": "Lozinka123",
        "date_of_birth": "1995-04-12",
        "gender": "MALE",
        "country": "Srbija",
        "street": "Bulevar oslobođenja",
        "street_number": "12a",
    }


def login(client, email, password=TEST_PASSWORD):
    return client.post(LOGIN_URL, json={"email": email, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def error_of(response):
    return response.get_json()["error"]


# --- Registration --------------------------------------------------------------


def test_register_creates_angler_with_hashed_password(client, database, payload):
    response = client.post(REGISTER_URL, json=payload)

    assert response.status_code == 201
    body = response.get_json()["data"]
    assert body["role"] == "ANGLER"
    assert "password" not in body and "password_hash" not in body
    for field in payload.keys() - {"password"}:
        assert body[field] == payload[field]

    user = database.session.scalar(select(User))
    assert user.id == body["id"]
    assert user.password_hash != payload["password"]
    assert payload["password"] not in user.password_hash
    assert user.check_password(payload["password"])


def test_register_ignores_fields_the_client_must_not_set(client, database, payload):
    payload.update(role="ADMIN", id=999, password_hash="x", profile_image_url="http://evil")

    response = client.post(REGISTER_URL, json=payload)

    assert response.status_code == 201
    user = database.session.scalar(select(User))
    assert user.role == UserRole.ANGLER
    assert user.id != 999
    assert user.profile_image_url is None
    assert user.check_password(payload["password"])


def test_register_normalises_email_and_trims_text(client, database, payload):
    payload.update(email="  Petar@Test.Example ", first_name="  Petar  ")

    response = client.post(REGISTER_URL, json=payload)

    assert response.status_code == 201
    assert response.get_json()["data"]["email"] == "petar@test.example"
    assert response.get_json()["data"]["first_name"] == "Petar"


def test_register_reports_every_missing_field(client, database):
    response = client.post(REGISTER_URL, json={"first_name": "   "})

    assert response.status_code == 400
    assert error_of(response)["code"] == "VALIDATION_ERROR"
    assert set(error_of(response)["details"]) == {
        "first_name", "last_name", "email", "password", "date_of_birth",
        "gender", "country", "street", "street_number",
    }
    assert database.session.scalar(select(func.count()).select_from(User)) == 0


@pytest.mark.parametrize("body", [None, [], "text", 5])
def test_register_requires_json_object(client, database, body):
    response = client.post(REGISTER_URL, json=body)

    assert response.status_code == 400
    assert error_of(response)["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("email", "not-an-email"),
        ("email", "two@@test.example"),
        ("email", "spa ce@test.example"),
        ("email", "a" * 250 + "@test.example"),
        ("email", ["petar@test.example"]),
        ("email", "nul\x00@test.example"),
        ("password", "Short1"),
        ("password", "onlyletters"),
        ("password", "1234567890"),
        ("password", "a1" * 100),
        ("password", 12345678),
        ("date_of_birth", "12.04.1995"),
        ("date_of_birth", "1995-02-30"),
        ("date_of_birth", "2999-01-01"),
        ("date_of_birth", "1800-01-01"),
        ("date_of_birth", 19950412),
        ("gender", "UNKNOWN"),
        ("gender", ["MALE"]),
        ("first_name", "x" * 81),
        ("first_name", 42),
        ("last_name", "bad\x00name"),
        ("country", "x" * 81),
        ("street", "x" * 121),
        ("street_number", "x" * 21),
    ],
)
def test_register_rejects_invalid_values(client, database, payload, field, value):
    payload[field] = value

    response = client.post(REGISTER_URL, json=payload)

    assert response.status_code == 400
    assert list(error_of(response)["details"]) == [field]
    assert database.session.scalar(select(func.count()).select_from(User)) == 0


def test_register_rejects_duplicate_email_case_insensitively(client, database, payload):
    assert client.post(REGISTER_URL, json=payload).status_code == 201
    payload["email"] = "PETAR@test.example"

    response = client.post(REGISTER_URL, json=payload)

    assert response.status_code == 409
    assert error_of(response)["code"] == "CONFLICT"
    assert "email" in error_of(response)["details"]
    assert database.session.scalar(select(func.count()).select_from(User)) == 1


# --- Login ---------------------------------------------------------------------


def test_registered_user_can_log_in(client, database, payload):
    client.post(REGISTER_URL, json=payload)

    response = login(client, " Petar@Test.Example", payload["password"])

    assert response.status_code == 200
    body = response.get_json()["data"]
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 3600
    assert body["user"]["email"] == "petar@test.example"
    assert "password_hash" not in body["user"]
    claims = decode_token(body["access_token"])
    assert claims["sub"] == str(body["user"]["id"])
    assert claims["role"] == "ANGLER"
    assert claims["exp"] - claims["iat"] == 3600


def test_unknown_email_and_wrong_password_look_the_same(client, angler_user):
    wrong_password = login(client, angler_user.email, "WrongPassword1")
    unknown_email = login(client, "nobody@test.example", "WrongPassword1")

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert error_of(wrong_password) == error_of(unknown_email)
    assert error_of(wrong_password)["code"] == "INVALID_CREDENTIALS"


@pytest.mark.parametrize(
    "body",
    [{}, {"email": "a@test.example"}, {"password": "x"}, {"email": 5, "password": ["x"]},
     {"email": "  ", "password": ""}],
)
def test_login_requires_email_and_password(client, database, body):
    response = client.post(LOGIN_URL, json=body)

    assert response.status_code == 400
    assert error_of(response)["code"] == "VALIDATION_ERROR"


def test_login_survives_hostile_input(client, angler_user):
    for email, password in [
        ("' OR 1=1 --", "x"),
        ("nul\x00@test.example", "x"),
        (angler_user.email, "x" * 100_000),
        ("a" * 5000 + "@test.example", "x"),
    ]:
        response = login(client, email, password)
        assert response.status_code in (400, 401, 429)


# --- Failed-login lockout --------------------------------------------------------


def test_third_failed_login_locks_the_email(client, angler_user):
    first = login(client, angler_user.email, "WrongPassword1")
    second = login(client, angler_user.email, "WrongPassword1")
    third = login(client, angler_user.email, "WrongPassword1")
    correct_password = login(client, angler_user.email)

    assert (first.status_code, second.status_code) == (401, 401)
    assert third.status_code == 429
    assert error_of(third)["code"] == "TOO_MANY_REQUESTS"
    assert 0 < error_of(third)["details"]["retry_after_seconds"] <= 15 * 60
    # While locked, even the correct password is refused.
    assert correct_password.status_code == 429


def test_lock_expires_with_its_redis_ttl(client, angler_user, clean_auth_keys):
    for _ in range(3):
        login(client, angler_user.email, "WrongPassword1")

    lock_keys = list(clean_auth_keys.scan_iter(match="auth:lockout:*"))
    assert len(lock_keys) == 1
    assert 0 < clean_auth_keys.ttl(lock_keys[0]) <= 15 * 60
    assert angler_user.email not in lock_keys[0]  # only a hash of the email is stored
    assert list(clean_auth_keys.scan_iter(match="auth:failed_logins:*")) == []

    clean_auth_keys.delete(lock_keys[0])  # what Redis does itself when the TTL runs out

    assert login(client, angler_user.email).status_code == 200


def test_failed_login_counter_has_a_ttl(client, angler_user, clean_auth_keys):
    login(client, angler_user.email, "WrongPassword1")

    counter_keys = list(clean_auth_keys.scan_iter(match="auth:failed_logins:*"))
    assert len(counter_keys) == 1
    assert clean_auth_keys.get(counter_keys[0]) == "1"
    assert 0 < clean_auth_keys.ttl(counter_keys[0]) <= 15 * 60


def test_email_variants_share_one_counter(client, angler_user):
    email = angler_user.email

    statuses = [
        login(client, variant, "WrongPassword1").status_code
        for variant in (email.upper(), f"  {email} ", email.title())
    ]

    assert statuses == [401, 401, 429]


def test_unknown_email_is_locked_too(client, database):
    statuses = [login(client, "nobody@test.example", "x").status_code for _ in range(4)]

    assert statuses == [401, 401, 429, 429]


def test_lock_is_per_email(client, angler_user, author_user):
    for _ in range(3):
        login(client, angler_user.email, "WrongPassword1")

    assert login(client, author_user.email).status_code == 200


def test_successful_login_resets_the_counter(client, angler_user):
    login(client, angler_user.email, "WrongPassword1")
    login(client, angler_user.email, "WrongPassword1")
    assert login(client, angler_user.email).status_code == 200

    statuses = [login(client, angler_user.email, "WrongPassword1").status_code for _ in range(2)]

    assert statuses == [401, 401]


def test_limits_come_from_configuration(app, client, angler_user):
    app.config.update(LOGIN_MAX_FAILED_ATTEMPTS=2, LOGIN_LOCKOUT_SECONDS=60)

    first = login(client, angler_user.email, "WrongPassword1")
    second = login(client, angler_user.email, "WrongPassword1")

    assert (first.status_code, second.status_code) == (401, 429)
    assert error_of(second)["details"]["retry_after_seconds"] <= 60


def test_login_still_works_when_redis_is_down(make_app, angler_user):
    app = make_app(REDIS_URL=UNREACHABLE_REDIS_URL)
    client = app.test_client()

    assert login(client, angler_user.email, "WrongPassword1").status_code == 401
    assert login(client, angler_user.email).status_code == 200
    with app.app_context():
        assert login_attempts.seconds_until_unlocked(angler_user.email) == 0


# --- Logout and token blocklist --------------------------------------------------


def test_logout_revokes_only_the_current_token(client, angler_user, clean_auth_keys):
    first = login(client, angler_user.email).get_json()["data"]["access_token"]
    second = login(client, angler_user.email).get_json()["data"]["access_token"]

    response = client.post(LOGOUT_URL, headers=bearer(first))

    assert response.status_code == 204
    reused = client.post(LOGOUT_URL, headers=bearer(first))
    assert reused.status_code == 401
    assert error_of(reused)["code"] == "TOKEN_REVOKED"
    # Another session of the same user is not affected.
    assert client.post(LOGOUT_URL, headers=bearer(second)).status_code == 204


def test_blocklist_stores_only_the_token_id_until_expiry(client, angler_user, clean_auth_keys):
    token = login(client, angler_user.email).get_json()["data"]["access_token"]
    client.post(LOGOUT_URL, headers=bearer(token))

    keys = list(clean_auth_keys.scan_iter(match="auth:blocklist:*"))

    assert keys == [f"auth:blocklist:{decode_token(token)['jti']}"]
    assert clean_auth_keys.get(keys[0]) == "1"
    assert 0 < clean_auth_keys.ttl(keys[0]) <= 3600


def test_revoked_token_is_rejected_everywhere(client, angler_user, auth_headers):
    headers = auth_headers(angler_user)
    assert client.get("/api/catches", headers=headers).status_code == 200
    token = headers["Authorization"].removeprefix("Bearer ")

    client.post(LOGOUT_URL, headers=headers)

    assert client.get("/api/catches", headers=headers).status_code == 401
    assert resolve_user_from_token(token) is None  # Socket.IO connections too


def test_user_can_log_in_again_after_logout(client, angler_user):
    token = login(client, angler_user.email).get_json()["data"]["access_token"]
    client.post(LOGOUT_URL, headers=bearer(token))

    response = login(client, angler_user.email)

    assert response.status_code == 200
    new_token = response.get_json()["data"]["access_token"]
    assert client.post(LOGOUT_URL, headers=bearer(new_token)).status_code == 204


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer nonsense"}])
def test_logout_requires_a_valid_token(client, database, headers):
    response = client.post(LOGOUT_URL, headers=headers)

    assert response.status_code == 401


def test_tokens_are_refused_when_redis_is_down(make_app, angler_user, auth_headers):
    """Fail closed: without the blocklist a logged-out token might be accepted."""
    headers = auth_headers(angler_user)
    app = make_app(REDIS_URL=UNREACHABLE_REDIS_URL)

    response = app.test_client().post(LOGOUT_URL, headers=headers)

    assert response.status_code == 503
    assert error_of(response)["code"] == "DEPENDENCY_UNAVAILABLE"
