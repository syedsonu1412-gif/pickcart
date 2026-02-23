import os
import sqlite3
import secrets
import random
import bcrypt
import razorpay
from datetime import datetime, timedelta
from werkzeug.utils import secure_filename
from flask import Flask, make_response, render_template, request, redirect, session, flash, url_for, jsonify
from flask_mail import Mail, Message
from itsdangerous import URLSafeTimedSerializer

from config import RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET, MAIL_USERNAME, MAIL_PASSWORD, SECRET_KEY

from utils.pdf_generator import generate_pdf_bytes

# ================= FLASK APP =================
app = Flask(__name__)
app.secret_key = SECRET_KEY

# ================= UPLOAD FOLDERS =================
app.config['ADMIN_UPLOAD_FOLDER'] = os.path.join('static', 'uploads', 'admin_profiles')
app.config['USER_UPLOAD_FOLDER'] = os.path.join('static', 'uploads', 'user_profiles')
app.config['PRODUCT_UPLOAD_FOLDER'] = os.path.join('static', 'uploads', 'products')

os.makedirs(app.config['ADMIN_UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['USER_UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['PRODUCT_UPLOAD_FOLDER'], exist_ok=True)

# ================= RAZORPAY CONFIG =================
RAZORPAY_KEY_ID = "rzp_test_SFhJJ2ItrYEUkJ" 
RAZORPAY_KEY_SECRET = "d4UJdprqs95hc65Ov47EREyN" 
razorpay_client = razorpay.Client( auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET) )
# ================= MAIL CONFIG =================
app.config.update(
    MAIL_SERVER="smtp.gmail.com",
    MAIL_PORT=587,
    MAIL_USE_TLS=True,
    MAIL_USE_SSL=False,
    MAIL_USERNAME=MAIL_USERNAME,
    MAIL_PASSWORD=MAIL_PASSWORD,
    MAIL_DEFAULT_SENDER=MAIL_USERNAME
)
mail = Mail(app)
serializer = URLSafeTimedSerializer(app.secret_key)

# ================= DATABASE =================
DB_FILE = "pickcart.db"

def get_db_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

# ================= INIT DATABASE =================
import sqlite3

DB_FILE = "pickcart.db"  # single variable for your database

