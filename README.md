# Fampay-Gateway

UPI payment verification for [FamPay](https://fampay.in) accounts. Generate a UPI QR for any amount, then verify the payment by matching the customer's **UTR** against the FamApp credit alert that lands in your Gmail inbox.

No payment gateway account, no webhooks, no merchant onboarding. Just a FamPay UPI ID and a Gmail mailbox.

## How it works

1. You generate a UPI QR for the plan amount with `gateway.qr(amount)`.
2. The customer pays and sends you the 12-digit UTR from their UPI app.
3. `gateway.check(utr, amount)` reads recent mail over IMAP and returns a `Payment` only if all of these hold:
   - the mail is from a trusted FamApp sender domain
   - the mail passes DMARC (`dmarc=pass`, aligned with the sender domain)
   - the mail is newer than `max_age` seconds
   - the credit alert contains the same UTR
   - the credited amount equals the expected amount exactly
4. You store `payment.reference` with a unique constraint so one payment can never be redeemed twice.

The library is stateless. It keeps no orders in memory, so it is safe across restarts and multiple workers.

## Installation

```bash
pip install "fampay-gateway @ git+https://github.com/ImKrishana/Fampay-Gateway.git"
```

Requires Python 3.9+. Dependencies: `imap-tools`, `qrcode[pil]`.

## Gmail setup

1. Enable 2-Step Verification on the Gmail account that receives FamApp alerts.
2. Create an [App Password](https://myaccount.google.com/apppasswords).
3. Make sure IMAP is enabled in Gmail settings.
4. Make sure FamApp credit alerts arrive in the **INBOX** of that account.

## Quick start

```python
from fampay_gateway import FamPayGateway

gateway = FamPayGateway.gmail(
    "yourname@fam",
    "you@gmail.com",
    "abcd efgh ijkl mnop",
    payee="My Store",
)

png = gateway.qr(299)
uri = gateway.payment_uri(299)

payment = gateway.check("123456789012", 299)
if payment:
    print(payment.reference, payment.amount, payment.paid_at)
```

Async:

```python
payment = await gateway.acheck("123456789012", 299)
```

`check` is blocking (IMAP). `acheck` runs it in a worker thread.

## Preventing replay

Verification alone does not stop the same UTR from being submitted twice. Claim the reference atomically in your own storage before granting anything.

```python
try:
    await db.payments.insert_one({"_id": payment.reference, "user_id": user_id})
except DuplicateKeyError:
    return
```

If granting fails afterwards, delete the claim so the customer can retry.

## API

### `FamPayGateway.gmail(upi_id, gmail, app_password, **options)`

| Option | Default | Description |
| --- | --- | --- |
| `payee` | `"Payment"` | Payee name shown in the UPI app (`pn`). |
| `note` | `""` | Transaction note (`tn`). |
| `max_age` | `1800` | Only mails newer than this many seconds are considered. |
| `sender_domains` | `("famapp.in", "fampay.in")` | Allowed sender domains. Subdomains are accepted. |
| `require_dmarc` | `True` | Require `dmarc=pass` aligned with the sender domain in `Authentication-Results`. |
| `auth_host` | `"mx.google.com"` | The authentication-results header must start with this host. |
| `scan_limit` | `50` | Maximum number of recent mails fetched per check. |

`gmail` may be a bare username; `@gmail.com` is appended. Spaces in the app password are stripped.

### Methods

| Method | Returns | Description |
| --- | --- | --- |
| `payment_uri(amount)` | `str` | `upi://pay?...` link for the amount. |
| `qr(amount)` | `bytes` | PNG image of the payment QR. |
| `check(utr, amount)` | `Payment \| None` | Blocking verification. |
| `acheck(utr, amount)` | `Payment \| None` | Async wrapper around `check`. |

`amount` accepts `int`, `str`, or `Decimal` and must be positive. `check` returns `None` immediately if `utr` is not exactly 12 digits.

### `Payment`

| Field | Type | Description |
| --- | --- | --- |
| `amount` | `Decimal` | Credited amount. |
| `sender` | `str` | Payer name from the alert. |
| `utr` | `str \| None` | 12-digit UTR. |
| `transaction_id` | `str \| None` | FamApp transaction ID. |
| `paid_at` | `datetime \| None` | Payment time (IST, timezone-aware). |
| `balance` | `Decimal \| None` | Updated balance from the alert. |
| `mail_id` | `str` | Message-ID of the alert mail. |
| `reference` | `str` | `utr`, else `transaction_id`, else `mail:<mail_id>`. Use this as your unique key. |

### Errors

| Exception | Meaning |
| --- | --- |
| `GatewayError` | Base class. |
| `MailboxError` | IMAP or network failure. |
| `MailboxAuthError` | Gmail login failed (wrong app password or IMAP disabled). |

## Debugging the mail format

Print the most recent mails and how they parse:

```bash
GMAIL=you@gmail.com GMAIL_APP_PASSWORD="abcd efgh ijkl mnop" python -m fampay_gateway inspect 10
```

Add `--raw` to also print the normalised text of each mail, which is what the parser actually reads:

```bash
GMAIL=you@gmail.com GMAIL_APP_PASSWORD="abcd efgh ijkl mnop" python -m fampay_gateway inspect 3 --raw
```

For each mail it shows the sender, date, subject, the start of `Authentication-Results`, and the parsed payment (or `not a credit alert`). Use it to confirm that DMARC passes and that the UTR is being picked up.

## Security notes

- Only UTR is accepted as a reference. FamPay to FamPay payments carry no UTR, so they cannot be verified; ask payers to use another UPI app.
- Keep `require_dmarc=True` in production. Without it, anyone who can send mail to your inbox with a forged `From` can fake a credit alert.
- Keep `sender_domains` as narrow as possible.
- Amount is matched exactly. Overpayments and underpayments are not accepted.
- `max_age` bounds how old a payment can be. A larger window gives more room to slow payers and also more room for someone to reuse another person's UTR.
- Never commit the Gmail app password. Load it from environment variables or a secrets manager.

## Limitations

- Gmail limits simultaneous IMAP connections per account (about 15). Under load, cap concurrent checks, for example with a semaphore.
- Verification depends on FamApp's alert email format. If FamApp changes it, `parser.py` needs updating.
- Each `check` opens a fresh IMAP connection and fetches recent mail. It is built for on-demand checks, not for high-frequency polling.

## License

MIT
