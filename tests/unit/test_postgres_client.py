"""Unit tests for canvas_export.postgres.client."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from canvas_export.postgres.client import resolve_secret_url, validate_schema_name


class TestValidateSchemaName:
    def test_accepts_canvas(self):
        validate_schema_name("canvas")

    def test_accepts_underscores_and_digits(self):
        validate_schema_name("canvas_v2")
        validate_schema_name("public")
        validate_schema_name("dap_2024_03")

    @pytest.mark.parametrize(
        "bad",
        [
            "canvas; DROP TABLE courses",
            "canvas.public",
            "canvas-main",
            "canvas main",
            "",
            "канvas",  # non-ASCII
        ],
    )
    def test_rejects_unsafe(self, bad):
        with pytest.raises(ValueError):
            validate_schema_name(bad)


class TestResolveSecretUrl:
    def _patch_secret(self, secret_dict):
        """Patch boto3.Session().client('secretsmanager') to return a stub."""
        client = MagicMock()
        client.get_secret_value.return_value = {"SecretString": json.dumps(secret_dict)}
        session = MagicMock()
        session.client.return_value = client
        return patch("boto3.Session", return_value=session), client

    def test_builds_dsn_from_full_secret(self):
        secret = {
            "username": "canvas_ro",
            "password": "p@ssw0rd",
            "host": "canvas-replica.internal",
            "port": 5432,
            "dbname": "canvas",
        }
        ctx, _ = self._patch_secret(secret)
        with ctx:
            url = resolve_secret_url("arn:secret", "us-east-1")
        # Password char @ must be percent-encoded.
        assert url == "postgresql://canvas_ro:p%40ssw0rd@canvas-replica.internal:5432/canvas"

    def test_defaults_port_and_dbname(self):
        secret = {
            "username": "user",
            "password": "pw",
            "host": "h",
        }
        ctx, _ = self._patch_secret(secret)
        with ctx:
            url = resolve_secret_url("arn:secret", "us-east-1")
        assert url == "postgresql://user:pw@h:5432/postgres"

    def test_url_encodes_special_chars(self):
        secret = {
            "username": "user/name",
            "password": "pw with spaces&stuff",
            "host": "h",
        }
        ctx, _ = self._patch_secret(secret)
        with ctx:
            url = resolve_secret_url("arn:secret", "us-east-1")
        assert "user%2Fname" in url
        assert "pw%20with%20spaces%26stuff" in url

    def test_missing_required_field_raises(self):
        secret = {"username": "u", "host": "h"}  # no password
        ctx, _ = self._patch_secret(secret)
        with ctx, pytest.raises(ValueError, match="password"):
            resolve_secret_url("arn:secret", "us-east-1")

    def test_passes_profile_and_region_to_session(self):
        secret = {"username": "u", "password": "p", "host": "h"}
        client = MagicMock()
        client.get_secret_value.return_value = {"SecretString": json.dumps(secret)}
        with patch("boto3.Session") as session_cls:
            session_cls.return_value.client.return_value = client
            resolve_secret_url("arn:secret", "ca-central-1", profile="staging")
            session_cls.assert_called_once_with(profile_name="staging", region_name="ca-central-1")
