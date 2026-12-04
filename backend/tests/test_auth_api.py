from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import get_db
from app.main import create_app
from app.models import Base, User
from app.security.passwords import hash_password


def test_login_refresh_rotation_logout_and_me() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as session:
        session.add(User(
            email="staff@example.com",
            full_name="کارمند دبیر",
            password_hash=hash_password("Long-Enough-Passphrase-2026!"),
            is_active=True,
        ))
        session.commit()

    app = create_app(engine)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    assert client.get("/api/v1/auth/me").status_code == 401
    failed = client.post("/api/v1/auth/login", json={
        "email": "staff@example.com", "password": "incorrect-password"
    })
    assert failed.status_code == 401

    logged_in = client.post("/api/v1/auth/login", json={
        "email": "staff@example.com", "password": "Long-Enough-Passphrase-2026!"
    })
    assert logged_in.status_code == 200
    assert logged_in.json()["expires_in"] == 900
    assert "dabir_refresh" in client.cookies
    assert "httponly" in logged_in.headers.get("set-cookie", "").lower()

    old_refresh = client.cookies.get("dabir_refresh")
    refreshed = client.post("/api/v1/auth/refresh")
    assert refreshed.status_code == 200
    assert refreshed.json()["expires_in"] == 900
    new_refresh = client.cookies.get("dabir_refresh")
    assert new_refresh and new_refresh != old_refresh

    profile = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {refreshed.json()['access_token']}"},
    )
    assert profile.status_code == 200
    assert profile.json()["email"] == "staff@example.com"

    logged_out = client.post("/api/v1/auth/logout")
    assert logged_out.status_code == 204
    assert client.post("/api/v1/auth/refresh").status_code == 401

    app.dependency_overrides.clear()
    engine.dispose()
