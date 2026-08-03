"""
EWS Spare Parts Tracking APP
修补件流程透明化Web应用
EWS免登录访问，PHX独立登录入口
"""

import os
import sqlite3
from datetime import datetime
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
    
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('PHX', 'YCH', 'EWS')),
            email TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    c.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pi_number TEXT UNIQUE NOT NULL,
            country TEXT NOT NULL CHECK(country IN ('Sweden', 'Switzerland', 'EU')),
            status TEXT NOT NULL DEFAULT 'PI Confirmed',
            progress INTEGER DEFAULT 10,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            created_by INTEGER NOT NULL,
            excel_file TEXT,
            FOREIGN KEY (created_by) REFERENCES users(id)
        )
    ''')
    
    c.execute('''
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
    ''')
    
    c.execute('''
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
    ''')
    
    # 兼容旧数据库：添加 progress 列（如果不存在）
    try:
        c.execute('SELECT progress FROM orders LIMIT 1')
    except sqlite3.OperationalError:
        c.execute('ALTER TABLE orders ADD COLUMN progress INTEGER DEFAULT 10')
        # 为已有数据设置默认进度
        for status, default_progress in [
            ('PI Confirmed', 10), ('Order Placed', 20), ('Order Processing', 30),
            ('Order Delivered', 90), ('Order Ready', 100)
        ]:
            c.execute('UPDATE orders SET progress = ? WHERE status = ?', (default_progress, status))
    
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
    
    conn.commit()
    conn.close()
    print("Database initialized!")


# ====== Helpers ======
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def get_db():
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
    """Return status display info including color, icon, days limit, and default progress."""
    info = {
        'PI Confirmed': {'color': '#3498db', 'icon': 'fa-file-contract', 'days_limit': 10, 'default_progress': 10},
        'Order Placed': {'color': '#9b59b6', 'icon': 'fa-shopping-cart', 'days_limit': 14, 'default_progress': 20},
        'Order Processing': {'color': '#f39c12', 'icon': 'fa-cogs', 'days_limit': None, 'default_progress': 30},
        'Order Delivered': {'color': '#e67e22', 'icon': 'fa-truck', 'days_limit': None, 'default_progress': 90},
        'Order Ready': {'color': '#27ae60', 'icon': 'fa-check-circle', 'days_limit': None, 'default_progress': 100}
    }
    return info.get(status, {'color': '#95a5a6', 'icon': 'fa-question', 'days_limit': None, 'default_progress': 0})


def get_default_progress(status):
    """Get the default progress percentage for a given status."""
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
    """Apply formatting to Excel workbook:
    - sku_cols: columns to set as text format (no decimal)
    - center_cols: columns to center-align
    - date_cols: columns to center-align (date type)
    """
    wb = openpyxl.load_workbook(filepath)
    ws = wb.active
    
    # Header row formatting
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal='center', vertical='center')
    
    # SKU columns as text format (no decimal point, preserve leading zeros)
    if sku_cols:
        for col_idx in sku_cols:
            for row in range(2, ws.max_row + 1):
                cell = ws.cell(row=row, column=col_idx)
                cell.number_format = '@'  # Text format
                cell.alignment = Alignment(horizontal='center', vertical='center')
    
    # Center-align specified columns
    if center_cols:
        for col_idx in center_cols:
            for row in range(2, ws.max_row + 1):
                cell = ws.cell(row=row, column=col_idx)
                cell.alignment = Alignment(horizontal='center', vertical='center')
    
    # Date columns center-aligned
    if date_cols:
        for col_idx in date_cols:
            for row in range(2, ws.max_row + 1):
                cell = ws.cell(row=row, column=col_idx)
                cell.alignment = Alignment(horizontal='center', vertical='center')
    
    # Auto-adjust column widths
    for col in ws.columns:
        max_length = 0
        column = col[0].column_letter
        for cell in col:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except:
                pass
        adjusted_width = min(max_length + 2, 50)
        ws.column_dimensions[column].width = adjusted_width
    
    wb.save(filepath)
    return True


def parse_excel(filepath, order_id):
    try:
        df = pd.read_excel(filepath, header=0)
        conn = get_db()
        c = conn.cursor()
        c.execute('DELETE FROM spare_parts WHERE order_id = ?', (order_id,))
        
        for _, row in df.iterrows():
            try:
                c.execute('''INSERT INTO spare_parts
                    (order_id, part_name, part_no, sku_phx, sku_ews, free_qty, paid_qty, total_qty,
                     unit_price, amount, material_name, supplier, surface, material, spec_desc,
                     model, qty, remarks, order_date, delivery_date, deliver_time)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                    (order_id, str(row.get('Part', '')), str(row.get('Part No.', '')),
                     str(row.get('SKU-PHX', '')), str(row.get('SKU-EWS', '')),
                     int(row.get('Free Quantity', 0) or 0), int(row.get('Qty.', 0) or 0),
                     int(row.get('Total', 0) or 0), float(row.get('Unit Price', 0) or 0),
                     float(row.get('Amount', 0) or 0), str(row.get('物料名称', '')),
                     str(row.get('供应商', '')), str(row.get('表面', '')), str(row.get('材质', '')),
                     str(row.get('规格描述', '')), str(row.get('型号', '')),
                     int(row.get('数量', 0) or 0), str(row.get('备注', '')),
                     str(row.get('下单日期', '')), str(row.get('交期', '')),
                     str(row.get('Deliver Time', ''))))
            except Exception as e:
                print(f"Row error: {e}")
                continue
        
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"Parse error: {e}")
        return False


