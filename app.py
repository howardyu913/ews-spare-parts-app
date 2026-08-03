"""
EWS Spare Parts Tracking APP
修补件流程透明化Web应用
EWS免登录访问，PHX独立登录入口
"""

import os
import sqlite3
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path

from flask import Flask, render_template, request, redirect, url_for, flash, send_file, session
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import pandas as pd
import openpyxl
from openpyxl.styles import Alignment, Font

# ====== Config ======
BASE_DIR = Path(__file__).parent
UPLOAD_FOLDER = BASE_DIR / 'uploads'
DB_PATH = BASE_DIR / 'spare_parts.db'

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'ews-spare-parts-secret-key-2026')
app.config['UPLOAD_FOLDER'] = str(UPLOAD_FOLDER)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

ALLOWED_EXTENSIONS = {'xlsx', 'xls'}

# ====== Database Init ======
def init_db():
    conn = sqlite3.connect(str(DB_PATH))
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('PHX', 'YCH', 'EWS')),
            email TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pi_number TEXT UNIQUE NOT NULL,
            country TEXT NOT NULL CHECK(country IN ('NORWAY', 'Switzerland', 'EU')),
            status TEXT NOT NULL DEFAULT 'PI Confirmed',
            progress INTEGER DEFAULT 10,
            plan_pi_date TEXT,
            plan_placed_date TEXT,
            plan_delivered_date TEXT,
            plan_ready_date TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            created_by INTEGER NOT NULL,
            excel_file TEXT,
            FOREIGN KEY (created_by) REFERENCES users(id)
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS order_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            status TEXT NOT NULL,
            changed_by INTEGER NOT NULL,
            changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            notes TEXT,
            FOREIGN KEY (order_id) REFERENCES orders(id),
            FOREIGN KEY (changed_by) REFERENCES users(id)
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS spare_parts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            part_name TEXT,
            part_no TEXT,
            sku_phx TEXT,
            sku_ews TEXT,
            free_qty INTEGER DEFAULT 0,
            paid_qty INTEGER DEFAULT 0,
            total_qty INTEGER DEFAULT 0,
            unit_price REAL,
            amount REAL,
            material_name TEXT,
            supplier TEXT,
            surface TEXT,
            material TEXT,
            spec_desc TEXT,
            model TEXT,
            qty INTEGER,
            remarks TEXT,
            order_date TEXT,
            delivery_date TEXT,
            deliver_time TEXT,
            FOREIGN KEY (order_id) REFERENCES orders(id)
        )
    """)

    for col in ['progress', 'plan_pi_date', 'plan_placed_date', 'plan_delivered_date', 'plan_ready_date']:
        try:
            c.execute(f'SELECT {col} FROM orders LIMIT 1')
        except sqlite3.OperationalError:
            if col == 'progress':
                c.execute(f'ALTER TABLE orders ADD COLUMN {col} INTEGER DEFAULT 10')
                for status, default_progress in [
                    ('PI Confirmed', 10), ('Order Placed', 20), ('Order Processing', 30),
                    ('Order Delivered', 90), ('Order Ready', 100)
                ]:
                    c.execute('UPDATE orders SET progress = ? WHERE status = ?', (default_progress, status))
            else:
                c.execute(f'ALTER TABLE orders ADD COLUMN {col} TEXT')

    phx_pw = generate_password_hash('Shphoenix1', method='pbkdf2:sha256')
    default_users = [
        ('phx_admin', phx_pw, 'PHX', 'howard@phoenix-bicycle.com'),
        ('ych_user', generate_password_hash('ych123', method='pbkdf2:sha256'), 'YCH', 'business@ych.com'),
        ('ews_joel', generate_password_hash('ews123', method='pbkdf2:sha256'), 'EWS', 'joel@ews.com'),
        ('ews_tina', generate_password_hash('ews123', method='pbkdf2:sha256'), 'EWS', 'tina@ews.com'),
    ]
    for username, password, role, email in default_users:
        c.execute('SELECT id FROM users WHERE username = ?', (username,))
        if not c.fetchone():
            c.execute('INSERT INTO users (username, password, role, email) VALUES (?, ?, ?, ?)',
                      (username, password, role, email))
        else:
            c.execute('UPDATE users SET password = ? WHERE username = ?', (password, username))
    
    # Migrate old country names: Sweden -> EU, EU -> NORWAY
    try:
        c.execute("SELECT 1 FROM orders WHERE country = 'Sweden' OR country = 'EU' LIMIT 1")
        if c.fetchone():
            c.execute("PRAGMA foreign_keys=OFF")
            c.execute('''CREATE TABLE orders_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pi_number TEXT UNIQUE NOT NULL,
                country TEXT NOT NULL CHECK(country IN ('NORWAY', 'Switzerland', 'EU')),
                status TEXT NOT NULL DEFAULT 'PI Confirmed',
                progress INTEGER DEFAULT 10,
                plan_pi_date TEXT,
                plan_placed_date TEXT,
                plan_delivered_date TEXT,
                plan_ready_date TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                created_by INTEGER NOT NULL,
                excel_file TEXT,
                FOREIGN KEY (created_by) REFERENCES users(id)
            )''')
            c.execute('''INSERT INTO orders_new
                SELECT id, pi_number,
                    CASE country WHEN 'Sweden' THEN 'EU' WHEN 'EU' THEN 'NORWAY' ELSE country END,
                    status, progress, plan_pi_date, plan_placed_date, plan_delivered_date, plan_ready_date,
                    created_at, updated_at, created_by, excel_file
                FROM orders''')
            c.execute("DROP TABLE orders")
            c.execute("ALTER TABLE orders_new RENAME TO orders")
            c.execute("PRAGMA foreign_keys=ON")
            print("Country migration completed!")
    except Exception as e:
        print(f"Migration check: {e}")
    
    conn.commit()
    conn.close()
    print("Database initialized!")


def _generate_default_plan_dates(created_at_str):
    try:
        base = datetime.strptime(created_at_str[:10], '%Y-%m-%d')
    except Exception:
        base = datetime.now()
    return {
        'plan_pi_date': base.strftime('%Y-%m-%d'),
        'plan_placed_date': (base + timedelta(days=10)).strftime('%Y-%m-%d'),
        'plan_delivered_date': (base + timedelta(days=70)).strftime('%Y-%m-%d'),
        'plan_ready_date': (base + timedelta(days=85)).strftime('%Y-%m-%d'),
    }


# ====== Helpers ======
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def _ensure_db_initialized():
    """Ensure database file exists with all required tables."""
    if not DB_PATH.exists():
        init_db()
        return
    required_tables = ['users', 'orders', 'order_history', 'spare_parts']
    try:
        conn = sqlite3.connect(str(DB_PATH))
        c = conn.cursor()
        for table in required_tables:
            c.execute(f"SELECT 1 FROM {table} LIMIT 1")
        conn.close()
    except sqlite3.OperationalError:
        init_db()


def get_db():
    _ensure_db_initialized()
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def get_current_role():
    return session.get('user_role', 'EWS')


def is_phx():
    return session.get('user_role') == 'PHX'


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please login first.', 'warning')
            return redirect(url_for('phx_login'))
        return f(*args, **kwargs)
    return decorated


def phx_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not is_phx():
            flash('PHX access required.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated


def get_status_info(status):
    info = {
        'PI Confirmed': {'color': '#3498db', 'icon': 'fa-file-contract', 'days_limit': 10, 'default_progress': 10},
        'Order Placed': {'color': '#9b59b6', 'icon': 'fa-shopping-cart', 'days_limit': 14, 'default_progress': 20},
        'Order Processing': {'color': '#f39c12', 'icon': 'fa-cogs', 'days_limit': None, 'default_progress': 30},
        'Order Delivered': {'color': '#e67e22', 'icon': 'fa-truck', 'days_limit': None, 'default_progress': 90},
        'Order Ready': {'color': '#27ae60', 'icon': 'fa-check-circle', 'days_limit': None, 'default_progress': 100}
    }
    return info.get(status, {'color': '#95a5a6', 'icon': 'fa-question', 'days_limit': None, 'default_progress': 0})


def get_default_progress(status):
    return get_status_info(status).get('default_progress', 0)


def get_status_flow():
    return ['PI Confirmed', 'Order Placed', 'Order Processing', 'Order Delivered', 'Order Ready']


def get_next_status(current):
    flow = get_status_flow()
    try:
        idx = flow.index(current)
        if idx < len(flow) - 1:
            return flow[idx + 1]
    except ValueError:
        pass
    return None


def get_prev_status(current):
    flow = get_status_flow()
    try:
        idx = flow.index(current)
        if idx > 0:
            return flow[idx - 1]
    except ValueError:
        pass
    return None


def format_excel_workbook(filepath, sku_cols=None, center_cols=None, date_cols=None):
    wb = openpyxl.load_workbook(filepath)
    ws = wb.active
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal='center', vertical='center')
    if sku_cols:
        for col_idx in sku_cols:
            for row in range(2, ws.max_row + 1):
                cell = ws.cell(row=row, column=col_idx)
                cell.number_format = '@'
                cell.alignment = Alignment(horizontal='center', vertical='center')
    if center_cols:
        for col_idx in center_cols:
            for row in range(2, ws.max_row + 1):
                cell = ws.cell(row=row, column=col_idx)
                cell.alignment = Alignment(horizontal='center', vertical='center')
    if date_cols:
        for col_idx in date_cols:
            for row in range(2, ws.max_row + 1):
                cell = ws.cell(row=row, column=col_idx)
                cell.alignment = Alignment(horizontal='center', vertical='center')
    for col in ws.columns:
        max_length = 0
        column = col[0].column_letter
        for cell in col:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except Exception:
                pass
        adjusted_width = min(max_length + 2, 50)
        ws.column_dimensions[column].width = adjusted_width
    wb.save(filepath)
    return True


def parse_excel(filepath, order_id):
    """Parse Excel with flexible column name mapping and multiple header attempts."""
    import sys
    
    def log(msg):
        app.logger.info(msg)
        print(msg, file=sys.stderr)
    
    # Try different header rows (some files have title rows before headers)
    df = None
    used_header = 0
    for header_row in [0, 1, 2, 3]:
        try:
            tmp = pd.read_excel(filepath, header=header_row)
            if tmp.empty:
                log(f"Header row {header_row}: empty dataframe")
                continue
            cols = [str(c).strip() for c in tmp.columns if str(c) != 'nan']
            log(f"Header row {header_row}: columns = {cols}")
            known_names = ['Part', 'SKU', 'Total', 'Amount', 'Deliver', 'Qty', 'Price', '物料', '数量', '金额', '零件']
            matched = any(any(kn in c for kn in known_names) for c in cols)
            if matched or len(cols) >= 5:
                df = tmp
                used_header = header_row
                log(f"Using header row {header_row}")
                break
            else:
                log(f"Header row {header_row}: no known columns found")
        except Exception as e:
            log(f"Header row {header_row} failed: {e}")
            continue
    
    if df is None:
        log("ERROR: Could not find valid header in any row 0-3")
        return False
    
    # Column name mapping (flexible matching)
    col_map = {}
    for col in df.columns:
        col_str = str(col).strip()
        if col_str in ['Part', 'part', 'Part Name', '物料名称', '零件名称', '名称']:
            col_map['part'] = col_str
        elif col_str in ['Part No.', 'Part No', 'part_no', 'Part Number', '零件编号', '编号']:
            col_map['part_no'] = col_str
        elif col_str in ['SKU-PHX', 'SKU PHX', 'sku_phx', 'SKU_PHX', 'PHX']:
            col_map['sku_phx'] = col_str
        elif col_str in ['SKU-EWS', 'SKU EWS', 'sku_ews', 'SKU_EWS', 'EWS']:
            col_map['sku_ews'] = col_str
        elif col_str in ['Free Quantity', 'Free Qty', 'Free', '免费数量']:
            col_map['free_qty'] = col_str
        elif col_str in ['Qty.', 'Qty', 'Quantity', 'Paid Qty', '数量']:
            col_map['paid_qty'] = col_str
        elif col_str in ['Total', 'total', 'Total Qty', '总数量', '合计']:
            col_map['total'] = col_str
        elif col_str in ['Unit Price', 'UnitPrice', 'unit_price', '单价', 'Price']:
            col_map['unit_price'] = col_str
        elif col_str in ['Amount', 'amount', 'Total Amount', '金额']:
            col_map['amount'] = col_str
        elif col_str in ['Deliver Time', 'DeliverTime', 'deliver_time', 'Delivery Time', '交付时间', 'Delivery']:
            col_map['deliver_time'] = col_str
        elif col_str in ['Supplier', '供应商']:
            col_map['supplier'] = col_str
        elif col_str in ['Delivery Date', 'delivery_date', '交期']:
            col_map['delivery_date'] = col_str
        elif col_str in ['Order Date', 'order_date', '下单日期']:
            col_map['order_date'] = col_str
    
    log(f"Column mapping: {col_map}")
    
    if not col_map:
        log("ERROR: No columns could be mapped")
        return False
    
    try:
        conn = get_db()
        c = conn.cursor()
        c.execute('DELETE FROM spare_parts WHERE order_id = ?', (order_id,))
        
        inserted = 0
        for idx, row in df.iterrows():
            try:
                if row.isna().all():
                    continue
                
                deliver_time = str(row.get(col_map.get('deliver_time', 'Deliver Time'), '')).strip()
                
                def safe_int(val, default=0):
                    try:
                        return int(float(val)) if val and str(val).strip() and str(val) != 'nan' else default
                    except:
                        return default
                
                def safe_float(val, default=0.0):
                    try:
                        return float(val) if val and str(val).strip() and str(val) != 'nan' else default
                    except:
                        return default
                
                part_name = str(row.get(col_map.get('part', 'Part'), '')).strip()
                part_no = str(row.get(col_map.get('part_no', 'Part No.'), '')).strip()
                sku_phx = str(row.get(col_map.get('sku_phx', 'SKU-PHX'), '')).strip()
                sku_ews = str(row.get(col_map.get('sku_ews', 'SKU-EWS'), '')).strip()
                
                if not any([part_name, part_no, sku_phx, sku_ews]):
                    continue
                
                c.execute("""INSERT INTO spare_parts
                    (order_id, part_name, part_no, sku_phx, sku_ews, free_qty, paid_qty, total_qty,
                     unit_price, amount, supplier, order_date, delivery_date, deliver_time)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (order_id, part_name, part_no, sku_phx, sku_ews,
                     safe_int(row.get(col_map.get('free_qty', 'Free Quantity'))),
                     safe_int(row.get(col_map.get('paid_qty', 'Qty.'))),
                     safe_int(row.get(col_map.get('total', 'Total'))),
                     safe_float(row.get(col_map.get('unit_price', 'Unit Price'))),
                     safe_float(row.get(col_map.get('amount', 'Amount'))),
                     str(row.get(col_map.get('supplier', 'Supplier'), '')).strip(),
                     str(row.get(col_map.get('order_date', '下单日期'), '')).strip(),
                     str(row.get(col_map.get('delivery_date', '交期'), '')).strip(),
                     deliver_time))
                inserted += 1
            except Exception as e:
                log(f"Row {idx} error: {e}")
                continue
        
        conn.commit()
        conn.close()
        log(f"Successfully inserted {inserted} parts for order {order_id}")
        return inserted > 0
    except Exception as e:
        log(f"Database error: {e}")
        import traceback
        log(traceback.format_exc())
        return False


