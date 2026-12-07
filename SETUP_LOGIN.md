# Login + Email Notification: Setup

## New / changed files
New:      users.py, mailer.py, test_auth.py,
          templates/login.html, signup.html, resend_verification.html, _user_menu.html
Changed:  app.py, bst.py, queue.py (optional fields only),
          templates/index.html, dashboard.html, sell_item.html, interest.html,
          static/css/style.css (appended at the bottom)

## Run without email (testing / demo)
    python app.py
Emails are printed in the terminal (including the verification link).

## Run with real email (Gmail example)
1. Use a Gmail account with 2-Step Verification, then create an "App password".
2. PowerShell:
       $env:SMTP_USER="yourgmail@gmail.com"
       $env:SMTP_PASSWORD="your-16-char-app-password"
       python app.py
   (Other SMTP providers: also set SMTP_HOST and SMTP_PORT.)
3. If the app is not opened at http://127.0.0.1:5000, set APP_BASE_URL
   so verification links point to the right address.

## Do not upload / commit
    .secret_key   (signs sessions and verification links; auto-generated)
    users.json    (accounts)
    SMTP_PASSWORD (never put it in the code)

## Tests
    python -m unittest test_auth -v
    python test_bst.py
    python test_queue.py
