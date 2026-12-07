"""
mailer.py - sends the emails used by Campus Commerce.

Supports:
1. Resend HTTPS API (for Render where outbound SMTP ports are blocked):
       RESEND_API_KEY   your Resend API key (re_...)
       MAIL_FROM        verified sender or onboarding@resend.dev

2. SMTP over STARTTLS (for local development):
       SMTP_HOST        default: smtp.gmail.com
       SMTP_PORT        default: 587  (STARTTLS)
       SMTP_USER        sending email account
       SMTP_PASSWORD    app password
       MAIL_FROM        optional "From" address (defaults to SMTP_USER)

3. Console fallback:
       Prints the email (including verification links) to logs/terminal if
       neither transport is configured or if sending fails during testing.
"""

import json
import os
import smtplib
import urllib.error
import urllib.request
from email.message import EmailMessage

SMTP_TIMEOUT_SECONDS = 10
HTTP_TIMEOUT_SECONDS = 10

_has_resend = bool(os.environ.get("RESEND_API_KEY", "").strip())
_has_smtp = bool(
    os.environ.get("SMTP_USER", "").strip() and os.environ.get("SMTP_PASSWORD", "").strip()
)
print(f"[MAILER] Resend configured: {_has_resend} | SMTP configured: {_has_smtp}")


def _print_console_email(to_address, subject, body, note="console mode"):
    print("\n" + "=" * 60)
    print(f"[EMAIL - {note}]")
    print(f"To:      {to_address}")
    print(f"Subject: {subject}")
    print("-" * 60)
    print(body)
    print("=" * 60 + "\n")


def _send_via_resend(api_key, sender, to_address, subject, body):
    payload = {
        "from": f"Campus Commerce <{sender}>",
        "to": [to_address],
        "subject": " ".join(subject.split()),
        "text": body,
    }
    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "Campus-Commerce/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_SECONDS) as resp:
            return 200 <= resp.status < 300
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")
        print(f"[EMAIL ERROR] Resend HTTP {err.code} for {to_address}: {detail}")
        _print_console_email(
            to_address,
            subject,
            body,
            note=f"fallback after Resend HTTP {err.code}",
        )
        return False
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        print(f"[EMAIL ERROR] Could not send via Resend to {to_address}: {error}")
        _print_console_email(to_address, subject, body, note="fallback after Resend error")
        return False


def send_email(to_address, subject, body):
    """Send a plain-text email. Returns True on success, False on failure."""
    resend_api_key = os.environ.get("RESEND_API_KEY", "").strip()
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_password = os.environ.get("SMTP_PASSWORD", "").strip()

    if resend_api_key:
        sender = (
            os.environ.get("MAIL_FROM", "").strip()
            or (smtp_user if smtp_user and not smtp_user.lower().endswith("@gmail.com") else "")
            or "onboarding@resend.dev"
        )
        return _send_via_resend(resend_api_key, sender, to_address, subject, body)

    sender = os.environ.get("MAIL_FROM", "").strip() or smtp_user or "campus-commerce@localhost"

    # Console mode (no SMTP credentials configured)
    if not smtp_user or not smtp_password:
        _print_console_email(to_address, subject, body, note="SMTP is not configured")
        return True

    message = EmailMessage()
    message["From"] = f"Campus Commerce <{sender}>"
    message["To"] = to_address
    message["Subject"] = " ".join(subject.split())  # single line only
    message.set_content(body)

    try:
        with smtplib.SMTP(
            os.environ.get("SMTP_HOST", "smtp.gmail.com"),
            int(os.environ.get("SMTP_PORT", "587")),
            timeout=SMTP_TIMEOUT_SECONDS,
        ) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(message)
        return True

    except (smtplib.SMTPException, OSError, ValueError) as error:
        print(f"[EMAIL ERROR] Could not send to {to_address}: {error}")
        _print_console_email(to_address, subject, body, note="fallback after SMTP error")
        return False


def send_verification_email(to_address, full_name, verify_link):
    subject = "Verify your Campus Commerce account"
    body = (
        f"Hi {full_name},\n\n"
        "Thank you for signing up for Campus Commerce!\n\n"
        "Please confirm that this is your CvSU email address by opening the "
        "link below. The link is valid for 24 hours.\n\n"
        f"{verify_link}\n\n"
        "After verifying, you can log in and start browsing the marketplace.\n\n"
        "If you did not create this account, you can ignore this email.\n\n"
        "- Campus Commerce"
    )
    return send_email(to_address, subject, body)


def send_inquiry_processed_email(to_address, buyer_name, product):
    """Tell a buyer that the seller has processed their inquiry."""
    subject = f"Your inquiry for {product.product_name} has been processed"
    body = (
        f"Hi {buyer_name},\n\n"
        f"Good news! The seller has processed your inquiry for "
        f"\"{product.product_name}\" (Item ID: {product.item_id}).\n\n"
        "Please contact the seller using the contact information provided "
        "in the product listing:\n\n"
        f"    Seller:  {product.seller_name}\n"
        f"    Contact: {product.seller_contact}\n\n"
        "- Campus Commerce"
    )
    return send_email(to_address, subject, body)
