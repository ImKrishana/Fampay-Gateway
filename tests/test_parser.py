import unittest
from datetime import datetime
from decimal import Decimal

from _samples import SAMPLE_TEXT, credit_text, make_mail
from fampay_gateway.parser import IST, parse_payment


class ParserTests(unittest.TestCase):
    def test_sample_email(self):
        payment = parse_payment(make_mail())
        self.assertEqual(payment.amount, Decimal("150.0"))
        self.assertEqual(payment.sender, "Himanshu")
        self.assertEqual(payment.transaction_id, "FMPIB7208544671")
        self.assertEqual(payment.utr, "635025723453")
        self.assertEqual(payment.balance, Decimal("948.25"))
        self.assertEqual(payment.paid_at, datetime(2026, 12, 16, 14, 24, tzinfo=IST))
        self.assertEqual(payment.reference, "635025723453")

    def test_html_only_mail(self):
        html = "".join(f"<p>{line}</p>" for line in SAMPLE_TEXT.splitlines())
        payment = parse_payment(make_mail(text="", html=html))
        self.assertEqual(payment.amount, Decimal("150.0"))
        self.assertEqual(payment.utr, "635025723453")

    def test_grouped_amount(self):
        payment = parse_payment(make_mail(credit_text("2,400.01")))
        self.assertEqual(payment.amount, Decimal("2400.01"))

    def test_balance_is_not_mistaken_for_amount(self):
        payment = parse_payment(make_mail())
        self.assertNotEqual(payment.amount, Decimal("948.25"))

    def test_debit_mail_is_ignored(self):
        self.assertIsNone(parse_payment(make_mail(SAMPLE_TEXT.replace("received", "sent"))))

    def test_zero_amount_is_ignored(self):
        self.assertIsNone(parse_payment(make_mail(credit_text("0.0"))))

    def test_missing_utr_falls_back_to_transaction_id(self):
        text = SAMPLE_TEXT.replace("UTR :\n635025723453\n", "")
        payment = parse_payment(make_mail(text))
        self.assertIsNone(payment.utr)
        self.assertEqual(payment.reference, "FMPIB7208544671")

    def test_unrelated_mail_is_ignored(self):
        self.assertIsNone(parse_payment(make_mail("Your statement is ready.")))


if __name__ == "__main__":
    unittest.main()
