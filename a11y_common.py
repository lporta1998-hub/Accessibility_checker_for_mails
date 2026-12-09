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
#
# One way to work out a link's accessible name, used by every script. It
# reads both the Beautiful Soup tree (scanner, fixer) and the small tree of
# check_email_a11y.py, so the tools never disagree about whether a link has
# a name. Order, as in the W3C accessible name computation:
#   aria-labelledby > aria-label > content (text and alt of images) > title

# Link text that says nothing about the destination on its own. WCAG 2.4.4
# accepts it when the surrounding sentence makes the purpose clear, so it is
# a warning to review, never "link without accessible name".
GENERIC_LINK_TEXT = {
    "clicca qui", "clicca", "qui", "clicca su questo link", "questo link",
    "scopri", "scopri di più", "scopri di piu", "scopri qui", "scopri ora",
    "leggi", "leggi di più", "leggi di piu", "leggi tutto", "continua a leggere",
    "maggiori informazioni", "maggiori info", "più info", "piu info", "info",
    "informazioni", "approfondisci", "vai", "vai qui", "link", "dettagli",
    "continua", "pagina dedicata", "questa pagina", "sezione dedicata", "visita",
    "click here", "click", "here", "this link", "read more", "more", "more info",
    "learn more", "find out more", "details", "this page", "go",
    ">", ">>", "»", "→",
}

_INVISIBLE = re.compile("[­͏​-‍⁠﻿]")
_EDGE_PUNCT = re.compile(r"^[\s.,:;!?…>»›→\-–—]+|[\s.,:;!?…>»›→\-–—]+$")
_SKIP_STRINGS = {"Comment", "Declaration", "Doctype", "ProcessingInstruction"}
_NO_TEXT_TAGS = {"script", "style", "head", "title", "template", "noscript"}
_BLOCK_TAGS = {"address", "article", "blockquote", "body", "caption", "center", "dd",
               "div", "dl", "dt", "footer", "h1", "h2", "h3", "h4", "h5", "h6",
               "header", "li", "main", "ol", "p", "section", "table", "tbody",
               "td", "tfoot", "th", "thead", "tr", "ul"}


def norm_text(s):
    """Whitespace, &nbsp; and invisible characters (&zwnj;, soft hyphen…) collapsed."""
    return re.sub(r"\s+", " ", _INVISIBLE.sub("", s or "")).strip()


def _same(a, b):
    return norm_text(a).casefold() == norm_text(b).casefold()


def _contains(label, visible):
    """WCAG 2.5.3: does the label contain the visible text (case and edge punctuation ignored)?"""
    v = _EDGE_PUNCT.sub("", norm_text(visible).casefold())
    return not v or v in norm_text(label).casefold()


def _tag(n):
    """Tag name of an element, "#text" for text, None for comments and the like.

    Works with Beautiful Soup nodes and with check_email_a11y.Node.
    """
    if isinstance(n, str):  # Beautiful Soup string; comments are subclasses
        return None if type(n).__name__ in _SKIP_STRINGS else "#text"
    name = getattr(n, "name", None) or getattr(n, "tag", None)
    return name.lower() if isinstance(name, str) else None


def _string(n):
    return str(n) if isinstance(n, str) else (n.text or "")


def _attr(n, key):
    v = (getattr(n, "attrs", None) or {}).get(key)
    if isinstance(v, (list, tuple)):
        v = " ".join(v)
    return v if v is not None else None


def _hidden(n):
    if (_attr(n, "aria-hidden") or "").strip().lower() == "true" or _attr(n, "hidden") is not None:
        return True
    return style_dict(_attr(n, "style")).get("display", "").lower() == "none"


def _text(n, out, as_name=True, mark=None):
    """Append n's text to out.

    as_name: the text a screen reader gets (alt of images, aria-label of
    nested elements); otherwise only the text printed on screen.
    mark: an element whose text is wrapped in \x00 … \x01 (see link_context).
    """
    kind = _tag(n)
    if kind is None:
        return
    if kind == "#text":
        out.append(_string(n))
        return
    if n is mark:
        out.append("\x00")
    if kind in _NO_TEXT_TAGS or (n is not mark and _hidden(n)):
        pass
    elif kind == "img":
        if as_name:
            out.append(" " + (_attr(n, "alt") or "") + " ")
    elif kind == "br":
        out.append(" ")
    elif as_name and norm_text(_attr(n, "aria-label")):
        out.append(" " + _attr(n, "aria-label") + " ")
    else:
        block = kind in _BLOCK_TAGS
        if block:
            out.append(" ")
        for c in getattr(n, "children", None) or []:
            _text(c, out, as_name, mark)
        if block:
            out.append(" ")
    if n is mark:
        out.append("\x01")


