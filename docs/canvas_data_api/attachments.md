# attachments

Describes files in Canvas.

**PK:** `id`

## Columns

- `deleted_at` (datetime | None) — Timestamp showing when this record was deleted. If the record has not been deleted the value will be NULL.
- `user_id` (users | None) — The unique ID of a user.
- `created_at` (datetime | None) — Timestamp showing when an attachments record was created.
- `updated_at` (datetime | None) — Timestamp showing when an attachments record was updated.
- `workflow_state` (attachments__workflow_state | None) — Current workflow state of the attachment.
  - values: `deleted`, `errored`, `pending_upload`, `processed`, `processing`, `to_be_zipped`, `unattached`, `unattached_temporary`, `zipped`, `zipping`
- `unlock_at` (datetime | None) — The date-time to unlock the file at.
- `lock_at` (datetime | None) — The date-time to lock the file at.
- `context_id` (None | accounts | assessment_questions | assignments | attachments | content_exports | content_migrations | courses | eportfolios | epub_exports | gradebook_uploads | groups | group_and_membership_importers | submissions | purgatories | folders | outcome_imports | quizzes | quiz_statistics | quiz_submissions | sis_batches | users) — The unique identifier of the attachments's context.
- `context_type` (attachments__context_type | None) — The type of the object represented by context_id.
  - values: `Account`, `AssessmentQuestion`, `Assignment`, `Attachment`, `ContentExport`, `ContentMigration`, `Course`, `Eportfolio`, `EpubExport`, `Folder`, `GradebookUpload`, `Group`, `GroupAndMembershipImporter`, `OutcomeImport`, `Purgatory`, `Quizzes::Quiz`, `Quizzes::QuizStatistics`, `Quizzes::QuizSubmission`, `SisBatch`, `Submission`, `User`
- `folder_id` (folders | None) — The unique identifier of a folder record.
- `filename` (bounded_str | None) — The name of the actual file.
- `locked` (bool | None) — Flag if file is locked or available.
- `file_state` (attachments__file_state | None) — Similar to workflow_state but for the file itself.
  - values: `unpublished`, `published`, `deleted`, `available`, `hidden`, `errored`, `broken`, `public`
- `media_entry_id` (Annotated[str, MaxLength(255)] | None) — The ID of a Kaltura/Notorious media entry associated with the file.
- `md5` (Annotated[str, MaxLength(255)] | None) — A hash of the file. Historically this was MD5 in Canvas Data 1 and API but newer records store a SHA512 in this column.
- `replacement_attachment_id` (attachments | None) — The unique identifier of the attachment that this record replaced.
- `usage_rights_id` (usage_rights | None) — The unique identifier for the usage_rights record.
- `modified_at` (datetime | None) — Timestamp showing when an attachment record was updated.
- `viewed_at` (datetime | None) — Timestamp showing when an attachment record was last viewed.
- `could_be_locked` (bool | None) — True if the file is in a lockable module item.
- `migration_id` (Annotated[str, MaxLength(255)] | None) — Only applicable for files which have been imported via a content migration, an opaque identifier for the file in its source. This field is used by Canvas to identify when a file is being re-imported, and can also be used to identify multiple files that have been copied from the same source.
- `namespace` (Annotated[str, MaxLength(255)] | None) — The asset string of the root account associated with the file's storage.
- `id` (int64) — The unique identifier of an attachment record.
- `size` (int64 | None) — The size of the file in bytes.
- `display_name` (bounded_str | None) — The attachment name that is displayed.
- `content_type` (Annotated[str, MaxLength(255)] | None) — MIME type of the associated file.
- `uuid` (Annotated[str, MaxLength(255)] | None) — The UUID of the attachment.
- `root_attachment_id` (attachments | None) — Identifier of the source file from which this file was copied and created. Defaults to NULL when this is the only copy.
