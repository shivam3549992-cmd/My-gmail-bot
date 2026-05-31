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
                      (user_id INTEGER PRIMARY KEY, username TEXT, balance REAL DEFAULT 0.0, 
                       total_tasks INTEGER DEFAULT 0, referred_by INTEGER DEFAULT NULL)''')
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
    chat_id = message.chat.id
    username = message.from_user.username if message.from_user.username else "User"
    
    # Referral system check
    text_split = message.text.split()
    referred_by = None
    if len(text_split) > 1:
        try:
            ref_id = int(text_split[1])
            if ref_id != chat_id:
                referred_by = ref_id
        except ValueError:
            pass

    conn = sqlite3.connect("gmail_work_bot.db")
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM users WHERE user_id=?", (chat_id,))
    user_exists = cursor.fetchone()
    
    if not user_exists:
        cursor.execute("INSERT INTO users (user_id, username, referred_by) VALUES (?, ?, ?)", (chat_id, username, referred_by))
        conn.commit()
        if referred_by:
            try:
                cursor.execute("UPDATE users SET balance = balance + 5.0 WHERE user_id=?", (referred_by,))
                conn.commit()
                bot.send_message(referred_by, f"👥 **New Referral!** Aapke link se ek naye user ne join kiya hai. Aapko ₹5.00 mil gaye hain!")
            except:
                pass
    conn.close()
    
    bot.send_message(chat_id, f"👋 Welcome {message.from_user.first_name}!\n\nReview aur Gmail task karke paise kamane ke liye niche diye gaye buttons ka use karein.", reply_markup=main_menu_keyboard())

@bot.message_handler(commands=['admin'])
def admin_panel(message):
    if message.chat.id == ADMIN_ID:
        bot.send_message(message.chat.id, "🛠️ Welcome to Owner Admin Panel:", reply_markup=admin_keyboard())

@bot.callback_query_handler(func=lambda call: call.data in ["get_1_gmail", "get_10_gmail"])
def handle_gmail_requests(call):
    user_id = call.message.chat.id
    conn = sqlite3.connect("gmail_work_bot.db")
    cursor = conn.cursor()
    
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
            
            msg_text = f"📧 **Gmail Task Details:**\n\n**Email:** `{email}`\n**Password:** `{password}`\n\n⚠️ **Rule:** Under 10 Mins poora karein aur proof submit karein!"
            done_markup = types.InlineKeyboardMarkup()
            done_markup.add(types.InlineKeyboardButton("✅ Done", callback_data=f"done_task_{task_id}"))
            bot.edit_message_text(msg_text, chat_id=user_id, message_id=call.message.message_id, parse_mode="Markdown", reply_markup=done_markup)
    
    elif call.data == "get_10_gmail":
        bot.answer_callback_query(call.id, "💼 Bulk option abhi upgrade par hai!", show_alert=True)
        
    conn.close()

@bot.callback_query_handler(func=lambda call: call.data.startswith("done_task_"))
def handle_done_task(call):
    user_id = call.message.chat.id
    bot.send_message(user_id, "📸 Sahi hai! Ab aapne jo Gmail task poora kiya hai, uska ek **Screenshot (Photo)** yahan send karein taaki admin check kar sake.")

@bot.message_handler(func=lambda message: True)
def router_messages(message):
    chat_id = message.chat.id
    text = message.text
    
    if text == "📧 Get Gmail Task":
        bot.send_message(chat_id, "Select Option:", reply_markup=gmail_options_keyboard())
        
    elif text == "📍 Get Review Task":
        bot.send_message(chat_id, "📍 **Google Maps Review Task:**\n\n1. Google maps par jao aur search karo: `Best Services`\n2. Ek 5-star positive review likho.\n3. Uska screenshot le kar admin panel me verification ke liye bhejo.\n\n💰 **Reward:** ₹3.00 Per Review!")
        
    elif text == "💰 Wallet":
        conn = sqlite3.connect("gmail_work_bot.db")
        cursor = conn.cursor()
        cursor.execute("SELECT balance, total_tasks FROM users WHERE user_id=?", (chat_id,))
        res = cursor.fetchone()
        conn.close()
        b, t = (res[0], res[1]) if res else (0.0, 0)
        bot.send_message(chat_id, f"💰 **Aapka Wallet:**\n\n💵 Current Balance: ₹{b}\n✅ Total Tasks Done: {t}")
        
    elif text == "👥 Invite & Earn":
        bot_info = bot.get_me()
        ref_link = f"https://t.me/{bot_info.username}?start={chat_id}"
        bot.send_message(chat_id, f"👥 **Invite Friends & Earn Money!**\n\nJab aapka dost aapke link se join karega, toh aapko instant bonus milega!\n\n🔗 **Aapka Referral Link:**\n{ref_link}")
        
    elif text == "💸 Withdraw":
        conn = sqlite3.connect("gmail_work_bot.db")
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (chat_id,))
        res = cursor.fetchone()
        conn.close()
        b = res[0] if res else 0.0
        
        if b >= 50.0:
            bot.send_message(chat_id, f"💸 **Withdraw Request:**\n\nAapka balance ₹{b} hai. Withdraw karne ke liye apni UPI ID send karein (Minimum ₹50).")
        else:
            bot.send_message(chat_id, f"❌ **Withdraw Failed!**\n\nMinimum withdraw amount ₹50.00 hai. Aapka current balance ₹{b} hai. Aur tasks poore karein!")
            
    elif text == "📚 Help & Tutorial":
        bot.send_message(chat_id, "📚 **Help & Tutorial Guide:**\n\n1. **Gmail Tasks:** Diye gaye Gmail login details ko verify karein.\n2. **Review Tasks:** Google maps par jaakar ratings aur feedback dein.\n3. **Payments:** Saare withdrawal requests 24 ghante ke andar direct UPI me credit hote hain.")
        
    elif text == "🏆 Leaderboard":
        conn = sqlite3.connect("gmail_work_bot.db")
        cursor = conn.cursor()
        cursor.execute("SELECT username, total_tasks FROM users ORDER BY total_tasks DESC LIMIT 5")
        top_users = cursor.fetchall()
        conn.close()
        
        lb_text = "🏆 **Top 5 Workers Leaderboard:**\n\n"
        rank = 1
        for u in top_users:
            lb_text += f"{rank}. @{u[0]} — {u[1]} Tasks Completed\n"
            rank += 1
        bot.send_message(chat_id, lb_text)

    # Admin functions
    elif text == "➕ Add Gmail Details" and chat_id == ADMIN_ID:
        msg = bot.send_message(ADMIN_ID, "Format me Gmails bhejein:\n`email:password` (Ek line me ek entry)")
        bot.register_next_step_handler(msg, process_admin_adding_gmails)
        
    elif text == "📊 View All Users" and chat_id == ADMIN_ID:
        conn = sqlite3.connect("gmail_work_bot.db")
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(user_id) FROM users")
        total = cursor.fetchone()[0]
        conn.close()
        bot.send_message(ADMIN_ID, f"📊 **Total Registered Users in Bot:** {total}")
        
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
