import zipfile
import io
import csv
import re
import cssutils
from pathlib import Path
from bs4 import BeautifulSoup

ROOT_FOLDER = r"C:\....." # inserisci il percorso della cartella da scansionare
OUTPUT_DIR = Path(ROOT_FOLDER)
OUTPUT_CSV = OUTPUT_DIR / "Accessibility_Report.csv"

GENERIC_LINKS = {
    'click here','here','read more','more','learn more','details',
    'scopri','clicca qui','qui','maggiori informazioni','continua'
}

UNSUBSCRIBE_WORDS = {'unsubscribe','disiscrivi','opt-out','optout'}
issues = []

def add_issue(location,severity,issue,evidence=''):
    issues.append({
        'Location':location,
        'Severity':severity,
        'Issue':issue,
        'Evidence':str(evidence)[:500]
    })

def check_css_contrast(soup, location):
    # Parse <style> blocks
    for style_tag in soup.find_all('style'):
        try:
            sheet = cssutils.parseString(style_tag.string or '')

            for rule in sheet:
                if rule.type != rule.STYLE_RULE:
                    continue

                color = None
                background = None

                for prop in rule.style:
                    if prop.name == 'color':
                        color = prop.value.strip()
                    elif prop.name in ('background', 'background-color'):
                        m = HEX.search(prop.value)
                        if m:
                            background = '#' + m.group(1)

                if color and background:
                    m = HEX.search(color)
                    if m:
                        color = '#' + m.group(1)

                        try:
                            ratio = contrast(color, background)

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

def contrast(a,b):
    l1,l2=lum(hex_to_rgb(a)),lum(hex_to_rgb(b))
    light=max(l1,l2); dark=min(l1,l2)
    return (light+0.05)/(dark+0.05)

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

def html_text(soup):
    return soup.get_text(' ', strip=True).lower()

HEX=re.compile(r'#([0-9a-fA-F]{6})')

def hex_to_rgb(h):
    h=h.lstrip('#')
    return tuple(int(h[i:i+2],16) for i in (0,2,4))

def lum(c):
    vals=[]
    for v in c:
        v=v/255.0
        vals.append(v/12.92 if v<=0.03928 else ((v+0.055)/1.055)**2.4)
    return 0.2126*vals[0]+0.7152*vals[1]+0.0722*vals[2]

def contrast(a,b):
    l1,l2=lum(hex_to_rgb(a)),lum(hex_to_rgb(b))
    light=max(l1,l2); dark=min(l1,l2)
    return (light+0.05)/(dark+0.05)


def audit_html(html, location):
    try:
        soup=BeautifulSoup(html,'lxml')
    except Exception as e:
        add_issue(location,'ERROR','Parser error',e)
        return

    html_tag=soup.find('html')
    if html_tag and not html_tag.get('lang'):
        add_issue(location,'WARNING','Missing lang attribute','<html>')

    if not soup.find('title'):
        add_issue(location,'WARNING','Missing title tag')

    check_css_contrast(soup, location)
    
    for img in soup.find_all('img'):
        if not img.has_attr('alt'):
            add_issue(location,'ERROR','Image missing alt',img)
        elif not img.get('alt','').strip():
            add_issue(location,'WARNING','Empty alt attribute',img)

    for a in soup.find_all('a'):
        text=a.get_text(' ',strip=True)
        aria=a.get('aria-label','')
        img_alt=' '.join(i.get('alt','') for i in a.find_all('img'))
        name=(text+' '+aria+' '+img_alt).strip()

        if not name:
            add_issue(location,'ERROR','Link without accessible name',a)

        if text.lower() in GENERIC_LINKS:
            add_issue(location,'WARNING','Generic link text',text)

        if a.find('img') and not img_alt.strip():
            add_issue(location,'ERROR','Image link without alt',a)

        if a.get('target') == '_blank':
            rel=a.get('rel',[])
            if isinstance(rel,str): rel=[rel]
            if 'noopener' not in rel or 'noreferrer' not in rel:
                add_issue(location,'WARNING','_blank without noopener noreferrer',a)

    last=0
    for h in soup.find_all(['h1','h2','h3','h4','h5','h6']):
        lvl=int(h.name[1])
        if last and lvl>last+1:
            add_issue(location,'WARNING','Heading hierarchy skipped',h.get_text(strip=True))
        last=lvl

    for table in soup.find_all('table'):
        if not table.get('role'):
            add_issue(location,'WARNING','Table missing role=presentation',str(table)[:200])

    txt=html_text(soup)
    if not any(w in txt for w in UNSUBSCRIBE_WORDS):
        add_issue(location,'INFO','Unsubscribe link not detected')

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
                ratio = contrast(fg, bg)
                if ratio < 4.5:
                    add_issue(
                        location,
                        'WARNING',
                        f'Low contrast ({ratio:.2f}:1)',
                        str(el)[:250]
                    )
            except Exception:
                pass

    for tag in soup.find_all():
        if 'fillcolor' not in tag.attrs:
            continue
        bg = tag.get('fillcolor')
        if not bg:
            continue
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
            ratio = contrast(fg, bg)
            if ratio < 4.5:
                add_issue(
                    location,
                    'WARNING',
                    f'VML button contrast ({ratio:.2f}:1)',
                    str(tag)[:250]
                )
        except Exception:
            pass


def process_zip(source,label):
    with zipfile.ZipFile(source) as z:
        for item in z.infolist():
            if item.is_dir():
                continue
            data=z.read(item.filename)
            current=f'{label} -> {item.filename}'

            if item.filename.lower().endswith('.zip'):
                process_zip(io.BytesIO(data),current)
            elif item.filename.lower().endswith(('.html','.htm','.xhtml')):
                audit_html(data.decode('utf-8',errors='ignore'),current)


def scan(root):
    for file in Path(root).rglob('*'):
        if not file.is_file():
            continue
        s=file.suffix.lower()
        try:
            if s=='.zip':
                process_zip(file,str(file))
            elif s in ('.html','.htm','.xhtml'):
                audit_html(file.read_text(encoding='utf-8',errors='ignore'),str(file))
        except Exception as e:
            add_issue(str(file),'ERROR','Read error',e)


def export_csv():
    with open(OUTPUT_CSV,'w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=['Location','Severity','Issue','Evidence'])
        w.writeheader()
        w.writerows(issues)

if __name__ == '__main__':
    scan(ROOT_FOLDER)
    export_csv()
    print(f'Completed. {len(issues)} findings written to {OUTPUT_CSV}')
