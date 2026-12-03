#!/usr/bin/env python3
"""
WCAG 2.1 AA scanner for HTML email templates.

Walks a folder, checks every HTML template it finds, loose or inside ZIP
archives (ZIPs inside ZIPs too), and writes one CSV report: where each
problem is, how serious it is, what it is and the code that causes it.

Usage:
  python wcag_zip_scanner.py templates/
  python wcag_zip_scanner.py templates/ --out report.csv

Requires: pip install -r requirements.txt
"""

import argparse
import csv
import io
import logging
import re
import zipfile
from pathlib import Path

import cssutils
from bs4 import BeautifulSoup, Comment, NavigableString

from a11y_common import (
    BASE_FONT_PX,
    DARK_MODE_CSS,
    GENERIC_LINK_TEXT,
    HTML_SUFFIXES,
    contrast,
    decode_html,
    font_px,
    is_bold_weight,
    min_contrast,
    parse_color,
    style_dict,
)

cssutils.log.setLevel(logging.CRITICAL)

MAX_ENTRY_BYTES = 50 * 1024 * 1024   # skip ZIP entries bigger than this
MAX_ZIP_DEPTH = 10                   # and ZIPs nested deeper than this
BOLD_TAGS = {"b", "strong", "th", "h1", "h2", "h3", "h4", "h5", "h6"}
SKIP_TEXT_IN = {"style", "script", "head", "title"}


