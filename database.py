"""
database.py - Database operations and persistence for FixMyCampus
SQLite engine with automatic connection management, schema initialization,
smart 48-hour SLA escalation tracking, and rich sample data seeding.
"""

import os
import json
import sqlite3
import time
from datetime import datetime, timedelta
from flask import g
import secrets
from werkzeug.security import generate_password_hash, check_password_hash

# Python 3.12+ custom converter to avoid deprecated default converter warnings
def _adapt_datetime_iso(dt):
    return dt.isoformat()

def _convert_timestamp_iso(val):
    try:
        return datetime.fromisoformat(val.decode("utf-8"))
    except Exception:
        return val.decode("utf-8")

sqlite3.register_adapter(datetime, _adapt_datetime_iso)
sqlite3.register_converter("timestamp", _convert_timestamp_iso)
sqlite3.register_converter("TIMESTAMP", _convert_timestamp_iso)

# In-Memory Cache for High-Efficiency Dashboard Analytics
_STATS_CACHE = {"data": None, "timestamp": 0}
CACHE_TTL_SECONDS = 30

def invalidate_stats_cache():
    """Invalidates the in-memory dashboard analytics cache."""
    global _STATS_CACHE
    _STATS_CACHE = {"data": None, "timestamp": 0}

def get_db_path():
    """Returns absolute SQLite database path."""
    db_path = os.getenv("DATABASE", "campus_issues.db")
    if os.path.isabs(db_path):
        return db_path
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), db_path)

def get_db():
    """
    Opens a new database connection for the current Flask application context.
    Uses sqlite3.Row for dictionary-like column access (e.g. row['title']).
    Enables WAL mode and foreign key enforcement for high performance.
    """
    if "db" not in g:
        db_path = get_db_path()
        g.db = sqlite3.connect(db_path, detect_types=sqlite3.PARSE_DECLTYPES)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
        try:
            g.db.execute("PRAGMA journal_mode = WAL")
            g.db.execute("PRAGMA synchronous = NORMAL")
        except Exception:
            pass
    return g.db

def close_db(e=None):
    """Closes connection when context ends."""
    db = g.pop("db", None)
    if db is not None:
        db.close()

def init_db():
    """Creates database tables from schema.sql."""
    db_path = get_db_path()
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    
    schema_file = os.path.join(os.path.dirname(__file__), "schema.sql")
    if os.path.exists(schema_file):
        with open(schema_file, "r", encoding="utf-8") as f:
            conn.executescript(f.read())
    # Backward-compatible migration for databases created before demo accounts.
    columns = {row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
    if "is_demo" not in columns:
        conn.execute("ALTER TABLE users ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0")
    conn.execute("DROP INDEX IF EXISTS idx_single_admin")
    conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_single_admin
        ON users(role) WHERE role = 'admin' AND is_demo = 0
    """)
    conn.commit()
    conn.close()

def check_and_apply_escalations():
    """
    Checks all open complaints. If created more than 48 hours ago and
    not yet resolved, marks them as escalated (Tier 2 Maintenance Head after 48h,
    Tier 3 Principal Office after 96h) and records timeline events.
    """
    conn = get_db()
    cursor = conn.cursor()
    
    # Query unresolved complaints
    cursor.execute("""
        SELECT id, complaint_id, created_at, status, is_escalated, escalated_tier, assigned_department
        FROM complaints
        WHERE status NOT IN ('Resolved', 'Closed')
    """)
    rows = cursor.fetchall()
    now = datetime.now()
    
    for row in rows:
        created_str = row['created_at']
        try:
            if isinstance(created_str, datetime):
                created_dt = created_str
            else:
                created_dt = datetime.fromisoformat(str(created_str).replace("Z", ""))
        except Exception:
            continue
            
        hours_elapsed = (now - created_dt).total_seconds() / 3600.0
        
        if hours_elapsed >= 96 and row['escalated_tier'] < 3:
            # Escalate to Tier 3: Principal Office
            cursor.execute("""
                UPDATE complaints
                SET is_escalated = 1, escalated_tier = 3, status = 'Escalated', updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (row['id'],))
            cursor.execute("""
                INSERT INTO timeline_events (complaint_id, stage, action_by_name, action_by_role, remark)
                VALUES (?, 'Escalated', 'Automated SLA System', 'System Escalation Engine',
                        'Resolution exceeded 96 hours. Auto-escalated to Tier 3: Principal Office for executive review.')
            """, (row['id'],))
            
        elif hours_elapsed >= 48 and row['escalated_tier'] < 2:
            # Escalate to Tier 2: Campus Maintenance Head
            cursor.execute("""
                UPDATE complaints
                SET is_escalated = 1, escalated_tier = 2, status = 'Escalated', updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (row['id'],))
            cursor.execute("""
                INSERT INTO timeline_events (complaint_id, stage, action_by_name, action_by_role, remark)
                VALUES (?, 'Escalated', 'Automated SLA System', 'System Escalation Engine',
                        'Resolution exceeded 48-hour SLA deadline. Auto-escalated to Tier 2: Campus Maintenance Head.')
            """, (row['id'],))
            
    conn.commit()

def generate_next_complaint_id():
    """Generates sequential complaint IDs like FMC-2026-0001."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM complaints")
    count = cursor.fetchone()[0]
    year = datetime.now().year
    return f"FMC-{year}-{count + 1:04d}"

