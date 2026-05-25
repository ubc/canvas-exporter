# developer_keys

A table representing a set of credentials used for API access. Contains both normal API keys and the LTI keys used in LTI 1.3 apps.

**PK:** `id`

## Columns

- `name` (Annotated[str, MaxLength(255)] | None) — The name of the developer key.
- `id` (int64) — The unique identifier for a developer key record.
- `user_id` (users | None) — The unique ID of a user.
- `created_at` (datetime) — Timestamp of when a developer_keys record was created.
- `updated_at` (datetime) — Timestamp of when a developer_keys record was updated.
- `scopes` (json | None) — The list of scopes the developer key's access tokens may use.
- `workflow_state` (developer_keys__workflow_state) — The workflow state of the developer key.
  - values: `active`, `deleted`, `inactive`
- `account_id` (accounts | None) — Points to the account associated with the course. Could be Canvas root account or sub-account ID.
- `redirect_uri` (Annotated[str, MaxLength(255)] | None) — (legacy) The valid redirect URI for the developer key.
- `icon_url` (Annotated[str, MaxLength(255)] | None) — A URL pointing to the icon of the developer key.
- `redirect_uris` (List[Annotated[str, MaxLength(255)]]) — The list of valid redirect URIs for the developer key.
- `notes` (bounded_str | None) — Any notes added to the developer key.
- `access_token_count` (int32) — The number of times the developer key has been used.
- `require_scopes` (bool) — Whether or not access token for the developer key are required to be scoped.
- `test_cluster_only` (bool) — If true, the developer key's access tokens are only valid on Canvas test and beta instances.
- `public_jwk` (bounded_str | None) — The public key (in JWK format) for the developer key. Used if the developer key is associated with an LTI 1.3 tool.
- `allow_includes` (bool) — If true, requests made with this key's access token can use "includes" parameters to retrieve additional data in each request.
- `is_lti_key` (bool) — If true, the developer key is intended to be used with LTI 1.3 tools.
- `client_credentials_audience` (bounded_str | None) — The intended audience of client credentials issued by the developer key. If internal (default), credentials will be verified by Canvas; if external, credentials will be verified by other parties using Canvas' public key.
- `email` (Annotated[str, MaxLength(255)] | None) — The email address of the developer key's owner.
- `user_name` (Annotated[str, MaxLength(255)] | None) — the login ID of the user who originated developer key.
