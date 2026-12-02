import os

os.environ.setdefault("JWT_SECRET_KEY", "test-secret")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app import app
from db import engine, get_db
from models import Base, Currency, User
from security import create_access_token, hash_password

assert engine.url.database.endswith("test_db"), (
    f"Refusing to run tests on database '{engine.url.database}'"
)

TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture(autouse=True)
def _db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestSession() as s:
        s.add(Currency(code="UAH", rate=1))
        s.commit()
    yield


def _override_get_db():
    with TestSession() as s:
        yield s


app.dependency_overrides[get_db] = _override_get_db


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def make_user():
    def _make(username="u1", role="user", password="Passw0rd!"):
        with TestSession() as s:
            uah = s.query(Currency).filter_by(code="UAH").one()
            u = User(
                name=username,
                username=username,
                role=role,
                password_hash=hash_password(password),
                default_currency_id=uah.id,
            )
            s.add(u)
            s.commit()
            return u

    return _make


def auth(user):
    return {"Authorization": f"Bearer {create_access_token(user)}"}


@pytest.fixture
def user_jwt_header(make_user):
    return auth(make_user("user1", "user"))


@pytest.fixture
def auditor_jwt_header(make_user):
    return auth(make_user("aud1", "auditor"))


@pytest.fixture
def admin_jwt_header(make_user):
    return auth(make_user("adm1", "admin"))


@pytest.fixture
def db_session():
    with TestSession() as s:
        yield s


@pytest.fixture
def headers_for():
    return auth