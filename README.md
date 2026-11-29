# FixMyCampus

A campus issue reporting and resolution portal built with Python, Flask, SQLite, HTML, CSS and JavaScript.

## Main features
- Student issue reporting, complaint tracking and feedback
- Public complaint board and upvoting
- Department-wise staff workbench
- Admin analytics dashboard
- Rule-based AI assistance for issue categorization
- SLA escalation: Tier 2 after 48 hours and Tier 3 after 96 hours
- Role-based accounts with hashed passwords
- One-time first-admin setup
- Read-only demo accounts for evaluators

## Run locally
1. Install Python 3.10 or later.
2. Copy `.env.example` to `.env`.
3. Generate two separate random values:
   `python -c "import secrets; print(secrets.token_urlsafe(32))"`
   Use one for `SECRET_KEY` and another for `ADMIN_SETUP_TOKEN`.
4. Install dependencies: `pip install -r requirements.txt`
5. Start: `python app.py`
6. Open `http://127.0.0.1:5000/admin/setup` and create the first real admin using the one-time token.
7. After setup, remove `ADMIN_SETUP_TOKEN` from the hosting environment.

## Account permissions
- The first real administrator is created once through `/admin/setup`.
- Admin can create staff and student accounts.
- Staff can create student accounts.
- Students cannot self-register; they log in after an authorized account is created.
- Passwords and staff access codes are stored as Werkzeug password hashes.
- Demo accounts are read-only and cannot create accounts, submit complaints, update statuses, review or reopen complaints, or upvote.

## Demo credentials (read-only)
| Portal | Username / ID | Password / Access code |
|---|---|---|
| Admin | `demo.admin` | `DemoAdmin@2026` |
| Staff | `9999999998` | `DemoStaff@2026` |
| Student | `DEMO-STUDENT` | `DemoStudent@2026` |

These credentials are public demonstration accounts. Never reuse their passwords for real accounts.

## Deployment on Render
- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- Add environment variables `SECRET_KEY` and `ADMIN_SETUP_TOKEN`.
- Set `RENDER=true` to enable secure session cookies.
- Configure a persistent disk/database if you need SQLite data to survive service restarts. Do not upload `.env` or a local `.db` file to GitHub.

## Security notes
- Keep `.env` private and excluded from Git.
- Use a unique, strong `SECRET_KEY` and setup token.
- Remove `ADMIN_SETUP_TOKEN` after creating the first administrator.
- Demo credentials are deliberately public and read-only.
