This is the raw data used to create the [timeline of browser engines](https://eylenburg.github.io/browser_engines.htm).

Corrections and additions are welcome.

## How to edit the .CSV file

The CSV file can be edited with LibreOffice Calc, for example. It is important here that all lines are formatted as text when opening the CSV file in order to prevent, for example, a year from being automatically adjusted. If you open it in Microsoft Excel, make sure to save it as "CSV (Comma delimited)" (note there are multiple variants of the CSV format in Excel, you must use this one).

Lines starting with `#` are comments and are ignored.

The columns in the CSV file are as follows:

- engine_name: name of the engine. Must be unique. If it was later replaced, you can append `(superseded by …)` — that part is shown as a subtitle
- icon: optional path to a logo, relative to this folder, e.g. `browser-logos/firefox.png`. Put new logos in `browser-logos/`
- start_year: first release year (integer, e.g. `1998`)
- end_year: last year of development or support. Living engines currently use `2027`. Any engine whose end year is earlier than the latest end year in the file is drawn in a lighter colour (dead)
- forked_from: for forks, this has to EXACTLY match the engine_name of the parent. Leave empty if the engine is original
- type / type_from: bar style, and the year that style starts (`type_from` empty = start_year). Values: `normal` (graphical, solid), `maintained` (development stopped, hollow), `text` (text-based, dashed), `embedded` (dotted). Empty type = `normal`
- type2 / type_from2, type3 / type_from3: optional later style changes (e.g. an engine that later becomes `maintained`)
- color: `#RRGGBB`. Please follow the current family scheme (brown: Mosaic, yellow: Netscape, red: Opera, orange: Gecko, blue: Trident/EdgeHTML, green: KHTML/WebKit/Blink, teal: Tasman, purple: Spyglass, black: independent). Empty = `#000000`
- annotation / annotation_year / annotation_position: optional note (up to three: annotation2 / annotation3). The year must fall within the engine's start/end. Position: `auto`, `top left`, `top right`, `bottom left`, `bottom right` (empty = `auto`)

Row order is the vertical order on the chart. Place forks just below their parent.

What counts as a fork?
Anything based on the previous engine's code. A rewrite or a commercial successor on a different codebase should be a separate branch.

What counts as an engine?
HTML rendering engines, not browsers. Please don't add every Chromium- or WebKit-based browser; those share Blink or WebKit.


## How to create the .SVG file

**GitHub will automatically create a new SVG whenever the CSV file gets updated.**
Alternatively, you can create the SVG yourself to check it beforehand. From this directory, with Python 3 (no extra packages needed):

```
python3 render_timeline.py
```

This writes `timeline.svg`.
