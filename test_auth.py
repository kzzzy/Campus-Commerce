"""
Tests for the login system, email verification, and inquiry notification.

Run with:  python -m unittest test_auth -v
Uses a temporary folder, so your real data.json and users.json are untouched.
"""

import os
import re
import tempfile
import unittest

import app as campus
import mailer
from bst import BinarySearchTree
from users import UserStore, is_cvsu_email


class CampusCommerceAuthTests(unittest.TestCase):

    def setUp(self):
        # Work in a temp folder (save_data writes data.json to the cwd)
        self.old_cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)

        campus.users = UserStore(os.path.join(self.tmp.name, "users.json"))
        campus.products = BinarySearchTree()
        campus.last_verification_sent.clear()
        campus.app.config["TESTING"] = True

        # Capture emails instead of sending them
        self.sent = []

        def fake_send(to_address, subject, body):
            self.sent.append((to_address, subject, body))
            return True

        mailer.send_email = fake_send

    def tearDown(self):
        os.chdir(self.old_cwd)
        self.tmp.cleanup()

    # ---------- helpers ----------
    def signup(self, client, email, name="Test User", password="password123"):
        return client.post("/signup", data={
            "full_name": name, "email": email,
            "password": password, "confirm_password": password,
        }, follow_redirects=True)

    def verify_from_last_email(self, client):
        body = self.sent[-1][2]
        path = re.search(r"https?://[^/\s]+(/verify/\S+)", body).group(1)
        return client.get(path, follow_redirects=True)

    def login(self, client, email, password="password123"):
        return client.post("/login", data={"email": email, "password": password},
                           follow_redirects=True)

    def make_user(self, email, name):
        client = campus.app.test_client()
        self.signup(client, email, name)
        self.verify_from_last_email(client)
        self.login(client, email)
        return client

    # ---------- email rules ----------
    def test_only_cvsu_emails_are_valid(self):
        self.assertTrue(is_cvsu_email("juan.delacruz@cvsu.edu.ph"))
        self.assertTrue(is_cvsu_email("  Juan@CVSU.EDU.PH "))
        for bad in ["juan@gmail.com", "juan@cvsu.edu.ph.evil.com",
                    "juan@evilcvsu.edu.ph", "juan@sub.cvsu.edu.ph",
                    "a@b@cvsu.edu.ph", "juan@cvsu.edu.ph\nBcc: x@y.com", ""]:
            self.assertFalse(is_cvsu_email(bad), bad)

    # ---------- access control ----------
    def test_marketplace_requires_login(self):
        client = campus.app.test_client()
        for url in ["/", "/sell", "/dashboard", "/interest/B101"]:
            response = client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertIn("/login", response.headers["Location"])
        self.assertEqual(client.post("/process/B101").status_code, 302)
        self.assertEqual(client.get("/login").status_code, 200)
        self.assertEqual(client.get("/signup").status_code, 200)

    def test_signup_rejects_non_cvsu_email(self):
        client = campus.app.test_client()
        response = self.signup(client, "juan@gmail.com")
        self.assertIn(b"CvSU email", response.data)
        self.assertIsNone(campus.users.get("juan@gmail.com"))
        self.assertEqual(self.sent, [])

    def test_signup_rejects_short_or_mismatched_password(self):
        client = campus.app.test_client()
        self.assertIn(b"at least", self.signup(client, "a@cvsu.edu.ph", password="short").data)
        response = client.post("/signup", data={
            "full_name": "A", "email": "a@cvsu.edu.ph",
            "password": "password123", "confirm_password": "different123"})
        self.assertIn(b"do not match", response.data)

    def test_cannot_login_until_verified(self):
        client = campus.app.test_client()
        self.signup(client, "juan@cvsu.edu.ph")
        self.assertEqual(len(self.sent), 1)
        response = self.login(client, "juan@cvsu.edu.ph")
        self.assertIn(b"verify your email", response.data)
        self.assertEqual(client.get("/").status_code, 302)

        self.verify_from_last_email(client)
        response = self.login(client, "juan@cvsu.edu.ph")
        self.assertIn(b"Explore Campus Listings", response.data)

    def test_wrong_password_and_tampered_token(self):
        client = campus.app.test_client()
        self.signup(client, "juan@cvsu.edu.ph")
        self.verify_from_last_email(client)
        self.assertIn(b"Invalid email or password", self.login(client, "juan@cvsu.edu.ph", "wrongpass1").data)
        response = client.get("/verify/not-a-real-token", follow_redirects=True)
        self.assertIn(b"invalid", response.data)

    def test_expired_token(self):
        client = campus.app.test_client()
        self.signup(client, "juan@cvsu.edu.ph")
        old = campus.VERIFY_LINK_MAX_AGE
        campus.VERIFY_LINK_MAX_AGE = -1
        try:
            response = self.verify_from_last_email(client)
        finally:
            campus.VERIFY_LINK_MAX_AGE = old
        self.assertIn(b"expired", response.data)
        self.assertFalse(campus.users.get("juan@cvsu.edu.ph")["verified"])

    def test_password_is_hashed(self):
        client = campus.app.test_client()
        self.signup(client, "juan@cvsu.edu.ph")
        with open(campus.users.path) as file:
            stored = file.read()
        self.assertNotIn("password123", stored)

    def test_open_redirect_blocked(self):
        client = campus.app.test_client()
        self.signup(client, "juan@cvsu.edu.ph")
        self.verify_from_last_email(client)
        response = client.post("/login", data={
            "email": "juan@cvsu.edu.ph", "password": "password123",
            "next": "//evil.com"})
        self.assertEqual(response.headers["Location"], "/")

    def test_logout(self):
        client = self.make_user("juan@cvsu.edu.ph", "Juan")
        client.post("/logout")
        self.assertEqual(client.get("/").status_code, 302)

    # ---------- full marketplace flow (BST + Queue + email) ----------
    def test_full_flow_with_notification_email(self):
        seller = self.make_user("seller@cvsu.edu.ph", "Sally Seller")
        buyer = self.make_user("buyer@cvsu.edu.ph", "Bob Buyer")
        self.sent.clear()

        # seller lists two products; owner is recorded in the BST
        for item_id in ("B200", "A100"):
            seller.post("/sell", data={
                "item_id": item_id, "product_name": f"Item {item_id}",
                "description": "desc", "price": "100",
                "seller_name": "Sally Seller", "seller_contact": "fb.com/sally"})
        self.assertEqual([p.item_id for p in campus.products.inorder()], ["A100", "B200"])
        self.assertEqual(campus.products.search("A100").seller_email, "seller@cvsu.edu.ph")

        # two buyers queue up (FIFO)
        buyer.post("/interest/A100", data={"buyer_name": "Bob Buyer", "buyer_contact": "fb.com/bob"})
        buyer2 = self.make_user("buyer2@cvsu.edu.ph", "Carl Second")
        buyer2.post("/interest/A100", data={"buyer_name": "Carl Second", "buyer_contact": "fb.com/carl"})
        queue = campus.products.search("A100").inquiries.get_all()
        self.assertEqual([q.buyer_email for q in queue], ["buyer@cvsu.edu.ph", "buyer2@cvsu.edu.ph"])
        self.sent.clear()

        # a different user cannot process / sell / delete the seller's listing
        response = buyer.post("/process/A100", follow_redirects=True)
        self.assertIn(b"only manage your own", response.data)
        buyer.post("/mark_sold/A100")
        buyer.post("/delete/A100")
        self.assertEqual(campus.products.search("A100").status, "Available")
        self.assertEqual(len(campus.products.search("A100").inquiries.get_all()), 2)
        self.assertEqual(self.sent, [])

        # dashboard shows only own listings
        self.assertNotIn(b"A100", buyer.get("/dashboard").data)
        self.assertIn(b"A100", seller.get("/dashboard").data)

        # seller processes -> FIFO dequeue + email to the FIRST buyer only
        response = seller.post("/process/A100", follow_redirects=True)
        self.assertIn(b"notification email was sent", response.data)
        self.assertEqual(len(self.sent), 1)
        to_address, subject, body = self.sent[0]
        self.assertEqual(to_address, "buyer@cvsu.edu.ph")
        self.assertIn("Item A100", subject)
        self.assertIn("contact the seller", body)
        self.assertIn("fb.com/sally", body)
        remaining = campus.products.search("A100").inquiries.get_all()
        self.assertEqual([q.buyer_name for q in remaining], ["Carl Second"])

        # data.json round-trips the new fields
        campus.products = BinarySearchTree()
        campus.load_data()
        product = campus.products.search("A100")
        self.assertEqual(product.seller_email, "seller@cvsu.edu.ph")
        self.assertEqual(product.inquiries.peek().buyer_email, "buyer2@cvsu.edu.ph")

        # delete (BST) keeps the owner of other nodes correct
        seller.post("/delete/B200")
        self.assertIsNone(campus.products.search("B200"))
        self.assertEqual(campus.products.search("A100").seller_email, "seller@cvsu.edu.ph")

    def test_email_failure_does_not_break_processing(self):
        seller = self.make_user("seller@cvsu.edu.ph", "Sally")
        buyer = self.make_user("buyer@cvsu.edu.ph", "Bob")
        seller.post("/sell", data={
            "item_id": "A1", "product_name": "Lamp", "description": "d", "price": "5",
            "seller_name": "Sally", "seller_contact": "fb.com/sally"})
        buyer.post("/interest/A1", data={"buyer_name": "Bob", "buyer_contact": "fb.com/bob"})
        mailer.send_email = lambda *args: False
        response = seller.post("/process/A1", follow_redirects=True)
        self.assertIn(b"could not be sent", response.data)
        self.assertIn(b"fb.com/bob", response.data)
        self.assertTrue(campus.products.search("A1").inquiries.is_empty())

    def test_legacy_listing_without_owner(self):
        campus.products.insert("L1", "Old", "d", 1, "Juan", "juan@gmail.com")
        user = self.make_user("a@cvsu.edu.ph", "A")
        self.assertIn(b"Old", user.get("/").data)           # still on marketplace
        self.assertNotIn(b"L1", user.get("/dashboard").data)  # nobody manages it
        user.post("/interest/L1", data={"buyer_name": "A", "buyer_contact": "x"})
        self.assertEqual(len(campus.products.search("L1").inquiries.get_all()), 1)


if __name__ == "__main__":
    unittest.main()
