import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.db import get_db
from app.main import app
from app.models import Base
from app.routers.auth import _attempts


@pytest.fixture
def test_context():
    _attempts.clear()
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        db = test_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    was_enabled = settings.scheduler_enabled
    settings.scheduler_enabled = False
    with TestClient(app) as client:
        yield client, test_session
    settings.scheduler_enabled = was_enabled
    app.dependency_overrides.clear()
    _attempts.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()