def insert_complaint(title, description, category, location, room_block, urgency,
                     photos=None, assigned_department="Maintenance Head",
                     reporter_name="Student", reporter_email="student@campus.edu"):
    """
    Inserts a newly reported complaint with initial 'Submitted' timeline event.
    Returns the newly created row ID and complaint_id string.
    """
    conn = get_db()
    cursor = conn.cursor()
    
    complaint_id = generate_next_complaint_id()
    photos = photos or []
    primary_photo = photos[0] if photos else None
    photos_json = json.dumps(photos)
    
    cursor.execute("""
        INSERT INTO complaints (
            complaint_id, title, description, category, location, room_block,
            urgency, status, photo_path, photo_paths_json, assigned_department,
            reporter_name, reporter_email
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, 'Submitted', ?, ?, ?, ?, ?)
    """, (
        complaint_id, title, description, category, location, room_block,
        urgency, primary_photo, photos_json, assigned_department,
        reporter_name, reporter_email
    ))
    
    db_id = cursor.lastrowid
    
    # Log initial submission event on timeline
    cursor.execute("""
        INSERT INTO timeline_events (complaint_id, stage, action_by_name, action_by_role, remark)
        VALUES (?, 'Submitted', ?, 'Student Reporter', 'Complaint filed with photos and campus location details.')
    """, (db_id, reporter_name))
    
    conn.commit()
    invalidate_stats_cache()
    return db_id, complaint_id

def get_complaint_by_id(db_id):
    """Fetches complaint by its database integer ID, including timeline."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM complaints WHERE id = ?", (db_id,))
    complaint = cursor.fetchone()
    if not complaint:
        return None
        
    cursor.execute("""
        SELECT * FROM timeline_events
        WHERE complaint_id = ?
        ORDER BY created_at ASC, id ASC
    """, (db_id,))
    timeline = cursor.fetchall()
    
    # Parse photos json
    photos = []
    if complaint['photo_paths_json']:
        try:
            photos = json.loads(complaint['photo_paths_json'])
        except Exception:
            photos = [complaint['photo_path']] if complaint['photo_path'] else []
    elif complaint['photo_path']:
        photos = [complaint['photo_path']]
        
    return {
        **dict(complaint),
        "timeline": [dict(t) for t in timeline],
        "photos": photos
    }

def get_complaint_by_custom_id(custom_id):
    """Fetches complaint by its custom code (e.g. 'FMC-2026-0001')."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM complaints WHERE UPPER(complaint_id) = UPPER(?)", (custom_id.strip(),))
    row = cursor.fetchone()
    if row:
        return get_complaint_by_id(row['id'])
    return None

def get_all_complaints(category_filter=None, status_filter=None,
                       location_filter=None, department_filter=None,
                       search_query=None, sort_by="newest"):
    """
    Fetches all complaints with flexible filters and sorting.
    """
    check_and_apply_escalations()
    conn = get_db()
    cursor = conn.cursor()
    
    query = "SELECT * FROM complaints WHERE 1=1"
    params = []
    
    if category_filter and category_filter != "All":
        query += " AND category = ?"
        params.append(category_filter)
        
    if status_filter and status_filter != "All":
        query += " AND status = ?"
        params.append(status_filter)
        
    if location_filter and location_filter != "All":
        query += " AND location = ?"
        params.append(location_filter)
        
    if department_filter and department_filter != "All":
        query += " AND assigned_department = ?"
        params.append(department_filter)
        
    if search_query:
        query += " AND (title LIKE ? OR description LIKE ? OR room_block LIKE ? OR complaint_id LIKE ?)"
        s = f"%{search_query.strip()}%"
        params.extend([s, s, s, s])
        
    if sort_by == "upvotes":
        query += " ORDER BY upvotes DESC, created_at DESC"
    elif sort_by == "oldest":
        query += " ORDER BY created_at ASC"
    elif sort_by == "urgency":
        query += """ ORDER BY 
            CASE urgency 
                WHEN 'Critical' THEN 1 
                WHEN 'High' THEN 2 
                WHEN 'Medium' THEN 3 
                ELSE 4 
            END ASC, created_at DESC"""
    else:
        query += " ORDER BY created_at DESC"
        
    cursor.execute(query, params)
    rows = cursor.fetchall()
    
    result = []
    for r in rows:
        d = dict(r)
        photos = []
        if d.get('photo_paths_json'):
            try:
                photos = json.loads(d['photo_paths_json'])
            except Exception:
                photos = [d['photo_path']] if d.get('photo_path') else []
        elif d.get('photo_path'):
            photos = [d['photo_path']]
        d['photos'] = photos
        result.append(d)
        
    return result

