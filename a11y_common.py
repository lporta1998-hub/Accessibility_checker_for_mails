"""
Shared helpers for the email accessibility tools.

Standard library only, so check_email_a11y.py keeps working without any
installation. Every script reads colours, contrast, font sizes and files
through this module, so they all apply the same WCAG rules.
"""

import re
from pathlib import Path

# --------------------------------------------------------------- colours

NAMED_COLORS = {
    "white": "#ffffff", "black": "#000000", "red": "#ff0000", "green": "#008000",
    "blue": "#0000ff", "gray": "#808080", "grey": "#808080", "silver": "#c0c0c0",
    "yellow": "#ffff00", "orange": "#ffa500", "navy": "#000080", "maroon": "#800000",
}

_COLOR_TOKEN = re.compile(
    r"#[0-9a-f]{6}\b|#[0-9a-f]{3}\b|rgba?\([^)]*\)|\b(?:" + "|".join(NAMED_COLORS) + r")\b",
    re.I,
)


def parse_color(value):
    """A CSS colour ("#abc", "#aabbcc", "rgb(…)", "white"…) as "#rrggbb".

    Returns None when there is no colour or it can't be judged
    (transparent or semi-transparent colours depend on what is behind them).
    Works on shorthands too: "url(x.png) #fff no-repeat" gives "#ffffff".
    """
    if not value:
        return None
    m = _COLOR_TOKEN.search(value.lower().replace("!important", ""))
    if not m:
        return None
    v = m.group(0)
    if v in NAMED_COLORS:
        return NAMED_COLORS[v]
    if re.fullmatch(r"#[0-9a-f]{3}", v):
        return "#" + "".join(c * 2 for c in v[1:])
    if re.fullmatch(r"#[0-9a-f]{6}", v):
        return v
    m = re.fullmatch(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*([\d.]+%?))?\s*\)", v)
    if not m:
        return None
    alpha = m.group(4)
    if alpha is not None:
        a = float(alpha.rstrip("%")) / (100 if alpha.endswith("%") else 1)
        if a < 1:
            return None
    return "#%02x%02x%02x" % tuple(min(255, int(x)) for x in m.groups()[:3])


def luminance(hex_color):
    """WCAG 2.1 relative luminance of "#rrggbb"."""
    rgb = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(fg, bg):
    """WCAG 2.1 contrast ratio between two "#rrggbb" colours (1 to 21)."""
    l1, l2 = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


# --------------------------------------------------------------- text size

BASE_FONT_PX = 16.0
_KEYWORD_PX = {
    "xx-small": 9, "x-small": 10, "small": 13, "medium": 16,
    "large": 18, "x-large": 24, "xx-large": 32,
}


def font_px(value, parent_px=BASE_FONT_PX):
    """A CSS font-size in px. %, em and rem are relative; unknown units give None."""
    if not value:
        return None
    v = value.lower().replace("!important", "").strip()
    if v in _KEYWORD_PX:
        return float(_KEYWORD_PX[v])
    m = re.fullmatch(r"([\d.]+)\s*(px|pt|%|em|rem)?", v)
    if not m:
        return None
    n, unit = float(m.group(1)), m.group(2) or "px"
    return {
        "px": n,
        "pt": n * 4 / 3,
        "%": parent_px * n / 100,
        "em": parent_px * n,
        "rem": BASE_FONT_PX * n,
    }[unit]


def is_bold_weight(value):
    """True / False for a font-weight value, None when not set."""
    if not value:
        return None
    v = value.lower().replace("!important", "").strip()
    if v in ("bold", "bolder"):
        return True
    if v.isdigit():
        return int(v) >= 700
    return False


def is_large_text(px, bold):
    """WCAG: large text is 18pt (24px) or more, or 14pt (18.66px) and bold."""
    return px >= 24 or (bool(bold) and px >= 18.66)


def min_contrast(px, bold):
    """The AA contrast a piece of text needs: 3:1 if large, otherwise 4.5:1."""
    return 3.0 if is_large_text(px, bold) else 4.5


# --------------------------------------------------------------- styles

def style_dict(style):
    """Inline style string as {property: value}, without !important.

    Parses whole declarations, so "background-color" never matches "color".
    """
    out = {}
    for part in (style or "").split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().lower()] = re.sub(r"\s*!important\s*", "", v, flags=re.I).strip()
    return out


