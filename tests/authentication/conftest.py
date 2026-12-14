from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app.authentication.bootstrap import bootstrap_admin
from app.database.connection import connect
from app.database.initializer import initialize
from app.database.manager import Database
from app.main import create_app

ORIGIN = "http://127.0.0.1:8000"
PASSWORD = "local-test-password-123"


@pytest.fixture
def auth_path(tmp_path):
    path = tmp_path / "auth.sqlite3"
    initialize(path)
    bootstrap_admin(Database(path), "admin", "Test administrator", PASSWORD)
    return path


@pytest.fixture
def auth_db(auth_path):
    with closing(connect(auth_path)) as db:
        yield db


@pytest.fixture
def client(auth_path):
    app = create_app(auth_path, ORIGIN)
    with TestClient(app, base_url=ORIGIN) as test:
        yield test
