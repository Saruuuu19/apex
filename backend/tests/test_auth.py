from datetime import UTC, datetime, timedelta
from http.cookies import SimpleCookie
from uuid import UUID

import pytest

from app.core.config import settings
from app.core.sessions import SESSION_COOKIE_NAME, hash_session_token
from app.models import AuthSession, User


def test_register_returns_public_profile_and_stores_password_hash(
    client, credentials, postgres_connection, session_factory
):
    postgres_connection.exec_driver_sql("SET LOCAL TIME ZONE 'America/Los_Angeles'")
    before_registration = datetime.now(UTC)
    response = client.post("/auth/register", json=credentials)

    assert response.status_code == 201
    profile = response.json()
    assert set(profile) == {"id", "username", "email", "created_at"}
    assert profile["username"] == credentials["username"]
    assert profile["email"] == credentials["email"]
    created_at = datetime.fromisoformat(profile["created_at"])
    assert created_at.tzinfo == UTC
    assert before_registration <= created_at <= datetime.now(UTC)
    assert SESSION_COOKIE_NAME not in response.cookies

    with session_factory() as db:
        user = db.get(User, UUID(profile["id"]))
        assert user.hashed_password.startswith("$argon2id$")
        assert user.created_at == created_at.replace(tzinfo=None)


@pytest.mark.parametrize(
    "changes",
    [{"email": "another@example.com"}, {"username": "another_lifter"}],
    ids=["duplicate-username", "duplicate-email"],
)
def test_register_rejects_duplicate_account(
    client, credentials, registered_user, changes
):
    response = client.post("/auth/register", json=credentials | changes)

    assert response.status_code == 409
    assert response.json() == {"detail": "Username or email already in use."}
    login = client.post(
        "/auth/login",
        json={
            "identifier": credentials["username"],
            "password": credentials["password"],
        },
    )
    assert login.status_code == 200
    assert login.json() == registered_user


@pytest.mark.parametrize(
    "mixed_case_first", [True, False], ids=["mixed-first", "lower-first"]
)
def test_register_normalizes_email_and_rejects_case_variants(
    client, credentials, session_factory, mixed_case_first
):
    lower_email = credentials["email"]
    mixed_email = "Lifter@EXAMPLE.COM"
    first_email, second_email = (
        (mixed_email, lower_email) if mixed_case_first else (lower_email, mixed_email)
    )

    created = client.post("/auth/register", json=credentials | {"email": first_email})
    assert created.status_code == 201
    profile = created.json()
    assert profile["email"] == lower_email
    with session_factory() as db:
        assert db.get(User, UUID(profile["id"])).email == lower_email

    duplicate = client.post(
        "/auth/register",
        json=credentials | {"username": "another_lifter", "email": second_email},
    )
    assert duplicate.status_code == 409

    for email in (first_email, second_email):
        login = client.post(
            "/auth/login",
            json={"identifier": email, "password": credentials["password"]},
        )
        assert login.status_code == 200
        assert login.json() == profile


def test_register_rejects_email_already_stored_in_mixed_case(
    client, credentials, registered_user, session_factory
):
    with session_factory() as db:
        user = db.get(User, UUID(registered_user["id"]))
        user.email = "Lifter@example.com"
        db.commit()

    duplicate = client.post(
        "/auth/register", json=credentials | {"username": "another_lifter"}
    )
    assert duplicate.status_code == 409

    login = client.post(
        "/auth/login",
        json={"identifier": credentials["email"], "password": credentials["password"]},
    )
    assert login.status_code == 200
    assert login.json()["id"] == registered_user["id"]


@pytest.mark.parametrize(
    ("field", "value"), [("email", "invalid"), ("password", "short")]
)
def test_register_validates_input(client, credentials, field, value):
    response = client.post("/auth/register", json=credentials | {field: value})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]


