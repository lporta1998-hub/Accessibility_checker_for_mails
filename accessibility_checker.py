#!/usr/bin/env python3
"""
accessibility_checker.py - Accessibilita' per HTML email.

Cosa fa:
  1. Titoli: sposta la gerarchia perche' il primo livello sia H2 (H1 = oggetto email).
  2. Dark mode: aggiunge meta color-scheme e genera CSS dark con contrasto WCAG verificato
     (prefers-color-scheme + selettori [data-ogsc]/[data-ogsb] per Outlook.com/app).
  3. Base: lang, title, role="presentation" sulle tabelle di layout. Le immagini
     senza alt vengono solo segnalate: cosa debbano dire lo decide una persona
     (con --decorative-alt ricevono alt="", solo se sono tutte decorative).
  4. Report: contrasto tema chiaro/scuro e punti da rivedere a mano.

Gli originali NON vengono toccati: l'output va in una cartella separata,
con la stessa codifica e gli stessi fine riga dell'originale.

Uso:
  python accessibility_checker.py email.html            -> out/email.html
  python accessibility_checker.py cartella/ --out fixed
  python accessibility_checker.py email.html --dry-run  (solo report)

Opzioni:
  --lang it                  lingua da impostare su <html>
  --title "Testo"            <title> se mancante (di solito = oggetto email)
  --dark-bg "#121212"        sfondo scuro di base
  --dark-text "#E6E6E6"      testo scuro di base
  --palette palette.json     mappa forzata colore chiaro -> scuro, es. {"#0055cc": "#8ab4f8"}
  --decorative-alt           aggiunge alt="" alle immagini senza alt (solo se decorative)

Requisiti: pip install -r requirements.txt
"""
import argparse
import colorsys
import json
import pathlib
import re
import sys

from bs4 import BeautifulSoup, Comment, NavigableString
from bs4.dammit import EntitySubstitution
from bs4.formatter import HTMLFormatter

from a11y_common import (
    BASE_FONT_PX,
    FIRST_HEADING_LEVEL,
    contrast,
    font_px as css_font_px,
    is_bold_weight,
    is_large_text as wcag_large,
    link_findings,
    luminance,
    min_contrast,
    parse_color,
    html_files,
    read_html,
    style_dict as parse_style,
    write_html,
)

# Scrive l'HTML com'era: niente entita' per le lettere accentate, niente "<meta/>".
KEEP_AS_IS = HTMLFormatter(entity_substitution=EntitySubstitution.substitute_xml,
                           void_element_close_prefix=None)

# ----------------------------------------------------------------- colori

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
    return parse_style(tag.get("style"))


def own_fg(tag):
    c = parse_color(style_dict(tag).get("color"))
    if not c and tag.name == "font":
        c = parse_color(tag.get("color"))
    return c


def own_bg(tag):
    st = style_dict(tag)
    return (parse_color(st.get("background-color"))
            or parse_color(st.get("background"))
            or parse_color(tag.get("bgcolor")))


def effective(tag, getter, default):
    for t in [tag, *tag.parents]:
        c = getter(t)
        if c:
            return c
    return default


def font_px(tag):
    """Dimensione effettiva in px: %, em e rem sono relativi al genitore."""
    chain = [t for t in [tag, *tag.parents] if t.name and t.name != "[document]"]
    px = BASE_FONT_PX
    for t in reversed(chain):
        own = css_font_px(style_dict(t).get("font-size"), px)
        if own is not None:
            px = own
    return px


def own_font_px(tag):
    """La dimensione scritta sul tag stesso, se c'e'."""
    v = style_dict(tag).get("font-size")
    return font_px(tag) if v and css_font_px(v) is not None else None


def is_bold(tag):
    for t in [tag, *tag.parents]:
        if not t.name:
            continue
        w = is_bold_weight(style_dict(t).get("font-weight"))
        if w is not None:
            return w
        if t.name in ("b", "strong", "th") or re.fullmatch(r"h[1-6]", t.name):
            return True
    return False


