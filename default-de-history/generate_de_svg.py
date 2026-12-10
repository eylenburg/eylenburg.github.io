#!/usr/bin/env python3
"""Generate the Default Desktop Environments timeline SVG from de_data.csv."""

import base64
import csv
import re
import sys
from pathlib import Path

COLOR_HEX = {
    "blue": "#5b9bd5",
    "yellow": "#ffc000",
    "red": "#c00000",
    "green": "#70ad47",
    # Match the reference chart: "none" bars and their fork lines are #808080.
    "lightgrey": "#808080",
    "lightgray": "#808080",
    "darkgrey": "#404040",
    "darkgray": "#404040",
}
DARK_TEXT = {"yellow"}

START = 1990.0
PX = 52.0
THIN = 33.0
ROW_GAP = 15.0
THICK = THIN * 2 + ROW_GAP  # two thin rows plus the gap between them
STUB = 10.0
BLEND_W = PX * 0.125  # half a quarter, horizontal DE-change blend

MARGIN_L = 40.0
LOGO_COL_W = 128.0
MARGIN_R = 16.0 + LOGO_COL_W
FONT = "Liberation Sans, Arial, Helvetica, sans-serif"

ROOT = Path(__file__).resolve().parent
LOGO_DIR = ROOT / "distro-logos"
LEGEND_PATH = ROOT / "DE_legend.png"
METHOD_PATH = ROOT / "Methodology.svg"
if not METHOD_PATH.exists():
    METHOD_PATH = ROOT / "Methodology.png"

_URI_CACHE = {}
_SIZE_CACHE = {}


def esc(s):
    amp, lt, gt = chr(38), chr(60), chr(62)
    return (s or "").replace(amp, amp + "amp;").replace(lt, amp + "lt;").replace(gt, amp + "gt;")


def data_uri(path):
    key = str(path)
    if key in _URI_CACHE:
        return _URI_CACHE[key]
    raw = path.read_bytes()
    mime = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".svg": "image/svg+xml",
        ".webp": "image/webp",
    }.get(path.suffix.lower(), "application/octet-stream")
    uri = f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
    _URI_CACHE[key] = uri
    return uri


def image_size(path):
    key = str(path)
    if key in _SIZE_CACHE:
        return _SIZE_CACHE[key]
    suf = path.suffix.lower()
    if suf == ".svg":
        text = path.read_text(encoding="utf-8", errors="ignore")
        w = re.search(r'\bwidth="([0-9.]+)', text)
        h = re.search(r'\bheight="([0-9.]+)', text)
        vb = re.search(r'\bviewBox="([^"]+)"', text)
        if w and h:
            size = (float(w.group(1)), float(h.group(1)))
        elif vb:
            parts = vb.group(1).replace(",", " ").split()
            size = (float(parts[2]), float(parts[3]))
        else:
            size = (90.0, 90.0)
    else:
        size = None
        if suf == ".png":
            raw = path.read_bytes()
            if raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) >= 24:
                size = (
                    float(int.from_bytes(raw[16:20], "big")),
                    float(int.from_bytes(raw[20:24], "big")),
                )
        if size is None:
            try:
                from PIL import Image

                with Image.open(path) as im:
                    size = (float(im.size[0]), float(im.size[1]))
            except Exception:
                size = (90.0, 90.0)
    _SIZE_CACHE[key] = size
    return size


def svg_image(href, x, y, w, h):
    return (
        f'<image href="{href}" xlink:href="{href}" x="{x:.1f}" y="{y:.1f}" '
        f'width="{w:.1f}" height="{h:.1f}" preserveAspectRatio="xMidYMid meet"/>'
    )


def svg_inline(path, x, y):
    """Place a standalone SVG's contents at (x, y)."""
    text = path.read_text(encoding="utf-8")
    inner = re.search(r"<svg[^>]*>(.*)</svg>", text, flags=re.S)
    body = inner.group(1) if inner else text
    body = re.sub(r'<rect width="100%"[^>]*/>', "", body, count=1)
    return f'<g transform="translate({x:.1f},{y:.1f})">{body}</g>'


def parse_q(s):
    s = s.strip()
    return int(s[:4]) + (int(s[5]) - 1) * 0.25


def parse_end(s):
    # End quarter is inclusive: 1999Q1 covers the whole quarter.
    return parse_q(s) + 0.25


def is_yes(v):
    return str(v or "").strip().lower() in ("yes", "y", "true", "1")


