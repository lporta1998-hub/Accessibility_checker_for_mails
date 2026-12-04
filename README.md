# Email Accessibility Checker

[![Tests](https://github.com/lporta1998-hub/Accessibility_checker_for_mails/actions/workflows/tests.yml/badge.svg)](https://github.com/lporta1998-hub/Accessibility_checker_for_mails/actions/workflows/tests.yml)

Python tools that check HTML email templates against **WCAG 2.1 AA** and fix
what can be fixed safely.

Email HTML is old-fashioned: layouts are built from tables, styles sit on every
tag, and Outlook reads its own hidden blocks. Checking templates one by one, by
hand, takes too long. These tools check them in bulk, fix the repetitive
problems and leave the decisions that need a person (what an image should say,
whether a link makes sense) in a report.

## The tools

| Script | What it does | Changes files? |
|---|---|---|
| `wcag_zip_scanner.py` | Scans a folder: loose HTML files and ZIP archives, ZIPs inside ZIPs too. Writes one CSV report. | No |
| `accessibility_checker.py` | Fixes headings, `lang`, `title`, layout tables, and writes a dark mode with checked contrast (Outlook included). Images without alt text are listed for review, not changed. | Writes copies to `out/` |
| `check_email_a11y.py` | A small window: paste one template, press *Controlla*, get each problem with its line and WCAG rule. Standard library only. | No |
| `audit_inventory.py` | Lists every colour, background, font size, link and image across the templates. | No |
| `assegna_lang.py`, `assegna_titolo.py`, `assegna_tabella.py`, `assegna_alt.py` | One fix each, for quick runs on a folder. | Writes copies to `out/`, or edits in place with `--in-place` (a `.bak` is kept) |

The originals are never overwritten unless you ask for `--in-place`.

No tool fills in missing alt text on its own: an empty `alt=""` hides an
image from screen readers, which is right only for decorative images. Both
`accessibility_checker.py` and `assegna_alt.py` list those images instead;
`--decorative-alt` / `--decorative` add `alt=""` when you know they are
decorative.

## Install

Python 3.10 or newer.

```bash
pip install -r requirements.txt
```

`check_email_a11y.py` needs nothing beyond Python itself (it uses Tkinter).

## Usage

Try them on the sample email in `examples/`:

```bash
python wcag_zip_scanner.py examples --out report.csv
python accessibility_checker.py examples --out fixed --lang en --title "Spring offers"
python audit_inventory.py examples --out audit
python check_email_a11y.py
```

Every script takes `--help`.

### Sample output

The scanner on `examples/newsletter.html`:

```csv
Location,Severity,Issue,Evidence
examples/newsletter.html,WARNING,Missing lang attribute,<html>
examples/newsletter.html,WARNING,Missing or empty title tag,
examples/newsletter.html,ERROR,Image missing alt,"<img src=""logo.png"" width=""120""/>"
examples/newsletter.html,WARNING,Generic accessible name,Click here
examples/newsletter.html,WARNING,"Low contrast (2.85:1, needs 4.5:1)","#999999 on #ffffff, 14px: ""Ten per cent off every order this week."""
examples/newsletter.html,INFO,No explicit Dark Mode support found,
```

The white text on the dark band and the 28px heading are not flagged: the
first passes 4.5:1 easily, and large text only needs 3:1.

The fixer's report on the same file, light colours against the dark mode it
generated:

```text
  chiaro (testo/sfondo)       ratio   scuro (testo/sfondo)        ratio  min  n  esempio
  #999999/#ffffff           2.85   #999999/#121212           6.58  4.5  1  <p> "Ten per cent off every order this week."  <- CHIARO KO
  #0055cc/#ffffff           6.62   #3388ff/#121212           5.45  4.5  1  <a> "Click here"
  #1a1a1a/#ffffff          17.40   #e6e6e6/#121212          15.01  3.0  1  <h2> "Spring offers"
```

## What is checked

| WCAG 2.1 | Check |
|---|---|
| 1.1.1 Non-text content | Images without `alt`; alt text that is just a file name |
| 1.3.1 Info and relationships | Heading order; layout tables without `role="presentation"`; data tables (`<th>`) wrongly marked as layout; `<th>` without `scope` |
| 1.4.3 Contrast (minimum) | Every piece of text against the colours it really inherits: 4.5:1, or 3:1 for large text (24px, or 18.66px bold). Inline styles, `bgcolor`, `<style>` rules and Outlook VML buttons |
| 1.4.10 Reflow | Fixed-width tables with no mobile media query |
| 1.4.12 Text spacing | Fixed heights on cells that hold text |
| 2.4.2 Page titled | Missing or empty `<title>` |
| 2.4.4 Link purpose | Links with no accessible name; generic text such as "click here" or "clicca qui" |
| 2.5.3 Label in name | `aria-label` that doesn't contain the visible text |
| 3.1.1 Language of page | `<html>` without `lang` |
| 4.1.1 Parsing | Unclosed or misnested tags, duplicate ids and attributes |

Plus dark mode support (`color-scheme` meta or a `prefers-color-scheme: dark`
media query).

## How it works

- **One set of rules.** `a11y_common.py` holds the colour parsing, the WCAG
  contrast formula, the large-text rule and font sizes in `px`, `pt`, `%`,
  `em` and `rem`. Every script uses it, so they never disagree.
- **Headings start at h2.** In an email the subject line acts as the h1. The
  fixer moves headings so the body starts at h2, and the checkers accept that.
- **Files come back as they went in.** The encoding, the line endings and
  accented letters are kept. Files that aren't UTF-8 are read with the
  charset they declare (or Windows-1252) and written back in it.
- **Outlook's hidden blocks are left alone.** Fixes never land inside
  `<!--[if mso]> … <![endif]-->`.
- **Broken input is reported, not fatal.** A corrupt or password-protected
  ZIP becomes a line in the report and the scan goes on.

## Limits

Automatic checks find the mechanical problems. They can't tell whether an
alt text describes the image well, whether the reading order makes sense on
a phone, or how a screen reader really sounds. Those still need a person.
Contrast on background images and semi-transparent colours is not measured.

## Tests

```bash
pip install pytest
pytest
```

The tests cover the WCAG formulas and one case for each tool, including the
tricky ones: `background-color` next to `color`, large text, `%` font sizes,
nested and corrupt ZIPs, Outlook comments, data tables and line endings.

## Language

The scanner's CSV is in English. The other tools print their messages in
Italian.

## License

MIT, see [LICENSE](LICENSE).
