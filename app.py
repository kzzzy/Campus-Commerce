import json
import os
import secrets
import time
import uuid
from flask import (Flask, render_template, request, redirect, url_for,
                   flash, session)
from itsdangerous import (URLSafeTimedSerializer, BadSignature,
                          SignatureExpired)

from bst import BinarySearchTree
from inquiry_queue import InquiryQueue
from users import (UserStore, normalize_email, is_cvsu_email,
                   ALLOWED_EMAIL_DOMAIN, MIN_PASSWORD_LENGTH)
from mailer import (send_verification_email, send_inquiry_processed_email,
                    send_new_inquiry_email)
from db import (init_db, fetch_users, replace_users, fetch_products,
                replace_products)
from storage import save_listing_image

app = Flask(__name__)

init_db()


def load_secret_key():
    """The secret key signs login sessions and email-verification links, so it
    must not be a value that is public in the source code. Use the SECRET_KEY
    environment variable if set; otherwise generate a random key once and keep
    it in .secret_key (do not upload this file)."""
    key = os.environ.get("SECRET_KEY")

    if key:
        return key

    key_path = os.path.join(app.root_path, ".secret_key")

    if os.path.exists(key_path):
        with open(key_path, "r", encoding="utf-8") as file:
            return file.read().strip()

    key = secrets.token_hex(32)

    with open(key_path, "w", encoding="utf-8") as file:
        file.write(key)

    return key


app.secret_key = load_secret_key()
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# Email-verification links are valid for 24 hours
VERIFY_LINK_MAX_AGE = 24 * 60 * 60
verify_serializer = URLSafeTimedSerializer(app.secret_key, salt="verify-email")

# Registered accounts
users = UserStore(os.path.join(app.root_path, "users.json"))

# Product data file (local fallback / backup)
DATA_PATH = os.path.join(app.root_path, "data.json")

