# courses

Stores attributes for a course.

**PK:** `id`

## Columns

- `storage_quota` (int64 | None) — The total amount of storage space (in bytes) allowed to be used by files in the course.
- `integration_id` (Annotated[str, MaxLength(255)] | None) — the integration identifier for the course, if defined.
- `lti_context_id` (Annotated[str, MaxLength(255)] | None) — UUID of the Canvas context in LTI standard. secondary ID for this context, could be used in API to identify resource as well.
- `sis_batch_id` (int64 | None) — The unique identifier for the SIS import.
- `created_at` (datetime) — The date the course was created.
- `updated_at` (datetime) — The time the course was last updated.
- `workflow_state` (courses__workflow_state) — Life-cycle state for the course.
  - values: `created`, `claimed`, `available`, `completed`, `deleted`
- `account_id` (accounts) — Points to the account associated with the course.
- `grading_standard_id` (grading_standards | None) — The grading standard associated with the course.
- `start_at` (datetime | None) — The start date for the course, if applicable. If NULL, then use start_at value from enrollment_terms table. Enrollment term dates, course dates, and course section dates flow together in all aspects of Canvas. Various dates allow different users to participate in the course. The hierarchy of dates are: course section dates override course dates, course dates override term dates.
- `sis_source_id` (Annotated[str, MaxLength(255)] | None) — The SIS identifier for the course, if defined.
- `group_weighting_scheme` (Annotated[str, MaxLength(255)] | None) — Whether final grades will be weighted based on the group_weight value of assignment groups percent if weighted equal or NULL otherwise.
- `conclude_at` (datetime | None) — The end date for the course, if applicable. If NULL, then use start_at value from enrollment_terms table.
- `is_public` (bool | None) — True if the course is publicly visible.
- `allow_student_wiki_edits` (bool | None) — Whether Pages in the course can be created and are editable by students.
- `syllabus_body` (bounded_str | None) — User-generated HTML for the course syllabus.
- `default_wiki_editing_roles` (Annotated[str, MaxLength(255)] | None) — Comma-separated list used as the default editing_roles value for new wiki_pages in the course.
- `wiki_id` (wikis | None) — Foreign key to the wikis dataset.
- `allow_student_organized_groups` (bool | None) — Whether students are able to organize their own groups.
- `course_code` (Annotated[str, MaxLength(255)] | None) — The course code.
- `default_view` (Annotated[str, MaxLength(255)] | None) — the type of page that users will see when they first visit the course - feed : Recent Activity Dashboard - wiki : Wiki Front Page - modules : Course Modules/Sections Page - assignments : Course Assignments List - syllabus : Course Syllabus Page other types may be added in the future.
- `abstract_course_id` (abstract_courses | None) — Foreign key to the abstract_courses table.
- `enrollment_term_id` (enrollment_terms) — The enrollment term associated with the course.
- `open_enrollment` (bool | None) — Whether the course has enabled open enrollment.
- `tab_configuration` (Annotated[bounded_str, YamlStringToJsonObject(), SpecialConversion()] | None) — A JSON serialized list detailing the order and visibility status of tabs in the left-hand navigation for the course.
- `turnitin_comments` (bounded_str | None) — Comments to be shown to students when submitting a Turnitin-enabled assignment.
- `self_enrollment` (bool | None) — Whether the course has enabled self enrollment.
- `license` (Annotated[str, MaxLength(255)] | None) — The default license for content in the course; private : Private (Copyrighted), public_domain : Public Domain, cc_by : CC Attribution, cc_by_sa : CC Attribution Share Alike, cc_by_nc : CC Attribution Noncommercial, cc_by_nc_sa : CC Attribution Noncommercial Share Alike, cc_by_nd : CC Attribution No Derivatives, cc_by_nc_nd : CC Attribution Noncommercial No Derivatives.
- `indexed` (bool | None) — Whether the course is included in the public course index.
- `restrict_enrollments_to_course_dates` (bool | None) — Whether the course's start and end dates will override dates from the term when determining user access.
- `template_course_id` (courses | None) — If set, this course was originally created via SIS when a section was marked to be cross listed to a non-existent course, using attributes from the original section's course and setting that course ID here.
- `replacement_course_id` (courses | None) — The ID of the course created to replace this one when it had its content reset.
- `public_description` (bounded_str | None) — The public description of the course.
- `self_enrollment_code` (Annotated[str, MaxLength(255)] | None) — The alpha-numeric code students can use to enroll in the course through self enrollment.
- `self_enrollment_limit` (int32 | None) — The number of students that can enroll in the course through self enrollment.
- `turnitin_id` (int64 | None) — A unique identifier for use with Turnitin.
- `show_announcements_on_home_page` (bool | None) — Whether announcements will be shown on the course home page.
- `home_page_announcement_limit` (int32 | None) — The maximum number of announcements to show on the course home page.
- `latest_outcome_import_id` (int64 | None) — The ID of the most recent Outcome Import for the course.
- `grade_passback_setting` (Annotated[str, MaxLength(255)] | None) — The grade_passback_setting set on the course.
- `template` (bool) — Course is marked as a template for accounts to use.
- `homeroom_course` (bool) — Course is marked as a homeroom course.
- `sync_enrollments_from_homeroom` (bool) — Enrollments for this course will be synced from the associated homeroom.
- `homeroom_course_id` (courses | None) — Points to the homeroom course from which this course receives its enrollments.
- `locale` (Annotated[str, MaxLength(255)] | None) — The course-set locale, if applicable.
- `name` (Annotated[str, MaxLength(255)] | None) — The full name of the course.
- `id` (int64) — The unique identifier for the course.
- `time_zone` (Annotated[str, MaxLength(255)] | None) — The course's IANA time zone name.
- `uuid` (Annotated[str, MaxLength(255)] | None) — The UUID of the course.
- `settings` (Annotated[ courses__settings , YamlStringToJsonObject()] | None) — Miscellaneous settings for the course.
