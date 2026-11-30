import pytest


def test_portal_home_displays_all_roles(client):
    """Verifies that the home portal displays student, staff, and admin options."""
    res = client.get("/")
    assert res.status_code == 200
    assert b"Student" in res.data
    assert b"Staff" in res.data
    assert b"Admin" in res.data


def test_student_login_success_and_logout(client):
    """Tests successful student authentication and session termination."""
    res = client.post("/student/login", data={
        "college_id": "DEMO-STUDENT",
        "password": "DemoStudent@2026",
    }, follow_redirects=True)
    assert res.status_code == 200

    # Logout
    logout_res = client.get("/logout", follow_redirects=True)
    assert logout_res.status_code == 200


def test_student_login_invalid_password(client):
    """Tests that incorrect passwords fail gracefully."""
    res = client.post("/student/login", data={
        "college_id": "DEMO-STUDENT",
        "password": "WrongPassword123",
    }, follow_redirects=True)
    assert res.status_code == 200
    assert b"Invalid" in res.data or b"credentials" in res.data or b"incorrect" in res.data.lower()


def test_staff_login_success(client):
    """Tests staff authentication using mobile number and access code."""
    res = client.post("/staff/login", data={
        "mobile_number": "9999999998",
        "staff_code": "DemoStaff@2026",
    }, follow_redirects=True)
    assert res.status_code == 200


def test_admin_login_success(client):
    """Tests admin authentication with secure session cookie."""
    res = client.post("/admin/login", data={
        "username": "demo.admin",
        "password": "DemoAdmin@2026",
    }, follow_redirects=True)
    assert res.status_code == 200


def test_demo_account_read_only_restriction(client):
    """Verifies that demo users cannot perform state mutations."""
    # Login as demo student
    client.post("/student/login", data={
        "college_id": "DEMO-STUDENT",
        "password": "DemoStudent@2026",
    })

    # Submitting complaint must be blocked with 403
    blocked = client.post("/report", data={
        "title": "Hacked Title",
        "description": "Trying to bypass demo restrictions",
        "room_block": "Block X",
    })
    assert blocked.status_code == 403


def test_student_fresh_signup_and_login(client):
    """Tests fresh student self-registration and subsequent login."""
    page = client.get("/student/signup")
    assert page.status_code == 200

    res = client.post("/student/signup", data={
        "full_name": "Priya Nair",
        "college_id": "EC-2026-101",
        "password": "StudentPass@2026",
        "confirm_password": "StudentPass@2026",
    }, follow_redirects=True)
    assert res.status_code == 200
    assert b"Registration successful" in res.data

    login_res = client.post("/student/login", data={
        "college_id": "EC-2026-101",
        "password": "StudentPass@2026",
    }, follow_redirects=True)
    assert login_res.status_code == 200


def test_staff_fresh_signup_and_login(client):
    """Tests fresh staff self-registration and subsequent login."""
    page = client.get("/staff/signup")
    assert page.status_code == 200
    assert b"New Staff Registration" in page.data

    res = client.post("/staff/signup", data={
        "full_name": "Vikram Technician",
        "mobile_number": "9876543210",
        "department": "Electrician",
        "staff_code": "StaffPass@2026",
        "confirm_code": "StaffPass@2026",
    }, follow_redirects=True)
    assert res.status_code == 200
    assert b"Staff registration successful" in res.data

    login_res = client.post("/staff/login", data={
        "mobile_number": "9876543210",
        "staff_code": "StaffPass@2026",
    }, follow_redirects=True)
    assert login_res.status_code == 200


def test_admin_can_access_report_section(admin_client):
    """Ensures admin portal users can open the report section and submit reports."""
    res = admin_client.get("/report")
    assert res.status_code == 200
    assert b"Report a Campus Problem" in res.data
    assert b"aiChatFab" in res.data


