#!/usr/bin/env python3
"""
a11y_email.py - Accessibilita' per HTML email.

Cosa fa:
  1. Titoli: sposta la gerarchia perche' il primo livello sia H2 (H1 = oggetto email).
  2. Dark mode: aggiunge meta color-scheme e genera CSS dark con contrasto WCAG verificato
     (prefers-color-scheme + selettori [data-ogsc]/[data-ogsb] per Outlook.com/app).
  3. Base: lang, title, alt sulle immagini, role="presentation" sulle tabelle di layout.
  4. Report: contrasto tema chiaro/scuro e punti da rivedere a mano.

Gli originali NON vengono toccati: l'output va in una cartella separata.

Uso:
  python a11y_email.py email.html                 -> out/email.html
  python a11y_email.py cartella/ --out fixed
  python a11y_email.py email.html --dry-run       (solo report)

Opzioni:
  --lang it                  lingua da impostare su <html>
  --title "Testo"            <title> se mancante (di solito = oggetto email)
  --dark-bg "#121212"        sfondo scuro di base
  --dark-text "#E6E6E6"      testo scuro di base
  --palette palette.json     mappa forzata colore chiaro -> scuro, es. {"#0055cc": "#8ab4f8"}

Requisiti: pip install beautifulsoup4
"""
import argparse
import colorsys
import json
import pathlib
import re
import sys

from bs4 import BeautifulSoup, Comment, NavigableString

# ----------------------------------------------------------------- colori

NAMED = {
    "white": "#ffffff", "black": "#000000", "red": "#ff0000", "green": "#008000",
    "blue": "#0000ff", "gray": "#808080", "grey": "#808080", "silver": "#c0c0c0",
    "navy": "#000080", "yellow": "#ffff00", "orange": "#ffa500",
}
COLOR_RE = re.compile(r"#[0-9a-f]{6}\b|#[0-9a-f]{3}\b|rgba?\([^)]*\)|\b(?:white|black)\b", re.I)


def parse_color(value):
    if not value:
        return None
    v = value.lower().replace("!important", "").strip()
    if v in NAMED:
        return NAMED[v]
    if re.fullmatch(r"#[0-9a-f]{3}", v):
        return "#" + "".join(c * 2 for c in v[1:])
    if re.fullmatch(r"#[0-9a-f]{6}", v):
        return v
    m = re.fullmatch(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*([\d.]+))?\s*\)", v)
    if m:
        if m.group(4) is not None and float(m.group(4)) == 0:
            return None  # trasparente
        return "#%02x%02x%02x" % tuple(min(255, int(x)) for x in m.groups()[:3])
    return None


def luminance(hex_color):
    rgb = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(fg, bg):
    l1, l2 = sorted([luminance(fg), luminance(bg)], reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def to_hls(hex_color):
    return colorsys.rgb_to_hls(*[int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)])


def from_hls(h, l, s):
    return "#%02x%02x%02x" % tuple(round(x * 255) for x in colorsys.hls_to_rgb(h, l, s))


def dark_bg(light, cfg):
    """Sfondo chiaro -> sfondo scuro. Gli sfondi gia' scuri restano invariati."""
    if light in cfg.palette:
        return cfg.palette[light]
    if luminance(light) < 0.18:
        return light
    h, l, s = to_hls(light)
    if s < 0.15:  # bianco / grigi chiari
        return cfg.dark_bg if l > 0.9 else from_hls(h, 0.10 + (1 - l) * 0.3, s)
    return from_hls(h, max(0.12, min(0.25, 1 - l)), s * 0.6)


def dark_fg(light, bg, ratio, cfg):
    """Testo -> colore che rispetta il contrasto `ratio` sullo sfondo scuro `bg`."""
    if light in cfg.palette:
        return cfg.palette[light]
    if contrast(light, bg) >= ratio:
        return light
    h, l, s = to_hls(light)
    if s < 0.15:
        cand = cfg.dark_text
        if contrast(cand, bg) >= ratio:
            return cand
    l2 = max(1 - l, 0.55)
    cand = from_hls(h, l2, s)
    while contrast(cand, bg) < ratio and l2 < 1:
        l2 = min(1, l2 + 0.02)
        cand = from_hls(h, l2, s)
    return cand if contrast(cand, bg) >= ratio else "#ffffff"


