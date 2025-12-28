import logging
import sqlite3
import os
from dotenv import load_dotenv # ដំឡើងដោយប្រើ: pip install python-dotenv
from telegram import Update, LabeledPrice, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, 
    CommandHandler, 
    CallbackQueryHandler, 
    PreCheckoutQueryHandler, 
    ContextTypes, 
    MessageHandler, 
    filters
)

# --- ការកំណត់ CONFIGURATION ---
load_dotenv() # ទាញយក variable ពី file .env
TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

# កំណត់ការកត់ត្រា (Logging)
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', 
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# --- ការគ្រប់គ្រង DATABASE ---
class Database:
    def __init__(self, db_name="store.db"):
        self.conn = sqlite3.connect(db_name, check_same_thread=False)
        self.create_tables()

    def create_tables(self):
        cursor = self.conn.cursor()
        # តារាងផលិតផល
        cursor.execute('''CREATE TABLE IF NOT EXISTS products 
                          (id TEXT PRIMARY KEY, name TEXT, price_stars INTEGER, description TEXT)''')
        # តារាងស្តុក
        cursor.execute('''CREATE TABLE IF NOT EXISTS inventory 
                          (id INTEGER PRIMARY KEY AUTOINCREMENT, product_id TEXT, key_content TEXT, is_sold INTEGER DEFAULT 0)''')
        self.conn.commit()

    def query(self, sql, params=()):
        cursor = self.conn.cursor()
        cursor.execute(sql, params)
        self.conn.commit()
        return cursor

db = Database()

