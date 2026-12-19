from urllib.parse import parse_qs, urlparse

import pytest

from fampay_gateway import qr_png, upi_uri


def test_upi_uri_basic_shape():
    uri = upi_uri("shop@fam", "299.00", "My Store")
    assert uri.startswith("upi://pay?")
    assert "pa=shop@fam" in uri
    assert "pn=My%20Store" in uri
    assert "am=299.00" in uri
    assert "cu=INR" in uri
    assert "tn=" not in uri


def test_upi_uri_includes_note_when_given():
    uri = upi_uri("shop@fam", "10.00", "Shop", "Order 42")
    assert parse_qs(urlparse(uri).query)["tn"] == ["Order 42"]


def test_upi_uri_escapes_reserved_characters():
    uri = upi_uri("shop@fam", "10.00", "A & B", "x=1&y=2 #tag")
    assert "&y=2" not in uri
    query = parse_qs(urlparse(uri).query)
    assert query["pn"] == ["A & B"]
    assert query["tn"] == ["x=1&y=2 #tag"]
    assert query["pa"] == ["shop@fam"]


def test_qr_png_is_a_png():
    pytest.importorskip("qrcode")
    data = qr_png("upi://pay?pa=shop@fam&am=10.00")
    assert data.startswith(b"\x89PNG\r\n\x1a\n")


def test_qr_png_box_size_changes_dimensions():
    pytest.importorskip("qrcode")
    small = qr_png("upi://pay?pa=shop@fam", box_size=4)
    large = qr_png("upi://pay?pa=shop@fam", box_size=12)
    assert len(large) > len(small)
