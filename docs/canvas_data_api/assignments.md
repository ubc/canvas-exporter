# assignments

This table stores attributes for assignments. There is one record in this table for each assignment.

**PK:** `id`

## Columns

- `integration_id` (Annotated[str, MaxLength(255)] | None) — Third Party unique identifier for Assignments.
- `lti_context_id` (bounded_str | None) — UUID of the Canvas context in LTI standard. Secondary ID for this context, could be used in API to identify resource as well.
- `created_at` (datetime | None) — The time at which this assignment was originally created.
- `updated_at` (datetime | None) — The time at which this assignment was last modified.
- `workflow_state` (assignments__workflow_state) — Current workflow state of the assignment.
  - values: `unpublished`, `published`, `deleted`, `duplicating`, `fail_to_import`, `failed_to_duplicate`, `failed_to_import`, `failed_to_migrate`, `importing`, `migrating`, `outcome_alignment_cloning`, `failed_to_clone_outcome_alignment`
- `due_at` (datetime | None) — The due date for the assignment. Returns NULL if not present.
- `unlock_at` (datetime | None) — The unlock date, meaning that the assignment is unlocked after this date. Returns NULL if not present.
- `lock_at` (datetime | None) — The lock date, meaning that the assignment is locked after this date. Returns NULL if not present.
- `points_possible` (float64 | None) — The maximum points possible for the assignment.
- `grading_type` (assignments__grading_type | None) — The type of grading the assignment receives.
  - values: `gpa_scale`, `letter_grade`, `not_graded`, `pass_fail`, `percent`, `points`, `default`
- `submission_types` (Annotated[List[ assignments__submission_types ], SpecialConversion()] | None) — The types of submissions allowed for this assignment.
  - values: `discussion_topic`, `online_quiz`, `on_paper`, `none`, `external_tool`, `online`, `online_text_entry`, `online_url`, `online_upload`, `media_recording`, `not_graded`, `wiki_page`, `student_annotation`, `default_external_tool`
- `assignment_group_id` (assignment_groups | None) — Identifies which assignment grouping the particular assignment is part of (assignment groups may have a scoring weight to determine how much of the assignment group contributes to the total grade).
- `grading_standard_id` (grading_standards | None) — The ID of the grading standard being applied to this assignment. Valid if grading_type is letter_grade or gpa_scale .
- `submissions_downloads` (int32 | None) — Number of times submissions have been downloaded in a zip bundle.
- `peer_review_count` (int32 | None) — Represents the amount of reviews each user is assigned. NOTE: This key is NOT present unless you have automatic_peer_reviews set to true.
- `peer_reviews_due_at` (datetime | None) — Timestamp for when peer reviews should be completed.
- `peer_reviews_assigned` (bool) — True if all peer reviews have been assigned.
- `peer_reviews` (bool) — Indicates if peer reviews are required for this assignment.
- `context_id` (courses) — The ID of the object this assignment belongs to. Typically course.
- `context_type` (assignments__context_type) — The type of object this assignment belongs to.
  - values: `Course`
