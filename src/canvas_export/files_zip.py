"""Stream ``web_resources/`` from a Canvas ``.imscc`` into a standalone zip.

The Phase 2 emitters (CD2 → mbz/html/wxr) don't carry file blobs — CD2 only
holds file metadata. Blobs live inside the Canvas API-produced ``.imscc``
cartridge under ``web_resources/``. For non-Moodle formats we ship those
blobs as a sidecar ``<course_id>-files.zip`` so the importer has the
binaries without re-fetching from Canvas. Lives outside the emitter
packages so the orchestrator can invoke it in the same per-course pass
that runs the mbz/html/wxr emitters.

Raw member copy: ``<course_id>-files.zip`` is just the imscc's
``web_resources/`` subtree under the same paths. Both archives are zips,
so each member's *already-compressed* bytes are copied verbatim — no
decompress, no recompress. Canvas DEFLATEs every ``web_resources/`` entry
(measured ratio ~0.95: the content is already-compressed media — PDFs,
JPEGs, MP4s — so DEFLATE barely shrinks it), which made the old
decompress→recompress pass burn two full DEFLATE passes per blob for no
size benefit. We let :mod:`zipfile` build the local headers
(``ZipInfo.FileHeader``) and the central directory + ZIP64 records
(``close`` → ``_write_end_record``); only the compressed payload is
hand-streamed. Output stays deterministic: members sorted by arcname,
pinned mtime, source ``extra`` fields dropped.
"""

from __future__ import annotations

import os
import struct
import zipfile
from pathlib import Path

_WEB_RESOURCES_PREFIX = "web_resources/"
_DETERMINISTIC_TIME = (1980, 1, 1, 0, 0, 0)
_CHUNK = 1 << 20  # 1 MiB
_MASK_ENCRYPTED = 0x1

# Frozen PKZIP local file header layout (APPNOTE 4.3.7): a 30-byte fixed
# portion, then the variable filename + extra field. The two 16-bit
# little-endian lengths sit at offsets 26 and 28.
_LOCAL_HEADER_SIG = b"PK\x03\x04"
_LOCAL_HEADER_SIZE = 30


def pack_web_resources(src_imscc: Path, dest_zip: Path) -> int:
    """Copy entries under ``web_resources/`` from ``src_imscc`` into ``dest_zip``.

    Returns the number of file entries written. Directory-only entries are
    skipped. Members are written in sorted arcname order with a
    deterministic mtime, and their compressed bytes are copied raw — so
    repeated runs produce byte-identical zips.
    """
    with zipfile.ZipFile(src_imscc, "r") as src:
        members = sorted(
            (
                info
                for info in src.infolist()
                if info.filename.startswith(_WEB_RESOURCES_PREFIX) and not info.is_dir()
            ),
            key=lambda info: info.filename,
        )
        if not members:
            return 0

        tmp = dest_zip.with_suffix(dest_zip.suffix + ".tmp")
        try:
            with zipfile.ZipFile(tmp, "w") as out:
                for info in members:
                    _raw_copy_member(src, info, out)
            os.replace(tmp, dest_zip)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise

    return len(members)


def _raw_copy_member(
    src: zipfile.ZipFile, info: zipfile.ZipInfo, out: zipfile.ZipFile
) -> None:
    """Copy one member's compressed payload from ``src`` into ``out`` verbatim.

    Writes the local file header + raw data straight to ``out.fp`` and
    registers the entry so ``out.close()`` emits its central-directory
    record. ``out`` must not also be written through the normal
    :meth:`zipfile.ZipFile.writestr` / :meth:`~zipfile.ZipFile.open` path.
    """
    if info.flag_bits & _MASK_ENCRYPTED:
        raise zipfile.BadZipFile(f"encrypted member not supported: {info.filename}")

    src_fp, out_fp = src.fp, out.fp
    assert src_fp is not None and out_fp is not None, "archives must be open"

    data_offset = _local_data_offset(src, info)

    # A fresh ZipInfo: pinned mtime, no inherited ``extra`` (Canvas's
    # per-file timestamp/UID extras would otherwise leak in and are not
    # needed). compress_type is preserved so the raw bytes stay valid.
    zinfo = zipfile.ZipInfo(filename=info.filename, date_time=_DETERMINISTIC_TIME)
    zinfo.compress_type = info.compress_type
    zinfo.compress_size = info.compress_size
    zinfo.file_size = info.file_size
    zinfo.CRC = info.CRC
    zinfo.external_attr = 0o644 << 16
    zinfo.create_system = 3  # Unix — deterministic regardless of build host
    zinfo.flag_bits = 0  # no data descriptor: CRC + sizes live in the header
    zinfo.header_offset = out_fp.tell()

    zip64 = info.file_size > zipfile.ZIP64_LIMIT or info.compress_size > zipfile.ZIP64_LIMIT
    out_fp.write(zinfo.FileHeader(zip64))

    # Stream the already-compressed payload verbatim — no (de)compression.
    src_fp.seek(data_offset)
    remaining = info.compress_size
    while remaining > 0:
        chunk = src_fp.read(min(remaining, _CHUNK))
        if not chunk:
            raise zipfile.BadZipFile(f"truncated data for {info.filename}")
        out_fp.write(chunk)
        remaining -= len(chunk)

    # Hand the entry to zipfile so close() writes its central-directory
    # record (and a ZIP64 record when the sizes/offset need one).
    out.start_dir = out_fp.tell()
    out.filelist.append(zinfo)
    out.NameToInfo[zinfo.filename] = zinfo
    # close() only flushes the central directory when _didModify is set;
    # the normal writestr/open paths set it, the raw path must do so too.
    out._didModify = True  # ty: ignore[unresolved-attribute]


def _local_data_offset(src: zipfile.ZipFile, info: zipfile.ZipInfo) -> int:
    """Offset of a member's payload, read from its *local* file header.

    The local header's filename/extra-field lengths can differ from the
    central directory's, so the data start can't be derived from ``info``
    alone — the local header must be parsed.
    """
    fp = src.fp
    assert fp is not None
    fp.seek(info.header_offset)
    header = fp.read(_LOCAL_HEADER_SIZE)
    if len(header) != _LOCAL_HEADER_SIZE or header[:4] != _LOCAL_HEADER_SIG:
        raise zipfile.BadZipFile(f"bad local header for {info.filename}")
    name_len, extra_len = struct.unpack("<HH", header[26:30])
    return info.header_offset + _LOCAL_HEADER_SIZE + name_len + extra_len
