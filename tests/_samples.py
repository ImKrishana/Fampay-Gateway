from datetime import datetime, timezone

from fampay_gateway.models import RawMail

SAMPLE_TEXT = """FamApp Header
Hey Krishan Jat,
You have successfully received

₹150.0
from Himanshu

Transaction ID :
FMPIB7208544671
Date :
02:24 PM IST, 16 December 2026
Updated Balance :
₹948.25
UTR :
635025723453
If this was not done by you, call us and report this
at +91 8095858881 or email us at
support@famapp.in

Best, Fam.
"""

GOOD_AUTH = (
    "mx.google.com; dkim=pass header.i=@famapp.in; spf=pass; "
    "dmarc=pass (p=NONE sp=NONE dis=NONE) header.from=famapp.in"
)


def credit_text(amount):
    return SAMPLE_TEXT.replace("₹150.0", f"₹{amount}")


def make_mail(
    text=SAMPLE_TEXT,
    *,
    sender="no-reply@famapp.in",
    date=None,
    auth=GOOD_AUTH,
    html="",
    message_id="<abc@mail>",
):
    return RawMail(
        uid="1",
        message_id=message_id,
        sender=sender,
        date=date or datetime(2026, 12, 16, 8, 54, tzinfo=timezone.utc),
        subject="Payment received",
        text=text,
        html=html,
        auth_results=auth,
    )
