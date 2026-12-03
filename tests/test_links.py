"""How every tool judges a link's accessible name (WCAG 2.4.4 and 2.5.3)."""
import pytest
from bs4 import BeautifulSoup

import accessibility_checker
import wcag_zip_scanner as scanner
from a11y_common import is_generic_link_text, link_findings, link_name, suggest_link_name
from check_email_a11y import check, parse

PAGE = ('<!DOCTYPE html><html lang="it"><head><meta charset="utf-8"><title>T</title>'
        '<meta name="color-scheme" content="light dark"></head><body>{}</body></html>')

FATTURA = ('<p>Per avere tutte le informazioni sulle voci presenti in fattura, visita la '
           '<a href="https://example.com/fattura">pagina dedicata</a>.</p>')


def soup_link(body):
    return BeautifulSoup(PAGE.format(body), "html.parser").find("a")


def node_link(body):
    root, _ = parse(PAGE.format(body))
    return root.find_all("a")[0]


def codes(body):
    """Finding codes from both trees; they must always agree."""
    from_soup = sorted(f.code for f in link_findings(soup_link(body)))
    from_nodes = sorted(f.code for f in link_findings(node_link(body)))
    assert from_soup == from_nodes
    return from_soup


def link_issues(html):
    return [i for i in check(html) if i[2] in ("2.4.4", "2.5.3", "-") and "target" not in i[3]]


def scan_issues(tmp_path, body):
    (tmp_path / "a.html").write_text(PAGE.format(body), encoding="utf-8")
    scan = scanner.Scan()
    scan.scan(tmp_path)
    return scan.issues


# ------------------------------------------------------------ the real case

def test_pagina_dedicata_has_a_name_and_is_only_flagged_as_vague():
    for a in (soup_link(FATTURA), node_link(FATTURA)):
        ln = link_name(a)
        assert ln.name == "pagina dedicata"
        assert ln.source == "contenuto"
    assert codes(FATTURA) == ["generic-text"]


def test_pagina_dedicata_in_every_tool(tmp_path):
    found = link_issues(PAGE.format(FATTURA))
    assert len(found) == 1
    level, _, wcag, msg = found[0]
    assert (level, wcag) == ("AVVISO", "2.4.4")
    assert "senza nome" not in msg
    assert "contesto" in msg
    assert "visita la pagina dedicata" in msg  # the sentence, so a reviewer can judge it

    issues = scan_issues(tmp_path, FATTURA)
    assert not [i for i in issues if "without accessible name" in i["Issue"]]
    generic = [i for i in issues if i["Issue"].startswith("Generic link text")]
    assert len(generic) == 1 and generic[0]["Severity"] == "WARNING"
    assert "voci presenti in fattura" in generic[0]["Evidence"]


def test_descriptive_text_or_aria_label_is_not_flagged():
    assert codes('<p><a href="/f">informazioni sulle voci presenti in fattura</a></p>') == []
    assert codes('<p><a href="/f" aria-label="Pagina dedicata alle voci presenti in fattura">'
                 'pagina dedicata</a></p>') == []


# ------------------------------------------------------------ name computation

def test_text_in_nested_inline_elements():
    body = ('<a href="/f"><span style="color:#0055cc"><font color="#0055cc"><strong>Voci'
            '</strong>&nbsp;in&nbsp;fattura</font></span></a>')
    for a in (soup_link(body), node_link(body)):
        assert link_name(a).name == "Voci in fattura"
    assert codes(body) == []


def test_outlook_conditional_comments_do_not_hide_the_name():
    body = ('<a href="/f"><!--[if mso]><i>&nbsp;</i><![endif]--><span>Voci in fattura</span>'
            '<!--[if mso]><i>&nbsp;</i><![endif]--></a>')
    for a in (soup_link(body), node_link(body)):
        assert link_name(a).name == "Voci in fattura"


def test_image_with_alt_gives_the_name():
    body = '<a href="/f"><img src="b.png" alt="Scarica la fattura di marzo"></a>'
    for a in (soup_link(body), node_link(body)):
        assert link_name(a).name == "Scarica la fattura di marzo"
    assert codes(body) == []


def test_image_without_alt_is_a_missing_name():
    for body in ('<a href="/f"><img src="b.png"></a>', '<a href="/f"><img src="b.png" alt=""></a>'):
        assert codes(body) == ["missing-name"]
        found = link_issues(PAGE.format(body))
        assert [i for i in found if i[0] == "ERRORE" and "sola immagine" in i[3]]