def get_db_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    # USERS table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        password BLOB NOT NULL
    )
    """)

    # ADMIN table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS admin (
        admin_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password BLOB NOT NULL,
        profile_image TEXT DEFAULT 'default.png',
        reset_token TEXT,
        reset_token_expiry TEXT
    )
    """)

    # PRODUCTS table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS products (
        product_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        description TEXT,
        price REAL NOT NULL,
        image TEXT,
        category TEXT,
        stock INTEGER DEFAULT 0
    )
    """)

    conn.commit()
    conn.close()
    print("Database initialized with users, admin, products tables.")

# Run this once at the top of your app
init_db()
# =========================================================
# ================= ADMIN SIGNUP WITH OTP =================
# =========================================================
@app.route('/admin-signup', methods=['GET', 'POST'])
def admin_signup():

    if request.method == "GET":
        return render_template("admin/admin_signup.html")

    name = request.form.get('name', '').strip()
    email = request.form.get('email', '').strip()

    if not name or not email:
        flash("Please fill all fields!", "danger")
        return redirect('/admin-signup')

    # ✅ SQLite connection
    conn = get_db_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # ✅ SQLite uses ? not %s
    cursor.execute("SELECT admin_id FROM admin WHERE email=?", (email,))
    existing_admin = cursor.fetchone()

    if existing_admin:
        conn.close()
        flash("This email is already registered. Please login instead.", "danger")
        return redirect('/admin-signup')

    # Save temporarily in session
    session['signup_name'] = name
    session['signup_email'] = email

    # Generate OTP
    otp = random.randint(100000, 999999)
    session['otp'] = otp

    # Send OTP email
    message = Message(
        subject="PickCart Admin OTP",
        sender=config.MAIL_USERNAME,
        recipients=[email]
    )
    message.body = f"Your OTP for PickCart Admin Registration is: {otp}"
    mail.send(message)

    conn.close()

    flash("OTP sent to your email!", "success")
    return redirect('/verify-otp')
# ROUTE 2: DISPLAY OTP PAGE
# ---------------------------------------------------------
@app.route('/verify-otp', methods=['GET'])
def verify_otp_get():
    return render_template("admin/verify_otp.html")

@app.route('/verify-otp', methods=['POST'])
def verify_otp_post():

    user_otp = request.form.get('otp', '').strip()
    password = request.form.get('password', '').strip()

    if not user_otp or not password:
        flash("Please enter OTP and Password!", "danger")
        return redirect('/verify-otp')

    # Compare OTP
    if str(session.get('otp')) != str(user_otp):
        flash("Invalid OTP. Try again!", "danger")
        return redirect('/verify-otp')

    # Hash password
    hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())

    # SQLite insert
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "INSERT INTO admin (name, email, password) VALUES (?, ?, ?)",
        (session.get('signup_name'), session.get('signup_email'), hashed_password)
    )

    conn.commit()
    conn.close()

    # Clear session
    session.pop('otp', None)
    session.pop('signup_name', None)
    session.pop('signup_email', None)

    flash("Admin Registered Successfully!", "success")
    return redirect('/admin-login')
# =========================================================
# ================= ADMIN LOGIN =================
# =========================================================
@app.route('/admin-login', methods=['GET', 'POST'])
def admin_login():

    # Show login page
    if request.method == 'GET':
        return render_template("admin/admin_login.html")

    # POST → Validate login
    email = request.form.get('email', '').strip()
    password = request.form.get('password', '').strip()

    if not email or not password:
        flash("Please enter email and password!", "danger")
        return redirect('/admin-login')

    # Step 1: Check if admin email exists
    conn = get_db_connection()
    conn.row_factory = sqlite3.Row   # ✅ Important for dict-like access
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM admin WHERE email=?", (email,))
    admin = cursor.fetchone()

    conn.close()

    if admin is None:
        flash("Email not found! Please register first.", "danger")
        return redirect('/admin-login')

    # Step 2: Compare entered password with hashed password
    stored_hashed_password = admin['password']  # already bytes in SQLite

    if not bcrypt.checkpw(password.encode('utf-8'), stored_hashed_password):
        flash("Incorrect password! Try again.", "danger")
        return redirect('/admin-login')

    # Step 3: If login success → Create admin session
    session['admin_id'] = admin['admin_id']
    session['admin_name'] = admin['name']
    session['admin_email'] = admin['email']

    flash("Login Successful!", "success")
    return redirect('/admin/item-list')

# =========================================================
# ================= ADMIN LOGOUT =================
# =========================================================
@app.route('/admin-logout')
def admin_logout():
    session.clear()
    flash("Logged out successfully!", "success")
    return redirect('/admin-login')

# =========================================================
# ================= ADD PRODUCT =================
# =========================================================
@app.route('/admin/add-item', methods=['GET','POST'])
def add_item():
    if 'admin_id' not in session:
        flash("Please login first!", "danger")
        return redirect('/admin-login')

    if request.method == "GET":
        return render_template("admin/add_item.html")

    name = request.form['name']
    description = request.form['description']
    category = request.form['category']
    price = float(request.form['price'])
    stock = int(request.form.get('stock', 0))
    image_file = request.files['image']

    if image_file.filename == "":
        flash("Upload product image!", "danger")
        return redirect('/admin/add-item')

    filename = secure_filename(image_file.filename)
    image_path = os.path.join(app.config['PRODUCT_UPLOAD_FOLDER'], filename)
    image_file.save(image_path)

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO products (name, description, category, price, image, stock)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (name, description, category, price, filename, stock))
    conn.commit()
    conn.close()

    flash("Product added successfully!", "success")
    return redirect('/admin/add-item')

# =================================================================
# ROUTE: DISPLAY ALL PRODUCTS
# =================================================================
@app.route('/admin/item-list')
def item_list():
    if 'admin_id' not in session:
        flash("Please login first!", "danger")
        return redirect('/admin-login')

    search = request.args.get('search', '')
    category_filter = request.args.get('category', '')

    conn = get_db_connection()
    conn.row_factory = sqlite3.Row   # ✅ IMPORTANT for dictionary access
    cursor = conn.cursor()

    # Fetch distinct categories
    cursor.execute("SELECT DISTINCT category FROM products")
    categories = [row["category"] for row in cursor.fetchall() if row["category"]]

    # Build dynamic query
    query = "SELECT * FROM products WHERE 1=1"
    params = []

    if search:
        query += " AND name LIKE ?"
        params.append(f"%{search}%")

    if category_filter:
        query += " AND category = ?"
        params.append(category_filter)

    cursor.execute(query, params)
    products = cursor.fetchall()

    conn.close()

    return render_template(
        "admin/item_list.html",
        products=products,
        categories=categories,
        search=search,
        category_filter=category_filter
    )

# =================================================================
# ROUTE: VIEW SINGLE PRODUCT
# =================================================================
@app.route('/admin/view-item/<int:item_id>')
def view_item(item_id):
    if 'admin_id' not in session:
        flash("Please login first!", "danger")
        return redirect('/admin-login')

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM products WHERE product_id=?", (item_id,))
    product = cursor.fetchone()
    conn.close()

    if not product:
        flash("Product not found!", "danger")
        return redirect('/admin/item-list')

    return render_template("admin/view_item.html", product=product)

# =================================================================
# ROUTE: UPDATE PRODUCT
# =================================================================
@app.route('/admin/update-item/<int:item_id>', methods=['GET', 'POST'])
def update_item(item_id):
    if 'admin_id' not in session:
        flash("Please login!", "danger")
        return redirect('/admin-login')

    conn = get_db_connection()
    conn.row_factory = sqlite3.Row   # ✅ VERY IMPORTANT
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM products WHERE product_id = ?", (item_id,))
    product = cursor.fetchone()

    if not product:
        conn.close()
        flash("Product not found!", "danger")
        return redirect('/admin/item-list')

    # ================= GET =================
    if request.method == "GET":
        conn.close()
        return render_template("admin/update_item.html", product=product)

    # ================= POST =================
    name = request.form['name']
    description = request.form['description']
    category = request.form['category']
    price = float(request.form['price'])
    stock = int(request.form.get('stock', 0))
    new_image = request.files.get('image')

    old_image_name = product["image"]

    # ---------- Handle Image Replace ----------
    if new_image and new_image.filename != "":
        filename = secure_filename(new_image.filename)
        new_path = os.path.join(app.config['PRODUCT_UPLOAD_FOLDER'], filename)
        new_image.save(new_path)

        # Delete old image
        if old_image_name:
            old_path = os.path.join(app.config['PRODUCT_UPLOAD_FOLDER'], old_image_name)
            if os.path.exists(old_path):
                os.remove(old_path)

        final_image = filename
    else:
        final_image = old_image_name

    # ---------- Update Database ----------
    cursor.execute("""
        UPDATE products
        SET name = ?, description = ?, category = ?, price = ?, stock = ?, image = ?
        WHERE product_id = ?
    """, (name, description, category, price, stock, final_image, item_id))

    conn.commit()
    conn.close()

    flash("Product updated successfully!", "success")
    return redirect('/admin/item-list')

# =================================================================
# ROUTE: DELETE PRODUCT
# =================================================================
@app.route('/admin/delete-item/<int:item_id>')
def delete_item(item_id):
    if 'admin_id' not in session:
        flash("Please login first!", "danger")
        return redirect('/admin-login')

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT image FROM products WHERE product_id=?", (item_id,))
    product = cursor.fetchone()

    if not product:
        conn.close()
        flash("Product not found!", "danger")
        return redirect('/admin/item-list')

    image_name = product['image']

    # Delete image file
    if image_name:
        image_path = os.path.join(app.config['PRODUCT_UPLOAD_FOLDER'], image_name)
        if os.path.exists(image_path):
            os.remove(image_path)

    cursor.execute("DELETE FROM products WHERE product_id=?", (item_id,))
    conn.commit()
    conn.close()

    flash("Product deleted successfully!", "success")
    return redirect('/admin/item-list')












# ================================
# ROUTE: ADMIN PROFILE
# ================================
@app.route('/admin/profile', methods=['GET', 'POST'])
def admin_profile():
    if 'admin_id' not in session:
        flash("Please login first!", "danger")
        return redirect('/admin-login')

    admin_id = session['admin_id']
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM admin WHERE admin_id=?", (admin_id,))
    admin = cursor.fetchone()

    if not admin:
        conn.close()
        flash("Admin not found!", "danger")
        return redirect('/admin-login')

    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        new_password = request.form.get('password')
        new_image = request.files.get('profile_image')

        # Prevent duplicate email
        cursor.execute("SELECT admin_id FROM admin WHERE email=? AND admin_id!=?",
                       (email, admin_id))
        if cursor.fetchone():
            flash("Email already exists!", "danger")
            conn.close()
            return redirect('/admin/profile')

        # Password handling
        if new_password:
            hashed_password = bcrypt.hashpw(new_password.encode(), bcrypt.gensalt())
        else:
            hashed_password = admin['password']

        # Image handling
        old_image = admin['profile_image'] or 'default.png'

        if new_image and new_image.filename != "":
            filename = secure_filename(new_image.filename)
            new_path = os.path.join(app.config['ADMIN_UPLOAD_FOLDER'], filename)
            new_image.save(new_path)

            if old_image != 'default.png':
                old_path = os.path.join(app.config['ADMIN_UPLOAD_FOLDER'], old_image)
                if os.path.exists(old_path):
                    os.remove(old_path)

            final_image = filename
        else:
            final_image = old_image

        cursor.execute("""
            UPDATE admin
            SET name=?, email=?, password=?, profile_image=?
            WHERE admin_id=?
        """, (name, email, hashed_password, final_image, admin_id))

        conn.commit()
        conn.close()

        session['admin_name'] = name
        session['admin_email'] = email
        session['admin_profile_image'] = final_image

        flash("Profile updated successfully!", "success")
        return redirect('/admin/profile')

    conn.close()
    return render_template("admin/admin_profile.html", admin=admin)
# ================= HOME =================
@app.route("/")
def home():
    # Automatically redirect to the login page
    return redirect(url_for("user_login"))


# ================================
# ROUTE: USER REGISTRATION
# ================================

@app.route('/user-register', methods=['GET', 'POST'])
def user_register():
    if request.method == 'GET':
        return render_template("user/user_register.html")

    name = request.form['name']
    email = request.form['email']
    password = request.form['password']

    conn = get_db_connection()
    cursor = conn.cursor()

    # Check if user already exists
    cursor.execute("SELECT * FROM users WHERE email=?", (email,))
    existing_user = cursor.fetchone()

    if existing_user:
        flash("Email already registered! Please login.", "danger")
        cursor.close()
        conn.close()
        return redirect('/user-login')  # Redirect to login

    # Hash password for SQLite
    hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())

    # Insert new user
    cursor.execute(
        "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
        (name, email, hashed_password)
    )
    conn.commit()

    cursor.close()
    conn.close()

    flash("Registration successful! Please login.", "success")
    return redirect('/user-login')
# =================================================================
# ROUTE: USER LOGIN
# =================================================================
@app.route('/user-login', methods=['GET', 'POST'])
def user_login():
    if request.method == 'GET':
        return render_template("user/user_login.html")

    email = request.form['email']
    password = request.form['password']

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM users WHERE email=?", (email,))
    user = cursor.fetchone()
    conn.close()

    if not user:
        flash("Email not found! Please register.", "danger")
        return redirect('/user-login')

    if not bcrypt.checkpw(password.encode(), user['password']):
        flash("Incorrect password!", "danger")
        return redirect('/user-login')

    session['user_id'] = user['user_id']
    session['user_name'] = user['name']
    session['user_email'] = user['email']
    session['user_profile_image'] = user['profile_image'] or 'default.png'

    flash("Login successful!", "success")
    return redirect('/user/products')

# =================================================================
# ROUTE: USER DASHBOARD
# =================================================================
@app.route('/user-dashboard')
def user_dashboard():
    if 'user_id' not in session:
        flash("Please login first!", "danger")
        return redirect('/user-login')

    return render_template("user/user_home.html",
                           user_name=session['user_name'])

# =====================================================
# ROUTE: USER PRODUCT LISTING (SEARCH + FILTER)
# =====================================================
@app.route('/user/products')
def user_products():

    if 'user_id' not in session:
        flash("Please login to view products!", "danger")
        return redirect('/user-login')

    search = request.args.get('search', '').strip()
    category_filter = request.args.get('category', '').strip()

    conn = get_db_connection()
    cursor = conn.cursor()

    # Fetch categories for filter dropdown
    cursor.execute("SELECT DISTINCT category FROM products")
    categories = [row['category'] for row in cursor.fetchall()]

    # Build dynamic SQL
    query = "SELECT * FROM products WHERE 1=1"
    params = []

    if search:
        query += " AND name LIKE ?"
        params.append(f"%{search}%")

    if category_filter:
        query += " AND category = ?"
        params.append(category_filter)

    cursor.execute(query, params)
    products = cursor.fetchall()

    conn.close()  # Closing the connection also closes cursor

    return render_template(
        "user/user_products.html",
        products=products,
        categories=categories
    )
@app.route('/user/product/<int:product_id>')
def user_product_details(product_id):
    if 'user_id' not in session:
        flash("Please login!", "danger")
        return redirect('/user-login')

    conn = get_db_connection()
    conn.row_factory = sqlite3.Row  # Important to get dict-like rows
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM products WHERE product_id = ?", (product_id,))
    product = cursor.fetchone()

    cursor.close()
    conn.close()

    if not product:
        flash("Product not found!", "danger")
        return redirect('/user/products')

    return render_template("user/product_details.html", product=product)
# =================================================================
# ADD ITEM TO CART (SQLite3)
# =================================================================
@app.route('/user/add-to-cart/<int:product_id>')
def add_to_cart(product_id):

    if 'user_id' not in session:
        flash("Please login first!", "danger")
        return redirect('/user-login')

    # Create cart if it doesn't exist
    if 'cart' not in session:
        session['cart'] = {}

    cart = session['cart']

    # Get product from SQLite3
    conn = get_db_connection()
    conn.row_factory = sqlite3.Row  # ✅ important for dict-like access
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM products WHERE product_id=?", (product_id,))
    product = cursor.fetchone()
    cursor.close()
    conn.close()

    if not product:
        flash("Product not found.", "danger")
        return redirect(request.referrer)

    pid = str(product_id)  # store as string to match session keys

    # If exists → increase quantity
    if pid in cart:
        cart[pid]['quantity'] += 1
    else:
        cart[pid] = {
            'name': product['name'],
            'price': float(product['price']),
            'image': product['image'],
            'quantity': 1
        }

    session['cart'] = cart
    flash("Item added to cart!", "success")
    return redirect(request.referrer)

# =================================================================
# VIEW CART PAGE (SQLite3)
# =================================================================
@app.route('/user/cart')
def view_cart():

    if 'user_id' not in session:
        flash("Please login first!", "danger")
        return redirect('/user-login')

    cart = session.get('cart', {})

    if not cart:
        flash("Your cart is empty!", "info")
        return render_template("user/cart.html", cart={}, grand_total=0)

    # Connect to SQLite3
    conn = get_db_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    grand_total = 0
    updated_cart = {}

    for pid, item in cart.items():
        cursor.execute("SELECT * FROM products WHERE product_id=?", (pid,))
        product = cursor.fetchone()
        if product:
            # Optional: update price from DB
            price = float(product['price'])
            quantity = item['quantity']
            total = price * quantity
            grand_total += total

            updated_cart[pid] = {
                'name': product['name'],
                'price': price,
                'image': product['image'],
                'quantity': quantity
            }

    cursor.close()
    conn.close()

    return render_template("user/cart.html", cart=updated_cart, grand_total=grand_total)


@app.route('/user/cart/increase/<pid>')
def increase_quantity(pid):
    cart = session.get('cart', {})
    if pid in cart:
        cart[pid]['quantity'] += 1
    session['cart'] = cart
    return redirect('/user/cart')

@app.route('/user/cart/decrease/<pid>')
def decrease_quantity(pid):
    cart = session.get('cart', {})
    if pid in cart:
        cart[pid]['quantity'] -= 1
        if cart[pid]['quantity'] <= 0:
            cart.pop(pid)
    session['cart'] = cart
    return redirect('/user/cart')

@app.route('/user/cart/remove/<pid>')
def remove_from_cart(pid):
    cart = session.get('cart', {})
    if pid in cart:
        cart.pop(pid)
        flash("Item removed!", "success")
    session['cart'] = cart
    return redirect('/user/cart')
# =========================
# USER LOGOUT
# =========================
@app.route('/user-logout')
def user_logout():
    session.clear()
    flash("Logged out successfully!", "success")
    return redirect(url_for('user_login'))


@app.route('/user/pay')
def user_pay():
    if 'user_id' not in session:
        flash("Please login!", "danger")
        return redirect('/user-login')

    cart = session.get('cart', {})
    if not cart:
        flash("Your cart is empty!", "danger")
        return redirect('/user/products')

    # Calculate total
    total_amount = sum(item['price'] * item['quantity'] for item in cart.values())
    if total_amount <= 0:
        flash("Invalid amount!", "danger")
        return redirect('/user/cart')

    razorpay_amount = int(total_amount * 100)  # INR → paise
    MAX_RAZORPAY_AMOUNT = 500000 * 100
    if razorpay_amount > MAX_RAZORPAY_AMOUNT:
        flash("Order amount exceeds Razorpay limit (₹5,00,000).", "danger")
        return redirect('/user/cart')

    session['order_amount'] = total_amount

    # Create Razorpay order
    razorpay_order = razorpay_client.order.create({
        "amount": razorpay_amount,
        "currency": "INR",
        "payment_capture": 1
    })

    session['razorpay_order_id'] = razorpay_order['id']

    return render_template(
        "user/payment.html",
        amount=total_amount,
        key_id=RAZORPAY_KEY_ID,
        order_id=razorpay_order['id']
    )

@app.route('/payment-success')
def payment_success():
    payment_id = request.args.get('payment_id')
    razorpay_order_id = request.args.get('order_id')

    if not payment_id:
        flash("Payment failed!", "danger")
        return redirect('/user/cart')

    user_id = session.get('user_id')
    cart = session.get('cart', {})

    # Get delivery address from session
    delivery_address = session.get('delivery_address')
    city = session.get('city')
    state = session.get('state')
    pincode = session.get('pincode')

    total_amount = sum(float(item['price']) * int(item['quantity']) for item in cart.values())

    conn = get_db_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    try:
        # Insert into orders table
        cursor.execute("""
            INSERT INTO orders
            (user_id, delivery_address, city, state, pincode,
             razorpay_order_id, razorpay_payment_id,
             amount, payment_status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            user_id,
            delivery_address,
            city,
            state,
            pincode,
            razorpay_order_id,
            payment_id,
            total_amount,
            "Paid"
        ))

        order_id = cursor.lastrowid

        # Insert order items
        for product_id, item in cart.items():
            cursor.execute("""
                INSERT INTO order_items
                (order_id, product_id, quantity, price)
                VALUES (?, ?, ?, ?)
            """, (
                order_id,
                int(product_id),
                item['quantity'],
                item['price']
            ))

        conn.commit()

        # Clear session
        for key in ['cart', 'delivery_address', 'city', 'state', 'pincode']:
            session.pop(key, None)

        flash("Order placed successfully!", "success")
        return render_template(
            "user/payment_success.html",
            payment_id=payment_id,
            order_id=order_id
        )

    except Exception as e:
        conn.rollback()
        app.logger.error("Payment save failed: %s", e)
        flash("Order failed. Try again.", "danger")
        return redirect('/user/cart')

    finally:
        cursor.close()
        conn.close()