# ----------------------------------------------------------------- helper DOM

def style_dict(tag):
    d = {}
    for part in (tag.get("style") or "").split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            d[k.strip().lower()] = v.strip()
    return d


def own_fg(tag):
    c = parse_color(style_dict(tag).get("color"))
    if not c and tag.name == "font":
        c = parse_color(tag.get("color"))
    return c


def own_bg(tag):
    st = style_dict(tag)
    c = parse_color(st.get("background-color"))
    if not c and "background" in st:
        m = COLOR_RE.search(st["background"])
        c = parse_color(m.group(0)) if m else None
    return c or parse_color(tag.get("bgcolor"))


def effective(tag, getter, default):
    for t in [tag, *tag.parents]:
        c = getter(t)
        if c:
            return c
    return default


def font_px(tag):
    fs = style_dict(tag).get("font-size")
    m = re.match(r"([\d.]+)\s*(px|pt)", fs or "")
    if not m:
        return None
    return float(m.group(1)) * (4 / 3 if m.group(2) == "pt" else 1)


def is_bold(tag):
    w = style_dict(tag).get("font-weight", "")
    return w in ("bold", "bolder", "600", "700", "800", "900") or tag.name in ("b", "strong", "th")


def is_large_text(tag):
    """WCAG: testo grande = >=24px, oppure >=18.66px in grassetto."""
    bold = any(is_bold(t) for t in [tag, *tag.parents] if t.name)
    for t in [tag, *tag.parents]:
        px = font_px(t)
        if px is not None:
            return px >= 24 or (bold and px >= 18.66)
        if t.name in ("h1", "h2", "h3"):
            return True
    return False


def direct_text(tag):
    return "".join(
        c for c in tag.children if isinstance(c, NavigableString) and not isinstance(c, Comment)
    ).strip()


def label(tag, n=40):
    txt = " ".join(tag.get_text(" ", strip=True).split())
    return f"<{tag.name}> \"{txt[:n]}{'...' if len(txt) > n else ''}\""


# ----------------------------------------------------------------- fasi

def fix_base(soup, cfg, rep):
    html = soup.find("html")
    if html and not html.get("lang"):
        html["lang"] = cfg.lang
        rep.append(f"[fix] lang=\"{cfg.lang}\" aggiunto a <html>")

    head = soup.find("head")
    if head is None and html is not None:
        head = soup.new_tag("head")
        html.insert(0, head)
    if head is not None and not soup.find("title"):
        t = soup.new_tag("title")
        t.string = cfg.title or "DA COMPILARE"
        head.append(t)
        rep.append(f"[fix] <title> aggiunto: \"{t.string}\"" + ("" if cfg.title else "  -> DA COMPILARE"))

    for img in soup.find_all("img"):
        src = img.get("src", "")
        if not img.has_attr("alt"):
            img["alt"] = ""
            rep.append(f"[rivedi] img senza alt -> alt=\"\" (ok solo se decorativa): {src[:60]}")
        elif img["alt"] and re.search(r"\.(png|jpe?g|gif|svg|webp)$", img["alt"], re.I):
            rep.append(f"[rivedi] alt sembra un nome file: \"{img['alt']}\"")

    for table in soup.find_all("table"):
        if table.find("th") or table.has_attr("role"):
            continue
        table["role"] = "presentation"
    n = len(soup.find_all("table", attrs={"role": "presentation"}))
    if n:
        rep.append(f"[fix] role=\"presentation\" su {n} tabelle di layout")

    generic = {"clicca qui", "qui", "leggi di più", "scopri di più", "click here", "here", "read more", "link"}
    for a in soup.find_all("a"):
        txt = a.get_text(" ", strip=True).lower()
        imgs_alt = [i.get("alt", "") for i in a.find_all("img")]
        if not txt and not any(imgs_alt) and not a.get("aria-label"):
            rep.append(f"[rivedi] link senza nome accessibile: {a.get('href', '')[:60]}")
        elif txt in generic:
            rep.append(f"[rivedi] testo link generico \"{txt}\": {a.get('href', '')[:60]}")


