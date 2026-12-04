#!/usr/bin/env python3
"""
Render a browser-engine timeline SVG from engines.csv.

Annotations sit a fixed distance off their own bar. Extra row spacing is
added only where two notes would otherwise collide, so empty stretches stay
compact and every label keeps the same gap to its bar.
"""

import csv
import math
import sys
import re
import base64
from pathlib import Path

YEAR_PX = 26
BAR_H = 10
HOLLOW_THICK = 2
LEFT = 300          # bar origin; moved right once icons are measured
BASE_LEFT = 300
ICON_H = 30          # every icon is scaled to this height
ICON_GAP = 8         # name | icon | bar
RIGHT_MIN = 48

# Annotation geometry (10px sans, DejaVu metrics). y grows downward.
GAP = 3          # bar edge -> arrow tip
ARROW = 9        # arrow tip -> tail
INK = 1          # arrow tail -> nearest glyph ink
ASCENT = 10
DESCENT = 3
LINE_H = 14
PAD = 4          # arrow x -> text
MAX_LINE = 660   # wrap only past this, when the line actually fits
NAME_LIMIT = LEFT - 8
X_PAD = 10       # min horizontal gap between notes on the same side

MIN_BAR_GAP = 38   # bar-edge to bar-edge when nothing is in the gutter
CLEARANCE = 10     # note far-edge to the opposite bar
MID_GAP = 12       # between two notes that face each other

# DejaVu Sans 10px advance widths, chars 32..126, in hundredths of a pixel.
# Wide-sans metrics so a line that fits here also fits Arial/Helvetica.
_CW = [317,402,459,838,636,950,780,275,391,391,500,838,317,361,317,338,636,636,636,636,636,636,636,636,636,636,338,338,838,838,838,531,1000,684,686,698,770,631,575,775,752,295,295,656,558,862,748,788,603,788,695,634,611,731,684,989,684,611,684,391,338,391,838,500,500,612,634,550,634,616,352,634,634,278,278,580,278,973,634,612,634,634,411,520,392,634,592,817,592,592,525,636,338,636,838]

TYPE_STYLES = {
    "normal":     {"dash": None,  "hollow": False},
    "maintained": {"dash": None,  "hollow": True},
    "text":       {"dash": "5 3", "hollow": False},
    "embedded":   {"dash": "1 2", "hollow": False},
}


def esc(s):
    amp = "&" + "amp;"
    lt = "&" + "lt;"
    gt = "&" + "gt;"
    quot = "&" + "quot;"
    return str(s).replace("&", amp).replace("<", lt).replace(">", gt).replace('"', quot)


def lighten(hexcol, factor=0.55):
    hexcol = hexcol.lstrip("#")
    if len(hexcol) == 3:
        hexcol = "".join(c * 2 for c in hexcol)
    r = int(hexcol[0:2], 16)
    g = int(hexcol[2:4], 16)
    b = int(hexcol[4:6], 16)
    r = int(r + (255 - r) * factor)
    g = int(g + (255 - g) * factor)
    b = int(b + (255 - b) * factor)
    return "#%02x%02x%02x" % (r, g, b)


def text_width(s):
    w = 0.0
    for ch in s:
        o = ord(ch)
        if 32 <= o <= 126:
            w += _CW[o - 32] / 100.0
        else:
            w += 6.4
    return w


def resolve_icon(base_dir, rel):
    """Icon paths in the CSV are relative to the script / CSV directory.
    A bare filename is also accepted from browser-logos/ next to the script.
    """
    rel = (rel or "").strip()
    if not rel:
        return None
    p = Path(rel)
    candidates = [p] if p.is_absolute() else [base_dir / rel]
    if len(p.parts) == 1:
        candidates.append(base_dir / "browser-logos" / rel)
    for c in candidates:
        if c.is_file():
            return c
    return None


def png_size(data):
    sig = b"\x89PNG\r\n\x1a\n"
    if len(data) < 24 or data[:8] != sig or data[12:16] != b"IHDR":
        return None
    w = int.from_bytes(data[16:20], "big")
    h = int.from_bytes(data[20:24], "big")
    if w <= 0 or h <= 0:
        return None
    return w, h


