#!/usr/bin/env python3
"""
Regenerate the OS family tree SVG from the CSV and conf files using gnuclad,
then add the viewBox attribute required for website embedding.

Exits non-zero if gnuclad fails or if the SVG cannot be processed.
"""

import re
import subprocess
import sys
from pathlib import Path

# Paths relative to repository root (script lives in scripts/)
REPO_ROOT = Path(__file__).resolve().parent.parent
OS_DIR = REPO_ROOT / "os-family-tree"
CSV_PATH = OS_DIR / "Eylenburg_Operating_System_Timeline_Family_Tree.csv"
CONF_PATH = OS_DIR / "Eylenburg_Operating_System_Timeline_Family_Tree.conf"
SVG_PATH = OS_DIR / "Eylenburg_Operating_System_Timeline_Family_Tree.svg"


def run_gnuclad() -> None:
    """Run gnuclad to generate the SVG. Raises on failure."""
    cmd = [
        "gnuclad",
        str(CSV_PATH),
        str(SVG_PATH),
        str(CONF_PATH),
    ]
    print(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print("gnuclad failed:", file=sys.stderr)
        print(result.stderr or result.stdout, file=sys.stderr)
        sys.exit(result.returncode)
    if result.stdout:
        print(result.stdout)
    if result.stderr:
        # gnuclad sometimes writes warnings to stderr even on success
        print(result.stderr, file=sys.stderr)


def add_viewbox(svg_path: Path) -> None:
    """Parse the generated SVG and insert a viewBox attribute matching width/height."""
    content = svg_path.read_text(encoding="utf-8")

    # Match the opening <svg ...> tag (may be multi-line)
    match = re.search(r"<svg\b[^>]*>", content, re.DOTALL)
    if not match:
        print("Error: no <svg> tag found in generated SVG", file=sys.stderr)
        sys.exit(1)

    svg_tag = match.group(0)

    width_m = re.search(r"width=['\"](\d+)['\"]", svg_tag)
    height_m = re.search(r"height=['\"](\d+)['\"]", svg_tag)
    if not width_m or not height_m:
        print("Error: could not extract width and height from <svg> tag", file=sys.stderr)
        sys.exit(1)

    width = width_m.group(1)
    height = height_m.group(1)
    viewbox_attr = f"viewBox='0 0 {width} {height}'"

    if re.search(r"\bviewBox\s*=", svg_tag, re.IGNORECASE):
        print("viewBox already present; leaving it unchanged")
        return

    # Insert the attribute on its own line just before the closing >
    # Prefer after the height attribute for readability
    new_tag = re.sub(
        r"(height=['\"][^'\"]+['\"])",
        rf"\1\n  {viewbox_attr}",
        svg_tag,
        count=1,
    )
    if new_tag == svg_tag:
        # Fallback: insert before the final >
        new_tag = svg_tag[:-1] + f"\n  {viewbox_attr}\n>"

    content = content[: match.start()] + new_tag + content[match.end() :]
    svg_path.write_text(content, encoding="utf-8")
    print(f"Added {viewbox_attr}")


def main() -> None:
    if not CSV_PATH.is_file():
        print(f"Error: CSV not found: {CSV_PATH}", file=sys.stderr)
        sys.exit(1)
    if not CONF_PATH.is_file():
        print(f"Error: conf not found: {CONF_PATH}", file=sys.stderr)
        sys.exit(1)

    run_gnuclad()

    if not SVG_PATH.is_file():
        print(f"Error: gnuclad did not produce {SVG_PATH}", file=sys.stderr)
        sys.exit(1)

    add_viewbox(SVG_PATH)
    print("SVG successfully regenerated and viewBox added.")


if __name__ == "__main__":
    main()
