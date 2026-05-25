# enrollments

This table stores user enrollments. An enrollment represents a user's association with a specific course and section. There may be multiple records associated with a course_id and user_id combination (records are unique on: course_id , user_id , course_section_id , role_id , workflow_state , associated_user_id ).

**PK:** `id`

## Columns

- `sis_batch_id` (sis_batches | None) — The unique identifier for the SIS import. This field is only included if the user has permission to manage SIS information.
- `user_id` (users) — The unique ID of the user.
- `created_at` (datetime) — The created time of the enrollment.
- `updated_at` (datetime) — The updated time of the enrollment.
- `workflow_state` (enrollments__workflow_state) — Life-cycle state for the user's enrollment in the course.
  - values: `creation_pending`, `invited`, `rejected`, `active`, `inactive`, `completed`, `deleted`
- `role_id` (roles) — The ID of the enrollment role.
- `start_at` (datetime | None) — The start time of the enrollment, in ISO8601 format.
- `end_at` (datetime | None) — The end time of the enrollment, in ISO8601 format.
- `course_id` (courses) — The unique ID of the course.
- `completed_at` (datetime | None) — Enrollment completed date.
- `course_section_id` (course_sections) — The Section Integration ID in which the enrollment is associated. This field is only included if the user has permission to view SIS information.
- `grade_publishing_status` (Annotated[str, MaxLength(255)] | None) — Used internally with grade passback functionality.
- `associated_user_id` (users | None) — The unique ID of the associated user. Will be NULL unless type is ObserverEnrollment.
- `self_enrolled` (bool | None) — Enrollment was created via self-enrollment.
- `limit_privileges_to_course_section` (bool) — User can only access his or her own course section.
- `last_activity_at` (datetime | None) — The last activity time of the user for the enrollment. This time stamp updates when a user navigates through the course using the Course Navigation menu, replies to a discussion or submits an assignment or quiz, and when they access course files and pages (does not include mobile interactions or group participation).
- `total_activity_time` (int32 | None) — The total activity time of the user for the enrollment, in seconds. If user is viewing a page and is enrolled in that particular course, then the time is incremented. Requires at least 2 minutes, but not more than 10 (e.g. if a student just checks their grade or due date and was on the page for less than 2 min, it doesn't get counted). May not be incremented for page views through mobile app (will get incremented for page views through mobile browser); does not include group activity or page views for videos that do not include intermediate page requests, such as a half-hour recorded lecture.
- `sis_pseudonym_id` (pseudonyms | None) — If enrolled via SIS import, which pseudonym was referenced to create this enrollment. It is the user ID that was referenced when an enrollment was created via SIS. it's used for some LTI calls to try and send consistent IDs. also used for splitting accidentally-merged-users to decide which way the enrollments should go.
- `last_attended_at` (datetime | None) — The last attended date of the user for the enrollment in a course. The UI facing field that could be set by an end user or API call.
- `id` (int64) — The ID of the enrollment.
- `type` (enrollments__type) — The base enrollment type.
  - values: `StudentEnrollment`, `TeacherEnrollment`, `TaEnrollment`, `DesignerEnrollment`, `ObserverEnrollment`, `StudentViewEnrollment`
