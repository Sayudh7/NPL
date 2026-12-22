"""Shared pytest fixtures wired to a real PostgreSQL test database."""

import os
import subprocess
import sys
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.database.seed import seed_reference_data
from app.database.session import get_db
from app.main import create_app

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def test_db_url() -> str:
    """Resolve the dedicated PostgreSQL test database URL."""
    settings = get_settings()
    url = settings.TEST_DATABASE_URL
    if not url:
        pytest.fail("TEST_DATABASE_URL must be configured in backend/.env for PostgreSQL tests.")
    return url


@pytest.fixture(scope="session")
def migrated_test_engine(test_db_url: str):
    """Apply Alembic migrations cleanly (downgrade base -> upgrade head) on the test DB."""
    env = os.environ.copy()
    env["ALEMBIC_DATABASE_URL"] = test_db_url

    alembic_exe = Path(sys.executable).parent / "alembic"
    if not alembic_exe.exists():
        alembic_exe = Path(sys.executable).parent / "alembic.exe"

    # Reset and apply all migrations cleanly to prove both upgrade and downgrade paths work.
    subprocess.run(
        [str(alembic_exe), "downgrade", "base"],
        cwd=BACKEND_DIR,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        [str(alembic_exe), "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )

    engine = create_engine(test_db_url, pool_pre_ping=True, future=True)
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(migrated_test_engine) -> Generator[Session]:
    """Provide an isolated PostgreSQL session that rolls back after each test."""
    connection = migrated_test_engine.connect()
    transaction = connection.begin()
    testing_session_local = sessionmaker(
        bind=connection,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    session = testing_session_local()
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def seeded_db(db_session: Session) -> Session:
    """Seed structural reference data inside the isolated test transaction."""
    seed_reference_data(db_session)
    return db_session


@pytest.fixture()
def api_client(seeded_db: Session) -> Generator[TestClient]:
    """FastAPI TestClient backed by the isolated seeded PostgreSQL session."""
    app = create_app()

    def override_get_db() -> Generator[Session]:
        yield seeded_db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def verify_postgres_ready(engine) -> None:
    """Smoke helper to verify PostgreSQL accepts connections."""
    with engine.connect() as conn:
        assert conn.execute(text("SELECT 1")).scalar_one() == 1
