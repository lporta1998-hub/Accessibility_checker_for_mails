import zipfile
import io
import csv
import re
import cssutils
from pathlib import Path
from bs4 import BeautifulSoup
import logging

cssutils.log.setLevel(logging.CRITICAL)

# Set from the command line in __main__: the folder to scan and the report's path.
ROOT_FOLDER = "."
OUTPUT_CSV = Path("Accessibility_Report.csv")
issues = []
files_scanned = 0
zip_scanned = 0
html_scanned = 0
dark_mode_missing = 0
GENERIC_LINKS = {
    'click here',
    'here',
    'read more',
    'more',
    'learn more',
    'details',
    'scopri',
    'clicca qui',
    'qui',
    'maggiori informazioni',
    'continua'
}
UNSUBSCRIBE_WORDS = {
    'unsubscribe',
    'disiscrivi',
    'opt-out',
    'optout'
}
HEX = re.compile(r'#([0-9a-fA-F]{6})')

def add_issue(location, severity, issue, evidence=''):

    issues.append({
        'Location': location,
        'Severity': severity,
        'Issue': issue,
        'Evidence': str(evidence)[:500]
    })

def hex_to_rgb(h):

    h = h.lstrip('#')

    return tuple(
        int(h[i:i + 2], 16)
        for i in (0, 2, 4)
    )


def lum(color):

    vals = []

    for v in color:

        v = v / 255.0

        vals.append(
            v / 12.92
            if v <= 0.03928
            else ((v + 0.055) / 1.055) ** 2.4
        )

    return (
        0.2126 * vals[0]
        + 0.7152 * vals[1]
        + 0.0722 * vals[2]
    )


def contrast(fg, bg):

    l1 = lum(hex_to_rgb(fg))
    l2 = lum(hex_to_rgb(bg))

    light = max(l1, l2)
    dark = min(l1, l2)

    return (light + 0.05) / (dark + 0.05)

def html_text(soup):

    return soup.get_text(
        ' ',
        strip=True
    ).lower()


def get_bgcolor(element):

    bgcolor = element.get('bgcolor')

    if bgcolor and HEX.match(bgcolor):
        return bgcolor

    return None


def find_inherited_color(el):

    parent = el

    while parent:

        style = parent.get('style', '')

        m = re.search(
            r'color\s*:\s*(#[0-9A-Fa-f]{6})',
            style
        )

        if m:
            return m.group(1)

        parent = parent.parent

    return None

def check_css_contrast(soup, location):

    for style_tag in soup.find_all('style'):

        try:

            sheet = cssutils.parseString(
                style_tag.string or '',
                validate=False
            )

            for rule in sheet:

                if rule.type != rule.STYLE_RULE:
                    continue

                color = None
                background = None

                for prop in rule.style:

                    if prop.name == 'color':

                        m = HEX.search(prop.value)

                        if m:
                            color = "#" + m.group(1)

                    elif prop.name in (
                        'background',
                        'background-color'
                    ):

                        m = HEX.search(prop.value)

                        if m:
                            background = "#" + m.group(1)

                if color and background:

                    try:

                        ratio = contrast(
                            color,
                            background
                        )

                        if ratio < 4.5:

                            add_issue(
                                location,
                                'WARNING',
                                f'Low CSS contrast ({ratio:.2f}:1)',
                                rule.selectorText
                            )

                    except Exception:
                        pass

        except Exception:
            pass

