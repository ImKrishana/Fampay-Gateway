import asyncio
from datetime import timedelta
from decimal import Decimal
from urllib.parse import parse_qs, urlparse

import pytest

import fampay_gateway.gateway as gateway_module
from fampay_gateway import FamPayGateway, GmailInbox
from support import NOW, UTR, FakeInbox, alert_body, auth_for, build_mail, make_gateway


def test_requires_upi_id():
    with pytest.raises(ValueError):
        FamPayGateway("   ", inbox=FakeInbox([]))
    with pytest.raises(ValueError):
        FamPayGateway("", inbox=FakeInbox([]))


def test_upi_id_is_stripped():
    gateway = FamPayGateway("  shop@fam  ", inbox=FakeInbox([]))
    assert gateway.upi_id == "shop@fam"


def test_sender_domains_are_normalised():
    gateway = FamPayGateway("shop@fam", inbox=FakeInbox([]), sender_domains=("@FamApp.in",))
    assert gateway.sender_domains == ("famapp.in",)


def test_gmail_factory_builds_inbox():
    gateway = FamPayGateway.gmail("shop@fam", "me", "abcd efgh", payee="Store")
    assert isinstance(gateway.inbox, GmailInbox)
    assert gateway.inbox.user == "me@gmail.com"
    assert gateway.inbox.password == "abcdefgh"
    assert gateway.payee == "Store"


def test_check_returns_matching_payment():
    gateway, _ = make_gateway([build_mail()])
    payment = gateway.check(UTR, 299)
    assert payment is not None
    assert payment.utr == UTR
    assert payment.amount == Decimal("299.00")
    assert payment.reference == UTR


@pytest.mark.parametrize("amount", [299, "299", "299.00", Decimal("299"), Decimal("299.00")])
def test_amount_types_are_equivalent(amount):
    gateway, _ = make_gateway([build_mail()])
    assert gateway.check(UTR, amount) is not None


@pytest.mark.parametrize("amount", [300, 298, "298.99", "299.01", 29900])
def test_amount_must_match_exactly(amount):
    gateway, _ = make_gateway([build_mail()])
    assert gateway.check(UTR, amount) is None


def test_utr_must_match():
    gateway, _ = make_gateway([build_mail()])
    assert gateway.check("999999999999", 299) is None


def test_utr_is_stripped_before_matching():
    gateway, _ = make_gateway([build_mail()])
    assert gateway.check(f"  {UTR}\n", 299) is not None


@pytest.mark.parametrize(
    "reference",
    ["", "12345", "1234567890123", "1234 5678 9012", "FMP-IB1234567", "FMPIB12", "F" * 33, "12345678"],
)
def test_malformed_reference_is_rejected_without_touching_the_mailbox(reference):
    gateway, inbox = make_gateway([build_mail()])
    assert gateway.check(reference, 299) is None
    assert inbox.calls == []


@pytest.mark.parametrize("reference", ["abcdefghijkl", "123456789O12", "FMPIB9999999"])
def test_well_formed_but_unknown_reference_scans_and_finds_nothing(reference):
    gateway, inbox = make_gateway([build_mail()])
    assert gateway.check(reference, 299) is None
    assert len(inbox.calls) == 1


@pytest.mark.parametrize("amount", [0, -5, "0"])
def test_non_positive_amount_raises(amount):
    gateway, _ = make_gateway([build_mail()])
    with pytest.raises(ValueError):
        gateway.check(UTR, amount)
    with pytest.raises(ValueError):
        gateway.payment_uri(amount)


def test_matching_mail_is_found_among_others():
    mails = [
        build_mail(body=alert_body(amount="₹500.00", utr="111111111111"), uid="1"),
        build_mail(body="newsletter", uid="2"),
        build_mail(body=alert_body(utr="222222222222"), uid="3"),
        build_mail(body=alert_body(), uid="4"),
    ]
    gateway, _ = make_gateway(mails)
    payment = gateway.check(UTR, 299)
    assert payment is not None
    assert payment.mail_id == "<m1@famapp.in>"


def test_same_utr_with_different_amount_does_not_match():
    gateway, _ = make_gateway([build_mail(body=alert_body(amount="₹10.00"))])
    assert gateway.check(UTR, 299) is None