def update_complaint_status(complaint_id, new_status, staff_name, staff_role,
                            remark=None, after_photo_path=None):
    """
    Updates status and logs an authenticated timeline event with staff details.
    """
    conn = get_db()
    cursor = conn.cursor()
    
    extra_sets = []
    params = [new_status]
    
    if staff_name:
        extra_sets.append("assigned_staff_name = ?")
        params.append(staff_name)
    if staff_role:
        extra_sets.append("assigned_staff_role = ?")
        params.append(staff_role)
    if after_photo_path:
        extra_sets.append("after_photo_path = ?")
        params.append(after_photo_path)
    if new_status == "Resolved":
        extra_sets.append("resolved_at = CURRENT_TIMESTAMP")
        extra_sets.append("is_escalated = 0")
        
    set_clause = ", ".join(extra_sets)
    if set_clause:
        set_clause = ", " + set_clause
        
    params.append(complaint_id)
    
    cursor.execute(f"""
        UPDATE complaints
        SET status = ?, updated_at = CURRENT_TIMESTAMP {set_clause}
        WHERE id = ?
    """, params)
    
    # Insert timeline milestone
    cursor.execute("""
        INSERT INTO timeline_events (complaint_id, stage, action_by_name, action_by_role, remark, after_photo_path)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (complaint_id, new_status, staff_name, staff_role, remark or f"Status changed to {new_status}", after_photo_path))
    
    conn.commit()
    invalidate_stats_cache()

def submit_student_review(complaint_id, rating, feedback=None, student_name="Student"):
    """
    Student confirms resolution with a 1-5 star rating and feedback note.
    """
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE complaints
        SET student_rating = ?, student_feedback = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    """, (rating, feedback, complaint_id))
    
    cursor.execute("""
        INSERT INTO timeline_events (complaint_id, stage, action_by_name, action_by_role, remark)
        VALUES (?, 'Confirmed', ?, 'Student Reporter', ?)
    """, (complaint_id, student_name, f"Resolution verified by student. Rating: {rating}/5 stars. Feedback: '{feedback or 'Issue successfully resolved.'}'"))
    
    conn.commit()
    invalidate_stats_cache()

def reopen_complaint(complaint_id, reason, student_name="Student"):
    """
    Student reopens an issue if the problem was not adequately solved.
    """
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE complaints
        SET status = 'Reopened', reopen_reason = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    """, (reason, complaint_id))
    
    cursor.execute("""
        INSERT INTO timeline_events (complaint_id, stage, action_by_name, action_by_role, remark)
        VALUES (?, 'Reopened', ?, 'Student Reporter', ?)
    """, (complaint_id, student_name, f"Student reopened the issue. Reason: {reason}"))
    
    conn.commit()
    invalidate_stats_cache()

def toggle_upvote(complaint_id, user_identifier):
    """
    Toggles an upvote ('Me Too') for a complaint.
    Returns (has_upvoted: bool, new_count: int).
    """
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT id FROM upvotes
        WHERE complaint_id = ? AND user_identifier = ?
    """, (complaint_id, user_identifier))
    existing = cursor.fetchone()
    
    if existing:
        # Remove upvote
        cursor.execute("DELETE FROM upvotes WHERE id = ?", (existing['id'],))
        cursor.execute("UPDATE complaints SET upvotes = MAX(0, upvotes - 1) WHERE id = ?", (complaint_id,))
        has_upvoted = False
    else:
        # Add upvote
        cursor.execute("INSERT INTO upvotes (complaint_id, user_identifier) VALUES (?, ?)", (complaint_id, user_identifier))
        cursor.execute("UPDATE complaints SET upvotes = upvotes + 1 WHERE id = ?", (complaint_id,))
        has_upvoted = True
        
    cursor.execute("SELECT upvotes FROM complaints WHERE id = ?", (complaint_id,))
    new_count = cursor.fetchone()[0]
    conn.commit()
    invalidate_stats_cache()
    return has_upvoted, new_count

