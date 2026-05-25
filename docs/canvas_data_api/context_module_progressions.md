# context_module_progressions

Shows which items a student has completed, started and not started in a module.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier of a user module progression record.
- `user_id` (users | None) — The unique ID of a user.
- `created_at` (datetime) — Timestamp showing when a context_module_progressions record was created.
- `updated_at` (datetime) — Timestamp showing when a context_module_progressions record was updated.
- `workflow_state` (context_module_progressions__workflow_state) — The current state of the record.
  - values: `completed`, `locked`, `started`, `unlocked`
- `requirements_met` (json | None) — Object indicating which requirements have been met.
- `collapsed` (bool | None) — Flag indicating whether modules items are collapsed for user.
- `current_position` (int32 | None) — For sequential access, this is the current position of the module item (ContentTag).
- `completed_at` (datetime | None) — Timestamp showing when this user completed this module progression.
- `current` (bool | None) — Flag indicating that this progression is current and not outdated.
- `evaluated_at` (datetime | None) — Timestamp showing when this progression was last evaluated for completion, lock, or unlock.
- `incomplete_requirements` (json | None) — Object that contains incomplete requirements related to min_score.
- `context_module_id` (context_modules | None) — The unique identifier of a associated context_module.
- `lock_version` (int32) — Lock version of the module progression.
