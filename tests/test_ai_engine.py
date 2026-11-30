import pytest
import ai_engine


def test_classify_electrical_critical_hazard():
    """Tests that spark/shock triggers Electrical category with Critical urgency."""
    res = ai_engine.classify_issue("The switchboard is sparking with smoke in Lab 3 exposed wires")
    assert res["success"] is True
    assert res["category"] == "Electrical"
    assert res["urgency"] == "Critical"
    assert res["suggestedDepartment"] == "Electrician"
    assert "suggestedTitle" in res
    assert res["confidence"] >= 0.5


def test_classify_plumbing_leak():
    """Tests water leak categorization and routing."""
    res = ai_engine.classify_issue("Water pipe burst in washroom second floor overflow")
    assert res["success"] is True
    assert res["category"] == "Plumbing"
    assert res["suggestedDepartment"] == "Plumber"
    assert res["urgency"] in ("High", "Critical")


def test_classify_wifi_it_issue():
    """Tests Wi-Fi connectivity and captive portal detection."""
    res = ai_engine.classify_issue("Wi-Fi network router is down no internet access in library")
    assert res["success"] is True
    assert res["category"] == "Wi-Fi / Internet"
    assert res["suggestedDepartment"] == "IT Support"


def test_classify_cleanliness_housekeeping():
    """Tests pest and dustbin waste categorization."""
    res = ai_engine.classify_issue("Garbage dustbin overflowing foul smell pest in hostel corridor")
    assert res["success"] is True
    assert res["category"] == "Cleanliness / Sanitation"
    assert res["suggestedDepartment"] == "Housekeeping"


def test_ai_chat_sla_query():
    """Verifies that the chatbot answers 48-hour SLA questions accurately."""
    res = ai_engine.ai_chat_response("What happens after 48 hours if my ticket is not resolved?")
    assert res["success"] is True
    assert "48" in res["reply"]
    assert "Tier 2" in res["reply"]
    assert res["intent"] == "escalation_sla"


def test_ai_chat_emergency_directory():
    """Verifies emergency contacts retrieval."""
    res = ai_engine.ai_chat_response("Give me campus emergency hospital and ambulance numbers")
    assert res["success"] is True
    assert "Emergency" in res["reply"]
    assert "108" in res["reply"] or "100" in res["reply"]


def test_ai_chat_direct_complaint_drafting():
    """Verifies that describing a broken item automatically creates a draft ticket."""
    res = ai_engine.ai_chat_response("The ceiling fan in Room 204 is sparking and making noise")
    assert res["success"] is True
    assert res["draftTicket"] is not None
    assert res["draftTicket"]["category"] == "Electrical"
    assert res["draftTicket"]["suggestedDepartment"] == "Electrician"


def test_technician_solution_copilot():
    """Verifies staff technician procedural copilot guidelines."""
    guide = ai_engine.technician_solution_copilot(
        category="Electrical",
        urgency="Critical",
        description="Burnt switchboard"
    )
    assert guide["success"] is True
    assert len(guide["steps"]) > 0
    assert len(guide["requiredTools"]) > 0
    assert "safetyCaution" in guide
