from datetime import date, datetime, timezone
import json
import os
import re
import secrets
import sqlite3
from pathlib import Path
from flask import Flask, jsonify, request, send_from_directory, session
from werkzeug.security import check_password_hash, generate_password_hash


app = Flask(__name__)

MAX_BODY_BYTES = 16 * 1024
app.config["MAX_CONTENT_LENGTH"] = MAX_BODY_BYTES

SESSION_SECRET = os.environ.get("FOOD_MARKET_SECRET_KEY", "").strip()

if not SESSION_SECRET:
    if os.environ.get("RENDER") == "true":
        raise RuntimeError(
            "FOOD_MARKET_SECRET_KEY must be configured in production."
        )
    SESSION_SECRET = secrets.token_hex(32)

app.config["SECRET_KEY"] = SESSION_SECRET
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = (
    os.environ.get("FOOD_MARKET_SESSION_COOKIE_SECURE", "").lower()
    == "true"
)

ALLOWED_TYPES = {
    "Regular order",
    "Party / event",
    "Bulk order",
    "Special occasion",
}

ALLOWED_PRODUCTS = {
    "Whole Lechon",
    "Lechon Belly",
    "Party Trays",
    "Special Package",
    "Other / inquire",
}

ALLOWED_FULFILLMENT = {
    "Pickup",
    "Delivery",
    "Not sure yet",
}

EMAIL_PATTERN = re.compile(
    r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
)


def clean_string(value, max_length):
    if not isinstance(value, str):
        return ""

    return " ".join(value.strip().split())[:max_length]


def validate_order(payload):
    if not isinstance(payload, dict):
        return None, "Invalid request body."

    # Honeypot field. Legitimate frontend submissions leave this empty.
    if clean_string(payload.get("website"), 200):
        return None, "Unable to process this inquiry."

    name = clean_string(payload.get("name"), 120)
    phone = clean_string(payload.get("phone"), 40)
    email = clean_string(payload.get("email"), 160)
    order_type = clean_string(payload.get("type"), 60)
    product = clean_string(payload.get("product"), 80)
    fulfillment = clean_string(payload.get("fulfillment"), 40)
    message = clean_string(payload.get("message"), 2000)

    if not name:
        return None, "Full name is required."

    if len(name) < 2:
        return None, "Please provide a valid full name."

    if not phone:
        return None, "Phone number is required."

    phone_compact = re.sub(r"[\s().+\-]", "", phone)

    if not re.fullmatch(r"\d{7,20}", phone_compact):
        return None, "Please provide a valid phone number."

    if email and not EMAIL_PATTERN.fullmatch(email):
        return None, "Please provide a valid email address."

    if order_type not in ALLOWED_TYPES:
        return None, "Please select a valid order type."

    if product not in ALLOWED_PRODUCTS:
        return None, "Please select a valid product."

    if fulfillment not in ALLOWED_FULFILLMENT:
        return None, "Please select a valid fulfillment option."

    raw_quantity = payload.get("quantity", 1)

    try:
        quantity = int(raw_quantity)
    except (TypeError, ValueError):
        return None, "Quantity must be a whole number."

    if quantity < 1 or quantity > 1000:
        return None, "Quantity must be between 1 and 1000."

    event_date = clean_string(payload.get("date"), 20)

    if event_date:
        try:
            parsed_date = date.fromisoformat(event_date)
        except ValueError:
            return None, "Please provide a valid event date."

        if parsed_date < date.today():
            return None, "Event date cannot be in the past."

    return {
        "name": name,
        "phone": phone,
        "email": email,
        "type": order_type,
        "product": product,
        "quantity": quantity,
        "date": event_date,
        "fulfillment": fulfillment,
        "message": message,
    }, None


def generate_order_id():
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    suffix = secrets.token_hex(3).upper()
    return f"FM-{stamp}-{suffix}"


def generate_product_id():
    suffix = secrets.token_hex(4).upper()
    return f"FM-P-{suffix}"


def generate_seller_id():
    suffix = secrets.token_hex(4).upper()
    return f"FM-S-{suffix}"


def normalize_email(value):
    return clean_string(value, 160).lower()


def get_current_seller_id():
    seller_id = session.get("seller_id")

    if not isinstance(seller_id, str) or not seller_id:
        return None

    return seller_id


def get_authenticated_seller(connection, seller_id):
    return connection.execute(
        """
        SELECT
            sa.seller_id,
            sa.email,
            sa.account_status,
            s.name,
            s.location,
            s.phone,
            s.messenger_url
        FROM seller_accounts AS sa
        INNER JOIN sellers AS s
            ON s.seller_id = sa.seller_id
        WHERE sa.seller_id = ?
        LIMIT 1
        """,
        (seller_id,),
    ).fetchone()


def get_current_admin_id():
    admin_id = session.get("admin_id")

    if not isinstance(admin_id, str) or not admin_id:
        return None

    return admin_id


def get_authenticated_admin(connection, admin_id):
    return connection.execute(
        """
        SELECT
            admin_id,
            email,
            account_status
        FROM admin_accounts
        WHERE admin_id = ?
        LIMIT 1
        """,
        (admin_id,),
    ).fetchone()


def require_admin_same_origin():
    origin = request.headers.get("Origin", "").strip()
    expected_origin = request.host_url.rstrip("/")

    if not origin:
        return jsonify(
            success=False,
            error="Origin header is required.",
        ), 403

    if origin.rstrip("/") != expected_origin:
        return jsonify(
            success=False,
            error="Cross-origin admin request blocked.",
        ), 403

    return None


