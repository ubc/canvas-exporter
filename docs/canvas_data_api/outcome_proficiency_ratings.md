# outcome_proficiency_ratings

Outcome proficiency ratings define the individual tiers of outcome proficiencies.

**PK:** `id`

## Columns

- `created_at` (datetime) — Timestamp of when an outcome_proficiency_ratings record was created.
- `updated_at` (datetime) — Timestamp of when an outcome_proficiency_ratings record was updated.
- `workflow_state` (outcome_proficiency_ratings__workflow_state) — Workflow status of the outcome_proficiency_rating. Defaults to active .
  - values: `active`, `deleted`
- `mastery` (bool) — Indicates the rating where mastery is first achieved.
- `points` (float64) — A non-negative number of points for the rating.
- `outcome_proficiency_id` (outcome_proficiencies) — Unique ID of proficiency collection to which this rating belongs.
- `color` (bounded_str) — The hex color code of the rating.
- `description` (Annotated[str, MaxLength(255)]) — The description of the rating.
- `id` (int64) — The unique identifier for an outcome proficiency ratings record.
