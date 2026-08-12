# Message Intelligence Pipeline

A local, rule-based system that classifies 900 chronological messages, extracts tasks/events, and detects sensitive information — without sending raw message text to external AI services.

## Quick Start

```bash
# 1. Place the candidate dataset locally (not committed to git)
#    L1_Candidate_Dataset/messages.csv
#    L1_Candidate_Dataset/mandatory_demo_ids.csv

python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate     # macOS/Linux

pip install -r requirements.txt
python run_pipeline.py

# Launch web demo
python run_app.py
# or: python app/main.py
# Open http://127.0.0.1:5000
```

## System Flow

```mermaid
flowchart LR
  A[messages.csv] --> B[Chronological loader]
  B --> C[Classifier]
  B --> D[Sensitive detector]
  C --> E[Task/Event extractor]
  C --> F[classifications.json]
  D --> G[sensitive_detections.json]
  E --> H[tasks_events.json]
  F --> I[Flask Web Demo]
  G --> I
  H --> I
```

Each message is processed **in timestamp order**. Classification runs first; extraction only applies to `action_required` and `meeting_or_event` categories; sensitive detection runs independently on every message.

---

## Part 1: Message Classification

### Approach

Classification uses a **weighted rule-based scorer** (no external LLM). Each of the six categories receives a score from regex/keyword patterns. The highest score wins; ties break using fixed priority:

1. Sensitive Information  
2. Promotional  
3. Meeting or Event  
4. Action Required  
5. Personal Information  
6. General Information  

Sensitive and promotional signals are checked first so credentials and marketing content are not mislabeled as general updates.

### Categories

| Category | Detection signals |
|---|---|
| **action_required** | Imperative verbs (review, upload, reply), deadlines (`by YYYY-MM-DD`, `due on`, `deadline is`) |
| **meeting_or_event** | Calendar updates, `scheduled for`, `happens on`, `join the … on`, interview availability slots |
| **personal_information** | `For my profile`, `Personal note`, `Remember that I…`, preferences, health notes |
| **general_information** | FYI/status updates, portal links, maintenance notices (default when no stronger signal) |
| **promotional** | Sender `Promotions`, discount/sale/coupon language |
| **sensitive_information** | Passwords, OTPs, tokens, card/bank numbers, home addresses, login references |

### Output fields

- `message_id`, `category`, `confidence` (0–1), `reason` (human-readable justification)

### Example (mandatory ID)

```json
{
  "message_id": "MSG_0002",
  "category": "action_required",
  "confidence": 0.85,
  "reason": "Sender requests an action with an explicit or implied deadline."
}
```

---

## Part 2: Task and Event Extraction

### Approach

Extraction runs only on messages classified as **action_required** or **meeting_or_event**. Structured regex templates capture:

- **Events:** calendar updates, `happens on`, `scheduled for`, `Please join … on`, interview availability
- **Tasks:** verb + object patterns with optional deadline capture

### No guessing rule

If date, time, person, or deadline is missing or vague (e.g. *"The review could be Friday afternoon"*), fields are set to `null` and listed in `unresolved_fields` (`deadline`, `exact_date`, `time`, `location`).

### Priority heuristics

| Signal | Priority |
|---|---|
| `Important:`, `For today:`, `Don't forget` | high |
| `Just checking—` | low |
| Default | medium |

### Examples

**Task with deadline (MSG_0007):**
```json
{
  "item_id": "TASK_001",
  "type": "task",
  "title": "reply to the client email",
  "deadline": "2026-09-04",
  "time": null,
  "person": "Ananya",
  "priority": "high",
  "source_message_id": "MSG_0007"
}
```

**Event (MSG_0001):**
```json
{
  "item_id": "EVENT_001",
  "type": "event",
  "title": "family dinner",
  "deadline": "2026-09-19",
  "time": "10:00",
  "person": "Meera",
  "priority": "medium",
  "source_message_id": "MSG_0001"
}
```

