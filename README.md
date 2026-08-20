# Message Intelligence Pipeline (L1 + L2)

A local, rule-based system that classifies messages, extracts tasks/events, detects sensitive data, and **extends into L2** with priority scoring, related-message grouping, semantic search, privacy-aware routing, and a local intelligent assistant.

## Quick Start

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# L1 only (900 messages)
python run_pipeline.py

# L2 extension (L1 + 180 L2 messages + demo batch outputs)
python run_l2_pipeline.py

# Web demo (L1 + L2 dashboards)
python run_app.py
# Open http://127.0.0.1:5000
```

Place datasets locally (never commit):
- `L1_Candidate_Dataset/messages.csv`
- `L2_Candidate_Dataset/l2_messages.csv`
- `L2_Candidate_Dataset/l2_demo_messages.csv` (for demo outputs)
- `L2_Candidate_Dataset/l2_demo_queries.csv`

---

## How L2 Extends L1

| L1 Capability | L2 Extension |
|---|---|
| Task/event extraction | **Priority engine** updates urgency chronologically |
| Single-message classification | **Related-message groups** link follow-ups across time |
| Sensitive detection | **Privacy router** chooses local / confirm / block |
| Static JSON outputs | **TF-IDF semantic index** + local **assistant** Q&A |
| — | **Benchmark report** comparing keyword vs indexed retrieval |

L2 reuses all L1 modules (`classifier`, `extractor`, `sensitive`, `pipeline`) and adds `src/l2/*` on top. Messages are processed **L1 first, then L2**, preserving chronological order.

---

## L2 Part 1: Priority Calculation and Updates

### Signals (multi-factor, not single keyword)

| Signal | Effect |
|---|---|
| `deadline_today` / `deadline_tomorrow` / `overdue` | Raises priority |
| `urgent_follow_up` | Raises priority |
| `response_required` / `action_required` | Raises priority |
| `conflicting_deadline` | Raises priority |
| `priority_sender` (Project Lead, Mentor, HR) | Moderate boost |
| `status_completed` / `status_cancelled` | Lowers to **low** |
| `ambiguous_status` | Adds uncertainty |

### Levels

`critical` ≥ 0.75 score · `high` ≥ 0.5 · `medium` ≥ 0.25 · `low` otherwise

Priorities **update** when later messages change deadlines, urgency, or status (extension, cancellation, completion).

**Output:** `output/l2/priorities.json`

---

## L2 Part 2: Related-Message Grouping

Messages are grouped when:
1. **Subject similarity** ≥ threshold (shared content tokens, not one generic word)
2. **Chronological linkage** (follow-ups, completions, reschedules on same subject)

Statuses derived from latest chronological update: `pending`, `in_progress`, `completed`, `rescheduled`, `cancelled`, `unclear`.

**Output:** `output/l2/groups.json`

---

## L2 Part 3: Semantic Retrieval and Assistant

### Retrieval (optimized component)

- **Baseline:** linear keyword scan across all documents
- **Optimized:** pure-Python **TF-IDF index** (no external API, no sklearn compiler needed)
- Index includes masked messages, group summaries, tasks, and priority records

### Assistant

Answers demo queries using:
- TF-IDF retrieval scores
- Priority records
- Group status
- Privacy routes

Returns `answer`, `supporting_message_ids`, `related_item_ids`, `group_id`, `retrieved_scores`, `reason`. Says **insufficient evidence** when unsupported (e.g. compliance approval question).

**Outputs:** `output/l2/assistant_answers.json`, `output/l2/benchmark_report.json`

---

## Privacy-Aware Routing

| Route | When |
|---|---|
| `process_locally` | No sensitive patterns |
| `require_confirmation` | Address, phone, medical notes |
| `block_external` | OTP, password, token, card, bank, ID |

**Output:** `output/l2/privacy_routing.json`

---

## Benchmarking

`src/l2/benchmark.py` compares:
- **Response time** per query (keyword scan vs TF-IDF index)
- **Index size** (bytes)
- **Quality score** (answerable queries / total)

Run automatically via `python run_l2_pipeline.py`.

---

## L2 Output Files

| File | Description |
|---|---|
| `output/l2/priorities.json` | Priority decisions with signals + reasons |
| `output/l2/groups.json` | Related-message groups |
| `output/l2/privacy_routing.json` | Privacy route per message |
| `output/l2/benchmark_report.json` | Baseline vs optimized comparison |
| `output/l2/assistant_answers.json` | Answers to demo queries |
| `output/l2/summary.json` | L2 statistics |

---

## Assumptions and Limitations (L2)

1. Subject grouping uses normalized token overlap — paraphrases with no shared terms may split groups.
2. Priority scoring is rule-based; edge cases like MSG_0006-style "Important:" prefixes remain imperfect.
3. Assistant answers are **evidence-bound** — no generative hallucination.
4. Full live `/api/l2/ask` on cloud uses precomputed demo answers (dataset not on server).
5. Pipeline runtime ~3 min for 1100+ messages on a typical laptop (acceptable for batch processing).

---

## AI Tool Usage Declaration

| Tool | Usage |
|---|---|
| **Cursor AI (Claude)** | L2 architecture, modules, UI, README, regex rules |
| **External LLM APIs** | **NOT used** to process raw messages |
| **Local processing** | All classification, priority, grouping, retrieval |

---

## Submission Package

| Requirement | Location |
|---|---|
| **GitHub** | https://github.com/arpan1809/Kastack_task |
| **L1 source** | `src/classifier.py`, `extractor.py`, `sensitive.py`, `pipeline.py` |
| **L2 source** | `src/l2/` |
| **Run L2** | `python run_l2_pipeline.py` |
| **Demo UI** | `python run_app.py` |
| **L2 outputs** | `output/l2/*.json` |

---

## License

Assignment submission — educational use only. Do not redistribute datasets.

