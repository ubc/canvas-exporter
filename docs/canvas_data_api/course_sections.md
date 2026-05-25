# course_sections

Stores attributes for a section of a course. Sections are a group of students that have been organized for administrative purposes. When users are enrolled in a course, they are actually enrolled in one of the sections of that course. It is possible to place more than one section in course, but it is not possible to put sections within sections. All sections of a course share the same content. If a course is taught by one instructor, sections can remain under one course. However, if each section is taught by a different instructor, those sections will need to be housed under separate courses. Each section can have its own varied due dates for assignments, quizzes, and discussions. For example, a course may have sections that meet on different days of the week or in different formats (online vs. face-to-face). Sections are also beneficial when Teacher Assistants are assigned to help manage courses and oversee grading for a portion of a course enrollment. As part of SIS or manual enrollments, you can limit students to only see students in their section. Instructors can also limit students if you allow them to manually enroll users in their own courses.

**PK:** `id`

## Columns

- `name` (Annotated[str, MaxLength(255)]) — The name of the section.
- `id` (int64) — The unique identifier for the section.
- `course_id` (courses) — The unique Canvas identifier for the course in which the section belongs.
- `integration_id` (Annotated[str, MaxLength(255)] | None) — The integration ID of the section. This field is only included if there is an integration set up between CanvaS and SIS.
- `created_at` (datetime) — Timestamp for when this section was entered into the system.
- `updated_at` (datetime) — Timestamp for when the last time the section was updated.
- `workflow_state` (course_sections__workflow_state) — Life-cycle state for the section.
  - values: `active`, `deleted`
- `sis_batch_id` (sis_batches | None) — The unique identifier for the SIS import if created through SIS.
- `start_at` (datetime | None) — The start date for the section, if applicable. When a user is allowed to participate in a course, enrollment term dates, course dates, and course section dates flow together in all aspects of Canvas. Various dates allow different users to participate in the course. The hierarchy of dates are: course section dates override course dates, course dates override term dates.
- `end_at` (datetime | None) — The end date for the section, if applicable. When a user is allowed to participate in a course.
- `sis_source_id` (Annotated[str, MaxLength(255)] | None) — Id for the correlated record for the section in the SIS (assuming SIS integration has been properly configured).
- `default_section` (bool | None) — True if this is the default section.
- `accepting_enrollments` (bool | None) — True if this section is open for enrollment.
- `restrict_enrollments_to_section_dates` (bool | None) — Restrict user enrollments to the start and end dates of the section. True when "Users can only participate in the course between these dates" is checked.
- `nonxlist_course_id` (courses | None) — The unique identifier of the original course of a cross-listed section.
- `enrollment_term_id` (enrollment_terms | None) — Identifies the associated enrollment term.