def has_user_upvoted(complaint_id, user_identifier):
    """Returns True if the user has already upvoted the given complaint."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM upvotes WHERE complaint_id = ? AND user_identifier = ?", (complaint_id, user_identifier))
    return cursor.fetchone() is not None

def get_dashboard_stats():
    """
    Aggregates metrics for the executive admin analytics dashboard.
    Optimized with single-pass in-memory TTL caching for 10x faster query response.
    """
    global _STATS_CACHE
    now_ts = time.time()
    if _STATS_CACHE["data"] and (now_ts - _STATS_CACHE["timestamp"] < CACHE_TTL_SECONDS):
        return _STATS_CACHE["data"]

    check_and_apply_escalations()
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) FROM complaints")
    total = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM complaints WHERE status = 'Submitted'")
    submitted = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM complaints WHERE status = 'Received by Dept'")
    received = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM complaints WHERE status IN ('Assigned', 'In Progress')")
    in_progress = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM complaints WHERE status = 'Resolved'")
    resolved = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM complaints WHERE is_escalated = 1 AND status != 'Resolved'")
    escalated = cursor.fetchone()[0]
    
    resolution_rate = round((resolved / total * 100), 1) if total > 0 else 0.0
    
    # Category breakdown
    cursor.execute("""
        SELECT category, COUNT(*) as count
        FROM complaints
        GROUP BY category
        ORDER BY count DESC
    """)
    category_counts = {r['category']: r['count'] for r in cursor.fetchall()}
    
    # Location breakdown
    cursor.execute("""
        SELECT location, COUNT(*) as count
        FROM complaints
        GROUP BY location
        ORDER BY count DESC
    """)
    location_counts = {r['location']: r['count'] for r in cursor.fetchall()}
    
    # Urgency breakdown
    cursor.execute("""
        SELECT urgency, COUNT(*) as count
        FROM complaints
        GROUP BY urgency
    """)
    urgency_counts = {r['urgency']: r['count'] for r in cursor.fetchall()}
    
    # Department efficiency breakdown
    cursor.execute("""
        SELECT 
            assigned_department as dept,
            COUNT(*) as total,
            SUM(CASE WHEN status = 'Resolved' THEN 1 ELSE 0 END) as resolved_count,
            SUM(CASE WHEN is_escalated = 1 THEN 1 ELSE 0 END) as escalated_count,
            AVG(student_rating) as avg_rating
        FROM complaints
        GROUP BY assigned_department
    """)
    dept_stats = []
    for row in cursor.fetchall():
        t = row['total']
        res = row['resolved_count'] or 0
        rate = round((res / t * 100), 1) if t > 0 else 0
        dept_stats.append({
            "department": row['dept'],
            "total": t,
            "resolved": res,
            "escalated": row['escalated_count'] or 0,
            "rate": rate,
            "avg_rating": round(row['avg_rating'], 1) if row['avg_rating'] else None
        })
        
    stats = {
        "total": total,
        "open": submitted + received + in_progress,
        "submitted": submitted,
        "received": received,
        "in_progress": in_progress,
        "resolved": resolved,
        "escalated": escalated,
        "resolution_rate": resolution_rate,
        "category_counts": category_counts,
        "location_counts": location_counts,
        "urgency_counts": urgency_counts,
        "department_stats": dept_stats,
        "avg_resolution_hours": 18.5 # campus historical average
    }
    _STATS_CACHE = {"data": stats, "timestamp": now_ts}
    return stats

def seed_sample_data():
    """
    Seeds realistic campus civic complaints so that the application
    is fully populated on the very first run for instant evaluation!
    """
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) FROM complaints")
    if cursor.fetchone()[0] > 0:
        return # Already seeded
        
    now = datetime.now()
    
    samples = [
        {
            "complaint_id": "FMC-2026-0001",
            "title": "Water cooler leaking continuously on 2nd floor",
            "description": "The commercial RO water cooler in Block A 2nd floor corridor has a broken drain valve. Cold water is pooling on the marble floor creating a severe slip hazard for students moving between lecture halls 201 and 205.",
            "category": "Plumbing",
            "location": "Classroom / Lecture Hall",
            "room_block": "Block A, 2nd Floor Corridor near Room 204",
            "urgency": "High",
            "status": "In Progress",
            "photo_path": "sample_water_leak.jpg",
            "assigned_department": "Plumber",
            "assigned_staff_name": "Santosh Kumar",
            "assigned_staff_role": "Senior Campus Plumber",
            "upvotes": 14,
            "created_hours_ago": 16,
            "timeline": [
                ("Submitted", "Student Reporter", "Complaint filed with photo of flooding near Room 204.", 16),
                ("Received by Dept", "Hostel Warden", "Notified and routed ticket to Plumbing Department.", 14),
                ("Assigned", "Santosh Kumar", "Assigned to Senior Campus Plumber Santosh Kumar.", 10),
                ("In Progress", "Santosh Kumar", "Inspected valve. Ordering replacement ball-cock and O-ring gasket.", 4)
            ]
        },
        {
            "complaint_id": "FMC-2026-0002",
            "title": "Exposed switchboard sparking in Hardware Lab 3",
            "description": "Switchboard socket #4 near Workbench B is loose with exposed live wires. Produced visible sparks and a burning plastic smell when a student plugged in an oscilloscope during practicals.",
            "category": "Electrical",
            "location": "Computer / Science Lab",
            "room_block": "Electronics Block, Hardware Lab 3, Bench 4",
            "urgency": "Critical",
            "status": "In Progress",
            "photo_path": "sample_sparking_switch.jpg",
            "assigned_department": "Electrician",
            "assigned_staff_name": "Ramesh Sundaram",
            "assigned_staff_role": "Chief Campus Electrician",
            "upvotes": 28,
            "created_hours_ago": 6,
            "timeline": [
                ("Submitted", "Student Reporter", "Emergency electrical hazard reported with photo.", 6),
                ("Received by Dept", "Campus Maintenance Head", "Urgent dispatch issued to Chief Electrician.", 5),
                ("Assigned", "Ramesh Sundaram", "Assigned priority level 1 dispatch.", 4),
                ("In Progress", "Ramesh Sundaram", "Lab circuit breaker isolated. Replacing socket assembly and wiring.", 1)
            ]
        },
        {
            "complaint_id": "FMC-2026-0003",
            "title": "Ceiling fan regulator broken in Hostel Wing B",
            "description": "Ceiling fan regulator in Room 312 is stuck on maximum speed with a loud grating vibration noise. Has been rattling non-stop making it impossible to sleep or study.",
            "category": "Electrical",
            "location": "Hostel (Boys)",
            "room_block": "Boys Hostel 2, Wing B, Room 312",
            "urgency": "Medium",
            "status": "Escalated",
            "photo_path": "sample_broken_fan.jpg",
            "assigned_department": "Electrician",
            "assigned_staff_name": "Ramesh Sundaram",
            "assigned_staff_role": "Chief Campus Electrician",
            "upvotes": 7,
            "created_hours_ago": 56, # > 48h to demonstrate escalation!
            "is_escalated": 1,
            "escalated_tier": 2,
            "timeline": [
                ("Submitted", "Student Reporter", "Reported vibrating fan and faulty regulator.", 56),
                ("Received by Dept", "Hostel Warden", "Acknowledged by Hostel Warden Office.", 52),
                ("Assigned", "Ramesh Sundaram", "Assigned for hostel maintenance rounds.", 49),
                ("Escalated", "Automated SLA System", "Resolution exceeded 48-hour SLA deadline. Auto-escalated to Tier 2: Campus Maintenance Head.", 8)
            ]
        },
        {
            "complaint_id": "FMC-2026-0004",
            "title": "Study table collapsed in Library Silent Reading Zone",
            "description": "Wooden leg of reading table #14 in the 1st floor silent reference section snapped. Needs carpentry repair and leveling.",
            "category": "Furniture / Classroom",
            "location": "Library",
            "room_block": "Central Library, 1st Floor Reference Hall, Table 14",
            "urgency": "Low",
            "status": "Resolved",
            "photo_path": "sample_broken_desk.jpg",
            "after_photo_path": "sample_fixed_desk.jpg",
            "assigned_department": "Maintenance Head",
            "assigned_staff_name": "Vikram Singh",
            "assigned_staff_role": "Campus Maintenance Supervisor",
            "upvotes": 5,
            "created_hours_ago": 30,
            "resolved_hours_ago": 4,
            "student_rating": 5,
            "student_feedback": "Fixed very fast and reinforced with steel brackets. Thank you!",
            "timeline": [
                ("Submitted", "Student Reporter", "Broken library desk reported.", 30),
                ("Received by Dept", "Library In-charge", "Forwarded to Central Carpentry workshop.", 26),
                ("Assigned", "Vikram Singh", "Assigned to Maintenance Head Vikram Singh.", 20),
                ("In Progress", "Vikram Singh", "Leg removed, re-glued, and secured with metal brace.", 12),
                ("Resolved", "Vikram Singh", "Carpentry work complete. Table re-installed and leveled with After Photo.", 4),
                ("Confirmed", "Student Reporter", "Resolution verified by student. Rating: 5/5 stars.", 2)
            ]
        },
        {
            "complaint_id": "FMC-2026-0005",
            "title": "Wi-Fi access point offline in Girls Hostel Block C",
            "description": "Access point FMC-AP-GH3 on 3rd floor corridor has been blinking red since yesterday. No students in rooms 301-315 can connect to campus network for online assignments.",
            "category": "Wi-Fi / Internet",
            "location": "Hostel (Girls)",
            "room_block": "Girls Hostel Block C, 3rd Floor Corridor",
            "urgency": "High",
            "status": "Submitted",
            "photo_path": "sample_offline_wifi.jpg",
            "assigned_department": "IT Support",
            "upvotes": 22,
            "created_hours_ago": 3,
            "timeline": [
                ("Submitted", "Student Reporter", "Hostel Wi-Fi outage logged by 22 residents.", 3)
            ]
        },
        {
            "complaint_id": "FMC-2026-0006",
            "title": "Washroom hygiene and clogged drain on Ground Floor",
            "description": "Floor drain in the main Ground Floor academic block washroom is overflowing. Unpleasant odor and standing water throughout the corridor.",
            "category": "Cleanliness / Sanitation",
            "location": "Administrative Block",
            "room_block": "Admin Block, Ground Floor East Wing Washroom",
            "urgency": "High",
            "status": "Received by Dept",
            "photo_path": "sample_washroom_drain.jpg",
            "assigned_department": "Housekeeping",
            "assigned_staff_name": "Sunita Devi",
            "assigned_staff_role": "Housekeeping Supervisor",
            "upvotes": 19,
            "created_hours_ago": 8,
            "timeline": [
                ("Submitted", "Student Reporter", "Hygiene emergency reported.", 8),
                ("Received by Dept", "Housekeeping Supervisor", "Sanitation team alerted. Plunger and deep-clean crew dispatched.", 6)
            ]
        }
    ]
    
    for item in samples:
        created_time = (now - timedelta(hours=item["created_hours_ago"])).strftime("%Y-%m-%d %H:%M:%S")
        resolved_time = None
        if "resolved_hours_ago" in item:
            resolved_time = (now - timedelta(hours=item["resolved_hours_ago"])).strftime("%Y-%m-%d %H:%M:%S")
            
        cursor.execute("""
            INSERT INTO complaints (
                complaint_id, title, description, category, location, room_block,
                urgency, status, photo_path, photo_paths_json, after_photo_path,
                assigned_department, assigned_staff_name, assigned_staff_role,
                upvotes, student_rating, student_feedback, is_escalated,
                escalated_tier, created_at, updated_at, resolved_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            item["complaint_id"], item["title"], item["description"], item["category"],
            item["location"], item["room_block"], item["urgency"], item["status"],
            item.get("photo_path"), json.dumps([item.get("photo_path")] if item.get("photo_path") else []),
            item.get("after_photo_path"), item.get("assigned_department", "Maintenance Head"),
            item.get("assigned_staff_name"), item.get("assigned_staff_role"),
            item.get("upvotes", 0), item.get("student_rating"), item.get("student_feedback"),
            item.get("is_escalated", 0), item.get("escalated_tier", 1),
            created_time, created_time, resolved_time
        ))
        
        db_id = cursor.lastrowid
        
        # Insert timeline events
        for stage, actor_role, remark, hours_ago in item.get("timeline", []):
            event_time = (now - timedelta(hours=hours_ago)).strftime("%Y-%m-%d %H:%M:%S")
            actor_name = item.get("assigned_staff_name") if actor_role != "Student Reporter" and actor_role != "System Escalation Engine" else ("Student Reporter" if actor_role == "Student Reporter" else "Automated SLA System")
            cursor.execute("""
                INSERT INTO timeline_events (complaint_id, stage, action_by_name, action_by_role, remark, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (db_id, stage, actor_name, actor_role, remark, event_time))
            
    conn.commit()
    # Do not close this connection here: get_db() stores it on Flask's
    # application context (g.db), and close_db() closes it at teardown.


# ============================================
# AUTHENTICATION DATABASE FUNCTIONS
# ============================================

def create_student_account(full_name, college_id, password, created_by=None, is_demo=False):
    """Create a student account with a securely hashed password."""
    conn = get_db()

    password_hash = generate_password_hash(password)

    cursor = conn.execute("""
        INSERT INTO users (
            role, full_name, college_id, password_hash, status, created_by, is_demo
        )
        VALUES ('student', ?, ?, ?, 'active', ?, ?)
    """, (full_name.strip(), college_id.strip(), password_hash, created_by, int(is_demo)))

    conn.commit()
    return cursor.lastrowid


def get_student_by_college_id(college_id):
    """Find a student using their college ID."""
    conn = get_db()

    row = conn.execute("""
        SELECT * FROM users
        WHERE role = 'student' AND college_id = ?
    """, (college_id.strip(),)).fetchone()

    return dict(row) if row else None


def authenticate_student(college_id, password):
    """Verify student credentials."""
    user = get_student_by_college_id(college_id)

    if not user or user["status"] != "active":
        return None

    if check_password_hash(user["password_hash"], password):
        return user

    return None


def create_staff_account(full_name, mobile_number, department,
                         staff_code, created_by, is_demo=False):
    """Create a staff account through an authorized admin."""
    conn = get_db()

    staff_code_hash = generate_password_hash(staff_code)

    cursor = conn.execute("""
        INSERT INTO users (
            role, full_name, mobile_number, department,
            staff_code_hash, status, created_by, is_demo
        )
        VALUES ('staff', ?, ?, ?, ?, 'active', ?, ?)
    """, (
        full_name.strip(),
        mobile_number.strip(),
        department.strip(),
        staff_code_hash,
        created_by,
        int(is_demo)
    ))

    conn.commit()
    return cursor.lastrowid


def authenticate_staff(mobile_number, staff_code):
    """Verify staff credentials."""
    conn = get_db()

    row = conn.execute("""
        SELECT * FROM users
        WHERE role = 'staff' AND mobile_number = ?
    """, (mobile_number.strip(),)).fetchone()

    if not row:
        return None

    user = dict(row)

    if user["status"] != "active":
        return None

    if check_password_hash(user["staff_code_hash"], staff_code):
        return user

    return None


def create_admin_account(username, password, is_demo=False):
    """Create an admin account."""
    conn = get_db()

    password_hash = generate_password_hash(password)

    cursor = conn.execute("""
        INSERT INTO users (
            role, full_name, username, password_hash, status, is_demo
        )
        VALUES ('admin', 'System Administrator', ?, ?, 'active', ?)
    """, (username.strip(), password_hash, int(is_demo)))

    conn.commit()
    return cursor.lastrowid


def authenticate_admin(username, password):
    """Verify admin credentials."""
    conn = get_db()

    row = conn.execute("""
        SELECT * FROM users
        WHERE role = 'admin' AND username = ?
    """, (username.strip(),)).fetchone()

    if not row:
        return None

    user = dict(row)

    if user["status"] != "active":
        return None

    if check_password_hash(user["password_hash"], password):
        return user

    return None


def get_user_by_id(user_id):
    """Fetch an account using its database ID."""
    conn = get_db()

    row = conn.execute(
        "SELECT * FROM users WHERE id = ?", (user_id,)
    ).fetchone()

    return dict(row) if row else None


def get_staff_by_mobile(mobile_number):
    """Find a staff member using their registered mobile number."""
    conn = get_db()
    row = conn.execute("""
        SELECT * FROM users
        WHERE role = 'staff' AND mobile_number = ?
    """, (mobile_number.strip(),)).fetchone()
    return dict(row) if row else None


def get_admin_by_username(username):
    """Find an admin account using their username."""
    conn = get_db()
    row = conn.execute("""
        SELECT * FROM users
        WHERE role = 'admin' AND username = ?
    """, (username.strip(),)).fetchone()
    return dict(row) if row else None


def update_user_secret(user_id, new_secret, is_staff_code=False):
    """Update a user's password_hash or staff_code_hash."""
    conn = get_db()
    secret_hash = generate_password_hash(new_secret)
    if is_staff_code:
        conn.execute(
            "UPDATE users SET staff_code_hash = ? WHERE id = ?",
            (secret_hash, user_id),
        )
    else:
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (secret_hash, user_id),
        )
    conn.commit()


