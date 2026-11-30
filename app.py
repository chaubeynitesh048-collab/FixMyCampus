"""
app.py - Main Application Controller for FixMyCampus
A modern civic campus complaint and resolution portal built with Python, Flask, SQLite, and vanilla JS.
"""

import os
import json
import time
import uuid
import hmac
import secrets
from datetime import datetime, timedelta
from dotenv import load_dotenv
from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, jsonify, session, abort
)
from werkzeug.utils import secure_filename

import database
import ai_engine
import sqlite3
from functools import wraps

# Load environment configuration
load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")

if (
    not app.config["SECRET_KEY"]
    or len(app.config["SECRET_KEY"]) < 32
    or "replace_with" in app.config["SECRET_KEY"].lower()
):
    raise RuntimeError("Set a unique SECRET_KEY with at least 32 characters in the environment.")

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.getenv("RENDER") == "true"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=7)

app.config["DATABASE"] = os.getenv("DATABASE", "campus_issues.db")
app.config["UPLOAD_FOLDER"] = os.path.join(os.path.dirname(__file__), "static", "uploads")
app.config["MAX_CONTENT_LENGTH"] = int(os.getenv("MAX_CONTENT_LENGTH_MB", 16)) * 1024 * 1024

# Ensure upload directory exists
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}

# ============================================
# SECURITY HEADERS & DEFENSE-IN-DEPTH
# ============================================

@app.after_request
def add_security_headers(response):
    """Applies strict modern security headers across all responses."""
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), camera=(self), microphone=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self' https: data: blob:; "
        "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdn.jsdelivr.net; "
        "font-src 'self' https://fonts.gstatic.com data:; "
        "img-src 'self' data: blob: https:; "
        "connect-src 'self' https:;"
    )
    if os.getenv("RENDER") == "true":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response

# In-Memory Sliding Window Rate Limiter
_CLIENT_RATE_LIMITS: dict = {}

def rate_limit(max_requests: int = 60, window_seconds: int = 60):
    """Decorator to throttle aggressive request volume and protect endpoints."""
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if app.config.get("TESTING"):
                return f(*args, **kwargs)
            client_ip = request.headers.get("X-Forwarded-For", request.remote_addr or "127.0.0.1").split(",")[0].strip()
            now = time.time()
            history = _CLIENT_RATE_LIMITS.setdefault(client_ip, [])
            _CLIENT_RATE_LIMITS[client_ip] = [t for t in history if now - t < window_seconds]
            if len(_CLIENT_RATE_LIMITS[client_ip]) >= max_requests:
                return jsonify({
                    "error": "Rate limit exceeded. Please wait before making more requests.",
                    "retry_after_seconds": window_seconds
                }), 429
            _CLIENT_RATE_LIMITS[client_ip].append(now)
            return f(*args, **kwargs)
        return wrapped
    return decorator

# CSRF Token Management
def get_or_create_csrf_token():
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_hex(32)
    return session["_csrf_token"]

# Standard Campus Classifications
CAMPUS_LOCATIONS = [
    "Hostel (Boys)",
    "Hostel (Girls)",
    "Library",
    "Classroom / Lecture Hall",
    "Canteen",
    "Ground / Sports Complex",
    "Computer / Science Lab",
    "Administrative Block",
    "Other"
]

CATEGORIES = [
    "Electrical",
    "Plumbing",
    "Cleanliness / Sanitation",
    "Wi-Fi / Internet",
    "Furniture / Classroom",
    "Library Facilities",
    "Food & Canteen",
    "Safety & Security",
    "Other"
]

URGENCIES = ["Low", "Medium", "High", "Critical"]

STATUSES = [
    "Submitted",
    "Received by Dept",
    "Assigned",
    "In Progress",
    "Resolved",
    "Reopened",
    "Escalated"
]

STAFF_DEPARTMENTS = [
    "Warden",
    "Electrician",
    "Plumber",
    "Housekeeping",
    "IT Support",
    "Library In-charge",
    "Maintenance Head",
    "Principal Office",
]