def split_colors(raw):
    names = [p.strip().lower() for p in (raw or "").split("+") if p.strip()]
    hexes = []
    for n in names:
        if n not in COLOR_HEX:
            print(f"warning: unknown colour {n!r}", file=sys.stderr)
            hexes.append("#bbbbbb")
        else:
            hexes.append(COLOR_HEX[n])
    return names, hexes


def text_fill(color_name):
    return "#111111" if color_name in DARK_TEXT else "#ffffff"


def line_hex(color_name):
    return COLOR_HEX.get(color_name, "#888888")


def load_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    distros, desktops = [], []
    for row in rows:
        kind = (row.get("type") or "").strip().lower()
        if kind == "distro":
            distros.append(build_distro(row))
        elif kind == "desktop":
            desktops.append(row)
    return distros, desktops


def build_distro(row):
    t0 = parse_q(row["start"]) if (row.get("start") or "").strip() else START
    t1 = parse_end(row["end"]) if (row.get("end") or "").strip() else None
    renames = []
    for i in range(1, 4):
        name = (row.get(f"rename{i}") or "").strip()
        when = (row.get(f"rename{i}_date") or "").strip()
        if name and when:
            renames.append((parse_q(when), name))
    periods = []
    label = (row.get("de1_label") or "").strip()
    raw = (row.get("de1_color") or "").strip()
    if label or raw:
        names, hexes = split_colors(raw)
        periods.append({"t": t0, "label": label, "names": names, "hexes": hexes})
    for i in range(2, 7):
        label = (row.get(f"de{i}_label") or "").strip()
        when = (row.get(f"de{i}_start") or "").strip()
        raw = (row.get(f"de{i}_color") or "").strip()
        if not when:
            continue
        try:
            t = parse_q(when)
        except ValueError:
            print(f"warning: bad date {when!r} on {row.get('name')}", file=sys.stderr)
            continue
        names, hexes = split_colors(raw)
        periods.append({"t": t, "label": label, "names": names, "hexes": hexes})
    periods.sort(key=lambda p: p["t"])
    return {
        "name": row["name"].strip(),
        "section": (row.get("section") or "").strip().lower(),
        "t0": t0,
        "t1": t1,
        "parent": (row.get("parent") or "").strip(),
        "host1": (row.get("same_row_as1") or "").strip(),
        "host2": (row.get("same_row_as2") or "").strip(),
        "merge": (row.get("merged_into") or "").strip(),
        "fade": is_yes(row.get("fade_in")),
        "main": is_yes(row.get("is_main")),
        "logo": (row.get("logo") or "").strip(),
        "renames": renames,
        "periods": periods,
        "footnote": (row.get("footnote") or "").strip(),
        "fn": None,
        "y": None,
        "h": None,
    }


def layout(distros, end):
    for d in distros:
        if d["t1"] is None:
            d["t1"] = end
        # Close each DE period. A later start cuts the previous one.
        ps = [p for p in d["periods"] if p["t"] < d["t1"] - 1e-9]
        for i, p in enumerate(ps):
            p["t0"] = max(p["t"], d["t0"])
            p["t1"] = ps[i + 1]["t"] if i + 1 < len(ps) else d["t1"]
        d["periods"] = [p for p in ps if p["t1"] > p["t0"] + 1e-9]
        names = [(d["t0"], d["name"])] + list(d["renames"])
        names.sort()
        spans = []
        for i, (t, name) in enumerate(names):
            t_end = names[i + 1][0] if i + 1 < len(names) else d["t1"]
            if t_end > t:
                spans.append({"t0": t, "t1": t_end, "name": name, "latest": i == len(names) - 1})
        d["names"] = spans

    by = {d["name"]: d for d in distros}
    y = 0.0
    for section in ("linux", "unix"):
        owners = [d for d in distros if d["section"] == section and not d["host1"]]
        sec_top = y
        for d in owners:
            d["h"] = THICK if d["main"] else THIN
            d["y"] = y
            y += d["h"] + ROW_GAP
        if owners:
            y -= ROW_GAP
        for d in distros:
            if d["section"] != section or not d["host1"]:
                continue
            h1 = by.get(d["host1"])
            h2 = by.get(d["host2"]) if d["host2"] else None
            if h1 is None or h1["y"] is None:
                print(f"warning: same_row target missing for {d['name']}", file=sys.stderr)
                d["h"] = THICK if d["main"] else THIN
                d["y"] = y
                y += d["h"] + ROW_GAP
                continue
            own_h = THICK if d["main"] else THIN
            if h2 is not None and h2["y"] is not None:
                top = min(h1["y"], h2["y"])
                bot = max(h1["y"] + h1["h"], h2["y"] + h2["h"])
                span = bot - top
                if d["main"]:
                    d["y"], d["h"] = top, span
                else:
                    d["h"] = own_h
                    d["y"] = top + (span - own_h) / 2
            else:
                d["h"] = own_h
                d["y"] = h1["y"] + (h1["h"] - own_h) / 2
        sec_bot = y
        for d in distros:
            if d["section"] == section:
                d["sec_top"] = sec_top
                d["sec_bot"] = sec_bot
        y += 46.0  # gap for the UNIX header between sections
    return by


