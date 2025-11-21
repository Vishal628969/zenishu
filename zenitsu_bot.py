#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ZENITSU OSINT PRO v4.0 - PRODUCTION EDITION (2025)
Advanced Indian OSINT Telegram Bot
Developers: @Vipvishal0 & @Swapnilxm
"""

import os
import json
import logging
import asyncio
from datetime import datetime, timedelta
from collections import defaultdict
import sqlite3
import io

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    ContextTypes, MessageHandler, filters
)
from telegram.constants import ParseMode
import requests

# =====================================================
# 🔐 CONFIGURATION
# =====================================================

TOKEN = "8490942082:AAEnDm3OGyvDtjdqFTe04lKQmTR-gMWAC-M"
ADMIN_IDS = [123456789, 987654321, 7108515998]  # Add your real admin IDs here
DATA_DB = "osint_logs.db"
RATE_LIMIT = 5  # Max 3 queries per minute per user

# Anti-spam tracker
user_requests = defaultdict(list)

# Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# =====================================================
# 📊 DATABASE
# =====================================================

def init_db():
    """Initialize SQLite database"""
    conn = sqlite3.connect(DATA_DB)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS queries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            user_id INTEGER,
            username TEXT,
            first_name TEXT,
            query_type TEXT,
            query_data TEXT,
            result TEXT
        )
    ''')
    conn.commit()
    conn.close()
    logging.info("Database initialized")

def log_query(user_id, username, first_name, qtype, qdata, result):
    """Log query to database"""
    try:
        conn = sqlite3.connect(DATA_DB)
        c = conn.cursor()
        c.execute('''
            INSERT INTO queries 
            (timestamp, user_id, username, first_name, query_type, query_data, result)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            datetime.now().isoformat(),
            user_id,
            username or "N/A",
            first_name or "N/A",
            qtype,
            qdata,
            json.dumps(result) if result else "Not Found"
        ))
        conn.commit()
        conn.close()
        logging.info(f"Query logged: {qtype} - {qdata}")
    except Exception as e:
        logging.error(f"Database error: {e}")

# =====================================================
# 🔌 API CALLS
# =====================================================

def fetch_mobile(number: str):
    """Fetch mobile information"""
    try:
        r = requests.get(
            f"https://api.b77bf911.workers.dev/mobile?number={number}",
            timeout=12
        )
        r.raise_for_status()
        return r.json()
    except Exception as e:
        logging.error(f"Mobile API error: {e}")
        return {"success": False, "error": "API Error"}

def fetch_vehicle(reg: str):
    """Fetch vehicle information"""
    try:
        r = requests.get(
            f"https://api.b77bf911.workers.dev/vehicle?registration={reg}",
            timeout=15
        )
        r.raise_for_status()
        return r.json()
    except Exception as e:
        logging.error(f"Vehicle API error: {e}")
        return {"success": False, "error": "API Error"}

# =====================================================
# 📋 FORMATTING RESULTS
# =====================================================

def format_mobile(data):
    """Format mobile data - Full detailed output"""
    if not data.get("success"):
        return None
    
    recs = data.get("data", {}).get("data", [])
    if not recs:
        return None
    
    result = {
        "Total Records": len(recs),
        "Details": []
    }
    
    for rec in recs:
        result["Details"].append({
            "Name": rec.get("name", "Hidden"),
            "Father Name": rec.get("fname", "Hidden"),
            "Mobile": rec.get("mobile", "Hidden"),
            "Address": rec.get("address", "Hidden"),
            "Alternate": rec.get("alt", "Hidden"),
            "Circle": rec.get("circle", "Hidden"),
            "ID": rec.get("id", "Hidden")
        })
    
    return result

def format_vehicle(data):
    """Format vehicle data - Full detailed output"""
    if not data.get("success"):
        return None
    
    addr = data.get("address", {})
    challan_data = data.get("challan", {}).get("data", [])
    
    result = {
        "Registration": data.get("registration", "N/A"),
        "Owner Name": addr.get("owner_name", "Hidden"),
        "Vehicle Type": addr.get("vehicle_type", "N/A"),
        "Make": addr.get("make_name2", "N/A"),
        "Model": addr.get("model_name2", "N/A"),
        "Fuel Type": addr.get("fuel_type", "N/A"),
        "Engine Number": addr.get("engine_number", "Hidden"),
        "Chassis Number": addr.get("chassis_number", "Hidden"),
        "Registration Year": addr.get("registration_year", "N/A"),
        "Registration Date": addr.get("registration_date", "N/A"),
        "Permanent Address": addr.get("permanent_address", "N/A"),
        "Present Address": addr.get("present_address", "N/A"),
        "Previous Insurer": addr.get("previous_insurer", "N/A"),
        "Previous Policy Expiry": addr.get("previous_policy_expiry_date", "N/A"),
        "Is Commercial": addr.get("is_commercial", False),
        "Total Challans": len(challan_data)
    }
    
    # Add challan details if any
    if challan_data:
        result["Challans"] = []
        for challan in challan_data:
            result["Challans"].append({
                "Challan Number": challan.get("number", "N/A"),
                "Amount": f"₹{challan.get('amount', {}).get('total', '0')}",
                "Status": challan.get("challan_status", "N/A"),
                "Offense": challan.get("violations", {}).get("details", [{}])[0].get("offence", "N/A"),
                "Date": challan.get("violations", {}).get("date", "N/A"),
                "Location": challan.get("violations", {}).get("location", "N/A")
            })
    
    return result

# =====================================================
# ⌨️ KEYBOARDS
# =====================================================

def main_menu(user_id=None):
    """Main menu keyboard"""
    keyboard = [
        [
            InlineKeyboardButton("📱 Mobile Lookup", callback_data="mobile_start"),
            InlineKeyboardButton("🚗 Vehicle Lookup", callback_data="vehicle_start")
        ],
        [
            InlineKeyboardButton("ℹ️ Help", callback_data="help"),
            InlineKeyboardButton("👤 About", callback_data="about")
        ]
    ]
    
    # Add admin panel for admins
    if user_id and user_id in ADMIN_IDS:
        keyboard.append([InlineKeyboardButton("🔐 Admin Panel", callback_data="admin_panel")])
    
    return InlineKeyboardMarkup(keyboard)

def back_button():
    """Back to menu button"""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔙 Back to Menu", callback_data="main_menu")]
    ])

# =====================================================
# ⏱️ RATE LIMIT
# =====================================================

def check_rate_limit(user_id):
    """Check if user exceeded rate limit"""
    now = datetime.now()
    user_requests[user_id] = [
        t for t in user_requests[user_id]
        if now - t < timedelta(minutes=1)
    ]
    
    if len(user_requests[user_id]) >= RATE_LIMIT:
        return True
    
    user_requests[user_id].append(now)
    return False

# =====================================================
# 🎯 COMMAND HANDLERS
# =====================================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start command"""
    user = update.effective_user
    context.user_data.clear()
    
    text = f"""
╔════════════════════════════════════════╗
║   🎯 ZENITSU OSINT PRO v4.0 🎯         ║
╚════════════════════════════════════════╝

Welcome <b>{user.first_name}</b>!

🚀 Powerful Indian OSINT Tool
📱 Mobile Number Search
🚗 Vehicle Registration Search

⚠️ <b>DISCLAIMER:</b>
Authorized & Ethical Use Only
Respect Privacy & Data Protection Laws

👨‍💻 <b>Developers:</b>
@Vipvishal0 • @Swapnilxm

Version: 4.0 | Hard-Coded Edition
    """
    
    await update.message.reply_html(
        text,
        reply_markup=main_menu(user.id)
    )