def text_of(n, as_name=True):
    """Normalised text of an element's content, as a name (default) or as printed."""
    out = []
    for c in getattr(n, "children", None) or []:
        _text(c, out, as_name)
    return norm_text("".join(out))


def _root(n):
    while getattr(n, "parent", None) is not None:
        n = n.parent
    return n


def _by_id(root, wanted):
    stack = [root]
    while stack:
        n = stack.pop()
        kind = _tag(n)
        if kind is None or kind == "#text":
            continue
        if (_attr(n, "id") or "").strip() == wanted:
            return n
        stack.extend(reversed(list(getattr(n, "children", None) or [])))
    return None


def is_link(a):
    """An <a> with href is a link; <a name="..."> alone is only an anchor."""
    return _tag(a) == "a" and _attr(a, "href") is not None


class LinkName:
    """The accessible name of a link and where it comes from.

    name     the name a screen reader announces ("" = no name)
    source   "aria-labelledby", "aria-label", "contenuto", "title" or ""
    visible  the text the link shows (text only, no alt)
    content  text plus alt of nested images
    aria     the aria-label, normalised
    images   number of <img> inside the link
    """

    __slots__ = ("name", "source", "visible", "content", "aria", "images")

    def __init__(self, name, source, visible, content, aria, images):
        self.name, self.source = name, source
        self.visible, self.content, self.aria, self.images = visible, content, aria, images

    def __repr__(self):
        return f"LinkName({self.name!r}, source={self.source!r})"


def link_name(a):
    """Accessible name of a link, Beautiful Soup tag or check_email_a11y.Node."""
    visible = text_of(a, as_name=False)
    content = text_of(a)
    aria = norm_text(_attr(a, "aria-label"))
    images = 0
    stack = list(getattr(a, "children", None) or [])
    while stack:
        n = stack.pop()
        if _tag(n) == "img":
            images += 1
        elif _tag(n) not in (None, "#text"):
            stack.extend(getattr(n, "children", None) or [])

    labelled = ""
    ids = (_attr(a, "aria-labelledby") or "").split()
    if ids:
        root = _root(a)
        parts = []
        for i in ids:
            target = _by_id(root, i)
            if target is not None:
                parts.append(norm_text(_attr(target, "aria-label")) or text_of(target))
        labelled = norm_text(" ".join(parts))

    for name, source in ((labelled, "aria-labelledby"), (aria, "aria-label"),
                         (content, "contenuto"), (norm_text(_attr(a, "title")), "title")):
        if name:
            return LinkName(name, source, visible, content, aria, images)
    return LinkName("", "", visible, content, aria, images)


def is_generic_link_text(text):
    """True for link text such as "clicca qui", "pagina dedicata", "Scopri di più »"."""
    t = norm_text(text).casefold()
    return bool(t) and (t in GENERIC_LINK_TEXT or _EDGE_PUNCT.sub("", t) in GENERIC_LINK_TEXT)


def _block(a):
    block = getattr(a, "parent", None)
    while block is not None and _tag(block) not in _BLOCK_TAGS:
        block = getattr(block, "parent", None)
    return block


def _around(a):
    """(text before, link text, text after) inside the link's block, as printed."""
    block = _block(a)
    if block is None:
        return "", "", ""
    out = []
    for c in getattr(block, "children", None) or []:
        _text(c, out, False, mark=a)
    text = re.sub(r"\s+", " ", _INVISIBLE.sub("", "".join(out)))
    start, end = text.find("\x00"), text.find("\x01")
    if start < 0 or end < 0:
        return "", "", ""
    return text[:start], text[start + 1:end], text[end + 1:]


