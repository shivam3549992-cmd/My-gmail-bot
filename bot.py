import telebot
from telebot import types
import sqlite3
import time
from datetime import datetime, timedelta

BOT_TOKEN =   8824956529:AAE9OLZyzSARorhXcqz6SYTXL63So4qx1JM # <-- Apna Bot Token daalein
ADMIN_ID = 8031127296 # 

bot = telebot.TeleBot(BOT_TOKEN)

# ==================== DATABASE SETUP ====================
def init_db():
    conn = sqlite3.connect("gmail_work_bot.db")
    cursor = conn.cursor()
    
    # Users table (ab total_completed_tasks bhi track karega)
    cursor.execute('''CREATE TABLE IF NOT EXISTS users 
                      (user_id INTEGER PRIMARY KEY, username TEXT, balance REAL DEFAULT 0.0, total_tasks INTEGER DEFAULT 0)''')
    
    # Gmail tasks table (Status: AVAILABLE, PENDING, COMPLETED, CANCELLED)
    cursor.execute('''CREATE TABLE IF NOT EXISTS gmail_tasks 
                      (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT, password TEXT, status TEXT DEFAULT 'AVAILABLE', 
                       assigned_to INTEGER DEFAULT NULL, assign_time INTEGER DEFAULT NULL)''')
    
    # Pending Approvals for Admin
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

# ==================== CRON / CLEANUP FUNCTION (10 Min Check) ====================
def check_and_cleanup_expired_tasks():
    """Yeh function expired tasks ko auto-cancel karta hai aur admin ko report deta hai"""
    conn = sqlite3.connect("gmail_work_bot.db")
    cursor = conn.cursor()
    current_time = int(time.time())
    ten_minutes_ago = current_time - 600 # 600 seconds = 10 mins
    
    # Check out kaunse tasks expire ho chuke hain
    cursor.execute("SELECT id, email, assigned_to FROM gmail_tasks WHERE status='PENDING' AND assign_time < ?", (ten_minutes_ago,))
    expired_tasks = cursor.fetchall()
    
    for task in expired_tasks:
        task_id, email, user_id = task
        # Status wapas AVAILABLE kar do taaki koi aur le sake, ya CANCELLED mark karo
        cursor.execute("UPDATE gmail_tasks SET status='AVAILABLE', assigned_to=NULL, assign_time=NULL WHERE id=?", (task_id,))
        
        # User ko notify karo
        try:
            bot.send_message(user_id, f"⚠️ **Time Out!** Aapka Gmail task ({email}) 10 minutes me complete nahi hua, isliye automatic CANCEL ho gaya hai.")
        except:
            pass
            
        # Admin ko alert bhejo
        bot.send_message(ADMIN_ID, f"🚨 **Task Cancelled:** User `{user_id}` failed to complete Gmail `{email}` within 10 minutes. It is now back in stock.")
        
    conn.commit()
    conn.close()

# ==================== HANDLERS ====================

@bot.message_handler(commands=['start'])
def send_welcome(message):
    check_and_cleanup_expired_tasks()
    # Register user
    conn = sqlite3.connect("gmail_work_bot.db")
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)", (message.chat.id, message.from_user.username))
    conn.commit()
    conn.close()
    
    bot.send_message(message.chat.id, f"👋 Welcome {message.from_user.first_name}! Menu ka use karke work start karein.", reply_markup=main_menu_keyboard())

@bot.message_handler(commands=['admin'])
def admin_panel(message):
    if message.chat.id == ADMIN_ID:
        bot.send_message(message.chat.id, "🛠️ Welcome to Owner Admin Panel:", reply_markup=admin_keyboard())