# --- មុខងារសម្រាប់ ADMIN ---
async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    
    cursor = db.query("SELECT id, name, price_stars FROM products")
    products = cursor.fetchall()
    
    cursor = db.query("SELECT COUNT(*) FROM inventory WHERE is_sold=1")
    total_sales = cursor.fetchone()[0]

    status_text = f"🛠 *ADMIN PANEL*\n\n📈 លក់ចេញសរុប: {total_sales} ដង\n\n📦 *ស្ថានភាពស្តុកបច្ចុប្បន្ន:*\n"
    for p_id, name, price in products:
        cursor = db.query("SELECT COUNT(*) FROM inventory WHERE product_id=? AND is_sold=0", (p_id,))
        count = cursor.fetchone()[0]
        status_text += f"• {name} ({p_id}): `{count}` គ្រាប់\n"

    keyboard = [
        [InlineKeyboardButton("🆕 បន្ថែមផលិតផលថ្មី", callback_data="adm_new_prod")],
        [InlineKeyboardButton("➕ បន្ថែមស្តុក (Add Key)", callback_data="adm_add_key")],
        [InlineKeyboardButton("💰 កែតម្លៃ", callback_data="adm_edit_price"), 
         InlineKeyboardButton("🗑 លុបស្តុក", callback_data="adm_clear_stock")],
        [InlineKeyboardButton("⬅️ ត្រឡប់ទៅហាង", callback_data="view_store")]
    ]
    
    if query:
        await query.edit_message_text(status_text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    else:
        await update.message.reply_text(status_text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

# --- មុខងារសម្រាប់ USER ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    cursor = db.query("SELECT id, name, price_stars FROM products")
    products = cursor.fetchall()

    keyboard = []
    for p_id, name, price in products:
        keyboard.append([InlineKeyboardButton(f"{name} - {price} ⭐️", callback_data=f"buy_info_{p_id}")])
    
    if user_id == ADMIN_ID:
        keyboard.append([InlineKeyboardButton("🛠 ផ្ទាំងគ្រប់គ្រង Admin", callback_data="adm_main")])

    reply_markup = InlineKeyboardMarkup(keyboard)
    welcome_text = "🌟 សួស្តី! សូមស្វាគមន៍មកកាន់ហាងឌីជីថលស្វ័យប្រវត្តិរបស់យើង។\nសូមជ្រើសរើសទំនិញដែលអ្នកចង់បានខាងក្រោម៖"
    
    if update.callback_query:
        await update.callback_query.edit_message_text(welcome_text, reply_markup=reply_markup)
    else:
        await update.message.reply_text(welcome_text, reply_markup=reply_markup)

# --- HANDLE CALLBACK QUERIES ---
async def handle_callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data
    user_id = update.effective_user.id
    await query.answer()

    # ផ្នែក User
    if data == "view_store":
        await start(update, context)
    
    elif data.startswith("buy_info_"):
        p_id = data.replace("buy_info_", "")
        cursor = db.query("SELECT name, price_stars, description FROM products WHERE id=?", (p_id,))
        p = cursor.fetchone()
        cursor = db.query("SELECT COUNT(*) FROM inventory WHERE product_id=? AND is_sold=0", (p_id,))
        stock = cursor.fetchone()[0]
        
        text = f"📦 *{p[0]}*\n\n📝 ព័ត៌មាន: {p[2]}\n💰 តម្លៃ: {p[1]} Stars ⭐️\n📊 ក្នុងស្តុកនៅសល់: {stock} គ្រាប់"
        kb = []
        if stock > 0:
            kb.append([InlineKeyboardButton("💳 បង់ប្រាក់ឥឡូវនេះ", callback_data=f"pay_{p_id}")])
        kb.append([InlineKeyboardButton("⬅️ ត្រឡប់ក្រោយ", callback_data="view_store")])
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="Markdown")

    elif data.startswith("pay_"):
        p_id = data.replace("pay_", "")
        cursor = db.query("SELECT name, price_stars FROM products WHERE id=?", (p_id,))
        p = cursor.fetchone()
        await context.bot.send_invoice(
            chat_id=query.message.chat_id,
            title=p[0],
            description=f"ទិញ {p[0]} តាមរយៈ Telegram Stars",
            payload=p_id,
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label=p[0], amount=p[1])]
        )

    # ផ្នែក Admin
    if user_id != ADMIN_ID: return
    
    if data == "adm_main":
        await admin_panel(update, context)
    
    elif data == "adm_new_prod":
        context.user_data['state'] = 'SET_ID'
        await query.edit_message_text("1️⃣ សូមផ្ញើ *ID* ផលិតផល (ឧ: vpn_1):", parse_mode="Markdown")
        
    elif data == "adm_add_key":
        cursor = db.query("SELECT id, name FROM products")
        prods = cursor.fetchall()
        kb = [[InlineKeyboardButton(p[1], callback_data=f"act_add_{p[0]}")] for p in prods]
        kb.append([InlineKeyboardButton("⬅️ ត្រឡប់ក្រោយ", callback_data="adm_main")])
        await query.edit_message_text("សូមជ្រើសរើសផលិតផលដើម្បីបន្ថែមស្តុក:", reply_markup=InlineKeyboardMarkup(kb))

    elif data.startswith("act_add_"):
        p_id = data.replace("act_add_", "")
        context.user_data.update({'state': 'SET_KEY', 'p_id': p_id})
        await query.edit_message_text(f"📥 សូមផ្ញើ Key សម្រាប់ {p_id.upper()} (ផ្ញើមួយៗ ឬផ្ញើជាអត្ថបទ):")

    elif data == "adm_edit_price":
        cursor = db.query("SELECT id, name FROM products")
        prods = cursor.fetchall()
        kb = [[InlineKeyboardButton(p[1], callback_data=f"act_prc_{p[0]}")] for p in prods]
        await query.edit_message_text("ជ្រើសរើសផលិតផលដើម្បីប្តូរតម្លៃ:", reply_markup=InlineKeyboardMarkup(kb))

    elif data.startswith("act_prc_"):
        p_id = data.replace("act_prc_", "")
        context.user_data.update({'state': 'SET_PRICE', 'p_id': p_id})
        await query.edit_message_text(f"💰 បញ្ចូលតម្លៃថ្មីសម្រាប់ {p_id} (Stars):")

    elif data == "adm_clear_stock":
        cursor = db.query("SELECT id, name FROM products")
        prods = cursor.fetchall()
        kb = [[InlineKeyboardButton(f"លុប {p[1]}", callback_data=f"act_clr_{p[0]}")] for p in prods]
        await query.edit_message_text("⚠️ ជ្រើសរើសដើម្បីលុបស្តុកចោលទាំងស្រុង:", reply_markup=InlineKeyboardMarkup(kb))

    elif data.startswith("act_clr_"):
        p_id = data.replace("act_clr_", "")
        db.query("DELETE FROM inventory WHERE product_id=? AND is_sold=0", (p_id,))
        await query.answer("🗑 លុបស្តុកបានជោគជ័យ!")
        await admin_panel(update, context)

