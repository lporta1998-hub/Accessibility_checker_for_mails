#!/usr/bin/env python3
"""Aggiunge role="presentation" alle tabelle di impaginazione. WCAG 1.3.1.

Le tabelle dati (quelle con i propri <th>) restano come sono: per i lettori
di schermo la loro struttura conta.

Uso: python assegna_tabella.py cartella/ [--out out | --in-place]
"""
import re
from html.parser import HTMLParser

from a11y_common import comment_spans, in_spans, run_fixer

TABLE_TAG = re.compile(r"<(table)\b([^>]*)>", re.IGNORECASE)
HAS_ROLE = re.compile(r"(?<![\w:-])role\s*=", re.IGNORECASE)


class _DataTables(HTMLParser):
    """Finds, in source order, which tables own a <th> (nested tables don't count)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.has_th = [], []

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.stack.append(len(self.has_th))
            self.has_th.append(False)
        elif tag == "th" and self.stack:
            self.has_th[self.stack[-1]] = True

    def handle_endtag(self, tag):
        if tag == "table" and self.stack:
            self.stack.pop()


def process(content, args):
    finder = _DataTables()
    finder.feed(content)
    finder.close()
    data_tables = finder.has_th  # one entry per <table> outside comments, in order

    spans = comment_spans(content)
    stats = {"aggiornate": 0, "già presenti": 0, "tabelle dati": 0}
    index = -1

    def replace(match):
        nonlocal index
        if in_spans(match.start(), spans):
            return match.group(0)
        index += 1
        if index < len(data_tables) and data_tables[index]:
            stats["tabelle dati"] += 1
            return match.group(0)
        if HAS_ROLE.search(match.group(2)):
            stats["già presenti"] += 1
            return match.group(0)
        stats["aggiornate"] += 1
        return f'<{match.group(1)} role="presentation"{match.group(2)}>'

    new_content = TABLE_TAG.sub(replace, content)
    if not sum(stats.values()):
        return None, "nessun <table>"
    summary = ", ".join(f"{k} {v}" for k, v in stats.items() if v)
    return (new_content if stats["aggiornate"] else None), summary


def main(argv=None):
    return run_fixer("Aggiunge role=\"presentation\" alle tabelle di impaginazione.", process, argv=argv)


if __name__ == "__main__":
    main()