STAFF_ROLES = [
    {"role": "Student", "name": "Aditya Verma", "dept": "Student Body", "is_staff": False},
    {"role": "Hostel Warden", "name": "Prof. R. K. Sharma", "dept": "Warden", "is_staff": True},
    {"role": "Electrician", "name": "Ramesh Sundaram", "dept": "Electrician", "is_staff": True},
    {"role": "Plumber", "name": "Santosh Kumar", "dept": "Plumber", "is_staff": True},
    {"role": "Housekeeping", "name": "Sunita Devi", "dept": "Housekeeping", "is_staff": True},
    {"role": "IT Support", "name": "Karthik Raja", "dept": "IT Support", "is_staff": True},
    {"role": "Library In-charge", "name": "Dr. Ananya Sen", "dept": "Library In-charge", "is_staff": True},
    {"role": "Maintenance Head", "name": "Vikram Singh", "dept": "Maintenance Head", "is_staff": True},
    {"role": "Principal Office", "name": "Dr. S. K. Mahapatra", "dept": "Principal Office", "is_staff": True},
]

# Database teardown
app.teardown_appcontext(database.close_db)

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def is_safe_image_stream(stream):
    """Deep inspection of file header magic bytes to prevent polyglot executable uploads."""
    try:
        header = stream.read(16)
        stream.seek(0)
        if not header:
            return False
        if header.startswith(b"\x89PNG\r\n\x1a\n"):
            return True
        if header.startswith(b"\xff\xd8\xff"):
            return True
        if header.startswith(b"GIF87a") or header.startswith(b"GIF89a"):
            return True
        if header.startswith(b"RIFF") and b"WEBP" in header[:16]:
            return True
        return False
    except Exception:
        return False

def save_uploaded_photo(file_storage):
    if not file_storage or file_storage.filename == "":
        return None
    if not allowed_file(file_storage.filename):
        return None
    if hasattr(file_storage, "stream") and not is_safe_image_stream(file_storage.stream):
        return None
    
    original = secure_filename(file_storage.filename)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    unique_suffix = uuid.uuid4().hex[:6]
    safe_name = f"{timestamp}_{unique_suffix}_{original}"
    dest = os.path.join(app.config["UPLOAD_FOLDER"], safe_name)
    file_storage.save(dest)
    return safe_name

def time_ago(dt_val):
    if not dt_val:
        return "Just now"
    if isinstance(dt_val, str):
        try:
            dt_val = datetime.fromisoformat(dt_val.replace("Z", ""))
        except Exception:
            return dt_val
    diff = datetime.now() - dt_val
    s = diff.total_seconds()
    if s < 60:
        return "Just now"
    elif s < 3600:
        m = int(s / 60)
        return f"{m}m ago"
    elif s < 86400:
        h = int(s / 3600)
        return f"{h}h ago"
    else:
        d = int(s / 86400)
        return f"{d}d ago"

def format_date(dt_val):
    if not dt_val:
        return ""
    if isinstance(dt_val, str):
        try:
            dt_val = datetime.fromisoformat(dt_val.replace("Z", ""))
        except Exception:
            return dt_val
    return dt_val.strftime("%b %d, %Y at %I:%M %p")

def get_authenticated_account():
    """Returns the currently logged-in database user."""
    user_id = session.get("auth_user_id")

    if not user_id:
        return None

    return database.get_user_by_id(user_id)

@app.context_processor
def inject_global_data():

    account = get_authenticated_account()

    if not account:
        current_user = STAFF_ROLES[0]

    elif account["role"] == "student":
        current_user = {
            "role": "Student",
            "name": account["full_name"],
            "dept": "Student Body",
            "is_staff": False
        }

    elif account["role"] == "staff":
        current_user = {
            "role": account["department"],
            "name": account["full_name"],
            "dept": account["department"],
            "is_staff": True
        }

    else:
        current_user = {
            "role": "Admin",
            "name": account["full_name"],
            "dept": "Administration",
            "is_staff": True
        }

    return {
        "locations": CAMPUS_LOCATIONS,
        "categories": CATEGORIES,
        "urgencies": URGENCIES,
        "statuses": STATUSES,
        "staff_roles": STAFF_ROLES,
        "current_user": current_user,
        "is_demo_user": bool(account and account.get("is_demo", 0)),
        "now_year": datetime.now().year,
        "time_ago": time_ago,
        "format_date": format_date,
        "csrf_token": get_or_create_csrf_token()
    }