# --- HANDLE TEXT MESSAGES ---
async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID: return
    state = context.user_data.get('state')
    
    if state == 'SET_ID':
        context.user_data['new_id'] = update.message.text.strip().lower()
        context.user_data['state'] = 'SET_NAME'
        await update.message.reply_text("2️⃣ ផ្ញើ *ឈ្មោះ* ផលិតផល:", parse_mode="Markdown")
    
    elif state == 'SET_NAME':
        context.user_data['new_name'] = update.message.text
        context.user_data['state'] = 'SET_PRICE_INIT'
        await update.message.reply_text("3️⃣ ផ្ញើ *តម្លៃ* (Stars):")
        
    elif state == 'SET_PRICE_INIT':
        try:
            price = int(update.message.text)
            db.query("INSERT INTO products (id, name, price_stars, description) VALUES (?, ?, ?, ?)",
                     (context.user_data['new_id'], context.user_data['new_name'], price, "ផលិតផលឌីជីថល"))
            await update.message.reply_text("✅ បង្កើតផលិតផលថ្មីជោគជ័យ!")
            context.user_data.clear()
        except: await update.message.reply_text("❌ សូមផ្ញើជាលេខ!")

    elif state == 'SET_KEY':
        p_id = context.user_data.get('p_id')
        db.query("INSERT INTO inventory (product_id, key_content) VALUES (?, ?)", (p_id, update.message.text))
        await update.message.reply_text(f"✅ បានបន្ថែមស្តុក {p_id}!")
        context.user_data.clear()

    elif state == 'SET_PRICE':
        try:
            p_id = context.user_data.get('p_id')
            db.query("UPDATE products SET price_stars=? WHERE id=?", (int(update.message.text), p_id))
            await update.message.reply_text("✅ ប្តូរតម្លៃរួចរាល់!")
            context.user_data.clear()
        except: await update.message.reply_text("❌ សូមផ្ញើជាលេខ!")

# --- PAYMENT PROCESS ---
async def precheckout_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.pre_checkout_query
    p_id = query.invoice_payload
    cursor = db.query("SELECT COUNT(*) FROM inventory WHERE product_id=? AND is_sold=0", (p_id,))
    if cursor.fetchone()[0] > 0:
        await query.answer(ok=True)
    else:
        await query.answer(ok=False, error_message="សុំទោស! ទំនិញនេះទើបតែអស់ពីស្តុក។")

async def successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    p_id = update.message.successful_payment.invoice_payload
    cursor = db.query("SELECT id, key_content FROM inventory WHERE product_id=? AND is_sold=0 LIMIT 1", (p_id,))
    item = cursor.fetchone()
    
    if item:
        db.query("UPDATE inventory SET is_sold=1 WHERE id=?", (item[0],))
        await update.message.reply_text(
            f"🎉 អរគុណសម្រាប់ការបង់ប្រាក់!\n\n🔑 នេះគឺជាកូដរបស់អ្នក:\n`{item[1]}`",
            parse_mode="Markdown"
        )
    else:
        await update.message.reply_text("⚠️ កំហុសប្រព័ន្ធ! សូមទាក់ទង Admin។")

# --- MAIN ---
def main():
    if not TOKEN:
        print("Error: BOT_TOKEN not found in .env file")
        return

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(handle_callbacks))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment))
    app.add_handler(PreCheckoutQueryHandler(precheckout_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    print("Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()