def audit_html(html, location):

    global html_scanned

    html_scanned += 1

    try:

        soup = BeautifulSoup(
            html,
            'lxml'
        )

    except Exception as e:

        add_issue(
            location,
            'ERROR',
            'Parser error',
            e
        )

        return

    html_tag = soup.find('html')

    if html_tag and not html_tag.get('lang'):

        add_issue(
            location,
            'WARNING',
            'Missing lang attribute',
            '<html>'
        )

    if not soup.find('title'):

        add_issue(
            location,
            'WARNING',
            'Missing title tag'
        )

    check_css_contrast(
        soup,
        location
    )

    # Images

    for img in soup.find_all('img'):

        if not img.has_attr('alt'):

            add_issue(
                location,
                'ERROR',
                'Image missing alt',
                img
            )

    # Links

    for a in soup.find_all('a'):

        text = a.get_text(
            ' ',
            strip=True
        )

        aria = a.get(
            'aria-label',
            ''
        )

        img_alt = ' '.join(
            i.get('alt', '')
            for i in a.find_all('img')
        )

        name = (
            text
            + ' '
            + aria
            + ' '
            + img_alt
        ).strip()

        if not name:

            add_issue(
                location,
                'ERROR',
                'Link without accessible name'
            )

        accessible_name = (
            aria.strip()
            or text.strip()
            or img_alt.strip()
        ).lower()

        if accessible_name in GENERIC_LINKS:

            add_issue(
                location,
                'WARNING',
                'Generic accessible name',
                accessible_name
            )

    # Contrast

    for el in soup.find_all():

        style = el.get('style', '')

        fg = None
        bg = None

        m = re.search(
            r'color\s*:\s*(#[0-9A-Fa-f]{6})',
            style
        )

        if m:
            fg = m.group(1)

        m = re.search(
            r'background(?:-color)?\s*:\s*(#[0-9A-Fa-f]{6})',
            style
        )

        if m:
            bg = m.group(1)

        if not fg:
            fg = find_inherited_color(el)

        if not bg:
            bg = get_bgcolor(el)

        if fg and bg:

            try:

                ratio = contrast(
                    fg,
                    bg
                )

                if ratio < 4.5:

                    add_issue(
                        location,
                        'WARNING',
                        f'Low contrast ({ratio:.2f}:1)'
                    )

            except Exception:
                pass

    # VML

    for tag in soup.find_all():

        if not tag.has_attr('fillcolor'):
            continue

        bg = tag['fillcolor']

        center = tag.find('center')

        if not center:
            continue

        style = center.get('style', '')

        m = re.search(
            r'color\s*:\s*(#[0-9A-Fa-f]{6})',
            style
        )

        if not m:
            continue

        fg = m.group(1)

        try:

            ratio = contrast(
                fg,
                bg
            )

            if ratio < 4.5:

                add_issue(
                    location,
                    'WARNING',
                    f'VML button contrast ({ratio:.2f}:1)'
                )

        except Exception:
            pass

    # Dark Mode

    html_lower = html.lower()

    dark_mode_features = 0
    global dark_mode_missing

    if soup.find(
        'meta',
        attrs={
            'name': lambda x:
            x and x.lower() == 'color-scheme'
        }
    ):
        dark_mode_features += 1

    if soup.find(
        'meta',
        attrs={
            'name': lambda x:
            x and x.lower() == 'supported-color-schemes'
        }
    ):
        dark_mode_features += 1

    if '@media (prefers-color-scheme: dark)' in html_lower:
        dark_mode_features += 1

    if dark_mode_features == 0:

        dark_mode_missing += 1
        add_issue(
            location,
            'INFO',
            'No explicit Dark Mode support found'
        )

def process_zip(source, label):

    global zip_scanned

    with zipfile.ZipFile(source) as z:

        for item in z.infolist():

            if item.is_dir():
                continue

            # data = z.read(
            #     item.filename
            # )
            current = (
                f'{label} -> {item.filename}'
            )
            try:
                data = z.read(
                    item.filename
                )
            except RuntimeError as e:
                if "password required" in str(e):
                    add_issue(
                        current,
                        'INFO',
                        'Password-protected ZIP entry skipped',
                        e
                    )
                    continue
                raise
            except Exception as e:
                add_issue(
                    current,
                    'INFO',
                    'Unreadable ZIP entry skipped',
                    e
                )
                continue

            current = (
                f'{label} -> {item.filename}'
            )

            filename = (
                item.filename
                .strip()
                .lower()
            )

            if filename.endswith('.zip'):



                try:
                    nested_zip = io.BytesIO(data)
                    if not zipfile.is_zipfile(nested_zip):
                        add_issue(
                            current,
                            'INFO',
                            'Invalid nested ZIP skipped',
                            item.filename
                        )
                        continue
                    nested_zip.seek(0)

                    zip_scanned += 1

                    process_zip(
                        nested_zip,
                        current
                    )

                except Exception as e:

                    add_issue(
                        current,
                        'INFO',
                        'Nested ZIP skipped',
                        str(e)
                    )

                    continue

            elif filename.endswith(
                (
                    '.html',
                    '.htm',
                    '.xhtml'
                )
            ):

                audit_html(
                    data.decode(
                        'utf-8',
                        errors='ignore'
                    ),
                    current
                )

def scan(root):

    global files_scanned

    for file in Path(root).rglob('*'):

        if not file.is_file():
            continue

        files_scanned += 1

        if file.suffix.lower() == '.zip':

            process_zip(
                file,
                str(file)
            )

def export_csv():

    with open(
        OUTPUT_CSV,
        'w',
        newline='',
        encoding='utf-8'
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=[
                'Location',
                'Severity',
                'Issue',
                'Evidence'
            ]
        )

        writer.writeheader()
        writer.writerows(issues)

if __name__ == '__main__':

    import argparse

    parser = argparse.ArgumentParser(
        description='Scan a folder (and nested ZIP files) for HTML email templates and write a WCAG CSV report.'
    )
    parser.add_argument('folder', help='folder to scan')
    parser.add_argument(
        '--out',
        help='CSV report path (default: Accessibility_Report.csv inside the folder)'
    )
    args = parser.parse_args()

    ROOT_FOLDER = args.folder
    OUTPUT_CSV = Path(args.out) if args.out else Path(ROOT_FOLDER) / 'Accessibility_Report.csv'

    scan(ROOT_FOLDER)

    print(f'Total issues: {len(issues)}')

    export_csv()

    print()
    print('Scan completed')
    print(f'Files scanned: {files_scanned}')
    print(f'ZIP scanned: {zip_scanned}')
    print(f'HTML audited: {html_scanned}')
    print(f'Report: {OUTPUT_CSV}')
    print(f'Dark Mode missing: {dark_mode_missing}')