ORDERS = []

PRODUCTS = [
    {
        "product_id": "FM-P-LECHON01",
        "name": "Whole Lechon",
        "description": "Celebration-ready roasted pork with crisp skin and flavorful meat.",
        "price": 8500,
        "available_quantity": 10,
        "category": "Lechon",
        "image": "assets/images/products/whole-lechon.webp",
        "seller_name": "Food Market",
        "seller_phone": "09610414212",
        "seller_email": "joefellato215@gmail.com",
        "seller_messenger": "https://www.facebook.com/share/1A9dtjy3Hp/",
        "location": "Cebu, Philippines",
        "fulfillment": ["Pickup", "Delivery"],
        "available": True,
    },
    {
        "product_id": "FM-P-BELLY01",
        "name": "Lechon Belly",
        "description": "Rich, tender, and packed with flavor for smaller gatherings.",
        "price": 2800,
        "available_quantity": 15,
        "category": "Lechon",
        "image": "assets/images/products/lechon-belly.webp",
        "seller_name": "Food Market",
        "seller_phone": "09610414212",
        "seller_email": "joefellato215@gmail.com",
        "seller_messenger": "https://www.facebook.com/share/1A9dtjy3Hp/",
        "location": "Cebu, Philippines",
        "fulfillment": ["Pickup", "Delivery"],
        "available": True,
    },
]


ALLOWED_PRODUCT_CATEGORIES = {
    "Lechon",
    "Party Trays",
    "Packages",
    "Other",
}

ALLOWED_PRODUCT_FULFILLMENT = {
    "Pickup",
    "Delivery",
    "Pickup / Delivery",
}


def validate_product(payload):
    if not isinstance(payload, dict):
        return None, "Invalid product request."

    name = clean_string(payload.get("name"), 120)
    description = clean_string(payload.get("description"), 500)
    seller_name = clean_string(payload.get("seller_name"), 120)
    seller_phone = clean_string(payload.get("seller_phone"), 40)
    seller_email = clean_string(payload.get("seller_email"), 160)
    seller_messenger = clean_string(payload.get("seller_messenger"), 300)
    location = clean_string(payload.get("location"), 200)
    category = clean_string(payload.get("category"), 60)
    image = clean_string(payload.get("image"), 300)

    raw_images = payload.get("images")

    if raw_images is None:
        images = [image] if image else []
    elif isinstance(raw_images, list):
        images = [
            clean_string(value, 300)
            for value in raw_images
            if isinstance(value, str) and clean_string(value, 300)
        ]
    else:
        return None, "Product images must be provided as a list."

    if len(images) > 8:
        return None, "A product can have up to 8 photos."

    if not image and images:
        image = images[0]

    if not name:
        return None, "Food name is required."

    if not description:
        return None, "Food description is required."

    if not seller_name:
        return None, "Seller name is required."

    if not seller_phone:
        return None, "Seller phone number is required."

    phone_compact = re.sub(r"[\s().+\-]", "", seller_phone)

    if not re.fullmatch(r"\d{7,20}", phone_compact):
        return None, "Please provide a valid seller phone number."

    if seller_email and (
        "@" not in seller_email
        or "." not in seller_email.split("@")[-1]
    ):
        return None, "Please provide a valid seller email address."

    if seller_messenger and not (
        seller_messenger.startswith("https://m.me/")
        or seller_messenger.startswith("https://www.facebook.com/")
    ):
        return None, "Please provide a valid seller Messenger URL."

    if not location:
        return None, "Seller location is required."

    if category not in ALLOWED_PRODUCT_CATEGORIES:
        return None, "Please select a valid product category."

    try:
        price = float(payload.get("price"))
    except (TypeError, ValueError):
        return None, "Price must be a valid number."

    if price < 0 or price > 10000000:
        return None, "Price must be between 0 and 10000000."

    try:
        available_quantity = int(payload.get("available_quantity", 0))
    except (TypeError, ValueError):
        return None, "Available quantity must be a whole number."

    if available_quantity < 0 or available_quantity > 1000000:
        return None, "Available quantity must be between 0 and 1000000."

    fulfillment = payload.get("fulfillment", "Pickup / Delivery")

    if isinstance(fulfillment, list):
        fulfillment = [
            clean_string(value, 40)
            for value in fulfillment
            if isinstance(value, str)
        ]
    else:
        fulfillment = [clean_string(fulfillment, 40)]

    if not fulfillment or any(
        value not in ALLOWED_PRODUCT_FULFILLMENT
        for value in fulfillment
    ):
        return None, "Please provide a valid fulfillment option."

    available = payload.get("available", True)

    if not isinstance(available, bool):
        return None, "Available must be true or false."

    return {
        "product_id": generate_product_id(),
        "name": name,
        "description": description,
        "price": round(price, 2),
        "available_quantity": available_quantity,
        "category": category,
        "image": image,
        "images": images,
        "seller_name": seller_name,
        "seller_phone": seller_phone,
        "seller_email": seller_email,
        "seller_messenger": seller_messenger,
        "location": location,
        "fulfillment": fulfillment,
        "available": available,
    }, None


DATABASE_PATH = Path(
    os.environ.get(
        "FOOD_MARKET_DATABASE",
        Path(__file__).resolve().parent.parent / "food_market.db",
    )
)