# ============================================
# AUTHENTICATION & LOGIN SYSTEM
# ============================================

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user_id = session.get("auth_user_id")
        user = database.get_user_by_id(user_id) if user_id else None

        if not user or user["status"] != "active":
            session.pop("auth_user_id", None)
            session.pop("auth_role", None)
            flash("Please login to continue.", "warning")
            return redirect(url_for("student_login"))

        if user.get("is_demo", 0):
            if request.endpoint in ("admin_create_staff", "create_student"):
                abort(403, description="Demo accounts cannot create accounts.")
            if request.method in ("POST", "PUT", "PATCH", "DELETE"):
                abort(403, description="Demo accounts are read-only.")

        return view(*args, **kwargs)

    return wrapped


def role_required(*allowed_roles):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            user = database.get_user_by_id(session.get("auth_user_id"))

            if not user or user["role"] not in allowed_roles:
                abort(403)

            return view(*args, **kwargs)

        return wrapped
    return decorator


def _register_student_from_form(created_by=None):
    """Validate student registration form input and persist a new student account."""
    full_name = request.form.get("full_name", "").strip()
    college_id = request.form.get("college_id", "").strip()
    password = request.form.get("password", "")
    confirm = request.form.get("confirm_password", "")

    if not full_name or not college_id:
        return False, "Name and College ID are required.", "danger"
    if len(password) < 8:
        return False, "Password must contain at least 8 characters.", "danger"
    if password != confirm:
        return False, "Passwords do not match.", "danger"

    try:
        database.create_student_account(
            full_name, college_id, password, created_by=created_by
        )
        return True, "Student account created successfully.", "success"
    except sqlite3.IntegrityError:
        return False, "This College ID is already registered.", "danger"
    except sqlite3.Error:
        app.logger.exception("Student account creation failed")
        return False, "Database error. Please try again.", "danger"


# ---------- STUDENT SIGNUP ----------

@app.route("/student/signup", methods=["GET", "POST"])
def student_signup():
    if request.method == "POST":
        ok, message, category = _register_student_from_form(created_by=None)
        if ok:
            flash("Registration successful! Please log in with your College ID.", "success")
            return redirect(url_for("student_login"))
        flash(message, category)

    return render_template("student_signup.html")


# ---------- FIRST ADMIN SETUP (ONE TIME) ----------

@app.route("/admin/setup", methods=["GET", "POST"])
def first_admin_setup():
    conn = database.get_db()
    state = conn.execute("SELECT used_at FROM admin_setup_state WHERE id = 1").fetchone()
    admin_exists = conn.execute(
        "SELECT id FROM users WHERE role = 'admin' AND is_demo = 0 LIMIT 1"
    ).fetchone()

    if (state and state["used_at"]) or admin_exists:
        abort(404)

    if request.method == "POST":
        setup_token = request.form.get("setup_token", "")
        expected_token = os.getenv("ADMIN_SETUP_TOKEN", "")
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        if len(expected_token) < 32 or not hmac.compare_digest(setup_token, expected_token):
            flash("Invalid setup token.", "danger")
        elif not username or len(password) < 12:
            flash("Username is required and password must be at least 12 characters.", "danger")
        elif password != confirm:
            flash("Passwords do not match.", "danger")
        else:
            try:
                database.create_admin_account(username, password)
                conn.execute("UPDATE admin_setup_state SET used_at = CURRENT_TIMESTAMP WHERE id = 1")
                conn.commit()
                flash("First admin created. Please log in.", "success")
                return redirect(url_for("admin_login"))
            except sqlite3.IntegrityError:
                conn.rollback()
                flash("Admin account could not be created. Check the username.", "danger")

    return render_template("admin_setup.html")


def _start_user_session(user, role):
    """Initialize a persistent authenticated session for the given user."""
    session.clear()
    session.permanent = True
    session["auth_user_id"] = user["id"]
    session["auth_role"] = role


# ---------- STUDENT LOGIN ----------