- `automatic_peer_reviews` (bool) — Indicates if peer reviews are assigned automatically. If false, the teacher is expected to manually assign peer reviews.
- `all_day` (bool) — True if a specific time for when the assignment is due was not given. The effective due time will be 11:59pm.
- `all_day_date` (date | None) — The date version of the due date if the all_day flag is true.
- `could_be_locked` (bool) — True if the assignment is under a module that can be locked.
- `migration_id` (Annotated[str, MaxLength(255)] | None) — The unique identifier of the migration that imported this assignment. For assignments which have been imported via a content migration, an opaque identifier for the assignment in its source. This field is used by Canvas to identify when an assignment is being re-imported, and can also be used to identify multiple assignments that have been copied from the same source.
- `grade_group_students_individually` (bool) — If this is a group assignment, boolean flag indicating whether or not students will be graded individually.
- `anonymous_peer_reviews` (bool) — If true, hide the identities of peer-reviewing and peer-reviewed students. Only relevant if peer_reviews is true.
- `turnitin_enabled` (bool) — Flag indicating whether or not Turnitin has been enabled for the assignment. NOTE: This flag will not appear unless your account has the Turnitin plugin available.
- `allowed_extensions` (Annotated[str, MaxLength(255)] | None) — Allowed file extensions, which take effect if submission_types includes online_upload .
- `group_category_id` (group_categories | None) — The ID of the assignment's group set, if this is a group assignment. For group discussions, set group_category_id on the discussion topic, not the linked assignment.
- `freeze_on_copy` (bool) — Indicates if assignment will be frozen when it is copied. NOTE: This field will only be present if the AssignmentFreezer plugin is available for your account.
- `only_visible_to_overrides` (bool) — Indicates whether the assignment is only visible to overrides.
- `post_to_sis` (bool) — Present if Sync Grades to Student Information System feature is enabled.
- `moderated_grading` (bool) — Indicates if the assignment is moderated.
- `grades_published_at` (datetime | None) — For assignments with moderated grading, a timestamp identifying when provisional grades were published.
- `omit_from_final_grade` (bool) — If true, the assignment will be omitted from the student's final grade.
- `intra_group_peer_reviews` (bool) — Indicates whether or not members from within the same group on a group assignment can be assigned to peer review their own group's work.
- `vericite_enabled` (bool) — Flag indicating whether or not VeriCite has been enabled for the assignment. NOTE: This flag will not appear unless your account has the VeriCite plugin available.
- `anonymous_instructor_annotations` (bool) — Flag indicating whether instructor annotations in document submissions for this assignment should be anonymous.
- `duplicate_of_id` (assignments | None) — If the assignment is a duplicate, the ID of the original assignment.
- `anonymous_grading` (bool | None) — Indicates if the assignment is graded anonymously. If true, graders cannot see student identities.
- `graders_anonymous_to_graders` (bool | None) — Indicates if provisional graders' identities are hidden from other provisional graders. Only relevant for moderated assignments with grader_comments_visible_to_graders set to true.
- `grader_count` (int32 | None) — The maximum number of provisional graders who may issue grades for this assignment. Only relevant for moderated assignments. Must be a positive value, and must be set to 1 if the course has fewer than two active instructors. Otherwise, the maximum value is the number of active instructors in the course minus one, or 10 if the course has more than 11 active instructors.
- `grader_comments_visible_to_graders` (bool | None) — Indicates if provisional graders' comments are visible to other provisional graders. Only relevant for moderated assignments.
- `grader_section_id` (course_sections | None) — Graders for an assignment with anonymous moderated marking are assigned from this section if provided, or all sections otherwise.
- `final_grader_id` (users | None) — User ID of the final grader.
- `grader_names_visible_to_final_grader` (bool | None) — Indicates if provisional grader identities are visible to the final grader. Only relevant for moderated assignments.
- `allowed_attempts` (int32 | None) — The number of submission attempts a student can make for this assignment. -1 is considered unlimited.
- `sis_source_id` (bounded_str | None) — ID for the correlated record for the assignment in the Student Information System. It can be NULL.
- `annotatable_attachment_id` (attachments | None) — For an Annotated Document type assignment, the ID of the annotatable attachment.
- `important_dates` (bool) — Indicates if the assignment has important dates.
- `description` (bounded_str | None) — The assignment description in an HTML fragment.
- `position` (int32 | None) — The sorting order of the assignment in the group.
- `id` (int64) — Primary key for this record in the Canvas assignments table.
- `title` (Annotated[str, MaxLength(255)] | None) — Title of the assignment.
- `turnitin_settings` (Annotated[ assignments__turnitin_settings , YamlStringToJsonObject()] | None) — Miscellaneous settings for Turnitin.
- `parent_assignment_id` (assignments | None) — Parent of assignment.
- `type` (assignments__type | None) — Type of assignment.
  - values: `Assignment`, `SubAssignment`
- `has_sub_assignments` (bool | None) — Indicates if this assignment has sub assignments.