def connect_database():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database():
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

    with connect_database() as connection:

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS orders (
                order_id TEXT PRIMARY KEY,
                status TEXT NOT NULL DEFAULT 'NEW',
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                email TEXT,
                order_type TEXT NOT NULL,
                product TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK (
                    quantity >= 1 AND quantity <= 1000
                ),
                event_date TEXT,
                fulfillment TEXT NOT NULL,
                message TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_orders_status "
            "ON orders (status)"
        )

        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_orders_created_at "
            "ON orders (created_at DESC)"
        )

        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_orders_event_date "
            "ON orders (event_date)"
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS seller_accounts (
                seller_id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'PENDING' CHECK (
                    account_status IN ('PENDING', 'ACTIVE', 'SUSPENDED')
                ),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (seller_id)
                    REFERENCES sellers (seller_id)
                    ON DELETE CASCADE
            )
            """
        )

        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_seller_accounts_status "
            "ON seller_accounts (account_status)"
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS admin_accounts (
                admin_id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (
                    account_status IN ('ACTIVE', 'SUSPENDED')
                ),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_admin_accounts_status "
            "ON admin_accounts (account_status)"
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS sellers (
                seller_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                location TEXT NOT NULL,
                phone TEXT NOT NULL,
                email TEXT,
                messenger_url TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_sellers_name "
            "ON sellers (name)"
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
                product_id TEXT PRIMARY KEY,
                seller_id TEXT NOT NULL,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                price REAL NOT NULL CHECK (
                    price >= 0 AND price <= 10000000
                ),
                category TEXT NOT NULL,
                available_quantity INTEGER NOT NULL CHECK (
                    available_quantity >= 0 AND available_quantity <= 1000000
                ),
                fulfillment TEXT NOT NULL,
                available INTEGER NOT NULL DEFAULT 1 CHECK (
                    available IN (0, 1)
                ),
                status TEXT NOT NULL DEFAULT 'PENDING' CHECK (
                    status IN ('PENDING', 'APPROVED', 'REJECTED')
                ),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (seller_id)
                    REFERENCES sellers (seller_id)
                    ON DELETE CASCADE
            )
            """
        )

        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_products_seller_id "
            "ON products (seller_id)"
        )

        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_products_status "
            "ON products (status)"
        )

        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_products_category "
            "ON products (category)"
        )

        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_products_created_at "
            "ON products (created_at DESC)"
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS product_images (
                image_id TEXT PRIMARY KEY,
                product_id TEXT NOT NULL,
                image_url TEXT NOT NULL,
                sort_order INTEGER NOT NULL DEFAULT 0 CHECK (
                    sort_order >= 0 AND sort_order <= 7
                ),
                is_primary INTEGER NOT NULL DEFAULT 0 CHECK (
                    is_primary IN (0, 1)
                ),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (product_id)
                    REFERENCES products (product_id)
                    ON DELETE CASCADE
            )
            """
        )

        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_product_images_product_id "
            "ON product_images (product_id)"
        )

        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_product_images_sort_order "
            "ON product_images (product_id, sort_order)"
        )

        connection.commit()


initialize_database()


def persist_order(order_id, order):
    initialize_database()

    with connect_database() as connection:
        connection.execute(
            """
            INSERT INTO orders (
                order_id,
                status,
                name,
                phone,
                email,
                order_type,
                product,
                quantity,
                event_date,
                fulfillment,
                message
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_id,
                "NEW",
                order["name"],
                order["phone"],
                order["email"] or None,
                order["type"],
                order["product"],
                order["quantity"],
                order["date"] or None,
                order["fulfillment"],
                order["message"] or None,
            ),
        )

        connection.commit()

    return True


@app.after_request
def add_security_headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"

    if request.path.startswith("/api/"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; frame-ancestors 'none'"
        )
    else:
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "base-uri 'self'; "
            "object-src 'none'; "
            "frame-ancestors 'none'; "
            "script-src 'self'; "
            "style-src 'self' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' data:; "
            "connect-src 'self'; "
            "form-action 'self' https://www.facebook.com mailto: tel: sms:"
        )

    return response


@app.errorhandler(400)
def bad_request(error):
    return jsonify(
        success=False,
        error="Invalid request.",
    ), 400


@app.errorhandler(404)
def not_found(error):
    return jsonify(
        success=False,
        error="Not found.",
    ), 404


@app.errorhandler(405)
def method_not_allowed(error):
    return jsonify(
        success=False,
        error="Method not allowed.",
    ), 405


@app.errorhandler(413)
def request_too_large(error):
    return jsonify(
        success=False,
        error="Request is too large.",
    ), 413


PROJECT_ROOT = os.path.abspath(os.path.join(app.root_path, ".."))


@app.route("/", methods=["GET"])
def serve_index():
    return send_from_directory(PROJECT_ROOT, "index.html")


@app.route("/style.css", methods=["GET"])
def serve_style():
    return send_from_directory(PROJECT_ROOT, "style.css")


@app.route("/script.js", methods=["GET"])
def serve_script():
    return send_from_directory(PROJECT_ROOT, "script.js")


@app.route("/assets/<path:filename>", methods=["GET"])
def serve_asset(filename):
    return send_from_directory(
        os.path.join(PROJECT_ROOT, "assets"),
        filename,
    )