def svg_size(data):
    text = data.decode("utf-8", errors="replace")
    m = re.search(r"<svg\b([\s\S]*?)>", text, re.I)
    attrs = m.group(1) if m else ""
    vb = re.search(
        r"viewBox\s*=\s*['\"]\s*([-\d.eE]+)[\s,]+([-\d.eE]+)[\s,]+([-\d.eE]+)[\s,]+([-\d.eE]+)",
        attrs,
    )
    def dim(name):
        hit = re.search(r"\b%s\s*=\s*['\"]\s*([\d.]+)" % name, attrs)
        return float(hit.group(1)) if hit else None
    w, h = dim("width"), dim("height")
    if w and h:
        return w, h
    if vb:
        return float(vb.group(3)), float(vb.group(4))
    return None


def image_size(path, data):
    ext = path.suffix.lower()
    if ext == ".png":
        return png_size(data)
    if ext == ".svg":
        return svg_size(data)
    return None


def data_uri(path, data):
    ext = path.suffix.lower()
    mime = {".png": "image/png", ".svg": "image/svg+xml"}.get(ext, "application/octet-stream")
    return "data:%s;base64,%s" % (mime, base64.b64encode(data).decode("ascii"))


def prepare_icons(engines, base_dir):
    """Load icons and shift the bar origin right by the icon column.
    Returns (name_x, icon_slot_x, column_width). Column width is 0 if nothing loaded.
    """
    global LEFT, NAME_LIMIT
    name_x = BASE_LEFT - 14
    loaded = 0
    missing = []
    max_w = 0.0
    for e in engines:
        e["icon_uri"] = None
        e["icon_w"] = 0.0
        e["icon_h"] = 0.0
        rel = e.get("icon") or ""
        if not rel:
            continue
        path = resolve_icon(base_dir, rel)
        if path is None:
            missing.append((rel, e["name"]))
            continue
        data = path.read_bytes()
        size = image_size(path, data)
        if not size:
            missing.append((rel + " (not a readable PNG/SVG)", e["name"]))
            continue
        nw, nh = size
        ih = float(ICON_H)
        iw = ih * (float(nw) / float(nh))
        e["icon_w"] = iw
        e["icon_h"] = ih
        e["icon_uri"] = data_uri(path, data)
        max_w = max(max_w, iw)
        loaded += 1
    if max_w > 0:
        slot = name_x + ICON_GAP
        LEFT = slot + max_w + ICON_GAP
    else:
        slot = 0.0
        LEFT = BASE_LEFT
    NAME_LIMIT = LEFT - 8
    if missing:
        print("WARN %d icon file(s) not found (paths are relative to the script):" % len(missing))
        for rel, name in missing:
            print("  %s  (%s)" % (rel, name))
    print("icons loaded %d, column %.1fpx" % (loaded, max_w))
    return name_x, slot, max_w


def wrap_at(text, max_px):
    max_px = max(40.0, max_px)
    words = text.split()
    if not words:
        return [text]
    lines, cur = [], ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if text_width(trial) <= max_px or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def wrap_balanced(text, max_px):
    """One line when it fits. Otherwise the fewest lines that stay within max_px,
    rebalanced so the lines are close to the same length."""
    full = text_width(text)
    if full <= max_px + 0.5:
        return [text]
    raw = wrap_at(text, max_px)
    target = len(raw)
    best = raw
    lo, hi = 60.0, max_px
    for _ in range(14):
        mid = (lo + hi) / 2.0
        trial = wrap_at(text, mid)
        if len(trial) <= target and all(text_width(line) <= max_px + 1 for line in trial):
            best = trial
            hi = mid
        else:
            lo = mid
    return best


def extent_of(nlines):
    return GAP + ARROW + INK + DESCENT + ASCENT + (nlines - 1) * LINE_H


def year_x(year, start):
    return LEFT + (year - start) * YEAR_PX