# Product image upload settings
UPLOAD_FOLDER = os.path.join(app.root_path, "static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def _get_users_dict():
    if hasattr(users, "_users") and isinstance(users._users, dict):
        return users._users
    if hasattr(users, "users") and isinstance(users.users, dict):
        return users.users
    if hasattr(users, "to_dict") and callable(users.to_dict):
        data = users.to_dict()
        if isinstance(data, dict):
            return data
    return None


def sync_users_to_db():
    users_dict = _get_users_dict()
    if users_dict is not None:
        if hasattr(users, "_lock"):
            with users._lock:
                snapshot = dict(users_dict)
        else:
            snapshot = dict(users_dict)
        replace_users(snapshot)


# Create the product BST
products = BinarySearchTree()


def save_data():
    all_products = products.inorder()

    data = []

    for product in all_products:
        inquiries = product.inquiries.get_all()

        product_data = {
            "item_id": product.item_id,
            "product_name": product.product_name,
            "description": product.description,
            "price": product.price,
            "seller_name": product.seller_name,
            "seller_contact": product.seller_contact,
            "seller_email": product.seller_email,
            "image_filename": product.image_filename,
            "status": product.status,
            "inquiries": [
                {
                    "item_id": inquiry.item_id,
                    "buyer_name": inquiry.buyer_name,
                    "buyer_contact": inquiry.buyer_contact,
                    "buyer_email": inquiry.buyer_email,
                }
                for inquiry in inquiries
            ],
        }

        data.append(product_data)

    replace_products(data)
    sync_users_to_db()

    with open(DATA_PATH, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4)


def load_data():
    db_users = fetch_users()
    if db_users:
        users_dict = _get_users_dict()
        if users_dict is not None:
            if hasattr(users, "_lock"):
                with users._lock:
                    users_dict.update(db_users)
            else:
                users_dict.update(db_users)

    db_products = fetch_products()
    if db_products:
        data = db_products
    else:
        if not os.path.exists(DATA_PATH):
            return
        with open(DATA_PATH, "r", encoding="utf-8-sig") as file:
            data = json.load(file)

    for item in data:
        products.insert(
            item["item_id"],
            item["product_name"],
            item["description"],
            item["price"],
            item["seller_name"],
            item["seller_contact"],
            item.get("image_filename"),
            item.get("seller_email"),
        )

        product = products.search(item["item_id"])
        product.status = item.get("status", "Available")

        for inquiry in item.get("inquiries", []):
            product.inquiries.enqueue(
                inquiry.get("item_id", item["item_id"]),
                inquiry.get("buyer_name", ""),
                inquiry.get("buyer_contact", ""),
                inquiry.get("buyer_email", ""),
            )


load_data()

# Separate inquiry queue for each product
inquiry_queues = {}

# =========================================================
# LOGIN SYSTEM (CvSU accounts only)
# =========================================================

# Pages that can be opened without logging in
PUBLIC_ENDPOINTS = {
    "login", "signup", "verify_email", "resend_verification", "static"
}

# Minimum seconds between verification emails to the same address
RESEND_COOLDOWN_SECONDS = 60
last_verification_sent = {}


def current_user():
    """Return the logged-in (and verified) user, or None."""
    email = session.get("user_email")

    if not email:
        return None

    user = users.get(email)

    if user is None or not user["verified"]:
        session.clear()
        return None

    return user


def owns_listing(product, user):
    """A listing can only be managed by the account that created it.
    Legacy listings (created before login existed) have no owner."""
    return product.seller_email is not None and product.seller_email == user["email"]


def safe_next_url(target):
    """Only allow redirects back to pages inside this site."""
    if (target and target.startswith("/")
            and not target.startswith("//") and "\\" not in target):
        return target

    return None


def send_verification(user):
    """Email a fresh verification link. Returns True if it was sent."""
    token = verify_serializer.dumps(user["email"])

    base_url = os.environ.get("APP_BASE_URL", "").rstrip("/")

    if base_url:
        link = base_url + url_for("verify_email", token=token)
    else:
        link = url_for("verify_email", token=token, _external=True)

    last_verification_sent[user["email"]] = time.time()

    return send_verification_email(user["email"], user["full_name"], link)


def can_send_verification(email):
    last_sent = last_verification_sent.get(email, 0)
    return time.time() - last_sent >= RESEND_COOLDOWN_SECONDS


@app.context_processor
def inject_current_user():
    # Makes {{ current_user }} available in every template
    return {"current_user": current_user()}


@app.before_request
def require_login():
    """Every page except the public ones needs a verified, logged-in user."""
    if request.endpoint is None or request.endpoint in PUBLIC_ENDPOINTS:
        return None

    if current_user() is not None:
        return None

    flash("Please log in with your CvSU account to continue.", "error")

    if request.method == "GET":
        return redirect(url_for("login", next=request.full_path.rstrip("?")))

    return redirect(url_for("login"))


@app.route("/signup", methods=["GET", "POST"])
def signup():

    if current_user() is not None:
        return redirect(url_for("home"))

    full_name = ""
    email = ""

    if request.method == "POST":

        full_name = request.form.get("full_name", "").strip()
        email = normalize_email(request.form.get("email"))
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not full_name or not email or not password or not confirm_password:
            flash("Please complete all required fields.", "error")

        elif len(full_name) > 100:
            flash("Name is too long (maximum of 100 characters).", "error")

        elif not is_cvsu_email(email):
            flash(
                f"Please sign up using your CvSU email "
                f"(name@{ALLOWED_EMAIL_DOMAIN}).",
                "error"
            )

        elif len(password) < MIN_PASSWORD_LENGTH:
            flash(
                f"Password must be at least {MIN_PASSWORD_LENGTH} characters.",
                "error"
            )

        elif password != confirm_password:
            flash("Passwords do not match.", "error")

        else:
            user = users.create(email, full_name, password)

            if user is None:
                existing = users.get(email)

                if existing and not existing["verified"]:
                    if can_send_verification(email):
                        send_verification(existing)

                    flash(
                        "This email is already registered but not yet "
                        "verified. We sent a new verification link to your "
                        "inbox.",
                        "success"
                    )
                else:
                    flash(
                        "This email is already registered. Please log in.",
                        "error"
                    )

                return redirect(url_for("login"))

            sync_users_to_db()

            if send_verification(user):
                flash(
                    f"Account created! We sent a verification link to "
                    f"{email}. Please verify your email, then log in.",
                    "success"
                )
            else:
                flash(
                    "Account created, but the verification email could not "
                    "be sent. Please use \"Resend verification email\".",
                    "error"
                )

            return redirect(url_for("login"))

    return render_template(
        "signup.html",
        full_name=full_name,
        email=email,
        email_domain=ALLOWED_EMAIL_DOMAIN,
        min_password_length=MIN_PASSWORD_LENGTH
    )


@app.route("/verify/<token>")
def verify_email(token):

    try:
        email = verify_serializer.loads(token, max_age=VERIFY_LINK_MAX_AGE)

    except SignatureExpired:
        flash(
            "This verification link has expired. Please request a new one.",
            "error"
        )
        return redirect(url_for("resend_verification"))

    except BadSignature:
        flash("This verification link is invalid.", "error")
        return redirect(url_for("login"))

    user = users.get(email)

    if user is None:
        flash("This verification link is invalid.", "error")
    elif user["verified"]:
        flash("Your email is already verified. You can log in.", "success")
    else:
        users.mark_verified(email)
        sync_users_to_db()
        flash("Email verified! You can now log in.", "success")

    return redirect(url_for("login"))


@app.route("/resend-verification", methods=["GET", "POST"])
def resend_verification():

    if request.method == "POST":

        email = normalize_email(request.form.get("email"))
        user = users.get(email)

        if user and not user["verified"] and can_send_verification(email):
            send_verification(user)

        # Same message for every case so the page does not reveal which
        # emails are registered.
        flash(
            "If that email has an unverified account, a new verification "
            "link has been sent.",
            "success"
        )
        return redirect(url_for("login"))

    return render_template(
        "resend_verification.html",
        email=normalize_email(request.args.get("email"))
    )


@app.route("/login", methods=["GET", "POST"])
def login():

    if current_user() is not None:
        return redirect(url_for("home"))

    next_url = safe_next_url(request.values.get("next"))
    email = ""

    if request.method == "POST":

        email = normalize_email(request.form.get("email"))
        password = request.form.get("password", "")

        user = users.check_password(email, password)

        if user is None:
            flash("Invalid email or password.", "error")

        elif not user["verified"]:
            flash(
                "Please verify your email first. Check your CvSU inbox for "
                "the verification link.",
                "error"
            )

        else:
            session.clear()
            session["user_email"] = user["email"]
            flash(f"Welcome, {user['full_name']}!", "success")
            return redirect(next_url or url_for("home"))

    return render_template("login.html", email=email, next_url=next_url)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


@app.route("/")
def home():

    all_products = products.inorder()

    return render_template(
        "index.html",
        products=all_products
    )


@app.route("/sell", methods=["GET", "POST"])
def sell_item():

    if request.method == "POST":

        item_id = request.form.get("item_id", "").strip().upper()
        product_name = request.form.get("product_name", "").strip()
        description = request.form.get("description", "").strip()
        seller_name = request.form.get("seller_name", "").strip()
        seller_contact = request.form.get("seller_contact", "").strip()
        price_text = request.form.get("price", "").strip()

        image = request.files.get("product_image")
        image_filename = None

        # Check required fields
        if not all([item_id, product_name, description,
                    seller_name, seller_contact, price_text]):

            flash("Please complete all required fields.", "error")
            return redirect(url_for("sell_item"))

        # Validate uploaded image
        if image and image.filename:
            if not allowed_file(image.filename):
                flash(
                    "Invalid image format. Please upload PNG, JPG, JPEG, or WEBP.",
                    "error"
                )
                return redirect(url_for("sell_item"))

        # Validate price
        try:
            price = float(price_text)

            if price < 0:
                flash("Price cannot be negative.", "error")
                return redirect(url_for("sell_item"))

        except ValueError:
            flash("Please enter a valid price.", "error")
            return redirect(url_for("sell_item"))

        # Insert product into BST
        success = products.insert(
            item_id,
            product_name,
            description,
            price,
            seller_name,
            seller_contact,
            image_filename,
            current_user()["email"]
        )

        if success:

            # Save uploaded image to Cloudinary (or local UPLOAD_FOLDER fallback)
            if image and image.filename:
                saved_image, _ = save_listing_image(image, upload_folder=UPLOAD_FOLDER)
                if saved_image:
                    product = products.search(item_id)
                    product.image_filename = saved_image

            save_data()
            flash("Product successfully added!", "success")

        else:
            flash(
                "Item ID already exists. Please use another ID.",
                "error"
            )

        return redirect(url_for("sell_item"))

    return render_template("sell_item.html")


@app.route("/interest/<item_id>", methods=["GET", "POST"])
def express_interest(item_id):

    item_id = item_id.upper()

    # Check if the product exists in the BST
    product = products.search(item_id)

    if product is None:
        flash("Product not found.", "error")
        return redirect(url_for("home"))

    if product.status == "Sold":
        flash("This product is already sold.", "error")
        return redirect(url_for("home"))

    if request.method == "POST":

        buyer_name = request.form.get("buyer_name", "").strip()
        buyer_contact = request.form.get("buyer_contact", "").strip()
        if not buyer_name or not buyer_contact:
            flash("Please complete all required fields.", "error")
            return redirect(url_for("express_interest", item_id=item_id))

        # Add the buyer inquiry to this product's queue
        product.inquiries.enqueue(
            item_id,
            buyer_name,
            buyer_contact,
            current_user()["email"]
        )

        buyer_email = current_user()["email"]
        save_data()

        if product.seller_email:
            if send_new_inquiry_email(
                product.seller_email,
                product.seller_name,
                buyer_name,
                buyer_contact,
                buyer_email,
                product,
            ):
                flash(
                    "Your interest has been submitted and the seller has been notified!",
                    "success",
                )
            else:
                flash(
                    "Your interest has been submitted! (Seller email notification could not be delivered.)",
                    "success",
                )
        else:
            flash("Your interest has been submitted successfully!", "success")

        return redirect(url_for("home"))

    return render_template("interest.html", product=product, user=current_user())


@app.route("/dashboard")
def seller_dashboard():

    user = current_user()

    # Sellers only see (and manage) their own listings
    all_products = [
        product for product in products.inorder()
        if owns_listing(product, user)
    ]

    return render_template(
        "dashboard.html",
        products=all_products
    )


@app.route("/process/<item_id>", methods=["POST"])
def process_inquiry(item_id):
    item_id = item_id.upper()

    # Find the product in the BST
    product = products.search(item_id)

    if product is None:
        flash("Product not found.", "error")
        return redirect(url_for("seller_dashboard"))

    if not owns_listing(product, current_user()):
        flash("You can only manage your own listings.", "error")
        return redirect(url_for("seller_dashboard"))

    # Remove the oldest inquiry from the Queue
    processed_inquiry = product.inquiries.dequeue()

    if processed_inquiry is None:
        flash("There are no inquiries to process.", "error")
    else:
        save_data()

        # Automatically email the buyer that the inquiry was processed
        if not processed_inquiry.buyer_email:
            flash(
                f"Inquiry from {processed_inquiry.buyer_name} has been "
                f"processed! (No email on file, so no notification was sent.)",
                "success"
            )

        elif send_inquiry_processed_email(
                processed_inquiry.buyer_email,
                processed_inquiry.buyer_name,
                product):
            flash(
                f"Inquiry from {processed_inquiry.buyer_name} has been "
                f"processed! A notification email was sent to the buyer.",
                "success"
            )

        else:
            flash(
                f"Inquiry from {processed_inquiry.buyer_name} has been "
                f"processed, but the notification email could not be sent. "
                f"Please contact the buyer directly: "
                f"{processed_inquiry.buyer_contact}",
                "error"
            )

    return redirect(url_for("seller_dashboard"))


@app.route("/mark_sold/<item_id>", methods=["POST"])
def mark_sold(item_id):
    item_id = item_id.upper()
    product = products.search(item_id)

    if product is None:
        flash("Product not found.", "error")
        return redirect(url_for("seller_dashboard"))

    if not owns_listing(product, current_user()):
        flash("You can only manage your own listings.", "error")
        return redirect(url_for("seller_dashboard"))

    if product.status == "Sold":
        flash("This product is already marked as sold.", "error")
    else:
        product.status = "Sold"
        save_data()
        flash(f"{product.product_name} has been marked as sold!", "success")

    return redirect(url_for("seller_dashboard"))


@app.route("/delete/<item_id>", methods=["POST"])
def delete_product(item_id):
    item_id = item_id.upper()

    product = products.search(item_id)

    if product is None:
        flash("Product not found.", "error")
    elif not owns_listing(product, current_user()):
        flash("You can only manage your own listings.", "error")
    else:
        products.delete(item_id)
        save_data()
        flash("Product successfully deleted!", "success")

    return redirect(url_for("seller_dashboard"))


if __name__ == "__main__":
    app.run(debug=True, use_reloader=False)