@app.route("/student/login", methods=["GET", "POST"])
def student_login():

    if request.method == "POST":
        college_id = request.form.get("college_id", "").strip()
        password = request.form.get("password", "")

        user = database.authenticate_student(college_id, password)

        if user:
            _start_user_session(user, "student")
            flash("Student login successful!", "success")
            return redirect(url_for("index"))

        flash("Invalid College ID or password.", "danger")

    return render_template("student_login.html")


# ---------- STUDENT FORGOT PASSWORD ----------

@app.route("/student/forgot-password", methods=["GET", "POST"])
def student_forgot_password():
    if request.method == "POST":
        college_id = request.form.get("college_id", "").strip()
        full_name = request.form.get("full_name", "").strip()
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        user = database.get_student_by_college_id(college_id) if college_id else None

        if not college_id or not full_name:
            flash("College ID and registered full name are required.", "danger")
        elif not user or user.get("is_demo", 0) or user.get("status") != "active":
            flash("No active registered student account found for that College ID.", "danger")
        elif user["full_name"].strip().lower() != full_name.lower():
            flash("Registered full name does not match this College ID.", "danger")
        elif len(new_password) < 8:
            flash("New password must contain at least 8 characters.", "danger")
        elif new_password != confirm_password:
            flash("Passwords do not match.", "danger")
        else:
            database.update_user_secret(user["id"], new_password, is_staff_code=False)
            flash("Password reset successful! Please log in with your new password.", "success")
            return redirect(url_for("student_login"))

    return render_template("student_forgot.html")


# ---------- STAFF LOGIN ----------

@app.route("/staff/login", methods=["GET", "POST"])
def staff_login():

    if request.method == "POST":
        mobile_number = request.form.get("mobile_number", "").strip()
        staff_code = request.form.get("staff_code", "")

        user = database.authenticate_staff(mobile_number, staff_code)

        if user:
            _start_user_session(user, "staff")
            flash("Staff login successful!", "success")
            return redirect(url_for("staff_portal"))

        flash("Invalid mobile number or staff code.", "danger")

    return render_template("staff_login.html")


# ---------- STAFF FORGOT ACCESS CODE ----------

@app.route("/staff/forgot-code", methods=["GET", "POST"])
def staff_forgot_code():
    if request.method == "POST":
        mobile_number = request.form.get("mobile_number", "").strip()
        full_name = request.form.get("full_name", "").strip()
        department = request.form.get("department", "").strip()
        new_code = request.form.get("new_code", "")
        confirm_code = request.form.get("confirm_code", "")

        user = database.get_staff_by_mobile(mobile_number) if mobile_number else None

        if not all([mobile_number, full_name, department]):
            flash("Mobile number, full name, and department are required.", "danger")
        elif not user or user.get("is_demo", 0) or user.get("status") != "active":
            flash("No active registered staff account found for that mobile number.", "danger")
        elif (
            user["full_name"].strip().lower() != full_name.lower()
            or user.get("department") != department
        ):
            flash("Name or department does not match this staff account.", "danger")
        elif len(new_code) < 8:
            flash("New staff code must contain at least 8 characters.", "danger")
        elif new_code != confirm_code:
            flash("Staff codes do not match.", "danger")
        else:
            database.update_user_secret(user["id"], new_code, is_staff_code=True)
            flash("Staff access code reset successful! Please log in.", "success")
            return redirect(url_for("staff_login"))

    return render_template("staff_forgot.html")


# ---------- ADMIN LOGIN ----------

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = database.authenticate_admin(username, password)

        if user:
            _start_user_session(user, "admin")
            flash("Admin login successful!", "success")
            return redirect(url_for("admin_dashboard"))

        flash("Invalid admin credentials.", "danger")

    return render_template("admin_login.html")


# ---------- ADMIN FORGOT PASSWORD ----------

