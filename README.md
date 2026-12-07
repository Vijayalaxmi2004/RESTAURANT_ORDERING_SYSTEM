# Restaurant Ordering, Billing & Stock Management Website

A Flask + SQLite restaurant menu and ordering starter project.

## Features
- Customer menu with food photos, categories and prices
- Add-to-cart, quantity controls and automatic bill total
- Table number and customer name at checkout
- Order records saved in SQLite
- Owner login and dashboard
- Add/edit/delete menu items
- Mark items in stock / out of stock (unavailable items cannot be ordered)
- Update order status
- Generate a QR code linking to the menu
- Optional Razorpay Checkout integration with server-side signature verification
- Responsive mobile-friendly design

## 1. Install and run

Use Python 3.10 or newer.

```bash
python -m venv venv
```

Windows:
```bash
venv\Scripts\activate
```

macOS/Linux:
```bash
source venv/bin/activate
```

Install packages:
```bash
pip install -r requirements.txt
```

Run:
```bash
python app.py
```

Open:
- Customer menu: http://127.0.0.1:5000
- Owner login: http://127.0.0.1:5000/admin/login

Default local demo login:
- Username: `owner`
- Password: `owner123`

Change the default credentials before using this beyond a local demo. The database `restaurant.db` is created automatically with sample menu items.

## 2. QR code for tables

Open `http://127.0.0.1:5000/qr` or click **View menu QR** in the owner dashboard.

For a QR code that customers can scan from their phones, the website must be reachable from their phones. `127.0.0.1` only works on the computer running Flask.

For local testing on the same Wi-Fi:
1. Find your computer's local IPv4 address (Windows: run `ipconfig`).
2. Run Flask with host `0.0.0.0` (already configured).
3. Open `http://YOUR-COMPUTER-IP:5000` on a phone connected to the same Wi-Fi.
4. Set `PUBLIC_BASE_URL=http://YOUR-COMPUTER-IP:5000` before generating the QR code.

For real restaurant use, deploy the app to a hosting provider with HTTPS, set `PUBLIC_BASE_URL` to that HTTPS domain, then print the QR code. You can add a table identifier to each table's QR link in a future enhancement.

## 3. Configure Razorpay online payments (optional)

Cash / pay-at-counter ordering works without payment gateway credentials.

For online payments:
1. Create or use a Razorpay account and obtain **test** API Key ID and Key Secret from its dashboard.
2. Set environment variables `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET`.
3. Restart Flask and choose **Pay online (Razorpay)** at checkout.
4. Test using Razorpay's test mode before enabling live credentials.

Never put the Razorpay secret in HTML or JavaScript. This project keeps it on the server and verifies the checkout signature on the server. For production, also add webhook verification, idempotency, HTTPS, stronger admin authentication, CSRF protection, database backups, and proper tax/invoice rules. Do not treat an order as paid unless the server confirms payment.

## 4. Important production notes
- This is a starter project, not a finished audited POS/payment product.
- Change `FLASK_SECRET`, owner credentials, and use HTTPS.
- Add CSRF protection, rate limiting, audit logs, and secure secret management before public deployment.
- The current dashboard shows the latest 100 orders.
- Prices are stored and calculated on the server; the browser does not decide the final bill.
- The sample restaurant name and menu items can be edited in the project.
