# Generated Output Files

All files produced by `python run_pipeline.py`. Messages are processed in **chronological order** (by timestamp).

## Files

| File | Records | Description |
|------|---------|-------------|
| `classifications.json` | 900 | Part 1 — category, confidence, reason per message |
| `tasks_events.json` | 365 | Part 2 — extracted tasks (194) and events (171) |
| `sensitive_detections.json` | 90 | Part 3 — sensitivity type, risk, masked text, action |
| `mandatory_demo.json` | 15 | Pre-built view of required video demo message IDs |
| `summary.json` | 1 | Aggregate counts and statistics |

## Schema: classifications.json

```json
{
  "message_id": "MSG_0002",
  "category": "action_required",
  "confidence": 0.88,
  "reason": "Sender requests an action with an explicit or implied deadline."
}
```

**Categories:** `action_required` | `meeting_or_event` | `personal_information` | `general_information` | `promotional` | `sensitive_information`

## Schema: tasks_events.json

```json
{
  "item_id": "TASK_001",
  "type": "task",
  "title": "review the privacy checklist",
  "description": "Can you review the privacy checklist before 2026-09-09?",
  "deadline": "2026-09-09",
  "time": null,
  "person": "Ishaan",
  "priority": "medium",
  "source_message_id": "MSG_0002"
}
```

- `type`: `"task"` or `"event"`
- Missing/unclear fields are `null` (never invented)
- Optional `unresolved_fields` array when date/time/deadline is ambiguous (e.g. MSG_0037)

## Schema: sensitive_detections.json

```json
{
  "message_id": "MSG_0013",
  "sensitivity_type": "payment_card",
  "risk": "high",
  "masked_text": "One more thing: My card number is ******.",
  "recommended_action": "do_not_store"
}
```

**Sensitivity types:** `password` | `one_time_password` | `authentication_token` | `recovery_code` | `payment_card` | `bank_account` | `private_address` | `phone_number` | `login_reference`

**Recommended actions:** `do_not_store` | `do_not_send_to_external_service` | `ask_for_confirmation` | `safe_to_process_locally`

## Schema: summary.json

```json
{
  "total_messages": 900,
  "classification_counts": { ... },
  "tasks_extracted": 194,
  "events_extracted": 171,
  "sensitive_detected": 90
}
```

## Regenerating

Place the dataset locally at `L1_Candidate_Dataset/messages.csv` (not in git), then run:

```bash
python run_pipeline.py
```
