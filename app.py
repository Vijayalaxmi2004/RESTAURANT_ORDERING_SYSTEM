import os
import hmac
import hashlib
import sqlite3
from functools import wraps
from datetime import datetime
from io import BytesIO

from flask import Flask, render_template, request, jsonify, session, redirect, url_for, flash, send_file
from werkzeug.security import check_password_hash, generate_password_hash

try:
    import razorpay
except ImportError:
    razorpay = None

try:
    import qrcode
except ImportError:
    qrcode = None

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET", "change-this-secret-before-deployment")
DB_PATH = os.path.join(os.path.dirname(__file__), "restaurant.db")
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "owner")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "owner123")
RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "")
CURRENCY = "INR"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                price REAL NOT NULL,
                image TEXT DEFAULT '',
                category TEXT DEFAULT 'Main Course',
                available INTEGER DEFAULT 1
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_name TEXT NOT NULL,
                table_number TEXT DEFAULT '',
                items_json TEXT NOT NULL,
                total REAL NOT NULL,
                payment_method TEXT NOT NULL,
                payment_status TEXT DEFAULT 'Pending',
                order_status TEXT DEFAULT 'Received',
                razorpay_order_id TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
        """)
        count = db.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        if count == 0:
            sample = [
                ("Paneer Butter Masala", "Creamy tomato gravy with soft paneer.", 220, "https://images.unsplash.com/photo-1631452180519-c014fe946bc7?w=700", "Main Course", 1),
                ("Veg Biryani", "Fragrant basmati rice with vegetables and spices.", 180, "https://images.unsplash.com/photo-1589302168068-964664d93dc0?w=700", "Rice", 1),
                ("Masala Dosa", "Crispy dosa served with chutney and sambar.", 100, "https://images.unsplash.com/photo-1668236543090-82eba5ee5976?w=700", "South Indian", 1),
                ("Margherita Pizza", "Classic pizza with tomato, basil and cheese.", 249, "https://images.unsplash.com/photo-157 pizza", "Fast Food", 1),
                ("French Fries", "Golden crispy salted fries.", 99, "https://images.unsplash.com/photo-1573080496219-bb080dd4f877?w=700", "Sides", 1),
                ("Chocolate Brownie", "Warm chocolate brownie dessert.", 120, "https://images.unsplash.com/photo-160 brownie", "Desserts", 1),
            ]
            # Replace deliberately generic image URLs with working photo URLs.
            sample[3] = ("Margherita Pizza", "Classic pizza with tomato, basil and cheese.", 249, "https://images.unsplash.com/photo-1571407970349-bc81e7e96d47?w=700", "Fast Food", 1)
            sample[5] = ("Chocolate Brownie", "Warm chocolate brownie dessert.", 120, "https://images.unsplash.com/photo-1606313564200-e75d5e30476c?w=700", "Desserts", 1)
            db.executemany(
                "INSERT INTO items (name, description, price, image, category, available) VALUES (?, ?, ?, ?, ?, ?)",
                sample
            )


def owner_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("owner_logged_in"):
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper


@app.route("/")
def menu():
    with get_db() as db:
        items = db.execute("SELECT * FROM items ORDER BY category, name").fetchall()
    return render_template("menu.html", items=items, restaurant_name="Saffron & Stone")


@app.route("/api/items")
def api_items():
    with get_db() as db:
        rows = db.execute("SELECT * FROM items ORDER BY category, name").fetchall()
    return jsonify([dict(row) for row in rows])


@app.route("/checkout", methods=["POST"])
def checkout():
    data = request.get_json(silent=True) or {}
    customer = (data.get("customer_name") or "").strip()
    table = (data.get("table_number") or "").strip()
    cart = data.get("cart") or []
    payment_method = data.get("payment_method", "Cash")
    if not customer or not cart:
        return jsonify({"error": "Enter your name and add at least one item."}), 400
    if payment_method not in ("Cash", "Razorpay"):
        return jsonify({"error": "Invalid payment method."}), 400

    order_items = []
    total = 0.0
    with get_db() as db:
        for entry in cart:
            try:
                item_id = int(entry.get("id"))
                qty = int(entry.get("quantity"))
            except (TypeError, ValueError):
                return jsonify({"error": "Invalid cart item."}), 400
            if qty < 1 or qty > 50:
                return jsonify({"error": "Invalid item quantity."}), 400
            item = db.execute("SELECT * FROM items WHERE id=? AND available=1", (item_id,)).fetchone()
            if not item:
                return jsonify({"error": "One of your selected items is currently unavailable. Please refresh the menu."}), 400
            line_total = round(item["price"] * qty, 2)
            total += line_total
            order_items.append({
                "id": item["id"], "name": item["name"], "price": item["price"],
                "quantity": qty, "line_total": line_total
            })

        total = round(total, 2)
        rp_order_id = ""
        if payment_method == "Razorpay":
            if not razorpay or not RAZORPAY_KEY_ID or not RAZORPAY_KEY_SECRET:
                return jsonify({"error": "Online payment is not configured yet. Please choose Cash or contact the restaurant."}), 400
            client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))
            rp_order = client.order.create({
                "amount": int(round(total * 100)),
                "currency": CURRENCY,
                "receipt": f"restaurant-{datetime.now().strftime('%Y%m%d%H%M%S')}"
            })
            rp_order_id = rp_order["id"]

        cursor = db.execute("""
            INSERT INTO orders (customer_name, table_number, items_json, total, payment_method,
                                payment_status, order_status, razorpay_order_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            customer, table, __import__("json").dumps(order_items), total, payment_method,
            "Pending", "Received", rp_order_id, datetime.now().strftime("%d %b %Y, %I:%M %p")
        ))
        order_id = cursor.lastrowid

    response = {"order_id": order_id, "total": total, "payment_method": payment_method}
    if payment_method == "Razorpay":
        response.update({
            "razorpay_key": RAZORPAY_KEY_ID,
            "razorpay_order_id": rp_order_id,
            "customer_name": customer
        })
    return jsonify(response)


