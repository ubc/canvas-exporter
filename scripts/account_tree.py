"""Print the Canvas subaccount tree with course counts.

Loads .env, resolves Postgres creds (via Secrets Manager if POSTGRES_SECRET_ID
is set), queries the `accounts` + `courses` tables in the configured schema,
and prints the hierarchy with two counts per node:

  direct:  courses whose account_id == this account, workflow_state != deleted
  subtree: direct + every descendant's direct

Usage: uv run python scripts/account_tree.py
"""

from __future__ import annotations

import os
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def load_env() -> None:
    env_path = REPO / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


def main() -> int:
    load_env()
    sys.path.insert(0, str(REPO / "src"))
    import psycopg

    from canvas_export.postgres.client import resolve_secret_url, validate_schema_name

    schema = os.environ.get("POSTGRES_SCHEMA", "canvas")
    validate_schema_name(schema)

    url = os.environ.get("POSTGRES_URL")
    if not url:
        secret_id = os.environ.get("POSTGRES_SECRET_ID")
        if not secret_id:
            print("ERROR: set POSTGRES_URL or POSTGRES_SECRET_ID in .env", file=sys.stderr)
            return 2
        region = os.environ.get("AWS_REGION", "ca-central-1")
        profile = os.environ.get("AWS_PROFILE")
        url = resolve_secret_url(secret_id, region, profile)

    accounts_sql = f"""
        SELECT id, parent_account_id, name, workflow_state
        FROM {schema}.accounts
        WHERE workflow_state != 'deleted'
    """  # noqa: S608 - schema is validated above
    counts_sql = f"""
        SELECT account_id, COUNT(*) AS n
        FROM {schema}.courses
        WHERE workflow_state != 'deleted'
        GROUP BY account_id
    """  # noqa: S608
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        cur.execute(accounts_sql)  # ty: ignore[no-matching-overload]
        accounts = [
            {"id": r[0], "parent_id": r[1], "name": r[2], "state": r[3]} for r in cur.fetchall()
        ]

        cur.execute(counts_sql)  # ty: ignore[no-matching-overload]
        direct_counts: dict[int, int] = {r[0]: r[1] for r in cur.fetchall()}

    by_id = {a["id"]: a for a in accounts}
    children: dict[int | None, list[int]] = defaultdict(list)
    for a in accounts:
        children[a["parent_id"]].append(a["id"])
    for kids in children.values():
        kids.sort(key=lambda i: (by_id[i]["name"] or "").lower())

    # Subtree totals (DFS, postorder)
    subtree: dict[int, int] = {}

    def visit(aid: int) -> int:
        total = direct_counts.get(aid, 0)
        for c in children.get(aid, []):
            total += visit(c)
        subtree[aid] = total
        return total

    roots = children.get(None, [])
    for r in roots:
        visit(r)

    # ANSI styling. Disable if stdout isn't a tty or NO_COLOR is set.
    use_color = sys.stdout.isatty() and not os.environ.get("NO_COLOR")

    def c(code: str, s: str) -> str:
        return f"\033[{code}m{s}\033[0m" if use_color else s

    DIM = "2"
    BOLD = "1"
    # Depth palette — soft, distinguishable shades cycling on level.
    DEPTH_COLORS = ["38;5;39", "38;5;75", "38;5;111", "38;5;147", "38;5;183"]
    TREE = "38;5;240"  # dim grey for tree branches

    def count_color(n: int) -> str:
        if n == 0:
            return "38;5;238"  # near-invisible grey
        if n < 10:
            return "38;5;108"  # soft green
        if n < 100:
            return "38;5;179"  # amber
        if n < 500:
            return "38;5;208"  # orange
        return "38;5;203"  # red-ish for big numbers

    # Header
    grand_total_direct = sum(direct_counts.values())
    title = "Canvas subaccount tree"
    meta = f"schema={schema}   accounts={len(accounts)}   active courses={grand_total_direct:,}"
    print()
    print(f"  {c(BOLD, title)}")
    print(f"  {c(DIM, meta)}")
    print()
    legend_parts = [
        c(count_color(0), "0"),
        c(count_color(5), "<10"),
        c(count_color(50), "<100"),
        c(count_color(200), "<500"),
        c(count_color(1000), "500+"),
    ]
    print(f"  {c(DIM, 'count scale:')} " + " ".join(legend_parts))
    print()

    def render(aid: int, prefix: str = "", last: bool = True, depth: int = 0) -> None:
        a = by_id[aid]
        branch_raw = "└── " if last else "├── "
        branch = c(TREE, branch_raw)
        direct = direct_counts.get(aid, 0)
        sub = subtree.get(aid, 0)
        kids = children.get(aid, [])

        name_color = DEPTH_COLORS[min(depth, len(DEPTH_COLORS) - 1)]
        name_raw = a["name"] or "(unnamed)"
        # Bold + 256-color in a single SGR so ANSI-to-image renderers
        # (e.g. `freeze`) don't lose the color when bold is set separately.
        name_styled = f"\033[1;{name_color}m{name_raw}\033[0m" if use_color else name_raw
        id_styled = c(DIM, f"#{aid}")

        direct_str = c(count_color(direct), f"{direct:>5,}")
        if kids:
            sub_str = c(count_color(sub), f"{sub:>5,}")
            counts = f"{direct_str} {c(DIM, '·')} {sub_str}"
        else:
            # Leaf: only one number, but pad so the column still aligns.
            counts = f"{direct_str} {c(DIM, '·')} {' ' * 5}"

        print(f"  {counts}   {prefix}{branch}{name_styled} {id_styled}")

        # Blank line after top-level branches for breathing room.
        new_prefix = prefix + c(TREE, "    " if last else "│   ")
        for i, ch in enumerate(kids):
            render(ch, new_prefix, last=(i == len(kids) - 1), depth=depth + 1)
        if depth == 1 and not last:
            print(f"  {' ' * 13}  {prefix}{c(TREE, '│')}")

    print(f"  {c(DIM, 'direct · subtree')}")
    print()
    for i, r in enumerate(roots):
        render(r, "", last=(i == len(roots) - 1), depth=0)
    print()

    # Orphans (parent_account_id points outside the active set)
    seen = set(by_id)
    orphans = [a for a in accounts if a["parent_id"] is not None and a["parent_id"] not in seen]
    if orphans:
        print(
            c(
                count_color(500),
                f"  ! {len(orphans)} account(s) reference a parent not in the active set:",
            )
        )
        for a in orphans[:10]:
            print(f"    - {a['name']!r} id={a['id']} parent_id={a['parent_id']}")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
