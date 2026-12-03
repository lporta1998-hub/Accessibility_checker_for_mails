#!/usr/bin/env python3
"""
Controllo accessibilità WCAG 2.1 AA per template email HTML.
Avvio: python check_email_a11y.py
Solo libreria standard (tkinter + html.parser), nessuna installazione:
basta tenere a11y_common.py nella stessa cartella.
"""

import re
from html.parser import HTMLParser

from a11y_common import (
    BASE_FONT_PX,
    FIRST_HEADING_LEVEL,
    GENERIC_LINK_TEXT,
    contrast,
    font_px,
    is_bold_weight,
    min_contrast,
    parse_color,
)

# PARSER (albero DOM minimo)

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
        "meta", "param", "source", "track", "wbr"}


class Node:
    __slots__ = ("tag", "attrs", "children", "parent", "line", "text")

    def __init__(self, tag, attrs=None, parent=None, line=0, text=None):
        self.tag = tag
        self.attrs = attrs or {}
        self.children = []
        self.parent = parent
        self.line = line
        self.text = text  # solo per nodi di testo (tag == "#text")

    def iter(self):
        for c in self.children:
            if c.tag != "#text":
                yield c
                yield from c.iter()

    def find_all(self, *tags):
        return [n for n in self.iter() if n.tag in tags]

    def get_text(self):
        out = []
        for c in self.children:
            out.append(c.text if c.tag == "#text" else c.get_text())
        return "".join(out)

    def own_text(self):
        return "".join(c.text for c in self.children if c.tag == "#text")

OPTIONAL_END = {"html", "head", "body", "p", "li", "dt", "dd", "tr", "td", "th",
                "thead", "tbody", "tfoot", "option", "colgroup", "caption"}

BLOCK_IN_P = {"div", "table", "ul", "ol", "dl", "blockquote", "h1", "h2", "h3",
              "h4", "h5", "h6", "form", "section", "article", "header", "footer",
              "center", "pre", "hr"}
TABLE_ROW_PARENTS = {"table", "thead", "tbody", "tfoot"}


class TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root")
        self.stack = [self.root]
        self.problems = []      # (livello, riga, messaggio)
        self.has_doctype = False

    def problem(self, level, line, msg):
        self.problems.append((level, line, msg))

    def handle_decl(self, decl):
        if decl.lower().startswith("doctype"):
            self.has_doctype = True

    def _open_tags(self):
        return [n.tag for n in self.stack[1:]]

    def _make_node(self, tag, attrs):
        line = self.getpos()[0]
        keys = [k.lower() for k, _ in attrs]
        dups = sorted({k for k in keys if keys.count(k) > 1})
        if dups:
            self.problem("ERRORE", line, f"<{tag}> con attributi duplicati: {', '.join(dups)}")
        return Node(tag, {k.lower(): (v or "") for k, v in attrs}, self.stack[-1], line)

    def _implicit_close(self, tag):
        # chiusure implicite valide: <td>a<td>b, <tr>..<tr>, <li>a<li>b, <p>a<p>b
        top = self.stack[-1].tag
        if tag in ("td", "th") and top in ("td", "th"):
            self.stack.pop()
        elif tag == "tr":
            while self.stack[-1].tag in ("td", "th", "tr") and len(self.stack) > 1:
                self.stack.pop()
        elif tag == "li" and top == "li":
            self.stack.pop()
        elif tag == "p" and top == "p":
            self.stack.pop()

    def _check_nesting(self, tag, line):
        open_tags = self._open_tags()
        parent = self.stack[-1].tag
        if tag == "a" and "a" in open_tags:
            self.problem("ERRORE", line, "<a> dentro un altro <a>: i link non possono essere annidati")
        if tag in BLOCK_IN_P and parent == "p":
            self.problem("ERRORE", line, f"<{tag}> dentro <p>: il browser chiude il <p> prima e sposta il contenuto")
        if tag == "tr" and parent not in TABLE_ROW_PARENTS:
            self.problem("ERRORE", line, f"<tr> dentro <{parent if parent != '#root' else 'documento'}>: deve stare in <table>/<tbody>")
        if tag in ("td", "th") and parent != "tr":
            self.problem("ERRORE", line, f"<{tag}> dentro <{parent if parent != '#root' else 'documento'}>: deve stare in un <tr>")
        if tag in ("thead", "tbody", "tfoot") and parent != "table":
            self.problem("ERRORE", line, f"<{tag}> fuori da <table>")
        if tag == "li" and parent not in ("ul", "ol"):
            self.problem("AVVISO", line, f"<li> dentro <{parent}>: dovrebbe stare in <ul> o <ol>")

    def handle_starttag(self, tag, attrs):
        self._implicit_close(tag)
        node = self._make_node(tag, attrs)
        self._check_nesting(tag, node.line)
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self._implicit_close(tag)
        node = self._make_node(tag, attrs)
        self._check_nesting(tag, node.line)
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        line = self.getpos()[0]
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                for n in self.stack[i + 1:]:
                    if n.tag not in OPTIONAL_END:
                        self.problem("ERRORE", n.line,
                                     f"<{n.tag}> non chiuso prima di </{tag}> (riga {line})")
                del self.stack[i:]
                return
        if tag in VOID:
            self.problem("AVVISO", line, f"</{tag}> non serve: <{tag}> non ha tag di chiusura")
        else:
            self.problem("ERRORE", line, f"</{tag}> di chiusura senza un <{tag}> aperto")

    def handle_data(self, data):
        self.stack[-1].children.append(
            Node("#text", parent=self.stack[-1], line=self.getpos()[0], text=data))

    def close(self):
        super().close()
        for n in self.stack[1:]:
            if n.tag not in OPTIONAL_END:
                self.problem("ERRORE", n.line, f"<{n.tag}> mai chiuso")


def parse(html):
    b = TreeBuilder()
    b.feed(html)
    b.close()
    return b.root, b


# UTILITÀ

def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def style_prop(node, prop):
    style = node.attrs.get("style")
    if not style:
        return None
    m = re.search(r"(?:^|;)\s*" + re.escape(prop) + r"\s*:\s*([^;]+)", style, re.I)
    return re.sub(r"!important", "", m.group(1), flags=re.I).strip() if m else None


def inherited(node, getter):
    n = node
    while n is not None and n.tag != "#root":
        v = getter(n)
        if v is not None:
            return v
        n = n.parent
    return None


def get_color(n):
    return (parse_color(style_prop(n, "color"))
            or (parse_color(n.attrs.get("color")) if n.tag in ("font", "a") else None))


def get_bg(n):
    return (parse_color(style_prop(n, "background-color"))
            or parse_color(style_prop(n, "background"))
            or parse_color(n.attrs.get("bgcolor")))


def get_font_px(node):
    """Dimensione effettiva in px: %, em e rem sono relativi al genitore."""
    chain = []
    n = node
    while n is not None and n.tag != "#root":
        chain.append(n)
        n = n.parent
    px = BASE_FONT_PX
    for n in reversed(chain):
        own = font_px(style_prop(n, "font-size"), px)
        if own is not None:
            px = own
    return px


def is_bold(n):
    w = is_bold_weight(style_prop(n, "font-weight"))
    if w is not None:
        return w
    if n.tag in ("b", "strong", "th") or re.fullmatch(r"h[1-6]", n.tag):
        return True
    return None


# CONTROLLI

