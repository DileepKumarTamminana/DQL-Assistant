# DQL Assistant (Offline)

**Natural-language to Documentum DQL generator — runs fully offline, no API key required.**

This build maps plain-English requests to ready-to-use Documentum DQL using a
built-in, curated knowledge base of common repository scenarios. There are **no
external API calls**, no network dependency, and **nothing to pay for** — every
response is produced locally by keyword matching against the knowledge base.

> Note: the generator class is still named `DQLGenerator` (aliased as
> `ClaudeService` for backward compatibility), but it does **not** call any LLM.

---

## Architecture

```
┌─────────────────────────────────────────────┐
│               Browser (HTML/CSS/JS)          │
│   Input → Generate button → History table   │
└──────────────────┬──────────────────────────┘
                   │  POST /generate
                   ▼
┌─────────────────────────────────────────────┐
│            Flask (app.py)                   │
│  Input validation → Route handler          │
│  Prompt-injection guard                     │
└──────┬──────────────────────────┬───────────┘
       │                          │
       ▼                          ▼
┌──────────────────┐   ┌──────────────────────┐
│  DQLGenerator    │   │   DQLValidator       │
│  (offline KB,    │   │  (safety checks)     │
│  keyword match)  │   │  Blocks DELETE/DROP  │
└──────┬───────────┘   └──────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────┐
│  SQLite — query_history table                │
│  Stores: request, dql, explanation, risk,    │
│  suggestion, timestamp                       │
└──────────────────────────────────────────────┘
```

---

## Project Structure

```
dql-assistant/
│
├── app.py                    # Flask app, routes, DB helpers
├── run.py                    # Development startup script
├── requirements.txt          # Python dependencies
├── Procfile                  # Gunicorn production config
├── .env.example              # Environment variable template
├── .gitignore
│
├── services/
│   ├── __init__.py
│   └── claude_service.py     # Offline DQL knowledge base + matcher
│
├── validators/
│   ├── __init__.py
│   └── dql_validator.py      # DQL safety validation
│
├── templates/
│   └── index.html            # Single-page frontend
│
├── static/
│   ├── css/style.css         # Full UI stylesheet
│   └── js/app.js             # Frontend logic
│
├── tests/
│   └── test_app.py           # pytest suite (validator, matcher, routes)
│
└── database/
    └── history.db            # SQLite (auto-created at startup)
```

---

## Database Schema

```sql
CREATE TABLE query_history (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_request TEXT    NOT NULL,       -- original natural-language input
    dql          TEXT    NOT NULL,       -- generated DQL query
    explanation  TEXT,                  -- plain-English explanation
    risk         TEXT,                  -- Low | Medium | High
    suggestion   TEXT,                  -- optimization tip
    created_at   TEXT    NOT NULL       -- UTC timestamp YYYY-MM-DD HH:MM:SS
);
```

---

## Setup & Installation

### Prerequisites
- Python 3.10+ (tested on 3.14)
- **No API key needed** — the assistant runs entirely offline.

### 1. Set up the folder
```bash
cd dql-assistant
```

### 2. Create a virtual environment
```bash
python -m venv venv
source venv/bin/activate        # macOS/Linux
venv\Scripts\activate           # Windows
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure environment (optional)
```bash
cp .env.example .env
# Defaults work out of the box. Set SECRET_KEY for production.
```

### 5. Run the development server
```bash
python run.py
```

Open http://localhost:5000 in your browser.

---

## API Reference

### POST /generate
Convert a natural-language request to DQL.

**Request:** `{ "query": "Show all inactive users" }`

**Response:**
```json
{
  "dql": "SELECT user_name, user_login_name, user_address\nFROM dm_user\nWHERE user_state = 1",
  "explanation": "Retrieves all inactive (disabled) users...",
  "risk": "Low",
  "risk_reason": "Targets dm_user with a specific filter. Returns a bounded result set.",
  "suggestion": "Cross-check with dm_group..."
}
```

**Error response:** `{ "error": "Description of what went wrong." }`

### GET /history
Returns the last 20 generated queries: `{ "history": [ ... ] }`

### DELETE /history
Clears all saved queries: `{ "status": "cleared" }`

### GET /health
Returns server status: `{ "status": "ok", "timestamp": "..." }`

---

## Knowledge Base Coverage

The offline knowledge base covers the most common Documentum query scenarios:

| Object type   | Example requests |
|---------------|------------------|
| `dm_user`     | active / inactive / internal users, all users, superusers, user count |
| `dm_group`    | all groups, members of a group |
| `dm_document` | created/modified in last 7/30/90 days, today, yesterday, owned by user, all documents, by format (PDF), large files, no-content, versions, by type, document count |
| `dm_cabinet`  | list all cabinets, documents in a cabinet/folder |
| `dm_folder`   | list all folders |
| `dm_acl`      | list ACL objects |
| `dm_workflow` | running / suspended / all workflows |
| `dm_job`      | all / inactive / scheduled jobs |
| `dm_process`  | process definitions |
| `dm_format`   | supported content formats |
| `dm_method`   | server methods |
| `dm_policy`   | lifecycle / business policies |
| `dm_registered` | registered RDBMS tables |
| `dm_sysobject` | search any object by name, migration/audit reports |

Unrecognized requests return a safe generic `dm_sysobject` template as a fallback.

---

## Security Controls

| Threat | Control |
|--------|---------|
| Prompt injection | Blocked-phrases list in route handler |
| Input too long | Max 1000 character limit |
| Dangerous DQL | `DQLValidator` blocks DELETE/UPDATE/INSERT/DROP/ALTER/etc. |
| Non-SELECT queries | Regex check — query must start with SELECT |
| XSS in frontend | All history/output values passed through `escapeHtml()` |

---

## Testing

### Automated tests
```bash
pip install pytest
pytest -q
```
The suite in `tests/test_app.py` covers the validator, the offline matcher
(including the specific-over-generic tie-break), and the HTTP routes.

### Manual API test
```bash
curl -X POST http://localhost:5000/generate \
  -H "Content-Type: application/json" \
  -d '{"query": "Show all active users"}'
```

---

## Production Deployment

### Gunicorn
```bash
export SECRET_KEY=strong-random-secret
gunicorn --bind 0.0.0.0:5000 --workers 4 --timeout 30 "app:app"
```

### Docker
```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN python -c "from app import init_db; init_db()"
EXPOSE 5000
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "app:app"]
```

---

## Future Enhancements

1. **Repository connection** — execute generated DQL against a live Documentum repository (DFC/REST).
2. **Custom object types** — load a repository type definition so the matcher covers custom `dm_document` subtypes.
3. **Query templates library** — save and reuse parameterized queries.
4. **Export** — download query history as CSV/Excel.
5. **DQL formatter** — pretty-print and syntax-highlight pasted DQL.
6. **Audit log** — track who generated what, for compliance.
</content>
</invoke>