def gen_ews_excel(order_id, output_path):
    """Generate EWS Excel with formatting:
    - SKU columns as text (no decimal)
    - SKU, Amount, Date columns centered
    """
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
    
    # Apply formatting
    format_excel_workbook(
        output_path,
        sku_cols=[3, 4],        # C=SKU-PHX, D=SKU-EWS
        center_cols=[3, 4, 9],  # C=SKU-PHX, D=SKU-EWS, I=Amount
        date_cols=[10]          # J=DeliverTime
    )
    return True


def format_full_excel(filepath):
    """Format full Excel file (PHX/YCH download) with SKU text format and center alignment."""
    wb = openpyxl.load_workbook(filepath)
    ws = wb.active
    
    # Find column indices
    headers = [cell.value for cell in ws[1]]
    col_map = {}
    for idx, h in enumerate(headers, 1):
        if h:
            col_map[str(h).strip()] = idx
    
    # SKU columns: SKU-PHX, SKU-EWS
    sku_cols = []
    for key in ['SKU-PHX', 'SKU-EWS']:
        if key in col_map:
            sku_cols.append(col_map[key])
    
    # Amount columns: Unit Price, Amount
    center_cols = []
    for key in ['SKU-PHX', 'SKU-EWS', 'Unit Price', 'Amount']:
        if key in col_map:
            center_cols.append(col_map[key])
    
    # Date columns: 下单日期, 交期, Deliver Time
    date_cols = []
    for key in ['下单日期', '交期', 'Deliver Time']:
        if key in col_map:
            date_cols.append(col_map[key])
    
    # Header formatting
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal='center', vertical='center')
    
    # SKU as text format + center
    for col_idx in sku_cols:
        for row in range(2, ws.max_row + 1):
            cell = ws.cell(row=row, column=col_idx)
            cell.number_format = '@'  # Text format
            cell.alignment = Alignment(horizontal='center', vertical='center')
    
    # Center-align amount columns
    for col_idx in center_cols:
        for row in range(2, ws.max_row + 1):
            cell = ws.cell(row=row, column=col_idx)
            cell.alignment = Alignment(horizontal='center', vertical='center')
    
    # Center-align date columns
    for col_idx in date_cols:
        for row in range(2, ws.max_row + 1):
            cell = ws.cell(row=row, column=col_idx)
            cell.alignment = Alignment(horizontal='center', vertical='center')
    
    # Auto-adjust column widths
    for col in ws.columns:
        max_length = 0
        column = col[0].column_letter
        for cell in col:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except:
                pass
        adjusted_width = min(max_length + 2, 50)
        ws.column_dimensions[column].width = adjusted_width
    
    wb.save(filepath)
    return True


# ====== Routes ======
@app.route('/')
def index():
    return redirect(url_for('dashboard'))


