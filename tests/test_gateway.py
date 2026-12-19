import asyncio
import unittest
from datetime import datetime, timezone

from _samples import credit_text, make_mail
from fampay_gateway import FamPayGateway, NoFreeAmount

NOW = 1_797_000_000.0


class FakeInbox:
    def __init__(self, mails):
        self.mails = mails

    def recent(self, since, limit):
        return list(self.mails)


def build(mails=(), clock=lambda: NOW, **options):
    return FamPayGateway("test@fam", inbox=FakeInbox(list(mails)), clock=clock, **options)


def mail_for(order, offset=5, **options):
    when = datetime.fromtimestamp(order.created_at + offset, tz=timezone.utc)
    return make_mail(credit_text(order.amount_str), date=when, **options)


class OrderTests(unittest.TestCase):
    def test_amounts_are_unique_and_bounded(self):
        gateway = build()
        amounts = {gateway.create_order(i, 100).amount_str for i in range(99)}
        self.assertEqual(len(amounts), 99)
        self.assertTrue(all("100.01" <= a <= "100.99" for a in amounts))
        with self.assertRaises(NoFreeAmount):
            gateway.create_order(99, 100)

    def test_same_owner_same_base_reuses_order(self):
        gateway = build()
        first = gateway.create_order(1, 220)
        self.assertIs(gateway.create_order(1, 220), first)
        self.assertIsNot(gateway.create_order(1, 640), first)

    def test_order_expires(self):
        now = [NOW]
        gateway = build(clock=lambda: now[0])
        gateway.create_order(1, 220)
        now[0] += 901
        self.assertIsNone(gateway.get_order(1))

    def test_fractional_base_is_rejected(self):
        with self.assertRaises(ValueError):
            build().create_order(1, "220.50")

    def test_payment_uri(self):
        gateway = build(payee="Premium Shop")
        order = gateway.create_order(1, 220)
        uri = gateway.payment_uri(order)
        self.assertTrue(uri.startswith("upi://pay?pa=test@fam&pn=Premium%20Shop&am=220."))
        self.assertTrue(uri.endswith("&cu=INR"))

    def test_qr_png(self):
        try:
            import qrcode  # noqa: F401
            from PIL import Image  # noqa: F401
        except ImportError:
            self.skipTest("qrcode/pillow not installed")
        gateway = build()
        data = gateway.qr(gateway.create_order(1, 220))
        self.assertTrue(data.startswith(b"\x89PNG"))


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.gateway = build()
        self.order = self.gateway.create_order(1, 220)

    def verify(self, mails, **options):
        gateway = build(mails, **options)
        order = gateway.create_order(1, 220)
        return gateway, order

    def test_matching_payment_is_found(self):
        gateway, order = self.verify([])
        gateway.inbox.mails = [mail_for(order)]
        payment = gateway.check(order)
        self.assertEqual(payment.utr, "635025723453")
        self.assertEqual(payment.amount, order.amount)

    def test_async_check(self):
        gateway, order = self.verify([])
        gateway.inbox.mails = [mail_for(order)]
        self.assertIsNotNone(asyncio.run(gateway.acheck(order)))

    def test_payment_before_order_is_rejected(self):
        gateway, order = self.verify([])
        gateway.inbox.mails = [mail_for(order, offset=-600)]
        self.assertIsNone(gateway.check(order))

    def test_other_amount_is_rejected(self):
        gateway, order = self.verify([])
        other = gateway.create_order(2, 220)
        gateway.inbox.mails = [mail_for(other)]
        self.assertIsNone(gateway.check(order))

    def test_foreign_sender_domain_is_rejected(self):
        gateway, order = self.verify([])
        auth = "mx.google.com; dmarc=pass header.from=evil.com"
        gateway.inbox.mails = [mail_for(order, sender="x@evil.com", auth=auth)]
        self.assertIsNone(gateway.check(order))

    def test_dmarc_failure_is_rejected(self):
        gateway, order = self.verify([])
        auth = "mx.google.com; dmarc=fail header.from=famapp.in"
        gateway.inbox.mails = [mail_for(order, auth=auth)]
        self.assertIsNone(gateway.check(order))

    def test_injected_auth_header_is_rejected(self):
        gateway, order = self.verify([])
        auth = "evil.example; dmarc=pass header.from=famapp.in"
        gateway.inbox.mails = [mail_for(order, auth=auth)]
        self.assertIsNone(gateway.check(order))

    def test_dmarc_check_can_be_disabled(self):
        gateway, order = self.verify([], require_dmarc=False)
        gateway.inbox.mails = [mail_for(order, auth="")]
        self.assertIsNotNone(gateway.check(order))

    def test_expired_order_is_not_checked(self):
        now = [NOW]
        gateway = build(clock=lambda: now[0])
        order = gateway.create_order(1, 220)
        gateway.inbox.mails = [mail_for(order)]
        now[0] += 901
        self.assertIsNone(gateway.check(order))


if __name__ == "__main__":
    unittest.main()
