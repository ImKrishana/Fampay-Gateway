# Fampay-Gateway

Python library for accepting FamPay UPI payments without a payment gateway.

1. Create an order. The library picks a unique amount (`220.37`) so each payer is identifiable.
2. Show the UPI QR for that amount.
3. When the payer says "paid", the library scans the Gmail inbox that receives FamApp credit alerts and matches the exact amount.

## Install

```bash
pip install "fampay-gateway @ git+https://github.com/ImKrishana/Fampay-Gateway.git@v1.0.0"
```

In `requirements.txt`:

```
fampay-gateway @ git+https://github.com/ImKrishana/Fampay-Gateway.git@v1.0.0
```

Pin a tag (`@v1.0.0`) so a later push to `main` cannot change what your bot runs.

## Usage

```python
from fampay_gateway import FamPayGateway

gateway = FamPayGateway.gmail(
    "yourname@fam",
    "alerts@gmail.com",
    "gmail app password",
    payee="My Shop",
)

order = gateway.create_order(owner=user_id, amount=220, payload={"plan": "30d"})
png = gateway.qr(order)

payment = await gateway.acheck(order)
if payment:
    claim_once(payment.reference)
    gateway.drop_order(user_id)
```

`check` is the blocking version, `acheck` runs it in a thread.

### Replay protection

The library keeps orders in memory only. Store `payment.reference` (UTR, else Transaction ID, else Message-ID) in your database with a unique index and grant the purchase only if the insert succeeds. Two users can never share an amount while their orders are live, but only your database can stop the same mail being used twice across restarts.

## Matching rules

A mail pays an order only if all of these hold:

- Sender domain is in `sender_domains` (default `famapp.in`, `fampay.in`).
- With `require_dmarc=True` (default), the first `Authentication-Results` header starts with `mx.google.com`, says `dmarc=pass`, and `header.from` equals the sender domain. Only the topmost header is trusted because Gmail adds its own on top, and anyone can add more below it.
- The mail's `Date` is not older than the order (60 s clock skew allowed).
- The body parses as a FamApp credit alert, and the amount equals the order amount exactly.

Orders last 15 minutes (`order_ttl`) and the unique paise slot is held for 5 more minutes after that.

## First run: check your sender

```bash
GMAIL=alerts@gmail.com GMAIL_APP_PASSWORD=xxxxxxxxxxxxxxxx python -m fampay_gateway inspect 10
```

This prints sender, the Gmail authentication header and the parsed result for recent mails. If your alerts come from another domain, pass `sender_domains=("that.domain",)`. If `auth=` does not show `dmarc=pass`, either fix the sender domain or pass `require_dmarc=False`.

## Gmail setup

Use a dedicated Gmail account that receives only FamApp alerts. The app password gives full IMAP access to that mailbox. Enable 2-Step Verification, then create an app password at https://myaccount.google.com/apppasswords.

## Mail format

The parser targets this layout and ignores everything else:

```
You have successfully received
₹150.0
from Himanshu
Transaction ID : FMPIB7208544671
Date : 02:24 PM IST, 16 December 2026
Updated Balance : ₹948.25
UTR : 635025723453
```

If FamApp changes the template, only `src/fampay_gateway/parser.py` needs editing. Add the new sample to `tests/_samples.py`.

## Tests

```bash
PYTHONPATH=src:tests python -m unittest discover -s tests -v
```

## License

MIT
