"""
mailer.py - sends the emails used by Campus Commerce.

Supports two sending backends (checked in order):
1. Resend HTTPS API (recommended on Render where SMTP ports are blocked):
       RESEND_API_KEY   your Resend API key (re_...)
       MAIL_FROM        verified sender address (e.g. onboarding@resend.dev
                        or noreply@yourdomain.com)

2. SMTP over STARTTLS (great for local development):
       SMTP_HOST        default: smtp.gmail.com
       SMTP_PORT        default: 587  (STARTTLS)
       SMTP_USER        the sending account, e.g. campuscommerce.cvsu@gmail.com
       SMTP_PASSWORD    its app password
       MAIL_FROM        optional "From" address (defaults to SMTP_USER)

If neither is configured, the app runs in console mode: the email is printed
in the terminal/logs instead of being sent.
"""

import json
import os
import smtplib
import urllib.error
import urllib.request
from email.message import EmailMessage

SMTP_TIMEOUT_SECONDS = 10
HTTP_TIMEOUT_SECONDS = 10

_has_resend = bool(os.environ.get("RESEND_API_KEY"))
_has_smtp = bool(os.environ.get("SMTP_USER") and os.environ.get("SMTP_PASSWORD"))
print(f"[MAILER] Resend configured: {_has_resend} | SMTP configured: {_has_smtp}")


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
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_SECONDS) as resp:
        return 200 <= resp.status < 300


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
        try:
            return _send_via_resend(resend_api_key, sender, to_address, subject, body)
        except (urllib.error.URLError, TimeoutError, ValueError) as error:
            print(f"[EMAIL ERROR] Could not send via Resend to {to_address}: {error}")
            return False

    sender = os.environ.get("MAIL_FROM", "").strip() or smtp_user or "campus-commerce@localhost"

    # Console mode (no email transport configured)
    if not smtp_user or not smtp_password:
        print("\n" + "=" * 60)
        print("[EMAIL - console mode, no mail transport is configured]")
        print(f"To:      {to_address}")
        print(f"Subject: {subject}")
        print("-" * 60)
        print(body)
        print("=" * 60 + "\n")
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
