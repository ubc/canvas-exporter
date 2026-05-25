# web_conferences

Data model for Conferences in Canvas. Integrates with external conferencing solutions like BigBlueButton.

**PK:** `id`

## Columns

- `user_id` (users | None) — The ID of the user that created the conference.
- `created_at` (datetime) — Timestamp when record was created.
- `updated_at` (datetime) — Timestamp when record was updated.
- `context_id` (courses | groups | accounts) — The ID of this conference's context.
- `context_type` (web_conferences__context_type) — The type of this conference's context.
  - values: `Account`, `Course`, `Group`
- `start_at` (datetime | None) — The date the conference started at, NULL if it hasn't started.
- `end_at` (datetime | None) — The date that the conference ended at, NULL if it hasn't ended.
- `context_code` (Annotated[str, MaxLength(255)] | None) — A string identifying the context.
- `started_at` (datetime | None) — The time at which this conference actually started at, NULL if it hasn't started.
- `user_ids` (Annotated[str, MaxLength(255)] | None) — Array of user ids that are participants in the conference.
- `ended_at` (datetime | None) — The time at which this conference actually ended, NULL if it hasn't ended.
- `recording_ready` (bool | None) — Whether the conference's recording has been processed.
- `conference_type` (web_conferences__conference_type) — The type of conference.
  - values: `AdobeConnect`, `BigBlueButton`, `CiscoWebex`, `DimDim`, `Wimba`, `Wiziq`
- `conference_key` (Annotated[str, MaxLength(255)] | None) — The 3rd party's ID for the conference.
- `description` (bounded_str | None) — The description for the conference.
- `duration` (float64 | None) — The expected duration the conference is supposed to last.
- `settings` (json | None) — Settings for the given conference.
- `id` (int64) — The ID of the conference.
- `title` (Annotated[str, MaxLength(255)]) — The title of the conference.
- `uuid` (Annotated[str, MaxLength(255)] | None) — A unique ID used for integrations.
