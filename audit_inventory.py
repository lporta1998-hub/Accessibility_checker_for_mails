#!/usr/bin/env python3
"""
Inventario dei template email: ogni colore, sfondo, carattere, link e
immagine usati, per vedere il quadro completo prima di cambiare qualcosa.

Uso: python audit_inventory.py cartella/ [--out audit]
Scrive i CSV (colors, backgrounds, links, fonts, images, findings...) e
summary.txt nella cartella --out.
"""

import argparse
import csv
import pathlib
from collections import Counter

from bs4 import BeautifulSoup

from a11y_common import html_files, read_html, style_dict as parse_style


def style_dict(tag):
    return parse_style(tag.get("style"))


def collect_html(
    path,
    colors,
    backgrounds,
    links,
    borders,
    fonts,
    text_colors,
    background_colors,
    bgcolors,
    findings,
    images,
):
    html, _encoding, _newline = read_html(path)

    soup = BeautifulSoup(
        html,
        "html.parser"
    )

    if not (
        soup.html and
        soup.html.get("lang")
    ):
        findings.append([
            str(path),
            "missing_lang",
            "",
            ""
        ])

    title = soup.find("title")

    if not (
        title and
        title.get_text(strip=True)
    ):
        findings.append([
            str(path),
            "missing_title",
            "",
            ""
        ])

    # Elements

    for tag in soup.find_all(True):

        styles = style_dict(tag)

        color = styles.get("color")
        bg = styles.get("background-color")
        border = styles.get("border-color")

        if color:
            colors[color.upper()] += 1
            text_colors[color.upper()] += 1

        if bg:
            backgrounds[bg.upper()] += 1
            background_colors[bg.upper()] += 1

        if border:
            borders[border.upper()] += 1

        if tag.has_attr("bgcolor"):
            bgcolors[tag["bgcolor"].upper()] += 1

        if tag.name == "a" and color:
            links[color.upper()] += 1

        if "font-size" in styles:
            fonts[
                styles["font-size"].lower()
            ] += 1

    # Images

    for img in soup.find_all("img"):

        src = img.get("src", "")
        alt = img.get("alt", "")

        images.append([
            str(path),
            src,
            alt
        ])

        if not img.has_attr("alt"):
            findings.append([
                str(path),
                "missing_alt",
                src,
                str(img)
            ])

        elif alt.strip() == "":
            findings.append([
                str(path),
                "empty_alt",
                src,
                str(img)
            ])


def write_counter_csv(
    filename,
    title,
    counter
):
    with open(
        filename,
        "w",
        newline="",
        encoding="utf-8"
    ) as f:

        writer = csv.writer(f)

        writer.writerow([
            title,
            "count"
        ])

        for key, value in counter.most_common():
            writer.writerow([
                key,
                value
            ])


def main(argv=None):

    ap = argparse.ArgumentParser(description="Inventario di colori, caratteri, link e immagini dei template email.")
    ap.add_argument("folder", type=pathlib.Path, help="cartella con i template (anche sottocartelle)")
    ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path("audit"),
                    help="cartella per i CSV (default: audit)")
    args = ap.parse_args(argv)

    audit = args.out
    audit.mkdir(parents=True, exist_ok=True)
    out_root = audit.resolve()

    files = [
        f
        for f in html_files(args.folder)
        if out_root not in f.resolve().parents
    ]

    colors = Counter()
    backgrounds = Counter()
    links = Counter()
    borders = Counter()
    fonts = Counter()

    text_colors = Counter()
    background_colors = Counter()
    bgcolors = Counter()

    findings = []
    images = []

    for file_path in files:

        collect_html(
            file_path,
            colors,
            backgrounds,
            links,
            borders,
            fonts,
            text_colors,
            background_colors,
            bgcolors,
            findings,
            images
        )

    write_counter_csv(
        audit / "colors.csv",
        "color",
        colors
    )

    write_counter_csv(
        audit / "backgrounds.csv",
        "background",
        backgrounds
    )

    write_counter_csv(
        audit / "links.csv",
        "link",
        links
    )

    write_counter_csv(
        audit / "fonts.csv",
        "font-size",
        fonts
    )

    write_counter_csv(
        audit / "text_colors.csv",
        "text_color",
        text_colors
    )

    write_counter_csv(
        audit / "background_colors.csv",
        "background_color",
        background_colors
    )

    write_counter_csv(
        audit / "bgcolors.csv",
        "bgcolor",
        bgcolors
    )

    with open(
        audit / "images.csv",
        "w",
        newline="",
        encoding="utf-8"
    ) as f:

        csv.writer(f).writerows(
            [["file", "src", "alt"]]
            + images
        )

    with open(
        audit / "findings.csv",
        "w",
        newline="",
        encoding="utf-8"
    ) as f:

        csv.writer(f).writerows(
            [["file", "issue", "src", "tag"]]
            + findings
        )

    with open(
        audit / "summary.txt",
        "w",
        encoding="utf-8"
    ) as f:

        f.write(
            f"Templates: {len(files)}\n"
            f"Text colors: {len(text_colors)}\n"
            f"Background colors: {len(background_colors)}\n"
            f"BGColor attributes: {len(bgcolors)}\n"
            f"Link colors: {len(links)}\n"
            f"Images: {len(images)}\n"
            f"Findings: {len(findings)}\n"
        )

    print(f"Audit complete: {len(files)} templates, CSV in {audit}/")


if __name__ == "__main__":
    main()