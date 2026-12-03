from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import get_db
from app.main import create_app
from app.models import Base, User
from app.security.passwords import hash_password


def test_login_returns_access_token_and_me_requires_it() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as session:
        session.add(User(
            email="staff@example.test",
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
        "email": "staff@example.test", "password": "incorrect-password"
    })
    assert failed.status_code == 401

    logged_in = client.post("/api/v1/auth/login", json={
        "email": "staff@example.test", "password": "Long-Enough-Passphrase-2026!"
    })
    assert logged_in.status_code == 200
    token = logged_in.json()["access_token"]
    assert logged_in.json()["expires_in"] == 900

    profile = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert profile.status_code == 200
    assert profile.json()["email"] == "staff@example.test"
    app.dependency_overrides.clear()
    engine.dispose()
