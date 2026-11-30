import json
import pytest


def test_api_health_endpoint(client):
    """Verifies service health check API."""
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "healthy"
    assert data["ai_engine_ready"] is True


def test_api_stats_endpoint(client):
    """Verifies analytics metrics API."""
    res = client.get("/api/stats")
    assert res.status_code == 200
    data = res.get_json()
    assert "total" in data
    assert "resolution_rate" in data
    assert "category_counts" in data


def test_api_ai_suggest_endpoint(client):
    """Verifies AI auto-assist suggestion API."""
    res = client.post("/api/ai/suggest", json={
        "description": "The bathroom tap is leaking continuously in Room 102"
    })
    assert res.status_code == 200
    data = res.get_json()
    assert data["success"] is True
    assert data["category"] == "Plumbing"
    assert data["suggestedDepartment"] == "Plumber"


def test_api_ai_chat_endpoint(client):
    """Verifies conversational AI Chatbot API."""
    res = client.post("/api/ai/chat", json={
        "query": "How do I report a new complaint?"
    })
    assert res.status_code == 200
    data = res.get_json()
    assert data["success"] is True
    assert "Report Issue" in data["reply"]
    assert data["intent"] == "reporting_issue"


def test_api_ai_duplicates_endpoint(client):
    """Verifies duplicate ticket detection API."""
    res = client.post("/api/ai/duplicates", json={
        "title": "Water cooler leaking",
        "description": "Cold water leaking on floor",
        "location": "Classroom / Lecture Hall"
    })
    assert res.status_code == 200
    data = res.get_json()
    assert data["success"] is True
    assert "duplicates" in data


def test_api_upvote_endpoint(client):
    """Verifies AJAX upvote endpoint."""
    res = client.post("/api/complaints/1/upvote")
    assert res.status_code == 200
    data = res.get_json()
    assert data["success"] is True
    assert "has_upvoted" in data
    assert "upvotes" in data


def test_api_csv_export_endpoint(admin_client):
    """Verifies CSV export endpoint for administrators."""
    res = admin_client.get("/api/complaints/export/csv")
    assert res.status_code == 200
    assert res.headers.get("Content-Type") == "text/csv; charset=utf-8"
    assert b"Complaint ID" in res.data
    assert b"Category" in res.data


def test_api_404_json_error(client):
    """Ensures missing API routes return structured JSON error rather than HTML."""
    res = client.get("/api/this-endpoint-does-not-exist")
    assert res.status_code == 404
    data = res.get_json()
    assert "error" in data
