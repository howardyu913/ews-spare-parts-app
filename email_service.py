"""
Email Service for EWS Spare Parts Tracking APP
Handles automated email reminders based on order status and deadlines.
"""

import smtplib
import sqlite3
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent / 'spare_parts.db'

# Email configuration (to be configured by user)
SMTP_SERVER = 'smtp.gmail.com'  # Change as needed
SMTP_PORT = 587
SMTP_USERNAME = ''  # Set your email
SMTP_PASSWORD = ''  # Set your app password
FROM_EMAIL = 'noreply@phoenix-bicycle.com'

# Reminder configuration
REMINDER_CONFIG = {
    'PI Confirmed': {
        'days_limit': 10,
        'reminder_start_day': 5,  # Start reminding after 5 days
        'subject': 'Reminder: PI Confirmed - Order needs to be placed',
        'message': 'Order {pi_number} has been in "PI Confirmed" status for {days} days. Please proceed to place the order.'
    },
    'Order Placed': {
        'days_limit': 14,
        'reminder_start_day': 7,  # Start reminding after 7 days
        'subject': 'Reminder: Order Placed - Delivery date needed',
        'message': 'Order {pi_number} has been in "Order Placed" status for {days} days. Please confirm the delivery date.'
    },
    'Order Processing': {
        'days_limit': None,
        'reminder_day': 0,  # Remind every Monday (day 0 = Monday)
        'subject': 'Reminder: Order Processing - Update delivery date',
        'message': 'Order {pi_number} is in processing. Please update the delivery date information.'
    },
    'Order Delivered': {
        'days_limit': None,
        'reminder_start_day': 0,  # Remind every workday
        'subject': 'Reminder: Order Delivered - Prepare for inspection',
        'message': 'Order {pi_number} has been delivered. Please prepare for EWS inspection.'
    }
}


def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def send_email(to_email, subject, body, html_body=None):
    """Send email using SMTP"""
    if not SMTP_USERNAME or not SMTP_PASSWORD:
        print("Email credentials not configured. Skipping email send.")
        return False
    
    try:
        msg = MIMEMultipart('alternative')
        msg['Subject'] = subject
        msg['From'] = FROM_EMAIL
        msg['To'] = to_email
        
        # Plain text part
        msg.attach(MIMEText(body, 'plain'))
        
        # HTML part (if provided)
        if html_body:
            msg.attach(MIMEText(html_body, 'html'))
        
        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.starttls()
            server.login(SMTP_USERNAME, SMTP_PASSWORD)
            server.send_message(msg)
        
        print(f"Email sent successfully to {to_email}")
        return True
    except Exception as e:
        print(f"Failed to send email: {e}")
        return False


def check_and_send_reminders():
    """Check all orders and send reminders if needed"""
    conn = get_db()
    c = conn.cursor()
    
    # Get all PHX users for reminders
    c.execute("SELECT email FROM users WHERE role = 'PHX' AND email IS NOT NULL")
    phx_emails = [row['email'] for row in c.fetchall()]
    
    # Get all active orders
    c.execute('SELECT * FROM orders WHERE status IN (?, ?, ?, ?)',
              ('PI Confirmed', 'Order Placed', 'Order Processing', 'Order Delivered'))
    orders = c.fetchall()
    
    today = datetime.now()
    
    for order in orders:
        status = order['status']
        config = REMINDER_CONFIG.get(status)
        
        if not config:
            continue
        
        updated_at = datetime.strptime(order['updated_at'], '%Y-%m-%d %H:%M:%S')
        days_elapsed = (today - updated_at).days
        
        should_remind = False
        
        if status in ['PI Confirmed', 'Order Placed']:
            # Remind after certain days, weekdays only
            if days_elapsed >= config['reminder_start_day']:
                # Check if today is a weekday (0=Monday, 6=Sunday)
                if today.weekday() < 5:
                    should_remind = True
        
        elif status == 'Order Processing':
            # Remind every Monday
            if today.weekday() == 0:  # Monday
                should_remind = True
        
        elif status == 'Order Delivered':
            # Remind every weekday
            if today.weekday() < 5:
                should_remind = True
        
        if should_remind and phx_emails:
            subject = config['subject']
            body = config['message'].format(
                pi_number=order['pi_number'],
                days=days_elapsed
            )
            
            # Create HTML body
            html_body = f"""
            <html>
            <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h2 style="color: #2c3e50;">EWS Spare Parts Tracking - Reminder</h2>
                    <div style="background-color: #f8f9fa; padding: 15px; border-radius: 8px; margin: 20px 0;">
                        <p><strong>Order:</strong> {order['pi_number']}</p>
                        <p><strong>Country:</strong> {order['country']}</p>
                        <p><strong>Status:</strong> {status}</p>
                        <p><strong>Days in current status:</strong> {days_elapsed}</p>
                    </div>
                    <p>{body}</p>
                    <p style="margin-top: 30px;">
                        <a href="#" style="background-color: #3498db; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px;">
                            View Order in APP
                        </a>
                    </p>
                    <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
                    <p style="color: #666; font-size: 12px;">
                        This is an automated reminder from EWS Spare Parts Tracking System.<br>
                        Please do not reply to this email.
                    </p>
                </div>
            </body>
            </html>
            """
            
            for email in phx_emails:
                if email:
                    send_email(email, subject, body, html_body)
    
    conn.close()


def get_reminder_summary():
    """Get summary of reminders that would be sent"""
    conn = get_db()
    c = conn.cursor()
    
    c.execute('SELECT * FROM orders WHERE status IN (?, ?, ?, ?)',
              ('PI Confirmed', 'Order Placed', 'Order Processing', 'Order Delivered'))
    orders = c.fetchall()
    conn.close()
    
    today = datetime.now()
    summary = []
    
    for order in orders:
        status = order['status']
        config = REMINDER_CONFIG.get(status)
        
        if not config:
            continue
        
        updated_at = datetime.strptime(order['updated_at'], '%Y-%m-%d %H:%M:%S')
        days_elapsed = (today - updated_at).days
        
        summary.append({
            'pi_number': order['pi_number'],
            'status': status,
            'days_elapsed': days_elapsed,
            'days_limit': config.get('days_limit'),
            'reminder_config': config
        })
    
    return summary


if __name__ == '__main__':
    # Test the reminder system
    print("Checking reminders...")
    check_and_send_reminders()
    print("Done!")