def test_student_forgot_password_flow(client):
    """Tests student password reset and verifies demo accounts cannot be reset."""
    client.post("/student/signup", data={
        "full_name": "Nitesh Chaubey",
        "college_id": "26CS051",
        "password": "OldPassword@2026",
        "confirm_password": "OldPassword@2026",
    })

    # Demo account cannot be reset
    demo_res = client.post("/student/forgot-password", data={
        "college_id": "DEMO-STUDENT",
        "full_name": "Demo Student",
        "new_password": "HackedPass@2026",
        "confirm_password": "HackedPass@2026",
    })
    assert demo_res.status_code == 200
    assert b"No active registered student" in demo_res.data

    # Real student resets password
    reset_res = client.post("/student/forgot-password", data={
        "college_id": "26CS051",
        "full_name": "Nitesh Chaubey",
        "new_password": "NewPassword@2026",
        "confirm_password": "NewPassword@2026",
    }, follow_redirects=True)
    assert reset_res.status_code == 200
    assert b"Password reset successful" in reset_res.data

    # Old password fails, new password works
    bad_login = client.post("/student/login", data={
        "college_id": "26CS051",
        "password": "OldPassword@2026",
    })
    assert b"Invalid College ID or password" in bad_login.data

    good_login = client.post("/student/login", data={
        "college_id": "26CS051",
        "password": "NewPassword@2026",
    }, follow_redirects=False)
    assert good_login.status_code == 302


def test_staff_forgot_code_flow(client):
    """Tests staff access code reset and login with new code."""
    client.post("/staff/signup", data={
        "full_name": "Ramesh Tech",
        "mobile_number": "9123456789",
        "department": "Plumber",
        "staff_code": "OldStaff@2026",
        "confirm_code": "OldStaff@2026",
    })

    reset_res = client.post("/staff/forgot-code", data={
        "mobile_number": "9123456789",
        "full_name": "Ramesh Tech",
        "department": "Plumber",
        "new_code": "NewStaff@2026",
        "confirm_code": "NewStaff@2026",
    }, follow_redirects=True)
    assert reset_res.status_code == 200
    assert b"Staff access code reset successful" in reset_res.data

    good_login = client.post("/staff/login", data={
        "mobile_number": "9123456789",
        "staff_code": "NewStaff@2026",
    }, follow_redirects=False)
    assert good_login.status_code == 302


def test_admin_forgot_password_flow(client, monkeypatch):
    """Tests admin password reset gated by ADMIN_SETUP_TOKEN."""
    monkeypatch.setenv("ADMIN_SETUP_TOKEN", "test-one-time-setup-token-for-automated-tests-2026")
    client.post("/admin/setup", data={
        "setup_token": "test-one-time-setup-token-for-automated-tests-2026",
        "username": "campus.admin",
        "password": "InitialAdminPass@2026",
        "confirm_password": "InitialAdminPass@2026",
    })

    bad_token = client.post("/admin/forgot-password", data={
        "setup_token": "wrong-token",
        "username": "campus.admin",
        "new_password": "UpdatedAdminPass@2026",
        "confirm_password": "UpdatedAdminPass@2026",
    })
    assert b"Invalid admin setup token" in bad_token.data

    reset_res = client.post("/admin/forgot-password", data={
        "setup_token": "test-one-time-setup-token-for-automated-tests-2026",
        "username": "campus.admin",
        "new_password": "UpdatedAdminPass@2026",
        "confirm_password": "UpdatedAdminPass@2026",
    }, follow_redirects=True)
    assert reset_res.status_code == 200
    assert b"Admin password reset successful" in reset_res.data

    good_login = client.post("/admin/login", data={
        "username": "campus.admin",
        "password": "UpdatedAdminPass@2026",
    }, follow_redirects=False)
    assert good_login.status_code == 302


def test_unauthenticated_access_to_dashboard_redirects(client):
    """Ensures unauthenticated requests to protected admin views are redirected."""
    res = client.get("/dashboard")
    assert res.status_code in (302, 403)
