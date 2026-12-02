#!/usr/bin/env python3

import csv
import pathlib
from collections import Counter

from bs4 import BeautifulSoup


def style_dict(tag):
    styles = {}

    for part in (tag.get("style") or "").split(";"):
        if ":" in part:
            key, value = part.split(":", 1)
            styles[key.strip().lower()] = value.strip()

    return styles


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
    html = path.read_text(
        encoding="utf-8",
        errors="ignore"
    )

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


def main():

    script_dir = pathlib.Path(
        __file__
    ).resolve().parent

    files = [
        f
        for f in script_dir.rglob("*.htm*")
        if "audit" not in f.parts
    ]

    audit = script_dir / "audit"
    audit.mkdir(exist_ok=True)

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

    print("Audit complete")


if __name__ == "__main__":
    main()