@pytest.mark.parametrize("identifier", ["lifter", "LIFTER@EXAMPLE.COM"])
def test_login_sets_secure_session_cookie(
    client, credentials, registered_user, identifier
):
    response = client.post(
        "/auth/login",
        json={"identifier": identifier, "password": credentials["password"]},
    )

    assert response.status_code == 200
    assert response.json() == registered_user
    cookie = SimpleCookie(response.headers["set-cookie"])[SESSION_COOKIE_NAME]
    assert cookie.value
    assert cookie["secure"] and cookie["httponly"]
    assert cookie["samesite"].lower() == "lax"
    assert cookie["path"] == "/" and not cookie["domain"]
    assert int(cookie["max-age"]) > 0


@pytest.mark.parametrize(
    ("identifier", "password"),
    [("lifter", "wrong password"), ("missing_lifter", "example test password")],
    ids=["wrong-password", "unknown-account"],
)
def test_login_rejects_invalid_credentials(
    client, registered_user, identifier, password
):
    response = client.post(
        "/auth/login", json={"identifier": identifier, "password": password}
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid username or password."}
    assert "set-cookie" not in response.headers


def test_login_requires_a_password(client):
    response = client.post("/auth/login", json={"identifier": "lifter"})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "password"]


def test_me_returns_the_session_owner(
    authenticated_client, credentials, registered_user
):
    other = authenticated_client.post(
        "/auth/register",
        json=credentials
        | {"username": "another_lifter", "email": "another@example.com"},
    )
    assert other.status_code == 201
    assert other.json()["id"] != registered_user["id"]

    response = authenticated_client.get("/auth/me")

    assert response.status_code == 200
    assert response.json() == registered_user
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("path", ["/auth/me", "/exercises/"])
@pytest.mark.parametrize("token", [None, "unknown-session"], ids=["missing", "unknown"])
def test_protected_endpoints_require_a_valid_session(client, path, token):
    if token:
        client.cookies.set(SESSION_COOKIE_NAME, token)

    response = client.get(path)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "APIKey"


@pytest.mark.parametrize("limit", ["idle", "absolute"])
def test_me_rejects_expired_sessions(authenticated_client, session_factory, limit):
    token = authenticated_client.cookies[SESSION_COOKIE_NAME]
    now = datetime.now(UTC).replace(tzinfo=None)
    with session_factory() as db:
        session = db.get(AuthSession, hash_session_token(token))
        if limit == "idle":
            session.expires_at = now - timedelta(minutes=1)
        else:
            session.created_at = now - timedelta(days=settings.SESSION_ABSOLUTE_DAYS)
        db.commit()

    response = authenticated_client.get("/auth/me")

    assert response.status_code == 401
    assert "set-cookie" not in response.headers


def test_me_renews_a_session_near_its_idle_expiry(
    authenticated_client, session_factory
):
    token = authenticated_client.cookies[SESSION_COOKIE_NAME]
    token_hash = hash_session_token(token)
    now = datetime.now(UTC).replace(tzinfo=None)
    remaining_days = min(settings.SESSION_IDLE_DAYS, settings.SESSION_ABSOLUTE_DAYS) / 4
    expires_at = now + timedelta(days=remaining_days)
    with session_factory() as db:
        db.get(AuthSession, token_hash).expires_at = expires_at
        db.commit()

    response = authenticated_client.get("/auth/me")

    assert response.status_code == 200
    assert response.cookies[SESSION_COOKIE_NAME] == token
    with session_factory() as db:
        assert db.get(AuthSession, token_hash).expires_at > expires_at


def test_logout_clears_cookie_and_revokes_session(authenticated_client):
    token = authenticated_client.cookies[SESSION_COOKIE_NAME]

    response = authenticated_client.post("/auth/logout")

    assert response.status_code == 204
    assert response.content == b""
    assert SESSION_COOKIE_NAME not in authenticated_client.cookies
    assert authenticated_client.post("/auth/logout").status_code == 204

    authenticated_client.cookies.set(SESSION_COOKIE_NAME, token)
    assert authenticated_client.get("/auth/me").status_code == 401