def test_aria_labelledby_resolves_ids():
    body = ('<p id="t1">Fattura</p><p id="t2">di marzo</p>'
            '<a href="/f" aria-labelledby="t1 t2"><img src="b.png" alt=""></a>')
    for a in (soup_link(body), node_link(body)):
        ln = link_name(a)
        assert (ln.name, ln.source) == ("Fattura di marzo", "aria-labelledby")
    assert codes(body) == []


def test_title_is_the_last_resort():
    body = '<a href="/f" title="Fattura di marzo"><img src="b.png" alt=""></a>'
    assert link_name(soup_link(body)).source == "title"
    assert codes(body) == []


def test_redundant_aria_label_is_a_notice():
    body = '<a href="/f" aria-label="Voci  in FATTURA">Voci in fattura</a>'
    assert codes(body) == ["redundant-aria-label"]
    found = link_issues(PAGE.format(body))
    assert [i for i in found if i[0] == "INFO" and "ridondante" in i[3]]


def test_aria_label_without_the_visible_text_breaks_label_in_name():
    body = '<a href="/f" aria-label="Dettaglio dei costi">Voci in fattura</a>'
    assert codes(body) == ["label-not-in-name"]
    found = link_issues(PAGE.format(body))
    assert [i for i in found if i[0] == "AVVISO" and i[2] == "2.5.3"]


@pytest.mark.parametrize("body", [
    '<a href="/f"></a>',
    '<a href="/f">   &nbsp; </a>',
    '<a href="/f" aria-label="  ">&#8203;</a>',
    '<a href="/f"><span aria-hidden="true">Fattura</span></a>',
])
def test_empty_link_is_a_missing_name(body, tmp_path):
    assert codes(body) == ["missing-name"]
    assert [i for i in scan_issues(tmp_path, body) if i["Issue"] == "Link without accessible name"]


def test_anchor_without_href_is_not_a_link():
    assert codes('<a name="top"></a>') == []


@pytest.mark.parametrize("text, generic", [
    ("Clicca qui", True), ("pagina dedicata", True), ("Scopri di più »", True),
    ("leggi tutto", True), ("click here", True), ("More", True), ("»", True),
    ("Scopri le offerte di primavera", False),
])
def test_generic_link_text(text, generic):
    assert is_generic_link_text(text) is generic


# ------------------------------------------------------------ fixer

def test_fixer_removes_only_identical_aria_labels(tmp_path):
    body = ('<p><a href="/a" aria-label="Voci in fattura">Voci in fattura</a> '
            '<a href="/b" aria-label="Pagina dedicata alle voci in fattura">pagina dedicata</a></p>')
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "a.html").write_text(PAGE.format(body), encoding="utf-8")
    accessibility_checker.main([str(tmp_path / "in"), "--out", str(tmp_path / "out")])
    result = (tmp_path / "out" / "a.html").read_text(encoding="utf-8")
    assert '<a href="/a">Voci in fattura</a>' in result
    assert 'aria-label="Pagina dedicata alle voci in fattura"' in result
    assert result.count("aria-label") == 1
    report = (tmp_path / "out" / "report.txt").read_text(encoding="utf-8")
    assert "aria-label identico al testo del link rimosso da 1 link" in report


def test_fixer_never_writes_aria_labels(tmp_path):
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "a.html").write_text(PAGE.format(FATTURA + '<a href="/x"></a>'), encoding="utf-8")
    accessibility_checker.main([str(tmp_path / "in"), "--out", str(tmp_path / "out")])
    result = (tmp_path / "out" / "a.html").read_text(encoding="utf-8")
    assert "aria-label" not in result
    assert ">pagina dedicata</a>" in result
    report = (tmp_path / "out" / "report.txt").read_text(encoding="utf-8")
    assert "Testo link generico \"pagina dedicata\"" in report
    assert "Link senza nome accessibile" in report


# ------------------------------------------------------------ suggested names (report only)

# An unrelated heading elsewhere in the email must never be picked up.
EMAIL = ('<table role="presentation"><tr><td><h2>Newsletter di marzo</h2></td></tr>'
         '<tr>{}</tr></table>')

SUGGESTIONS = [
    ('<td><p>Consulta il regolamento dell\'iniziativa: <a href="/r">Clicca qui</a>.</p></td>',
     "Regolamento dell'iniziativa", "sentence"),
    ('<td><table role="presentation"><tr><td><p style="font-size:20px"><strong>Offerta Fibra Business'
     '</strong></p><p>Fino a 2,5 Gbit/s per la tua azienda.</p></td></tr>'
     '<tr><td><a href="/f">Scopri di più</a></td></tr></table></td>',
     "Offerta Fibra Business", "card"),
    ('<td><img src="m.jpg" alt=""><h3>Nuova apertura sede di Milano</h3>'
     '<p>Dal 3 marzo ci trovi in via Roma 1.</p><p><a href="/m">Leggi tutto</a></p></td>',
     "Nuova apertura sede di Milano", "heading"),
    ('<td>' + FATTURA + '</td>',
     "Informazioni sulle voci presenti in fattura", "sentence"),
]


