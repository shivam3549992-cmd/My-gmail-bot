import telebot
from telebot import types
import sqlite3
import time
import threading

BOT_TOKEN = "8824956529:AAE9OLZyzSARorhXcqz6SYTXL63So4qx1JM"
ADMIN_ID = 8031127296

bot = telebot.TeleBot(BOT_TOKEN)

# ==================== DATABASE SETUP ====================
def init_db():
    conn = sqlite3.connect("gmail_work_bot.db")
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS users 
                      (user_id INTEGER PRIMARY KEY, username TEXT, balance REAL DEFAULT 0.0, total_tasks INTEGER DEFAULT 0)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS gmail_tasks 
                      (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT, password TEXT, status TEXT DEFAULT 'AVAILABLE', 
                       assigned_to INTEGER DEFAULT NULL, assign_time INTEGER DEFAULT NULL)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS pending_approvals 
                      (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, task_ids TEXT, photo_id TEXT)''')
    conn.commit()
    conn.close()

init_db()

# ==================== KEYBOARDS ====================
def main_menu_keyboard():
    markup = types.ReplyKeyboardMarkup(row_width=2, resize_keyboard=True)
    markup.add(types.KeyboardButton("📍 Get Review Task"), types.KeyboardButton("📧 Get Gmail Task"))
    markup.add(types.KeyboardButton("💰 Wallet"), types.KeyboardButton("👥 Invite & Earn"))
    markup.add(types.KeyboardButton("💸 Withdraw"), types.KeyboardButton("📚 Help & Tutorial"))
    markup.add(types.KeyboardButton("🏆 Leaderboard"))
    return markup

def admin_keyboard():
    markup = types.ReplyKeyboardMarkup(row_width=2, resize_keyboard=True)
    markup.add(types.KeyboardButton("📊 View All Users"), types.KeyboardButton("➕ Add Gmail Details"))
    markup.add(types.KeyboardButton("📢 Broadcast Message"), types.KeyboardButton("🔙 Back to User Menu"))
    return markup

def gmail_options_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("1️⃣ 1 Gmail Task", callback_data="get_1_gmail"),
        types.InlineKeyboardButton("🔟 0/10 Gmail Tasks (Bulk)", callback_data="get_10_gmail")
    )
    return markup

# ==================== TIMER BACKGROUND THREAD (10 MINS CHECK) ====================
def auto_cancel_cron():
    while True:
        try:
            conn = sqlite3.connect("gmail_work_bot.db")
            cursor = conn.cursor()
            current_time = int(time.time())
            ten_minutes_ago = current_time - 600
            
            cursor.execute("SELECT id, email, assigned_to FROM gmail_tasks WHERE status='PENDING' AND assign_time < ?", (ten_minutes_ago,))
            expired_tasks = cursor.fetchall()
            
            for task in expired_tasks:
                task_id, email, user_id = task
                cursor.execute("UPDATE gmail_tasks SET status='AVAILABLE', assigned_to=NULL, assign_time=NULL WHERE id=?", (task_id,))
                try:
                    bot.send_message(user_id, f"⚠️ **Time Out!** Aapka Gmail task ({email}) 10 minutes me poora nahi hua, isliye automatic CANCEL ho gaya.")
                except:
                    pass
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"Cron Error: {e}")
        time.sleep(30)

threading.Thread(target=auto_cancel_cron, daemon=True).start()

# ==================== HANDLERS ====================
@bot.message_handler(commands=['start'])
def send_welcome(message):
    conn = sqlite3.connect("gmail_work_bot.db")
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)", (message.chat.id, message.from_user.username))
    conn.commit()
    conn.close()
    bot.send_message(message.chat.id, f"👋 Welcome to Review Work Bot! Kaam shuru karne ke liye niche ka menu use karein.", reply_markup=main_menu_keyboard())

@bot.message_handler(commands=['admin'])
def admin_panel(message):
    if message.chat.id == ADMIN_ID:
        bot.send_message(message.chat.id, "🛠️ Welcome to Owner Admin Panel:", reply_markup=admin_keyboard())

@bot.callback_query_handler(func=lambda call: call.data in ["get_1_gmail", "get_10_gmail"])
def handle_gmail_requests(call):
    user_id = call.message.chat.id
    conn = sqlite3.connect("gmail_work_bot.db")
    cursor = conn.cursor()
    
    cursor.execute("SELECT total_tasks FROM users WHERE user_id=?", (user_id,))
    user_data = cursor.fetchone()
    completed_count = user_data[0] if user_data else 0

    if call.data == "get_1_gmail":
        cursor.execute("SELECT id FROM gmail_tasks WHERE assigned_to=? AND status='PENDING'", (user_id,))
        if cursor.fetchone():
            bot.answer_callback_query(call.id, "❌ Aapka ek task pehle se active hai!", show_alert=True)
            conn.close()
            return

        cursor.execute("SELECT id, email, password FROM gmail_tasks WHERE status='AVAILABLE' LIMIT 1")
        gmail = cursor.fetchone()
        
        if not gmail:
            bot.edit_message_text("❌ No Gmail Available right now! Please try again later.", chat_id=user_id, message_id=call.message.message_id)
        else:
            task_id, email, password = gmail
            current_time = int(time.time())
            cursor.execute("UPDATE gmail_tasks SET status='PENDING', assigned_to=?, assign_time=? WHERE id=?", (user_id, current_time, task_id))
            conn.commit()
            
            msg_text = f"📧 **Gmail Task Details:**\n\n**Email:** `{email}`\n**Password:** `{password}`\n\n⚠️ **Rule:** Under 10 Mins poora karein aur screenshot submit karke Done click karein!"
            done_markup = types.InlineKeyboardMarkup()
            done_markup.add(types.InlineKeyboardButton("✅ Done", callback_data=f"done_task_{task_id}"))
            bot.edit_message_text(msg_text, chat_id=user_id, message_id=call.message.message_id, parse_mode="Markdown", reply_markup=done_markup)
    conn.close()

@bot.message_handler(func=lambda message: True)
def router_messages(message):
    chat_id = message.chat.id
    text = message.text
    if text == "📧 Get Gmail Task":
        bot.send_message(chat_id, "Select Option:", reply_markup=gmail_options_keyboard())
    elif text == "💰 Wallet":
        conn = sqlite3.connect("gmail_work_bot.db")
        cursor = conn.cursor()
        cursor.execute("SELECT balance, total_tasks FROM users WHERE user_id=?", (chat_id,))
        res = cursor.fetchone()
        conn.close()
        b, t = (res[0], res[1]) if res else (0.0, 0)
        bot.send_message(chat_id, f"💰 **Wallet:**\n\n💵 Balance: ₹{b}\n✅ Tasks Completed: {t}")
    elif text == "➕ Add Gmail Details" and chat_id == ADMIN_ID:
        msg = bot.send_message(ADMIN_ID, "Format me Gmails bhejein:\n`email:password` (Ek line me ek entry, jaise text@gmail.com:pass123)")
        bot.register_next_step_handler(msg, process_admin_adding_gmails)
    elif text == "🔙 Back to User Menu":
        bot.send_message(chat_id, "Switched to User Interface", reply_markup=main_menu_keyboard())

def process_admin_adding_gmails(message):
    if message.chat.id == ADMIN_ID and message.text:
        lines = message.text.split("\n")
        conn = sqlite3.connect("gmail_work_bot.db")
        cursor = conn.cursor()
        count = 0
        for line in lines:
            if ":" in line:
                em, pas = line.split(":", 1)
                cursor.execute("INSERT INTO gmail_tasks (email, password) VALUES (?, ?)", (em.strip(), pas.strip()))
                count += 1
        conn.commit()
        conn.close()
        bot.send_message(ADMIN_ID, f"✅ Successfully {count} entries stock add ho gaya!", reply_markup=admin_keyboard())

print("🔥 Bot is Online...")
bot.infinity_polling()
                
