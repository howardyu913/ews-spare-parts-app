#!/usr/bin/env python3
"""Diagnostic script for PythonAnywhere - run in Bash Console"""
import sqlite3
import sys

DB_PATH = '/home/YOUR_USERNAME/ews-spare-parts-dashboard/spare_parts.db'

def check_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    
    print("=" * 60)
    print("DIAGNOSTIC REPORT")
    print("=" * 60)
    
    # 1. Check orders
    c.execute('SELECT COUNT(*) FROM orders')
    order_count = c.fetchone()[0]
    print(f"\n1. Orders count: {order_count}")
    
    # 2. Check spare_parts
    c.execute('SELECT COUNT(*) FROM spare_parts')
    part_rows = c.fetchone()[0]
    print(f"2. Spare parts rows: {part_rows}")
    
    # 3. Check SUM(total_qty)
    c.execute('SELECT COALESCE(SUM(total_qty), 0) FROM spare_parts')
    total_qty = c.fetchone()[0]
    print(f"3. SUM(total_qty): {total_qty}")
    
    # 4. Check SUM delivered
    c.execute("SELECT COALESCE(SUM(total_qty), 0) FROM spare_parts WHERE deliver_time = 'Delivered'")
    delivered_qty = c.fetchone()[0]
    print(f"4. SUM(total_qty) Delivered: {delivered_qty}")
    
    # 5. Check sample data
    c.execute('SELECT part_name, sku_phx, sku_ews, total_qty, deliver_time FROM spare_parts LIMIT 3')
    rows = c.fetchall()
    print(f"\n5. Sample parts data:")
    for r in rows:
        print(f"   - {dict(r)}")
    
    # 6. Check SKU search
    c.execute("SELECT COUNT(*) FROM spare_parts WHERE sku_phx != '' OR sku_ews != ''")
    sku_count = c.fetchone()[0]
    print(f"\n6. Parts with SKU: {sku_count}")
    
    # 7. Check user_role logic
    print("\n7. user_role check:")
    print("   EWS user (not logged in) -> sees columns: Part, SKU-PHX, SKU-EWS, Total, Unit Price, Amount, Deliver Time")
    print("   PHX user (logged in) -> sees all columns")
    
    conn.close()
    
    print("\n" + "=" * 60)
    print("EXPECTED: If SUM(total_qty) > 0, dashboard stats should work")
    print("If SUM(total_qty) = 0, Excel 'Total' column may be empty or not parsed")
    print("=" * 60)

if __name__ == '__main__':
    check_db()