def is_large_text(tag):
    """WCAG: testo grande = >=24px, oppure >=18.66px in grassetto."""
    return wcag_large(font_px(tag), is_bold(tag))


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
            if cfg.decorative_alt:
                img["alt"] = ""
                rep.append(f"[rivedi] img senza alt -> alt=\"\" (--decorative-alt): {src[:60]}")
            else:
                rep.append(f"[rivedi] img senza alt: scrivi cosa mostra, o alt=\"\" se è decorativa: {src[:60]}")
        elif img["alt"] and re.search(r"\.(png|jpe?g|gif|svg|webp)$", img["alt"], re.I):
            rep.append(f"[rivedi] alt sembra un nome file: \"{img['alt']}\"")

    for table in soup.find_all("table"):
        if table.find("th") or table.has_attr("role"):
            continue
        table["role"] = "presentation"
    n = len(soup.find_all("table", attrs={"role": "presentation"}))
    if n:
        rep.append(f"[fix] role=\"presentation\" su {n} tabelle di layout")

    # Link: nome accessibile calcolato in a11y_common, come negli altri script.
    # Unica correzione automatica: togliere un aria-label identico al testo
    # visibile (il nome letto resta lo stesso). Testi e aria-label descrittivi
    # li sceglie una persona: qui vengono solo segnalati.
    removed = 0
    for a in soup.find_all("a"):
        href = a.get("href", "")[:60]
        for f in link_findings(a):
            if f.code == "redundant-aria-label":
                del a["aria-label"]
                removed += 1
            else:
                rep.append(f"[rivedi] {f.message}: {href}")
    if removed:
        rep.append(f"[fix] aria-label identico al testo del link rimosso da {removed} link (ridondante)")


def shift_headings(soup, rep, target=FIRST_HEADING_LEVEL):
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
        px = own_font_px(t)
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
        ratio = min_contrast(font_px(tag), is_bold(tag))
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

def process(path, cfg):
    rep = []
    text, enc, newline = read_html(path)
    if enc != "utf-8":
        rep.append(f"[info] file letto come {enc}: l'output resta in {enc}")
    soup = BeautifulSoup(text, "html.parser")
    fix_base(soup, cfg, rep)
    shift_headings(soup, rep)
    apply_dark_mode(soup, cfg, rep)
    return soup, rep, enc, newline


def main(argv=None):
    ap = argparse.ArgumentParser(description="Accessibilita' per HTML email")
    ap.add_argument("input", type=pathlib.Path, help="file .html o cartella")
    ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path("out"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--lang", default="it")
    ap.add_argument("--title", default=None)
    ap.add_argument("--dark-bg", default="#121212")
    ap.add_argument("--dark-text", default="#e6e6e6")
    ap.add_argument("--palette", type=pathlib.Path)
    ap.add_argument("--decorative-alt", action="store_true",
                    help='aggiunge alt="" alle immagini senza alt (usalo solo se sono decorative)')
    cfg = ap.parse_args(argv)

    cfg.dark_bg, cfg.dark_text = parse_color(cfg.dark_bg), parse_color(cfg.dark_text)
    pal_file, cfg.palette = cfg.palette, {}
    if pal_file:
        raw = json.loads(pal_file.read_text(encoding="utf-8"))
        cfg.palette = {parse_color(k): parse_color(v) for k, v in raw.items()}

    base = cfg.input if cfg.input.is_dir() else cfg.input.parent
    files = html_files(cfg.input)
    if not files:
        sys.exit("Nessun file .html trovato")

    out_root = cfg.out.resolve()
    full_report = []
    for f in files:
        if out_root in f.resolve().parents:
            continue  # non riprocessare l'output
        soup, rep, enc, newline = process(f, cfg)
        full_report += [f"=== {f}", *rep, ""]
        if not cfg.dry_run:
            dest = cfg.out / f.relative_to(base)
            html = soup.decode(formatter=KEEP_AS_IS).replace("\r\n", "\n")
            # Beautiful Soup adds its own newline after the doctype: drop it
            html = re.sub(r"^(\s*<!DOCTYPE[^>]*>)\n", r"\1", html, count=1, flags=re.I)
            write_html(dest, html.replace("\n", newline), enc)

    text = "\n".join(full_report)
    print(text)
    if not cfg.dry_run:
        write_html(cfg.out / "report.txt", text)
        print(f"Output in {cfg.out}/ (report: {cfg.out}/report.txt)")


if __name__ == "__main__":
    main()
