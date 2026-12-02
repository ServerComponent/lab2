import datetime
import jwt
import pytest

from models import User
from security import JWT_SECRET


def test_liveness(client):
    r = client.get("/healthz/live")
    assert r.status_code == 200
    assert r.json()["status"] == "alive"


@pytest.mark.freeze_time("2026-10-05 12:00:00")
def test_frozen_time(client):
    r = client.get("/healthz/live")
    assert r.json()["timestamp"].startswith("2026-10-05T12:00:00")


def test_readiness(client):
    r = client.get("/healthz/ready")
    assert r.status_code == 200
    assert r.json()["status"] == "ready"


def test_register_ok(client):
    r = client.post("/register", json={"username": "alice", "password": "Passw0rd123"})
    assert r.status_code == 201
    assert r.json()["role"] == "user"


def test_register_duplicate(client):
    body = {"username": "alice", "password": "Passw0rd123"}
    client.post("/register", json=body)
    assert client.post("/register", json=body).status_code == 409


def test_register_cannot_choose_role(client):
    r = client.post("/register", json={"username": "evil", "password": "Passw0rd123", "role": "admin"})
    assert r.status_code == 201
    assert r.json()["role"] == "user"


def test_register_weak_password(client):
    r = client.post("/register", json={"username": "bob", "password": "123"})
    assert r.status_code == 400


def test_password_stored_as_argon2(client, db_session):
    client.post("/register", json={"username": "alice", "password": "Passw0rd123"})
    user = db_session.query(User).filter_by(username="alice").one()
    assert user.password_hash.startswith("$argon2")
    assert "Passw0rd123" not in user.password_hash


def test_login_ok(client):
    client.post("/register", json={"username": "alice", "password": "Passw0rd123"})
    r = client.post("/login", json={"username": "alice", "password": "Passw0rd123"})
    assert r.status_code == 200
    assert r.json()["access_token"]


def test_login_wrong_password(client):
    client.post("/register", json={"username": "alice", "password": "Passw0rd123"})
    r = client.post("/login", json={"username": "alice", "password": "wrong-password"})
    assert r.status_code == 401
    assert r.json()["error"] == "unauthorized"


def test_login_unknown_user(client):
    r = client.post("/login", json={"username": "nobody", "password": "Passw0rd123"})
    assert r.status_code == 401


def test_no_token_401(client):
    assert client.get("/users").status_code == 401


def test_garbage_token_401(client):
    r = client.get("/users", headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401


def test_expired_token_401(client, make_user):
    u = make_user("old", "admin")
    token = jwt.encode(
        {
            "sub": str(u.id),
            "roles": ["admin"],
            "exp": datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=1),
        },
        JWT_SECRET,
        algorithm="HS256",
    )
    r = client.get("/users", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401