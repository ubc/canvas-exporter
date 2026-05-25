# custom_gradebook_column_data

Contains per-user data for the custom columns defined in custom_gradebook_columns.

**PK:** `id`

## Columns

- `id` (int64) — The unique identifier for a custom gradebook column data record.
- `content` (Annotated[str, MaxLength(255)]) — The particular value of the specified column for the user denoted by user_id.
- `user_id` (users) — The unique ID of the user to whom this data record applies.
- `custom_gradebook_column_id` (custom_gradebook_columns) — The ID of the associated custom column.