def _diagnose_excel(filepath):
    """Diagnose Excel file and return detailed info without writing to DB."""
    import sys
    logs = []
    def log(msg):
        logs.append(msg)
        app.logger.info(msg)
        print(msg, file=sys.stderr)
    
    df = None
    used_header = -1
    for header_row in [0, 1, 2, 3, 4, 5]:
        try:
            tmp = pd.read_excel(filepath, header=header_row)
            if tmp.empty:
                log(f"Header row {header_row}: empty")
                continue
            cols = [str(c).strip() for c in tmp.columns if str(c) != 'nan']
            log(f"Header row {header_row}: {cols}")
            known = ['Part', 'SKU', 'Total', 'Amount', 'Deliver', 'Qty', 'Price', '物料', '数量', '金额', '零件']
            if any(any(k in c for k in known) for c in cols) or len(cols) >= 5:
                df = tmp
                used_header = header_row
                log(f"Selected header row {header_row}")
                break
        except Exception as e:
            log(f"Header row {header_row} error: {e}")
    
    if df is None:
        return {'success': False, 'logs': logs, 'error': 'No valid header found'}
    
    # Sample first few rows
    sample = []
    for idx, row in df.head(5).iterrows():
        sample.append({str(c): str(row.get(c, '')) for c in df.columns})
    
    return {
        'success': True,
        'header_row': used_header,
        'columns': [str(c) for c in df.columns],
        'row_count': len(df),
        'sample_rows': sample,
        'logs': logs
    }
    """Parse Excel with flexible column name mapping and better error reporting."""
    try:
        df = pd.read_excel(filepath, header=0)
        
        # Debug: print actual column names found
        print(f"Excel columns found: {list(df.columns)}")
        
        # Column name mapping (flexible matching)
        col_map = {}
        for col in df.columns:
            col_str = str(col).strip()
            if col_str in ['Part', 'part', 'Part Name', '物料名称']:
                col_map['part'] = col_str
            elif col_str in ['Part No.', 'Part No', 'part_no', 'Part Number']:
                col_map['part_no'] = col_str
            elif col_str in ['SKU-PHX', 'SKU PHX', 'sku_phx', 'SKU_PHX']:
                col_map['sku_phx'] = col_str
            elif col_str in ['SKU-EWS', 'SKU EWS', 'sku_ews', 'SKU_EWS']:
                col_map['sku_ews'] = col_str
            elif col_str in ['Free Quantity', 'Free Qty', 'Free', '免费数量']:
                col_map['free_qty'] = col_str
            elif col_str in ['Qty.', 'Qty', 'Quantity', 'Paid Qty', '数量']:
                col_map['paid_qty'] = col_str
            elif col_str in ['Total', 'total', 'Total Qty', '总数量']:
                col_map['total'] = col_str
            elif col_str in ['Unit Price', 'UnitPrice', 'unit_price', '单价']:
                col_map['unit_price'] = col_str
            elif col_str in ['Amount', 'amount', 'Total Amount', '金额']:
                col_map['amount'] = col_str
            elif col_str in ['Deliver Time', 'DeliverTime', 'deliver_time', 'Delivery Time', '交付时间']:
                col_map['deliver_time'] = col_str
            elif col_str in ['Supplier', '供应商']:
                col_map['supplier'] = col_str
            elif col_str in ['Delivery Date', 'delivery_date', '交期']:
                col_map['delivery_date'] = col_str
            elif col_str in ['Order Date', 'order_date', '下单日期']:
                col_map['order_date'] = col_str
        
        print(f"Column mapping: {col_map}")
        
        conn = get_db()
        c = conn.cursor()
        c.execute('DELETE FROM spare_parts WHERE order_id = ?', (order_id,))
        
        inserted = 0
        for idx, row in df.iterrows():
            try:
                deliver_time = str(row.get(col_map.get('deliver_time', 'Deliver Time'), '')).strip()
                
                def safe_int(val, default=0):
                    try:
                        return int(float(val)) if val and str(val).strip() else default
                    except:
                        return default
                
                def safe_float(val, default=0.0):
                    try:
                        return float(val) if val and str(val).strip() else default
                    except:
                        return default
                
                part_name = str(row.get(col_map.get('part', 'Part'), '')).strip()
                part_no = str(row.get(col_map.get('part_no', 'Part No.'), '')).strip()
                sku_phx = str(row.get(col_map.get('sku_phx', 'SKU-PHX'), '')).strip()
                sku_ews = str(row.get(col_map.get('sku_ews', 'SKU-EWS'), '')).strip()
                
                c.execute("""INSERT INTO spare_parts
                    (order_id, part_name, part_no, sku_phx, sku_ews, free_qty, paid_qty, total_qty,
                     unit_price, amount, supplier, order_date, delivery_date, deliver_time)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (order_id, part_name, part_no, sku_phx, sku_ews,
                     safe_int(row.get(col_map.get('free_qty', 'Free Quantity'))),
                     safe_int(row.get(col_map.get('paid_qty', 'Qty.'))),
                     safe_int(row.get(col_map.get('total', 'Total'))),
                     safe_float(row.get(col_map.get('unit_price', 'Unit Price'))),
                     safe_float(row.get(col_map.get('amount', 'Amount'))),
                     str(row.get(col_map.get('supplier', 'Supplier'), '')).strip(),
                     str(row.get(col_map.get('order_date', '下单日期'), '')).strip(),
                     str(row.get(col_map.get('delivery_date', '交期'), '')).strip(),
                     deliver_time))
                inserted += 1
            except Exception as e:
                print(f"Row {idx} error: {e}")
                continue
        
        conn.commit()
        conn.close()
        print(f"Successfully inserted {inserted} parts")
        return inserted > 0
    except Exception as e:
        print(f"Parse error: {e}")
        import traceback
        traceback.print_exc()
        return False


def gen_ews_excel(order_id, output_path):
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM spare_parts WHERE order_id = ?', (order_id,))
    items = c.fetchall()
    conn.close()
    if not items:
        return False
    data = []
    for item in items:
        data.append({
            'Part': item['part_name'], 'Part No.': item['part_no'],
            'SKU-PHX': item['sku_phx'], 'SKU-EWS': item['sku_ews'],
            'Free Quantity': item['free_qty'], 'Qty.': item['paid_qty'],
            'Total': item['total_qty'], 'Unit Price': item['unit_price'],
            'Amount': item['amount'], 'Deliver Time': item['deliver_time']
        })
    pd.DataFrame(data).to_excel(output_path, index=False)
    format_excel_workbook(output_path, sku_cols=[3, 4], center_cols=[3, 4, 9], date_cols=[10])
    return True


def format_full_excel(filepath):
    wb = openpyxl.load_workbook(filepath)
    ws = wb.active
    headers = [cell.value for cell in ws[1]]
    col_map = {}
    for idx, h in enumerate(headers, 1):
        if h:
            col_map[str(h).strip()] = idx
    sku_cols = []
    for key in ['SKU-PHX', 'SKU-EWS']:
        if key in col_map:
            sku_cols.append(col_map[key])
    center_cols = []
    for key in ['SKU-PHX', 'SKU-EWS', 'Unit Price', 'Amount']:
        if key in col_map:
            center_cols.append(col_map[key])
    date_cols = []
    for key in ['下单日期', '交期', 'Deliver Time']:
        if key in col_map:
            date_cols.append(col_map[key])
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal='center', vertical='center')
    for col_idx in sku_cols:
        for row in range(2, ws.max_row + 1):
            cell = ws.cell(row=row, column=col_idx)
            cell.number_format = '@'
            cell.alignment = Alignment(horizontal='center', vertical='center')
    for col_idx in center_cols:
        for row in range(2, ws.max_row + 1):
            cell = ws.cell(row=row, column=col_idx)
            cell.alignment = Alignment(horizontal='center', vertical='center')
    for col_idx in date_cols:
        for row in range(2, ws.max_row + 1):
            cell = ws.cell(row=row, column=col_idx)
            cell.alignment = Alignment(horizontal='center', vertical='center')
    for col in ws.columns:
        max_length = 0
        column = col[0].column_letter
        for cell in col:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except Exception:
                pass
        adjusted_width = min(max_length + 2, 50)
        ws.column_dimensions[column].width = adjusted_width
    wb.save(filepath)
    return True


def _compute_overall_stats(conn):
    c = conn.cursor()
    # Total parts = SUM of total_qty (G column), not row count
    c.execute('SELECT COALESCE(SUM(total_qty), 0) FROM spare_parts')
    total_parts = c.fetchone()[0]
    c.execute("SELECT COALESCE(SUM(total_qty), 0) FROM spare_parts WHERE deliver_time = 'Delivered'")
    delivered_parts = c.fetchone()[0]
    global_pct = round(delivered_parts / total_parts * 100) if total_parts else 0
    country_stats = {}
    for country in ['NORWAY', 'Switzerland', 'EU']:
        c.execute('SELECT COALESCE(SUM(total_qty), 0) FROM spare_parts sp JOIN orders o ON sp.order_id = o.id WHERE o.country = ?', (country,))
        c_total = c.fetchone()[0]
        c.execute("""SELECT COALESCE(SUM(total_qty), 0) FROM spare_parts sp
                     JOIN orders o ON sp.order_id = o.id
                     WHERE o.country = ? AND sp.deliver_time = 'Delivered'""", (country,))
        c_delivered = c.fetchone()[0]
        country_stats[country] = {
            'total': c_total,
            'delivered': c_delivered,
            'pct': round(c_delivered / c_total * 100) if c_total else 0
        }
    return {
        'global': {'total': total_parts, 'delivered': delivered_parts, 'pct': global_pct},
        'by_country': country_stats
    }


# ====== Routes ======

@app.route('/')
def index():
    return redirect(url_for('dashboard'))


@app.route('/dashboard')
def dashboard():
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM orders ORDER BY created_at DESC')
    orders = c.fetchall()
    conn.close()

    order_data = []
    for order in orders:
        info = get_status_info(order['status'])
        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT * FROM order_history WHERE order_id = ? ORDER BY changed_at DESC', (order['id'],))
        history = c.fetchall()
        # Use SUM(total_qty) instead of COUNT(*) for accurate part quantities
        c.execute('SELECT COALESCE(SUM(total_qty), 0) FROM spare_parts WHERE order_id = ?', (order['id'],))
        total_parts = c.fetchone()[0]
        c.execute("SELECT COALESCE(SUM(total_qty), 0) FROM spare_parts WHERE order_id = ? AND deliver_time = 'Delivered'", (order['id'],))
        delivered_parts = c.fetchone()[0]
        delivery_progress = round(delivered_parts / total_parts * 100) if total_parts else 0
        conn.close()
        order_data.append({
            'id': order['id'],
            'pi_number': order['pi_number'],
            'country': order['country'],
            'status': order['status'],
            'progress': order['progress'],
            'created_at': order['created_at'],
            'updated_at': order['updated_at'],
            'status_info': info,
            'history': history,
            'total_parts': total_parts,
            'delivered_parts': delivered_parts,
            'delivery_progress': delivery_progress
        })

    conn = get_db()
    stats = _compute_overall_stats(conn)
    conn.close()

    return render_template('dashboard.html', orders=order_data, stats=stats,
                           is_phx=is_phx(), user_role=get_current_role())


@app.route('/order/<int:order_id>')
def order_detail(order_id):
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM orders WHERE id = ?', (order_id,))
    order = c.fetchone()
    if not order:
        conn.close()
        flash('Order not found.', 'danger')
        return redirect(url_for('dashboard'))
    c.execute('SELECT * FROM spare_parts WHERE order_id = ?', (order_id,))
    parts = c.fetchall()
    c.execute('SELECT h.*, u.username FROM order_history h JOIN users u ON h.changed_by = u.id WHERE order_id = ? ORDER BY h.changed_at DESC', (order_id,))
    history = c.fetchall()
    conn.close()
    info = get_status_info(order['status'])
    next_status = get_next_status(order['status'])
    prev_status = get_prev_status(order['status'])
    plan_dates = {
        'plan_pi_date': order['plan_pi_date'],
        'plan_placed_date': order['plan_placed_date'],
        'plan_delivered_date': order['plan_delivered_date'],
        'plan_ready_date': order['plan_ready_date'],
    }
    
    # Extra template variables
    status_flow = get_status_flow()
    conn2 = get_db()
    c2 = conn2.cursor()
    c2.execute('SELECT username FROM users WHERE id = ?', (order['created_by'],))
    creator = c2.fetchone()
    creator_name = creator['username'] if creator else 'Unknown'
    conn2.close()
    
    try:
        updated = datetime.strptime(order['updated_at'][:19], '%Y-%m-%d %H:%M:%S')
        days_since_update = (datetime.now() - updated).days
    except Exception:
        days_since_update = 0
    
    is_overdue = False
    days_remaining = None
    if order['status'] in ['PI Confirmed', 'Order Placed']:
        limit = get_status_info(order['status'])['days_limit']
        if limit:
            try:
                created = datetime.strptime(order['created_at'][:10], '%Y-%m-%d')
                days_elapsed = (datetime.now() - created).days
                days_remaining = limit - days_elapsed
                is_overdue = days_remaining < 0
            except Exception:
                pass
    
    return render_template('order_detail.html', order=order, parts=parts, history=history,
                           info=info, next_status=next_status, prev_status=prev_status,
                           plan_dates=plan_dates, status_flow=status_flow,
                           creator_name=creator_name, days_since_update=days_since_update,
                           is_overdue=is_overdue, days_remaining=days_remaining,
                           is_phx=is_phx(), user_role=get_current_role())


@app.route('/order/<int:order_id>/update_plan_dates', methods=['POST'])
@phx_required
def update_plan_dates(order_id):
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM orders WHERE id = ?', (order_id,))
    order = c.fetchone()
    if not order:
        conn.close()
        flash('Order not found.', 'danger')
        return redirect(url_for('dashboard'))
    plan_placed = request.form.get('plan_placed_date', '').strip()
    plan_delivered = request.form.get('plan_delivered_date', '').strip()
    plan_ready = request.form.get('plan_ready_date', '').strip()
    c.execute("""UPDATE orders SET
        plan_placed_date = COALESCE(NULLIF(?, ''), plan_placed_date),
        plan_delivered_date = COALESCE(NULLIF(?, ''), plan_delivered_date),
        plan_ready_date = COALESCE(NULLIF(?, ''), plan_ready_date),
        updated_at = CURRENT_TIMESTAMP
        WHERE id = ?""", (plan_placed, plan_delivered, plan_ready, order_id))
    conn.commit()
    conn.close()
    flash('Plan dates updated successfully.', 'success')
    return redirect(url_for('order_detail', order_id=order_id))


@app.route('/search-sku')
def search_sku():
    q = request.args.get('q', '').strip()
    results = []
    if q:
        conn = get_db()
        c = conn.cursor()
        c.execute("""SELECT sp.*, o.id as order_id, o.pi_number, o.country, o.status, o.plan_delivered_date
                     FROM spare_parts sp
                     JOIN orders o ON sp.order_id = o.id
                     WHERE sp.sku_phx LIKE ? OR sp.sku_ews LIKE ?
                     ORDER BY o.created_at DESC""", (f'%{q}%', f'%{q}%'))
        rows = c.fetchall()
        conn.close()
        for row in rows:
            dt = row['deliver_time']
            status_display = dt if dt else 'Not Delivered'
            results.append({
                'order_id': row['order_id'],
                'sku_phx': row['sku_phx'], 'sku_ews': row['sku_ews'],
                'part_name': row['part_name'], 'part_no': row['part_no'],
                'pi_number': row['pi_number'], 'country': row['country'],
                'order_status': row['status'],
                'deliver_time': status_display,
                'is_delivered': dt == 'Delivered',
                'qty': row['total_qty'], 'amount': row['amount']
            })
    return render_template('search_sku.html', query=q, results=results, is_phx=is_phx())


@app.route('/phx-login', methods=['GET', 'POST'])
def phx_login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT * FROM users WHERE username = ? AND role = "PHX"', (username,))
        user = c.fetchone()
        conn.close()
        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['user_role'] = user['role']
            flash('Welcome, PHX Admin!', 'success')
            return redirect(url_for('dashboard'))
        flash('Invalid PHX credentials.', 'danger')
    return render_template('phx_login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out.', 'info')
    return redirect(url_for('dashboard'))


@app.route('/create-order', methods=['GET', 'POST'])
@phx_required
def create_order():
    if request.method == 'POST':
        pi_number = request.form.get('pi_number', '').strip()
        country = request.form.get('country', 'NORWAY')
        file = request.files.get('excel_file')
        if not pi_number:
            flash('PI Number is required.', 'danger')
            return redirect(url_for('create_order'))
        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT id FROM orders WHERE pi_number = ?', (pi_number,))
        if c.fetchone():
            conn.close()
            flash('PI Number already exists.', 'danger')
            return redirect(url_for('create_order'))
        plan_dates = _generate_default_plan_dates(datetime.now().strftime('%Y-%m-%d'))
        c.execute("""INSERT INTO orders
            (pi_number, country, status, progress,
             plan_pi_date, plan_placed_date, plan_delivered_date, plan_ready_date,
             created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                  (pi_number, country, 'PI Confirmed', 10,
                   plan_dates['plan_pi_date'], plan_dates['plan_placed_date'],
                   plan_dates['plan_delivered_date'], plan_dates['plan_ready_date'],
                   session['user_id']))
        order_id = c.lastrowid
        if file and allowed_file(file.filename):
            filename = f"order_{order_id}_{secure_filename(file.filename)}"
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            format_full_excel(filepath)
            c.execute('UPDATE orders SET excel_file = ? WHERE id = ?', (filename, order_id))
            parse_excel(filepath, order_id)
        c.execute('INSERT INTO order_history (order_id, status, changed_by, notes) VALUES (?, ?, ?, ?)',
                  (order_id, 'PI Confirmed', session['user_id'], 'Order created'))
        conn.commit()
        conn.close()
        flash(f'Order {pi_number} created.', 'success')
        return redirect(url_for('dashboard'))
    return render_template('create_order.html')


@app.route('/order/<int:order_id>/update_status', methods=['POST'])
@phx_required
def update_status(order_id):
    new_status = request.form.get('new_status')
    notes = request.form.get('notes', '').strip()
    progress = request.form.get('progress', '').strip()
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM orders WHERE id = ?', (order_id,))
    order = c.fetchone()
    if not order:
        conn.close()
        flash('Order not found.', 'danger')
        return redirect(url_for('dashboard'))
    if new_status not in get_status_flow():
        conn.close()
        flash('Invalid status.', 'danger')
        return redirect(url_for('order_detail', order_id=order_id))
    update_progress = get_default_progress(new_status)
    if new_status == 'Order Processing' and progress:
        try:
            p = int(progress)
            if 30 <= p <= 89:
                update_progress = p
        except Exception:
            pass
    c.execute('UPDATE orders SET status = ?, progress = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?',
              (new_status, update_progress, order_id))
    c.execute('INSERT INTO order_history (order_id, status, changed_by, notes) VALUES (?, ?, ?, ?)',
              (order_id, new_status, session['user_id'], notes or f'Status updated to {new_status}'))
    conn.commit()
    conn.close()
    flash('Status updated.', 'success')
    return redirect(url_for('order_detail', order_id=order_id))


@app.route('/order/<int:order_id>/revert_status', methods=['POST'])
@phx_required
def revert_status(order_id):
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM orders WHERE id = ?', (order_id,))
    order = c.fetchone()
    if not order:
        conn.close()
        flash('Order not found.', 'danger')
        return redirect(url_for('dashboard'))
    prev = get_prev_status(order['status'])
    if not prev:
        conn.close()
        flash('Cannot revert from first status.', 'warning')
        return redirect(url_for('order_detail', order_id=order_id))
    new_progress = get_default_progress(prev)
    c.execute('UPDATE orders SET status = ?, progress = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?',
              (prev, new_progress, order_id))
    c.execute('INSERT INTO order_history (order_id, status, changed_by, notes) VALUES (?, ?, ?, ?)',
              (order_id, prev, session['user_id'], f'Reverted from {order["status"]} to {prev}'))
    conn.commit()
    conn.close()
    flash(f'Status reverted to {prev}.', 'success')
    return redirect(url_for('order_detail', order_id=order_id))


@app.route('/order/<int:order_id>/delete', methods=['POST'])
@phx_required
def delete_order(order_id):
    step = int(request.form.get('step', 1))
    if step < 3:
        flash(f'Delete confirmation step {step}/3 completed. Please confirm again.', 'warning')
        return redirect(url_for('order_detail', order_id=order_id))
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM orders WHERE id = ?', (order_id,))
    order = c.fetchone()
    if not order:
        conn.close()
        flash('Order not found.', 'danger')
        return redirect(url_for('dashboard'))
    c.execute('DELETE FROM spare_parts WHERE order_id = ?', (order_id,))
    c.execute('DELETE FROM order_history WHERE order_id = ?', (order_id,))
    c.execute('DELETE FROM orders WHERE id = ?', (order_id,))
    conn.commit()
    conn.close()
    flash('Order deleted.', 'success')
    return redirect(url_for('dashboard'))


@app.route('/order/<int:order_id>/upload_excel', methods=['POST'])
@phx_required
def upload_excel(order_id):
    file = request.files.get('excel_file')
    if not file or not allowed_file(file.filename):
        flash('Invalid file.', 'danger')
        return redirect(url_for('order_detail', order_id=order_id))
    filename = f"order_{order_id}_{secure_filename(file.filename)}"
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)
    format_full_excel(filepath)
    conn = get_db()
    c = conn.cursor()
    c.execute('UPDATE orders SET excel_file = ? WHERE id = ?', (filename, order_id))
    conn.commit()
    conn.close()
    if parse_excel(filepath, order_id):
        flash('Excel uploaded and parsed.', 'success')
    else:
        flash('Excel uploaded but parse failed.', 'warning')
    return redirect(url_for('order_detail', order_id=order_id))