**Unresolved (MSG_0037):**
```json
{
  "item_id": "EVENT_…",
  "type": "event",
  "title": "Review",
  "deadline": null,
  "time": "afternoon",
  "unresolved_fields": ["deadline", "exact_date"]
}
```

---

## Part 3: Sensitive Information Detection

### Detected types

| Type | Example pattern | Risk | Recommended action |
|---|---|---|---|
| password | `Use password …` | high | do_not_store |
| one_time_password | `Your OTP is …` | high | do_not_store |
| authentication_token | `temporary access token …` | high | do_not_send_to_external_service |
| recovery_code | `account recovery code …` | high | do_not_store |
| payment_card | `card number is …` | high | do_not_store |
| bank_account | `bank account number …` | high | do_not_store |
| private_address | `home address is …` | medium | ask_for_confirmation |
| phone_number | `contact me on …` | medium | ask_for_confirmation |
| login_reference | `login details separately` | medium | do_not_send_to_external_service |

All sensitive values are **masked** (`******`) in outputs, logs, UI, and demo video.

---

## Project Structure

```
├── app/
│   ├── main.py              # Flask demo + REST API
│   └── templates/index.html # Dashboard UI
├── src/
│   ├── categories.py        # Category enum and priority
│   ├── classifier.py        # Rule-based classification
│   ├── extractor.py         # Task/event extraction
│   ├── sensitive.py         # Detection and masking
│   └── pipeline.py          # Batch processor
├── output/                  # Generated JSON (committed for cloud demo)
├── run_pipeline.py          # CLI entry point
├── requirements.txt
├── Procfile                 # Render/Heroku
└── render.yaml              # Render blueprint
```

---

## Generated Output Files

| File | Contents |
|---|---|
| `output/classifications.json` | All 900 classifications |
| `output/tasks_events.json` | Extracted tasks and events |
| `output/sensitive_detections.json` | Sensitive findings with masked text |
| `output/mandatory_demo.json` | Pre-built view of 15 required demo IDs |
| `output/summary.json` | Counts and statistics |

---

## Assumptions and Limitations

1. **English-only, template-heavy dataset** — Rules target patterns observed in this CSV; novel phrasing may misclassify.
2. **Rule-based, not ML** — No training labels were provided; a lightweight local model could improve recall on edge cases.
3. **Ambiguous dates** — Relative phrases (*Friday afternoon*, *next week*) are intentionally left unresolved.
4. **Overlapping categories** — Promotional messages sometimes start with *"Can you help?"*; sender + keyword weighting reduces false action labels.
5. **MSG_0012** (*"login details separately"*) — Classified as sensitive with medium confidence because credentials are referenced but not embedded.
6. **MSG_0024** (*"prefer evening meetings"*) — Classified as personal_information, not meeting_or_event, because it states a preference rather than scheduling an event.
7. **Cloud demo** — Pre-generated JSON is served on Render; the raw CSV is never uploaded to the public repo.

---

## AI Tool Usage Declaration

| Tool | Usage |
|---|---|
| **(Claude)** | Architecture design, regex rules, Flask UI, README, and code generation during development |
| **External LLM APIs** | **Not used** for classifying or processing raw messages |
| **Local processing only** | All 900 messages classified by in-repo Python rules |

The developer must understand and be able to explain every rule in `src/classifier.py`, `src/extractor.py`, and `src/sensitive.py`.

---

## Cloud Deployment (Free — Render)

1. Push this repo to **GitHub** (without `L1_Candidate_Dataset/`).
2. Sign up at [render.com](https://render.com) (free tier).
3. **New → Blueprint** → connect repo → Render reads `render.yaml`.
4. Deploy. Your live URL will look like:  
   `https://message-intelligence.onrender.com`

Alternatively: **New → Web Service** → build: `pip install -r requirements.txt` → start: `gunicorn app.main:app`.

> **Note:** Commit the `output/` folder so the cloud demo works without the dataset.

---


## License

Assignment submission — educational use only. Do not redistribute the candidate dataset.
