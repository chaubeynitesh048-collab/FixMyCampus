from datetime import datetime, timedelta
import pytest
import database


def test_48_hour_tier_2_escalation(client):
    """Ensures tickets pending past 48 hours automatically escalate to Tier 2."""
    with client.application.app_context():
        conn = database.get_db()
        cursor = conn.cursor()

        # Insert a ticket with created_at 50 hours in the past
        past_time = (datetime.now() - timedelta(hours=50)).isoformat()
        cursor.execute("""
            INSERT INTO complaints (
                complaint_id, title, description, category, location, room_block,
                urgency, status, assigned_department, is_escalated, escalated_tier, created_at
            ) VALUES ('FMC-TEST-SLA-48', 'Broken Main Gate Lock', 'Overdue ticket',
                     'Safety & Security', 'Ground / Sports Complex', 'Main Gate',
                     'High', 'Submitted', 'Principal Office', 0, 1, ?)
        """, (past_time,))
        conn.commit()

        # Trigger SLA check
        database.check_and_apply_escalations()

        ticket = database.get_complaint_by_custom_id("FMC-TEST-SLA-48")
        assert ticket is not None
        assert ticket["is_escalated"] == 1
        assert ticket["escalated_tier"] >= 2
        assert ticket["status"] == "Escalated"


def test_96_hour_tier_3_escalation(client):
    """Ensures tickets pending past 96 hours escalate to Tier 3 (Executive / Principal Office)."""
    with client.application.app_context():
        conn = database.get_db()
        cursor = conn.cursor()

        # Insert a ticket with created_at 100 hours in the past
        past_time = (datetime.now() - timedelta(hours=100)).isoformat()
        cursor.execute("""
            INSERT INTO complaints (
                complaint_id, title, description, category, location, room_block,
                urgency, status, assigned_department, is_escalated, escalated_tier, created_at
            ) VALUES ('FMC-TEST-SLA-96', 'Severely Flooded Basement', 'Crucial delay',
                     'Plumbing', 'Administrative Block', 'Basement Sub-floor',
                     'Critical', 'In Progress', 'Plumber', 0, 1, ?)
        """, (past_time,))
        conn.commit()

        # Trigger SLA check
        database.check_and_apply_escalations()

        ticket = database.get_complaint_by_custom_id("FMC-TEST-SLA-96")
        assert ticket is not None
        assert ticket["is_escalated"] == 1
        assert ticket["escalated_tier"] == 3
        assert ticket["status"] == "Escalated"


def test_resolved_tickets_do_not_escalate(client):
    """Ensures that tickets already marked Resolved are exempt from SLA escalation."""
    with client.application.app_context():
        conn = database.get_db()
        cursor = conn.cursor()

        past_time = (datetime.now() - timedelta(hours=120)).isoformat()
        cursor.execute("""
            INSERT INTO complaints (
                complaint_id, title, description, category, location, room_block,
                urgency, status, assigned_department, is_escalated, escalated_tier, created_at
            ) VALUES ('FMC-TEST-RESOLVED', 'Fixed light bulb', 'Already solved',
                     'Electrical', 'Library', 'Stack Room',
                     'Low', 'Resolved', 'Electrician', 0, 1, ?)
        """, (past_time,))
        conn.commit()

        database.check_and_apply_escalations()

        ticket = database.get_complaint_by_custom_id("FMC-TEST-RESOLVED")
        assert ticket["is_escalated"] == 0
        assert ticket["status"] == "Resolved"