# =====================================================
# VERIFY PAYMENT (SECURE)
# =====================================================
@app.route('/verify-payment', methods=['POST'])
def verify_payment():
    if 'user_id' not in session:
        flash("Session expired.", "danger")
        return redirect('/user-login')

    razorpay_payment_id = request.form.get('razorpay_payment_id')
    razorpay_order_id = request.form.get('razorpay_order_id')
    razorpay_signature = request.form.get('razorpay_signature')

    if not razorpay_payment_id or not razorpay_order_id or not razorpay_signature:
        flash("Payment failed!", "danger")
        return redirect('/user/cart')

    # Use the cart saved in session
    cart = session.get('cart', {})
    total_amount = session.get('order_amount', 0)

    if not cart or total_amount <= 0:
        flash("Cart empty or invalid amount!", "danger")
        return redirect('/user/cart')

    user_id = session['user_id']
    delivery_address = session.get('delivery_address')
    city = session.get('city')
    state = session.get('state')
    pincode = session.get('pincode')

    conn = get_db_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    try:
        # Insert order
        cursor.execute("""
            INSERT INTO orders
            (user_id, delivery_address, city, state, pincode,
             razorpay_order_id, razorpay_payment_id,
             amount, payment_status, order_status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (user_id, delivery_address, city, state, pincode,
              razorpay_order_id, razorpay_payment_id,
              total_amount, "Paid", "Pending"))

        conn.commit()
        order_id = cursor.lastrowid  # ✅ important

        # Insert order items
        for pid_str, item in cart.items():
            pid = int(pid_str)
            cursor.execute("""
                INSERT INTO order_items
                (order_id, product_id, product_name, quantity, price)
                VALUES (?, ?, ?, ?, ?)
            """, (order_id, pid, item['name'], item['quantity'], item['price']))

            # Reduce stock
            cursor.execute("""
                UPDATE products
                SET stock = stock - ?
                WHERE product_id = ?
            """, (item['quantity'], pid))

        conn.commit()

        # Clear session after success
        for key in ['cart', 'order_amount', 'razorpay_order_id',
                    'delivery_address', 'city', 'state', 'pincode']:
            session.pop(key, None)

        flash("Order placed successfully!", "success")
        return redirect(f"/user/order-success/{order_id}")

    except Exception as e:
        conn.rollback()
        app.logger.error("Order save failed: %s", str(e))
        flash("Order failed. Try again.", "danger")
        return redirect('/user/cart')

    finally:
        cursor.close()
        conn.close()


# ============================================================
# ORDER SUCCESS PAGE
# ============================================================
@app.route('/user/order-success/<int:order_id>')
def order_success(order_id):
    if 'user_id' not in session:
        return redirect('/user-login')

    conn = get_db_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM orders WHERE order_id=? AND user_id=?",
                   (order_id, session['user_id']))
    order = cursor.fetchone()

    cursor.execute("SELECT * FROM order_items WHERE order_id=?", (order_id,))
    items = cursor.fetchall()

    cursor.close()
    conn.close()

    if not order:
        flash("Order not found.", "danger")
        return redirect('/user/products')

    return render_template("user/order_success.html", order=order, items=items)


# ============================================================
# USER MY ORDERS
# ============================================================
@app.route('/user/my-orders')
def my_orders():
    if 'user_id' not in session:
        return redirect('/user-login')

    conn = get_db_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM orders
        WHERE user_id=?
        ORDER BY order_id DESC
    """, (session['user_id'],))

    orders = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("user/my_orders.html", orders=orders)