def period_at(d, t):
    t = min(max(t, d["t0"] + 1e-6), d["t1"] - 1e-6)
    for p in d["periods"]:
        if p["t0"] <= t < p["t1"]:
            return p
    return d["periods"][-1] if d["periods"] else None


def edge_name(period, edge):
    if not period or not period["names"]:
        return "lightgrey"
    return period["names"][0] if edge == "top" else period["names"][-1]


class Draw:
    def __init__(self, width, height):
        self.w = width
        self.h = height
        self.defs = []
        self.body = []
        self.n = 0
        self.fork_xs = []
        self.merge_xs = []

    def x_of(self, t):
        return MARGIN_L + (t - START) * PX

    def grad(self, hexes):
        gid = f"g{self.n}"
        self.n += 1
        n = len(hexes)
        stops = []
        if n == 1:
            stops = [(0, hexes[0]), (1, hexes[0])]
        else:
            # Soft blend across the whole bar: each colour is a stop and
            # SVG interpolates between them (matches the reference chart).
            stops = [(i / (n - 1), col) for i, col in enumerate(hexes)]
        inner = "".join(
            f'<stop offset="{o:.4f}" stop-color="{c}"/>' for o, c in stops
        )
        self.defs.append(
            f'<linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1">{inner}</linearGradient>'
        )
        return f"url(#{gid})"

    def add(self, s):
        self.body.append(s)


def bars_blocking(distros, x, y0, y1, skip):
    hit = []
    top, bot = (y0, y1) if y0 < y1 else (y1, y0)
    for d in distros:
        if d is skip or d["y"] is None:
            continue
        if d["y"] + d["h"] <= top + 0.5 or d["y"] >= bot - 0.5:
            continue
        if d["x0"] - 0.5 < x < d["x1"] + 0.5:
            hit.append(d)
    return hit