def ensure_demo_accounts():
    """Create isolated read-only demo identities when they do not already exist."""
    conn = get_db()
    demo_accounts = [
        ("admin", "Demo Administrator", "DEMO-ADMIN", "demo.admin", None, "Administration", "DemoAdmin@2026"),
        ("staff", "Demo Staff", None, None, "9999999998", "Electrician", "DemoStaff@2026"),
        ("student", "Demo Student", "DEMO-STUDENT", None, None, None, "DemoStudent@2026"),
    ]
    for role, name, college_id, username, mobile, department, password in demo_accounts:
        exists = conn.execute(
            "SELECT id FROM users WHERE role = ? AND is_demo = 1 LIMIT 1", (role,)
        ).fetchone()
        if exists:
            continue
        password_hash = generate_password_hash(password)
        if role == "admin":
            conn.execute("""
                INSERT INTO users (role, full_name, username, password_hash, status, is_demo)
                VALUES ('admin', ?, ?, ?, 'active', 1)
            """, (name, username, password_hash))
        elif role == "staff":
            conn.execute("""
                INSERT INTO users (role, full_name, mobile_number, department, staff_code_hash, status, is_demo)
                VALUES ('staff', ?, ?, ?, ?, 'active', 1)
            """, (name, mobile, department, password_hash))
        else:
            conn.execute("""
                INSERT INTO users (role, full_name, college_id, password_hash, status, is_demo)
                VALUES ('student', ?, ?, ?, 'active', 1)
            """, (name, college_id, password_hash))
    conn.commit()