def parse_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        lines = [ln for ln in f if not ln.lstrip().startswith("#")]
    rows = []
    for i, row in enumerate(csv.DictReader(lines), start=2):
        rows.append((i, row))
    return rows


def validate_and_build(rows):
    engines = []
    all_ends = []
    for lineno, r in rows:
        name = (r.get("engine_name") or "").strip()
        if not name:
            continue
        try:
            start = int(r["start_year"])
            end = int(r["end_year"])
        except (KeyError, ValueError) as e:
            raise ValueError("line %s: bad start/end year for '%s': %s" % (lineno, name, e))
        if end < start:
            raise ValueError("line %s: end_year < start_year for '%s'" % (lineno, name))

        segments = []
        for n in ("", "2", "3"):
            t = (r.get("type" + n) or "").strip().lower()
            fraw = (r.get("type_from" + n) or "").strip()
            if not t:
                if n == "":
                    t = "normal"
                else:
                    continue
            if t not in TYPE_STYLES:
                raise ValueError("line %s: invalid type '%s' for '%s'" % (lineno, t, name))
            try:
                frm = int(fraw) if fraw else start
            except ValueError:
                raise ValueError("line %s: bad type_from '%s' for '%s'" % (lineno, fraw, name))
            if frm < start or frm > end:
                raise ValueError("line %s: type_from=%s outside [%s,%s] for '%s'" % (lineno, frm, start, end, name))
            segments.append({"type": t, "from": frm})
        segments.sort(key=lambda s: s["from"])
        for i, seg in enumerate(segments):
            seg["to"] = segments[i + 1]["from"] if i + 1 < len(segments) else end

        color = (r.get("color") or "#000000").strip()
        if not color.startswith("#") or len(color) not in (4, 7):
            raise ValueError("line %s: bad colour '%s' for '%s'" % (lineno, color, name))

        anns = []
        for n in ("", "2", "3"):
            text = (r.get("annotation" + n) or "").strip()
            yraw = (r.get("annotation_year" + n) or "").strip()
            pos = (r.get("annotation_position" + n) or "").strip().lower()
            if not text:
                continue
            try:
                yr = int(yraw)
            except ValueError:
                raise ValueError("line %s: bad annotation year '%s' for '%s'" % (lineno, yraw, name))
            if yr < start or yr > end:
                raise ValueError("line %s: annotation year %s outside [%s,%s] for '%s'" % (lineno, yr, start, end, name))
            if pos and pos not in ("auto", "top left", "top right", "bottom left", "bottom right"):
                raise ValueError("line %s: invalid annotation position '%s' for '%s'" % (lineno, pos, name))
            anns.append({"text": text, "year": yr, "position": pos or "auto"})

        engines.append({
            "name": name,
            "icon": (r.get("icon") or "").strip(),
            "start": start,
            "end": end,
            "forked_from": (r.get("forked_from") or "").strip(),
            "segments": segments,
            "color": color,
            "annotations": anns,
            "lineno": lineno,
        })
        all_ends.append(end)

    if not engines:
        raise ValueError("No engines found in CSV")

    names = {e["name"] for e in engines}
    for e in engines:
        if e["forked_from"] and e["forked_from"] not in names:
            raise ValueError("line %s: forked_from '%s' does not match any engine_name" % (e["lineno"], e["forked_from"]))

    global_end = max(all_ends)
    for e in engines:
        e["dead"] = e["end"] < global_end
        if e["dead"]:
            e["color"] = lighten(e["color"], 0.55)
    return engines, global_end


def split_name(name):
    m = re.search(r"\s*\((superseded by [^)]+)\)\s*$", name, re.IGNORECASE)
    if m:
        return name[:m.start()].strip(), m.group(1)
    return name, None