def build(distros, desktops, by, end):
    chart_w = (end - START) * PX
    width = MARGIN_L + chart_w + MARGIN_R

    # Vertical rhythm. Legend sits between the subtitle and the year axis.
    title_y = 30
    sub_y = 52
    legend_w, legend_h = 1319.0, 150.0
    if LEGEND_PATH.exists():
        legend_w, legend_h = image_size(LEGEND_PATH)
    legend_x = max(8.0, MARGIN_L + (chart_w - legend_w) / 2)
    legend_y = sub_y + 14
    year_y = legend_y + legend_h + 20
    mini_top = year_y + 18
    mini_h = 20
    max_row = 1
    for r in desktops:
        try:
            max_row = max(max_row, int(r.get("row") or 1))
        except ValueError:
            pass
    linux = [d for d in distros if d["section"] == "linux" and d["y"] is not None]
    unix = [d for d in distros if d["section"] == "unix" and d["y"] is not None]
    linux_shift = mini_top + max_row * mini_h + 28
    # layout() used y starting at 0 within each section, with a 46px trailer.
    # Rebase so linux starts at linux_shift.
    if linux:
        base = min(d["sec_top"] for d in linux)
        for d in distros:
            if d["y"] is not None:
                d["y"] = d["y"] - base + linux_shift
            if "sec_top" in d:
                d["sec_top"] -= base
                d["sec_bot"] -= base
                d["sec_top"] += linux_shift
                d["sec_bot"] += linux_shift
    linux_top = min(d["y"] for d in linux) - 26 if linux else linux_shift
    linux_header_y = linux_top + 16
    unix_header_y = (max(d["y"] + d["h"] for d in linux) + 28) if linux else linux_shift
    if unix:
        # Pull unix bars up so they sit just under the UNIX header.
        cur = min(d["y"] for d in unix)
        delta = (unix_header_y + 18) - cur
        for d in unix:
            d["y"] += delta
    chart_bot = max(d["y"] + d["h"] for d in distros) + 18
    year2_y = chart_bot + 14
    fn_top = year2_y + 22

    for d in distros:
        d["x0"] = MARGIN_L + (d["t0"] - START) * PX
        d["x1"] = MARGIN_L + (d["t1"] - START) * PX

    # Footnotes in CSV order. Number sits on the newest name.
    n = 0
    footnotes = []
    for d in distros:
        if not d["footnote"]:
            continue
        n += 1
        d["fn"] = n
        latest = d["names"][-1]["name"] if d["names"] else d["name"]
        footnotes.append((n, latest, d["footnote"]))

    method_w, method_h = 946.0, 498.0
    if METHOD_PATH.exists():
        method_w, method_h = image_size(METHOD_PATH)
    method_x = width - method_w - 18
    method_y = fn_top - 6
    fn_size = 10.0
    fn_lh = 13.0
    # Keep each footnote on one line, leaving a gap before the flowchart.
    wrap_chars = max(70, int((method_x - MARGIN_L - 28) / (fn_size * 0.50)))
    fn_lines = []
    for num, name, text in footnotes:
        fn_lines.extend(wrap_fn(num, name, text, wrap_chars))
    height = fn_top + max(fn_lh * len(fn_lines), method_h) + 28

    dr = Draw(width, height)

    def X(t):
        return MARGIN_L + (t - START) * PX

    # Year grid: dotted verticals, masked out behind the section headers.
    grid_top = year_y + 4
    header_bands = []
    if linux:
        header_bands.append((linux_header_y - 14, linux_header_y + 8))
    if unix:
        header_bands.append((unix_header_y - 14, unix_header_y + 8))

    def segments(y0, y1):
        segs = [(y0, y1)]
        for a, b in header_bands:
            nxt = []
            for s, e in segs:
                if b <= s or a >= e:
                    nxt.append((s, e))
                else:
                    if s < a:
                        nxt.append((s, a))
                    if b < e:
                        nxt.append((b, e))
            segs = nxt
        return [(s, e) for s, e in segs if e - s > 2]

    year = int(START)
    last_year = int(round(end))
    while year <= last_year:
        x = X(float(year))
        for s, e in segments(grid_top, chart_bot):
            dr.add(
                f'<line x1="{x:.1f}" y1="{s:.1f}" x2="{x:.1f}" y2="{e:.1f}" '
                f'stroke="#222" stroke-width="1" stroke-dasharray="2 2"/>'
            )
        dr.add(
            f'<text x="{x:.1f}" y="{year_y:.1f}" text-anchor="middle" '
            f'font-family="{FONT}" font-size="12" fill="#222">{year}</text>'
        )
        dr.add(
            f'<text x="{x:.1f}" y="{year2_y:.1f}" text-anchor="middle" '
            f'font-family="{FONT}" font-size="12" fill="#222">{year}</text>'
        )
        year += 1

    # Mini-timeline of desktop releases.
    for row in desktops:
        when = (row.get("start") or "").strip()
        if not when:
            continue
        t = parse_q(when)
        if t < START or t > end:
            continue
        try:
            slot = int(row.get("row") or 1)
        except ValueError:
            slot = 1
        names, _ = split_colors(row.get("de1_color") or "")
        cname = names[0] if names else "lightgrey"
        col = COLOR_HEX.get(cname, "#888")
        x = X(t)
        y = mini_top + (slot - 1) * mini_h
        dr.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.4" fill="{col}"/>')
        dr.add(
            f'<text x="{x + 6:.1f}" y="{y + 4.2:.1f}" font-family="{FONT}" '
            f'font-size="12" fill="{col}">{esc(row["name"].strip())}</text>'
        )

    if linux:
        dr.add(
            f'<text x="{width / 2:.1f}" y="{linux_header_y:.1f}" text-anchor="middle" '
            f'font-family="{FONT}" font-size="14" font-weight="700" fill="#222">LINUX</text>'
        )
    if unix:
        dr.add(
            f'<text x="{width / 2:.1f}" y="{unix_header_y:.1f}" text-anchor="middle" '
            f'font-family="{FONT}" font-size="14" font-weight="700" fill="#222">UNIX</text>'
        )

    # Bars. Neighbouring DE periods get a short horizontal colour blend.
    fade_id = None
    for d in distros:
        periods = d["periods"]
        fills = []
        for p in periods:
            fills.append(dr.grad(p["hexes"] or ["#cccccc"]))
        blends = []
        for i in range(len(periods) - 1):
            a, b = periods[i], periods[i + 1]
            if (a["hexes"] or []) == (b["hexes"] or []):
                blends.append(0.0)
                continue
            avail = min((a["t1"] - a["t0"]) * PX, (b["t1"] - b["t0"]) * PX)
            bw = min(BLEND_W, avail * 0.45)
            blends.append(bw if bw >= 2 else 0.0)
        for i, p in enumerate(periods):
            x0, x1 = X(p["t0"]), X(p["t1"])
            w = x1 - x0
            if w < 0.6:
                continue
            dr.add(
                f'<rect x="{x0:.2f}" y="{d["y"]:.2f}" width="{w:.2f}" '
                f'height="{d["h"]:.2f}" fill="{fills[i]}"/>'
            )
        # Cross-fade neighbouring fills so the join cannot show a white gap.
        for i, bw in enumerate(blends):
            if bw < 2:
                continue
            mid = X(periods[i + 1]["t0"])
            xa = mid - bw / 2
            dr.add(
                f'<rect x="{xa:.2f}" y="{d["y"]:.2f}" width="{bw:.2f}" '
                f'height="{d["h"]:.2f}" fill="{fills[i]}"/>'
            )
            n = max(8, int(round(bw)))
            sw = bw / n
            for s in range(n):
                op = (s + 1) / n
                dr.add(
                    f'<rect x="{xa + s * sw:.2f}" y="{d["y"]:.2f}" width="{sw + 0.2:.2f}" '
                    f'height="{d["h"]:.2f}" fill="{fills[i + 1]}" fill-opacity="{op:.3f}"/>'
                )
        if d["fade"] and d["t0"] <= START + 0.02:
            if fade_id is None:
                fade_id = "fade"
                dr.defs.append(
                    '<linearGradient id="fade" x1="0" y1="0" x2="1" y2="0">'
                    '<stop offset="0" stop-color="#ffffff" stop-opacity="0.95"/>'
                    '<stop offset="0.55" stop-color="#ffffff" stop-opacity="0.35"/>'
                    '<stop offset="1" stop-color="#ffffff" stop-opacity="0"/>'
                    '</linearGradient>'
                )
            dr.add(
                f'<rect x="{d["x0"]:.2f}" y="{d["y"]:.2f}" width="{PX * 0.85:.1f}" '
                f'height="{d["h"]:.2f}" fill="url(#fade)"/>'
            )

    # Forks, then merges (merges dodge fork x positions).
    draw_forks(dr, distros, by, X)
    draw_merges(dr, distros, by, X)

    # Labels sit above bars and lines.
    for d in distros:
        thick = d["h"] > 50
        name_size = 12.5 if thick else 11.2
        de_size = 10.2 if thick else 9.4
        name_y = d["y"] + (16 if thick else 13.2)
        de_y = d["y"] + d["h"] - (6 if thick else 4.8)
        fade_inset = PX * 0.62 if d["fade"] and d["t0"] <= START + 0.02 else 0
        for span in d["names"]:
            p = period_at(d, span["t0"])
            fill = text_fill(edge_name(p, "top"))
            inset = fade_inset if span["t0"] <= d["t0"] + 0.02 else 0
            x = X(span["t0"]) + 5 + inset
            avail = max(8, X(span["t1"]) - x - 3)
            size = fit_size(span["name"], avail, name_size, 0.58)
            label = esc(span["name"])
            sup = ""
            if span["latest"] and d["fn"]:
                sup = (
                    f'<tspan dy="-5" font-size="{max(6.5, size - 3.5):.1f}" '
                    f'font-weight="700">({d["fn"]})</tspan>'
                )
            dr.add(
                f'<text x="{x:.1f}" y="{name_y:.1f}" font-family="{FONT}" '
                f'font-size="{size:.1f}" font-weight="700" fill="{fill}">{label}{sup}</text>'
            )
        for p in d["periods"]:
            if not p["label"]:
                continue
            fill = text_fill(edge_name(p, "bottom"))
            inset = fade_inset if p["t0"] <= d["t0"] + 0.02 else 0
            x = X(p["t0"]) + 5 + inset
            avail = max(8, X(p["t1"]) - x - 3)
            size = fit_size(p["label"], avail, de_size, 0.50)
            dr.add(
                f'<text x="{x:.1f}" y="{de_y:.1f}" font-family="{FONT}" '
                f'font-size="{size:.1f}" fill="{fill}">{esc(p["label"])}</text>'
            )

    dr.add(
        f'<text x="{width / 2:.1f}" y="{title_y}" text-anchor="middle" '
        f'font-family="{FONT}" font-size="22" font-weight="700" fill="#111">'
        f'Default Desktop Environments for Linux and Unix</text>'
    )
    dr.add(
        f'<text x="{width / 2:.1f}" y="{sub_y}" text-anchor="middle" '
        f'font-family="{FONT}" font-size="11" fill="#666">'
        f'by Alphonse Eylenburg, eylenburg.github.io</text>'
    )
    if LEGEND_PATH.exists():
        dr.add(svg_image(data_uri(LEGEND_PATH), legend_x, legend_y, legend_w, legend_h))

    # Distro logos in a right-hand column, centred on a shared vertical axis.
    logo_left = MARGIN_L + chart_w + 10
    logo_col = LOGO_COL_W - 6
    for d in distros:
        if not d["logo"] or d["y"] is None:
            continue
        path = LOGO_DIR / d["logo"]
        if not path.exists():
            print(f"warning: logo missing {path}", file=sys.stderr)
            continue
        nw, nh = image_size(path)
        if nw <= 0 or nh <= 0:
            continue
        max_h = max(28.0, d["h"] * 1.1)
        max_w = logo_col
        scale = min(max_w / nw, max_h / nh)
        lw, lh = nw * scale, nh * scale
        lx = logo_left + (logo_col - lw) / 2
        ly = d["y"] + (d["h"] - lh) / 2
        dr.add(svg_image(data_uri(path), lx, ly, lw, lh))

    y = fn_top
    for line in fn_lines:
        dr.add(
            f'<text x="{MARGIN_L:.1f}" y="{y:.1f}" font-family="{FONT}" '
            f'font-size="{fn_size:.0f}" fill="#333">{esc(line)}</text>'
        )
        y += fn_lh

    if METHOD_PATH.exists():
        if METHOD_PATH.suffix.lower() == ".svg":
            dr.add(svg_inline(METHOD_PATH, method_x, method_y))
        else:
            dr.add(svg_image(data_uri(METHOD_PATH), method_x, method_y, method_w, method_h))

    defs = "".join(dr.defs)
    body = "\n".join(dr.body)
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{width:.0f}" height="{height:.0f}" '
        f'viewBox="0 0 {width:.0f} {height:.0f}">\n'
        f'<rect width="100%" height="100%" fill="#ffffff"/>\n'
        f'<defs>{defs}</defs>\n{body}\n</svg>\n'
    )


