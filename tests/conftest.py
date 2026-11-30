import os
import tempfile
import pytest

os.environ.setdefault("SECRET_KEY", "test-secret-key-32-chars-long-for-pytest-run-2026")
os.environ.setdefault("ADMIN_SETUP_TOKEN", "test-setup-token-fixmycampus-pytest-2026")
os.environ.setdefault("DATABASE", os.path.join(tempfile.gettempdir(), "fixmycampus_conftest.db"))

from app import app
import database


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Provides an isolated test client with a fresh temporary SQLite database."""
    db_file = tmp_path / "test_fixmycampus.db"
    monkeypatch.setenv("DATABASE", str(db_file))
    monkeypatch.setenv("ADMIN_SETUP_TOKEN", "test-setup-token-fixmycampus-pytest-2026")
    
    app.config.update(
        TESTING=True,
        DATABASE=str(db_file),
        WTF_CSRF_ENABLED=False
    )

    with app.app_context():
        database.init_db()
        database.seed_sample_data()
        database.ensure_demo_accounts()

    with app.test_client() as test_client:
        yield test_client


@pytest.fixture
def student_client(client):
    """Authenticated student client."""
    client.post("/student/login", data={
        "college_id": "DEMO-STUDENT",
        "password": "DemoStudent@2026",
    })
    return client


@pytest.fixture
def staff_client(client):
    """Authenticated staff (Electrician) client."""
    client.post("/staff/login", data={
        "mobile_number": "9999999998",
        "staff_code": "DemoStaff@2026",
    })
    return client


@pytest.fixture
def admin_client(client):
    """Authenticated admin client."""
    client.post("/admin/login", data={
        "username": "demo.admin",
        "password": "DemoAdmin@2026",
    })
    return client