def generic_finding(a):
    found = [f for f in link_findings(a) if f.code == "generic-text"]
    assert len(found) == 1
    return found[0]


@pytest.mark.parametrize("cell, name, source", SUGGESTIONS)
def test_suggested_name_comes_from_the_links_own_context(cell, name, source):
    body = EMAIL.format(cell)
    for a in (soup_link(body), node_link(body)):
        assert suggest_link_name(a) == (name, source)
        f = generic_finding(a)
        assert (f.suggestion, f.source) == (name, source)
        assert f'"{name}"' in f.message and "da verificare" in f.message


def test_suggestion_sources_are_named_in_every_tool(tmp_path):
    body = EMAIL.format(SUGGESTIONS[1][0])
    found = [i for i in link_issues(PAGE.format(body)) if "generico" in i[3]]
    assert 'dal titolo della card, da verificare): "Offerta Fibra Business"' in found[0][3]
    generic = [i for i in scan_issues(tmp_path, body) if i["Issue"].startswith("Generic link text")]
    assert 'suggested name (from the card title): "Offerta Fibra Business"' in generic[0]["Evidence"]


@pytest.mark.parametrize("cell", [
    '<td><p>Grazie per averci scelto.</p><p><a href="/x">Clicca qui</a></p></td>',
    '<td><a href="/x">Clicca qui</a></td>',
    '<td><p>Visita la <a href="/x">pagina dedicata</a>.</p></td>',
])
def test_no_reliable_context_gives_the_neutral_recommendation(cell, tmp_path):
    body = EMAIL.format(cell)
    for a in (soup_link(body), node_link(body)):
        assert suggest_link_name(a) == ("", "")
        f = generic_finding(a)
        assert "Il nome accessibile dovrebbe descrivere la destinazione o lo scopo del link" in f.message
    generic = [i for i in scan_issues(tmp_path, body) if i["Issue"].startswith("Generic link text")]
    assert "Replace generic link text with a description of the destination page." in generic[0]["Evidence"]


def test_descriptive_link_text_gets_no_finding():
    body = EMAIL.format('<td><h3>Offerta Fibra Business</h3><p><a href="/f">Scopri l\'offerta Fibra Business</a></p></td>')
    assert codes(body) == []


def test_generic_text_with_descriptive_aria_label_containing_it_is_not_generic():
    body = EMAIL.format('<td><p>Consulta il regolamento: <a href="/r" '
                        'aria-label="Clicca qui per il regolamento dell\'iniziativa">Clicca qui</a></p></td>')
    assert codes(body) == []


def test_suggestions_are_never_written_by_the_fixer(tmp_path):
    (tmp_path / "in").mkdir()
    body = EMAIL.format("".join(cell for cell, _, _ in SUGGESTIONS))
    (tmp_path / "in" / "a.html").write_text(PAGE.format(body), encoding="utf-8")
    accessibility_checker.main([str(tmp_path / "in"), "--out", str(tmp_path / "out")])
    result = (tmp_path / "out" / "a.html").read_text(encoding="utf-8")
    assert "aria-label" not in result
    for text in ("Clicca qui</a>", "Scopri di più</a>", "Leggi tutto</a>", "pagina dedicata</a>"):
        assert text in result
    report = (tmp_path / "out" / "report.txt").read_text(encoding="utf-8")
    assert 'Nome suggerito (dal titolo vicino, da verificare): "Nuova apertura sede di Milano"' in report


def test_card_table_nested_among_other_content():
    cell = ('<td><p>Altre notizie</p><a href="/n">Notizie</a><a href="/o">Offerte</a><a href="/c">Contatti</a>'
            '<table role="presentation"><tr><td><b>Offerta Fibra Business</b></td></tr>'
            '<tr><td><a href="/f">Scopri di più</a></td></tr></table></td>')
    body = EMAIL.format(cell)
    links = [BeautifulSoup(PAGE.format(body), "html.parser").find_all("a")[-1],
             parse(PAGE.format(body))[0].find_all("a")[-1]]
    for a in links:
        assert suggest_link_name(a) == ("Offerta Fibra Business", "card")
