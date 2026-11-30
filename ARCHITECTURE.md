# FixMyCampus - Architecture & Technical Design Specification

## System Architecture Overview

FixMyCampus is engineered as a high-performance, fault-tolerant campus civic issue reporting and SLA escalation system. The architecture features a dual-mode stack: a modern React 18 SPA client and a resilient Python/Flask REST application backed by an optimized SQLite database with Write-Ahead Logging (WAL) and a hybrid AI Triage module.

```mermaid
flowchart TD
    subgraph ClientTier["Client Tier (Frontend)"]
        UI["React 18 SPA (Vite, TailwindCSS)"]
        ChatBot["Campus AI Assistant (Chat Modal & TTS)"]
        OfflineNLP["Local In-Browser NLP Rules Engine"]
    end

    subgraph ServerTier["Application & API Tier"]
        Flask["Flask Controller & WSGI Engine"]
        SecMiddleware["Security Middleware (CSP, Rate Limiting, CORS)"]
        AIEngine["Hybrid AI Engine (ai_engine.py)"]
        GeminiCloud["Google Gemini LLM API (Cloud Bridge)"]
    end

    subgraph DataTier["Persistence Tier (SQLite)"]
        DB[("SQLite Database (WAL Mode)")]
        Cache["In-Memory Analytics TTL Cache"]
        Uploads["Static Uploads (Magic Byte Verified)"]
    end

    UI <-->|JSON REST APIs / Session| Flask
    ChatBot <-->|POST /api/ai/chat| Flask
    ChatBot -.->|Instant Fallback| OfflineNLP
    Flask --> SecMiddleware
    Flask --> AIEngine
    AIEngine -.->|When Key Configured| GeminiCloud
    Flask --> Cache
    Flask --> DB
    Flask --> Uploads
```

---

## 48-Hour & 96-Hour SLA Escalation State Machine

Every campus incident is tracked against an automated two-tier SLA escalation protocol to guarantee administrative accountability:

```mermaid
stateDiagram-v2
    [*] --> Submitted: Student files complaint
    Submitted --> Received_by_Dept: Department desk acknowledges ticket
    Received_by_Dept --> Assigned: Assigned to on-duty technician
    Assigned --> In_Progress: Technician begins physical repair

    In_Progress --> Resolved: Repair completed with proof photo
    Resolved --> Closed: Verified with 1-5 Star Student Rating
    Resolved --> Reopened: Student reports fix incomplete

    state SLA_Check <<choice>>
    Submitted --> SLA_Check: 48h Elapsed
    In_Progress --> SLA_Check: 48h Elapsed
    Assigned --> SLA_Check: 48h Elapsed

    SLA_Check --> Tier_2_Escalated: Overdue > 48h (Campus Maintenance Head)
    Tier_2_Escalated --> Tier_3_Escalated: Overdue > 96h (Executive Principal Office)
    Tier_2_Escalated --> Resolved: Expedited Resolution
    Tier_3_Escalated --> Resolved: Executive Intervention
```

---

## Database Entity-Relationship Model

```mermaid
erDiagram
    COMPLAINTS ||--o{ TIMELINE_EVENTS : "tracks milestones"
    COMPLAINTS ||--o{ UPVOTES : "accumulates 'Me Too'"
    USERS ||--o{ COMPLAINTS : "reports or resolves"
    USERS ||--o{ TIMELINE_EVENTS : "records staff actions"
    USERS ||--o{ USERS : "creates (admin -> staff -> student)"

    COMPLAINTS {
        int id PK
        string complaint_id UK "e.g. FMC-2026-0001"
        string title
        string description
        string category
        string location
        string room_block
        string urgency
        string status
        string assigned_department
        string assigned_staff_name
        int upvotes
        int is_escalated
        int escalated_tier
        timestamp created_at
        timestamp resolved_at
    }

    TIMELINE_EVENTS {
        int id PK
        int complaint_id FK
        string stage
        string action_by_name
        string action_by_role
        string remark
        string after_photo_path
        timestamp created_at
    }

    UPVOTES {
        int id PK
        int complaint_id FK
        string user_identifier
        timestamp created_at
    }

    USERS {
        int id PK
        string role "student, staff, admin"
        string full_name
        string college_id UK
        string username UK
        string mobile_number
        string department
        string password_hash
        string staff_code_hash
        int is_demo
        string status
        timestamp created_at
    }

    AI_INTERACTIONS {
        int id PK
        string session_id
        string user_query
        string ai_response
        string intent
        string detected_category
        string detected_urgency
        timestamp created_at
    }
```

---

## Performance & Efficiency Optimizations
1. **SQLite Write-Ahead Logging (WAL)**: Concurrent read transactions run parallel to writes without locking the database file.
2. **Compound Indexing**: Composite indexes `(assigned_department, status)` and `(category, location, status)` reduce multi-filter scan time from O(N) to O(log N).
3. **In-Memory Analytics TTL Cache**: Executive dashboard metrics are cached for 30 seconds with instant event-driven invalidation upon ticket updates.
4. **Code Splitting**: Dynamic `React.lazy` route imports split JS bundles into manageable chunks (<150KB initial payload).
5. **Client-Side Image Resizing**: Uploaded camera photos are downsampled in-browser via Canvas to WebP format before network transmission.