def link_context(a, limit=220):
    """The sentence around a link, so a reviewer can judge whether its purpose is clear."""
    before, link, after = _around(a)
    if not (before or link or after):
        return ""
    before = re.split(r"(?<=[.!?])\s", before)[-1]
    after = re.split(r"(?<=[.!?])(?=\s|$)", after)[0]
    sentence = norm_text(before + link + after)
    if len(sentence) > limit:
        sentence = "…" + sentence[-limit:]
    return sentence


# ---- suggested name for a link with generic text (report only, never written)
#
# Looked for, nearest first, only inside the link's own block or card:
#   the sentence the link sits in, when the link is part of running text;
#   a heading (h1-h6) in the same card / article cell;
#   the card's title (bold or large text that opens the card);
#   the sentence, for a link that stands alone.
# No reliable context: a neutral recommendation instead.

SUGGESTION_SOURCES = {
    "heading": ("dal titolo vicino", "from the nearby heading"),
    "card": ("dal titolo della card", "from the card title"),
    "sentence": ("dalla frase", "from the sentence"),
}
FALLBACK_IT = "Il nome accessibile dovrebbe descrivere la destinazione o lo scopo del link"
FALLBACK_EN = "Replace generic link text with a description of the destination page."

_CARD_TAGS = {"td", "th", "li", "div", "article", "section", "table"}
_HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
_SUGGESTION_MAX = 80
_LEAD_FILLER = re.compile(
    r"^(?:per\s+(?:avere|ricevere|ottenere|conoscere|leggere|vedere|consultare|scoprire|trovare)"
    r"(?:\s+(?:tutt[ei]))?|per\s+(?:maggiori|ulteriori|più|piu)\s+(?:informazioni|info|dettagli)"
    r"(?:\s+(?:su|sul|sulla|sullo|sui|sugli|sulle|riguardo\s+a|in\s+merito\s+a))?"
    r"|per\s+saperne\s+di\s+(?:più|piu)(?:\s+(?:su|sul|sulla|sui|sugli|sulle))?"
    r"|ti\s+(?:invitiamo|ricordiamo)\s+(?:a|di)|se\s+(?:vuoi|desideri)|puoi|potrai|ti\s+basta"
    r"|consulta(?:re)?|visita(?:re)?|vai\s+(?:a|al|alla|alle|ai|agli|su|sul|sulla)|vai"
    r"|scopri(?:re)?|leggi|clicca(?:\s+su)?|trovi|trova|guarda|accedi\s+(?:a|al|alla)"
    r"|e|oppure|ed|o|qui|qua|to\s+(?:read|see|learn|find)(?:\s+more)?(?:\s+about)?"
    r"|for\s+more\s+(?:information|info|details)(?:\s+(?:on|about))?|please|visit|read|see|check"
    r"|tutt[ei]|il|lo|la|i|gli|le|l['’]|un|uno|una|un['’]|the|an|a)(?:\s+|(?<=['’]))",
    re.I)
_TRAIL_FILLER = re.compile(
    r"(?:\s+|^)(?:il|lo|la|i|gli|le|l['’]|un|uno|una|un['’]|su|sul|sulla|sui|sugli|sulle|a|al|alla"
    r"|ai|alle|in|nella|nel|di|del|della|dei|per|qui|qua|questo|questa|link|visita|consulta|clicca"
    r"|vai|leggi|scopri|e|o|ed|oppure|nostro|nostra|nostri|nostre|the|an|on|at|to|our|and|or"
    r"|here|this)$", re.I)


def _children(n):
    return list(getattr(n, "children", None) or [])


def _descendants(n):
    """Elements under n in document order."""
    for c in _children(n):
        if _tag(c) not in (None, "#text"):
            yield c
            yield from _descendants(c)


def _inside(n, ancestor):
    while n is not None:
        if n is ancestor:
            return True
        n = getattr(n, "parent", None)
    return False


def _tidy(phrase):
    """A noun phrase that reads as a link name, or "" when nothing usable is left."""
    p = norm_text(phrase).strip(" \t,;:.!?…-–—()[]\"'«»“”")
    for _ in range(12):
        new = _LEAD_FILLER.sub("", p, count=1).strip()
        new = _TRAIL_FILLER.sub("", new).strip(" ,;:.!?…-–—")
        if new == p:
            break
        p = new
    if len(p) > _SUGGESTION_MAX:
        p = p[:_SUGGESTION_MAX].rsplit(" ", 1)[0].rstrip(" ,;:")
    if len(p) < 4 or not re.search(r"\w{4}", p) or is_generic_link_text(p):
        return ""
    return p[0].upper() + p[1:]


