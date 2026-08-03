"""
WSGI entry point for PythonAnywhere.
Replace YOUR_USERNAME with your actual PythonAnywhere username.
"""
import sys
import os

# ====== CONFIGURE THIS ======
USERNAME = 'YOUR_USERNAME'  # <-- Replace with your PythonAnywhere username
# ============================

PROJECT_PATH = f'/home/{USERNAME}/ews-spare-parts-dashboard'

if PROJECT_PATH not in sys.path:
    sys.path.insert(0, PROJECT_PATH)

# Ensure upload folder exists
UPLOAD_PATH = os.path.join(PROJECT_PATH, 'uploads')
os.makedirs(UPLOAD_PATH, exist_ok=True)

from app import app as application
