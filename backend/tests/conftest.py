import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app import models  # noqa
from app.models import User
from app.core.security import hash_password


@pytest.fixture
def client():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.fail("Set TEST_DATABASE_URL to a dedicated PostgreSQL database ending in _test")
    parsed = make_url(url)
    if parsed.get_backend_name() != "postgresql" or not parsed.database or not parsed.database.endswith("_test"):
        pytest.fail("Refusing destructive test setup: TEST_DATABASE_URL must target a PostgreSQL database ending in _test")
    engine = create_engine(url, pool_pre_ping=True)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with Session.begin() as db:
        db.add(User(email="admin@example.com", full_name="Test Admin", password_hash=hash_password("password123"), role="ADMIN"))
    def override():
        db = Session()
        try: yield db
        finally: db.close()
    app.dependency_overrides[get_db] = override
    with TestClient(app, raise_server_exceptions=False) as c: yield c
    app.dependency_overrides.clear(); Base.metadata.drop_all(engine); engine.dispose()


@pytest.fixture
def token(client):
    return client.post("/api/auth/login", json={"email":"admin@example.com","password":"password123"}).json()["access_token"]