def fit_size(text, avail, size, factor):
    if not text or avail <= 4:
        return size
    est = len(text) * size * factor
    if est <= avail:
        return size
    return max(7.2, avail / (len(text) * factor))


def wrap_fn(num, name, text, width):
    prefix = f"({num}) {name}: "
    words = text.split()
    lines, cur = [], prefix
    for w in words:
        trial = cur + ((" " if cur[-1:] not in ("", " ") and not cur.endswith(": ") else "") if cur else "") + w
        # Simpler: always join with space after the prefix is seeded.
        if cur == prefix:
            trial = prefix + w
        else:
            trial = cur + " " + w
        if len(trial) > width and cur != prefix:
            lines.append(cur)
            cur = " " * len(prefix) + w
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def y_overlap(a, b):
    return min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"]) > 4


def draw_forks(dr, distros, by, X):
    for d in distros:
        parent = by.get(d["parent"])
        if parent is None or parent["y"] is None or d["y"] is None:
            if d["parent"]:
                print(f"warning: parent {d['parent']!r} missing for {d['name']}", file=sys.stderr)
            continue
        p_at = period_at(parent, min(d["t0"], parent["t1"] - 1e-4))
        child_mid = d["y"] + d["h"] / 2
        parent_mid = parent["y"] + parent["h"] / 2
        going_up = child_mid < parent_mid
        edge = "top" if going_up else "bottom"
        # Same colour as the parent edge so the stub reads as leaving the bar,
        # not as a darker line drawn through the middle of it.
        col = line_hex(edge_name(p_at, edge))
        # Same band (shared row, or a thick ancestor spanning this row): horizontal only.
        if y_overlap(parent, d) and d["x0"] >= parent["x1"] - 1:
            if d["x0"] - parent["x1"] > 1.5:
                y = d["y"] + d["h"] / 2
                dr.add(
                    f'<line x1="{parent["x1"]:.1f}" y1="{y:.1f}" x2="{d["x0"]:.1f}" y2="{y:.1f}" '
                    f'stroke="{col}" stroke-width="1.5"/>'
                )
            continue
        y_child = child_mid
        y_parent = parent["y"] + (1.0 if going_up else parent["h"] - 1.0)
        # Drop just left of the child, but stay on the parent bar so the
        # vertical actually leaves the parent (as in the reference chart).
        if parent["x0"] <= d["x0"] <= parent["x1"]:
            x_vert = max(parent["x0"] + 3, d["x0"] - STUB)
        else:
            x_vert = parent["x1"]
        for _ in range(8):
            blockers = bars_blocking(distros, x_vert, y_parent, y_child, parent)
            blockers = [b for b in blockers if b is not d]
            if not blockers:
                break
            x_vert = min(b["x0"] for b in blockers) - 6
        x_vert = max(x_vert, parent["x0"] + 3)
        dr.fork_xs.append(x_vert)
        dr.add(
            f'<polyline fill="none" stroke="{col}" stroke-width="1.5" stroke-linejoin="miter" '
            f'points="{x_vert:.1f},{y_parent:.1f} {x_vert:.1f},{y_child:.1f} {d["x0"]:.1f},{y_child:.1f}"/>'
        )