@app.route("/api/auth/register", methods=["POST"])
def seller_register():
    if not request.is_json:
        return jsonify(
            success=False,
            error="Request body must be JSON.",
        ), 400

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return jsonify(
            success=False,
            error="Invalid request body.",
        ), 400

    email = normalize_email(payload.get("email"))
    password = payload.get("password")
    name = clean_string(payload.get("name"), 120)
    location = clean_string(payload.get("location"), 200)
    phone = clean_string(payload.get("phone"), 40)
    messenger_url = clean_string(payload.get("messenger_url"), 300)

    if not email or not EMAIL_PATTERN.fullmatch(email):
        return jsonify(
            success=False,
            error="Please provide a valid email address.",
        ), 400

    if not isinstance(password, str) or len(password) < 8:
        return jsonify(
            success=False,
            error="Password must be at least 8 characters.",
        ), 400

    if len(password) > 128:
        return jsonify(
            success=False,
            error="Password is too long.",
        ), 400

    if not name:
        return jsonify(
            success=False,
            error="Seller name is required.",
        ), 400

    if not location:
        return jsonify(
            success=False,
            error="Seller location is required.",
        ), 400

    if not phone:
        return jsonify(
            success=False,
            error="Seller phone number is required.",
        ), 400

    phone_compact = re.sub(r"[\s().+\-]", "", phone)

    if not re.fullmatch(r"\d{7,20}", phone_compact):
        return jsonify(
            success=False,
            error="Please provide a valid phone number.",
        ), 400

    if messenger_url and not (
        messenger_url.startswith("https://m.me/")
        or messenger_url.startswith("https://www.facebook.com/")
    ):
        return jsonify(
            success=False,
            error="Please provide a valid Messenger URL.",
        ), 400

    seller_id = generate_seller_id()
    password_hash = generate_password_hash(password)

    try:
        with connect_database() as connection:
            existing = connection.execute(
                """
                SELECT seller_id
                FROM seller_accounts
                WHERE email = ?
                LIMIT 1
                """,
                (email,),
            ).fetchone()

            if existing:
                return jsonify(
                    success=False,
                    error="Unable to create this account.",
                ), 409

            connection.execute(
                """
                INSERT INTO sellers (
                    seller_id,
                    name,
                    location,
                    phone,
                    email,
                    messenger_url
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    seller_id,
                    name,
                    location,
                    phone,
                    email,
                    messenger_url or None,
                ),
            )

            connection.execute(
                """
                INSERT INTO seller_accounts (
                    seller_id,
                    email,
                    password_hash,
                    account_status
                )
                VALUES (?, ?, ?, 'PENDING')
                """,
                (
                    seller_id,
                    email,
                    password_hash,
                ),
            )

    except sqlite3.IntegrityError:
        return jsonify(
            success=False,
            error="Unable to create this account.",
        ), 409

    except sqlite3.Error:
        return jsonify(
            success=False,
            error="Unable to create this account right now.",
        ), 503

    return jsonify(
        success=True,
        seller_id=seller_id,
        account_status="PENDING",
        message="Seller account created and awaiting approval.",
    ), 201


@app.route("/api/auth/login", methods=["POST"])
def seller_login():
    if not request.is_json:
        return jsonify(
            success=False,
            error="Request body must be JSON.",
        ), 400

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return jsonify(
            success=False,
            error="Invalid request body.",
        ), 400

    email = normalize_email(payload.get("email"))
    password = payload.get("password")

    if not email or not EMAIL_PATTERN.fullmatch(email):
        return jsonify(
            success=False,
            error="Invalid email or password.",
        ), 401

    if not isinstance(password, str) or not password:
        return jsonify(
            success=False,
            error="Invalid email or password.",
        ), 401

    try:
        with connect_database() as connection:
            account = connection.execute(
                """
                SELECT
                    seller_id,
                    email,
                    password_hash,
                    account_status
                FROM seller_accounts
                WHERE email = ?
                LIMIT 1
                """,
                (email,),
            ).fetchone()

            if not account:
                return jsonify(
                    success=False,
                    error="Invalid email or password.",
                ), 401

            if not check_password_hash(
                account["password_hash"],
                password,
            ):
                return jsonify(
                    success=False,
                    error="Invalid email or password.",
                ), 401

            if account["account_status"] != "ACTIVE":
                return jsonify(
                    success=False,
                    error="This seller account is not active.",
                ), 403

            seller_id = account["seller_id"]

    except sqlite3.Error:
        return jsonify(
            success=False,
            error="Unable to sign in right now.",
        ), 503

    session.clear()
    session["seller_id"] = seller_id

    return jsonify(
        success=True,
        seller_id=seller_id,
        account_status="ACTIVE",
    ), 200


@app.route("/api/auth/logout", methods=["POST"])
def seller_logout():
    session.clear()

    return jsonify(
        success=True,
        message="Signed out.",
    ), 200


@app.route("/api/auth/me", methods=["GET"])
def seller_me():
    seller_id = get_current_seller_id()

    if not seller_id:
        return jsonify(
            success=False,
            authenticated=False,
        ), 401

    try:
        with connect_database() as connection:
            seller = get_authenticated_seller(
                connection,
                seller_id,
            )

            if not seller:
                session.clear()
                return jsonify(
                    success=False,
                    authenticated=False,
                ), 401

            if seller["account_status"] != "ACTIVE":
                session.clear()
                return jsonify(
                    success=False,
                    authenticated=False,
                ), 403

    except sqlite3.Error:
        return jsonify(
            success=False,
            error="Unable to verify the current session.",
        ), 503

    return jsonify(
        success=True,
        authenticated=True,
        seller={
            "seller_id": seller["seller_id"],
            "email": seller["email"],
            "name": seller["name"],
            "location": seller["location"],
            "phone": seller["phone"],
            "messenger_url": seller["messenger_url"],
            "account_status": seller["account_status"],
        },
    ), 200


@app.route("/api/admin/provision", methods=["POST"])
def admin_provision():
    origin_error = require_admin_same_origin()
    if origin_error:
        return origin_error

    provisioning_token = os.environ.get(
        "FOOD_MARKET_ADMIN_PROVISION_TOKEN",
        "",
    ).strip()

    supplied_token = request.headers.get(
        "X-Admin-Provision-Token",
        "",
    ).strip()

    if (
        not provisioning_token
        or not supplied_token
        or not secrets.compare_digest(
            supplied_token,
            provisioning_token,
        )
    ):
        return jsonify(
            success=False,
            error="Admin provisioning is not authorized.",
        ), 403

    if not request.is_json:
        return jsonify(
            success=False,
            error="Request body must be JSON.",
        ), 400

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return jsonify(
            success=False,
            error="Invalid request body.",
        ), 400

    email = normalize_email(payload.get("email"))
    password = payload.get("password")

    if not email or not EMAIL_PATTERN.fullmatch(email):
        return jsonify(
            success=False,
            error="Invalid admin email.",
        ), 400

    if email == "foodmarket@gmail.com":
        return jsonify(
            success=False,
            error="Existing admin identity cannot be replaced by this route.",
        ), 409

    designated_email = normalize_email(
        os.environ.get(
            "FOOD_MARKET_ADMIN_PROVISION_EMAIL",
            "",
        )
    )

    if (
        not designated_email
        or not EMAIL_PATTERN.fullmatch(designated_email)
        or email != designated_email
    ):
        return jsonify(
            success=False,
            error="Admin provisioning target is invalid.",
        ), 403

    if not isinstance(password, str) or len(password) < 8:
        return jsonify(
            success=False,
            error="Password must be at least 8 characters.",
        ), 400

    if len(password) > 128:
        return jsonify(
            success=False,
            error="Password is too long.",
        ), 400

    try:
        with connect_database() as connection:
            existing = connection.execute(
                """
                SELECT admin_id
                FROM admin_accounts
                WHERE email = ?
                LIMIT 1
                """,
                (designated_email,),
            ).fetchone()

            if existing:
                return jsonify(
                    success=False,
                    error="Admin provisioning target already exists.",
                ), 409

            admin_id = f"FM-A-{secrets.token_hex(4).upper()}"
            password_hash = generate_password_hash(password)

            connection.execute(
                """
                INSERT INTO admin_accounts (
                    admin_id,
                    email,
                    password_hash,
                    account_status
                )
                VALUES (?, ?, ?, 'ACTIVE')
                """,
                (
                    admin_id,
                    designated_email,
                    password_hash,
                ),
            )

            connection.commit()

    except sqlite3.IntegrityError:
        return jsonify(
            success=False,
            error="Unable to create the admin account.",
        ), 409

    except sqlite3.Error:
        return jsonify(
            success=False,
            error="Unable to provision the admin account.",
        ), 503

    return jsonify(
        success=True,
        message="Admin account created.",
        admin_id=admin_id,
        email=designated_email,
        account_status="ACTIVE",
    ), 201


@app.route("/api/admin/reset-password", methods=["POST"])
def admin_reset_password():
    origin_error = require_admin_same_origin()
    if origin_error:
        return origin_error

    reset_token = os.environ.get(
        "FOOD_MARKET_ADMIN_RESET_TOKEN",
        "",
    ).strip()

    supplied_token = request.headers.get(
        "X-Admin-Reset-Token",
        "",
    ).strip()

    if (
        not reset_token
        or not supplied_token
        or not secrets.compare_digest(
            supplied_token,
            reset_token,
        )
    ):
        return jsonify(
            success=False,
            error="Admin password reset is not authorized.",
        ), 403

    if not request.is_json:
        return jsonify(
            success=False,
            error="Request body must be JSON.",
        ), 400

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return jsonify(
            success=False,
            error="Invalid request body.",
        ), 400

    email = normalize_email(payload.get("email"))
    password = payload.get("password")

    if email != "foodmarket215@gmail.com":
        return jsonify(
            success=False,
            error="Admin password reset target is invalid.",
        ), 403

    if not isinstance(password, str) or len(password) < 8:
        return jsonify(
            success=False,
            error="Password must be at least 8 characters.",
        ), 400

    if len(password) > 128:
        return jsonify(
            success=False,
            error="Password is too long.",
        ), 400

    password_hash = generate_password_hash(password)

    try:
        with connect_database() as connection:
            result = connection.execute(
                """
                UPDATE admin_accounts
                SET password_hash = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE admin_id = ?
                  AND email = ?
                """,
                (
                    password_hash,
                    "FM-A-9400F8E8",
                    email,
                ),
            )

            if result.rowcount != 1:
                connection.rollback()
                return jsonify(
                    success=False,
                    error="Admin password reset target was not found.",
                ), 404

            connection.commit()

    except sqlite3.Error:
        return jsonify(
            success=False,
            error="Unable to reset the admin password.",
        ), 503

    return jsonify(
        success=True,
        message="Admin password updated.",
        admin_id="FM-A-9400F8E8",
        email=email,
    ), 200


@app.route("/api/admin/remove-old", methods=["POST"])
def admin_remove_old():
    origin_error = require_admin_same_origin()
    if origin_error:
        return origin_error

    removal_token = os.environ.get(
        "FOOD_MARKET_ADMIN_REMOVE_TOKEN",
        "",
    ).strip()

    supplied_token = request.headers.get(
        "X-Admin-Remove-Token",
        "",
    ).strip()

    if (
        not removal_token
        or not supplied_token
        or not secrets.compare_digest(
            supplied_token,
            removal_token,
        )
    ):
        return jsonify(
            success=False,
            error="Admin removal is not authorized.",
        ), 403

    old_admin_id = "FM-A-201C032D"
    old_admin_email = "foodmarket@gmail.com"

    replacement_admin_id = "FM-A-1FBB9981"
    replacement_admin_email = "foodmarket215@gmail.com"

    try:
        with connect_database() as connection:
            replacement = connection.execute(
                """
                SELECT
                    admin_id,
                    email,
                    account_status
                FROM admin_accounts
                WHERE admin_id = ?
                  AND email = ?
                LIMIT 1
                """,
                (
                    replacement_admin_id,
                    replacement_admin_email,
                ),
            ).fetchone()

            if not replacement:
                connection.rollback()
                return jsonify(
                    success=False,
                    error="Protected replacement admin was not found.",
                ), 409

            if replacement["account_status"] != "ACTIVE":
                connection.rollback()
                return jsonify(
                    success=False,
                    error="Protected replacement admin is not active.",
                ), 409

            old_admin = connection.execute(
                """
                SELECT
                    admin_id,
                    email
                FROM admin_accounts
                WHERE admin_id = ?
                  AND email = ?
                LIMIT 1
                """,
                (
                    old_admin_id,
                    old_admin_email,
                ),
            ).fetchone()

            if not old_admin:
                connection.rollback()
                return jsonify(
                    success=False,
                    error="Old admin removal target was not found.",
                ), 404

            result = connection.execute(
                """
                DELETE FROM admin_accounts
                WHERE admin_id = ?
                  AND email = ?
                """,
                (
                    old_admin_id,
                    old_admin_email,
                ),
            )

            if result.rowcount != 1:
                connection.rollback()
                return jsonify(
                    success=False,
                    error="Old admin removal did not affect exactly one account.",
                ), 409

            connection.commit()

    except sqlite3.Error:
        return jsonify(
            success=False,
            error="Unable to remove the old admin account.",
        ), 503

    return jsonify(
        success=True,
        message="Old admin account removed.",
        admin_id=old_admin_id,
        email=old_admin_email,
    ), 200


@app.route("/api/admin/login", methods=["POST"])
def admin_login():
    origin_error = require_admin_same_origin()
    if origin_error:
        return origin_error

    if not request.is_json:
        return jsonify(
            success=False,
            error="Request body must be JSON.",
        ), 400

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return jsonify(
            success=False,
            error="Invalid request body.",
        ), 400

    email = normalize_email(payload.get("email"))
    password = payload.get("password")

    if not email or not EMAIL_PATTERN.fullmatch(email):
        return jsonify(
            success=False,
            error="Invalid email or password.",
        ), 401

    if not isinstance(password, str) or not password:
        return jsonify(
            success=False,
            error="Invalid email or password.",
        ), 401

    try:
        with connect_database() as connection:
            account = connection.execute(
                """
                SELECT
                    admin_id,
                    email,
                    password_hash,
                    account_status
                FROM admin_accounts
                WHERE email = ?
                LIMIT 1
                """,
                (email,),
            ).fetchone()

            if not account:
                return jsonify(
                    success=False,
                    error="Invalid email or password.",
                ), 401

            if not check_password_hash(
                account["password_hash"],
                password,
            ):
                return jsonify(
                    success=False,
                    error="Invalid email or password.",
                ), 401

            if account["account_status"] != "ACTIVE":
                return jsonify(
                    success=False,
                    error="This admin account is not active.",
                ), 403

            admin_id = account["admin_id"]

    except sqlite3.Error:
        return jsonify(
            success=False,
            error="Unable to sign in right now.",
        ), 503

    session.clear()
    session["admin_id"] = admin_id

    return jsonify(
        success=True,
        admin={
            "admin_id": account["admin_id"],
            "email": account["email"],
            "account_status": account["account_status"],
        },
        admin_id=admin_id,
        account_status="ACTIVE",
    ), 200


@app.route("/api/admin/logout", methods=["POST"])
def admin_logout():
    origin_error = require_admin_same_origin()
    if origin_error:
        return origin_error

    session.clear()

    return jsonify(
        success=True,
        message="Admin signed out.",
    ), 200


@app.route("/api/admin/me", methods=["GET"])
def admin_me():
    admin_id = get_current_admin_id()

    if not admin_id:
        return jsonify(
            success=False,
            authenticated=False,
        ), 401

    try:
        with connect_database() as connection:
            admin = get_authenticated_admin(
                connection,
                admin_id,
            )

            if not admin:
                session.clear()
                return jsonify(
                    success=False,
                    authenticated=False,
                ), 401

            if admin["account_status"] != "ACTIVE":
                session.clear()
                return jsonify(
                    success=False,
                    authenticated=False,
                ), 403

    except sqlite3.Error:
        return jsonify(
            success=False,
            error="Unable to verify the current admin session.",
        ), 503

    return jsonify(
        success=True,
        authenticated=True,
        admin={
            "admin_id": admin["admin_id"],
            "email": admin["email"],
            "account_status": admin["account_status"],
        },
    ), 200


@app.route("/api/admin/products", methods=["GET"])
def admin_products_get():
    admin_id = get_current_admin_id()

    if not admin_id:
        return jsonify(
            success=False,
            error="Admin authentication required.",
        ), 401

    try:
        with connect_database() as connection:
            admin = get_authenticated_admin(connection, admin_id)

            if not admin:
                session.clear()
                return jsonify(
                    success=False,
                    error="Admin account was not found.",
                ), 401

            if admin["account_status"] != "ACTIVE":
                session.clear()
                return jsonify(
                    success=False,
                    error="This admin account is not active.",
                ), 403

            rows = connection.execute(
                """
                SELECT
                    p.product_id,
                    p.name,
                    p.description,
                    p.price,
                    p.available_quantity,
                    p.category,
                    p.fulfillment,
                    p.available,
                    p.status,
                    p.created_at,
                    p.updated_at,
                    s.seller_id,
                    s.name AS seller_name,
                    s.location AS seller_location,
                    s.phone AS seller_phone,
                    s.email AS seller_email,
                    s.messenger_url AS seller_messenger
                FROM products AS p
                INNER JOIN sellers AS s
                    ON s.seller_id = p.seller_id
                ORDER BY
                    CASE p.status
                        WHEN 'PENDING' THEN 0
                        WHEN 'REJECTED' THEN 1
                        WHEN 'APPROVED' THEN 2
                        ELSE 3
                    END,
                    p.created_at DESC
                """
            ).fetchall()

    except sqlite3.Error:
        return jsonify(
            success=False,
            error="Unable to load moderation products right now.",
        ), 503

    return jsonify(
        success=True,
        count=len(rows),
        products=[
            {
                "product_id": row["product_id"],
                "name": row["name"],
                "description": row["description"],
                "price": row["price"],
                "available_quantity": row["available_quantity"],
                "category": row["category"],
                "fulfillment": json.loads(row["fulfillment"])
                if row["fulfillment"]
                else [],
                "available": bool(row["available"]),
                "status": row["status"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "seller": {
                    "seller_id": row["seller_id"],
                    "name": row["seller_name"],
                    "location": row["seller_location"],
                    "phone": row["seller_phone"],
                    "email": row["seller_email"] or "",
                    "messenger_url": row["seller_messenger"] or "",
                },
            }
            for row in rows
        ],
    ), 200


def moderate_product(product_id, target_status):
    admin_id = get_current_admin_id()

    if not admin_id:
        return jsonify(
            success=False,
            error="Admin authentication required.",
        ), 401

    if not isinstance(product_id, str) or not product_id.strip():
        return jsonify(
            success=False,
            error="Product ID is required.",
        ), 400

    try:
        with connect_database() as connection:
            admin = get_authenticated_admin(connection, admin_id)

            if not admin:
                session.clear()
                return jsonify(
                    success=False,
                    error="Admin account was not found.",
                ), 401

            if admin["account_status"] != "ACTIVE":
                session.clear()
                return jsonify(
                    success=False,
                    error="This admin account is not active.",
                ), 403

            product = connection.execute(
                """
                SELECT product_id, status
                FROM products
                WHERE product_id = ?
                LIMIT 1
                """,
                (product_id.strip(),),
            ).fetchone()

            if not product:
                return jsonify(
                    success=False,
                    error="Product was not found.",
                ), 404

            if product["status"] != "PENDING":
                return jsonify(
                    success=False,
                    error="Only pending products can be moderated.",
                ), 409

            connection.execute(
                """
                UPDATE products
                SET status = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE product_id = ?
                  AND status = 'PENDING'
                """,
                (target_status, product_id.strip()),
            )

            connection.commit()

    except sqlite3.Error:
        return jsonify(
            success=False,
            error="Unable to update product moderation status.",
        ), 503

    return jsonify(
        success=True,
        product_id=product_id.strip(),
        status=target_status,
    ), 200


@app.route("/api/admin/products/<product_id>/approve", methods=["POST"])
def admin_product_approve(product_id):
    origin_error = require_admin_same_origin()
    if origin_error:
        return origin_error

    return moderate_product(product_id, "APPROVED")


@app.route("/api/admin/products/<product_id>/reject", methods=["POST"])
def admin_product_reject(product_id):
    origin_error = require_admin_same_origin()
    if origin_error:
        return origin_error

    return moderate_product(product_id, "REJECTED")


@app.route("/api/products", methods=["GET"])
def products_get():
    products = list(PRODUCTS)

    try:
        with connect_database() as connection:
            rows = connection.execute(
                """
                SELECT
                    p.product_id,
                    p.name,
                    p.description,
                    p.price,
                    p.available_quantity,
                    p.category,
                    p.fulfillment,
                    p.available,
                    s.name AS seller_name,
                    s.phone AS seller_phone,
                    s.email AS seller_email,
                    s.messenger_url AS seller_messenger,
                    s.location AS location
                FROM products AS p
                INNER JOIN sellers AS s
                    ON s.seller_id = p.seller_id
                WHERE p.status = 'APPROVED'
                  AND p.available = 1
                ORDER BY p.created_at DESC
                """
            ).fetchall()

            existing_ids = {
                product.get("product_id")
                for product in products
            }

            for row in rows:
                if row["product_id"] in existing_ids:
                    continue

                try:
                    fulfillment = json.loads(row["fulfillment"])
                except (TypeError, json.JSONDecodeError):
                    fulfillment = ["Pickup / Delivery"]

                if not isinstance(fulfillment, list):
                    fulfillment = [str(fulfillment)]

                products.append(
                    {
                        "product_id": row["product_id"],
                        "name": row["name"],
                        "description": row["description"],
                        "price": row["price"],
                        "available_quantity": row["available_quantity"],
                        "category": row["category"],
                        "image": "",
                        "images": [],
                        "seller_name": row["seller_name"],
                        "seller_phone": row["seller_phone"],
                        "seller_email": row["seller_email"] or "",
                        "seller_messenger": row["seller_messenger"] or "",
                        "location": row["location"],
                        "fulfillment": fulfillment,
                        "available": bool(row["available"]),
                    }
                )

    except sqlite3.Error:
        return jsonify(
            success=False,
            error="Unable to load products right now.",
        ), 503

    return jsonify(
        success=True,
        count=len(products),
        products=products,
    ), 200


@app.route("/api/products", methods=["POST"])
def products_create():
    seller_id = get_current_seller_id()

    if not seller_id:
        return jsonify(
            success=False,
            error="Authentication required.",
        ), 401

    try:
        with connect_database() as connection:
            seller = get_authenticated_seller(connection, seller_id)

            if seller is None:
                session.clear()
                return jsonify(
                    success=False,
                    error="Authenticated seller was not found.",
                ), 401

            if seller["account_status"] != "ACTIVE":
                session.clear()
                return jsonify(
                    success=False,
                    error="This seller account is not active.",
                ), 403

            if not request.is_json:
                return jsonify(
                    success=False,
                    error="Request body must be JSON.",
                ), 400

            payload = request.get_json(silent=True)

            if not isinstance(payload, dict):
                return jsonify(
                    success=False,
                    error="Request body must be valid JSON.",
                ), 400

            if "seller_id" in payload:
                return jsonify(
                    success=False,
                    error="Seller identity is controlled by the authenticated session.",
                ), 400

            if payload.get("image") or payload.get("images"):
                return jsonify(
                    success=False,
                    error="Product images are not available through this endpoint yet.",
                ), 400

            server_payload = dict(payload)

            server_payload["seller_name"] = seller["name"]
            server_payload["seller_phone"] = seller["phone"]
            server_payload["seller_email"] = seller["email"]
            server_payload["seller_messenger"] = seller["messenger_url"] or ""
            server_payload["location"] = seller["location"]
            server_payload["available"] = True
            server_payload["image"] = ""
            server_payload["images"] = []

            product, error = validate_product(server_payload)

            if error:
                return jsonify(
                    success=False,
                    error=error,
                ), 400

            connection.execute(
                """
                INSERT INTO products (
                    product_id,
                    seller_id,
                    name,
                    description,
                    price,
                    category,
                    available_quantity,
                    fulfillment,
                    available,
                    status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    product["product_id"],
                    seller["seller_id"],
                    product["name"],
                    product["description"],
                    product["price"],
                    product["category"],
                    product["available_quantity"],
                    json.dumps(product["fulfillment"]),
                    1,
                    "PENDING",
                ),
            )

            return jsonify(
                success=True,
                message="Product submitted for approval.",
                product={
                    "product_id": product["product_id"],
                    "seller_id": seller["seller_id"],
                    "name": product["name"],
                    "description": product["description"],
                    "price": product["price"],
                    "available_quantity": product["available_quantity"],
                    "category": product["category"],
                    "fulfillment": product["fulfillment"],
                    "available": True,
                    "status": "PENDING",
                },
            ), 201

    except sqlite3.IntegrityError:
        return jsonify(
            success=False,
            error="Unable to create this product.",
        ), 409
    except sqlite3.Error:
        return jsonify(
            success=False,
            error="Unable to save this product right now.",
        ), 503


@app.route("/api/orders", methods=["GET"])
def orders_get():
    return jsonify(
        success=False,
        error="Method not allowed.",
    ), 405


@app.route("/api/orders", methods=["POST"])
def create_order():
    if not request.is_json:
        return jsonify(
            success=False,
            error="Request body must be JSON.",
        ), 400

    payload = request.get_json(silent=True)

    if payload is None:
        return jsonify(
            success=False,
            error="Request body must be valid JSON.",
        ), 400

    order, error = validate_order(payload)

    if error:
        return jsonify(
            success=False,
            error=error,
        ), 400

    order_id = generate_order_id()

    try:
        persisted = persist_order(order_id, order)
    except sqlite3.Error:
        return jsonify(
            success=False,
            error="We couldn't save your inquiry right now. Please try again.",
        ), 503

    if not persisted:
        return jsonify(
            success=False,
            error="Order service is not configured.",
        ), 503

    response = {
        "success": True,
        "order_id": order_id,
        "status": "NEW",
        "message": "Your inquiry has been received and is ready for review.",
    }

    return jsonify(response), 201
