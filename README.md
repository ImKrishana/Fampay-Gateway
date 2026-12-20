# FamPay Gateway

**A lightweight Python library for generating FamPay UPI QR codes and automatically verifying payments through Gmail using UTR.**

<p align="center">
  <a href="https://pypi.org/">
    <img src="https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.9+">
  </a>
  <a href="https://github.com/ImKrishana/Fampay-Gateway/blob/main/LICENSE">
    <img src="https://img.shields.io/badge/License-MIT-2ea44f?style=flat-square" alt="MIT License">
  </a>
  <a href="https://github.com/ImKrishana/Fampay-Gateway/actions/workflows/ci.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/ImKrishana/Fampay-Gateway/ci.yml?branch=main&style=flat-square&label=CI" alt="CI">
  </a>
  <a href="https://github.com/ImKrishana/Fampay-Gateway/releases">
    <img src="https://img.shields.io/github/v/release/ImKrishana/Fampay-Gateway?style=flat-square&color=blue" alt="Latest Release">
  </a>
</p>

---

## Overview

FamPay Gateway provides a simple way to accept and verify UPI payments for FamPay accounts without integrating a traditional payment gateway.

Generate a QR code for any amount, let customers pay using their preferred UPI application, and automatically verify the payment by matching the customer's **12-digit UTR** against FamApp credit alerts received in Gmail.

- No payment gateway account required.
- No webhooks or merchant onboarding.
- No external payment verification API.
- Stateless verification suitable for multiple workers.
- Built-in Gmail IMAP integration.

All you need is a FamPay UPI ID and a Gmail mailbox receiving FamApp transaction alerts.

## Features

- **UPI QR Generation** — Generate payment QR codes for custom amounts.
- **Automatic Payment Verification** — Verify payments directly from Gmail credit alerts.
- **UTR Matching** — Match the exact 12-digit UTR submitted by the customer.
- **Email Authentication** — Validate trusted sender domains and DMARC authentication.
- **Exact Amount Verification** — Reject overpayments and underpayments.
- **Replay Protection Support** — Provides a unique payment reference for atomic database claims.
- **Async Support** — Verify payments asynchronously without blocking the event loop.
- **Lightweight** — Uses IMAP and does not require a dedicated payment gateway SDK.

## Table of Contents