# Handling Callback Queries (Inline Buttons)
@bot.callback_query_handler(func=lambda call: call.data in ["get_1_gmail", "get_10_gmail"])
def handle_gmail_requests(call):
    check_and_cleanup_expired_tasks()
    user_id = call.message.chat.id
    
    conn = sqlite3.connect("gmail_work_bot.db")
    cursor = conn.cursor()
    
    # Check user eligibility
    cursor.execute("SELECT total_tasks FROM users WHERE user_id=?", (user_id,))
    user_data = cursor.fetchone()
    completed_count = user_data[0] if user_data else 0

    if call.data == "get_1_gmail":
        # Check if user already has a pending task
        cursor.execute("SELECT id FROM gmail_tasks WHERE assigned_to=? AND status='PENDING'", (user_id,))
        already_has = cursor.fetchone()
        if already_has:
            bot.answer_callback_query(call.id, "❌ Aapke paas pehle se ek active task hai!")
            bot.send_message(user_id, "Pehle purana task complete karke Done pe click karein ya cancel hone ka wait karein.")
            conn.close()
            return

        # Fetch 1 available gmail
        cursor.execute("SELECT id, email, password FROM gmail_tasks WHERE status='AVAILABLE' LIMIT 1")
        gmail = cursor.fetchone()
        
        if not gmail:
            bot.edit_message_text("❌ No Gmail Available right now! Please try again later.", chat_id=user_id, message_id=call.message.message_id)
        else:
            task_id, email, password = gmail
            current_time = int(time.time())
            
            # Lock this email for this user
            cursor.execute("UPDATE gmail_tasks SET status='PENDING', assigned_to=?, assign_time=? WHERE id=?", (user_id, current_time, task_id))
            conn.commit()
            
            msg_text = (
                f"📧 **Your Gmail Task Details:**\n\n"
                f"**Gmail:** `{email}`\n"
                f"**Password:** `{password}`\n\n"
                f"⚠️ **Rule:** Create Gmail Under 10 Minutes! Agar 10 min me nahi kiya toh automatically cancel ho jayega.\n\n"
                f"📸 **Take SS And Submit On Bot**"
            )
            
            # Inline button for submission
            done_markup = types.InlineKeyboardMarkup()
            done_markup.add(types.InlineKeyboardButton("✅ Done", callback_data=f"done_task_{task_id}"))
            bot.edit_message_text(msg_text, chat_id=user_id, message_id=call.message.message_id, parse_mode="Markdown", reply_markup=done_markup)

    elif call.data == "get_10_gmail":
        # Rule check: Pehla option use kiya hona chahiye kam se kam ek baar
        if completed_count < 1:
            bot.answer_callback_query(call.id, "🔒 Locked!", show_alert=True)
            bot.send_message(user_id, "❌ **Rule:** Pehle '1 Gmail Task' complete karein, uske baad hi aap ye bulk option use kar sakte hain!")
            conn.close()
            return
            
        # Check if already pending
        cursor.execute("SELECT id FROM gmail_tasks WHERE assigned_to=? AND status='PENDING'", (user_id,))
        if cursor.fetchone():
            bot.send_message(user_id, "❌ Aapka ek task pehle se pending chal raha hai.")
            conn.close()
            return

        # Fetch 10 available gmails
        cursor.execute("SELECT id, email, password FROM gmail_tasks WHERE status='AVAILABLE' LIMIT 10")
        gmails = cursor.fetchall()
        
        if len(gmails) < 10:
            bot.edit_message_text(f"❌ Stock me kam se kam 10 Gmails honi chahiye. Abhi sirf {len(gmails)} available hain.", chat_id=user_id, message_id=call.message.message_id)
        else:
            current_time = int(time.time())
            task_ids = []
            bulk_text = "🔟 **Bulk Gmail Tasks (0/10 Loaded):**\n\n"
            
            for index, row in enumerate(gmails, start=1):
                t_id, email, password = row
                task_ids.append(str(t_id))
                cursor.execute("UPDATE gmail_tasks SET status='PENDING', assigned_to=?, assign_time=? WHERE id=?", (user_id, current_time, t_id))
                bulk_text += f"{index}. `{email}` | `{password}`\n"
                
            conn.commit()
            bulk_text += f"\n⚠️ **Rule:** Complete all under 10 Minutes! Poora karke **Done** click karein aur screenshot upload karein."
            
            ids_string = ",".join(task_ids)
            done_markup = types.InlineKeyboardMarkup()
            done_markup.add(types.InlineKeyboardButton("✅ Done", callback_data=f"done_bulk_{ids_string}"))
            bot.edit_message_text(bulk_text, chat_id=user_id, message_id=call.message.message_id, parse_mode="Markdown", reply_markup=done_markup)
            
    conn.close()

