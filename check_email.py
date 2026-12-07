import os, smtplib

user = os.environ.get("SMTP_USER", "")
pw = os.environ.get("SMTP_PASSWORD", "")
print("SMTP_USER set:", bool(user), "|", user)
print("SMTP_PASSWORD length:", len(pw), "(a Gmail app password should be 16)")

to = input("Send test to which email? ").strip()

try:
    s = smtplib.SMTP("smtp.gmail.com", 587, timeout=10)
    print("1. connected")
    s.starttls()
    print("2. TLS ok")
    s.login(user, pw)
    print("3. login ok")
    s.sendmail(user, to, f"Subject: Test\nTo: {to}\n\nHello from Campus Commerce")
    print("4. SENT to", to)
    s.quit()
except Exception as e:
    print("FAILED:", type(e).__name__, e)