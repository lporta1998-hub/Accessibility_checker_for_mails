#!/usr/bin/env python3
"""Aggiunge lang="it" (o un'altra lingua) al tag <html> dove manca. WCAG 3.1.1.

Uso: python assegna_lang.py cartella/ [--lang en] [--out out | --in-place]
"""
import re

from a11y_common import comment_spans, in_spans, run_fixer

HTML_TAG = re.compile(r"<(html)\b([^>]*)>", re.IGNORECASE)
HAS_LANG = re.compile(r"(?<![\w:-])lang\s*=", re.IGNORECASE)


def process(content, args):
    spans = comment_spans(content)
    match = next((m for m in HTML_TAG.finditer(content) if not in_spans(m.start(), spans)), None)
    if not match:
        return None, "nessun <html>"
    if HAS_LANG.search(match.group(2)):
        return None, "lang già presente"
    new_tag = f'<{match.group(1)} lang="{args.lang}"{match.group(2)}>'
    return content[:match.start()] + new_tag + content[match.end():], "aggiornato"


def main(argv=None):
    return run_fixer(
        "Aggiunge l'attributo lang a <html> dove manca.",
        process,
        lambda ap: ap.add_argument("--lang", default="it", help="lingua da impostare (default: it)"),
        argv,
    )


if __name__ == "__main__":
    main()