@app.route('/phx-login', methods=['GET', 'POST'])
def phx_login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT * FROM users WHERE username = ?', (username,))
        user = c.fetchone()
        conn.close()
        if user and check_password_hash(user['password'], password):
            if user['role'] == 'PHX':
                session.update({'user_id': user['id'], 'username': user['username'],
                               'user_role': user['role'], 'user_email': user['email']})
                flash(f'Welcome, {username}!', 'success')
                return redirect(url_for('dashboard'))
            else:
                flash('PHX login only. Please use EWS/YCH accounts if available.', 'warning')
        else:
            flash('Invalid username or password.', 'danger')
    return render_template('phx_login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out.', 'info')
    return redirect(url_for('dashboard'))


@app.route('/dashboard')
def dashboard():
    conn = get_db()
    c = conn.cursor()
    c.execute('''SELECT o.*, u.username as creator_name FROM orders o
                 JOIN users u ON o.created_by = u.id ORDER BY o.created_at DESC''')
    orders = c.fetchall()
    conn.close()
    
    display = []
    for order in orders:
        d = dict(order)
        d['status_info'] = get_status_info(order['status'])
        # 确保进度值有效，回退到默认
        if d.get('progress') is None or d.get('progress') == 0:
            d['progress'] = get_default_progress(order['status'])
        updated = datetime.strptime(order['updated_at'], '%Y-%m-%d %H:%M:%S')
        d['days_since_update'] = (datetime.now() - updated).days
        display.append(d)
    
    role = get_current_role()
    username = session.get('username', 'Guest')
    
    return render_template('dashboard.html', orders=display,
                          user_role=role, user_name=username, is_phx=is_phx())


@app.route('/order/<int:order_id>')
def order_detail(order_id):
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT o.*, u.username as creator_name FROM orders o JOIN users u ON o.created_by = u.id WHERE o.id = ?', (order_id,))
    order = c.fetchone()
    if not order:
        flash('Order not found.', 'danger')
        return redirect(url_for('dashboard'))
    
    c.execute('''SELECT h.*, u.username as changer_name, u.role as changer_role FROM order_history h
                 JOIN users u ON h.changed_by = u.id WHERE h.order_id = ? ORDER BY h.changed_at DESC''', (order_id,))
    history = c.fetchall()
    c.execute('SELECT * FROM spare_parts WHERE order_id = ?', (order_id,))
    parts = c.fetchall()
    conn.close()
    
    d = dict(order)
    d['status_info'] = get_status_info(order['status'])
    # 确保进度值有效，回退到默认
    if d.get('progress') is None or d.get('progress') == 0:
        d['progress'] = get_default_progress(order['status'])
    d['next_status'] = get_next_status(order['status'])
    d['prev_status'] = get_prev_status(order['status'])
    
    updated = datetime.strptime(order['updated_at'], '%Y-%m-%d %H:%M:%S')
    days_limit = d['status_info'].get('days_limit')
    is_overdue = False
    days_remaining = None
    if days_limit:
        days_remaining = days_limit - (datetime.now() - updated).days
        is_overdue = days_remaining < 0
    
    role = get_current_role()
    username = session.get('username', 'Guest')
    
    return render_template('order_detail.html', order=d, history=history,
                          spare_parts=parts, user_role=role,
                          user_name=username, is_overdue=is_overdue,
                          days_remaining=days_remaining, status_flow=get_status_flow(),
                          is_phx=is_phx())


