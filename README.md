# Handwriting Paper Generator

A command-line tool that generates printable **handwriting practice paper** as a
PDF. Each writing row is drawn as a top line and a baseline separated by the
chosen line spacing, with an optional dashed midline halfway between them — the
classic three-line "primary" ruling used for teaching letter formation.

Everything is configurable: line colors, line spacing, solid / dashed / dotted
styles, whether the central line appears, the gap between rows, page size and
margins.

There are **no dependencies**. The tool writes the PDF directly, so it runs
anywhere Python 3.9+ is available.

## Quick start

```bash
python3 handwriting_paper.py
```

This writes `handwriting.pdf` with the defaults:

- **5/8"** line spacing
- a **blue solid** top line and a **red solid** bottom (base) line
- a **blue dashed** central line
- **1/8"** gap between each set of lines
- US Letter, 0.5" margins

Top and bottom lines have independent colors. Use `--top-line-color` /
`--bottom-line-color` for each, or `--line-color` to set both at once.

## Layout model

```
 ┌───────────────────────────────────────┐  ← top margin
 │ ───────────────────────────────────    │  top line   ┐
 │ - - - - - - - - - - - - - - - - - -     │  midline    │ one row  = "line spacing" (5/8")
 │ ───────────────────────────────────    │  baseline   ┘
 │                                         │  ← gap between rows ("row gap", 1/8")
 │ ───────────────────────────────────    │  top line
 │ - - - - - - - - - - - - - - - - - -     │  midline
 │ ───────────────────────────────────    │  baseline
 │                 ...                     │
 └───────────────────────────────────────┘
```

- **Line spacing** is the height of one writing row (baseline → top line).
- **Row gap** is the blank space between one row's baseline and the next row's
  top line.
- The **midline** sits halfway up the row by default (adjustable).

## Options

| Option | Default | Description |
| --- | --- | --- |
| `-o`, `--output` | `handwriting.pdf` | Output PDF path |
| `-p`, `--pages` | `1` | Number of pages |
| `--page-size` | `letter` | `letter`, `legal`, `a4`, `a5`, `tabloid` |
| `--orientation` | `portrait` | `portrait` or `landscape` |
| `--line-spacing` | `5/8` | Height of each writing row, in inches |
| `--row-gap` (`--set-spacing`) | `1/8` | Gap between rows, in inches |
| `--top-line-color` | `blue` | Color of the top line |
| `--bottom-line-color` (`--base-line-color`) | `red` | Color of the bottom/base line |
| `--line-color` | — | Convenience: set both top and bottom to one color |
| `--line-style` | `solid` | `solid`, `dashed`, or `dotted` (top + base) |
| `--line-width` | `1.0` | Top/base line width, in points |
| `--midline` / `--no-midline` | on | Draw the central line |
| `--midline-color` | `blue` | Central line color |
| `--midline-style` | `dashed` | `solid`, `dashed`, or `dotted` |
| `--midline-width` | `0.75` | Central line width, in points |
| `--midline-position` | `0.5` | Position 0–1 from baseline (0.5 = halfway) |
| `--margin` | `0.5` | Margin on all sides, in inches |
| `--margin-top/bottom/left/right` | — | Override a single side |
| `-q`, `--quiet` | off | Suppress the summary line |

### Value formats

- **Measurements** accept decimals, fractions, or mixed numbers:
  `0.625`, `5/8`, `3/4`, `1 1/8` (a trailing `in` or `"` is fine).
- **Colors** accept names (`lightblue`, `red`, `navy`, `green`, `purple`,
  `gray`, …), hex (`#3478c5`, `#37c`), or `r,g,b` (`52,120,197`).

## Examples

Default primary paper:

```bash
python3 handwriting_paper.py -o primary.pdf
```

Wider 3/4" rule, dotted lines, no midline, in a darker blue:

```bash
python3 handwriting_paper.py -o dotted.pdf \
  --line-spacing 3/4 --line-style dotted --no-midline --line-color "#3478c5"
```

A4, landscape, two pages, custom colors:

```bash
python3 handwriting_paper.py -o wide.pdf \
  --page-size a4 --orientation landscape --pages 2 \
  --line-spacing "1 1/8" --line-color green --midline-color purple
```

Tight ruled paper (no midline, no gap):

```bash
python3 handwriting_paper.py -o notes.pdf \
  --line-spacing 0.28 --row-gap 0 --no-midline --line-color navy
```

## Optional: install as a command

Install it so you can run `handwriting-paper` from anywhere:

```bash
pip install .
```

Then:

```bash
handwriting-paper --line-spacing 3/4 -o practice.pdf
```

## License

MIT
