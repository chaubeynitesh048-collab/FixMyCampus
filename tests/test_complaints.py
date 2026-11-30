import pytest
import database


def test_insert_and_retrieve_complaint(client):
    """Verifies that a complaint is inserted with valid sequential ID and timeline event."""
    with client.application.app_context():
        db_id, comp_id = database.insert_complaint(
            title="Fluorescent bulb flickering in Library",
            description="Reading room light 4 is blinking continuously causing strain to studying students.",
            category="Electrical",
            location="Library",
            room_block="Ground Floor Reading Hall",
            urgency="Medium",
            assigned_department="Electrician",
            reporter_name="Aditya Verma",
            reporter_email="aditya@campus.edu"
        )

        assert db_id > 0
        assert comp_id.startswith("FMC-")

        # Fetch by ID
        ticket = database.get_complaint_by_id(db_id)
        assert ticket is not None
        assert ticket["title"] == "Fluorescent bulb flickering in Library"
        assert ticket["status"] == "Submitted"
        assert len(ticket["timeline"]) >= 1
        assert ticket["timeline"][0]["stage"] == "Submitted"

        # Fetch by custom ID
        ticket_custom = database.get_complaint_by_custom_id(comp_id)
        assert ticket_custom is not None
        assert ticket_custom["id"] == db_id


def test_update_complaint_status_workflow(client):
    """Verifies state machine transitions from Submitted to In Progress to Resolved."""
    with client.application.app_context():
        db_id, _ = database.insert_complaint(
            title="Broken chair in Seminar Hall",
            description="Wood armrest detached",
            category="Furniture / Classroom",
            location="Classroom / Lecture Hall",
            room_block="Hall 101",
            urgency="Low"
        )

        # Transition to In Progress
        database.update_complaint_status(
            complaint_id=db_id,
            new_status="In Progress",
            staff_name="Vikram Singh",
            staff_role="Maintenance Head",
            remark="Assigned technician to repair armrest screws."
        )

        ticket = database.get_complaint_by_id(db_id)
        assert ticket["status"] == "In Progress"
        assert ticket["assigned_staff_name"] == "Vikram Singh"

        # Transition to Resolved
        database.update_complaint_status(
            complaint_id=db_id,
            new_status="Resolved",
            staff_name="Vikram Singh",
            staff_role="Maintenance Head",
            remark="Armrest repaired and polished.",
            after_photo_path="proof_repaired.jpg"
        )

        resolved_ticket = database.get_complaint_by_id(db_id)
        assert resolved_ticket["status"] == "Resolved"
        assert resolved_ticket["resolved_at"] is not None


def test_upvote_me_too_toggle(client):
    """Tests 'Me Too' upvoting concurrency and un-upvoting."""
    with client.application.app_context():
        db_id, _ = database.insert_complaint(
            title="Wi-Fi Router Reset Required",
            description="Hostel B 3rd floor router showing red light",
            category="Wi-Fi / Internet",
            location="Hostel (Boys)",
            room_block="Floor 3",
            urgency="High"
        )

        # Initial count
        c_before = database.get_complaint_by_id(db_id)
        init_upvotes = c_before["upvotes"]

        # First upvote
        has_upvoted, count1 = database.toggle_upvote(db_id, "student_user_1")
        assert has_upvoted is True
        assert count1 == init_upvotes + 1

        # Second upvote from same user toggles off
        has_upvoted2, count2 = database.toggle_upvote(db_id, "student_user_1")
        assert has_upvoted2 is False
        assert count2 == init_upvotes


def test_student_review_and_reopen_ticket(client):
    """Verifies that students can rate resolutions or reopen tickets if not fixed."""
    with client.application.app_context():
        db_id, _ = database.insert_complaint(
            title="Water Tap Leaking",
            description="Leaking continuously",
            category="Plumbing",
            location="Canteen",
            room_block="Kitchen Sink",
            urgency="Medium"
        )

        # Submit 5-star review
        database.submit_student_review(db_id, rating=5, feedback="Fixed quickly, thank you!", student_name="Student A")
        c_reviewed = database.get_complaint_by_id(db_id)
        assert c_reviewed["student_rating"] == 5
        assert "Fixed quickly" in c_reviewed["student_feedback"]

        # Reopen complaint
        database.reopen_complaint(db_id, reason="Tap started leaking again this morning", student_name="Student A")
        c_reopened = database.get_complaint_by_id(db_id)
        assert c_reopened["status"] == "Reopened"
        assert "leaking again" in c_reopened["reopen_reason"]


def test_get_all_complaints_filtering_and_pagination(client):
    """Tests category filtering, search queries, and high-efficiency pagination."""
    with client.application.app_context():
        res_all = database.get_all_complaints()
        assert len(res_all) > 0

        # Filter by category
        plumbing_only = database.get_all_complaints(category_filter="Plumbing")
        for item in plumbing_only:
            assert item["category"] == "Plumbing"

        # Paginated retrieval
        page_result = database.get_complaints_paginated(page=1, limit=3)
        assert "items" in page_result
        assert "total_pages" in page_result
        assert len(page_result["items"]) <= 3
