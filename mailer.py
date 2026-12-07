"""
mailer.py - sends the emails used by Campus Commerce.

SMTP settings come from environment variables (nothing secret is stored in
the code):

    SMTP_HOST      default: smtp.gmail.com
    SMTP_PORT      default: 587  (STARTTLS)
    SMTP_USER      the sending account, e.g. campuscommerce.cvsu@gmail.com
    SMTP_PASSWORD  its app password
    MAIL_FROM      optional "From" address (defaults to SMTP_USER)

If SMTP_USER / SMTP_PASSWORD are not set, the app runs in console mode: the
email is printed in the terminal instead of being sent. This lets the whole
flow be tested and demoed without any email account.
"""

import os
import smtplib
from email.message import EmailMessage

SMTP_TIMEOUT_SECONDS = 10
print("[MAILER] SMTP configured:", bool(os.environ.get("SMTP_USER") and os.environ.get("SMTP_PASSWORD")))

def send_email(to_address, subject, body):
    """Send a plain-text email. Returns True on success, False on failure."""
    smtp_user = os.environ.get("SMTP_USER", "")
    smtp_password = os.environ.get("SMTP_PASSWORD", "")
    sender = os.environ.get("MAIL_FROM") or smtp_user or "campus-commerce@localhost"

    # Console mode (no SMTP credentials configured)
    if not smtp_user or not smtp_password:
        print("\n" + "=" * 60)
        print("[EMAIL - console mode, SMTP is not configured]")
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
