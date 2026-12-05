import os
from app.cache import redis_client
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.exc import OperationalError

from app.database import get_db
from app.main import app
from app.model import Application, User


@pytest.fixture(scope="session")
def test_engine():
    database_url = os.environ.setdefault("TEST_DATABASE_URL", "postgresql+psycopg://n0tthesame@localhost:5432/test_db")

    if make_url(database_url).database != "test_db":
        raise RuntimeError("Тесты должны использовать базу test_db")

    engine = create_engine(database_url)

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_session(test_engine):
    with test_engine.connect() as connection:
        transaction = connection.begin()

        session = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
        )

        try:
            yield session
        finally:
            session.close()
            transaction.rollback()


@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session

    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


@pytest.fixture
def auth_headers(client):
    client.post("/auth/register", json={"email": "test@gmail.com", "password": "secret123"})
    login = client.post("/auth/login", json={"email": "test@gmail.com", "password": "secret123"})
    return {
        "Authorization": f"Bearer {login.json()['access_token']}",
    }


@pytest.fixture
def other_headers(client):
    client.post("/auth/register", json={"email": "example@mail.com", "password": "example-pass-1"})
    login = client.post("/auth/login", json={"email": "example@mail.com", "password": "example-pass-1"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.fixture
def application_payload():
    return {"customer_name": "Max", "phone": "123", "email": "blabla@gmail.com",
            "order_details": "test text for testing"}


@pytest.fixture
def create_application(client, application_payload, auth_headers):
    response = client.post("/applications", json=application_payload, headers=auth_headers)

    assert response.status_code == 201
    return response.json()


@pytest.fixture
def application_status(db_session, application_payload, auth_headers, client):
    def create_application(**overrides):
        response = client.post("/applications", json=application_payload, headers=auth_headers)
        application_id = response.json()["id"]
        application = db_session.get(Application, application_id)
        application.status = overrides.get("status", "new")
        db_session.flush()
        return application

    return create_application


@pytest.fixture
def three_apps(client, application_payload, auth_headers):
    return [
        client.post("/applications", json=application_payload | {"customer_name": name}, headers=auth_headers).json()
        for name in ("Max", "Mosk", "user")]


@pytest.fixture
def demo_user(client):
    response = client.post("/auth/register", json={"email": "test@mail.ru", "password": "secret123"})
    assert response.status_code == 201
    return response


@pytest.fixture
def get_user(db_session):
    return db_session.scalar(select(User).where(User.email == "test@mail.ru"))


@pytest.fixture(autouse=True)
def cache_delete():
    redis_client.flushdb()
    yield
    redis_client.flushdb()


@pytest.fixture(autouse=True)
def stop_rabbitmq(monkeypatch):
    empty = []
    monkeypatch.setattr("app.routers.applications.publish_notification",
                        lambda application_id, text: empty.append((application_id, text)))
    return empty


@pytest.fixture
def stop_db(client):
    def error():
        raise OperationalError("SELECT 1", {}, Exception("password=secret123"))

    client.app.dependency_overrides[get_db] = error
    yield
    client.app.dependency_overrides.pop(get_db, None)
