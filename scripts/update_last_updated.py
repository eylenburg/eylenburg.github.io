#!/usr/bin/env python3
"""
Update "Last updated" dates when watched table/SVG/PNG content is newer
than the date shown on the page.

Uses the author date of the newest git commit that changed the watched
content. Never rewinds a date. Run with --dry-run to print without writing.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
MONTH_INDEX = {name.lower(): i + 1 for i, name in enumerate(MONTHS)}

TABLE_OPEN_RE = re.compile(r"<table\b[^>]*>", re.IGNORECASE)
FULL_DATE_RE = re.compile(
    r"Last updated:\s+(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})"
)
MONTH_DATE_RE = re.compile(r"Last updated:\s+([A-Za-z]+)\s+(\d{4})")
INDEX_DATE_RE = re.compile(r"\(last update:\s+([A-Za-z]+)\s+(\d{4})\)")

# file, date_id, format ('full' | 'month'), source, index_id
# source is ('table-class', class_name) | ('table-ids', (id, ...)) | ('file', relpath)
PAGES = [
    {
        "file": "countries.htm",
        "date_id": "last-updated",
        "format": "full",
        "source": ("table-class", "comparison"),
        "index_id": "index-updated-countries",
    },
    {
        "file": "os_comparison.htm",
        "date_id": "last-updated",
        "format": "full",
        "source": ("table-class", "comparison"),
        "index_id": "index-updated-os-comparison",
    },
    {
        "file": "android_comparison.htm",
        "date_id": "last-updated",
        "format": "full",
        "source": ("table-class", "comparison"),
        "index_id": "index-updated-android",
    },
    {
        "file": "linux_comparison.htm",
        "date_id": "last-updated",
        "format": "full",
        "source": ("table-class", "comparison"),
        "index_id": "index-updated-linux",
    },
    {
        "file": "de_comparison.htm",
        "date_id": "last-updated",
        "format": "full",
        "source": ("table-class", "comparison"),
        "index_id": "index-updated-de-comparison",
    },
    {
        "file": "browser_comparison.htm",
        "date_id": "last-updated",
        "format": "full",
        "source": ("table-class", "comparison"),
        "index_id": "index-updated-browsers",
    },
    {
        "file": "im_comparison.htm",
        "date_id": "last-updated",
        "format": "full",
        "source": ("table-class", "comparison"),
        "index_id": "index-updated-im",
    },
    {
        "file": "cloud_comparison.htm",
        "date_id": "last-updated",
        "format": "full",
        "source": ("table-class", "comparison"),
        "index_id": "index-updated-cloud",
    },
    {
        "file": "payments.htm",
        "date_id": "last-updated",
        "format": "full",
        "source": ("table-class", "comparison"),
        "index_id": "index-updated-payments",
    },
    {
        "file": "excel.htm",
        "date_id": "last-updated",
        "format": "full",
        "source": ("table-class", "comparison"),
        "index_id": "index-updated-excel",
    },
    {
        "file": "ai_search_maps.htm",
        "date_id": "last-updated",
        "format": "full",
        "source": ("table-ids", ("ai", "search", "maps")),
        "index_id": "index-updated-ai-search-maps",
    },
    {
        "file": "os_familytree.htm",
        "date_id": "last-updated",
        "format": "month",
        "source": ("file", "os-family-tree/Eylenburg_Operating_System_Timeline_Family_Tree.svg"),
        "index_id": "index-updated-os-familytree",
    },
    {
        "file": "de_default.htm",
        "date_id": "last-updated",
        "format": "month",
        "source": ("file", "default-de-history/default_des.svg"),
        "index_id": "index-updated-de-default",
    },
    {
        "file": "browser_engines.htm",
        "date_id": "last-updated",
        "format": "month",
        "source": ("file", "browser-engine-history/timeline.svg"),
        "index_id": "index-updated-browser-engines",
    },
    {
        "file": "browser_engines.htm",
        "date_id": "last-updated-marketshare",
        "format": "month",
        "source": ("file", "pics/Browser Engine Market Share.png"),
        "index_id": "index-updated-browser-engines",
    },
]


def git(*args: str, check: bool = True) -> str:
    result = subprocess.run(
        ["git", "-C", str(REPO_ROOT), *args],
        capture_output=True,
        text=True,
    )
    if check and result.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed ({result.returncode}): {result.stderr.strip()}"
        )
    return result.stdout


def read_raw(path: Path) -> str:
    """Decode a file, keeping original newline characters."""
    return path.read_bytes().decode("utf-8")


def read_text(path: Path) -> str:
    return read_raw(path).replace("\r\n", "\n").replace("\r", "\n")


def write_raw(path: Path, text: str) -> None:
    path.write_bytes(text.encode("utf-8"))


def attr_value(tag: str, name: str) -> str | None:
    match = re.search(
        rf"""\b{re.escape(name)}\s*=\s*(?:["']([^"']*)["']|([^\s>]+))""",
        tag,
        re.IGNORECASE,
    )
    if not match:
        return None
    return match.group(1) if match.group(1) is not None else match.group(2)


def extract_table_at(html: str, start: int) -> str:
    i = start
    depth = 0
    length = len(html)
    while i < length:
        if html.startswith("<table", i) and (
            i + 6 >= length or html[i + 6] in " \t\n\r/>"
        ):
            depth += 1
            i += 6
            continue
        if html.startswith("</table>", i) or html.startswith("</TABLE>", i):
            depth -= 1
            i += 8
            if depth == 0:
                return html[start:i]
            continue
        i += 1
    raise ValueError("unclosed <table> starting at %s" % start)


def extract_table(html: str, *, class_name: str | None = None, table_id: str | None = None) -> str:
    for match in TABLE_OPEN_RE.finditer(html):
        tag = match.group(0)
        if class_name:
            classes = attr_value(tag, "class") or ""
            if class_name not in classes.split():
                continue
        if table_id:
            if attr_value(tag, "id") != table_id:
                continue
        return extract_table_at(html, match.start())
    wanted = class_name or table_id
    raise ValueError(f"no <table> found for {wanted!r}")


def content_hash(text: str) -> str:
    normalized = re.sub(r"\s+", " ", text).strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def extract_watched_html(html: str, source: tuple) -> str:
    kind = source[0]
    if kind == "table-class":
        return extract_table(html, class_name=source[1])
    if kind == "table-ids":
        parts = [extract_table(html, table_id=table_id) for table_id in source[1]]
        return "\n".join(parts)
    raise ValueError(f"unsupported source {source!r}")


def element_pattern(elem_id: str) -> re.Pattern[str]:
    return re.compile(
        rf'(<([a-zA-Z][\w:-]*)\b[^>]*\sid="{re.escape(elem_id)}"[^>]*>)(.*?)(</\2>)',
        re.DOTALL | re.IGNORECASE,
    )


def inner_by_id(html: str, elem_id: str) -> str:
    match = element_pattern(elem_id).search(html)
    if not match:
        raise ValueError(f"element id={elem_id!r} not found")
    return match.group(3)


def replace_inner_by_id(html: str, elem_id: str, new_inner: str) -> str:
    pattern = element_pattern(elem_id)
    new_html, count = pattern.subn(rf"\1{new_inner}\4", html, count=1)
    if count != 1:
        raise ValueError(f"element id={elem_id!r} not found")
    return new_html


def parse_month_name(name: str) -> int:
    try:
        return MONTH_INDEX[name.lower()]
    except KeyError as exc:
        raise ValueError(f"unknown month {name!r}") from exc


def parse_full_date(text: str) -> date:
    match = FULL_DATE_RE.search(text)
    if not match:
        raise ValueError(f"could not parse full date from {text!r}")
    return date(int(match.group(3)), parse_month_name(match.group(2)), int(match.group(1)))


def parse_month_date(text: str) -> date:
    match = MONTH_DATE_RE.search(text)
    if not match:
        raise ValueError(f"could not parse month date from {text!r}")
    return date(int(match.group(2)), parse_month_name(match.group(1)), 1)


def parse_index_date(text: str) -> date:
    match = INDEX_DATE_RE.search(text)
    if not match:
        raise ValueError(f"could not parse index date from {text!r}")
    return date(int(match.group(2)), parse_month_name(match.group(1)), 1)


def format_full(d: date) -> str:
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def format_month(d: date) -> str:
    return f"{MONTHS[d.month - 1]} {d.year}"


def parse_iso_date(text: str) -> date:
    year, month, day = text.split("-")
    return date(int(year), int(month), int(day))


def git_show_text(commit: str, relpath: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "show", f"{commit}:{relpath}"],
        capture_output=True,
    )
    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git show {commit}:{relpath} failed: {stderr}")
    return result.stdout.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")


def last_asset_date(relpath: str) -> date | None:
    output = git("log", "-1", "--format=%as", "--", relpath).strip()
    if not output:
        return None
    return parse_iso_date(output)


def file_history(relpath: str) -> list[tuple[str, date]]:
    """Newest-first (sha, author-date) pairs. Uses %as so timezone is the calendar date."""
    output = git("log", "--format=%H %as", "--", relpath).strip()
    history = []
    for line in output.splitlines():
        sha, day = line.split()
        history.append((sha, parse_iso_date(day)))
    return history


def last_table_change_date(relpath: str, source: tuple, displayed: date) -> date | None:
    current_html = read_text(REPO_ROOT / relpath)
    try:
        current_hash = content_hash(extract_watched_html(current_html, source))
    except ValueError as exc:
        print(f"Warning: {relpath}: {exc}", file=sys.stderr)
        return None

    history = file_history(relpath)
    if not history:
        return date.today()

    snapshot_sha = next((sha for sha, day in history if day <= displayed), None)
    if snapshot_sha:
        try:
            old_hash = content_hash(
                extract_watched_html(git_show_text(snapshot_sha, relpath), source)
            )
        except (ValueError, RuntimeError):
            old_hash = None
        if old_hash == current_hash:
            return displayed

    newer = [(sha, day) for sha, day in history if snapshot_sha is None or day > displayed]
    if not newer:
        head_sha, head_day = history[0]
        try:
            head_hash = content_hash(
                extract_watched_html(git_show_text(head_sha, relpath), source)
            )
        except (ValueError, RuntimeError):
            head_hash = None
        if head_hash == current_hash:
            return head_day
        print(
            f"Warning: {relpath}: watched content is uncommitted; using today's date",
            file=sys.stderr,
        )
        return date.today()

    introduced: date | None = None
    for sha, day in newer:
        try:
            commit_hash = content_hash(
                extract_watched_html(git_show_text(sha, relpath), source)
            )
        except (ValueError, RuntimeError):
            commit_hash = None
        if commit_hash != current_hash:
            break
        introduced = day
    if introduced is not None:
        return introduced

    print(
        f"Warning: {relpath}: watched content is uncommitted; using today's date",
        file=sys.stderr,
    )
    return date.today()


def content_is_newer(content: date, displayed: date, fmt: str) -> bool:
    if fmt == "month":
        return (content.year, content.month) > (displayed.year, displayed.month)
    return content > displayed


def write_summary(lines: list[str]) -> None:
    body = "\n".join(lines).rstrip() + "\n"
    summary_path = Path(os.environ.get("LAST_UPDATED_SUMMARY", "/tmp/last-updated-pr-body.md"))
    summary_path.write_text(body, encoding="utf-8")
    step_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if step_summary:
        with open(step_summary, "a", encoding="utf-8") as handle:
            handle.write(body)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="print changes without writing files")
    args = parser.parse_args()

    file_html: dict[str, str] = {}
    index_path = REPO_ROOT / "index.html"
    index_html = read_raw(index_path)

    results: list[dict] = []
    for cfg in PAGES:
        relpath = cfg["file"]
        html = file_html.get(relpath, read_raw(REPO_ROOT / relpath))
        inner = inner_by_id(html, cfg["date_id"])
        fmt = cfg["format"]
        displayed = parse_full_date(inner) if fmt == "full" else parse_month_date(inner)

        source = cfg["source"]
        if source[0] == "file":
            content_date = last_asset_date(source[1])
        else:
            content_date = last_table_change_date(relpath, source, displayed)

        label = f"{relpath}#{cfg['date_id']}"
        if content_date is None:
            print(f"{label}: could not determine content date; leaving {inner!r}")
            results.append(
                {
                    "cfg": cfg,
                    "displayed": displayed,
                    "resulting": displayed,
                    "updated": False,
                    "old": inner,
                    "new": None,
                }
            )
            continue

        if not content_is_newer(content_date, displayed, fmt):
            print(f"{label}: unchanged ({inner.strip()})")
            results.append(
                {
                    "cfg": cfg,
                    "displayed": displayed,
                    "resulting": displayed,
                    "updated": False,
                    "old": inner,
                    "new": None,
                }
            )
            continue

        new_inner = (
            f"Last updated: {format_full(content_date)}"
            if fmt == "full"
            else f"Last updated: {format_month(content_date)}"
        )
        print(f"{label}: {inner.strip()} -> {new_inner}")
        if not args.dry_run:
            html = replace_inner_by_id(html, cfg["date_id"], new_inner)
            file_html[relpath] = html
        results.append(
            {
                "cfg": cfg,
                "displayed": displayed,
                "resulting": content_date,
                "updated": True,
                "old": inner,
                "new": new_inner,
            }
        )

    index_updates: list[tuple[str, str, str]] = []
    grouped: dict[str, list[dict]] = defaultdict(list)
    for result in results:
        index_id = result["cfg"]["index_id"]
        if index_id:
            grouped[index_id].append(result)

    for index_id, group in grouped.items():
        if not any(item["updated"] for item in group):
            continue
        latest = max(item["resulting"] for item in group)
        new_inner = f"(last update: {format_month(latest)})"
        old_inner = inner_by_id(index_html, index_id)
        if old_inner == new_inner:
            print(f"index.html#{index_id}: unchanged ({old_inner})")
            continue
        print(f"index.html#{index_id}: {old_inner} -> {new_inner}")
        index_updates.append((index_id, old_inner, new_inner))
        if not args.dry_run:
            index_html = replace_inner_by_id(index_html, index_id, new_inner)

    if not args.dry_run:
        for relpath, html in file_html.items():
            write_raw(REPO_ROOT / relpath, html)
        if index_updates:
            write_raw(index_path, index_html)

    page_changes = [item for item in results if item["updated"]]
    summary = [
        "Automated update of last-updated dates where table, SVG, or PNG content was newer than the displayed date.",
        "",
    ]
    if page_changes or index_updates:
        summary.append("Pages:")
        for item in page_changes:
            summary.append(f"- `{item['cfg']['file']}#{item['cfg']['date_id']}`: {item['old'].strip()} → {item['new']}")
        if index_updates:
            summary.append("")
            summary.append("Index:")
            for index_id, old_inner, new_inner in index_updates:
                summary.append(f"- `index.html#{index_id}`: {old_inner} → {new_inner}")
    else:
        summary.append("No dates needed updating.")
    write_summary(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