# Handling the "Done" click
@bot.callback_query_handler(func=lambda call: call.data.startswith("done_"))
def user_clicked_done(call):
    check_and_cleanup_expired_tasks()
    user_id = call.message.chat.id
    task_data = call.data.replace("done_", "") # active task metadata
    
    # Pehle verify karein ki kya timeout toh nahi ho gaya click karne se pehle
    conn = sqlite3.connect("gmail_work_bot.db")
    cursor = conn.cursor()
    
    if "task_" in task_data:
        t_id = task_data.replace("task_", "")
        cursor.execute("SELECT status FROM gmail_tasks WHERE id=?", (t_id,))
    else:
        t_id = task_data.replace("bulk_", "").split(",")[0]
        cursor.execute("SELECT status FROM gmail_tasks WHERE id=?", (t_id,))
        
    status = cursor.fetchone()
    conn.close()
    
    if not status or status[0] == 'AVAILABLE':
        bot.answer_callback_query(call.id, "❌ Time out! Yeh task cancel ho chuka hai.", show_alert=True)
        bot.edit_message_text("❌ Yeh task 10 min se zyada hone ki wajah se cancel ho chuka hai.", chat_id=user_id, message_id=call.message.message_id)
        return

    msg = bot.send_message(user_id, "📸 Please **Upload Screenshot** proof for this work:")
    bot.register_next_step_handler(msg, process_screenshot_submission, task_data)

# Processing the Screenshot uploaded by user
def process_screenshot_submission(message, task_data):
    user_id = message.chat.id
    
    if not message.photo:
        msg = bot.send_message(user_id, "❌ Galat file! Kripya sirf **Screenshot (Image)** send karein. Fir se koshish karein:")
        bot.register_next_step_handler(msg, process_screenshot_submission, task_data)
        return
        
    photo_id = message.photo[-1].file_id # Highest quality image
    
    # Save into pending approvals
    conn = sqlite3.connect("gmail_work_bot.db")
    cursor = conn.cursor()
    cursor.execute("INSERT INTO pending_approvals (user_id, task_ids, photo_id) VALUES (?, ?, ?)", (user_id, task_data, photo_id))
    app_id = cursor.lastrowid
    conn.commit()
    conn.close()
    
    bot.send_message(user_id, "⏳ Proof uploaded successfully! Admin ke verify karte hi balance add ho jayega.")
    
    # Send verification panel to Admin
    admin_markup = types.InlineKeyboardMarkup()
    admin_markup.add(
        types.InlineKeyboardButton("✅ Approve", callback_data=f"admin_app_{app_id}"),
        types.InlineKeyboardButton("❌ Reject", callback_data=f"admin_rej_{app_id}")
    )
    bot.send_photo(ADMIN_ID, photo_id, caption=f"📩 **New Proof Submitted!**\nFrom User ID: `{user_id}`\nType: `{task_data}`", parse_mode="Markdown", reply_markup=admin_markup)