def draw_merges(dr, distros, by, X):
    jobs = []
    for d in distros:
        target = by.get(d["merge"])
        if target is None or target["y"] is None or d["y"] is None:
            if d["merge"]:
                print(f"warning: merged_into {d['merge']!r} missing for {d['name']}", file=sys.stderr)
            continue
        p_at = period_at(d, d["t1"] - 1e-4)
        col = line_hex(edge_name(p_at, "bottom"))
        y0 = d["y"] + d["h"] / 2
        if target["y"] > d["y"]:
            y1 = target["y"]
        else:
            y1 = target["y"] + target["h"]
        jobs.append({"d": d, "target": target, "col": col, "y0": y0, "y1": y1, "x1": d["x1"]})

    # Merges that hit the same target in the same quarter share one vertical.
    groups, used = [], set()
    for i, job in enumerate(jobs):
        if i in used:
            continue
        group = [job]
        used.add(i)
        for j, other in enumerate(jobs):
            if j in used:
                continue
            if other["target"] is job["target"] and abs(other["x1"] - job["x1"]) < 2:
                group.append(other)
                used.add(j)
        groups.append(group)

    for group in groups:
        x = max(j["x1"] for j in group) + 11
        y_lo = min(min(j["y0"], j["y1"]) for j in group)
        y_hi = max(max(j["y0"], j["y1"]) for j in group)
        skip = {id(j["d"]) for j in group}
        skip.add(id(group[0]["target"]))
        for _ in range(14):
            close = any(abs(x - fx) < 9 for fx in dr.fork_xs)
            close = close or any(abs(x - mx) < 9 for mx in dr.merge_xs)
            blockers = bars_blocking(distros, x, y_lo, y_hi, group[0]["d"])
            blockers = [b for b in blockers if id(b) not in skip]
            if not close and not blockers:
                break
            x += 8
        dr.merge_xs.append(x)
        for j in group:
            dr.add(
                f'<polyline fill="none" stroke="{j["col"]}" stroke-width="1.5" stroke-linejoin="miter" '
                f'points="{j["x1"]:.1f},{j["y0"]:.1f} {x:.1f},{j["y0"]:.1f} {x:.1f},{j["y1"]:.1f}"/>'
            )


def main():
    src = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name("de_data.csv"))
    out = Path(sys.argv[2] if len(sys.argv) > 2 else Path(__file__).with_name("default_des.svg"))
    distros, desktops = load_rows(src)
    explicit = [d["t1"] for d in distros if d["t1"]]
    end = max(explicit) if explicit else START + 37
    by = layout(distros, end)
    svg = build(distros, desktops, by, end)
    out.write_text(svg, encoding="utf-8")
    print(f"wrote {out}  ({end - START:.2f} years, {len(distros)} distros, end={end})")


if __name__ == "__main__":
    main()