- [How It Works](#how-it-works)
- [Installation](#installation)
- [Gmail Setup](#gmail-setup)
- [Quick Start](#quick-start)
- [Async Verification](#async-verification)
- [Preventing Replay](#preventing-replay)
- [API Reference](#api-reference)
- [Payment Model](#payment-model)
- [Exceptions](#exceptions)
- [Inspecting Emails](#inspecting-emails)
- [Security](#security)
- [Limitations](#limitations)
- [License](#license)

## How It Works

1. Generate a UPI QR code for the required amount using `gateway.qr(amount)`.
2. The customer scans the QR and completes the payment.
3. The customer provides the 12-digit UTR from their UPI application.
4. Call `gateway.check(utr, amount)` to verify the transaction.
5. The library searches recent Gmail messages through IMAP and validates the credit alert.
6. A `Payment` object is returned only when all verification conditions pass.

### Verification Conditions

A payment is accepted only when:

- The email originates from an allowed FamApp sender domain.
- DMARC authentication passes and aligns with the sender domain.
- The email is within the configured `max_age` window.
- The exact UTR matches the customer's submitted UTR.
- The credited amount matches the expected amount exactly.

The library is stateless and does not maintain orders or payment claims in memory. This makes it suitable for restarts and multiple application workers.

## Installation

Install directly from GitHub:

```bash
pip install "fampay-gateway @ git+https://github.com/ImKrishana/Fampay-Gateway.git"
```

Install a specific release:

```bash
pip install "fampay-gateway @ git+https://github.com/ImKrishana/Fampay-Gateway.git@v1.0.0"
```

**Requirements:**

- Python 3.9+
- `imap-tools`
- `qrcode[pil]`

## Gmail Setup

FamPay Gateway uses Gmail IMAP to retrieve FamApp transaction alerts.

1. Enable 2-Step Verification on the Gmail account receiving FamApp alerts.
2. Generate a [Google App Password](https://myaccount.google.com/apppasswords).
3. Ensure IMAP access is enabled in Gmail settings.
4. Confirm that FamApp credit alerts arrive in the account's **INBOX**.

Use your Gmail address and generated App Password when initializing the gateway.

## Quick Start

```python
from fampay_gateway import FamPayGateway

gateway = FamPayGateway.gmail(
    "yourname@fam",
    "you@gmail.com",
    "abcd efgh ijkl mnop",
    payee="My Store",
)

# Generate payment QR
png = gateway.qr(299)

# Generate UPI payment URI
uri = gateway.payment_uri(299)

# Verify payment using UTR
payment = gateway.check("123456789012", 299)

if payment:
    print("Payment verified!")
    print(payment.reference)
    print(payment.amount)
    print(payment.paid_at)
else:
    print("Payment not verified.")
```

## Async Verification

For asynchronous applications, use `acheck()`.

```python
payment = await gateway.acheck("123456789012", 299)

if payment:
    print("Payment verified:", payment.reference)
```

`check()` performs blocking IMAP operations. `acheck()` executes the same verification in a worker thread so it does not block the event loop.

## Preventing Replay

Payment verification alone does not prevent the same UTR from being submitted multiple times.

Always claim `payment.reference` atomically in your database before granting access or fulfilling an order.

Example using a unique database key:

```python
try:
    await db.payments.insert_one({
        "_id": payment.reference,
        "user_id": user_id,
    })
except DuplicateKeyError:
    return
```

If granting access fails after claiming the payment, remove the claim so the customer can retry.

## API Reference

### `FamPayGateway.gmail()`

```python
FamPayGateway.gmail(
    upi_id,
    gmail,
    app_password,
    **options,
)
```

Creates a Gmail-backed FamPay Gateway instance.

| Option | Default | Description |
|---|---|---|
| `payee` | `"Payment"` | Payee name shown in the UPI application (`pn`). |
| `note` | `""` | Transaction note (`tn`). |
| `max_age` | `1800` | Maximum age of eligible emails in seconds. |
| `sender_domains` | `("famapp.in", "fampay.in")` | Allowed sender domains. Subdomains are accepted. |
| `require_dmarc` | `True` | Require aligned `dmarc=pass` authentication. |
| `auth_host` | `"mx.google.com"` | Required authentication-results host. |
| `scan_limit` | `50` | Maximum number of recent emails fetched per check. |

**Additional behavior:**

- `gmail` accepts a bare Gmail username; `@gmail.com` is appended.
- Spaces in the App Password are automatically stripped.

### Methods

| Method | Return Type | Description |
|---|---|---|
| `payment_uri(amount)` | `str` | Generates a UPI payment URI. |
| `qr(amount)` | `bytes` | Generates a PNG payment QR code. |
| `check(utr, amount)` | `Payment \| None` | Performs blocking payment verification. |
| `acheck(utr, amount)` | `Payment \| None` | Performs asynchronous payment verification. |

**Amount:** Accepts `int`, `str`, or `Decimal` and must be positive.

**UTR:** `check()` immediately returns `None` if the supplied UTR is not exactly 12 digits.

## Payment Model

Successful verification returns a `Payment` object.

| Field | Type | Description |
|---|---|---|
| `amount` | `Decimal` | Credited amount. |
| `sender` | `str` | Payer name from the credit alert. |
| `utr` | `str \| None` | 12-digit UTR. |
| `transaction_id` | `str \| None` | FamApp transaction ID. |
| `paid_at` | `datetime \| None` | Payment time (IST, timezone-aware). |
| `balance` | `Decimal \| None` | Updated account balance. |
| `mail_id` | `str` | Email Message-ID. |
| `reference` | `str` | Unique payment reference. |

Reference priority:

1. UTR
2. Transaction ID
3. `mail:<mail_id>`

Use `payment.reference` as your unique database key.

## Exceptions

| Exception | Description |
|---|---|
| `GatewayError` | Base gateway exception. |
| `MailboxError` | IMAP or network failure. |
| `MailboxAuthError` | Gmail authentication failure, incorrect App Password, or IMAP disabled. |

## Inspecting Emails

FamPay Gateway includes a built-in inspection command to help debug email parsing and authentication.

Set your Gmail credentials as environment variables:

```bash
GMAIL=you@gmail.com \
GMAIL_APP_PASSWORD="abcd efgh ijkl mnop" \
python -m fampay_gateway inspect 10
```

To include normalized email content:

```bash
GMAIL=you@gmail.com \
GMAIL_APP_PASSWORD="abcd efgh ijkl mnop" \
python -m fampay_gateway inspect 3 --raw
```

The inspection output includes:

- Sender information.
- Email date and subject.
- Authentication-Results header.
- Parsed payment information.
- UTR and transaction details when available.

Use this command to confirm DMARC authentication and verify that FamApp credit alerts are being parsed correctly.

## Security

- **UTR verification:** Only UTR-based payments are accepted. FamPay-to-FamPay transfers do not carry a UTR and cannot be verified.
- **DMARC:** Keep `require_dmarc=True` in production to reduce the risk of forged credit alerts.
- **Sender validation:** Keep `sender_domains` restricted to trusted domains.
- **Exact amount:** Overpayments and underpayments are not accepted.
- **Email age:** Configure `max_age` appropriately. Larger windows increase the time available for UTR reuse.
- **Credentials:** Never commit Gmail App Passwords to source control. Use environment variables or a secrets manager.
- **Replay prevention:** Enforce a unique constraint on `payment.reference` in your own database.

## Limitations

- Gmail limits simultaneous IMAP connections per account (approximately 15).
- Under high load, limit concurrent checks using an asyncio semaphore or another concurrency-control mechanism.
- Verification depends on FamApp's transaction alert email format. Changes to that format may require updates to `parser.py`.
- Each `check()` call establishes a fresh IMAP connection and fetches recent emails.
- The library is designed for on-demand verification, not high-frequency payment polling.

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for version history and release notes.

## License

This project is licensed under the [MIT License](LICENSE).

---

<p align="center">
  Made with care by <a href="https://github.com/ImKrishana">@ImKrishana</a>
</p>

<p align="center">
  <a href="https://github.com/ImKrishana/Fampay-Gateway">Repository</a> ·
  <a href="https://github.com/ImKrishana/Fampay-Gateway/issues">Report an Issue</a> ·
  <a href="https://github.com/ImKrishana/Fampay-Gateway/releases">Releases</a>
</p>
