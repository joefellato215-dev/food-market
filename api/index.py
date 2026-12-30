from datetime import date, datetime, timezone
import re
import secrets

from flask import Flask, jsonify, request


app = Flask(__name__)

MAX_BODY_BYTES = 16 * 1024
app.config["MAX_CONTENT_LENGTH"] = MAX_BODY_BYTES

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


@app.after_request
def add_security_headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.errorhandler(413)
def request_too_large(error):
    return jsonify(
        success=False,
        error="Request is too large.",
    ), 413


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

    # Phase 7-B.2 intentionally does not persist orders yet.
    # Database persistence is Phase 7-C.
    response = {
        "success": True,
        "order_id": order_id,
        "status": "NEW",
        "message": "Your inquiry has been received and is ready for review.",
        "order": order,
    }

    return jsonify(response), 201
