import pytest
import database


def test_ai_interaction_logging(client):
    """Verifies that AI conversations and triage queries are logged into the database."""
    with client.application.app_context():
        log_id = database.log_ai_interaction(
            session_id="test_session_123",
            user_query="Water leaking in hostel corridor",
            ai_response="I categorized this as a Plumbing problem with High priority.",
            intent="issue_reported",
            detected_category="Plumbing",
            detected_urgency="High"
        )
        assert log_id > 0

        logs = database.get_ai_interactions(limit=10)
        assert len(logs) > 0
        assert logs[0]["session_id"] == "test_session_123"
        assert logs[0]["detected_category"] == "Plumbing"


def test_find_duplicate_complaints(client):
    """Verifies semantic duplicate complaint detection."""
    with client.application.app_context():
        # Insert initial complaint
        database.insert_complaint(
            title="Water cooler leaking continuously",
            description="Drain valve is broken and cold water is leaking all over the floor",
            category="Plumbing",
            location="Classroom / Lecture Hall",
            room_block="Block A 2nd Floor",
            urgency="High"
        )

        # Look for duplicates with similar title & description in same location
        duplicates = database.find_duplicate_complaints(
            title="Cold water leaking from cooler",
            description="Water cooler drain leaking on 2nd floor",
            location="Classroom / Lecture Hall"
        )
        assert len(duplicates) >= 1
        assert "Water cooler" in duplicates[0]["title"]
        assert duplicates[0]["similarity_score"] > 0.3


def test_stats_cache_invalidation_lifecycle(client):
    """Verifies that in-memory stats cache updates when a new ticket is added."""
    with client.application.app_context():
        stats1 = database.get_dashboard_stats()
        initial_total = stats1["total"]

        # Insert ticket, which invalidates cache
        database.insert_complaint(
            title="Broken switch in physics lab",
            description="Switch cover broken",
            category="Electrical",
            location="Computer / Science Lab",
            room_block="Lab 4",
            urgency="Low"
        )

        stats2 = database.get_dashboard_stats()
        assert stats2["total"] == initial_total + 1