# Admin Approval / Rejection Logic
@bot.callback_query_handler(func=lambda call: call.data.startswith("admin_"))
def handle_admin_approval(call):
    action_data = call.data.replace("admin_", "")
    conn = sqlite3.connect("gmail_work_bot.db")
    cursor = conn.cursor()
    
    if action_data.startswith("app_"):
        app_id = action_data.replace("app_", "")
        cursor.execute("SELECT user_id, task_ids FROM pending_approvals WHERE id=?", (app_id,))
        app_data = cursor.fetchone()
        
        if app_data:
            u_id, t_ids = app_data
            reward = 0.0
            task_count = 0
            
            if "task_" in t_ids: # Single task apporval
                actual_id = t_ids.replace("task_", "")
                cursor.execute("UPDATE gmail_tasks SET status='COMPLETED' WHERE id=?", (actual_id,))
                reward = 5.0  # Ek Gmail ka reward (Apne hisab se change kar lena)
                task_count = 1
            else: # Bulk task approval
                actual_ids = t_ids.replace("bulk_", "").split(",")
                for single_id in actual_ids:
                    cursor.execute("UPDATE gmail_tasks SET status='COMPLETED' WHERE id=?", (single_id,))
                reward = 50.0 # 10 Gmails ka bulk reward
                task_count = 10
                
            # Update User Wallet Balance & Stats
            cursor.execute("UPDATE users SET balance = balance + ?, total_tasks = total_tasks + ? WHERE user_id=?", (reward, task_count, u_id))
            cursor.execute("DELETE FROM pending_approvals WHERE id=?", (app_id,))
            conn.commit()
            
            bot.answer_callback_query(call.id, "Task Approved Successfully!")
            bot.edit_message_caption("✅ Approved and Paid!", chat_id=ADMIN_ID, message_id=call.message.message_id)
            bot.send_message(u_id, f"🎉 **Good News!** Admin ne aapka task approve kar diya hai. ₹{reward} aapke wallet me add ho gaye hain.")
            
    elif action_data.startswith("rej_"):
        app_id = action_data.replace("rej_", "")
        cursor.execute("SELECT user_id, task_ids FROM pending_approvals WHERE id=?", (app_id,))
        app_data = cursor.fetchone()
        
        if app_data:
            u_id, t_ids = app_data
            # Rejection par Gmails ko wapas stock me AVAILABLE karna hai
            if "task_" in t_ids:
                actual_id = t_ids.replace("task_", "")
                cursor.execute("UPDATE gmail_tasks SET status='AVAILABLE', assigned_to=NULL, assign_time=NULL WHERE id=?", (actual_id,))
            else:
                actual_ids = t_ids.replace("bulk_", "").split(",")
                for single_id in actual_ids:
                    cursor.execute("UPDATE gmail_tasks SET status='AVAILABLE', assigned_to=NULL, assign_time=NULL WHERE id=?", (single_id,))
                    
            cursor.execute("DELETE FROM pending_approvals WHERE id=?", (app_id,))
            conn.commit()
            
            bot.answer_callback_query(call.id, "Task Rejected!")
            bot.edit_message_caption("❌ Rejected! Gmails are recycled back to available stock.", chat_id=ADMIN_ID, message_id=call.message.message_id)
            bot.send_message(u_id, "❌ **Task Rejected:** Admin ne aapka submission reject kar diya hai. Kripya sahi screenshot bhejein.")
            
    conn.close()

# Text message main menus router
@bot.message_handler(func=lambda message: True)
def router_messages(message):
    check_and_cleanup_expired_tasks()
    chat_id = message.chat.id
    text = message.text
    
    if text == "📧 Get Gmail Task":
        bot.send_message(chat_id, "Niche diye gaye options me se ek select karein:", reply_markup=gmail_options_keyboard())
        
    elif text == "💰 Wallet":
        conn = sqlite3.connect("gmail_work_bot.db")
        cursor = conn.cursor()
        cursor.execute("SELECT balance, total_tasks FROM users WHERE user_id=?", (chat_id,))
        res = cursor.fetchone()
        conn.close()
        b, t = (res[0], res[1]) if res else (0.0, 0)
        bot.send_message(chat_id, f"💰 **Your Wallet:**\n\n💵 Balance: ₹{b}\n✅ Tasks Completed: {t}")
        
    elif text == "➕ Add Gmail Details" and chat_id == ADMIN_ID:
        msg = bot.send_message(ADMIN_ID, "Format me Gmails bhejein:\n`email:password`\n\n(Ek line me ek hi email-password jise: text@gmail.com:pass123)")
        bot.register_next_step_handler(msg, process_admin_adding_gmails)

    elif text == "📊 View All Users" and chat_id == ADMIN_ID:
        conn = sqlite3.connect("gmail_work_bot.db")
        cursor = conn.cursor()
        cursor.execute("SELECT user_id, username, balance FROM users")
        rows = cursor.fetchall()
        conn.close()
        report = "👥 **User Base & Wallets:**\n\n"
        for r in rows:
            report += f"🆔 `{r[0]}` | @{r[1]} | Balance: ₹{r[2]}\n"
        bot.send_message(ADMIN_ID, report, parse_mode="Markdown")
        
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
        bot.send_message(ADMIN_ID, f"✅ Successfully {count} entries database me stock add ho gayi hain!", reply_markup=admin_keyboard())

print("🔥 Professional Worker Bot is Running Online...")
bot.infinity_polling()
  