# ============================================================
# ADMIN VIEW ALL ORDERS
# ============================================================
@app.route('/admin/orders')
def admin_orders():
    if 'admin_id' not in session:
        return redirect('/admin-login')

    conn = get_db_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("""
        SELECT o.*, u.name as username
        FROM orders o
        LEFT JOIN users u ON o.user_id = u.user_id
        ORDER BY o.order_id DESC
    """)

    orders = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("admin/order_list.html", orders=orders)


# ============================================================
# ADMIN ORDER DETAILS
# ============================================================
@app.route('/admin/order/<int:order_id>')
def admin_order_details(order_id):
    if 'admin_id' not in session:
        return redirect('/admin-login')

    conn = get_db_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM orders WHERE order_id=?", (order_id,))
    order = cursor.fetchone()

    cursor.execute("SELECT * FROM order_items WHERE order_id=?", (order_id,))
    items = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("admin/order_details.html", order=order, items=items)


# ============================================================
# ADMIN UPDATE ORDER STATUS
# ============================================================
@app.route('/admin/update-order-status/<int:order_id>', methods=['POST'])
def update_order_status(order_id):
    if 'admin_id' not in session:
        return redirect('/admin-login')

    new_status = request.form.get('status')

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE orders
        SET order_status=?
        WHERE order_id=?
    """, (new_status, order_id))

    conn.commit()
    cursor.close()
    conn.close()

    flash("Order status updated!", "success")
    return redirect(f"/admin/order/{order_id}")















# ============================================================
# DOWNLOAD INVOICE
# ============================================================
@app.route('/user/download-invoice/<int:order_id>')
def download_invoice(order_id):

    conn = get_db_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Fetch order
    cursor.execute("SELECT * FROM orders WHERE order_id=?", (order_id,))
    order = cursor.fetchone()

    if not order:
        flash("Order not found!", "danger")
        conn.close()
        return redirect('/user/my-orders')

    # Convert sqlite Row → dictionary
    order = dict(order)

    # 🔥 FIX: Convert created_at string to datetime object
    if order.get('created_at'):
        try:
            order['created_at'] = datetime.strptime(
                order['created_at'],
                "%Y-%m-%d %H:%M:%S"
            )
        except:
            pass  # avoid crash if format slightly different

    # Fetch order items
    cursor.execute("""
        SELECT oi.quantity, oi.price, p.name AS product_name
        FROM order_items oi
        JOIN products p ON p.product_id = oi.product_id
        WHERE oi.order_id=?
    """, (order_id,))
    items = cursor.fetchall()

    conn.close()

    # Combine full address safely
    address_parts = [
        order.get('delivery_address'),
        order.get('city'),
        order.get('state'),
        order.get('pincode')
    ]

    address = ", ".join([str(part) for part in address_parts if part])
    if not address:
        address = "Address not available"

    html_content = render_template(
        "user/invoice_pdf.html",
        order=order,
        items=items,
        address=address
    )

    pdf_bytes = generate_pdf_bytes(html_content)
    response = make_response(pdf_bytes)
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = f"attachment; filename=invoice_{order_id}.pdf"

    return response
# ============================================================
# ADD USER ADDRESS
# ============================================================
@app.route("/add-address", methods=["POST"])
def add_address():

    if "user_id" not in session:
        return jsonify(success=False, message="Login required")

    name = request.form.get("name")
    phone = request.form.get("phone")
    address = request.form.get("address")
    city = request.form.get("city")
    state = request.form.get("state")
    country = request.form.get("country")
    pincode = request.form.get("pincode")

    # Basic validation
    if not all([name, phone, address, city, state, pincode]):
        return jsonify(success=False, message="All fields are required")

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        cursor.execute("""
            INSERT INTO user_addresses
            (user_id, full_name, phone, address, city, state, country, pincode)
            VALUES (?,?,?,?,?,?,?,?)
        """, (
            session["user_id"],
            name,
            phone,
            address,
            city,
            state,
            country if country else "India",
            pincode
        ))

        conn.commit()

        # Save selected address into session for checkout
        session['delivery_address'] = address
        session['city'] = city
        session['state'] = state
        session['pincode'] = pincode

        return jsonify(success=True)

    except Exception as e:
        conn.rollback()
        print("DB ERROR:", e)
        return jsonify(success=False, message="Database error")

    finally:
        cursor.close()
        conn.close()

# =================================================================
# ROUTE: USER PROFILE
# =================================================================
@app.route('/user/profile', methods=['GET', 'POST'])
def user_profile():
    if 'user_id' not in session:
        flash("Please login!", "danger")
        return redirect('/user-login')

    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    user = cursor.fetchone()

    if not user:
        conn.close()
        flash("User not found!", "danger")
        return redirect('/user-login')

    user = dict(user)  # ✅ FIX HERE

    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        new_password = request.form['password']
        new_image = request.files.get('profile_image')

        # Check duplicate email
        cursor.execute("SELECT user_id FROM users WHERE email=? AND user_id!=?", (email, user_id))
        if cursor.fetchone():
            flash("Email already exists!", "danger")
            conn.close()
            return redirect('/user/profile')

        # Password handling
        if new_password:
            hashed_password = bcrypt.hashpw(new_password.encode(), bcrypt.gensalt())
        else:
            hashed_password = user['password']

        # Image handling
        old_image = user['profile_image'] or 'default.png'

        if new_image and new_image.filename != "":
            filename = secure_filename(new_image.filename)
            new_path = os.path.join(app.config['USER_UPLOAD_FOLDER'], filename)
            new_image.save(new_path)

            if old_image != 'default.png':
                old_path = os.path.join(app.config['USER_UPLOAD_FOLDER'], old_image)
                if os.path.exists(old_path):
                    os.remove(old_path)

            final_image = filename
        else:
            final_image = old_image

        cursor.execute("""
            UPDATE users
            SET name=?, email=?, password=?, profile_image=?
            WHERE user_id=?
        """, (name, email, hashed_password, final_image, user_id))

        conn.commit()
        conn.close()

        session['user_name'] = name
        session['user_email'] = email
        session['user_profile_image'] = final_image

        flash("Profile updated successfully!", "success")
        return redirect('/user/profile')

    conn.close()
    return render_template("user/user_profile.html", user=user)
# ================= USER FORGOT PASSWORD ==================
# =========================================================
@app.route("/forgot-password", methods=["GET", "POST"])
def user_forgot_password():
    if request.method == "POST":
        email = request.form["email"]

        token = serializer.dumps(email, salt="reset-password")
        link = url_for("user_reset_password", token=token, _external=True)

        msg = Message(
            "Password Reset",
            recipients=[email]
        )
        msg.body = f"Click the link to reset your password:\n{link}"
        mail.send(msg)

        flash("Reset link sent to your email", "success")
        return redirect(url_for("user_forgot_password"))

    return render_template("user/forgot_password.html")

@app.route("/reset-password/<token>", methods=["GET", "POST"])
def user_reset_password(token):
    try:
        email = serializer.loads(token, salt="reset-password", max_age=3600)
    except:
        flash("Invalid or expired link", "danger")
        return redirect(url_for("user_forgot_password"))

    if request.method == "POST":
        new_password = request.form["password"]
        hashed_password = bcrypt.hashpw(new_password.encode(), bcrypt.gensalt())

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET password=? WHERE email=?",
                       (hashed_password, email))
        conn.commit()
        conn.close()

        flash("Password updated successfully", "success")
        return redirect(url_for("user_login"))

    return render_template("user/reset_password.html")


# ===================== ADMIN FORGOT PASSWORD ====================
@app.route('/admin-forgot-password', methods=['GET', 'POST'])
def admin_forgot_password():
    if request.method == 'POST':
        email = request.form['email']

        conn = get_db_connection()
        conn.row_factory = sqlite3.Row   # ✅ IMPORTANT
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM admin WHERE email = ?", (email,))
        admin = cursor.fetchone()

        if not admin:
            flash("Email not registered", "danger")
            conn.close()
            return redirect(url_for('admin_forgot_password'))

        token = secrets.token_urlsafe(32)
        expiry = datetime.now() + timedelta(minutes=15)

        cursor.execute("""
            UPDATE admin
            SET reset_token = ?, reset_token_expiry = ?
            WHERE admin_id = ?
        """, (token, expiry, admin['admin_id']))

        conn.commit()
        conn.close()

        reset_link = f"http://127.0.0.1:5000/admin/reset-password/{token}"

        try:
            msg = Message(
                subject="PickCart Admin Password Reset",
                recipients=[email],
                body=f"""
