from check_email_a11y import check

HEAD = '<!DOCTYPE html><html lang="it"><head><meta charset="utf-8"><title>T</title></head><body>{}</body></html>'


def contrast_issues(html):
    return [i for i in check(html) if i[2] == "1.4.3"]


def test_percent_font_size_is_not_read_as_pixels():
    # 150% of 16px is 24px, so 3:1 applies; #949494 (3.03:1) passes, #aaaaaa (2.3:1) fails
    assert not contrast_issues(HEAD.format('<p style="font-size:150%;color:#949494">Big</p>'))
    assert contrast_issues(HEAD.format('<p style="font-size:150%;color:#aaaaaa">Big</p>'))


def test_percent_below_large_keeps_the_strict_threshold():
    # 120% of 16px is 19.2px, not bold: still body text, needs 4.5:1
    assert contrast_issues(HEAD.format('<p style="font-size:120%;color:#777777">Text</p>'))


def test_email_starting_at_h2_is_accepted():
    found = check(HEAD.format("<h2>Offerta</h2><h3>Dettagli</h3>"))
    assert not [i for i in found if "h1" in i[3].lower() or "primo titolo" in i[3]]


def test_email_starting_at_h3_is_flagged():
    found = check(HEAD.format("<h3>Offerta</h3>"))
    assert [i for i in found if "primo titolo" in i[3].lower()]
