import logging
import sqlite3
import time
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes
)

# ===============================
# CONFIG
# ===============================
TOKEN = "8419304950:AAHzelkrVKj1vWpSdmc2oUDQ2mOWqLqEJ9U"  # ضع التوكن هنا مباشرة
ADMIN_ID = 7603590609

# ===============================
# LOGGING
# ===============================
logging.basicConfig(
    filename="bot.log",
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

# ===============================
# DATABASE
# ===============================
conn = sqlite3.connect("bot.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    points INTEGER DEFAULT 0,
    referrals INTEGER DEFAULT 0,
    invited_by INTEGER,
    banned INTEGER DEFAULT 0
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    file_id TEXT
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS codes (
    code TEXT PRIMARY KEY,
    points INTEGER,
    uses INTEGER
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS used_codes (
    user_id INTEGER,
    code TEXT
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS channels (
    channel TEXT
)
""")

conn.commit()

# ===============================
# ANTI SPAM
# ===============================
user_last = {}

def anti_spam(user_id):
    now = time.time()
    if user_id in user_last:
        if now - user_last[user_id] < 1:
            return True
    user_last[user_id] = now
    return False

# ===============================
# SUB CHECK
# ===============================
async def check_sub(update, context):
    cursor.execute("SELECT channel FROM channels")
    channels = cursor.fetchall()

    for ch in channels:
        try:
            member = await context.bot.get_chat_member(ch[0], update.effective_user.id)
            if member.status not in ["member", "administrator", "creator"]:
                return False
        except:
            return False
    return True

# ===============================
# START
# ===============================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    args = context.args
    inviter = int(args[0]) if args else None

    cursor.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    user = cursor.fetchone()

    if not user:
        cursor.execute(
            "INSERT INTO users (user_id, invited_by) VALUES (?, ?)",
            (user_id, inviter)
        )
        conn.commit()

        # referral reward
        if inviter and inviter != user_id:
            cursor.execute("UPDATE users SET points = points + 1, referrals = referrals + 1 WHERE user_id=?", (inviter,))
            conn.commit()

    if not await check_sub(update, context):
        keyboard = [
            [InlineKeyboardButton("📢 اشترك", url="https://t.me/")],
            [InlineKeyboardButton("✅ تحقق", callback_data="check_sub")]
        ]
        await update.message.reply_text("❗ اشترك بالقنوات", reply_markup=InlineKeyboardMarkup(keyboard))
        return

    await send_main_menu(update, context)

# ===============================
# MAIN MENU
# ===============================
async def send_main_menu(update, context):
    keyboard = [
        [InlineKeyboardButton("💰 نقاطي", callback_data="points")],
        [InlineKeyboardButton("📂 رفع ملف", callback_data="upload")],
        [InlineKeyboardButton("🔗 الإحالة", callback_data="ref")],
        [InlineKeyboardButton("🎟 كود هدية", callback_data="code")],
        [InlineKeyboardButton("💸 تحويل", callback_data="transfer")]
    ]

    if update.message:
        await update.message.reply_text("📋 القائمة:", reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await update.callback_query.edit_message_text("📋 القائمة:", reply_markup=InlineKeyboardMarkup(keyboard))

# ===============================
# BUTTONS
# ===============================
async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if anti_spam(user_id):
        return

    if query.data == "points":
        cursor.execute("SELECT points FROM users WHERE user_id=?", (user_id,))
        points = cursor.fetchone()[0]
        await query.edit_message_text(f"💰 نقاطك: {points}")

    elif query.data == "upload":
        await query.edit_message_text("📂 أرسل الملف الآن")

    elif query.data == "ref":
        link = f"https://t.me/{context.bot.username}?start={user_id}"
        cursor.execute("SELECT referrals FROM users WHERE user_id=?", (user_id,))
        refs = cursor.fetchone()[0]
        await query.edit_message_text(f"🔗 رابطك:\n{link}\n\n👥 إحالاتك: {refs}")

    elif query.data == "code":
        await query.edit_message_text("🎟 أرسل الكود")

    elif query.data == "transfer":
        await query.edit_message_text("💸 أرسل:\nID AMOUNT")

    elif query.data == "check_sub":
        if await check_sub(update, context):
            await send_main_menu(update, context)
        else:
            await query.answer("❌ لم تشترك", show_alert=True)

# ===============================
# FILE UPLOAD
# ===============================
async def handle_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    cursor.execute("SELECT points FROM users WHERE user_id=?", (user_id,))
    points = cursor.fetchone()[0]

    if points < 2:
        await update.message.reply_text("❌ تحتاج 2 نقاط على الأقل")
        return

    file = update.message.document or update.message.video or update.message.photo[-1]

    file_id = file.file_id

    cursor.execute("INSERT INTO files (user_id, file_id) VALUES (?, ?)", (user_id, file_id))
    cursor.execute("UPDATE users SET points = points - 2 WHERE user_id=?", (user_id,))
    conn.commit()

    logging.info(f"UPLOAD: {user_id}")

    await update.message.reply_text("✅ تم رفع الملف وخصم 2 نقطة")

# ===============================
# TEXT HANDLER
# ===============================
async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text

    # transfer
    if " " in text:
        try:
            uid, amount = text.split()
            uid = int(uid)
            amount = int(amount)

            if uid == user_id:
                return await update.message.reply_text("❌ لا يمكنك التحويل لنفسك")

            cursor.execute("SELECT points FROM users WHERE user_id=?", (user_id,))
            points = cursor.fetchone()[0]

            if points < amount:
                return await update.message.reply_text("❌ نقاطك لا تكفي")

            cursor.execute("UPDATE users SET points = points - ? WHERE user_id=?", (amount, user_id))
            cursor.execute("UPDATE users SET points = points + ? WHERE user_id=?", (amount, uid))
            conn.commit()

            logging.info(f"TRANSFER: {user_id} -> {uid}")

            return await update.message.reply_text("✅ تم التحويل")

        except:
            pass

    # code
    cursor.execute("SELECT * FROM codes WHERE code=?", (text,))
    code = cursor.fetchone()

    if code:
        cursor.execute("SELECT * FROM used_codes WHERE user_id=? AND code=?", (user_id, text))
        if cursor.fetchone():
            return await update.message.reply_text("❌ استخدمت الكود سابقاً")

        if code[2] <= 0:
            return await update.message.reply_text("❌ الكود انتهى")

        cursor.execute("UPDATE users SET points = points + ? WHERE user_id=?", (code[1], user_id))
        cursor.execute("UPDATE codes SET uses = uses - 1 WHERE code=?", (text,))
        cursor.execute("INSERT INTO used_codes VALUES (?, ?)", (user_id, text))
        conn.commit()

        return await update.message.reply_text(f"🎉 حصلت على {code[1]} نقطة")

# ===============================
# ADMIN PANEL
# ===============================
async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return

    keyboard = [
        [InlineKeyboardButton("📊 إحصائيات", callback_data="stats")],
        [InlineKeyboardButton("➕ نقاط", callback_data="add_points")],
        [InlineKeyboardButton("📨 إذاعة", callback_data="broadcast")]
    ]

    await update.message.reply_text("👑 لوحة الأدمن", reply_markup=InlineKeyboardMarkup(keyboard))

# ===============================
# MAIN
# ===============================
def main():
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin))

    app.add_handler(CallbackQueryHandler(buttons))
    app.add_handler(MessageHandler(filters.Document | filters.Video | filters.PHOTO, handle_file))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))

    print("Bot Running...")
    app.run_polling()

if __name__ == "__main__":
    main()