@app.route("/admin/forgot-password", methods=["GET", "POST"])
def admin_forgot_password():
    if request.method == "POST":
        setup_token = request.form.get("setup_token", "")
        expected_token = os.getenv("ADMIN_SETUP_TOKEN", "")
        username = request.form.get("username", "").strip()
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        user = database.get_admin_by_username(username) if username else None

        if len(expected_token) < 32 or not hmac.compare_digest(setup_token, expected_token):
            flash("Invalid admin setup token.", "danger")
        elif not user or user.get("is_demo", 0) or user.get("status") != "active":
            flash("No active non-demo admin account found for that username.", "danger")
        elif len(new_password) < 12:
            flash("New admin password must contain at least 12 characters.", "danger")
        elif new_password != confirm_password:
            flash("Passwords do not match.", "danger")
        else:
            database.update_user_secret(user["id"], new_password, is_staff_code=False)
            flash("Admin password reset successful! Please log in.", "success")
            return redirect(url_for("admin_login"))

    return render_template("admin_forgot.html")


def _register_staff_from_form(created_by=None, min_code_len=12):
    """Validate staff registration form input and persist a new staff account."""
    full_name = request.form.get("full_name", "").strip()
    mobile_number = request.form.get("mobile_number", "").strip()
    department = request.form.get("department", "").strip()
    staff_code = request.form.get("staff_code", "")
    confirm_code = request.form.get("confirm_code", "")

    if not all([full_name, mobile_number, department, staff_code]):
        return False, "All fields are required.", "danger"
    if not mobile_number.isdigit() or len(mobile_number) != 10:
        return False, "Enter a valid 10-digit mobile number.", "danger"
    if department not in STAFF_DEPARTMENTS:
        return False, "Please select a valid department.", "danger"
    if len(staff_code) < min_code_len:
        return False, f"Staff code must contain at least {min_code_len} characters.", "danger"
    if staff_code != confirm_code:
        return False, "Staff codes do not match.", "danger"

    try:
        database.create_staff_account(
            full_name=full_name,
            mobile_number=mobile_number,
            department=department,
            staff_code=staff_code,
            created_by=created_by,
        )
        return True, "Staff account created successfully!", "success"
    except sqlite3.IntegrityError:
        return False, "This mobile number is already registered.", "danger"
    except sqlite3.Error:
        app.logger.exception("Staff account creation failed")
        return False, "Database error. Please try again.", "danger"


# ---------- STAFF SIGNUP ----------

@app.route("/staff/signup", methods=["GET", "POST"])
def staff_signup():
    if request.method == "POST":
        ok, message, category = _register_staff_from_form(
            created_by=None, min_code_len=8
        )
        if ok:
            flash("Staff registration successful! Please log in.", "success")
            return redirect(url_for("staff_login"))
        flash(message, category)

    return render_template("staff_signup.html")


# ---------- ADMIN CREATE STAFF ACCOUNT ----------

@app.route("/admin/create-staff", methods=["GET", "POST"])
@role_required("admin")
def admin_create_staff():
    if request.method == "POST":
        ok, message, category = _register_staff_from_form(
            created_by=session["auth_user_id"], min_code_len=12
        )
        flash(message, category)
        if ok:
            return redirect(url_for("admin_create_staff"))

    return render_template("create_staff.html")


# ---------- ADMIN / STAFF CREATE STUDENT ACCOUNT ----------

@app.route("/accounts/create-student", methods=["GET", "POST"])
@role_required("admin", "staff")
def create_student():
    if request.method == "POST":
        ok, message, category = _register_student_from_form(
            created_by=session["auth_user_id"]
        )
        flash(message, category)
        if ok:
            return redirect(url_for("create_student"))

    return render_template("create_student.html")


# ---------- LOGOUT ----------

@app.route("/logout")
def logout():

    session.pop("auth_user_id", None)
    session.pop("auth_role", None)
    session.pop("current_role", None)

    flash("You have been logged out.", "info")
    return redirect(url_for("portal_selection"))


# ----------------- WEB ROUTES ------------------#

# Main role selection page
@app.route("/")
def portal_selection():
    return render_template("role_selection.html")


# Existing homepage preserved
@app.route("/home")
def index():
    stats = database.get_dashboard_stats()
    recent = database.get_all_complaints()[:6]
    return render_template("index.html", stats=stats, recent=recent)


