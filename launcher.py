import sys
import os

# Add user site-packages to path
sys.path.insert(0, '/Users/yujinghao/Library/Python/3.9/lib/python/site-packages')
os.chdir('/Users/yujinghao/Documents/kimi/workspace/ews_spare_parts_app')

print("=" * 50)
print("EWS Spare Parts Tracking APP Launcher")
print("=" * 50)

# Check dependencies
print("Checking Python packages...")
try:
    import flask, pandas, openpyxl
    print(f"  Flask: {flask.__version__}")
    print(f"  Pandas: {pandas.__version__}")
    print(f"  Openpyxl: {openpyxl.__version__}")
except ImportError as e:
    print(f"  Missing package: {e}")
    print("  Installing...")
    import subprocess
    subprocess.run([sys.executable, '-m', 'pip', 'install', 'flask', 'pandas', 'openpyxl', '--user'])
    print("  Please restart this launcher.")
    input("Press Enter to exit...")
    sys.exit(1)

# Import app
print("Loading app...")
from app import init_db, app

# Initialize DB
print("Initializing database...")
init_db()

# Start
print("\n" + "=" * 50)
print("Starting server at http://127.0.0.1:5001")
print("=" * 50)
print("Open your browser and go to: http://127.0.0.1:5001")
print("PHX Login: http://127.0.0.1:5001/phx-login")
print("  User: phx_admin  |  Password: Shphoenix1")
print("\nPress Ctrl+C to stop")
print("=" * 50 + "\n")

app.run(debug=False, host='127.0.0.1', port=5001)
