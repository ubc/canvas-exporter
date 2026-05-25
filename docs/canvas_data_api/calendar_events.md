# calendar_events

The model for calendar events in Canvas. These can be manually created, or automatically generated from other items like Assignments with a date attached.

**PK:** `id`

## Columns

- `deleted_at` (datetime | None) — Timestamp when this record was deleted. If the record has not been deleted the value will be NULL.
- `user_id` (users | None) — The unique ID of a user.
- `created_at` (datetime) — Timestamp of when a calendar_events record was created.
- `updated_at` (datetime) — Timestamp of when a calendar_events record was updated.
- `workflow_state` (calendar_events__workflow_state) — Current state of the event.
  - values: `active`, `locked`, `deleted`
- `context_id` (appointment_groups | courses | course_sections | groups | users) — The unique identifier for the context of this calendar event (account, course, user).
- `context_type` (calendar_events__context_type) — The type of the object represented by context_id.
  - values: `AppointmentGroup`, `Course`, `CourseSection`, `Group`, `User`, `Account`
- `location_address` (bounded_str | None) — The address where the event is taking place.
- `start_at` (datetime | None) — The start date for the calendar event, if applicable.
- `end_at` (datetime | None) — The end date for the calendar event, if applicable.
- `context_code` (Annotated[str, MaxLength(255)] | None) — The context code of the calendar this event belongs to (course, user or group).
- `time_zone_edited` (Annotated[str, MaxLength(255)] | None) — Time zone of the user editing the event.
- `parent_calendar_event_id` (calendar_events | None) — Normally NULL. If this is a reservation (see the Appointment Groups API), the ID will indicate the time slot it is for. If this is a section-level event, this will be the course-level parent event.
- `effective_context_code` (Annotated[str, MaxLength(255)] | None) — If specified, it indicates which calendar this event should be displayed on. For example, a section-level event would have the course's context code here, while the section's context code would be returned above.
- `participants_per_appointment` (int32 | None) — If the event is a time slot, this is the participant limit.
- `comments` (bounded_str | None) — Comments associate with this reservation.
- `web_conference_id` (web_conferences | None) — The ID of a web conference associated with the calendar event.
- `all_day` (bool | None) — Indicates whether this is an all-day event (midnight to midnight).
- `all_day_date` (date | None) — The date of this event.
- `migration_id` (Annotated[str, MaxLength(255)] | None) — The unique identifier of the migration that imported this calendar event.
- `important_dates` (bool) — Indicates if the calendar event has important dates.
- `location_name` (bounded_str | None) — The location name of the event.
- `description` (bounded_str | None) — The HTML description of the event.
- `id` (int64) — The unique identifier for a calendar event record.
- `title` (Annotated[str, MaxLength(255)] | None) — The title of the calendar event.