def check(html):
    root, builder = parse(html)
    issues = []

    def add(level, node, wcag, msg):
        issues.append((level, node.line if node else "-", wcag, msg))

    # ---- Struttura HTML (WCAG 4.1.1 Parsing) ----
    for level, ln, msg in builder.problems:
        issues.append((level, ln, "4.1.1", msg))

    if not builder.has_doctype:
        add("AVVISO", None, "4.1.1", "Manca <!DOCTYPE html>")
    for tag in ("head", "body"):
        if not root.find_all(tag):
            add("AVVISO", None, "4.1.1", f"Manca <{tag}>")

    ids = {}
    for n in root.iter():
        i = n.attrs.get("id", "").strip()
        if i:
            ids.setdefault(i, []).append(n)
    for i, nodes in ids.items():
        for n in nodes[1:]:
            add("ERRORE", n, "4.1.1", f'id duplicato "{i}" (prima occorrenza alla riga {nodes[0].line})')

    for open_d, close_d, name in (("%%=", "=%%", "AMPscript inline"),
                                  ("%%[", "]%%", "AMPscript blocco"),
                                  ("{{", "}}", "variabili {{ }}")):
        a, b = html.count(open_d), html.count(close_d)
        if a != b:
            add("AVVISO", None, "-", f"{name}: {a} aperture '{open_d}' e {b} chiusure '{close_d}'")

    # Struttura
    html_el = next(iter(root.find_all("html")), None)
    if not html_el or not html_el.attrs.get("lang", "").strip():
        add("ERRORE", html_el, "3.1.1", '<html> senza attributo lang (es. lang="it")')

    titles = root.find_all("title")
    if not titles or not norm(titles[0].get_text()):
        add("ERRORE", None, "2.4.2", "<title> mancante o vuoto")

    metas = root.find_all("meta")
    if not any("charset" in m.attrs or m.attrs.get("http-equiv", "").lower() == "content-type"
               for m in metas):
        add("AVVISO", None, "-", 'Manca <meta charset="utf-8">')

    # Titoli
    h1 = root.find_all("h1")
    headings = root.find_all("h1", "h2", "h3", "h4", "h5", "h6")
    if not headings:
        add("AVVISO", None, "1.3.1", "Nessun titolo h1-h6: usa titoli veri invece di <td> con font grande")
    elif not h1 and int(headings[0].tag[1]) != FIRST_HEADING_LEVEL:
        add("AVVISO", headings[0], "1.3.1",
            f"Il primo titolo è <{headings[0].tag}>: in un'email l'oggetto fa da h1, "
            f"quindi il corpo parte da h{FIRST_HEADING_LEVEL}")
    for extra in h1[1:]:
        add("AVVISO", extra, "1.3.1", "Più di un <h1>")
    prev = 0
    for h in root.find_all("h1", "h2", "h3", "h4", "h5", "h6"):
        lvl = int(h.tag[1])
        if prev and lvl > prev + 1:
            add("AVVISO", h, "1.3.1", f"Salto di livello titolo: h{prev} → h{lvl}")
        prev = lvl

    # Tabelle
    for t in root.find_all("table"):
        role = t.attrs.get("role", "").lower()
        # th "propri" della tabella (non di tabelle annidate)
        own_th = []
        stack = list(t.children)
        while stack:
            n = stack.pop()
            if n.tag == "#text" or n.tag == "table":
                continue
            if n.tag == "th":
                own_th.append(n)
            stack.extend(n.children)
        if own_th:
            if role in ("presentation", "none"):
                add("ERRORE", t, "1.3.1",
                    'Tabella con <th> marcata role="presentation": se è una tabella dati togli il role')
            for th in own_th:
                if not th.attrs.get("scope"):
                    add("AVVISO", th, "1.3.1", '<th> senza scope="col" o scope="row"')
        elif role not in ("presentation", "none"):
            add("ERRORE", t, "1.3.1", 'Tabella di layout senza role="presentation"')

    # Immagini
    for img in root.find_all("img"):
        src = img.attrs.get("src", "")
        if "alt" not in img.attrs:
            add("ERRORE", img, "1.1.1", f"<img> senza alt ({src.split('/')[-1][:60]})")
        else:
            alt = img.attrs["alt"].strip()
            if re.search(r"\.(png|jpe?g|gif|webp|svg)$", alt, re.I) or \
               re.fullmatch(r"(img|image|immagine|foto|logo|banner)", alt, re.I):
                add("AVVISO", img, "1.1.1", f'alt poco significativo: "{alt}"')

    # Link
    for a in root.find_all("a"):
        href = a.attrs.get("href", "").strip()
        aria = norm(a.attrs.get("aria-label"))
        text = norm(a.get_text())
        imgs = [n for n in a.iter() if n.tag == "img"]
        img_alts = [norm(i.attrs.get("alt")) for i in imgs if norm(i.attrs.get("alt"))]
        name = aria or norm(" ".join([text] + img_alts))

        if not href or href == "#" or href.lower().startswith("javascript:"):
            add("ERRORE", a, "2.4.4", f'Link con href non valido: "{href}"')

        if not name:
            if imgs and not text:
                add("ERRORE", a, "2.4.4",
                    "Link con sola immagine e alt vuoto/mancante: metti un alt che descriva la destinazione")
            else:
                add("ERRORE", a, "2.4.4", "Link senza nome accessibile (nessun testo, alt o aria-label)")
        elif not aria and name.lower() in GENERIC_LINK_TEXT:
            add("AVVISO", a, "2.4.4", f'Testo link generico: "{name}" → testo più descrittivo o aria-label')

        if aria and text:
            if text.lower() not in aria.lower():
                add("ERRORE", a, "2.5.3", f'aria-label "{aria}" non contiene il testo visibile "{text}"')
            elif aria.lower() == text.lower():
                add("INFO", a, "-", f'aria-label identico al testo visibile ("{text}"): superfluo')

        if a.attrs.get("target", "").lower() == "_blank":
            rel = a.attrs.get("rel", "").lower().split()
            if "noopener" not in rel or "noreferrer" not in rel:
                add("AVVISO", a, "-", 'target="_blank" senza rel="noopener noreferrer"')

    # Contrasto (colori inline / bgcolor)
    seen = set()
    for n in root.iter():
        if n.tag in ("style", "script", "head", "title"):
            continue
        if not norm(n.own_text()):
            continue
        fg = inherited(n, get_color) or "#000000"
        bg = inherited(n, get_bg) or "#ffffff"
        px = get_font_px(n)
        bold = inherited(n, is_bold) or False
        minimum = min_contrast(px, bold)
        ratio = contrast(fg, bg)
        if ratio < minimum:
            key = (n.line, fg, bg)
            if key in seen:
                continue
            seen.add(key)
            sample = norm(n.get_text())[:40]
            add("ERRORE", n, "1.4.3",
                f'Contrasto {ratio:.2f}:1 < {minimum:g}:1 (testo {fg} su {bg}, '
                f'{round(px)}px{" bold" if bold else ""}) "{sample}"')

    # Altezze fisse su elementi con testo
    for n in root.find_all("td", "div", "p"):
        h = style_prop(n, "height") or n.attrs.get("height")
        try:
            hv = float(re.match(r"[\d.]+", h).group()) if h else 0
        except AttributeError:
            hv = 0
        if hv > 0 and len(norm(n.get_text())) > 20:
            add("AVVISO", n, "1.4.12",
                f"Altezza fissa ({h}) su elemento con testo: può tagliare il testo con spaziatura aumentata")

    # Larghezze fisse senza media query
    css = " ".join(s.get_text() for s in root.find_all("style"))
    if not re.search(r"@media[^{]*max-width", css, re.I):
        for t in root.find_all("table"):
            w = t.attrs.get("width") or style_prop(t, "width") or ""
            m = re.match(r"(\d+)", w)
            if m and "%" not in w and int(m.group(1)) > 320:
                add("AVVISO", t, "1.4.10",
                    "Tabelle a larghezza fissa > 320px e nessuna @media max-width: verifica il reflow su mobile")
                break

    order = {"ERRORE": 0, "AVVISO": 1, "INFO": 2}
    issues.sort(key=lambda i: (order[i[0]], i[1] if isinstance(i[1], int) else 0))
    return issues