def _from_sentence(a):
    before, _, after = _around(a)
    before = re.split(r"(?<=[.!?])\s", before)[-1]
    after = re.split(r"(?<=[.!?])(?=\s|$)", after)[0]
    clauses_before = [c for c in re.split(r"[,;:()–—]|\s-\s", before)]
    clauses_after = [c for c in re.split(r"[,;:()–—]|\s-\s", after)]
    # nearest to the link first: the clause just before it, then just after, then further back
    for clause in [clauses_before[-1], clauses_after[0], *reversed(clauses_before[:-1])]:
        found = _tidy(clause)
        if found:
            return found
    return ""


def _is_inline(a):
    before, _, after = _around(a)
    return bool(re.search(r"\w", before + after))


def _emphasised(n, container):
    """True when n (or a parent up to the container) is bold or large: a title."""
    while n is not None and n is not container:
        tag = _tag(n)
        if tag in ("b", "strong") or tag in _HEADINGS:
            return True
        st = style_dict(_attr(n, "style"))
        if is_bold_weight(st.get("font-weight")):
            return True
        px = font_px(st.get("font-size"))
        if px is not None and px >= 18:
            return True
        if tag == "font" and (_attr(n, "size") or "").strip() in ("4", "5", "6", "7", "+1", "+2", "+3"):
            return True
        n = getattr(n, "parent", None)
    return False


def _cards(a, levels=2):
    """The link's own card: nearest td/div/li… holding more than the link, climbing at most twice."""
    n, climbs = getattr(a, "parent", None), 0
    while n is not None and climbs <= levels:
        # a table is a card only when nested in a cell: the outer layout table is the email itself
        if _tag(n) in _CARD_TAGS and (_tag(n) != "table" or _in_cell(n)):
            yield n
            if norm_text(text_of(n, as_name=False)) != norm_text(text_of(a, as_name=False)):
                return
            climbs += 1
        n = getattr(n, "parent", None)


def _in_cell(n):
    n = getattr(n, "parent", None)
    while n is not None:
        if _tag(n) in ("td", "th"):
            return True
        n = getattr(n, "parent", None)
    return False


def _from_card(a):
    """(text, "heading" | "card") from the link's own card, or None."""
    for card in _cards(a):
        elements = list(_descendants(card))
        headings = [e for e in elements if _tag(e) in _HEADINGS]
        links = [e for e in elements if is_link(e)]
        if len(headings) > 1 or len(links) > 3 or len(text_of(card, as_name=False)) > 500:
            return None  # a whole section of the email, not a card
        position = {id(e): i for i, e in enumerate(elements)}  # by identity: equal tags compare equal
        for h in headings:
            if not _inside(a, h) and position[id(h)] < position[id(a)]:
                title = _tidy_title(text_of(h, as_name=False))
                if title:
                    return title, "heading"
        # card title: the first text in the card, if it is bold or large
        for e in elements:
            if e is a or _inside(e, a):
                break
            own = "".join(_string(c) for c in _children(e) if _tag(c) == "#text")
            if norm_text(own):
                if _emphasised(e, card):
                    holder = e
                    while (getattr(holder, "parent", None) is not card
                           and _emphasised(holder.parent, card)
                           and _tag(holder.parent) not in _CARD_TAGS):
                        holder = holder.parent
                    title = _tidy_title(text_of(holder, as_name=False))
                    if title:
                        return title, "card"
                break
    return None


def _tidy_title(text):
    t = norm_text(text).strip(" ,;:.!?…-–—")
    if not t or len(t) > 100 or len(t) < 4 or is_generic_link_text(t):
        return ""
    if len(t) > _SUGGESTION_MAX:
        t = t[:_SUGGESTION_MAX].rsplit(" ", 1)[0].rstrip(" ,;:")
    return t


