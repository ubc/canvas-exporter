"""Raw-copy behaviour of ``pack_web_resources``.

Builds synthetic .imscc cartridges and asserts ``<cid>-files.zip`` carries
every ``web_resources/`` member byte-for-byte, with compressed payloads
copied verbatim (no decompress / recompress) and deterministic output.
"""

from __future__ import annotations

import os
import zipfile

from canvas_export.files_zip import pack_web_resources


def _make_imscc(path, members) -> None:
    """Write an .imscc fixture. ``members``: list of (arcname, data, compress_type)."""
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("imsmanifest.xml", "<manifest/>")  # non-web_resources noise
        for arcname, data, ctype in members:
            zi = zipfile.ZipInfo(arcname)
            zi.compress_type = ctype
            zf.writestr(zi, data)


def test_round_trips_every_member(tmp_path):
    imscc = tmp_path / "c.imscc"
    members = [
        ("web_resources/notes.txt", b"plain text line\n" * 500, zipfile.ZIP_DEFLATED),
        ("web_resources/sub/photo.bin", os.urandom(40_000), zipfile.ZIP_STORED),
        ("web_resources/a/b/deep.dat", b"x" * 10, zipfile.ZIP_DEFLATED),
    ]
    _make_imscc(imscc, members)
    out = tmp_path / "c-files.zip"

    assert pack_web_resources(imscc, out) == 3
    with zipfile.ZipFile(out) as zf:
        assert zf.testzip() is None  # every member's CRC validates
        assert zf.namelist() == sorted(name for name, _, _ in members)
        for name, data, _ in members:
            assert zf.read(name) == data


def test_payload_copied_raw_not_recompressed(tmp_path):
    """The output member's compressed bytes must match the source's exactly
    — proof the payload was copied raw rather than decompressed+recompressed."""
    imscc = tmp_path / "c.imscc"
    # Highly compressible: a recompress at a different level would change
    # compress_size, so an exact match pins down the verbatim copy.
    _make_imscc(imscc, [("web_resources/big.txt", b"abc" * 10_000, zipfile.ZIP_DEFLATED)])
    out = tmp_path / "c-files.zip"
    pack_web_resources(imscc, out)

    with zipfile.ZipFile(imscc) as src, zipfile.ZipFile(out) as dst:
        s = src.getinfo("web_resources/big.txt")
        d = dst.getinfo("web_resources/big.txt")
        assert d.compress_type == s.compress_type == zipfile.ZIP_DEFLATED
        assert d.compress_size == s.compress_size
        assert d.file_size == s.file_size
        assert d.CRC == s.CRC
        assert d.compress_size < d.file_size  # the source really was compressed


def test_output_is_deterministic(tmp_path):
    imscc = tmp_path / "c.imscc"
    _make_imscc(
        imscc,
        [
            ("web_resources/z.txt", b"zzz" * 100, zipfile.ZIP_DEFLATED),
            ("web_resources/a.txt", b"aaa" * 100, zipfile.ZIP_DEFLATED),
        ],
    )
    first = tmp_path / "first.zip"
    second = tmp_path / "second.zip"
    pack_web_resources(imscc, first)
    pack_web_resources(imscc, second)
    assert first.read_bytes() == second.read_bytes()


def test_empty_web_resources_returns_zero(tmp_path):
    imscc = tmp_path / "c.imscc"
    with zipfile.ZipFile(imscc, "w") as zf:
        zf.writestr("imsmanifest.xml", "<manifest/>")
        zf.writestr("course_settings/canvas_export.txt", "meta")
    out = tmp_path / "c-files.zip"
    assert pack_web_resources(imscc, out) == 0
    assert not out.exists()


def test_non_ascii_filename_round_trips(tmp_path):
    imscc = tmp_path / "c.imscc"
    name = "web_resources/café/résumé pièce.txt"
    _make_imscc(imscc, [(name, b"accented content " * 50, zipfile.ZIP_DEFLATED)])
    out = tmp_path / "c-files.zip"
    pack_web_resources(imscc, out)
    with zipfile.ZipFile(out) as zf:
        assert zf.namelist() == [name]
        assert zf.read(name) == b"accented content " * 50


def test_zip64_branch(tmp_path, monkeypatch):
    """Force the ZIP64 local-header path on tiny members and confirm the
    output is still a valid, round-tripping archive."""
    monkeypatch.setattr(zipfile, "ZIP64_LIMIT", 4)
    imscc = tmp_path / "c.imscc"
    _make_imscc(
        imscc,
        [
            ("web_resources/one.bin", os.urandom(2048), zipfile.ZIP_STORED),
            ("web_resources/two.txt", b"deflate me " * 80, zipfile.ZIP_DEFLATED),
        ],
    )
    out = tmp_path / "c-files.zip"
    assert pack_web_resources(imscc, out) == 2
    with zipfile.ZipFile(imscc) as src, zipfile.ZipFile(out) as dst:
        assert dst.testzip() is None
        for name in ("web_resources/one.bin", "web_resources/two.txt"):
            assert dst.read(name) == src.read(name)
