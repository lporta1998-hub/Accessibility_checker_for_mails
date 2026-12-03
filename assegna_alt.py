#!/usr/bin/env python3
"""Elenca le immagini senza alt. WCAG 1.1.1.

Di default non cambia niente: cosa debba descrivere un'immagine lo decide
una persona, e un alt vuoto messo a tutte nasconderebbe anche i loghi e i
pulsanti. Con --decorative aggiunge alt="" (immagine decorativa) a tutte
quelle senza alt: usalo solo se sai che lo sono.

Uso: python assegna_alt.py cartella/ [--decorative] [--out out | --in-place]
"""
import re

from a11y_common import comment_spans, in_spans, run_fixer

IMG_TAG = re.compile(r"<(img)\b([^>]*)>", re.IGNORECASE)
HAS_ALT = re.compile(r"(?<![\w:-])alt\s*=", re.IGNORECASE)
SRC = re.compile(r"""(?<![\w:-])src\s*=\s*["']?([^"'\s>]+)""", re.IGNORECASE)


def process(content, args):
    spans = comment_spans(content)
    missing = []

    def replace(match):
        if in_spans(match.start(), spans) or HAS_ALT.search(match.group(2)):
            return match.group(0)
        src = SRC.search(match.group(2))
        missing.append(src.group(1) if src else "(senza src)")
        if not args.decorative:
            return match.group(0)
        return f'<{match.group(1)} alt=""{match.group(2)}>'

    new_content = IMG_TAG.sub(replace, content)
    if not missing:
        return None, "alt già presente"
    for src in missing:
        print(f"  senza alt: {src}")
    if args.decorative:
        return new_content, f'alt="" aggiunto a {len(missing)} immagini'
    return None, f"{len(missing)} immagini senza alt da descrivere"


def main(argv=None):
    return run_fixer(
        "Elenca le immagini senza alt; con --decorative aggiunge alt=\"\".",
        process,
        lambda ap: ap.add_argument("--decorative", action="store_true",
                                   help='aggiunge alt="" a tutte le immagini senza alt'),
        argv,
    )


if __name__ == "__main__":
    main()
