from __future__ import annotations

import csv
import os
from pathlib import Path

SIS_COLUMNS = {
    "SIS User ID",
    "SIS Login ID",
    "Login ID",
    "integration_id",
    "root_account",
    "sis_user_id",
    "sis_login_id",
    "login_id",
}


def strip_sis_columns(src: Path, dst: Path) -> int:
    """Copy `src` CSV to `dst`, dropping any column whose header is in SIS_COLUMNS.

    Returns the number of rows written (excluding header). Writes atomically:
    the destination only appears on success.
    """
    src = Path(src)
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".tmp")
    rows = 0
    with src.open("r", encoding="utf-8-sig", newline="") as inp:
        reader = csv.reader(inp)
        try:
            header = next(reader)
        except StopIteration:
            tmp.write_text("", encoding="utf-8")
            os.replace(tmp, dst)
            return 0
        keep_idx = [i for i, name in enumerate(header) if name not in SIS_COLUMNS]
        kept_header = [header[i] for i in keep_idx]
        with tmp.open("w", encoding="utf-8", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(kept_header)
            for row in reader:
                writer.writerow([row[i] if i < len(row) else "" for i in keep_idx])
                rows += 1
    os.replace(tmp, dst)
    return rows