DARK_MODE_CSS = re.compile(r"@media[^{]*prefers-color-scheme\s*:\s*dark", re.I)


# --------------------------------------------------------------- links

GENERIC_LINK_TEXT = {
    "clicca qui", "clicca", "qui", "scopri", "scopri di più", "scopri di piu",
    "leggi di più", "leggi di piu", "leggi", "maggiori informazioni", "più info",
    "piu info", "info", "approfondisci", "vai", "link", "dettagli", "continua",
    "click here", "here", "read more", "more", "learn more", "details",
    ">", ">>", "»", "→",
}


# --------------------------------------------------------------- headings

# The email's subject line acts as its h1, so the body's headings start at h2.
# The fixer moves headings there and the checkers accept it.
FIRST_HEADING_LEVEL = 2


# --------------------------------------------------------------- raw HTML

_COMMENT = re.compile(r"<!--.*?-->", re.S)


def comment_spans(html):
    """(start, end) of every HTML comment, Outlook's <!--[if mso]> blocks included."""
    return [m.span() for m in _COMMENT.finditer(html)]


def in_spans(pos, spans):
    return any(s <= pos < e for s, e in spans)


# --------------------------------------------------------------- files

HTML_SUFFIXES = (".html", ".htm", ".xhtml")
_CHARSET = re.compile(rb"""<meta[^>]+charset\s*=\s*["']?\s*([\w-]+)""", re.I)


def decode_html(data):
    """Bytes to text: UTF-8, else the charset the file declares, else Windows-1252.

    Returns (text, encoding). Never drops characters silently.
    """
    try:
        return data.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        pass
    m = _CHARSET.search(data[:4096])
    for enc in ([m.group(1).decode("ascii", "ignore")] if m else []) + ["cp1252"]:
        try:
            return data.decode(enc), enc
        except (LookupError, UnicodeDecodeError):
            continue
    return data.decode("latin-1"), "latin-1"  # every byte maps to a character


def read_html(path):
    """(text, encoding, newline) of a file, keeping its original line endings."""
    data = Path(path).read_bytes()
    text, enc = decode_html(data)
    newline = "\r\n" if "\r\n" in text else "\n"
    return text, enc, newline


def write_html(path, text, encoding="utf-8"):
    """Write text as given: line endings untouched."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding=encoding, newline="") as f:
        f.write(text)


def html_files(target):
    """Every .html/.htm/.xhtml file in a folder (recursively), or the one file given."""
    target = Path(target)
    if target.is_file():
        return [target]
    return sorted(p for p in target.rglob("*") if p.is_file() and p.suffix.lower() in HTML_SUFFIXES)


# --------------------------------------------------------------- small fixers

def run_fixer(description, process, add_arguments=None, argv=None):
    """Command line shared by the assegna_*.py scripts.

    process(text, args) returns (new_text, message); new_text is None when
    nothing changes. Output goes to a separate folder unless --in-place is
    given, and then a .bak copy of each original is kept first.
    """
    import argparse
    import shutil

    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("target", type=Path, help="file .html o cartella (anche sottocartelle)")
    ap.add_argument("--out", type=Path, default=Path("out"),
                    help="cartella per le copie modificate (default: out)")
    ap.add_argument("--in-place", action="store_true",
                    help="modifica gli originali, salvando prima una copia .bak")
    if add_arguments:
        add_arguments(ap)
    args = ap.parse_args(argv)

    base = args.target if args.target.is_dir() else args.target.parent
    out_root = args.out.resolve()
    files = [f for f in html_files(args.target)
             if out_root not in f.resolve().parents and not f.name.endswith(".bak")]
    if not files:
        ap.error(f"nessun file .html in {args.target}")

    counts = {}
    for path in files:
        text, enc, _ = read_html(path)
        new_text, message = process(text, args)
        if new_text is not None:
            if args.in_place:
                shutil.copy2(path, path.with_name(path.name + ".bak"))
                write_html(path, new_text, enc)
            else:
                write_html(args.out / path.relative_to(base), new_text, enc)
        counts[message] = counts.get(message, 0) + 1
        print(f"{path}: {message}")

    print(f"\nFile trovati: {len(files)}")
    for k, v in counts.items():
        print(f"  {k}: {v}")
    if not args.in_place and args.out.exists():
        print(f"Copie modificate in {args.out}/")
    return counts