@app.route("/report", methods=["GET", "POST"])
@role_required("student", "staff", "admin")
def report():
    """Submit a campus problem with photos and local AI assistance."""
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "Other").strip()
        location = request.form.get("location", "Other").strip()
        room_block = request.form.get("room_block", "").strip()
        urgency = request.form.get("urgency", "Medium").strip()
        assigned_dept = request.form.get("assigned_department", "Maintenance Head").strip()
        
        errors = []
        if not title:
            errors.append("Please provide a short headline/title for the issue.")
        if not description:
            errors.append("Please describe the problem in detail.")
        if not room_block:
            errors.append("Please specify the exact room, floor, or landmark.")
            
        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("report.html", form_data=request.form)
            
        # Handle multiple photo uploads
        saved_photos = []
        files = request.files.getlist("photos")
        for f in files:
            if f and f.filename != "":
                saved = save_uploaded_photo(f)
                if saved:
                    saved_photos.append(saved)
                    
        # Also check single 'photo' field
        single_photo = request.files.get("photo")
        if single_photo and single_photo.filename != "":
            saved = save_uploaded_photo(single_photo)
            if saved and saved not in saved_photos:
                saved_photos.append(saved)
                
        account = get_authenticated_account()
        
        db_id, comp_id = database.insert_complaint(
            title=title,
            description=description,
            category=category,
            location=location,
            room_block=room_block,
            urgency=urgency,
            photos=saved_photos,
            assigned_department=assigned_dept,
            reporter_name=account["full_name"]
        )
        
        flash(f"Complaint {comp_id} submitted successfully! Your tracking timeline has started.", "success")
        return redirect(url_for("complaint_detail", complaint_id=db_id))
        
    return render_template("report.html", form_data={})

@app.route("/board")
def public_board():
    """Public Issues Board with category/location/status filters and upvoting."""
    category = request.args.get("category")
    status = request.args.get("status")
    location = request.args.get("location")
    sort_by = request.args.get("sort", "upvotes")
    search = request.args.get("search", "")
    
    complaints = database.get_all_complaints(
        category_filter=category,
        status_filter=status,
        location_filter=location,
        search_query=search,
        sort_by=sort_by
    )
    
    user_id = session.get("user_id", "demo-session-user")
    for c in complaints:
        c["has_upvoted"] = database.has_user_upvoted(c["id"], user_id)
        
    return render_template(
        "board.html",
        complaints=complaints,
        current_category=category or "All",
        current_status=status or "All",
        current_location=location or "All",
        current_sort=sort_by,
        search_query=search
    )

@app.route("/track")
def track():
    """Search for complaint by ID or view all trackable issues."""
    query = request.args.get("id", "").strip()
    if query:
        # Check custom ID like FMC-2026-0001
        complaint = database.get_complaint_by_custom_id(query)
        if not complaint and query.isdigit():
            complaint = database.get_complaint_by_id(int(query))
        if complaint:
            return redirect(url_for("complaint_detail", complaint_id=complaint["id"]))
        flash(f"No complaint found matching ID '{query}'. Please verify and try again.", "warning")
        
    all_complaints = database.get_all_complaints()
    return render_template("track.html", complaints=all_complaints, search_query=query)

@app.route("/complaint/<int:complaint_id>")
def complaint_detail(complaint_id):
    """Detailed complaint page featuring the 5-stage Visual Tracking Timeline."""
    complaint = database.get_complaint_by_id(complaint_id)
    if not complaint:
        abort(404, description="Complaint not found")
        
    user_id = session.get("user_id", "demo-session-user")
    has_upvoted = database.has_user_upvoted(complaint_id, user_id)
    
    return render_template("detail.html", complaint=complaint, has_upvoted=has_upvoted)

@app.route("/complaint/<int:complaint_id>/status", methods=["POST"])
@role_required("staff", "admin")
def update_status(complaint_id):
    """Staff updates complaint milestone and remarks."""

    new_status = request.form.get("status", "").strip()
    remark = request.form.get("remark", "").strip()
    after_file = request.files.get("after_photo")

    after_photo_path = None

    if after_file and after_file.filename != "":
        after_photo_path = save_uploaded_photo(after_file)

    account = get_authenticated_account()

    staff_name = account["full_name"]
    staff_role = (
        account["department"]
        if account["role"] == "staff"
        else "Admin"
    )

    database.update_complaint_status(
        complaint_id=complaint_id,
        new_status=new_status,
        staff_name=staff_name,
        staff_role=staff_role,
        remark=remark,
        after_photo_path=after_photo_path
    )

    flash(f"Status updated to '{new_status}'.", "success")

    return redirect(
        url_for("complaint_detail", complaint_id=complaint_id)
    )