class Scan:
    """One run: the issues found and what was looked at."""

    def __init__(self):
        self.issues = []
        self.files_scanned = 0
        self.zip_scanned = 0
        self.html_scanned = 0
        self.dark_mode_missing = 0

    def add(self, location, severity, issue, evidence=""):
        self.issues.append({
            "Location": location,
            "Severity": severity,
            "Issue": issue,
            "Evidence": str(evidence)[:500],
        })

    # ------------------------------------------------------------ walking

    def scan(self, root):
        for file in sorted(Path(root).rglob("*")):
            if not file.is_file():
                continue
            self.files_scanned += 1
            suffix = file.suffix.lower()
            if suffix == ".zip":
                self.process_zip(file, str(file))
            elif suffix in HTML_SUFFIXES:
                self.audit_bytes(file.read_bytes(), str(file))

    def process_zip(self, source, label, depth=0):
        if depth > MAX_ZIP_DEPTH:
            self.add(label, "INFO", "ZIP nested too deep, skipped", f"depth {depth}")
            return
        try:
            z = zipfile.ZipFile(source)
        except (zipfile.BadZipFile, OSError) as e:
            self.add(label, "ERROR", "Corrupt or unreadable ZIP skipped", e)
            return
        self.zip_scanned += 1
        with z:
            for item in z.infolist():
                if item.is_dir():
                    continue
                current = f"{label} -> {item.filename}"
                name = item.filename.strip().lower()
                if not name.endswith((".zip", *HTML_SUFFIXES)):
                    continue
                if item.file_size > MAX_ENTRY_BYTES:
                    self.add(current, "INFO", "ZIP entry too large, skipped", f"{item.file_size} bytes")
                    continue
                try:
                    data = z.read(item.filename)
                except RuntimeError as e:
                    reason = "Password-protected" if "password" in str(e).lower() else "Unreadable"
                    self.add(current, "INFO", f"{reason} ZIP entry skipped", e)
                    continue
                except Exception as e:
                    self.add(current, "INFO", "Unreadable ZIP entry skipped", e)
                    continue

                if name.endswith(".zip"):
                    self.process_zip(io.BytesIO(data), current, depth + 1)
                else:
                    self.audit_bytes(data, current)

    def audit_bytes(self, data, location):
        html, encoding = decode_html(data)
        if encoding != "utf-8":
            self.add(location, "INFO", f"Not UTF-8, read as {encoding}")
        self.audit_html(html, location)

    # ------------------------------------------------------------ checks

    def audit_html(self, html, location):
        self.html_scanned += 1
        try:
            soup = BeautifulSoup(html, "html.parser")
        except Exception as e:
            self.add(location, "ERROR", "Parser error", e)
            return

        html_tag = soup.find("html")
        if html_tag and not html_tag.get("lang"):
            self.add(location, "WARNING", "Missing lang attribute", "<html>")
        title = soup.find("title")
        if not title or not title.get_text(strip=True):
            self.add(location, "WARNING", "Missing or empty title tag")

        self.check_css_contrast(soup, location)
        self.check_images(soup, location)
        self.check_links(soup, location)
        self.check_text_contrast(soup, location)
        self.check_vml_buttons(soup, location)
        self.check_dark_mode(soup, html, location)

    def check_images(self, soup, location):
        for img in soup.find_all("img"):
            if not img.has_attr("alt"):
                self.add(location, "ERROR", "Image missing alt", img)

    def check_links(self, soup, location):
        for a in soup.find_all("a"):
            text = a.get_text(" ", strip=True)
            aria = a.get("aria-label", "").strip()
            img_alt = " ".join(i.get("alt", "") for i in a.find_all("img")).strip()
            name = (aria or text or img_alt).strip()
            if not name:
                self.add(location, "ERROR", "Link without accessible name", a)
            elif name.lower() in GENERIC_LINK_TEXT:
                self.add(location, "WARNING", "Generic accessible name", name)

    def check_css_contrast(self, soup, location):
        for style_tag in soup.find_all("style"):
            try:
                sheet = cssutils.parseString(style_tag.string or "", validate=False)
            except Exception:
                continue
            for rule in sheet:
                if rule.type != rule.STYLE_RULE:
                    continue
                props = {p.name.lower(): p.value for p in rule.style}
                fg = parse_color(props.get("color"))
                bg = parse_color(props.get("background-color") or props.get("background"))
                if not (fg and bg):
                    continue
                px = font_px(props.get("font-size")) or BASE_FONT_PX
                needed = min_contrast(px, is_bold_weight(props.get("font-weight")))
                ratio = contrast(fg, bg)
                if ratio < needed:
                    self.add(location, "WARNING",
                             f"Low CSS contrast ({ratio:.2f}:1, needs {needed:g}:1)",
                             rule.selectorText)

    def check_text_contrast(self, soup, location):
        """Every piece of text against the colours it really inherits."""
        cache = {}

        def resolved(tag):
            # (text colour, background, font px, bold) after inheritance
            key = id(tag)
            if key in cache:
                return cache[key]
            if tag.parent is None or tag.name == "[document]":
                value = ("#000000", "#ffffff", BASE_FONT_PX, False)
            else:
                fg, bg, px, bold = resolved(tag.parent)
                st = style_dict(tag.get("style"))
                own_fg = parse_color(st.get("color"))
                if not own_fg and tag.name in ("font", "a"):
                    own_fg = parse_color(tag.get("color"))
                own_bg = (parse_color(st.get("background-color"))
                          or parse_color(st.get("background"))
                          or parse_color(tag.get("bgcolor")))
                own_px = font_px(st.get("font-size"), px)
                own_bold = is_bold_weight(st.get("font-weight"))
                value = (
                    own_fg or fg,
                    own_bg or bg,
                    own_px if own_px is not None else px,
                    own_bold if own_bold is not None else (bold or tag.name in BOLD_TAGS),
                )
            cache[key] = value
            return value

        seen = set()
        for text in soup.find_all(string=True):
            if isinstance(text, Comment) or not isinstance(text, NavigableString):
                continue
            sample = " ".join(text.split())
            parent = text.parent
            if not sample or parent is None or parent.name in SKIP_TEXT_IN:
                continue
            if any(p.name in SKIP_TEXT_IN for p in parent.parents):
                continue
            fg, bg, px, bold = resolved(parent)
            needed = min_contrast(px, bold)
            ratio = contrast(fg, bg)
            if ratio < needed and (fg, bg, needed) not in seen:
                seen.add((fg, bg, needed))
                self.add(location, "WARNING",
                         f"Low contrast ({ratio:.2f}:1, needs {needed:g}:1)",
                         f"{fg} on {bg}, {px:.0f}px{' bold' if bold else ''}: \"{sample[:60]}\"")

    def check_vml_buttons(self, soup, location):
        for tag in soup.find_all(attrs={"fillcolor": True}):
            bg = parse_color(tag["fillcolor"])
            center = tag.find("center")
            fg = parse_color(style_dict(center.get("style")).get("color")) if center else None
            if fg and bg:
                ratio = contrast(fg, bg)
                if ratio < 4.5:
                    self.add(location, "WARNING", f"VML button contrast ({ratio:.2f}:1)")

    def check_dark_mode(self, soup, html, location):
        metas = {
            (m.get("name") or "").lower()
            for m in soup.find_all("meta")
        }
        if not ({"color-scheme", "supported-color-schemes"} & metas or DARK_MODE_CSS.search(html)):
            self.dark_mode_missing += 1
            self.add(location, "INFO", "No explicit Dark Mode support found")

    # ------------------------------------------------------------ output

    def export_csv(self, path):
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["Location", "Severity", "Issue", "Evidence"])
            writer.writeheader()
            writer.writerows(self.issues)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Scan a folder (loose HTML and nested ZIP files) for email templates "
                    "and write a WCAG 2.1 AA CSV report."
    )
    parser.add_argument("folder", type=Path, help="folder to scan")
    parser.add_argument("--out", type=Path,
                        help="CSV report path (default: Accessibility_Report.csv inside the folder)")
    args = parser.parse_args(argv)
    if not args.folder.is_dir():
        parser.error(f"not a folder: {args.folder}")
    out = args.out or args.folder / "Accessibility_Report.csv"

    scan = Scan()
    scan.scan(args.folder)
    scan.export_csv(out)

    print("Scan completed")
    print(f"Files scanned: {scan.files_scanned}")
    print(f"ZIP scanned: {scan.zip_scanned}")
    print(f"HTML audited: {scan.html_scanned}")
    print(f"Dark Mode missing: {scan.dark_mode_missing}")
    print(f"Total issues: {len(scan.issues)}")
    print(f"Report: {out}")
    return scan


if __name__ == "__main__":
    main()
