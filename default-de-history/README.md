This is the raw data used to create the [timeline of default desktop environments](https://eylenburg.github.io/de_default.htm).

Corrections and additions are welcome.

## How to edit the .CSV file

The CSV file can be edited with LibreOffice Calc, for example. It is important here that all lines are formatted as text when opening the CSV file in order to prevent, for example, a date from being automatically adjusted. If you open it in Microsoft Excel, make sure to save it as "CSV (Comma delimited)" (note there are multiple variants of the CSV format in Excel, you must use this one).

There are two kinds of rows, distinguished by the `type` column:

- `distro`: a distribution or Unix system, drawn as a horizontal bar
- `desktop`: a desktop environment release, shown as a labelled marker on the mini-timeline at the top of the graphic

Rows of any other type are ignored.

Dates always use the form `YYYYQn`, for example `1998Q4` or `2011Q3`. Q1 is January–March, Q2 April–June, Q3 July–September, Q4 October–December. The end quarter is inclusive, so `1999Q1` covers the whole of that quarter.

The columns in the CSV file are as follows:

**Identity and placement**

- type: `distro` or `desktop`
- name: unique name. For distros this is also the identifier used by `parent`, `same_row_as1` / `same_row_as2`, and `merged_into`, so later references have to match it exactly. If the distro was later renamed, this should be the original name (put later names in the rename columns)
- section: `linux` or `unix`. Controls which half of the chart the bar appears in
- start / end: first and last quarter on the chart. Living systems currently use `2026Q4` as the end date. Distros that existed before 1990 still start at `1990Q1` and can use `fade_in` (see below)

**Relationships (distro rows)**

- parent: for a fork or derivative, this has to EXACTLY match the `name` of the parent distro. A line is drawn from the parent to this bar. Leave empty if the distro is original
- same_row_as1 / same_row_as2: draw this distro on the same vertical row as another, instead of giving it its own row. This is used when a historical distro occupies the same "slot" as a later one (for example Caldera on the Void row). If both columns are set and `is_main` is yes, the bar spans both rows (for example Mandrake spanning Mageia and OpenMandriva)
- merged_into: if this distro was absorbed into another, this has to EXACTLY match that distro's `name`. A merge line is drawn to it
- fade_in: `yes` if the bar should fade in at the left edge of the chart, for systems that already existed in 1990
- is_main: `yes` for a thicker bar (the more important distributions). Leave empty for a thin bar

**Appearance (distro rows)**

- logo: filename of a logo in `distro-logos/`, e.g. `ubuntu.png`. Put new logos in that folder
- rename1 / rename1_date, rename2 / rename2_date, rename3 / rename3_date: later names and the quarter each name started. The bar is labelled with the name that applied at each point in time
- de1_label / de1_color: the default desktop at `start`. The label is the text drawn on the bar (e.g. `GNOME`, `KDE`, `none`, `KDE/GNOME`)
- de2_label / de2_start / de2_color through de6_…: later default desktops, each with the quarter the change happened. You can have up to six periods
- footnote: optional note shown at the bottom of the graphic, numbered on the newest name. Use this for caveats about how the default was determined

**Colour values** (`de1_color`, `de2_color`, …, and `de1_color` on desktop rows)

Please follow the current scheme:

- `blue`: KDE / KDE Plasma
- `yellow`: GNOME
- `red`: Xfce
- `green`: other desktop environments (Cinnamon, MATE, Budgie, Pantheon, COSMIC, CDE, …)
- `darkgrey`: window managers (fvwm, twm, Afterstep, …)
- `lightgrey`: none (command line / no desktop)

When a distro offers several desktops as equal defaults, join the colours with `+` in top-to-bottom order, e.g. `yellow+blue` or `yellow+blue+red`.

Row order of distro rows that do not use `same_row_as1` is the vertical order on the chart, Linux first, then Unix. Place related distros next to each other.

What counts as a fork / parent?
The distro this one was based on, in the usual sense (Ubuntu from Debian, Fedora from Red Hat Linux, openSUSE from jurix, and so on). A revival on a different base should use the new parent.

What counts as the default desktop?
The same rules as on the webpage: the desktop you get if you just click through the installer; the pre-selected choice when several are offered; or, if the download page presents several images equally, all of those desktops. Official "spins" / "flavours" that are clearly secondary do not count. The flowchart at the bottom right of the graphic (`Methodology.svg`) is the full decision tree.

What belongs on this chart?
The most popular Linux distributions and Unix systems since 1990, plus the historically relevant distros. Please don't add every small or short-lived distro.

**Desktop rows** (the mini-timeline)

- name: label on the marker, e.g. `KDE Plasma 6` or `GNOME 3`
- start: release quarter
- de1_color: colour of the marker (same scheme as above)
- row: which track to put the marker on (`1` at the top through `5` at the bottom). Related releases share a track (KDE on 1, GNOME on 2, and so on)

The legend (`DE_legend.png`) and the methodology flowchart (`Methodology.svg`) are embedded in the generated SVG. You only need to edit them if the colour scheme or the decision tree itself changes.

## How to create the .SVG file

**GitHub will automatically create a new SVG whenever the CSV file, logos, legend, methodology graphic, or renderer gets updated.**
Alternatively, you can create the SVG yourself to check it beforehand. From this directory, with Python 3 (no extra packages needed):

```
python3 generate_de_svg.py
```

This writes `default_des.svg`.