def layout_note(text, side, align, yx, cap=None):
    """Geometry relative to the row centre. Text never crosses NAME_LIMIT."""
    limit = MAX_LINE if cap is None else min(MAX_LINE, cap)
    if align == "right":
        max_px = limit
        text_x = yx + PAD
        anchor = "start"
    else:
        max_px = min(limit, max(48.0, yx - PAD - NAME_LIMIT))
        text_x = yx - PAD
        anchor = "end"
    lines = wrap_balanced(text, max_px)
    widths = [text_width(line) for line in lines]
    widest = max(widths) if widths else 0.0
    if anchor == "start":
        x0, x1 = text_x, text_x + widest
    else:
        x1, x0 = text_x, text_x - widest
    # A single over-long word can still cross the name column; push the block.
    if x0 < NAME_LIMIT:
        shift = NAME_LIMIT - x0
        text_x += shift
        x0 += shift
        x1 += shift
    x0 = min(x0, yx - 4.5)
    x1 = max(x1, yx + 4.5)
    n = len(lines)
    half = BAR_H / 2.0
    if side == "above":
        tip_dy = -half - GAP
        tail_dy = tip_dy - ARROW
        base_near = tail_dy - INK - DESCENT
        # First line is the top one, so the note reads downward toward the bar.
        baselines = [base_near - (n - 1 - i) * LINE_H for i in range(n)]
        direction = "down"
    else:
        tip_dy = half + GAP
        tail_dy = tip_dy + ARROW
        base_near = tail_dy + INK + ASCENT
        baselines = [base_near + i * LINE_H for i in range(n)]
        direction = "up"
    return {
        "lines": lines,
        "widths": widths,
        "baselines": baselines,
        "text_x": text_x,
        "anchor": anchor,
        "tip_dy": tip_dy,
        "tail_dy": tail_dy,
        "direction": direction,
        "year_x": yx,
        "side": side,
        "align": align,
        "x0": x0,
        "x1": x1,
        "extent": extent_of(n),
    }


def x_hits(a, b, pad=X_PAD):
    return not (a[1] + pad <= b[0] or b[1] + pad <= a[0])


def place_annotations(engines, start_year):
    items = []
    for i, e in enumerate(engines):
        for ann in e["annotations"]:
            items.append({
                "row": i,
                "name": e["name"],
                "text": ann["text"],
                "year": ann["year"],
                "pos": ann["position"],
                "yx": year_x(ann["year"], start_year),
            })

    def pref(it):
        # Forced notes claim their side first; longer notes choose before shorter ones.
        return (0 if it["pos"] != "auto" else 1, -text_width(it["text"]))

    items.sort(key=pref)
    occupied = {}  # (row, side) -> list of (x0, x1)
    placed = []

    def side_free(row, side, span):
        for other in occupied.get((row, side), []):
            if x_hits(span, other):
                return False
        return True

    def take(it, lay):
        occupied.setdefault((it["row"], lay["side"]), []).append((lay["x0"], lay["x1"]))
        lay["row"] = it["row"]
        lay["name"] = it["name"]
        lay["text_full"] = it["text"]
        placed.append(lay)

    for it in items:
        if it["pos"] == "auto":
            options = [("above", "right"), ("below", "right"), ("above", "left"), ("below", "left")]
        else:
            side = "above" if it["pos"].startswith("top") else "below"
            align = "right" if "right" in it["pos"] else "left"
            options = [(side, align)]

        chosen = None
        for side, align in options:
            if align == "left" and it["yx"] - PAD - NAME_LIMIT < 80 and it["pos"] == "auto":
                continue
            lay = layout_note(it["text"], side, align, it["yx"])
            if side_free(it["row"], side, (lay["x0"], lay["x1"])):
                chosen = lay
                break
        if chosen is None and it["pos"] != "auto":
            # Forced side is crowded: wrap narrower so it can sit beside the other note.
            side, align = options[0]
            full = text_width(it["text"])
            for frac in (0.72, 0.55, 0.42, 0.32):
                lay = layout_note_capped(it["text"], side, align, it["yx"], max(160.0, full * frac))
                if side_free(it["row"], side, (lay["x0"], lay["x1"])):
                    chosen = lay
                    break
            if chosen is None:
                chosen = layout_note(it["text"], side, align, it["yx"])
                print("WARN forced overlap: %s | %s" % (it["name"], it["text"][:70]))
        if chosen is None:
            # Auto had nowhere free; park it above-right anyway.
            chosen = layout_note(it["text"], "above", "right", it["yx"])
            print("WARN auto overlap: %s | %s" % (it["name"], it["text"][:70]))
        take(it, chosen)
    return placed