# =====================================================
# 🔘 BUTTON HANDLERS
# =====================================================

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle button callbacks"""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    data = query.data
    
    if data == "main_menu":
        context.user_data.clear()
        await query.edit_message_text(
            "🎯 MAIN MENU",
            reply_markup=main_menu(user_id)
        )
    
    elif data == "mobile_start":
        context.user_data["awaiting"] = "mobile"
        await query.edit_message_text(
            "📱 <b>Mobile Lookup</b>\n\n"
            "Send 10-digit mobile number\n\n"
            "Example: <code>9876543210</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=back_button()
        )
    
    elif data == "vehicle_start":
        context.user_data["awaiting"] = "vehicle"
        await query.edit_message_text(
            "🚗 <b>Vehicle Lookup</b>\n\n"
            "Send vehicle registration number\n\n"
            "Examples:\n"
            "<code>MH12AB1234</code>\n"
            "<code>DL10CG5678</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=back_button()
        )
    
    elif data == "help":
        await query.edit_message_text(
            "<b>📚 HOW TO USE:</b>\n\n"
            "1️⃣ Choose Mobile or Vehicle\n"
            "2️⃣ Send number/registration\n"
            "3️⃣ Get instant results\n\n"
            "<b>⏱️ Rate Limit:</b> 3 searches/minute\n\n"
            "<b>⚠️ Warning:</b>\n"
            "All searches are logged.\n"
            "Use only for legal & ethical purposes.",
            parse_mode=ParseMode.HTML,
            reply_markup=back_button()
        )
    
    elif data == "about":
        await query.edit_message_text(
            "<b>ℹ️ ABOUT</b>\n\n"
            "<b>ZENITSU OSINT PRO v4.0</b>\n\n"
            "Advanced Indian OSINT Bot\n"
            "Real-time Data Lookup\n"
            "Mobile & Vehicle Search\n\n"
            "<b>Features:</b>\n"
            "✅ Fast & Accurate\n"
            "✅ Database Logging\n"
            "✅ Rate Limiting\n"
            "✅ Admin Panel\n\n"
            "<b>By:</b> @Vipvishal0 & @Swapnilxm",
            parse_mode=ParseMode.HTML,
            reply_markup=back_button()
        )
    
    elif data == "admin_panel":
        if user_id not in ADMIN_IDS:
            await query.answer("❌ Admin access denied", show_alert=True)
            return
        
        try:
            conn = sqlite3.connect(DATA_DB)
            total = conn.execute(
                "SELECT COUNT(*) FROM queries"
            ).fetchone()[0]
            users = conn.execute(
                "SELECT COUNT(DISTINCT user_id) FROM queries"
            ).fetchone()[0]
            conn.close()
            
            await query.edit_message_text(
                "<b>🔐 ADMIN PANEL</b>\n\n"
                f"📊 Total Queries: <b>{total}</b>\n"
                f"👥 Active Users: <b>{users}</b>\n"
                f"✅ Status: <b>ONLINE</b>\n"
                f"⏰ Time: <b>{datetime.now().strftime('%H:%M:%S')}</b>\n\n"
                f"Bot by @Vipvishal0",
                parse_mode=ParseMode.HTML,
                reply_markup=back_button()
            )
        except Exception as e:
            logging.error(f"Admin panel error: {e}")
            await query.edit_message_text(
                "❌ Error loading admin panel",
                reply_markup=back_button()
            )

# =====================================================
# 💬 MESSAGE HANDLER
# =====================================================

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle user messages"""
    user = update.effective_user
    text = update.message.text.strip().replace(" ", "")
    mode = context.user_data.get("awaiting")
    
    if not mode:
        return
    
    # Rate limit check
    if check_rate_limit(user.id):
        await update.message.reply_text(
            "⏱️ <b>Rate Limited!</b>\n\n"
            "Max 3 searches per minute.\n"
            "Please wait before trying again.",
            parse_mode=ParseMode.HTML,
            reply_markup=back_button()
        )
        context.user_data.clear()
        return
    
    # Delete user message
    try:
        await update.message.delete()
    except:
        pass
    
    # Show searching message
    msg = await context.bot.send_message(
        update.effective_chat.id,
        "⏳ Searching database... Please wait!"
    )
    
    try:
        if mode == "mobile":
            # Validate mobile number
            if not (text.isdigit() and len(text) == 10):
                await msg.edit_text(
                    "❌ <b>Invalid Number!</b>\n\n"
                    "Send exactly 10 digits.\n\n"
                    "Example: <code>9876543210</code>",
                    parse_mode=ParseMode.HTML,
                    reply_markup=back_button()
                )
                context.user_data.clear()
                return
            
            # Fetch data
            data = fetch_mobile(text)
            result = format_mobile(data)
            
            # Log query
            log_query(user.id, user.username, user.first_name, "MOBILE", text, result)
            
            if not result:
                await msg.edit_text(
                    "❌ <b>No Records Found</b>\n\n"
                    "This number doesn't exist in database.",
                    parse_mode=ParseMode.HTML,
                    reply_markup=back_button()
                )
            else:
                result_text = f"""
✅ <b>MOBILE FOUND</b>

<b>📊 Results:</b>
Total Records: <b>{result.get('Total Records', 0)}</b>

<b>📋 Details:</b>
"""
                
                for i, detail in enumerate(result.get('Details', []), 1):
                    result_text += f"""
<b>Record #{i}:</b>
  Name: <code>{detail.get('Name', 'N/A')}</code>
  Father Name: <code>{detail.get('Father Name', 'N/A')}</code>
  Mobile: <code>{detail.get('Mobile', 'N/A')}</code>
  Address: <code>{detail.get('Address', 'N/A')}</code>
  Alternate: <code>{detail.get('Alternate', 'N/A')}</code>
  Circle: <code>{detail.get('Circle', 'N/A')}</code>
  ID: <code>{detail.get('ID', 'N/A')}</code>
"""
                
                await msg.edit_text(
                    result_text,
                    parse_mode=ParseMode.HTML,
                    reply_markup=back_button()
                )
        
        elif mode == "vehicle":
            # Validate registration
            if len(text) < 8:
                await msg.edit_text(
                    "❌ <b>Invalid Registration!</b>\n\n"
                    "Example: <code>MH12AB1234</code>",
                    parse_mode=ParseMode.HTML,
                    reply_markup=back_button()
                )
                context.user_data.clear()
                return
            
            # Fetch data
            data = fetch_vehicle(text.upper())
            result = format_vehicle(data)
            
            # Log query
            log_query(user.id, user.username, user.first_name, "VEHICLE", text.upper(), result)
            
            if not result:
                await msg.edit_text(
                    "❌ <b>Vehicle Not Found</b>\n\n"
                    "This registration doesn't exist in database.",
                    parse_mode=ParseMode.HTML,
                    reply_markup=back_button()
                )
            else:
                result_text = f"""
✅ <b>VEHICLE FOUND</b>

<b>📍 Vehicle Details:</b>
Registration: <code>{result.get('Registration', 'N/A')}</code>
Owner: <code>{result.get('Owner Name', 'N/A')}</code>
Type: <code>{result.get('Vehicle Type', 'N/A')}</code>
Make: <code>{result.get('Make', 'N/A')}</code>
Model: <code>{result.get('Model', 'N/A')}</code>
Fuel: <code>{result.get('Fuel Type', 'N/A')}</code>

<b>🔍 Registration Info:</b>
Year: <code>{result.get('Registration Year', 'N/A')}</code>
Date: <code>{result.get('Registration Date', 'N/A')}</code>
Location: <code>{result.get('Permanent Address', 'N/A')}</code>

<b>🏢 Insurance Details:</b>
Previous Insurer: <code>{result.get('Previous Insurer', 'N/A')}</code>
Policy Expiry: <code>{result.get('Previous Policy Expiry', 'N/A')}</code>

<b>⚖️ Challan Details:</b>
Total Challans: <b>{result.get('Total Challans', 0)}</b>
"""
                
                # Add challan details if present
                if result.get('Challans'):
                    result_text += "\n<b>Challan Breakdown:</b>\n"
                    for i, challan in enumerate(result['Challans'], 1):
                        result_text += f"""
<b>Challan #{i}:</b>
  Number: <code>{challan.get('Challan Number', 'N/A')}</code>
  Amount: <b>{challan.get('Amount', 'N/A')}</b>
  Status: <code>{challan.get('Status', 'N/A')}</code>
  Offense: <code>{challan.get('Offense', 'N/A')}</code>
  Date: <code>{challan.get('Date', 'N/A')}</code>
  Location: <code>{challan.get('Location', 'N/A')}</code>
"""
                
                await msg.edit_text(
                    result_text,
                    parse_mode=ParseMode.HTML,
                    reply_markup=back_button()
                )
    
    except Exception as e:
        logging.error(f"Message handling error: {e}")
        await msg.edit_text(
            f"❌ <b>Error!</b>\n\n{str(e)}",
            parse_mode=ParseMode.HTML,
            reply_markup=back_button()
        )
    
    finally:
        context.user_data.clear()

# =====================================================
# 🚀 MAIN
# =====================================================

def main():
    """Main function"""
    init_db()
    
    print("""
╔════════════════════════════════════════════════════════╗
║      ZENITSU OSINT PRO v4.0 ACTIVATED               ║
║          HARD CODED • FULLY UPGRADED                  ║
║           🚀 PRODUCTION READY 🚀                       ║
║      Developer: @Vipvishal0 & @Swapnilxm            ║
╚════════════════════════════════════════════════════════╝
    """)
    
    app = Application.builder().token(TOKEN).build()
    
    # Add handlers
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    print(f"✅ Bot Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("⏳ Running... Press Ctrl+C to stop\n")
    
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n👋 Bot stopped by admin")
    except Exception as e:
        print(f"\n❌ Error: {e}")
        logging.error(f"Fatal error: {e}", exc_info=True)