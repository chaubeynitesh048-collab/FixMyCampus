import io
import pytest
from app import is_safe_image_stream, save_uploaded_photo, allowed_file


def test_sql_injection_payload_in_tracking(client):
    """Verifies that classic SQL injection payloads in ticket queries do not break queries."""
    payloads = [
        "' OR '1'='1",
        "FMC-2026-0001'; DROP TABLE complaints; --",
        "1 UNION SELECT 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30--"
    ]
    for p in payloads:
        res = client.get(f"/track/{p}")
        # Must return 404 or clean page, never 500 error
        assert res.status_code in (200, 404)


def test_security_headers_present_on_all_responses(client):
    """Verifies that strict security headers are injected into HTTP responses."""
    res = client.get("/")
    assert res.status_code == 200
    headers = res.headers

    assert headers.get("X-Frame-Options") == "SAMEORIGIN"
    assert headers.get("X-Content-Type-Options") == "nosniff"
    assert headers.get("X-XSS-Protection") == "1; mode=block"
    assert "Content-Security-Policy" in headers
    assert headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert "camera=(self)" in headers.get("Permissions-Policy", "")


def test_magic_bytes_image_stream_validation():
    """Verifies that fake images without valid headers are rejected."""
    # Valid PNG header
    valid_png = io.BytesIO(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR...")
    assert is_safe_image_stream(valid_png) is True

    # Valid JPEG header
    valid_jpeg = io.BytesIO(b"\xff\xd8\xff\xe0\x00\x10JFIF...")
    assert is_safe_image_stream(valid_jpeg) is True

    # Fake image (Executable or script renamed to .png)
    fake_exe = io.BytesIO(b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00\xff\xff")
    assert is_safe_image_stream(fake_exe) is False

    # Fake PHP shell
    fake_php = io.BytesIO(b"<?php system($_GET['cmd']); ?>")
    assert is_safe_image_stream(fake_php) is False


def test_path_traversal_in_photo_name_prevention():
    """Verifies path traversal strings are rejected or sanitized."""
    assert allowed_file("../../../etc/passwd") is False
    assert allowed_file("malicious.exe") is False
    assert allowed_file("safe_campus_pic.png") is True


def test_xss_script_injection_in_complaint(client):
    """Verifies that script injection tags in complaint search do not crash backend."""
    xss_payload = "<script>alert('XSS')</script>"
    res = client.get(f"/board?q={xss_payload}")
    assert res.status_code == 200
    # Script tag should not be rendered unescaped
    assert b"<script>alert('XSS')</script>" not in res.data or b"&lt;script&gt;" in res.data