def shift_headings(soup, rep, target=2):
    hs = soup.find_all(re.compile(r"^h[1-6]$"))
    if not hs:
        rep.append("[info] nessun titolo h1-h6 trovato")
    else:
        offset = target - min(int(h.name[1]) for h in hs)
        if offset > 0:
            for h in hs:
                old = int(h.name[1])
                new = min(old + offset, 6)
                if old + offset > 6:
                    rep.append(f"[rivedi] h{old} -> h6 (livello oltre h6 compresso): {label(h)}")
                h.name = f"h{new}"
                if "font-size" not in style_dict(h):
                    rep.append(f"[rivedi] h{old}->h{new} senza font-size inline, la dimensione cambiera': {label(h)}")
            rep.append(f"[fix] titoli spostati di +{offset} livello/i (primo livello ora h{target})")
        else:
            rep.append(f"[info] i titoli partono gia' da h{target} o inferiore, nessuno spostamento")

        levels = [int(h.name[1]) for h in soup.find_all(re.compile(r"^h[1-6]$"))]
        for prev, cur, h in zip(levels, levels[1:], soup.find_all(re.compile(r"^h[1-6]$"))[1:]):
            if cur - prev > 1:
                rep.append(f"[rivedi] salto di livello h{prev} -> h{cur}: {label(h)}")

    for st in soup.find_all("style"):
        if st.get("id") != "a11y-dark" and re.search(r"(^|[\s,}>+~])h[1-6]\b", st.get_text()):
            rep.append("[rivedi] il CSS in <style> usa selettori h1-h6: aggiornali dopo lo spostamento")
            break

    # testo che sembra un titolo ma non e' marcato come tale
    in_heading = lambda t: any(p.name and re.fullmatch(r"h[1-6]", p.name) for p in [t, *t.parents])
    for t in soup.body.find_all(True) if soup.body else []:
        px = font_px(t)
        if px and px >= 20 and direct_text(t) and not in_heading(t):
            rep.append(f"[rivedi] possibile titolo non marcato ({px:.0f}px): {label(t)}")


