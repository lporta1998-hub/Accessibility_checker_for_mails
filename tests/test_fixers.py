from pathlib import Path

import accessibility_checker
import assegna_alt
import assegna_lang
import assegna_tabella
import assegna_titolo
from check_email_a11y import check

MSO_HEAD = ('<html><head><!--[if mso]><style>td{font-family:Arial}</style><![endif]-->'
            '<style>p{margin:0}</style></head><body>{}</body></html>')


def write(tmp_path, name, text, newline="\n"):
    path = tmp_path / "in" / name
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(text.replace("\n", newline).encode("utf-8"))
    return path


def out(tmp_path, name):
    return (tmp_path / "out" / name).read_text(encoding="utf-8")


def test_title_goes_after_head_not_inside_the_outlook_block(tmp_path):
    write(tmp_path, "a.html", MSO_HEAD.replace("{}", "<p>x</p>"))
    assegna_titolo.main([str(tmp_path / "in"), "--out", str(tmp_path / "out"), "--title", "Offerta"])
    result = out(tmp_path, "a.html")
    assert "<head><title>Offerta</title><!--[if mso]>" in result


def test_data_tables_keep_their_meaning(tmp_path):
    body = ('<table><tr><td><table><tr><th scope="col">Prezzo</th></tr><tr><td>10</td></tr></table>'
            '</td></tr></table>')
    write(tmp_path, "a.html", MSO_HEAD.replace("{}", body))
    assegna_tabella.main([str(tmp_path / "in"), "--out", str(tmp_path / "out")])
    result = out(tmp_path, "a.html")
    assert result.count('role="presentation"') == 1
    assert result.startswith('<html><head>') and '<table role="presentation"><tr><td><table><tr><th' in result


def test_alt_is_reported_not_hidden_by_default(tmp_path):
    write(tmp_path, "a.html", '<html><body><IMG SRC="logo.png"></body></html>')
    counts = assegna_alt.main([str(tmp_path / "in"), "--out", str(tmp_path / "out")])
    assert "1 immagini senza alt da descrivere" in counts
    assert not (tmp_path / "out").exists()


def test_decorative_alt_keeps_tag_case_and_skips_outlook_blocks(tmp_path):
    html = '<html><body><!--[if mso]><img src="vml.png"><![endif]--><IMG SRC="line.png"></body></html>'
    write(tmp_path, "a.html", html)
    assegna_alt.main([str(tmp_path / "in"), "--out", str(tmp_path / "out"), "--decorative"])
    result = out(tmp_path, "a.html")
    assert '<IMG alt="" SRC="line.png">' in result
    assert '<img src="vml.png">' in result


def test_in_place_keeps_a_backup(tmp_path):
    path = write(tmp_path, "a.html", "<HTML><body></body></HTML>")
    assegna_lang.main([str(path), "--in-place", "--lang", "en"])
    assert path.read_text(encoding="utf-8").startswith('<HTML lang="en">')
    assert Path(str(path) + ".bak").read_text(encoding="utf-8") == "<HTML><body></body></HTML>"


def test_fixer_keeps_line_endings_and_accents(tmp_path):
    html = ('<!DOCTYPE html>\n<html>\n<head>\n<meta charset="utf-8">\n</head>\n'
            '<body>\n<h1>Perché sì</h1>\n</body>\n</html>\n')
    write(tmp_path, "a.html", html, newline="\r\n")
    accessibility_checker.main([str(tmp_path / "in"), "--out", str(tmp_path / "out"), "--title", "Oggetto"])
    raw = (tmp_path / "out" / "a.html").read_bytes().decode("utf-8")
    assert "\r\n" in raw and "\n" not in raw.replace("\r\n", "")
    assert raw.startswith("<!DOCTYPE html>\r\n<html")
    assert "Perché sì" in raw
    assert "<meta charset=\"utf-8\">" in raw


def test_fixer_output_passes_the_heading_check(tmp_path):
    html = ('<!DOCTYPE html><html><head><meta charset="utf-8"></head>'
            '<body><h1>Offerta</h1><h2>Dettagli</h2></body></html>')
    write(tmp_path, "a.html", html)
    accessibility_checker.main([str(tmp_path / "in"), "--out", str(tmp_path / "out"), "--title", "Oggetto"])
    found = check(out(tmp_path, "a.html"))
    assert not [i for i in found if i[2] == "1.3.1" and ("h1" in i[3].lower() or "primo titolo" in i[3])]


def test_fixer_lists_missing_alt_instead_of_hiding_the_image(tmp_path):
    html = '<!DOCTYPE html><html><head><meta charset="utf-8"></head><body><img src="logo.png"></body></html>'
    write(tmp_path, "a.html", html)
    accessibility_checker.main([str(tmp_path / "in"), "--out", str(tmp_path / "out"), "--title", "T"])
    assert '<img src="logo.png">' in out(tmp_path, "a.html")
    assert "img senza alt" in out(tmp_path, "report.txt")


def test_fixer_adds_empty_alt_only_when_asked(tmp_path):
    html = '<!DOCTYPE html><html><head><meta charset="utf-8"></head><body><img src="line.png"></body></html>'
    write(tmp_path, "a.html", html)
    accessibility_checker.main([str(tmp_path / "in"), "--out", str(tmp_path / "out"), "--title", "T",
                                "--decorative-alt"])
    assert '<img alt="" src="line.png">' in out(tmp_path, "a.html")
