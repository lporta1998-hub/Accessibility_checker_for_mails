import pytest

from a11y_common import contrast, decode_html, font_px, is_large_text, min_contrast, parse_color, style_dict


def test_contrast_matches_wcag_reference_values():
    assert contrast("#000000", "#ffffff") == pytest.approx(21)
    assert contrast("#ffffff", "#ffffff") == pytest.approx(1)
    assert contrast("#767676", "#ffffff") == pytest.approx(4.54, abs=0.01)


@pytest.mark.parametrize("value, expected", [
    ("#FFF", "#ffffff"),
    ("#0055cc !important", "#0055cc"),
    ("rgb(255, 0, 0)", "#ff0000"),
    ("rgba(0,0,0,0.5)", None),  # depends on what is behind it
    ("url(bg.png) #123456 no-repeat", "#123456"),
    ("white", "#ffffff"),
    ("inherit", None),
])
def test_parse_color(value, expected):
    assert parse_color(value) == expected


def test_style_dict_never_reads_background_color_as_color():
    st = style_dict("background-color:#000000;color:#ffffff !important")
    assert st["color"] == "#ffffff"
    assert st["background-color"] == "#000000"


@pytest.mark.parametrize("value, parent, expected", [
    ("24px", 16, 24),
    ("18pt", 16, 24),
    ("150%", 16, 24),
    ("1.5em", 20, 30),
    ("2rem", 20, 32),
    ("large", 16, 18),
    ("calc(1em + 2px)", 16, None),
])
def test_font_px_handles_relative_units(value, parent, expected):
    assert font_px(value, parent) == expected


def test_large_text_thresholds():
    assert is_large_text(24, False)
    assert not is_large_text(23.9, False)
    assert is_large_text(18.67, True)
    assert not is_large_text(18.67, False)
    assert min_contrast(16, False) == 4.5
    assert min_contrast(24, False) == 3.0


def test_decode_html_keeps_non_utf8_characters():
    text, enc = decode_html('<meta charset="iso-8859-1"><p>perché</p>'.encode("latin-1"))
    assert "perché" in text
    assert enc == "iso-8859-1"