@pytest.mark.parametrize(
    "sender",
    [
        "alerts@evil.com",
        "alerts@notfamapp.in",
        "alerts@evilfamapp.in",
        "alerts@famapp.in.evil.com",
    ],
)
def test_untrusted_sender_domain_is_rejected(sender):
    gateway, _ = make_gateway([build_mail(sender=sender)])
    assert gateway.check(UTR, 299) is None


@pytest.mark.parametrize("sender", ["alerts@famapp.in", "alerts@fampay.in", "alerts@mail.famapp.in"])
def test_trusted_sender_domains_are_accepted(sender):
    gateway, _ = make_gateway([build_mail(sender=sender)])
    assert gateway.check(UTR, 299) is not None


def test_custom_sender_domains():
    gateway, _ = make_gateway(
        [build_mail(sender="alerts@mybank.example")], sender_domains=("mybank.example",)
    )
    assert gateway.check(UTR, 299) is not None
    default, _ = make_gateway([build_mail(sender="alerts@mybank.example")])
    assert default.check(UTR, 299) is None


@pytest.mark.parametrize(
    "auth",
    [
        "",
        auth_for("famapp.in").replace("dmarc=pass", "dmarc=fail"),
        auth_for("famapp.in").replace("dmarc=pass", "dmarc=none"),
        "mx.google.com; dkim=pass; spf=pass",
        "mx.google.com; dmarc=pass header.from=evil.com",
        "evil.example.net; dmarc=pass header.from=famapp.in",
        "dmarc=pass header.from=famapp.in; mx.google.com",
    ],
)
def test_failed_or_missing_dmarc_is_rejected(auth):
    gateway, _ = make_gateway([build_mail(auth=auth)])
    assert gateway.check(UTR, 299) is None


def test_auth_header_whitespace_and_case_are_normalised():
    auth = "  MX.Google.com;\n\tDMARC=PASS\n header.from=famapp.in"
    gateway, _ = make_gateway([build_mail(auth=auth)])
    assert gateway.check(UTR, 299) is not None


def test_dmarc_can_be_disabled():
    gateway, _ = make_gateway([build_mail(auth="")], require_dmarc=False)
    assert gateway.check(UTR, 299) is not None


def test_dmarc_disabled_still_enforces_sender_domain():
    gateway, _ = make_gateway(
        [build_mail(sender="alerts@evil.com", auth="")], require_dmarc=False
    )
    assert gateway.check(UTR, 299) is None


def test_custom_auth_host():
    auth = auth_for("famapp.in").replace("mx.google.com", "mx.example.org", 1)
    gateway, _ = make_gateway([build_mail(auth=auth)], auth_host="MX.example.org")
    assert gateway.check(UTR, 299) is not None


def test_mail_exactly_at_window_edge_is_accepted():
    edge = NOW - timedelta(seconds=1800)
    gateway, _ = make_gateway([build_mail(date=edge)])
    assert gateway.check(UTR, 299) is not None


def test_mail_older_than_window_is_rejected():
    stale = NOW - timedelta(seconds=1801)
    gateway, _ = make_gateway([build_mail(date=stale)])
    assert gateway.check(UTR, 299) is None


def test_custom_max_age():
    old = NOW - timedelta(hours=2)
    short, _ = make_gateway([build_mail(date=old)])
    long, _ = make_gateway([build_mail(date=old)], max_age=3 * 3600)
    assert short.check(UTR, 299) is None
    assert long.check(UTR, 299) is not None


def test_mail_without_date_is_rejected():
    gateway, _ = make_gateway([build_mail(date=None)])
    assert gateway.check(UTR, 299) is None


def test_inbox_receives_scan_limit_and_a_since_date_before_the_window():
    gateway, inbox = make_gateway([build_mail()], scan_limit=7)
    gateway.check(UTR, 299)
    assert len(inbox.calls) == 1
    since, limit = inbox.calls[0]
    assert limit == 7
    assert since <= (NOW - timedelta(seconds=1800)).date()


def test_empty_inbox_returns_none():
    gateway, _ = make_gateway([])
    assert gateway.check(UTR, 299) is None


def test_acheck_matches_check():
    gateway, _ = make_gateway([build_mail()])
    found = asyncio.run(gateway.acheck(UTR, 299))
    missing = asyncio.run(gateway.acheck("999999999999", 299))
    assert found is not None and found.utr == UTR
    assert missing is None


