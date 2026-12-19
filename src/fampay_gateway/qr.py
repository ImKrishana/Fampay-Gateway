from __future__ import annotations

from io import BytesIO
from urllib.parse import quote, urlencode


def upi_uri(upi_id: str, amount: str, payee: str, note: str = "") -> str:
    query = {"pa": upi_id, "pn": payee, "am": amount, "cu": "INR"}
    if note:
        query["tn"] = note
    return "upi://pay?" + urlencode(query, quote_via=quote, safe="@")


def qr_png(data: str, box_size: int = 10, border: int = 4) -> bytes:
    import qrcode

    buffer = BytesIO()
    qrcode.make(data, box_size=box_size, border=border).save(buffer, format="PNG")
    return buffer.getvalue()