@app.route('/order/<int:order_id>/download_excel')
def download_excel(order_id):
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM orders WHERE id = ?', (order_id,))
    order = c.fetchone()
    conn.close()
    if not order or not order['excel_file']:
        flash('File not found.', 'danger')
        return redirect(url_for('order_detail', order_id=order_id))
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], order['excel_file'])
    if not os.path.exists(filepath):
        flash('File not found on server.', 'danger')
        return redirect(url_for('order_detail', order_id=order_id))
    return send_file(filepath, as_attachment=True)


@app.route('/order/<int:order_id>/download_ews')
def download_ews(order_id):
    output_path = os.path.join(app.config['UPLOAD_FOLDER'], f'order_{order_id}_EWS_template.xlsx')
    if gen_ews_excel(order_id, output_path):
        return send_file(output_path, as_attachment=True)
    flash('Generate failed.', 'danger')
    return redirect(url_for('order_detail', order_id=order_id))


@app.route('/order/<int:order_id>/api')
def order_api(order_id):
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM orders WHERE id = ?', (order_id,))
    order = c.fetchone()
    if not order:
        conn.close()
        return {'error': 'Order not found'}, 404
    c.execute('SELECT * FROM spare_parts WHERE order_id = ?', (order_id,))
    parts = [dict(r) for r in c.fetchall()]
    conn.close()
    return {
        'order': dict(order),
        'parts': parts,
        'status_info': get_status_info(order['status'])
    }


@app.route('/diagnose-excel/<int:order_id>')
def diagnose_excel(order_id):
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT excel_file FROM orders WHERE id = ?', (order_id,))
    row = c.fetchone()
    conn.close()
    if not row or not row['excel_file']:
        return {'error': 'No Excel file for this order'}, 404
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], row['excel_file'])
    if not os.path.exists(filepath):
        return {'error': 'File not found on server'}, 404
    return _diagnose_excel(filepath)


@app.route('/health')
def health():
    return {'status': 'healthy', 'timestamp': datetime.now().isoformat()}


@app.errorhandler(500)
def handle_500_error(e):
    import traceback
    tb = traceback.format_exc()
    app.logger.error(f"500 error: {tb}")
    return {'error': 'Internal Server Error', 'traceback': tb}, 500


# ====== Init ======
UPLOAD_FOLDER.mkdir(exist_ok=True)
init_db()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5001))
    app.run(host='0.0.0.0', port=port, debug=False)