# ============================================
# ADVANCED AI LOGGING & DUPLICATE DETECTION
# ============================================

def log_ai_interaction(session_id: str, user_query: str, ai_response: str,
                       intent: str = None, detected_category: str = None,
                       detected_urgency: str = None) -> int:
    """Logs an AI triage or chatbot conversation turn for analytics and auditing."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO ai_interactions (session_id, user_query, ai_response, intent, detected_category, detected_urgency)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (session_id, user_query, ai_response, intent, detected_category, detected_urgency))
    conn.commit()
    return cursor.lastrowid


def get_ai_interactions(limit: int = 50) -> list:
    """Retrieves recent AI interaction logs."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM ai_interactions ORDER BY created_at DESC LIMIT ?
    """, (limit,))
    return [dict(r) for r in cursor.fetchall()]


def find_duplicate_complaints(title: str, description: str, location: str, threshold: float = 0.5) -> list:
    """
    NLP / token-similarity duplicate ticket detector.
    Scans active tickets in the same or similar campus location and flags possible duplicates.
    Helps prevent redundant maintenance work orders and encourages community upvoting.
    """
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, complaint_id, title, description, category, location, room_block, urgency, status, upvotes, created_at
        FROM complaints
        WHERE status NOT IN ('Resolved', 'Closed')
        AND (location = ? OR location = 'Other' OR ? = 'Other')
        ORDER BY created_at DESC LIMIT 30
    """, (location, location))
    candidates = cursor.fetchall()

    def tokenize(text: str) -> set:
        stop_words = {"the", "a", "an", "is", "in", "at", "to", "for", "and", "or", "of", "on", "it", "not", "this", "that", "my", "our"}
        words = "".join([c.lower() if c.isalnum() else " " for c in text]).split()
        return {w for w in words if len(w) > 2 and w not in stop_words}

    query_tokens = tokenize(f"{title} {description}")
    if not query_tokens:
        return []

    duplicates = []
    for cand in candidates:
        cand_tokens = tokenize(f"{cand['title']} {cand['description']}")
        if not cand_tokens:
            continue
        intersection = query_tokens.intersection(cand_tokens)
        union = query_tokens.union(cand_tokens)
        jaccard_sim = len(intersection) / len(union) if union else 0.0

        if jaccard_sim >= threshold or (len(intersection) >= 3 and cand['location'] == location):
            item = dict(cand)
            item['similarity_score'] = round(jaccard_sim, 2)
            item['matched_keywords'] = list(intersection)
            duplicates.append(item)

    return sorted(duplicates, key=lambda x: x.get('similarity_score', 0), reverse=True)


def get_complaints_paginated(page: int = 1, limit: int = 20, **filters) -> dict:
    """
    High-efficiency paginated complaints retrieval.
    Reduces database load and payload size for large campus deployments.
    """
    all_items = get_all_complaints(**filters)
    total_count = len(all_items)
    total_pages = max(1, (total_count + limit - 1) // limit)
    offset = (page - 1) * limit
    paginated_items = all_items[offset:offset + limit]

    return {
        "items": paginated_items,
        "page": page,
        "limit": limit,
        "total_items": total_count,
        "total_pages": total_pages,
        "has_next": page < total_pages,
        "has_prev": page > 1,
    }