@app.route('/order/create', methods=['GET', 'POST'])
@login_required
@phx_required
def create_order():
    if request.method == 'POST':
        pi = request.form.get('pi_number', '').strip()
        country = request.form.get('country', '').strip()
        excel = request.files.get('excel_file')
        
        if not pi or not country:
            flash('PI Number and Country are required.', 'danger')
            return redirect(url_for('create_order'))
        
        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT id FROM orders WHERE pi_number = ?', (pi,))
        if c.fetchone():
            flash('PI Number already exists.', 'danger')
            conn.close()
            return redirect(url_for('create_order'))
        
        fname = None
        if excel and allowed_file(excel.filename):
            fname = secure_filename(f"{pi}_{excel.filename}")
            excel.save(os.path.join(app.config['UPLOAD_FOLDER'], fname))
        
        # PI Confirmed 默认进度 10
        c.execute('INSERT INTO orders (pi_number, country, status, progress, created_by, excel_file) VALUES (?, ?, ?, ?, ?, ?)',
                  (pi, country, 'PI Confirmed', 10, session['user_id'], fname))
        oid = c.lastrowid
        c.execute('INSERT INTO order_history (order_id, status, changed_by, notes) VALUES (?, ?, ?, ?)',
                  (oid, 'PI Confirmed', session['user_id'], 'Order created'))
        conn.commit()
        conn.close()
        
        if fname:
            parse_excel(os.path.join(app.config['UPLOAD_FOLDER'], fname), oid)
        
        flash('Order created!', 'success')
        return redirect(url_for('order_detail', order_id=oid))
    
    return render_template('create_order.html', user_role=session['user_role'], is_phx=True)


@app.route('/order/<int:order_id>/update_status', methods=['POST'])
@login_required
def update_status(order_id):
    status = request.form.get('status', '').strip()
    notes = request.form.get('notes', '').strip()
    if status not in get_status_flow():
        flash('Invalid status.', 'danger')
        return redirect(url_for('order_detail', order_id=order_id))
    
    # 获取新状态的默认进度
    default_progress = get_default_progress(status)
    
    conn = get_db()
    c = conn.cursor()
    c.execute('UPDATE orders SET status = ?, progress = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?',
              (status, default_progress, order_id))
    c.execute('INSERT INTO order_history (order_id, status, changed_by, notes) VALUES (?, ?, ?, ?)',
              (order_id, status, session['user_id'], notes or f'Status updated to {status} (Progress: {default_progress}%)'))
    conn.commit()
    conn.close()
    flash(f'Status updated to {status}. Progress: {default_progress}%', 'success')
    return redirect(url_for('order_detail', order_id=order_id))


@app.route('/order/<int:order_id>/update_progress', methods=['POST'])
@login_required
@phx_required
def update_progress(order_id):
    """PHX 手动更新 Order Processing 状态的进度百分比。"""
    try:
        progress = int(request.form.get('progress', '0').strip())
    except ValueError:
        flash('Invalid progress value.', 'danger')
        return redirect(url_for('order_detail', order_id=order_id))
    
    # 限制范围 30-89（Order Processing 状态区间）
    if progress < 30 or progress > 89:
        flash('Progress for Order Processing must be between 30% and 89%.', 'danger')
        return redirect(url_for('order_detail', order_id=order_id))
    
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT status, pi_number FROM orders WHERE id = ?', (order_id,))
    order = c.fetchone()
    if not order:
        conn.close()
        flash('Order not found.', 'danger')
        return redirect(url_for('dashboard'))
    
    if order['status'] != 'Order Processing':
        conn.close()
        flash('Progress can only be manually updated when status is "Order Processing".', 'warning')
        return redirect(url_for('order_detail', order_id=order_id))
    
    c.execute('UPDATE orders SET progress = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?',
              (progress, order_id))
    c.execute('''INSERT INTO order_history (order_id, status, changed_by, notes)
                 VALUES (?, ?, ?, ?)''',
              (order_id, order['status'], session['user_id'], f'Progress manually updated to {progress}%'))
    conn.commit()
    conn.close()
    flash(f'Progress updated to {progress}%.', 'success')
    return redirect(url_for('order_detail', order_id=order_id))


@app.route('/order/<int:order_id>/upload_excel', methods=['POST'])
@login_required
def upload_excel(order_id):
    excel = request.files.get('excel_file')
    if not excel or not allowed_file(excel.filename):
        flash('Please upload a valid Excel file.', 'danger')
        return redirect(url_for('order_detail', order_id=order_id))
    
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT pi_number FROM orders WHERE id = ?', (order_id,))
    order = c.fetchone()
    conn.close()
    if not order:
        flash('Order not found.', 'danger')
        return redirect(url_for('dashboard'))
    
    fname = secure_filename(f"{order['pi_number']}_updated_{datetime.now().strftime('%Y%m%d')}.xlsx")
    fpath = os.path.join(app.config['UPLOAD_FOLDER'], fname)
    excel.save(fpath)
    
    conn = get_db()
    c = conn.cursor()
    c.execute('UPDATE orders SET excel_file = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?', (fname, order_id))
    conn.commit()
    conn.close()
    parse_excel(fpath, order_id)
    flash('Excel uploaded and parsed!', 'success')
    return redirect(url_for('order_detail', order_id=order_id))


