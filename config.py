# config.py
# ------------------------------------
# This file holds all configurations
# like Secret Key, Database connection
# details, Email settings, Razorpay keys etc.
# ------------------------------------

SECRET_KEY = "abc123"   # used for sessions

# MySQL Database Configuration
DB_HOST = "localhost"
DB_USER = "root"
DB_PASSWORD = "sonu"  # keep empty if no password
DB_NAME = "pickcart_db"

# Email SMTP Settings
MAIL_SERVER = 'smtp.gmail.com'
MAIL_PORT = 587
MAIL_USE_TLS = True
MAIL_USERNAME = 'sonusyed392@gmail.com'
MAIL_PASSWORD = 'spetdbrnktnnvhhh'   # Gmail App Password

RAZORPAY_KEY_ID = "rzp_test_SFJhJJ2ItrYEUk"
RAZORPAY_KEY_SECRET = "d4UJdprqs95hc65Ov47EREyN"