def test_payment_uri_contents():
    gateway, _ = make_gateway([], payee="My Store", note="Premium plan")
    parsed = urlparse(gateway.payment_uri(299))
    assert parsed.scheme == "upi"
    assert parsed.netloc == "pay"
    assert parse_qs(parsed.query) == {
        "pa": ["shop@fam"],
        "pn": ["My Store"],
        "am": ["299.00"],
        "cu": ["INR"],
        "tn": ["Premium plan"],
    }


def test_payment_uri_amount_is_two_decimals():
    gateway, _ = make_gateway([])
    assert "am=1250.00" in gateway.payment_uri("1250")
    assert "am=99.50" in gateway.payment_uri("99.5")


def test_qr_encodes_the_payment_uri(monkeypatch):
    captured = {}

    def fake_qr_png(data):
        captured["data"] = data
        return b"png-bytes"

    monkeypatch.setattr(gateway_module, "qr_png", fake_qr_png)
    gateway, _ = make_gateway([])
    assert gateway.qr(299) == b"png-bytes"
    assert captured["data"] == gateway.payment_uri(299)


def test_qr_produces_png_with_real_renderer():
    pytest.importorskip("qrcode")
    gateway, _ = make_gateway([])
    assert gateway.qr(299).startswith(b"\x89PNG\r\n\x1a\n")


TXN = "FMPIB7229990945"


def txn_only_mail(**kw):
    return build_mail(body=alert_body(txn=TXN, utr=None), **kw)


def test_transaction_id_matches_when_mail_has_no_utr():
    gateway, _ = make_gateway([txn_only_mail()])
    payment = gateway.check(TXN, 299)
    assert payment is not None
    assert payment.utr is None
    assert payment.transaction_id == TXN
    assert payment.reference == TXN


@pytest.mark.parametrize("value", [TXN.lower(), f"  {TXN}\n", TXN.title()])
def test_transaction_id_is_case_and_whitespace_insensitive(value):
    gateway, _ = make_gateway([txn_only_mail()])
    assert gateway.check(value, 299) is not None


def test_transaction_id_needs_exact_amount():
    gateway, _ = make_gateway([txn_only_mail()])
    assert gateway.check(TXN, 300) is None


def test_wrong_transaction_id_does_not_match():
    gateway, _ = make_gateway([txn_only_mail()])
    assert gateway.check("FMPIB0000000000", 299) is None


def test_mail_with_both_ids_matches_either_and_reference_is_stable():
    gateway, _ = make_gateway([build_mail(body=alert_body(txn=TXN, utr=UTR))])
    by_utr = gateway.check(UTR, 299)
    by_txn = gateway.check(TXN, 299)
    assert by_utr is not None and by_txn is not None
    assert by_utr.reference == by_txn.reference == UTR


def test_utr_is_never_matched_against_transaction_id_field():
    gateway, _ = make_gateway([build_mail(body=alert_body(txn=TXN, utr=None))])
    assert gateway.check(UTR, 299) is None


def test_transaction_id_is_never_matched_against_utr_field():
    gateway, _ = make_gateway([build_mail(body=alert_body(txn="FMPIB1", utr=UTR))])
    assert gateway.check(TXN, 299) is None


def test_transaction_id_respects_trust_and_age_checks():
    untrusted, _ = make_gateway([txn_only_mail(sender="alerts@evil.com")])
    assert untrusted.check(TXN, 299) is None
    stale, _ = make_gateway([txn_only_mail(date=NOW - timedelta(seconds=1801))])
    assert stale.check(TXN, 299) is None


def test_acheck_accepts_transaction_id():
    gateway, _ = make_gateway([txn_only_mail()])
    assert asyncio.run(gateway.acheck(TXN, 299)) is not None


@pytest.mark.parametrize(
    "value,expected",
    [
        (UTR, UTR),
        (f" {UTR} ", UTR),
        ("fmpib7229990945", TXN),
        (TXN, TXN),
        ("", None),
        ("12345", None),
        ("1234 5678 9012", None),
        ("FMP-IB1", None),
    ],
)
def test_normalize_reference(value, expected):
    from fampay_gateway import normalize_reference

    assert normalize_reference(value) == expected