@app.route('/order/<int:order_id>/download_excel')
def download_excel(order_id):
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM orders WHERE id = ?', (order_id,))
    order = c.fetchone()
    conn.close()
    if not order:
        flash('Order not found.', 'danger')
        return redirect(url_for('dashboard'))
    
    role = get_current_role()
    
    if role == 'EWS':
        out = os.path.join(app.config['UPLOAD_FOLDER'], f"EWS_{order['pi_number']}.xlsx")
        if gen_ews_excel(order_id, out):
            return send_file(out, as_attachment=True, download_name=f'{order["pi_number"]}_EWS.xlsx')
        flash('No data available.', 'danger')
        return redirect(url_for('order_detail', order_id=order_id))
    else:
        if order['excel_file']:
            fpath = os.path.join(app.config['UPLOAD_FOLDER'], order['excel_file'])
            if os.path.exists(fpath):
                # Format the full Excel before sending
                try:
                    format_full_excel(fpath)
                except Exception as e:
                    print(f"Format error: {e}")
                return send_file(fpath, as_attachment=True, download_name=order['excel_file'])
        flash('File not found.', 'danger')
        return redirect(url_for('order_detail', order_id=order_id))


@app.route('/order/<int:order_id>/delete', methods=['POST'])
@login_required
@phx_required
def delete_order(order_id):
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT pi_number FROM orders WHERE id = ?', (order_id,))
    order = c.fetchone()
    if not order:
        flash('Order not found.', 'danger')
        conn.close()
        return redirect(url_for('dashboard'))
    
    pi_number = order['pi_number']
    c.execute('DELETE FROM spare_parts WHERE order_id = ?', (order_id,))
    c.execute('DELETE FROM order_history WHERE order_id = ?', (order_id,))
    c.execute('DELETE FROM orders WHERE id = ?', (order_id,))
    conn.commit()
    conn.close()
    flash(f'Order {pi_number} has been deleted.', 'success')
    return redirect(url_for('dashboard'))


@app.route('/order/<int:order_id>/revert_status', methods=['POST'])
@login_required
@phx_required
def revert_status(order_id):
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT status, pi_number FROM orders WHERE id = ?', (order_id,))
    order = c.fetchone()
    if not order:
        flash('Order not found.', 'danger')
        conn.close()
        return redirect(url_for('dashboard'))
    
    current = order['status']
    prev = get_prev_status(current)
    if not prev:
        flash('Cannot revert: already at the first status.', 'warning')
        conn.close()
        return redirect(url_for('order_detail', order_id=order_id))
    
    # 撤回时同步更新进度为上一状态的默认值
    prev_progress = get_default_progress(prev)
    
    c.execute('UPDATE orders SET status = ?, progress = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?',
              (prev, prev_progress, order_id))
    c.execute('''INSERT INTO order_history (order_id, status, changed_by, notes)
                 VALUES (?, ?, ?, ?)''',
              (order_id, prev, session['user_id'], f'REVERTED from {current} to {prev} (Progress: {prev_progress}%)'))
    conn.commit()
    conn.close()
    flash(f'Status reverted from {current} to {prev}. Progress: {prev_progress}%', 'success')
    return redirect(url_for('order_detail', order_id=order_id))


# ====== Error Handlers ======
@app.errorhandler(404)
def not_found(e):
    return render_template('error.html', error_code=404, error_message='Page not found'), 404


@app.errorhandler(500)
def server_error(e):
    return render_template('error.html', error_code=500, error_message='Server error'), 500


# ====== Startup Init ======
# Initialize database on startup (for both local dev and production/gunicorn)
init_db()

# Ensure uploads directory exists
os.makedirs(str(UPLOAD_FOLDER), exist_ok=True)


# ====== Local Dev Entry Point ======
if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5001)
