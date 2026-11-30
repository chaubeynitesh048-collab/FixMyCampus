# FixMyCampus REST API Specification

OpenAPI 3.0 Compliant Documentation for FixMyCampus Backend APIs.

---

### Base URL
`http://localhost:5000` (or host deployment URL)

### Headers
| Header | Description | Required |
|---|---|---|
| `Content-Type` | `application/json` | For POST/PUT payloads |
| `X-CSRF-Token` | CSRF session token | Optional for AJAX |

---

## 1. System & Health

### `GET /api/health`
Checks server status and connected sub-systems.
- **Response `200 OK`**:
```json
{
  "status": "healthy",
  "service": "FixMyCampus",
  "version": "2.1.0",
  "ai_engine_ready": true,
  "database": "connected"
}
```

---

## 2. Artificial Intelligence & Triage

### `POST /api/ai/chat`
Conversational Campus AI Assistant endpoint. Answers campus facility questions and drafts complaint tickets directly from free-form text.
- **Request Body**:
```json
{
  "query": "The ceiling fan in Room 204 is sparking and making a loud buzzing sound",
  "history": []
}
```
- **Response `200 OK`**:
```json
{
  "success": true,
  "reply": "I analyzed your issue and categorized it as an Electrical problem with Critical priority...",
  "intent": "issue_reported",
  "draftTicket": {
    "title": "Ceiling Fan Sparking",
    "description": "The ceiling fan in Room 204 is sparking and making a loud buzzing sound",
    "category": "Electrical",
    "urgency": "Critical",
    "suggestedDepartment": "Electrician"
  }
}
```

### `POST /api/ai/triage`
Performs classification, urgency detection, and target SLA prediction on a complaint description.
- **Request Body**:
```json
{
  "description": "Continuous water leakage pooling on the 2nd floor corridor"
}
```
- **Response `200 OK`**:
```json
{
  "success": true,
  "suggestedTitle": "Continuous Water Leakage",
  "category": "Plumbing",
  "urgency": "High",
  "suggestedDepartment": "Plumber",
  "confidence": 0.85,
  "targetResolutionHours": 12,
  "oneLineSummary": "Reported Plumbing concern. Auto-triaged to Plumber with High priority."
}
```

### `POST /api/ai/duplicates`
Detects possible duplicate tickets in the same location to avoid redundant work orders.
- **Request Body**:
```json
{
  "title": "Water tap leak",
  "description": "Tap leaking continuously in washroom",
  "location": "Hostel (Boys)"
}
```
- **Response `200 OK`**:
```json
{
  "success": true,
  "count": 1,
  "duplicates": [
    {
      "id": 1,
      "complaint_id": "FMC-2026-0001",
      "title": "Water cooler leaking continuously",
      "similarity_score": 0.65
    }
  ]
}
```

### `GET /api/ai/copilot/{complaint_id}`
Provides technician diagnosis checklist, safety warnings, and spare parts list.
- **Response `200 OK`**:
```json
{
  "success": true,
  "category": "Electrical",
  "urgency": "Critical",
  "steps": [
    "Isolate power at the local MCB/distribution board before physical inspection.",
    "Verify zero potential using a calibrated digital multimeter or tester."
  ],
  "requiredTools": ["Insulated Screwdriver Set", "Digital Multimeter", "Spare MCB"],
  "safetyCaution": "HIGH VOLTAGE HAZARD: Lockout-Tagout (LOTO) procedure mandatory."
}
```

---

## 3. Complaints & Community Upvotes

### `POST /api/complaints/{complaint_id}/upvote`
Toggles a "Me Too" community upvote on a complaint.
- **Response `200 OK`**:
```json
{
  "success": true,
  "complaint_id": 1,
  "has_upvoted": true,
  "upvotes": 14
}
```

### `GET /api/stats`
Retrieves live campus analytics and department resolution metrics.
- **Response `200 OK`**:
```json
{
  "total": 42,
  "open": 18,
  "resolved": 24,
  "escalated": 2,
  "resolution_rate": 57.1,
  "category_counts": { "Plumbing": 14, "Electrical": 12 },
  "avg_resolution_hours": 18.5
}
```

### `GET /api/complaints/export/csv`
Exports full campus complaint dataset as a CSV file for administrative auditing.
*(Requires Admin Role)*
- **Response `200 OK`**: Returns `text/csv` stream with header `Content-Disposition: attachment;filename=campus_complaints_export.csv`.