def suggest_link_name(a):
    """(suggested name, source) for a link with generic text; ("", "") if no reliable context.

    The suggestion goes in reports only: choosing the words is up to a person.
    """
    steps = [lambda: _from_card(a), lambda: (_from_sentence(a), "sentence")]
    if _is_inline(a):
        steps.reverse()  # inside running text the sentence is the nearest context
    for step in steps:
        found = step()
        if found and found[0]:
            return found
    return "", ""


class LinkFinding:
    """One problem with a link. severity: "error", "warning" or "info".

    message is in Italian (checker and fixer); issue is the short English
    title the scanner writes to its CSV.
    """

    __slots__ = ("severity", "wcag", "code", "message", "issue", "detail", "suggestion", "source")

    def __init__(self, severity, wcag, code, message, issue, detail=""):
        self.severity, self.wcag, self.code = severity, wcag, code
        self.message, self.issue, self.detail = message, issue, detail
        self.suggestion, self.source = "", ""  # generic text only: report, never applied

    def __repr__(self):
        return f"LinkFinding({self.severity}, {self.code}, {self.message!r})"


def link_findings(a):
    """Accessible-name problems of one link (empty list for <a> without href)."""
    if not is_link(a):
        return []
    ln = link_name(a)
    found = []

    if not ln.name:
        if ln.images and not ln.visible:
            found.append(LinkFinding(
                "error", "2.4.4", "missing-name",
                "Link con sola immagine e alt vuoto/mancante: metti un alt che descriva la destinazione",
                "Link without accessible name (image without alt)"))
        else:
            found.append(LinkFinding(
                "error", "2.4.4", "missing-name",
                "Link senza nome accessibile (nessun testo, alt, aria-label, aria-labelledby o title)",
                "Link without accessible name"))
        return found

    if ln.aria and ln.visible and ln.source == "aria-label":
        if _same(ln.aria, ln.visible):
            found.append(LinkFinding(
                "info", "-", "redundant-aria-label",
                f'aria-label identico al testo visibile ("{ln.visible}"): ridondante, si può rimuovere '
                "(lo screen reader legge l'aria-label al posto del testo, qui senza differenze)",
                "Redundant aria-label (same as the link text)", ln.aria))
        elif not _contains(ln.aria, ln.visible):
            found.append(LinkFinding(
                "warning", "2.5.3", "label-not-in-name",
                f'aria-label "{ln.aria}" non contiene il testo visibile "{ln.visible}": '
                "lo screen reader legge solo l'aria-label e chi usa i comandi vocali non trova il link. "
                "L'aria-label deve contenere il testo visibile",
                "aria-label does not contain the visible text (Label in Name)",
                f'aria-label "{ln.aria}", text "{ln.visible}"'))
    elif ln.source == "aria-labelledby" and ln.visible and not _contains(ln.name, ln.visible):
        found.append(LinkFinding(
            "warning", "2.5.3", "label-not-in-name",
            f'Il nome da aria-labelledby "{ln.name}" non contiene il testo visibile "{ln.visible}"',
            "aria-labelledby name does not contain the visible text (Label in Name)",
            f'name "{ln.name}", text "{ln.visible}"'))

    if is_generic_link_text(ln.name):
        context = link_context(a)
        where = (f' Contesto: "{context.rstrip(".!?")}".'
                 if context and not _same(context, ln.name) else "")
        suggestion, source = suggest_link_name(a)
        if suggestion:
            src_it, src_en = SUGGESTION_SOURCES[source]
            advice = (f' Nome suggerito ({src_it}, da verificare): "{suggestion}". Meglio usarlo come '
                      "testo del link; se il testo non può cambiare, un aria-label che contenga "
                      f'anche il testo visibile "{ln.visible or ln.name}"')
            advice_en = f'suggested name ({src_en}): "{suggestion}"'
        else:
            advice = f" {FALLBACK_IT}"
            advice_en = FALLBACK_EN
        found.append(LinkFinding(
            "warning", "2.4.4", "generic-text",
            f'Testo link generico "{ln.name}": il link ha un nome accessibile, verifica che lo scopo '
            f"sia chiaro dal contesto (WCAG 2.4.4).{where}{advice}",
            "Generic link text (purpose may be clear from context)",
            f'"{ln.name}" | {advice_en}' + (f' | context: "{context}"' if where else "")))
        found[-1].suggestion, found[-1].source = suggestion, source
    return found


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
