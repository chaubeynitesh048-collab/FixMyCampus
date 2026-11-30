# Security Policy & Defense-in-Depth

## Overview
FixMyCampus adheres to enterprise-grade security standards and the OWASP Top 10 guidelines to safeguard campus infrastructure data, student confidentiality, and system integrity.

## Security Controls Implemented

### 1. Cryptographic Authentication & Password Hashing
- **Algorithm**: Passwords and staff codes are hashed using Werkzeug's secure implementation of PBKDF2 with SHA-256 and salted hashes. Plaintext credentials are never persisted.
- **Session Security**: Session cookies are configured with `HttpOnly=True`, `SameSite=Lax`, and `Secure=True` in production environments to mitigate XSS-based session hijacking.

### 2. Role-Based Access Control (RBAC)
- Strict multi-tiered identity roles: `Student`, `Staff`, and `Admin`.
- Demo evaluator accounts (`demo.admin`, `DemoStaff`, `DemoStudent`) are strictly read-only and prohibited from executing mutations (`POST`, `PUT`, `DELETE`).
- First administrator account onboarding is secured via a single-use setup token (`ADMIN_SETUP_TOKEN`), automatically invalidated upon first registration.

### 3. Injection Prevention
- **SQL Injection**: 100% of database queries utilize parameterized prepared statements through SQLite's driver. String concatenation or dynamic formatting in SQL queries is prohibited.
- **Cross-Site Scripting (XSS)**: Form inputs and rendered outputs are escaped. Client-side rich content is validated with DOMPurify.

### 4. File Upload Security
- Strict extension validation against an explicit whitelist (`png`, `jpg`, `jpeg`, `gif`, `webp`).
- Deep inspection of file header magic bytes (`\x89PNG`, `\xff\xd8\xff`, `RIFF...WEBP`) to prevent malicious executable/script masquerading.
- Path traversal mitigation via `secure_filename()` with randomized UUID prefixes.
- Enforced file size limits (maximum 16MB).

### 5. HTTP Security Headers
All responses automatically include:
- `X-Frame-Options: SAMEORIGIN` (prevents clickjacking)
- `X-Content-Type-Options: nosniff` (prevents MIME sniffing)
- `X-XSS-Protection: 1; mode=block`
- `Content-Security-Policy`: Restricts unauthorized scripts, styles, and external frames.
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Permissions-Policy: geolocation=(), camera=(), microphone=()`

### 6. Rate Limiting & DoS Protection
- Sliding-window in-memory rate limiting applied to sensitive endpoints (`/student/login`, `/admin/login`, `/report`, `/api/ai/*`).
- Exceeding threshold triggers `HTTP 429 Too Many Requests`.

## Vulnerability Reporting
If you identify a security vulnerability, please report it privately to `security@campus.edu`. Do not disclose security vulnerabilities publicly before a patch is released.