def apply_dark_mode(soup, cfg, rep):
    head = soup.find("head")
    if head is None:
        rep.append("[errore] <head> mancante: dark mode non applicata")
        return

    charset = head.find("meta", attrs={"charset": True}) or head.find(
        "meta", attrs={"http-equiv": re.compile("content-type", re.I)})
    for name in ("supported-color-schemes", "color-scheme"):
        if not soup.find("meta", attrs={"name": name}):
            meta = soup.new_tag("meta", attrs={"name": name, "content": "light dark"})
            charset.insert_after(meta) if charset else head.insert(0, meta)

    for t in soup.find_all(class_=re.compile(r"^dm\d+$")):  # rilancio idempotente
        t["class"] = [c for c in t["class"] if not re.fullmatch(r"dm\d+", c)] or None
        if t["class"] is None:
            del t["class"]

    rules, seen = {}, {}
    root = soup.body or soup
    for tag in root.find_all(True):
        fg, bg = own_fg(tag), own_bg(tag)
        if not fg and not bg:
            continue
        light_fg = effective(tag, own_fg, "#000000")
        light_bg = effective(tag, own_bg, "#ffffff")
        ratio = 3.0 if is_large_text(tag) else 4.5
        d_bg = dark_bg(light_bg, cfg)
        d_fg = dark_fg(light_fg, d_bg, ratio, cfg)

        key = (d_fg, d_bg if bg else None)  # se c'e' uno sfondo fisso anche il colore del testo
        cls = rules.setdefault(key, f"dm{len(rules)}")
        tag["class"] = (tag.get("class") or []) + [cls]

        if direct_text(tag) or tag.name == "a":
            k = (light_fg, light_bg, d_fg, d_bg, ratio)
            seen.setdefault(k, [0, label(tag)])[0] += 1

    rep.append(f"[fix] dark mode: {len(rules)} regole generate")
    rep.append("")
    rep.append(f"  {'chiaro (testo/sfondo)':<26}{'ratio':>7}   {'scuro (testo/sfondo)':<26}{'ratio':>7}  min  n  esempio")
    for (lf, lb, df, db, r), (n, ex) in sorted(seen.items(), key=lambda x: contrast(x[0][0], x[0][1])):
        cl, cd = contrast(lf, lb), contrast(df, db)
        flag = "  <- CHIARO KO" if cl < r else ""
        flag += "  <- SCURO KO" if cd < r else ""
        rep.append(f"  {lf}/{lb:<15}{cl:>7.2f}   {df}/{db:<15}{cd:>7.2f}  {r:<4} {n:<2} {ex}{flag}")
    rep.append("")

    if soup.find_all("img"):
        rep.append(f"[rivedi] {len(soup.find_all('img'))} immagini: controlla loghi/PNG trasparenti su sfondo scuro")

    media, ogsc, ogsb = [], [], []
    for (f, b), cls in rules.items():
        decl = f"color: {f} !important;" + (f" background-color: {b} !important;" if b else "")
        media.append(f"    .{cls} {{ {decl} }}")
        ogsc.append(f"  [data-ogsc] .{cls} {{ color: {f} !important; }}")
        if b:
            ogsb.append(f"  [data-ogsb] .{cls} {{ background-color: {b} !important; }}")

    css = "\n".join([
        "",
        "  :root { color-scheme: light dark; supported-color-schemes: light dark; }",
        "  @media (prefers-color-scheme: dark) {",
        f"    body {{ background-color: {cfg.dark_bg} !important; color: {cfg.dark_text} !important; }}",
        *media,
        "  }",
        "  /* Outlook.com / Outlook app */",
        f"  [data-ogsc] body {{ color: {cfg.dark_text} !important; }}",
        f"  [data-ogsb] body {{ background-color: {cfg.dark_bg} !important; }}",
        *ogsc,
        *ogsb,
        "",
    ])
    old = soup.find("style", id="a11y-dark")
    if old:
        old.decompose()
    style = soup.new_tag("style", id="a11y-dark")
    style.string = css
    head.append(style)


# ----------------------------------------------------------------- main

def read_text(path):
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="latin-1")


def process(path, cfg):
    rep = []
    soup = BeautifulSoup(read_text(path), "html.parser")
    fix_base(soup, cfg, rep)
    shift_headings(soup, rep)
    apply_dark_mode(soup, cfg, rep)
    return soup, rep


def main():
    ap = argparse.ArgumentParser(description="Accessibilita' per HTML email")
    ap.add_argument("input", type=pathlib.Path, help="file .html o cartella")
    ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path("out"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--lang", default="it")
    ap.add_argument("--title", default=None)
    ap.add_argument("--dark-bg", default="#121212")
    ap.add_argument("--dark-text", default="#e6e6e6")
    ap.add_argument("--palette", type=pathlib.Path)
    cfg = ap.parse_args()

    cfg.dark_bg, cfg.dark_text = parse_color(cfg.dark_bg), parse_color(cfg.dark_text)
    pal_file, cfg.palette = cfg.palette, {}
    if pal_file:
        raw = json.loads(pal_file.read_text(encoding="utf-8"))
        cfg.palette = {parse_color(k): parse_color(v) for k, v in raw.items()}

    if cfg.input.is_dir():
        base, files = cfg.input, sorted(cfg.input.rglob("*.htm*"))
    else:
        base, files = cfg.input.parent, [cfg.input]
    if not files:
        sys.exit("Nessun file .html trovato")

    out_root = cfg.out.resolve()
    full_report = []
    for f in files:
        if out_root in f.resolve().parents:
            continue  # non riprocessare l'output
        soup, rep = process(f, cfg)
        full_report += [f"=== {f}", *rep, ""]
        if not cfg.dry_run:
            dest = cfg.out / f.relative_to(base)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(soup.decode(formatter="html"), encoding="utf-8")

    text = "\n".join(full_report)
    print(text)
    if not cfg.dry_run:
        (cfg.out / "report.txt").write_text(text, encoding="utf-8")
        print(f"Output in {cfg.out}/ (report: {cfg.out}/report.txt)")


if __name__ == "__main__":
    main()