def layout_note_capped(text, side, align, yx, cap):
    return layout_note(text, side, align, yx, cap=cap)


def row_geometry(n, notes):
    above = [0.0] * n
    below = [0.0] * n
    for lay in notes:
        if lay["side"] == "above":
            above[lay["row"]] = max(above[lay["row"]], lay["extent"])
        else:
            below[lay["row"]] = max(below[lay["row"]], lay["extent"])
    gaps = []
    for i in range(n - 1):
        b = below[i]
        a = above[i + 1]
        if b > 0 and a > 0:
            need = b + a + MID_GAP
        elif b > 0:
            need = b + CLEARANCE
        elif a > 0:
            need = a + CLEARANCE
        else:
            need = 0
        gaps.append(max(MIN_BAR_GAP, need))
    header = max(16.0, (above[0] + CLEARANCE) if above[0] else 16.0)
    footer = max(18.0, (below[-1] + CLEARANCE) if below[-1] else 18.0)
    return above, below, gaps, header, footer


def arrow_parts(x, tip, tail, direction):
    if direction == "down":
        head = "%g,%g %g,%g %g,%g" % (x, tip, x - 3.4, tip - 5.2, x + 3.4, tip - 5.2)
        shaft_end = tip - 4.6
    else:
        head = "%g,%g %g,%g %g,%g" % (x, tip, x - 3.4, tip + 5.2, x + 3.4, tip + 5.2)
        shaft_end = tip + 4.6
    line = '<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="#444" stroke-width="1" stroke-linecap="butt"/>' % (
        x, tail, x, shaft_end)
    poly = '<polygon points="%s" fill="#444"/>' % head
    return line, poly


