import os
import tempfile

import pytest

# Tests always use an isolated local key and database.
os.environ.setdefault("SECRET_KEY", "test-only-secret-key-do-not-use-in-production")
os.environ.setdefault("ADMIN_SETUP_TOKEN", "test-one-time-setup-token-for-automated-tests-2026")
os.environ.setdefault("DATABASE", os.path.join(tempfile.gettempdir(), "fixmycampus_pytest_import.db"))

from app import app, allowed_file
import database


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "test-campus.db"
    monkeypatch.setenv("DATABASE", str(db_path))
    monkeypatch.setenv("ADMIN_SETUP_TOKEN", "test-one-time-setup-token-for-automated-tests-2026")
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

    with app.app_context():
        database.init_db()
        database.ensure_demo_accounts()

    with app.test_client() as test_client:
        yield test_client


def login_demo_student(client):
    return client.post("/student/login", data={
        "college_id": "DEMO-STUDENT",
        "password": "DemoStudent@2026",
    }, follow_redirects=False)


def test_portal_selection_loads(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Student Portal" in response.data
    assert b"Admin Portal" in response.data
    assert b"Staff Portal" in response.data


def test_demo_student_can_login_but_cannot_submit_complaint(client):
    response = login_demo_student(client)
    assert response.status_code == 302
    blocked = client.post("/report", data={
        "title": "Demo issue",
        "description": "This is a test",
        "room_block": "Block A",
    })
    assert blocked.status_code == 403


def test_public_student_signup_allows_fresh_registration(client):
    get_res = client.get("/student/signup")
    assert get_res.status_code == 200
    assert b"Student Registration" in get_res.data

    signup_res = client.post("/student/signup", data={
        "full_name": "Fresh Student",
        "college_id": "CS-2026-999",
        "password": "FreshPassword@2026",
        "confirm_password": "FreshPassword@2026",
    }, follow_redirects=False)
    assert signup_res.status_code == 302
    assert signup_res.headers["Location"].endswith("/student/login")

    login_res = client.post("/student/login", data={
        "college_id": "CS-2026-999",
        "password": "FreshPassword@2026",
    }, follow_redirects=False)
    assert login_res.status_code == 302

    dup_res = client.post("/student/signup", data={
        "full_name": "Duplicate Student",
        "college_id": "CS-2026-999",
        "password": "FreshPassword@2026",
        "confirm_password": "FreshPassword@2026",
    })
    assert dup_res.status_code == 200
    assert b"already registered" in dup_res.data


def test_first_admin_setup_is_one_time(client):
    response = client.post("/admin/setup", data={
        "setup_token": "test-one-time-setup-token-for-automated-tests-2026",
        "username": "primary-admin",
        "password": "VeryStrongAdminPassword2026",
        "confirm_password": "VeryStrongAdminPassword2026",
    })
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/login")
    assert client.get("/admin/setup").status_code == 404


def test_demo_staff_cannot_create_student(client):
    client.post("/staff/login", data={
        "mobile_number": "9999999998",
        "staff_code": "DemoStaff@2026",
    })
    response = client.post("/accounts/create-student", data={
        "full_name": "Blocked Demo Student",
        "college_id": "BLOCKED-001",
        "password": "StudentPassword2026",
        "confirm_password": "StudentPassword2026",
    })
    assert response.status_code == 403


def test_allowed_image_files():
    assert allowed_file("photo.png") is True
    assert allowed_file("photo.jpg") is True
    assert allowed_file("photo.webp") is True
    assert allowed_file("document.pdf") is False
    assert allowed_file("script.exe") is False
    assert allowed_file("image") is False


def test_unknown_page_returns_404(client):
    assert client.get("/this-page-does-not-exist").status_code == 404
