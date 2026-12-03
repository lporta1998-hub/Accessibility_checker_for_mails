#!/usr/bin/env python3
"""Aggiunge un <title> dove manca o è vuoto. WCAG 2.4.2.

Il titolo va subito dopo <head>, mai dentro i blocchi <!--[if mso]> che
legge solo Outlook.

Uso: python assegna_titolo.py cartella/ --title "Oggetto dell'email" [--out out | --in-place]
"""
import html
import re

from a11y_common import comment_spans, in_spans, run_fixer

HEAD_TAG = re.compile(r"<head\b[^>]*>", re.IGNORECASE)
HTML_TAG = re.compile(r"<html\b[^>]*>", re.IGNORECASE)
TITLE_TAG = re.compile(r"<title\b[^>]*>(.*?)</title\s*>", re.IGNORECASE | re.S)


def first_outside(pattern, content, spans):
    return next((m for m in pattern.finditer(content) if not in_spans(m.start(), spans)), None)


def process(content, args):
    spans = comment_spans(content)
    title = f"<title>{html.escape(args.title, quote=False)}</title>"

    existing = first_outside(TITLE_TAG, content, spans)
    if existing:
        if existing.group(1).strip():
            return None, "title già presente"
        return content[:existing.start()] + title + content[existing.end():], "title vuoto aggiornato"

    head = first_outside(HEAD_TAG, content, spans)
    if head:
        return content[:head.end()] + title + content[head.end():], "aggiornato"
    root = first_outside(HTML_TAG, content, spans)
    if root:
        return content[:root.end()] + f"<head>{title}</head>" + content[root.end():], "aggiornato (creato <head>)"
    return None, "nessun <head> né <html>"


def main(argv=None):
    return run_fixer(
        "Aggiunge un <title> dove manca o è vuoto.",
        process,
        lambda ap: ap.add_argument("--title", default="TITOLO",
                                   help="testo del titolo, di solito l'oggetto dell'email"),
        argv,
    )


if __name__ == "__main__":
    main()
