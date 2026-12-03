import io
import zipfile

import wcag_zip_scanner as scanner

PAGE = """<!DOCTYPE html><html lang="it"><head><title>T</title>
<meta name="color-scheme" content="light dark"></head><body>{}</body></html>"""


def run(tmp_path):
    scan = scanner.Scan()
    scan.scan(tmp_path)
    return scan


def issues(scan, text):
    return [i for i in scan.issues if text in i["Issue"]]


def zip_bytes(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def test_loose_html_files_are_checked(tmp_path):
    (tmp_path / "a.html").write_text(PAGE.format('<img src="x.png">'), encoding="utf-8")
    scan = run(tmp_path)
    assert scan.html_scanned == 1
    assert issues(scan, "Image missing alt")


def test_background_color_is_not_read_as_text_color(tmp_path):
    body = '<p style="background-color:#000000;color:#ffffff">Readable</p>'
    (tmp_path / "a.html").write_text(PAGE.format(body), encoding="utf-8")
    assert not issues(run(tmp_path), "Low contrast")


def test_large_text_needs_only_three_to_one(tmp_path):
    # #949494 on white is about 3.03:1: fails for body text, passes for large text
    body = ('<p style="color:#949494;font-size:24px">Large</p>'
            '<p style="color:#949494">Small</p>')
    (tmp_path / "a.html").write_text(PAGE.format(body), encoding="utf-8")
    found = issues(run(tmp_path), "Low contrast")
    assert len(found) == 1
    assert "16px" in found[0]["Evidence"]


def test_inherited_background_is_used(tmp_path):
    body = '<td bgcolor="#ffffff"><span style="color:#cccccc">Pale</span></td>'
    (tmp_path / "a.html").write_text(PAGE.format(body), encoding="utf-8")
    assert issues(run(tmp_path), "Low contrast")


def test_corrupt_zip_does_not_stop_the_run(tmp_path):
    (tmp_path / "broken.zip").write_bytes(b"not a zip")
    (tmp_path / "ok.zip").write_bytes(zip_bytes({"a.html": PAGE.format("<p>Hi</p>")}))
    scan = run(tmp_path)
    assert issues(scan, "Corrupt or unreadable ZIP")
    assert scan.html_scanned == 1


def test_nested_zips_are_opened_and_counted(tmp_path):
    inner = zip_bytes({"inner.html": PAGE.format('<img src="x.png">')})
    (tmp_path / "outer.zip").write_bytes(zip_bytes({"inner.zip": inner}))
    scan = run(tmp_path)
    assert scan.zip_scanned == 2
    assert scan.html_scanned == 1
    assert "outer.zip -> inner.zip -> inner.html" in issues(scan, "Image missing alt")[0]["Location"]


def test_dark_mode_media_query_without_space(tmp_path):
    page = ('<html lang="it"><head><title>T</title><style>@media (prefers-color-scheme:dark)'
            '{body{color:#fff}}</style></head><body></body></html>')
    (tmp_path / "a.html").write_text(page, encoding="utf-8")
    assert not issues(run(tmp_path), "Dark Mode")


def test_windows_1252_file_is_read_not_dropped(tmp_path):
    page = PAGE.format('<a href="/x">Perché</a>').replace("<title>T</title>", "<title>T</title>")
    (tmp_path / "a.html").write_bytes(page.encode("cp1252"))
    scan = run(tmp_path)
    assert issues(scan, "Not UTF-8")
    assert scan.html_scanned == 1


def test_command_line_writes_the_report(tmp_path):
    (tmp_path / "a.html").write_text(PAGE.format('<a href="/x">clicca qui</a>'), encoding="utf-8")
    out = tmp_path / "report.csv"
    scanner.main([str(tmp_path), "--out", str(out)])
    assert "Generic accessible name" in out.read_text(encoding="utf-8")