# INTERFACCIA

class App:
    def __init__(self, master):
        import tkinter as tk
        from tkinter import font as tkfont, scrolledtext

        bold = tkfont.nametofont("TkDefaultFont").copy()
        bold.configure(weight="bold")
        mono = tkfont.nametofont("TkFixedFont")
        mono_bold = mono.copy()
        mono_bold.configure(weight="bold")
        self.master = master
        master.title("Controllo accessibilità email – WCAG 2.1 AA")
        master.geometry("1000x750")
        master.minsize(700, 500)

        tk.Label(master, text="Incolla qui l'HTML del template:", anchor="w",
                 font=bold).pack(fill="x", padx=10, pady=(10, 2))
        self.input = scrolledtext.ScrolledText(master, height=16, wrap="none",
                                               font=mono, undo=True)
        self.input.pack(fill="both", expand=True, padx=10)

        bar = tk.Frame(master)
        bar.pack(fill="x", padx=10, pady=8)
        self.btn_check = tk.Button(bar, text="Controlla", width=14, command=self.run_check,
                                   bg="#1f6feb", fg="white", activebackground="#1a5fd0")
        self.btn_check.pack(side="left")
        tk.Button(bar, text="Ricomincia", width=14, command=self.restart).pack(side="left", padx=6)
        tk.Button(bar, text="Chiudi", width=14, command=master.destroy).pack(side="right")
        self.summary = tk.Label(bar, text="", font=bold)
        self.summary.pack(side="left", padx=12)

        tk.Label(master, text="Risultati:", anchor="w",
                 font=bold).pack(fill="x", padx=10)
        self.output = scrolledtext.ScrolledText(master, height=14, wrap="word",
                                                font=mono, state="disabled")
        self.output.pack(fill="both", expand=True, padx=10, pady=(2, 10))
        self.output.tag_config("ERRORE", foreground="#c62828")
        self.output.tag_config("AVVISO", foreground="#b26a00")
        self.output.tag_config("INFO", foreground="#1565c0")
        self.output.tag_config("OK", foreground="#2e7d32", font=mono_bold)
        self.output.tag_config("NOTE", foreground="#666666")

        master.bind("<Control-Return>", lambda e: self.run_check())
        self.input.focus_set()

    def write(self, text, tag=None):
        self.output.configure(state="normal")
        self.output.insert("end", text, tag)
        self.output.configure(state="disabled")

    def clear_output(self):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.configure(state="disabled")

    def run_check(self):
        html = self.input.get("1.0", "end").strip()
        self.clear_output()
        if not html:
            self.summary.config(text="Nessun HTML da controllare", fg="#b26a00")
            return
        try:
            issues = check(html)
        except Exception as ex:  # HTML molto malformato
            self.summary.config(text="Errore durante l'analisi", fg="#c62828")
            self.write(f"Impossibile analizzare l'HTML: {ex}\n", "ERRORE")
            return

        e = sum(1 for i in issues if i[0] == "ERRORE")
        w = sum(1 for i in issues if i[0] == "AVVISO")
        self.summary.config(text=f"{e} errori · {w} avvisi",
                            fg="#c62828" if e else ("#b26a00" if w else "#2e7d32"))
        if not issues:
            self.write("Nessun problema trovato dai controlli automatici.\n", "OK")
        for level, line, wcag, msg in issues:
            self.write(f"[{level}] riga {str(line):<5} WCAG {wcag:<7} {msg}\n", level)
        self.write("\nControlli automatici: verifica comunque a mano il senso degli alt, "
                   "l'ordine di lettura su mobile, il test con screen reader e la dark mode.\n", "NOTE")

    def restart(self):
        self.input.delete("1.0", "end")
        self.clear_output()
        self.summary.config(text="")
        self.input.focus_set()


if __name__ == "__main__":
    import tkinter as tk

    root = tk.Tk()
    App(root)
    root.mainloop()