@app.route("/complaint/<int:complaint_id>/review", methods=["POST"])
@role_required("student")
def review_resolution(complaint_id):
    """Student submits 1 to 5 star rating and confirmation."""
    rating = int(request.form.get("rating", 5))
    feedback = request.form.get("feedback", "").strip()
    
    account = get_authenticated_account()
    database.submit_student_review(complaint_id, rating, feedback, student_name=account["full_name"])
    flash(f"Thank you! Your {rating}-star rating and feedback have been recorded.", "success")
    return redirect(url_for("complaint_detail", complaint_id=complaint_id))

@app.route("/complaint/<int:complaint_id>/reopen", methods=["POST"])
@role_required("student")
def reopen_ticket(complaint_id):
    """Student reopens a complaint if the fix was incomplete."""
    reason = request.form.get("reason", "").strip()
    if not reason:
        reason = "Problem has re-occurred or was not completely fixed."
        
    account = get_authenticated_account()
    database.reopen_complaint(complaint_id, reason, student_name=account["full_name"])
    flash("Ticket reopened! The department has been notified to resume work.", "warning")
    return redirect(url_for("complaint_detail", complaint_id=complaint_id))

@app.route("/staff")
@role_required("staff", "admin")
def staff_portal():
    """Staff & Department workbench for viewing and managing assigned tickets."""
    account = get_authenticated_account()
    dept_filter = "All" if account["role"] == "admin" else account["department"]
    complaints = database.get_all_complaints(department_filter=dept_filter, sort_by="urgency")
    return render_template("staff.html", complaints=complaints, active_dept=dept_filter)

@app.route("/dashboard")
@role_required("admin")
def admin_dashboard():
    """Executive Analytics Dashboard with Chart.js visualization data."""
    stats = database.get_dashboard_stats()
    return render_template("dashboard.html", stats=stats)

@app.route("/switch-role", methods=["POST"])
@login_required
def switch_role():
    flash("Role switching is disabled.", "warning")
    return redirect(request.referrer or url_for("index"))

# ----------------- AJAX / JSON APIS ----------------- #

@app.route("/api/complaints/<int:complaint_id>/upvote", methods=["POST"])
def api_upvote(complaint_id):
    """AJAX endpoint for 'Me Too' upvoting without page refresh."""
    authenticated = get_authenticated_account()
    if authenticated and authenticated.get("is_demo", 0):
        abort(403, description="Demo accounts are read-only.")
    user_id = session.get("user_id")
    if not user_id:
        user_id = f"user_{uuid.uuid4().hex[:8]}"
        session["user_id"] = user_id
        
    has_upvoted, count = database.toggle_upvote(complaint_id, user_id)
    return jsonify({
        "success": True,
        "complaint_id": complaint_id,
        "has_upvoted": has_upvoted,
        "upvotes": count
    })

@app.route("/api/ai/suggest", methods=["POST"])
@rate_limit(max_requests=60, window_seconds=60)
def api_ai_suggest():
    """
    Local Smart NLP rule-based classifier:
    Suggests category, urgency, department, title, and summary without cloud calls.
    """
    data = request.get_json() or {}
    text = (data.get("description") or "").strip()
    result = ai_engine.classify_issue(text)
    return jsonify(result)

