"""
users.py - account storage and CvSU email validation for Campus Commerce.

Accounts are kept in users.json (separate from data.json, so the BST/Queue
data format is not affected). Passwords are never stored in plain text.
"""

import json
import os
import re
import threading
from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

# Only emails under this domain may sign up.
ALLOWED_EMAIL_DOMAIN = "cvsu.edu.ph"

MIN_PASSWORD_LENGTH = 8

_EMAIL_PATTERN = re.compile(
    r"[a-z0-9][a-z0-9._%+\-]*@" + re.escape(ALLOWED_EMAIL_DOMAIN)
)


def normalize_email(email):
    """Trim and lowercase an email so lookups are consistent."""
    return (email or "").strip().lower()


def is_cvsu_email(email):
    """True only for addresses that end exactly in @cvsu.edu.ph."""
    return _EMAIL_PATTERN.fullmatch(normalize_email(email)) is not None


class UserStore:
    """Small JSON-backed account store (email -> account record)."""

    def __init__(self, path):
        self.path = path
        self._lock = threading.Lock()
        self._users = {}
        self._load()

    # ---------- persistence ----------
    def _load(self):
        if not os.path.exists(self.path):
            return
        with open(self.path, "r", encoding="utf-8-sig") as file:
            self._users = {u["email"]: u for u in json.load(file)}

    def _save(self):
        # Write to a temp file first so a crash cannot corrupt users.json.
        temp_path = self.path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(list(self._users.values()), file, indent=4)
        os.replace(temp_path, self.path)

    # ---------- queries ----------
    def get(self, email):
        return self._users.get(normalize_email(email))

    # ---------- changes ----------
    def create(self, email, full_name, password):
        """Create an unverified account. Returns the record, or None if the
        email is already registered."""
        email = normalize_email(email)

        with self._lock:
            if email in self._users:
                return None

            user = {
                "email": email,
                "full_name": full_name.strip(),
                "password_hash": generate_password_hash(password),
                "verified": False,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            self._users[email] = user
            self._save()
            return user

    def mark_verified(self, email):
        with self._lock:
            user = self._users.get(normalize_email(email))

            if user is None:
                return False

            user["verified"] = True
            self._save()
            return True

    def check_password(self, email, password):
        """Return the user if the password is correct, otherwise None."""
        user = self.get(email)

        if user and check_password_hash(user["password_hash"], password):
            return user

        return None
