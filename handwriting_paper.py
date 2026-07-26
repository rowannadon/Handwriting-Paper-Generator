#!/usr/bin/env python3
"""Handwriting practice paper generator.

Generates printable PDFs of ruled handwriting practice paper. Each writing row
is drawn as a top line and a baseline separated by the configured line spacing,
with an optional dashed midline halfway between them (the classic three-line
"primary" ruling). Colors, line styles, spacing, the gap between rows, page
size and margins are all configurable from the command line.

This module has zero third-party dependencies: it emits a small, valid PDF
directly, so it runs anywhere Python 3.9+ is available.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Units and page sizes
# ---------------------------------------------------------------------------

PT_PER_INCH = 72.0  # PDF user-space units are points (1/72 inch)

# Page sizes in points (width, height) in portrait orientation.
PAGE_SIZES = {
    "letter": (612.0, 792.0),   # 8.5 x 11 in
    "legal": (612.0, 1008.0),   # 8.5 x 14 in
    "a4": (595.28, 841.89),     # 210 x 297 mm
    "a5": (419.53, 595.28),     # 148 x 210 mm
    "tabloid": (792.0, 1224.0), # 11 x 17 in
}

# ---------------------------------------------------------------------------
# Named colors -> (r, g, b) in 0..255. Hex and "r,g,b" are also accepted.
# ---------------------------------------------------------------------------

NAMED_COLORS = {
    "black": (0, 0, 0),
    "white": (255, 255, 255),
    "red": (222, 56, 49),
    "blue": (52, 120, 197),
    "lightblue": (150, 194, 227),
    "skyblue": (135, 206, 235),
    "navy": (30, 60, 120),
    "green": (60, 160, 90),
    "teal": (40, 160, 160),
    "purple": (140, 90, 190),
    "orange": (230, 140, 40),
    "gray": (128, 128, 128),
    "grey": (128, 128, 128),
    "lightgray": (200, 200, 200),
    "lightgrey": (200, 200, 200),
}

# Line styles. "solid" | "dashed" | "dotted".
LINE_STYLES = ("solid", "dashed", "dotted")


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------

def parse_measure(text: str) -> float:
    """Parse an inch measurement into a float number of inches.

    Accepts decimals ("0.625"), simple fractions ("5/8") and mixed numbers
    ("1 1/8"). A trailing ``in`` or ``"`` is tolerated.
    """
    s = text.strip().lower().rstrip('"').removesuffix("in").strip()
    if not s:
        raise ValueError("empty measurement")
    parts = s.split()
    try:
        if len(parts) == 2:  # mixed number, e.g. "1 1/8"
            whole = float(parts[0])
            num, den = parts[1].split("/")
            frac = float(num) / float(den)
            return whole + (frac if whole >= 0 else -frac)
        if "/" in s:  # simple fraction, e.g. "5/8"
            num, den = s.split("/")
            return float(num) / float(den)
        return float(s)
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError(f"invalid measurement: {text!r}") from exc


def parse_color(text: str) -> tuple[int, int, int]:
    """Parse a color into an (r, g, b) tuple of 0..255 ints.

    Accepts named colors ("lightblue"), hex ("#3478c5", "#37c") and
    comma-separated RGB ("52,120,197").
    """
    s = text.strip().lower()
    key = s.replace(" ", "")
    if key in NAMED_COLORS:
        return NAMED_COLORS[key]

    if s.startswith("#"):
        h = s[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if len(h) == 6:
            try:
                return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
            except ValueError:
                pass
        raise ValueError(f"invalid hex color: {text!r}")

    if "," in s:
        try:
            parts = [int(p) for p in s.split(",")]
        except ValueError:
            parts = []
        if len(parts) == 3 and all(0 <= p <= 255 for p in parts):
            return (parts[0], parts[1], parts[2])
        raise ValueError(f"invalid r,g,b color: {text!r}")

    raise ValueError(
        f"unknown color: {text!r} (use a name, #hex, or r,g,b)"
    )


def _fmt(value: float) -> str:
    """Format a number for a PDF stream: fixed notation, trimmed zeros."""
    s = f"{value:.4f}".rstrip("0").rstrip(".")
    return s if s and s != "-0" else "0"


# ---------------------------------------------------------------------------
# Layout configuration
# ---------------------------------------------------------------------------

@dataclass
class LineSpec:
    """A single horizontal rule to draw at vertical position ``y`` (points)."""

    y: float
    color: tuple[int, int, int]
    width: float
    style: str


def dash_for_style(style: str, width: float) -> tuple[list[float], float, int]:
    """Return (dash_array, phase, line_cap) for a line style.

    line_cap: 0 = butt, 1 = round. Dotted lines use a zero-length dash with a
    round cap, which renders as a row of dots whose diameter is the line width.
    """
    if style == "solid":
        return ([], 0.0, 0)
    if style == "dashed":
        return ([5.0, 4.0], 0.0, 0)
    if style == "dotted":
        return ([0.0, max(2.5, width * 2.5)], 0.0, 1)
    raise ValueError(f"unknown line style: {style!r}")


@dataclass
class PaperConfig:
    """Everything needed to lay out one page of practice paper."""

    page_w: float
    page_h: float
    margin_top: float
    margin_bottom: float
    margin_left: float
    margin_right: float
    line_spacing: float          # baseline-to-topline height, in points
    row_gap: float               # gap between rows, in points
    top_line_color: tuple[int, int, int]
    bottom_line_color: tuple[int, int, int]
    line_style: str
    line_width: float
    midline: bool
    midline_color: tuple[int, int, int]
    midline_style: str
    midline_width: float
    midline_position: float      # 0..1 from baseline (0.5 = halfway)


def layout_rows(cfg: PaperConfig) -> tuple[list[LineSpec], int]:
    """Compute every line to draw for one page, plus the number of rows.

    Rows are packed from the top margin downward. Each row contributes a top
    line and a baseline separated by ``line_spacing``; consecutive rows are
    separated by ``row_gap``. An optional midline sits between them.
    """
    usable_h = cfg.page_h - cfg.margin_top - cfg.margin_bottom
    x1 = cfg.margin_left
    x2 = cfg.page_w - cfg.margin_right

    if usable_h < cfg.line_spacing or x2 <= x1:
        return [], 0

    pitch = cfg.line_spacing + cfg.row_gap
    n_rows = int((usable_h + cfg.row_gap + 1e-6) // pitch)
    if n_rows < 1:
        n_rows = 1

    specs: list[LineSpec] = []
    top_start = cfg.page_h - cfg.margin_top
    for i in range(n_rows):
        top_y = top_start - i * pitch
        base_y = top_y - cfg.line_spacing

        specs.append(LineSpec(top_y, cfg.top_line_color, cfg.line_width, cfg.line_style))
        specs.append(LineSpec(base_y, cfg.bottom_line_color, cfg.line_width, cfg.line_style))
        if cfg.midline:
            mid_y = base_y + cfg.line_spacing * cfg.midline_position
            specs.append(
                LineSpec(mid_y, cfg.midline_color, cfg.midline_width, cfg.midline_style)
            )

    return specs, n_rows


def build_content_stream(specs: list[LineSpec], x1: float, x2: float) -> bytes:
    """Turn line specs into a PDF content stream, grouped by drawing state."""
    # Group consecutive-identical states to minimise state-change operators.
    groups: dict[tuple, list[float]] = {}
    for s in specs:
        key = (s.color, s.width, s.style)
        groups.setdefault(key, []).append(s.y)

    parts: list[str] = []
    for (color, width, style), ys in groups.items():
        r, g, b = (c / 255.0 for c in color)
        dash, phase, cap = dash_for_style(style, width)
        dash_str = " ".join(_fmt(d) for d in dash)
        parts.append(f"{_fmt(r)} {_fmt(g)} {_fmt(b)} RG")
        parts.append(f"{_fmt(width)} w")
        parts.append(f"[{dash_str}] {_fmt(phase)} d")
        parts.append(f"{cap} J")
        for y in ys:
            parts.append(f"{_fmt(x1)} {_fmt(y)} m {_fmt(x2)} {_fmt(y)} l S")

    return ("\n".join(parts) + "\n").encode("latin-1")


# ---------------------------------------------------------------------------
# Minimal PDF writer
# ---------------------------------------------------------------------------

def build_pdf(content: bytes, page_w: float, page_h: float, num_pages: int) -> bytes:
    """Assemble a valid multi-page PDF sharing one content stream."""
    objects: list[bytes] = []  # object bodies, index 0 -> object number 1

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)  # 1-based object number

    # 1: Catalog, 2: Pages, 3: shared content stream.
    catalog_num = add(b"")   # placeholder, filled once Pages number is known
    pages_num = add(b"")
    content_num = add(
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream"
    )

    # One page object per page, all pointing at the shared content stream.
    media_box = f"[0 0 {_fmt(page_w)} {_fmt(page_h)}]"
    page_nums: list[int] = []
    for _ in range(num_pages):
        body = (
            f"<< /Type /Page /Parent {pages_num} 0 R "
            f"/MediaBox {media_box} "
            f"/Resources << >> "
            f"/Contents {content_num} 0 R >>"
        ).encode("latin-1")
        page_nums.append(add(body))

    kids = " ".join(f"{n} 0 R" for n in page_nums)
    objects[pages_num - 1] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {num_pages} >>"
    ).encode("latin-1")
    objects[catalog_num - 1] = (
        f"<< /Type /Catalog /Pages {pages_num} 0 R >>"
    ).encode("latin-1")

    # Serialize with a cross-reference table.
    buf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")  # binary comment marker
    offsets: list[int] = []
    for num, body in enumerate(objects, start=1):
        offsets.append(len(buf))
        buf += f"{num} 0 obj\n".encode("latin-1")
        buf += body
        buf += b"\nendobj\n"

    xref_offset = len(buf)
    count = len(objects) + 1
    buf += b"xref\n"
    buf += f"0 {count}\n".encode("latin-1")
    buf += b"0000000000 65535 f \n"
    for off in offsets:
        buf += f"{off:010d} 00000 n \n".encode("latin-1")
    buf += b"trailer\n"
    buf += f"<< /Size {count} /Root {catalog_num} 0 R >>\n".encode("latin-1")
    buf += b"startxref\n"
    buf += f"{xref_offset}\n".encode("latin-1")
    buf += b"%%EOF\n"
    return bytes(buf)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

class _HelpFormatter(argparse.ArgumentDefaultsHelpFormatter):
    """Like ArgumentDefaultsHelpFormatter, but don't append "(default: None)".

    Options whose default is ``None`` state their effective default in the help
    text instead, so the auto-generated note would only be noise.
    """

    def _get_help_string(self, action):
        if action.default is None:
            return action.help
        return super()._get_help_string(action)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="handwriting_paper.py",
        description="Generate printable handwriting practice paper as a PDF.",
        formatter_class=_HelpFormatter,
        epilog=(
            "Measurements accept decimals, fractions or mixed numbers "
            '("0.625", "5/8", "1 1/8"). Colors accept names, hex (#3478c5) '
            'or r,g,b (52,120,197).'
        ),
    )

    p.add_argument("-o", "--output", default="handwriting.pdf",
                   help="output PDF path")
    p.add_argument("-p", "--pages", type=int, default=1,
                   help="number of pages")
    p.add_argument("--page-size", default="letter",
                   choices=sorted(PAGE_SIZES),
                   help="page size")
    p.add_argument("--orientation", default="portrait",
                   choices=("portrait", "landscape"),
                   help="page orientation")

    p.add_argument("--line-spacing", default="5/8", metavar="INCHES",
                   help="height of each writing row (baseline to top line)")
    p.add_argument("--row-gap", "--set-spacing", default="1/8", metavar="INCHES",
                   dest="row_gap",
                   help="blank gap between consecutive rows")

    p.add_argument("--top-line-color", default=None,
                   help="color of the top line (default: blue)")
    p.add_argument("--bottom-line-color", "--base-line-color", default=None,
                   dest="bottom_line_color",
                   help="color of the bottom/base line (default: red)")
    p.add_argument("--line-color", default=None,
                   help="convenience: set BOTH the top and bottom lines to this "
                        "color (an explicit --top/--bottom-line-color still wins)")
    p.add_argument("--line-style", default="solid", choices=LINE_STYLES,
                   help="style of the top and base lines")
    p.add_argument("--line-width", type=float, default=1.0, metavar="PT",
                   help="stroke width of the top and base lines, in points")

    p.add_argument("--midline", action=argparse.BooleanOptionalAction,
                   default=True,
                   help="draw the central (mid) line")
    p.add_argument("--midline-color", default="blue",
                   help="color of the central line")
    p.add_argument("--midline-style", default="dashed", choices=LINE_STYLES,
                   help="style of the central line")
    p.add_argument("--midline-width", type=float, default=0.75, metavar="PT",
                   help="stroke width of the central line, in points")
    p.add_argument("--midline-position", type=float, default=0.5, metavar="FRAC",
                   help="central line position, 0..1 from baseline (0.5 = halfway)")

    p.add_argument("--margin", default="0.5", metavar="INCHES",
                   help="margin on all sides (overridden by per-side options)")
    p.add_argument("--margin-top", metavar="INCHES", help="top margin override")
    p.add_argument("--margin-bottom", metavar="INCHES", help="bottom margin override")
    p.add_argument("--margin-left", metavar="INCHES", help="left margin override")
    p.add_argument("--margin-right", metavar="INCHES", help="right margin override")

    p.add_argument("-q", "--quiet", action="store_true",
                   help="suppress the summary printed to stderr")
    return p


def config_from_args(args: argparse.Namespace) -> PaperConfig:
    """Validate CLI args and build a PaperConfig (all units in points)."""
    page_w, page_h = PAGE_SIZES[args.page_size]
    if args.orientation == "landscape":
        page_w, page_h = page_h, page_w

    base_margin = parse_measure(args.margin)

    def margin(override: str | None) -> float:
        return (parse_measure(override) if override is not None else base_margin) * PT_PER_INCH

    line_spacing = parse_measure(args.line_spacing) * PT_PER_INCH
    row_gap = parse_measure(args.row_gap) * PT_PER_INCH

    if line_spacing <= 0:
        raise ValueError("line spacing must be greater than 0")
    if row_gap < 0:
        raise ValueError("row gap cannot be negative")
    if not 0.0 <= args.midline_position <= 1.0:
        raise ValueError("midline position must be between 0 and 1")
    if args.line_width <= 0 or args.midline_width <= 0:
        raise ValueError("line widths must be greater than 0")

    # Resolve line colors: an individual flag wins, then --line-color, then the
    # per-line default (top/mid = blue, bottom = red).
    top_color = args.top_line_color or args.line_color or "blue"
    bottom_color = args.bottom_line_color or args.line_color or "red"

    return PaperConfig(
        page_w=page_w,
        page_h=page_h,
        margin_top=margin(args.margin_top),
        margin_bottom=margin(args.margin_bottom),
        margin_left=margin(args.margin_left),
        margin_right=margin(args.margin_right),
        line_spacing=line_spacing,
        row_gap=row_gap,
        top_line_color=parse_color(top_color),
        bottom_line_color=parse_color(bottom_color),
        line_style=args.line_style,
        line_width=args.line_width,
        midline=args.midline,
        midline_color=parse_color(args.midline_color),
        midline_style=args.midline_style,
        midline_width=args.midline_width,
        midline_position=args.midline_position,
    )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.pages < 1:
        print("error: --pages must be at least 1", file=sys.stderr)
        return 2

    try:
        cfg = config_from_args(args)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    specs, n_rows = layout_rows(cfg)
    if n_rows == 0 or not specs:
        print(
            "error: no rows fit — the margins and line spacing leave no room. "
            "Reduce the margins or line spacing.",
            file=sys.stderr,
        )
        return 1

    x1 = cfg.margin_left
    x2 = cfg.page_w - cfg.margin_right
    content = build_content_stream(specs, x1, x2)
    pdf = build_pdf(content, cfg.page_w, cfg.page_h, args.pages)

    try:
        with open(args.output, "wb") as fh:
            fh.write(pdf)
    except OSError as exc:
        print(f"error: could not write {args.output!r}: {exc}", file=sys.stderr)
        return 1

    if not args.quiet:
        ls_in = cfg.line_spacing / PT_PER_INCH
        gap_in = cfg.row_gap / PT_PER_INCH
        print(
            f"Wrote {args.output}: {args.pages} page(s), "
            f"{n_rows} rows/page, {ls_in:g}\" spacing, {gap_in:g}\" gap.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
