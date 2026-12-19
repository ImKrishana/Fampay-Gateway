from datetime import datetime
from decimal import Decimal

import pytest

from fampay_gateway import parse_payment
from fampay_gateway.parser import IST
from support import alert_body, build_mail


def test_parses_all_fields_from_text_body():
    payment = parse_payment(build_mail(body=alert_body()))
    assert payment is not None
    assert payment.amount == Decimal("299.00")
    assert payment.sender == "Rahul Sharma"
    assert payment.transaction_id == "FMPIB1234567"
    assert payment.utr == "123456789012"
    assert payment.balance == Decimal("1299.00")
    assert payment.paid_at == datetime(2026, 12, 19, 10, 15, tzinfo=IST)
    assert payment.reference == "123456789012"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("₹299", "299"),
        ("₹1,250.50", "1250.50"),
        ("Rs. 99.00", "99.00"),
        ("Rs 10", "10"),
        ("INR 2,400", "2400"),
    ],
)
def test_amount_formats(raw, expected):
    payment = parse_payment(build_mail(body=alert_body(amount=raw)))
    assert payment is not None
    assert payment.amount == Decimal(expected)


def test_pm_time_is_converted_to_24_hour():
    payment = parse_payment(build_mail(body=alert_body(clock="03:45 PM")))
    assert payment.paid_at == datetime(2026, 12, 19, 15, 45, tzinfo=IST)


def test_fields_split_across_lines():
    payment = parse_payment(build_mail(body=alert_body(sep="\n")))
    assert payment is not None
    assert payment.sender == "Rahul Sharma"
    assert payment.utr == "123456789012"
    assert payment.paid_at is not None


def test_html_body_is_used_when_text_is_empty():
    html = (
        "<html><head><style>.a{color:red}</style></head><body>"
        "<p>You have successfully received ₹299.00 from Rahul Sharma</p>"
        "<p>Transaction ID : FMPIB1234567</p>"
        "<p>Date : 10:15 AM IST, 19 December 2026</p>"
        "<p>UTR : 123456789012</p>"
        "<p>Updated Balance : ₹1,299.00</p>"
        "</body></html>"
    )
    payment = parse_payment(build_mail(body="", html=html))
    assert payment is not None
    assert payment.amount == Decimal("299.00")
    assert payment.sender == "Rahul Sharma"
    assert payment.utr == "123456789012"
    assert payment.transaction_id == "FMPIB1234567"


def test_html_entities_are_unescaped():
    html = (
        "<p>You have successfully received &#8377;299.00 from Tom &amp; Jerry</p>"
        "<p>UTR : 123456789012</p>"
    )
    payment = parse_payment(build_mail(body="", html=html))
    assert payment is not None
    assert payment.amount == Decimal("299.00")
    assert payment.sender == "Tom & Jerry"


def test_text_body_wins_over_html():
    html = "<p>You have successfully received ₹1.00 from Someone Else</p>"
    payment = parse_payment(build_mail(body=alert_body(), html=html))
    assert payment.amount == Decimal("299.00")


@pytest.mark.parametrize(
    "body",
    [
        "",
        "Hello, welcome to FamApp",
        "Your card was used for ₹299.00 at Some Store",
        "You have successfully sent ₹299.00 to Rahul Sharma UTR : 123456789012",
    ],
)
def test_non_credit_mail_returns_none(body):
    assert parse_payment(build_mail(body=body)) is None


def test_zero_amount_is_rejected():
    assert parse_payment(build_mail(body=alert_body(amount="₹0.00"))) is None


def test_utr_must_be_twelve_digits():
    payment = parse_payment(build_mail(body=alert_body(utr="12345678901")))
    assert payment is not None
    assert payment.utr is None
    assert payment.reference == "FMPIB1234567"


def test_reference_falls_back_to_transaction_id_then_mail_id():
    only_txn = parse_payment(build_mail(body=alert_body(utr=None)))
    assert only_txn.reference == "FMPIB1234567"
    neither = parse_payment(
        build_mail(body=alert_body(utr=None, txn=None), message_id="<abc@famapp.in>")
    )
    assert neither.reference == "mail:<abc@famapp.in>"


def test_mail_id_falls_back_to_uid():
    payment = parse_payment(build_mail(message_id="", uid="77"))
    assert payment.mail_id == "77"


def test_missing_or_invalid_date_gives_none():
    assert parse_payment(build_mail(body=alert_body(clock=None, day=None))).paid_at is None
    assert parse_payment(build_mail(body=alert_body(clock="99:99 AM"))).paid_at is None


def test_missing_balance_gives_none():
    payment = parse_payment(build_mail(body=alert_body(balance=None)))
    assert payment is not None
    assert payment.balance is None