def render(engines, global_end, out_path):
    start_year = min(e["start"] for e in engines)
    n = len(engines)
    name_x, icon_slot_x, icon_col = prepare_icons(engines, Path(__file__).resolve().parent)
    notes = place_annotations(engines, start_year)
    _above, _below, gaps, header, footer = row_geometry(n, notes)

    grid_top = 108
    cys = []
    cy = grid_top + header + BAR_H / 2.0
    for i in range(n):
        cys.append(cy)
        if i < n - 1:
            cy += BAR_H + gaps[i]
    last_bot = cys[-1] + BAR_H / 2.0
    grid_bot = last_bot + footer
    height = int(math.ceil(grid_bot + 28))

    max_x = year_x(global_end, start_year) + RIGHT_MIN
    for lay in notes:
        max_x = max(max_x, lay["x1"] + 16)
    width = int(math.ceil(max_x))

    # absolute boxes for a final overlap check
    def ink_box(lay):
        cy = cys[lay["row"]]
        top = min(b + cy for b in lay["baselines"]) - ASCENT
        bot = max(b + cy for b in lay["baselines"]) + DESCENT
        return (lay["x0"], top, lay["x1"] - lay["x0"], bot - top)

    boxes = [ink_box(lay) for lay in notes]
    bar_boxes = []
    for i, e in enumerate(engines):
        x1 = year_x(e["start"], start_year)
        x2 = year_x(e["end"], start_year)
        bar_boxes.append((x1, cys[i] - BAR_H / 2.0, max(1, x2 - x1), BAR_H))

    def hits(a, b, pad):
        ax, ay, aw, ah = a
        bx, by, bw, bh = b
        return not (ax + aw + pad <= bx or bx + bw + pad <= ax or ay + ah + pad <= by or by + bh + pad <= ay)

    overlaps = 0
    for i, lay in enumerate(notes):
        reasons = []
        if boxes[i][0] < NAME_LIMIT - 1:
            reasons.append("names")
        for b in bar_boxes:
            if hits(boxes[i], b, 0):
                reasons.append("bar")
                break
        for j in range(i):
            if hits(boxes[i], boxes[j], 1):
                reasons.append("text")
                break
        if reasons:
            overlaps += 1
            print("overlap %s: %s" % (",".join(reasons), lay["text_full"][:72]))
    print("annotation overlaps remaining: %d" % overlaps)
    expanded = sum(1 for g in gaps if g > MIN_BAR_GAP + 0.1)
    print("rows %d, expanded gutters %d, size %dx%d" % (n, expanded, width, height))

    parts = []
    parts.append('<?xml version="1.0" encoding="UTF-8"?>\n')
    parts.append('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">\n' % (
        width, height, width, height))
    parts.append("<style>\n")
    parts.append("  .name { font-family: sans-serif; font-size: 12px; fill: #222; }\n")
    parts.append("  .name-dead { font-family: sans-serif; font-size: 12px; fill: #A4A4A4; }\n")
    parts.append("  .name-sub { font-family: sans-serif; font-size: 9.5px; fill: #888; font-style: italic; }\n")
    parts.append("  .year { font-family: sans-serif; font-size: 10px; fill: #666; text-anchor: middle; }\n")
    parts.append("  .anno { font-family: sans-serif; font-size: 10px; fill: #222; }\n")
    parts.append("  .leg  { font-family: sans-serif; font-size: 10.5px; fill: #333; }\n")
    parts.append("  .title { font-family: sans-serif; font-size: 16px; font-weight: bold; fill: #222; }\n")
    parts.append("  .subtitle { font-family: sans-serif; font-size: 11px; fill: #555; }\n")
    parts.append("</style>\n")
    parts.append('<rect width="100%" height="100%" fill="#ffffff"/>\n')

    cx = width / 2.0
    parts.append('<text class="title" x="%g" y="24" text-anchor="middle">Timeline of Browser Engines</text>\n' % cx)
    parts.append('<text class="subtitle" x="%g" y="42" text-anchor="middle">by Alphonse Eylenburg · eylenburg.github.io</text>\n' % cx)

    ly = 64
    parts.append('<text class="leg" x="16" y="%d">Type:</text>\n' % ly)
    parts.append('<line x1="55" y1="%d" x2="85" y2="%d" stroke="#000" stroke-width="%d"/>\n' % (ly - 3, ly - 3, BAR_H))
    parts.append('<text class="leg" x="90" y="%d">graphical</text>\n' % ly)
    parts.append('<line x1="155" y1="%d" x2="185" y2="%d" stroke="#000" stroke-width="%d"/>\n' % (ly - 6, ly - 6, HOLLOW_THICK))
    parts.append('<line x1="155" y1="%d" x2="185" y2="%d" stroke="#000" stroke-width="%d"/>\n' % (ly, ly, HOLLOW_THICK))
    parts.append('<text class="leg" x="192" y="%d">(active development stopped)</text>\n' % ly)
    parts.append('<line x1="368" y1="%d" x2="398" y2="%d" stroke="#000" stroke-width="%d" stroke-dasharray="5 3"/>\n' % (ly - 3, ly - 3, BAR_H))
    parts.append('<text class="leg" x="404" y="%d">text</text>\n' % ly)
    parts.append('<line x1="442" y1="%d" x2="472" y2="%d" stroke="#000" stroke-width="%d" stroke-dasharray="1 2"/>\n' % (ly - 3, ly - 3, BAR_H))
    parts.append('<text class="leg" x="478" y="%d">embedded</text>\n' % ly)
    parts.append('<text class="leg" x="552" y="%d">Dead engines are shown in a lighter colour.</text>\n' % ly)

    for y in range(start_year, global_end + 1):
        x = year_x(y, start_year)
        parts.append('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="#f0f0f0" stroke-width="1"/>\n' % (
            x, grid_top, x, grid_bot))
        if y % 5 == 0 or y == start_year or y == global_end:
            parts.append('<text class="year" x="%g" y="%g">%d</text>\n' % (x, grid_top - 8, y))
            parts.append('<text class="year" x="%g" y="%g">%d</text>\n' % (x, grid_bot + 16, y))

    end_x = year_x(global_end, start_year)
    parts.append('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="#ccc" stroke-width="1.5" stroke-dasharray="4 3"/>\n' % (
        end_x, grid_top, end_x, grid_bot))

    half = BAR_H / 2.0
    inset = HOLLOW_THICK / 2.0
    for i, e in enumerate(engines):
        cy = cys[i]
        main_name, sub_name = split_name(e["name"])
        name_cls = "name-dead" if e["dead"] else "name"
        parts.append('<text class="%s" x="%g" y="%g" text-anchor="end">%s</text>\n' % (
            name_cls, name_x, cy + 4, esc(main_name)))
        if sub_name:
            parts.append('<text class="name-sub" x="%g" y="%g" text-anchor="end">(%s)</text>\n' % (
                name_x, cy + 15, esc(sub_name)))
        if e.get("icon_uri") and icon_col > 0:
            iw, ih = e["icon_w"], e["icon_h"]
            ix = icon_slot_x + (icon_col - iw) / 2.0
            iy = cy - ih / 2.0
            parts.append('<image href="%s" x="%g" y="%g" width="%g" height="%g" preserveAspectRatio="xMidYMid meet"/>\n' % (
                e["icon_uri"], ix, iy, iw, ih))
        for seg in e["segments"]:
            x1 = year_x(seg["from"], start_year)
            x2 = year_x(seg["to"], start_year)
            style = TYPE_STYLES[seg["type"]]
            color = e["color"]
            if style["hollow"]:
                parts.append('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="%s" stroke-width="%d"/>\n' % (
                    x1, cy - half + inset, x2, cy - half + inset, color, HOLLOW_THICK))
                parts.append('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="%s" stroke-width="%d"/>\n' % (
                    x1, cy + half - inset, x2, cy + half - inset, color, HOLLOW_THICK))
            else:
                dash_attr = ' stroke-dasharray="%s"' % style["dash"] if style["dash"] else ""
                parts.append('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="%s" stroke-width="%d" stroke-linecap="butt"%s/>\n' % (
                    x1, cy, x2, cy, color, BAR_H, dash_attr))

    name_to_row = {e["name"]: i for i, e in enumerate(engines)}
    name_to_color = {e["name"]: e["color"] for e in engines}
    for e in engines:
        if not e["forked_from"]:
            continue
        parent_i = name_to_row[e["forked_from"]]
        child_i = name_to_row[e["name"]]
        if parent_i == child_i:
            continue
        x = year_x(e["start"], start_year)
        parts.append('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="%s" stroke-width="1.4" stroke-dasharray="2 2"/>\n' % (
            x, cys[parent_i], x, cys[child_i], name_to_color[e["forked_from"]]))

    halo = "paint-order: stroke fill; stroke: #ffffff; stroke-width: 3px; stroke-linejoin: round;"
    for lay in notes:
        cy = cys[lay["row"]]
        tip = cy + lay["tip_dy"]
        tail = cy + lay["tail_dy"]
        for el in arrow_parts(lay["year_x"], tip, tail, lay["direction"]):
            parts.append(el + "\n")
        for line, dy in zip(lay["lines"], lay["baselines"]):
            parts.append('<text class="anno" x="%g" y="%g" text-anchor="%s" style="%s">%s</text>\n' % (
                lay["text_x"], cy + dy, lay["anchor"], halo, esc(line)))

    parts.append("</svg>\n")
    Path(out_path).write_text("".join(parts), encoding="utf-8")
    print("Wrote %s (%dx%d)" % (out_path, width, height))


def main():
    csv_path = Path(__file__).parent / "engines.csv"
    svg_path = Path(__file__).parent / "timeline.svg"
    rows = parse_csv(csv_path)
    engines, global_end = validate_and_build(rows)
    render(engines, global_end, svg_path)


if __name__ == "__main__":
    try:
        main()
    except ValueError as e:
        print("ERROR:", e, file=sys.stderr)
        sys.exit(1)