Hello Admin,

Click the link below to reset your password:

{reset_link}

This link will expire in 15 minutes.
"""
            )
            mail.send(msg)
            flash("Reset link sent to your email", "success")

        except Exception as e:
            print("MAIL ERROR:", e)
            flash("Failed to send email", "danger")

        return redirect(url_for('admin_forgot_password'))

    return render_template('admin/admin_forgot_password.html')

# ===================== RESET PASSWORD ====================
@app.route('/admin/reset-password/<token>', methods=['GET', 'POST'])
def admin_reset_password(token):

    conn = get_db_connection()
    conn.row_factory = sqlite3.Row   # ✅ IMPORTANT
    cursor = conn.cursor()

    # Validate token manually (SQLite does not support NOW())
    cursor.execute("""
        SELECT admin_id, reset_token_expiry
        FROM admin
        WHERE reset_token = ?
    """, (token,))
    
    admin = cursor.fetchone()

    if not admin:
        conn.close()
        flash("Invalid reset link!", "danger")
        return redirect('/admin-login')

    # Check expiry manually
    expiry_time = datetime.fromisoformat(admin['reset_token_expiry'])

    if datetime.now() > expiry_time:
        conn.close()
        flash("Reset link expired!", "danger")
        return redirect('/admin-login')

    if request.method == 'POST':
        new_password = request.form['password']

        hashed_password = bcrypt.hashpw(
            new_password.encode('utf-8'),
            bcrypt.gensalt()
        )

        cursor.execute("""
            UPDATE admin
            SET password = ?,
                reset_token = NULL,
                reset_token_expiry = NULL
            WHERE admin_id = ?
        """, (hashed_password, admin['admin_id']))

        conn.commit()
        conn.close()

        flash("Password reset successful! Please login.", "success")
        return redirect('/admin-login')

    conn.close()
    return render_template("admin/reset_password.html", token=token)



# ============================================================
# RUN APP
# ============================================================
if __name__ == '__main__':
    app.run(debug=True)