@app.route("/api/payment/verify", methods=["POST"])
def verify_payment():
    data = request.get_json(silent=True) or {}
    order_id = data.get("order_id")
    payment_id = data.get("razorpay_payment_id", "")
    razorpay_order_id = data.get("razorpay_order_id", "")
    signature = data.get("razorpay_signature", "")
    if not all([order_id, payment_id, razorpay_order_id, signature, RAZORPAY_KEY_SECRET]):
        return jsonify({"error": "Missing payment verification details."}), 400

    message = f"{razorpay_order_id}|{payment_id}".encode()
    expected = hmac.new(RAZORPAY_KEY_SECRET.encode(), message, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        return jsonify({"error": "Payment verification failed."}), 400

    with get_db() as db:
        db.execute("""
            UPDATE orders SET payment_status='Paid'
            WHERE id=? AND razorpay_order_id=?
        """, (order_id, razorpay_order_id))
    return jsonify({"success": True})


@app.route("/order/<int:order_id>")
def order_confirmation(order_id):
    with get_db() as db:
        order = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order:
        return "Order not found", 404
    import json
    return render_template("confirmation.html", order=order, order_items=json.loads(order["items_json"]))


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        # ADMIN_PASSWORD can be supplied as plain text in environment for easy local setup.
        password_ok = check_password_hash(ADMIN_PASSWORD, password) if ADMIN_PASSWORD.startswith(("scrypt:", "pbkdf2:")) else password == ADMIN_PASSWORD
        if username == ADMIN_USERNAME and password_ok:
            session["owner_logged_in"] = True
            return redirect(url_for("admin_dashboard"))
        flash("Incorrect username or password.", "error")
    return render_template("admin_login.html")


@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("menu"))


@app.route("/admin")
@owner_required
def admin_dashboard():
    with get_db() as db:
        items = db.execute("SELECT * FROM items ORDER BY id DESC").fetchall()
        orders = db.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 100").fetchall()
        stats = {
            "items": db.execute("SELECT COUNT(*) FROM items").fetchone()[0],
            "available": db.execute("SELECT COUNT(*) FROM items WHERE available=1").fetchone()[0],
            "orders": db.execute("SELECT COUNT(*) FROM orders").fetchone()[0],
            "revenue": db.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE payment_status='Paid'").fetchone()[0]
        }
    return render_template("admin.html", items=items, orders=orders, stats=stats)


@app.route("/admin/item", methods=["POST"])
@owner_required
def save_item():
    data = request.form
    name = data.get("name", "").strip()
    description = data.get("description", "").strip()
    image = data.get("image", "").strip()
    category = data.get("category", "Main Course").strip()
    try:
        price = float(data.get("price", "0"))
    except ValueError:
        flash("Enter a valid price.", "error")
        return redirect(url_for("admin_dashboard"))
    if not name or price <= 0:
        flash("Item name and a price greater than zero are required.", "error")
        return redirect(url_for("admin_dashboard"))
    item_id = data.get("item_id")
    with get_db() as db:
        if item_id:
            db.execute("""UPDATE items SET name=?, description=?, price=?, image=?, category=? WHERE id=?""",
                       (name, description, price, image, category, item_id))
            flash("Food item updated.", "success")
        else:
            db.execute("""INSERT INTO items (name, description, price, image, category, available)
                          VALUES (?, ?, ?, ?, ?, 1)""",
                       (name, description, price, image, category))
            flash("New food item added.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/item/<int:item_id>/availability", methods=["POST"])
@owner_required
def toggle_availability(item_id):
    with get_db() as db:
        db.execute("UPDATE items SET available=CASE WHEN available=1 THEN 0 ELSE 1 END WHERE id=?", (item_id,))
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/item/<int:item_id>/delete", methods=["POST"])
@owner_required
def delete_item(item_id):
    with get_db() as db:
        db.execute("DELETE FROM items WHERE id=?", (item_id,))
    flash("Food item deleted.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/order/<int:order_id>/status", methods=["POST"])
@owner_required
def update_order_status(order_id):
    status = request.form.get("order_status")
    if status not in ("Received", "Preparing", "Ready", "Completed", "Cancelled"):
        flash("Invalid order status.", "error")
    else:
        with get_db() as db:
            db.execute("UPDATE orders SET order_status=? WHERE id=?", (status, order_id))
        flash("Order status updated.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/qr")
def qr_code():
    if not qrcode:
        return "Install qrcode[pil] to generate QR codes.", 500
    # Set PUBLIC_BASE_URL to your deployed HTTPS URL or your computer's LAN IP URL.
    base_url = os.getenv("PUBLIC_BASE_URL", request.url_root.rstrip("/"))
    target = base_url.rstrip("/") + "/"
    img = qrcode.make(target)
    output = BytesIO()
    img.save(output, format="PNG")
    output.seek(0)
    return send_file(output, mimetype="image/png", download_name="restaurant-menu-qr.png")


@app.route("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)), debug=True)