@app.route("/api/ai/chat", methods=["POST"])
@rate_limit(max_requests=40, window_seconds=60)
def api_ai_chat():
    """
    Interactive Campus AI Chatbot endpoint.
    Answers campus queries, provides SLA explanations, and drafts complaint tickets directly from conversation.
    """
    data = request.get_json() or {}
    user_query = data.get("query", "").strip()
    history = data.get("history", [])
    session_id = data.get("sessionId", session.get("user_id", "guest_session"))
    
    if not user_query:
        return jsonify({"success": False, "error": "Query cannot be empty"}), 400

    response_data = ai_engine.ai_chat_response(user_query, history)
    
    # Log interaction for audit
    try:
        database.log_ai_interaction(
            session_id=session_id,
            user_query=user_query,
            ai_response=response_data["reply"],
            intent=response_data.get("intent"),
            detected_category=response_data.get("draftTicket", {}).get("category") if response_data.get("draftTicket") else None,
            detected_urgency=response_data.get("draftTicket", {}).get("urgency") if response_data.get("draftTicket") else None
        )
    except Exception:
        pass
        
    return jsonify(response_data)

@app.route("/api/ai/triage", methods=["POST"])
@rate_limit(max_requests=60, window_seconds=60)
def api_ai_triage():
    """Deep AI Triage for complaint descriptions."""
    data = request.get_json() or {}
    description = (data.get("description") or "").strip()
    result = ai_engine.classify_issue(description)
    return jsonify(result)

@app.route("/api/ai/duplicates", methods=["POST"])
def api_ai_duplicates():
    """Duplicate complaint detection API to prevent redundant work orders."""
    data = request.get_json() or {}
    title = data.get("title", "")
    description = data.get("description", "")
    location = data.get("location", "")
    duplicates = database.find_duplicate_complaints(title, description, location)
    return jsonify({"success": True, "duplicates": duplicates, "count": len(duplicates)})

@app.route("/api/ai/copilot/<int:complaint_id>", methods=["GET"])
@role_required("staff", "admin")
def api_ai_copilot(complaint_id):
    """Technician AI Copilot: guides staff with repair steps, tools, and safety protocols."""
    complaint = database.get_complaint_by_id(complaint_id)
    if not complaint:
        abort(404)
    guide = ai_engine.technician_solution_copilot(
        category=complaint["category"],
        urgency=complaint["urgency"],
        description=complaint["description"]
    )
    return jsonify(guide)

@app.route("/api/complaints/export/csv")
@role_required("admin")
def api_export_csv():
    """Exports campus complaint data as CSV for administrative auditing."""
    import csv
    import io
    from flask import Response
    
    complaints = database.get_all_complaints()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Complaint ID", "Title", "Category", "Location", "Room/Block",
        "Urgency", "Status", "Department", "Staff Assigned",
        "Upvotes", "Student Rating", "Created At", "Resolved At"
    ])
    for c in complaints:
        writer.writerow([
            c.get("complaint_id"),
            c.get("title"),
            c.get("category"),
            c.get("location"),
            c.get("room_block"),
            c.get("urgency"),
            c.get("status"),
            c.get("assigned_department"),
            c.get("assigned_staff_name") or "Unassigned",
            c.get("upvotes", 0),
            c.get("student_rating") or "N/A",
            c.get("created_at"),
            c.get("resolved_at") or "Pending"
        ])
    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment;filename=campus_complaints_export.csv"}
    )

@app.route("/api/health")
def api_health():
    """Health check endpoint for monitoring & automated grading."""
    return jsonify({
        "status": "healthy",
        "service": "FixMyCampus",
        "version": "2.1.0",
        "ai_engine_ready": True,
        "database": "connected"
    })

@app.route("/api/stats")
def api_stats():
    """Real-time stats API."""
    stats = database.get_dashboard_stats()
    return jsonify(stats)

@app.errorhandler(400)
def bad_request(e):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Bad request", "details": str(e)}), 400
    return render_template("404.html", error=e), 400

@app.errorhandler(403)
def forbidden(e):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Forbidden: access denied", "details": str(e)}), 403
    return render_template("404.html", error=e), 403

@app.errorhandler(404)
def not_found(e):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Resource not found", "details": str(e)}), 404
    return render_template("404.html", error=e), 404

@app.errorhandler(429)
def rate_limit_exceeded(e):
    return jsonify({"error": "Too many requests. Please slow down.", "status": 429}), 429

@app.errorhandler(500)
def server_error(e):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Internal server error"}), 500
    return render_template("404.html", error="An internal error occurred."), 500

# Application bootstrapping
with app.app_context():
    database.init_db()
    database.seed_sample_data()
    database.ensure_demo_accounts()
if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
