import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema

from app.database import Base, get_db
from app.main import app

DEFAULT_TEST_DATABASE_URL = (
    "postgresql+psycopg://apex_test:apex_test@127.0.0.1:55432/app_test"
)


@pytest.fixture(scope="session")
def postgres_connection():
    url = make_url(os.environ.get("TEST_DATABASE_URL", DEFAULT_TEST_DATABASE_URL))
    if url.drivername != "postgresql+psycopg" or url.database != "app_test":
        pytest.fail(
            "TEST_DATABASE_URL must use postgresql+psycopg and app_test.", pytrace=False
        )

    engine = create_engine(url)
    schema = f"pytest_{uuid4().hex}"
    try:
        with engine.connect() as connection:
            # PostgreSQL rolls back this schema along with the enclosing transaction.
            connection.execute(CreateSchema(schema))
            connection.execute(text(f"SET LOCAL search_path TO {schema}"))
            Base.metadata.create_all(connection)
            yield connection
    finally:
        engine.dispose()


@pytest.fixture
def session_factory(postgres_connection):
    transaction = postgres_connection.begin_nested()
    try:
        yield sessionmaker(
            bind=postgres_connection,
            autoflush=False,
            join_transaction_mode="create_savepoint",
        )
    finally:
        transaction.rollback()


@pytest.fixture
def client(session_factory, monkeypatch):
    def override_get_db():
        with session_factory() as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_db, override_get_db)
    with TestClient(app, base_url="https://testserver") as test_client:
        yield test_client


@pytest.fixture
def credentials():
    return {
        "username": "lifter",
        "email": "lifter@example.com",
        "password": "example test password",
    }


@pytest.fixture
def registered_user(client, credentials):
    response = client.post("/auth/register", json=credentials)
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def authenticated_client(client, credentials, registered_user):
    response = client.post(
        "/auth/login",
        json={
            "identifier": credentials["username"],
            "password": credentials["password"],
        },
    )
    assert response.status_code == 200
    assert response.json() == registered_user
    return client
