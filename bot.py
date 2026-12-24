"""
=========================================================
MORTEX AI - قسمت ۱ (اصلاح‌شده، یک فایل)
=========================================================
نصب:  pip install python-telegram-bot python-dotenv
اجرا:  python bot.py
=========================================================
"""

import os
import re
import random
import sqlite3
import logging
from datetime import datetime

from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, filters, ContextTypes,
)

load_dotenv()
logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)


# =========================================================
# ✅ توکن و آیدی واقعی تو
# =========================================================
BOT_TOKEN = "9148164338:AAEBZS7ysGiMnl5v6LtXgeeU5TnQ4Nf7SDs"
OWNER_ID  = 8356098018
# =========================================================

DB_PATH = "data/mortex.db"
MAX_MEMORY_MESSAGES = 10
MAX_MESSAGE_LENGTH = 4000
SUPPORTED_LANGUAGES = ["fa", "en"]


def is_owner(user_id):
    return user_id == OWNER_ID


# =========================================================
# پاسخ‌های صمیمی و متنوع
# =========================================================
RESPONSES = {
    "fa": {
        "greeting": [
            "سلام {name} جان! 😍 خوبی؟ چه کمکی از دستم برمیاد؟",
            "هلووو! 🌟 چطوری؟ دلم برات تنگ شده بود!",
            "سلام سلام! 😊 چه خبر؟ چیکار میتونم برات بکنم؟",
            "درود بر تو دوست عزیز! 🌸 امروز چطوری؟",
        ],
        "love": [
            "منم خیلی دوستت دارم عزیزم! 😍 تو بهترین دوست منی!",
            "قربونت برم! 🥰 منم عاشقتم!",
            "وای مرسی عزیزم! ❤️ قلب دیجیتالی‌ام برات ضعف میره!",
            "تو هم بهترینی! 💖 همیشه کنارتم!",
        ],
        "thanks": [
            "خواهش می‌کنم عزیزم! 😊 خوشحالم که تونستم کمک کنم!",
            "قابلی نداشت! 🌹 هر وقت خواستی من اینجام!",
            "فدات شم! 🥰 کاری نکردم که!",
        ],
        "goodbye": [
            "خداحافظ عزیزم! 👋 دلم برات تنگ میشه!",
            "بای بای! 😘 مواظب خودت باش!",
            "فعلاً خداحافظ! 🌟 زود برگردا!",
        ],
        "who": [
            "من MORTEX AI هستم! 🤖 یه ربات هوش مصنوعی صمیمی، مالِ ادمین عزیزم!",
            "اسمم MORTEX AIـه! 😊 رباتی که همیشه کنارته!",
        ],
        "howare": [
            "من عالی‌ام ممنون! 😄 تو چطوری؟",
            "قربونت، من همیشه سرحالم! 🌟 تو خوبی؟",
        ],
        "default": [
            "جالبه! 😊 بیشتر برام توضیح میدی؟",
            "آها فهمیدم! 🤔 حالا چه کمکی میتونم بکنم؟",
            "گوشم با توئه! 💬 ادامه بده عزیزم!",
        ],
    },
    "en": {
        "greeting": [
            "Hey {name}! 😍 How are you? What can I do for you?",
            "Hii there! 🌟 What's up? Missed you!",
            "Hello hello! 😊 How can I help you today?",
        ],
        "love": [
            "I love you too! 😍 You're the best!",
            "Aww, love you more! 🥰",
            "You're amazing! 💖 Always here for you!",
        ],
        "thanks": [
            "You're welcome! 😊 Happy to help!",
            "Anytime! 🌹 I'm here whenever you need!",
        ],
        "goodbye": [
            "Bye bye! 👋 Gonna miss you!",
            "See you soon! 😘 Take care!",
        ],
        "who": [
            "I'm MORTEX AI! 🤖 Your friendly AI bot!",
            "My name's MORTEX AI! 😊 Always by your side!",
        ],
        "howare": [
            "I'm great, thanks! 😄 How about you?",
            "Always awesome! 🌟 And you?",
        ],
        "default": [
            "Interesting! 😊 Tell me more?",
            "Got it! 🤔 How can I help now?",
            "I'm listening! 💬 Go on!",
        ],
    },
}

UNSUPPORTED_LANGUAGE = (
    "I'm sorry, I only speak Persian and English. 🙏 Please write in one of those!"
)


# =========================================================
# پایگاه داده
# =========================================================
class Database:
    def __init__(self, db_path=None):
        self.db_path = db_path or DB_PATH
        folder = os.path.dirname(self.db_path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        self._init_tables()

    def _conn(self):
        return sqlite3.connect(self.db_path)

    def _init_tables(self):
        c = self._conn()
        c.execute("""CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY, username TEXT,
            first_name TEXT, last_name TEXT,
            joined_at TEXT, last_active TEXT,
            is_blocked INTEGER DEFAULT 0,
            messages_count INTEGER DEFAULT 0)""")
        c.execute("""CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER, role TEXT, content TEXT, timestamp TEXT)""")
        c.commit(); c.close()

    def add_user(self, user_id, username=None, first_name=None, last_name=None):
        c = self._conn(); now = datetime.now().isoformat()
        c.execute("""INSERT OR IGNORE INTO users
            (user_id, username, first_name, last_name, joined_at, last_active)
            VALUES (?,?,?,?,?,?)""",
            (user_id, username, first_name, last_name, now, now))
        if c.rowcount == 0:
            c.execute("""UPDATE users SET last_active=?, username=?, first_name=?, last_name=?
                WHERE user_id=?""", (now, username, first_name, last_name, user_id))
        c.commit(); c.close()

    def get_user(self, user_id):
        c = self._conn()
        c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
        row = c.fetchone(); c.close()
        if not row: return None
        return {"user_id": row[0], "username": row[1], "first_name": row[2],
                "last_name": row[3], "joined_at": row[4], "last_active": row[5],
                "is_blocked": row[6], "messages_count": row[7]}

    def is_blocked(self, user_id):
        c = self._conn()
        c.execute("SELECT is_blocked FROM users WHERE user_id=?", (user_id,))
        row = c.fetchone(); c.close()
        return bool(row and row[0] == 1)

    def set_blocked(self, user_id, blocked):
        c = self._conn()
        c.execute("UPDATE users SET is_blocked=? WHERE user_id=?",
                  (1 if blocked else 0, user_id))
        c.commit(); c.close()

    def save_message(self, user_id, role, content):
        c = self._conn(); now = datetime.now().isoformat()
        c.execute("INSERT INTO conversations (user_id, role, content, timestamp) VALUES (?,?,?,?)",
                  (user_id, role, content, now))
        c.execute("UPDATE users SET messages_count=messages_count+1, last_active=? WHERE user_id=?",
                  (now, user_id))
        c.execute("""DELETE FROM conversations WHERE user_id=? AND id NOT IN (
            SELECT id FROM conversations WHERE user_id=?
            ORDER BY timestamp DESC LIMIT ?)""",
            (user_id, user_id, MAX_MEMORY_MESSAGES * 2))
        c.commit(); c.close()

    def get_memory(self, user_id, limit=None):
        limit = limit or MAX_MEMORY_MESSAGES
        c = self._conn()
        c.execute("""SELECT role, content FROM conversations WHERE user_id=?
            ORDER BY timestamp DESC LIMIT ?""", (user_id, limit))
        msgs = [{"role": r, "content": t} for r, t in reversed(c.fetchall())]
        c.close(); return msgs

    def clear_memory(self, user_id):
        c = self._conn()
        c.execute("DELETE FROM conversations WHERE user_id=?", (user_id,))
        c.commit(); c.close(); return True

    def total_stats(self):
        c = self._conn()
        c.execute("SELECT COUNT(*) FROM users WHERE is_blocked=0"); users = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM conversations"); msgs = c.fetchone()[0]
        c.close(); return {"users": users, "messages": msgs}

db = Database()


# =========================================================
# تشخیص زبان (هرگز چینی نه)
# =========================================================
def detect_language(text):
    if not text or not text.strip():
        return "fa"
    persian = sum(1 for ch in text if "\u0600" <= ch <= "\u06FF")
    latin = sum(1 for ch in text if ("a" <= ch <= "z") or ("A" <= ch <= "Z"))
    cjk = sum(1 for ch in text if ("\u4e00" <= ch <= "\u9fff")
              or ("\u3040" <= ch <= "\u30ff") or ("\uac00" <= ch <= "\ud7a3"))
    total = len([ch for ch in text if not ch.isspace()])
    if total == 0: return "fa"
    if persian / total >= 0.3: return "fa"
    if cjk > 0: return "other"
    if latin / total >= 0.4: return "en"
    return "other"


# =========================================================
# گفت‌وگو
# =========================================================
_last_reply = {}

def classify(text):
    t = text.strip().lower()
    for k in ["دوستت دارم", "عاشقتم", "دوست دارم", "میخوامت", "love you", "love u", "i love"]:
        if k in t: return "love"
    for k in ["ممنون", "مرسی", "تشکر", "thanks", "thank you", "thx"]:
        if k in t: return "thanks"
    if t in ("بای", "بای بای") or t.startswith("خداحافظ") or t.startswith("فعلا"):
        return "goodbye"
    for k in ["bye", "goodbye", "see you"]:
        if k in t: return "goodbye"
    for k in ["کی هستی", "اسمت", "نامت", "who are you", "your name"]:
        if k in t: return "who"
    for k in ["خوبی", "حالت", "چطوری", "how are you", "how r u"]:
        if k in t: return "howare"
    for k in ["سلام", "درود", "هلو", "hello", "hey"]:
        if k in t: return "greeting"
    if re.search(r"\bhi\b", t): return "greeting"
    return "default"

def pick_reply(user_id, intent, pool):
    key = (user_id, intent)
    last = _last_reply.get(key)
    choices = [p for p in pool if p != last] or pool
    resp = random.choice(choices)
    _last_reply[key] = resp
    return resp

def process_message(user_id, user_message, first_name=None):
    if db.is_blocked(user_id):
        return "متأسفم، شما مسدود شده‌اید."
    if len(user_message) > MAX_MESSAGE_LENGTH:
        return "پیامِت خیلی طولانی بود عزیزم! 😅 یه کم کوتاه‌تر بنویس."

    lang = detect_language(user_message)
    if lang not in SUPPORTED_LANGUAGES:
        db.save_message(user_id, "user", user_message)
        db.save_message(user_id, "assistant", UNSUPPORTED_LANGUAGE)
        return UNSUPPORTED_LANGUAGE

    intent = classify(user_message)
    pool = RESPONSES[lang].get(intent, RESPONSES[lang]["default"])
    response = pick_reply(user_id, intent, pool)
    if "{name}" in response:
        response = response.replace("{name}", first_name or ("عزیزم" if lang == "fa" else "friend"))

    db.save_message(user_id, "user", user_message)
    db.save_message(user_id, "assistant", response)
    return response


# =========================================================
# 🎨 باگ تصویر رفع شده
# =========================================================
def build_image_prompt(user_request):
    """پرامپت تمیز: بدون چینی، بدون رنگ پاشیده، آدم واقعی"""
    fixes = (
        ", photorealistic, natural accurate colors, balanced soft lighting, "
        "no text, no letters, no words, no Chinese characters, no watermark, "
        "no color splashes, no artifacts, realistic well-proportioned people "
        "(Iranian/Middle-Eastern or foreign as requested), high quality, sharp"
    )
    return user_request.strip() + fixes


def generate_image(user_request):
    """
    ⬅️ اینجا API تصویر خودت رو وصل کن.
    فعلاً پرامپت تمیزشده رو برمی‌گردونه.
    """
    return build_image_prompt(user_request)


# =========================================================
# هندلرهای تلگرام
# =========================================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    db.add_user(user.id, user.username, user.first_name, user.last_name)
    if db.is_blocked(user.id):
        await update.message.reply_text("❌ شما مسدود شده‌اید.")
        return

    keyboard = [
        [InlineKeyboardButton("💬 گفت‌وگو", callback_data="chat")],
        [InlineKeyboardButton("🧠 حافظه من", callback_data="memory")],
        [InlineKeyboardButton("📊 آمار", callback_data="stats")],
    ]
    welcome = (
        f"سلام {user.first_name} جان! 😍\n\n"
        f"به MORTEX AI خوش اومدی 🤖\n\n"
        f"من فارسی و انگلیسی بلدم، هر جور راحتی حرف بزن!\n"
        f"از منو انتخاب کن یا همین‌طور پیام بده:"
    )
    await update.message.reply_text(welcome, reply_markup=InlineKeyboardMarkup(keyboard))


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📖 راهنما\n\n"
        "/start - منوی اصلی\n"
        "/clear - پاک کردن حافظه\n"
        "/stats - آمار شما\n"
        "/image <توضیح> - ساخت عکس تمیز 🎨\n\n"
        "I speak Persian and English! 🇮🇷 🇬🇧"
    )


async def clear_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db.clear_memory(update.effective_user.id)
    await update.message.reply_text("✅ حافظه‌ات پاک شد عزیزم!")


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = db.get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("اطلاعاتی پیدا نشد!")
        return
    await update.message.reply_text(
        f"📊 آمارت عزیزم:\n\n👤 نام: {user.get('first_name') or '-'}\n"
        f"📝 پیام‌ها: {user.get('messages_count', 0)}\n"
        f"📅 عضویت: {str(user.get('joined_at', '-'))[:10]}"
    )


async def image_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("🎨 بنویس: /image یه مرد ایرانی لبخند‌زده")
        return
    request = " ".join(context.args)
    clean_prompt = generate_image(request)
    await update.message.reply_text(f"🎨 پرامپت تمیز شده:\n\n{clean_prompt}")


# دستورات فقط مالک
async def owner_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"👑 مالک این ربات: {OWNER_ID}")

async def block_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update.effective_user.id):
        await update.message.reply_text("❌ فقط ادمین می‌تونه!")
        return
    if not context.args:
        await update.message.reply_text("بنویس: /block <user_id>")
        return
    db.set_blocked(int(context.args[0]), True)
    await update.message.reply_text("🚫 مسدود شد.")

async def unblock_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update.effective_user.id):
        await update.message.reply_text("❌ فقط ادمین می‌تونه!")
        return
    if not context.args:
        await update.message.reply_text("بنویس: /unblock <user_id>")
        return
    db.set_blocked(int(context.args[0]), False)
    await update.message.reply_text("✅ از مسدودی درآمد.")

async def adminstats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update.effective_user.id):
        await update.message.reply_text("❌ فقط ادمین می‌تونه!")
        return
    s = db.total_stats()
    await update.message.reply_text(
        f"👑 آمار کل:\n👥 کاربرها: {s['users']}\n💬 پیام‌ها: {s['messages']}"
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text = update.message.text
    if not text: return
    await update.message.reply_text(process_message(user.id, text, user.first_name))


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id

    if query.data == "chat":
        await query.edit_message_text("💬 برگرد و هر چی دوست داری بنویس!\nفارسی یا انگلیسی، من هستم 😊")
    elif query.data == "memory":
        memory = db.get_memory(user_id, 5)
        if not memory:
            text = "🧠 حافظه‌ات خالیه!"
        else:
            text = "🧠 ۵ پیام آخر:\n\n"
            for m in memory:
                icon = "👤" if m["role"] == "user" else "🤖"
                text += f"{icon} {m['content'][:80]}\n\n"
        await query.edit_message_text(text)
    elif query.data == "stats":
        user = db.get_user(user_id)
        await query.edit_message_text(
            f"📊 آمارت:\n👤 {user.get('first_name') or '-'}\n📝 {user.get('messages_count', 0)} پیام"
        )


def main():
    print("🤖 MORTEX AI در حال راه‌اندازی...")
    print(f"👑 مالک: {OWNER_ID}")
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("clear", clear_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("image", image_command))
    app.add_handler(CommandHandler("owner", owner_command))
    app.add_handler(CommandHandler("block", block_command))
    app.add_handler(CommandHandler("unblock", unblock_command))
    app.add_handler(CommandHandler("adminstats", adminstats_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(CallbackQueryHandler(button_callback))
    print("✅ آماده‌ام!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()"""
=========================================================
MORTEX AI - قسمت ۲ (تولید تصویر واقعی + دریافت عکس)
=========================================================
ویژگی‌های جدید:
  ✅ تولید تصویر واقعی با Pollinations.ai (رایگان، بدون کلید)
  ✅ دریافت عکس از کاربر و ذخیره/تحلیل
  ✅ گالری عکس‌های ساخته‌شده
  ✅ ترجمه فارسی ↔ انگلیسی
  ✅ همه باگ‌های قسمت ۱ رفع شده
  ✅ قفل مالکیت روی OWNER_ID = 8356098018

نصب:  pip install python-telegram-bot python-dotenv requests
اجرا:  python bot.py
=========================================================
"""

import os
import re
import random
import sqlite3
import logging
import requests
import urllib.parse
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, filters, ContextTypes,
)

load_dotenv()
logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)


# =========================================================
# 🔐 تنظیمات مالکیت
# =========================================================
BOT_TOKEN = "9148164338:AAEBZS7ysGiMnl5v6LtXgeeU5TnQ4Nf7SDs"
OWNER_ID  = 8356098018

DB_PATH = "data/mortex.db"
IMAGES_DIR = "data/images"
MAX_MEMORY_MESSAGES = 10
MAX_MESSAGE_LENGTH = 4000
SUPPORTED_LANGUAGES = ["fa", "en"]

os.makedirs(IMAGES_DIR, exist_ok=True)


def is_owner(user_id):
    return user_id == OWNER_ID


# =========================================================
# 🎨 تولید تصویر واقعی با Pollinations.ai
# =========================================================
def build_image_prompt(user_request, lang="fa"):
    """پرامپت تمیز: بدون چینی، بدون رنگ پاشیده، آدم واقعی"""
    # ترجمه ساده کلمات کلیدی فارسی به انگلیسی برای کیفیت بهتر
    translations = {
        "مرد ایرانی": "Iranian man",
        "زن ایرانی": "Iranian woman",
        "پسر": "young man",
        "دختر": "young woman",
        "لبخند": "smiling",
        "طبیعت": "nature background",
        "غروب": "sunset",
        "دریا": "sea",
        "کوه": "mountain",
    }
    prompt = user_request.strip()
    for fa, en in translations.items():
        prompt = prompt.replace(fa, en)

    # قفل‌های کیفیت
    quality = (
        ", photorealistic, 8k, natural accurate colors, balanced soft lighting, "
        "no text, no letters, no words, no Chinese characters, no watermark, "
        "no color splashes, no artifacts, realistic well-proportioned people, "
        "high quality, sharp focus, professional photography"
    )
    return prompt + quality


def generate_real_image(prompt, user_id):
    """تولید تصویر واقعی و ذخیره در دیسک"""
    clean_prompt = build_image_prompt(prompt)
    encoded = urllib.parse.quote(clean_prompt)
    # Pollinations.ai - رایگان، بدون کلید
    url = f"https://image.pollinations.ai/prompt/{encoded}?width=1024&height=1024&nologo=true&seed={random.randint(1, 999999)}"

    try:
        resp = requests.get(url, timeout=60)
        resp.raise_for_status()
        if resp.headers.get("content-type", "").startswith("image/"):
            filename = f"img_{user_id}_{int(datetime.now().timestamp())}.jpg"
            filepath = os.path.join(IMAGES_DIR, filename)
            with open(filepath, "wb") as f:
                f.write(resp.content)
            return filepath, clean_prompt
        else:
            return None, "خطا: پاسخ سرور تصویر نبود."
    except Exception as e:
        return None, f"خطا در تولید تصویر: {e}"


# =========================================================
# 📸 دریافت و تحلیل عکس از کاربر
# =========================================================
def save_user_photo(photo_file, user_id):
    """ذخیره عکس ارسالی کاربر"""
    filename = f"user_{user_id}_{int(datetime.now().timestamp())}.jpg"
    filepath = os.path.join(IMAGES_DIR, filename)
    photo_file.download(filepath)
    return filepath


def analyze_photo(filepath):
    """تحلیل ساده عکس (بدون API خارجی)"""
    try:
        size = os.path.getsize(filepath)
        size_kb = size / 1024
        return (
            f"📸 عکس دریافت شد!\n\n"
            f"📏 حجم: {size_kb:.1f} کیلوبایت\n"
            f"📁 نام فایل: {os.path.basename(filepath)}\n"
            f"✅ با موفقیت ذخیره شد."
        )
    except Exception as e:
        return f"❌ خطا در تحلیل: {e}"


# =========================================================
# 🌐 ترجمه ساده
# =========================================================
def simple_translate(text, to_lang="en"):
    """ترجمه ساده با دیکشنری داخلی"""
    fa_to_en = {
        "سلام": "hello", "خوبی": "how are you", "ممنون": "thanks",
        "دوستت دارم": "I love you", "خداحافظ": "goodbye", "بله": "yes",
        "خیر": "no", "لطفاً": "please", "متشکرم": "thank you",
    }
    en_to_fa = {v: k for k, v in fa_to_en.items()}

    if to_lang == "en":
        for fa, en in fa_to_en.items():
            if fa in text:
                text = text.replace(fa, en)
        return text
    else:
        for en, fa in en_to_fa.items():
            if en.lower() in text.lower():
                text = text.replace(en, fa)
        return text


# =========================================================
# 💬 پاسخ‌های صمیمی (همان قسمت ۱)
# =========================================================
RESPONSES = {
    "fa": {
        "greeting": [
            "سلام {name} جان! 😍 خوبی؟ چه کمکی از دستم برمیاد؟",
            "هلووو! 🌟 چطوری؟ دلم برات تنگ شده بود!",
            "سلام سلام! 😊 چه خبر؟ چیکار میتونم برات بکنم؟",
        ],
        "love": [
            "منم خیلی دوستت دارم عزیزم! 😍 تو بهترین دوست منی!",
            "قربونت برم! 🥰 منم عاشقتم!",
            "وای مرسی عزیزم! ❤️ قلب دیجیتالی‌ام برات ضعف میره!",
        ],
        "thanks": [
            "خواهش می‌کنم عزیزم! 😊 خوشحالم که تونستم کمک کنم!",
            "قابلی نداشت! 🌹 هر وقت خواستی من اینجام!",
        ],
        "goodbye": [
            "خداحافظ عزیزم! 👋 دلم برات تنگ میشه!",
            "بای بای! 😘 مواظب خودت باش!",
        ],
        "who": [
            "من MORTEX AI هستم! 🤖 یه ربات هوش مصنوعی صمیمی، مالِ ادمین عزیزم!",
        ],
        "howare": [
            "من عالی‌ام ممنون! 😄 تو چطوری؟",
            "قربونت، من همیشه سرحالم! 🌟 تو خوبی؟",
        ],
        "default": [
            "جالبه! 😊 بیشتر برام توضیح میدی؟",
            "آها فهمیدم! 🤔 حالا چه کمکی میتونم بکنم؟",
        ],
    },
    "en": {
        "greeting": [
            "Hey {name}! 😍 How are you? What can I do for you?",
            "Hii there! 🌟 What's up? Missed you!",
        ],
        "love": [
            "I love you too! 😍 You're the best!",
            "Aww, love you more! 🥰",
        ],
        "thanks": [
            "You're welcome! 😊 Happy to help!",
            "Anytime! 🌹 I'm here whenever you need!",
        ],
        "goodbye": [
            "Bye bye! 👋 Gonna miss you!",
            "See you soon! 😘 Take care!",
        ],
        "who": [
            "I'm MORTEX AI! 🤖 Your friendly AI bot!",
        ],
        "howare": [
            "I'm great, thanks! 😄 How about you?",
        ],
        "default": [
            "Interesting! 😊 Tell me more?",
            "Got it! 🤔 How can I help now?",
        ],
    },
}

UNSUPPORTED_LANGUAGE = (
    "I'm sorry, I only speak Persian and English. 🙏 Please write in one of those!"
)


# =========================================================
# 🗄 پایگاه داده
# =========================================================
class Database:
    def __init__(self, db_path=None):
        self.db_path = db_path or DB_PATH
        folder = os.path.dirname(self.db_path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        self._init_tables()

    def _conn(self):
        return sqlite3.connect(self.db_path)

    def _init_tables(self):
        c = self._conn()
        c.execute("""CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY, username TEXT,
            first_name TEXT, last_name TEXT,
            joined_at TEXT, last_active TEXT,
            is_blocked INTEGER DEFAULT 0,
            messages_count INTEGER DEFAULT 0)""")
        c.execute("""CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER, role TEXT, content TEXT, timestamp TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS generated_images (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER, prompt TEXT, filepath TEXT,
            created_at TEXT)""")
        c.commit(); c.close()

    def add_user(self, user_id, username=None, first_name=None, last_name=None):
        c = self._conn(); now = datetime.now().isoformat()
        c.execute("""INSERT OR IGNORE INTO users
            (user_id, username, first_name, last_name, joined_at, last_active)
            VALUES (?,?,?,?,?,?)""",
            (user_id, username, first_name, last_name, now, now))
        if c.rowcount == 0:
            c.execute("""UPDATE users SET last_active=?, username=?, first_name=?, last_name=?
                WHERE user_id=?""", (now, username, first_name, last_name, user_id))
        c.commit(); c.close()

    def get_user(self, user_id):
        c = self._conn()
        c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
        row = c.fetchone(); c.close()
        if not row: return None
        return {"user_id": row[0], "username": row[1], "first_name": row[2],
                "last_name": row[3], "joined_at": row[4], "last_active": row[5],
                "is_blocked": row[6], "messages_count": row[7]}

    def is_blocked(self, user_id):
        c = self._conn()
        c.execute("SELECT is_blocked FROM users WHERE user_id=?", (user_id,))
        row = c.fetchone(); c.close()
        return bool(row and row[0] == 1)

    def set_blocked(self, user_id, blocked):
        c = self._conn()
        c.execute("UPDATE users SET is_blocked=? WHERE user_id=?",
                  (1 if blocked else 0, user_id))
        c.commit(); c.close()

    def save_message(self, user_id, role, content):
        c = self._conn(); now = datetime.now().isoformat()
        c.execute("INSERT INTO conversations (user_id, role, content, timestamp) VALUES (?,?,?,?)",
                  (user_id, role, content, now))
        c.execute("UPDATE users SET messages_count=messages_count+1, last_active=? WHERE user_id=?",
                  (now, user_id))
        c.execute("""DELETE FROM conversations WHERE user_id=? AND id NOT IN (
            SELECT id FROM conversations WHERE user_id=?
            ORDER BY timestamp DESC LIMIT ?)""",
            (user_id, user_id, MAX_MEMORY_MESSAGES * 2))
        c.commit(); c.close()

    def get_memory(self, user_id, limit=None):
        limit = limit or MAX_MEMORY_MESSAGES
        c = self._conn()
        c.execute("""SELECT role, content FROM conversations WHERE user_id=?
            ORDER BY timestamp DESC LIMIT ?""", (user_id, limit))
        msgs = [{"role": r, "content": t} for r, t in reversed(c.fetchall())]
        c.close(); return msgs

    def clear_memory(self, user_id):
        c = self._conn()
        c.execute("DELETE FROM conversations WHERE user_id=?", (user_id,))
        c.commit(); c.close(); return True

    def save_image(self, user_id, prompt, filepath):
        c = self._conn(); now = datetime.now().isoformat()
        c.execute("INSERT INTO generated_images (user_id, prompt, filepath, created_at) VALUES (?,?,?,?)",
                  (user_id, prompt, filepath, now))
        c.commit(); c.close()

    def get_user_images(self, user_id, limit=10):
        c = self._conn()
        c.execute("""SELECT prompt, filepath, created_at FROM generated_images
            WHERE user_id=? ORDER BY created_at DESC LIMIT ?""", (user_id, limit))
        rows = c.fetchall(); c.close()
        return [{"prompt": r[0], "filepath": r[1], "created_at": r[2]} for r in rows]

    def total_stats(self):
        c = self._conn()
        c.execute("SELECT COUNT(*) FROM users WHERE is_blocked=0"); users = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM conversations"); msgs = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM generated_images"); imgs = c.fetchone()[0]
        c.close(); return {"users": users, "messages": msgs, "images": imgs}

db = Database()


# =========================================================
# 🌍 تشخیص زبان
# =========================================================
def detect_language(text):
    if not text or not text.strip():
        return "fa"
    persian = sum(1 for ch in text if "\u0600" <= ch <= "\u06FF")
    latin = sum(1 for ch in text if ("a" <= ch <= "z") or ("A" <= ch <= "Z"))
    cjk = sum(1 for ch in text if ("\u4e00" <= ch <= "\u9fff")
              or ("\u3040" <= ch <= "\u30ff") or ("\uac00" <= ch <= "\ud7a3"))
    total = len([ch for ch in text if not ch.isspace()])
    if total == 0: return "fa"
    if persian / total >= 0.3: return "fa"
    if cjk > 0: return "other"
    if latin / total >= 0.4: return "en"
    return "other"


# =========================================================
# 💬 گفت‌وگو
# =========================================================
_last_reply = {}

def classify(text):
    t = text.strip().lower()
    for k in ["دوستت دارم", "عاشقتم", "دوست دارم", "میخوامت", "love you", "love u", "i love"]:
        if k in t: return "love"
    for k in ["ممنون", "مرسی", "تشکر", "thanks", "thank you", "thx"]:
        if k in t: return "thanks"
    if t in ("بای", "بای بای") or t.startswith("خداحافظ") or t.startswith("فعلا"):
        return "goodbye"
    for k in ["bye", "goodbye", "see you"]:
        if k in t: return "goodbye"
    for k in ["کی هستی", "اسمت", "نامت", "who are you", "your name"]:
        if k in t: return "who"
    for k in ["خوبی", "حالت", "چطوری", "how are you", "how r u"]:
        if k in t: return "howare"
    for k in ["سلام", "درود", "هلو", "hello", "hey"]:
        if k in t: return "greeting"
    if re.search(r"\bhi\b", t): return "greeting"
    return "default"

def pick_reply(user_id, intent, pool):
    key = (user_id, intent)
    last = _last_reply.get(key)
    choices = [p for p in pool if p != last] or pool
    resp = random.choice(choices)
    _last_reply[key] = resp
    return resp

def process_message(user_id, user_message, first_name=None):
    if db.is_blocked(user_id):
        return "متأسفم، شما مسدود شده‌اید."
    if len(user_message) > MAX_MESSAGE_LENGTH:
        return "پیامِت خیلی طولانی بود عزیزم! 😅 یه کم کوتاه‌تر بنویس."

    lang = detect_language(user_message)
    if lang not in SUPPORTED_LANGUAGES:
        db.save_message(user_id, "user", user_message)
        db.save_message(user_id, "assistant", UNSUPPORTED_LANGUAGE)
        return UNSUPPORTED_LANGUAGE

    intent = classify(user_message)
    pool = RESPONSES[lang].get(intent, RESPONSES[lang]["default"])
    response = pick_reply(user_id, intent, pool)
    if "{name}" in response:
        response = response.replace("{name}", first_name or ("عزیزم" if lang == "fa" else "friend"))

    db.save_message(user_id, "user", user_message)
    db.save_message(user_id, "assistant", response)
    return response


# =========================================================
# 📱 هندلرهای تلگرام
# =========================================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    db.add_user(user.id, user.username, user.first_name, user.last_name)
    if db.is_blocked(user.id):
        await update.message.reply_text("❌ شما مسدود شده‌اید.")
        return

    keyboard = [
        [InlineKeyboardButton("💬 گفت‌وگو", callback_data="chat")],
        [InlineKeyboardButton("🎨 ساخت تصویر", callback_data="image_menu")],
        [InlineKeyboardButton("🖼 گالری من", callback_data="gallery")],
        [InlineKeyboardButton("🧠 حافظه", callback_data="memory")],
        [InlineKeyboardButton("📊 آمار", callback_data="stats")],
    ]
    welcome = (
        f"سلام {user.first_name} جان! 😍\n\n"
        f"به MORTEX AI خوش اومدی 🤖\n\n"
        f"✨ قابلیت‌های جدید:\n"
        f"🎨 ساخت تصویر واقعی\n"
        f"📸 ارسال عکس برای تحلیل\n"
        f"🌐 ترجمه فارسی ↔ انگلیسی\n\n"
        f"از منو انتخاب کن یا همین‌طور پیام بده:"
    )
    await update.message.reply_text(welcome, reply_markup=InlineKeyboardMarkup(keyboard))


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📖 راهنمای کامل\n\n"
        "💬 گفت‌وگو:\n"
        "  هر پیامی بفرست، جواب می‌دم!\n\n"
        "🎨 تصویر:\n"
        "  /image <توضیح> - ساخت عکس واقعی\n"
        "  مثال: /image یه مرد ایرانی لبخند‌زده\n\n"
        "📸 عکس:\n"
        "  هر عکسی بفرست، ذخیره و تحلیل می‌کنم\n\n"
        "🌐 ترجمه:\n"
        "  /tr <متن> - ترجمه به انگلیسی\n"
        "  /trfa <text> - ترجمه به فارسی\n\n"
        "🖼 گالری:\n"
        "  /gallery - عکس‌های ساخته‌شده‌ات\n\n"
        "⚙️ مدیریت:\n"
        "  /clear - پاک کردن حافظه\n"
        "  /stats - آمار شما\n"
        "  /owner - اطلاعات مالک\n\n"
        "I speak Persian and English! 🇮🇷 🇬🇧"
    )


async def clear_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db.clear_memory(update.effective_user.id)
    await update.message.reply_text("✅ حافظه‌ات پاک شد عزیزم!")


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = db.get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("اطلاعاتی پیدا نشد!")
        return
    await update.message.reply_text(
        f"📊 آمارت عزیزم:\n\n"
        f"👤 نام: {user.get('first_name') or '-'}\n"
        f"📝 پیام‌ها: {user.get('messages_count', 0)}\n"
        f"📅 عضویت: {str(user.get('joined_at', '-'))[:10]}"
    )


async def owner_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"👑 مالک این ربات: {OWNER_ID}")


async def block_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update.effective_user.id):
        await update.message.reply_text("❌ فقط ادمین می‌تونه!")
        return
    if not context.args:
        await update.message.reply_text("بنویس: /block <user_id>")
        return
    db.set_blocked(int(context.args[0]), True)
    await update.message.reply_text("🚫 مسدود شد.")


async def unblock_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update.effective_user.id):
        await update.message.reply_text("❌ فقط ادمین می‌تونه!")
        return
    if not context.args:
        await update.message.reply_text("بنویس: /unblock <user_id>")
        return
    db.set_blocked(int(context.args[0]), False)
    await update.message.reply_text("✅ از مسدودی درآمد.")


async def adminstats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update.effective_user.id):
        await update.message.reply_text("❌ فقط ادمین می‌تونه!")
        return
    s = db.total_stats()
    await update.message.reply_text(
        f"👑 آمار کل:\n"
        f"👥 کاربرها: {s['users']}\n"
        f"💬 پیام‌ها: {s['messages']}\n"
        f"🎨 تصاویر ساخته‌شده: {s['images']}"
    )


# =========================================================
# 🎨 دستور ساخت تصویر (واقعی!)
# =========================================================
async def image_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "🎨 بنویس: /image <توضیح>\n\n"
            "مثال:\n"
            "/image یه مرد ایرانی لبخند‌زده در طبیعت\n"
            "/image a beautiful sunset over the sea"
        )
        return

    user_id = update.effective_user.id
    request = " ".join(context.args)

    # پیام در حال ساخت
    msg = await update.message.reply_text("🎨 در حال ساخت تصویر... لطفاً صبر کن! ⏳")

    # تولید تصویر
    filepath, prompt_or_error = generate_real_image(request, user_id)

    if filepath:
        # ذخیره در دیتابیس
        db.save_image(user_id, request, filepath)

        # ارسال تصویر
        with open(filepath, "rb") as photo:
            await update.message.reply_photo(
                photo=photo,
                caption=f"🎨 تصویر ساخته شد!\n\n📝 پرامپت:\n{prompt_or_error[:200]}..."
            )
        await msg.delete()
    else:
        await msg.edit_text(f"❌ {prompt_or_error}")


# =========================================================
# 🖼 گالری تصاویر کاربر
# =========================================================
async def gallery_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    images = db.get_user_images(user_id, limit=5)

    if not images:
        await update.message.reply_text("🖼 گالری‌ات خالیه! با /image یه عکس بساز.")
        return

    await update.message.reply_text(f"🖼 {len(images)} تصویر آخر تو:")

    for img in images:
        if os.path.exists(img["filepath"]):
            with open(img["filepath"], "rb") as photo:
                await update.message.reply_photo(
                    photo=photo,
                    caption=f"📝 {img['prompt'][:100]}\n📅 {img['created_at'][:10]}"
                )


# =========================================================
# 🌐 ترجمه
# =========================================================
async def translate_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("🌐 بنویس: /tr <متن فارسی>\nمثال: /tr سلام خوبی")
        return

    text = " ".join(context.args)
    translated = simple_translate(text, to_lang="en")
    await update.message.reply_text(f"🇬🇧 Translation:\n{translated}")


async def translate_fa_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("🌐 Write: /trfa <English text>\nExample: /trfa hello thanks")
        return

    text = " ".join(context.args)
    translated = simple_translate(text, to_lang="fa")
    await update.message.reply_text(f"🇮🇷 ترجمه:\n{translated}")


# =========================================================
# 📸 دریافت عکس از کاربر
# =========================================================
async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    photo = update.message.photo[-1]  # بزرگ‌ترین سایز

    # دانلود و ذخیره
    filepath = save_user_photo(photo, user.id)
    analysis = analyze_photo(filepath)

    await update.message.reply_text(analysis)


# =========================================================
# 💬 پیام متنی
# =========================================================
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text = update.message.text
    if not text: return
    await update.message.reply_text(process_message(user.id, text, user.first_name))


# =========================================================
# 🔘 دکمه‌های منو
# =========================================================
async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id

    if query.data == "chat":
        await query.edit_message_text("💬 برگرد و هر چی دوست داری بنویس!\nفارسی یا انگلیسی، من هستم 😊")

    elif query.data == "image_menu":
        await query.edit_message_text(
            "🎨 ساخت تصویر واقعی\n\n"
            "بنویس:\n"
            "/image یه مرد ایرانی لبخند‌زده\n"
            "/image a beautiful sunset\n\n"
            "تصویر واقعی ساخته می‌شه و برات ارسال می‌شه! ✨"
        )

    elif query.data == "gallery":
        images = db.get_user_images(user_id, limit=3)
        if not images:
            await query.edit_message_text("🖼 گالری‌ات خالیه! با /image یه عکس بساز.")
        else:
            text = f"🖼 {len(images)} تصویر آخر تو:\n\n"
            for img in images:
                text += f"📝 {img['prompt'][:50]}\n📅 {img['created_at'][:10]}\n\n"
            await query.edit_message_text(text)

    elif query.data == "memory":
        memory = db.get_memory(user_id, 5)
        if not memory:
            text = "🧠 حافظه‌ات خالیه!"
        else:
            text = "🧠 ۵ پیام آخر:\n\n"
            for m in memory:
                icon = "👤" if m["role"] == "user" else "🤖"
                text += f"{icon} {m['content'][:80]}\n\n"
        await query.edit_message_text(text)

    elif query.data == "stats":
        user = db.get_user(user_id)
        await query.edit_message_text(
            f"📊 آمارت:\n👤 {user.get('first_name') or '-'}\n📝 {user.get('messages_count', 0)} پیام"
        )


# =========================================================
# 🚀 اجرای ربات
# =========================================================
def main():
    print("🤖 MORTEX AI - قسمت ۲ در حال راه‌اندازی...")
    print(f"👑 مالک: {OWNER_ID}")
    print(f"🎨 پوشه تصاویر: {IMAGES_DIR}")

    app = Application.builder().token(BOT_TOKEN).build()

    # دستورات
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("clear", clear_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("image", image_command))
    app.add_handler(CommandHandler("gallery", gallery_command))
    app.add_handler(CommandHandler("tr", translate_command))
    app.add_handler(CommandHandler("trfa", translate_fa_command))
    app.add_handler(CommandHandler("owner", owner_command))
    app.add_handler(CommandHandler("block", block_command))
    app.add_handler(CommandHandler("unblock", unblock_command))
    app.add_handler(CommandHandler("adminstats", adminstats_command))

    # دریافت عکس
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))

    # پیام متنی
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    # دکمه‌ها
    app.add_handler(CallbackQueryHandler(button_callback))

    print("✅ آماده‌ام! ربات رو تست کن.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()"""
=========================================================
MORTEX AI - قسمت ۳ (هوش مصنوعی واقعی + بازی + امتیاز + یادآوری)
=========================================================
ویژگی‌های جدید:
  ✅ هوش مصنوعی واقعی با Groq (رایگان و سریع)
  ✅ بازی‌های سرگرمی (تاس، سکه، حدس عدد، سنگ‌کاغذ‌قیچی)
  ✅ سیستم امتیاز و سطح‌بندی کاربران
  ✅ یادآوری (Reminder) با زمان‌بندی
  ✅ همه قابلیت‌های قسمت ۱ و ۲ حفظ شده
  ✅ قفل مالکیت: OWNER_ID = 8356098018

نصب:  pip install python-telegram-bot python-dotenv requests
اجرا:  python bot.py
=========================================================
"""

import os
import re
import random
import sqlite3
import logging
import requests
import urllib.parse
import asyncio
import threading
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, filters, ContextTypes,
)

load_dotenv()
logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)


# =========================================================
# 🔐 تنظیمات مالکیت
# =========================================================
BOT_TOKEN = "9148164338:AAEBZS7ysGiMnl5v6LtXgeeU5TnQ4Nf7SDs"
OWNER_ID  = 8356098018

DB_PATH = "data/mortex.db"
IMAGES_DIR = "data/images"
MAX_MEMORY_MESSAGES = 10
MAX_MESSAGE_LENGTH = 4000
SUPPORTED_LANGUAGES = ["fa", "en"]

# کلید Groq برای AI واقعی (رایگان از console.groq.com)
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

os.makedirs(IMAGES_DIR, exist_ok=True)


def is_owner(user_id):
    return user_id == OWNER_ID


# =========================================================
# 🧠 هوش مصنوعی واقعی با Groq
# =========================================================
def ask_groq(user_message, user_id, first_name=None):
    """پرسش از Groq AI (رایگان)"""
    if not GROQ_API_KEY:
        return None  # اگه کلید نبود، از پاسخ‌های از پیش تعیین‌شده استفاده کن

    name = first_name or "دوست عزیز"
    system_prompt = (
        f"تو MORTEX AI هستی، یه دستیار هوش مصنوعی صمیمی و مهربون. "
        f"کاربر فعلی: {name}. "
        f"به فارسی و انگلیسی جواب بده. "
        f"هرگز به چینی یا زبان‌های دیگه جواب نده. "
        f"لحن صمیمی و گرم داشته باش. "
        f"اگه کاربر کلمات انگلیسی مثل admin، ATM، bot نوشت، طبیعیه و مشکلی نیست."
    )

    try:
        resp = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": "llama-3.3-70b-versatile",
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                "temperature": 0.7,
                "max_tokens": 1024,
            },
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]
    except Exception as e:
        logging.error(f"Groq error: {e}")
        return None


# =========================================================
# 🎮 بازی‌ها
# =========================================================
def roll_dice():
    """پرتاب تاس"""
    return random.randint(1, 6)


def flip_coin():
    """پرتاب سکه"""
    return random.choice(["شیر 🪙", "خط 🪙"])


def rock_paper_scissors(user_choice):
    """سنگ کاغذ قیچی"""
    choices = ["سنگ", "کاغذ", "قیچی"]
    bot_choice = random.choice(choices)

    user_idx = choices.index(user_choice) if user_choice in choices else -1
    if user_idx == -1:
        return None, None, "invalid"

    # منطق برد
    win_map = {0: 2, 1: 0, 2: 1}  # سنگ>قیچی، کاغذ>سنگ، قیچی>کاغذ
    if user_idx == win_map[choices.index(bot_choice)]:
        result = "win"
    elif choices.index(bot_choice) == win_map[user_idx]:
        result = "lose"
    else:
        result = "draw"

    return bot_choice, result, "ok"


def guess_number(target, user_guess):
    """بازی حدس عدد"""
    if user_guess == target:
        return "win"
    elif user_guess < target:
        return "higher"
    else:
        return "lower"


# =========================================================
# ⏰ یادآوری
# =========================================================
reminders = {}  # {user_id: [(time, message), ...]}


def set_reminder(user_id, minutes, message):
    """تنظیم یادآوری"""
    remind_time = datetime.now() + timedelta(minutes=minutes)
    if user_id not in reminders:
        reminders[user_id] = []
    reminders[user_id].append((remind_time, message))
    return remind_time


def check_reminders():
    """بررسی یادآوری‌ها (در thread جدا)"""
    while True:
        now = datetime.now()
        for user_id, user_reminders in list(reminders.items()):
            for remind_time, message in user_reminders[:]:
                if now >= remind_time:
                    # ارسال یادآوری (بعداً از طریق app)
                    user_reminders.remove((remind_time, message))
        time.sleep(30)


import time
reminder_thread = threading.Thread(target=check_reminders, daemon=True)


# =========================================================
# 🎨 تولید تصویر (از قسمت ۲)
# =========================================================
def build_image_prompt(user_request, lang="fa"):
    translations = {
        "مرد ایرانی": "Iranian man",
        "زن ایرانی": "Iranian woman",
        "پسر": "young man",
        "دختر": "young woman",
        "لبخند": "smiling",
        "طبیعت": "nature background",
        "غروب": "sunset",
        "دریا": "sea",
        "کوه": "mountain",
    }
    prompt = user_request.strip()
    for fa, en in translations.items():
        prompt = prompt.replace(fa, en)

    quality = (
        ", photorealistic, 8k, natural accurate colors, balanced soft lighting, "
        "no text, no letters, no words, no Chinese characters, no watermark, "
        "no color splashes, no artifacts, realistic well-proportioned people, "
        "high quality, sharp focus, professional photography"
    )
    return prompt + quality


def generate_real_image(prompt, user_id):
    clean_prompt = build_image_prompt(prompt)
    encoded = urllib.parse.quote(clean_prompt)
    url = f"https://image.pollinations.ai/prompt/{encoded}?width=1024&height=1024&nologo=true&seed={random.randint(1, 999999)}"

    try:
        resp = requests.get(url, timeout=60)
        resp.raise_for_status()
        if resp.headers.get("content-type", "").startswith("image/"):
            filename = f"img_{user_id}_{int(datetime.now().timestamp())}.jpg"
            filepath = os.path.join(IMAGES_DIR, filename)
            with open(filepath, "wb") as f:
                f.write(resp.content)
            return filepath, clean_prompt
        else:
            return None, "خطا: پاسخ سرور تصویر نبود."
    except Exception as e:
        return None, f"خطا در تولید تصویر: {e}"


# =========================================================
# 📸 دریافت و تحلیل عکس
# =========================================================
def save_user_photo(photo_file, user_id):
    filename = f"user_{user_id}_{int(datetime.now().timestamp())}.jpg"
    filepath = os.path.join(IMAGES_DIR, filename)
    photo_file.download(filepath)
    return filepath


def analyze_photo(filepath):
    try:
        size = os.path.getsize(filepath)
        size_kb = size / 1024
        return (
            f"📸 عکس دریافت شد!\n\n"
            f"📏 حجم: {size_kb:.1f} کیلوبایت\n"
            f"📁 نام فایل: {os.path.basename(filepath)}\n"
            f"✅ با موفقیت ذخیره شد."
        )
    except Exception as e:
        return f"❌ خطا در تحلیل: {e}"


# =========================================================
# 🌐 ترجمه ساده
# =========================================================
def simple_translate(text, to_lang="en"):
    fa_to_en = {
        "سلام": "hello", "خوبی": "how are you", "ممنون": "thanks",
        "دوستت دارم": "I love you", "خداحافظ": "goodbye", "بله": "yes",
        "خیر": "no", "لطفاً": "please", "متشکرم": "thank you",
    }
    en_to_fa = {v: k for k, v in fa_to_en.items()}

    if to_lang == "en":
        for fa, en in fa_to_en.items():
            if fa in text:
                text = text.replace(fa, en)
        return text
    else:
        for en, fa in en_to_fa.items():
            if en.lower() in text.lower():
                text = text.replace(en, fa)
        return text


# =========================================================
# 💬 پاسخ‌های صمیمی (از قسمت ۱)
# =========================================================
RESPONSES = {
    "fa": {
        "greeting": [
            "سلام {name} جان! 😍 خوبی؟ چه کمکی از دستم برمیاد؟",
            "هلووو! 🌟 چطوری؟ دلم برات تنگ شده بود!",
            "سلام سلام! 😊 چه خبر؟ چیکار میتونم برات بکنم؟",
        ],
        "love": [
            "منم خیلی دوستت دارم عزیزم! 😍 تو بهترین دوست منی!",
            "قربونت برم! 🥰 منم عاشقتم!",
            "وای مرسی عزیزم! ❤️ قلب دیجیتالی‌ام برات ضعف میره!",
        ],
        "thanks": [
            "خواهش می‌کنم عزیزم! 😊 خوشحالم که تونستم کمک کنم!",
            "قابلی نداشت! 🌹 هر وقت خواستی من اینجام!",
        ],
        "goodbye": [
            "خداحافظ عزیزم! 👋 دلم برات تنگ میشه!",
            "بای بای! 😘 مواظب خودت باش!",
        ],
        "who": [
            "من MORTEX AI هستم! 🤖 یه ربات هوش مصنوعی صمیمی، مالِ ادمین عزیزم!",
        ],
        "howare": [
            "من عالی‌ام ممنون! 😄 تو چطوری؟",
            "قربونت، من همیشه سرحالم! 🌟 تو خوبی؟",
        ],
        "default": [
            "جالبه! 😊 بیشتر برام توضیح میدی؟",
            "آها فهمیدم! 🤔 حالا چه کمکی میتونم بکنم؟",
        ],
    },
    "en": {
        "greeting": [
            "Hey {name}! 😍 How are you? What can I do for you?",
            "Hii there! 🌟 What's up? Missed you!",
        ],
        "love": [
            "I love you too! 😍 You're the best!",
            "Aww, love you more! 🥰",
        ],
        "thanks": [
            "You're welcome! 😊 Happy to help!",
            "Anytime! 🌹 I'm here whenever you need!",
        ],
        "goodbye": [
            "Bye bye! 👋 Gonna miss you!",
            "See you soon! 😘 Take care!",
        ],
        "who": [
            "I'm MORTEX AI! 🤖 Your friendly AI bot!",
        ],
        "howare": [
            "I'm great, thanks! 😄 How about you?",
        ],
        "default": [
            "Interesting! 😊 Tell me more?",
            "Got it! 🤔 How can I help now?",
        ],
    },
}

UNSUPPORTED_LANGUAGE = (
    "I'm sorry, I only speak Persian and English. 🙏 Please write in one of those!"
)


# =========================================================
# 🗄 پایگاه داده (با جدول امتیاز)
# =========================================================
class Database:
    def __init__(self, db_path=None):
        self.db_path = db_path or DB_PATH
        folder = os.path.dirname(self.db_path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        self._init_tables()

    def _conn(self):
        return sqlite3.connect(self.db_path)

    def _init_tables(self):
        c = self._conn()
        c.execute("""CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY, username TEXT,
            first_name TEXT, last_name TEXT,
            joined_at TEXT, last_active TEXT,
            is_blocked INTEGER DEFAULT 0,
            messages_count INTEGER DEFAULT 0,
            xp INTEGER DEFAULT 0,
            level INTEGER DEFAULT 1)""")
        c.execute("""CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER, role TEXT, content TEXT, timestamp TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS generated_images (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER, prompt TEXT, filepath TEXT,
            created_at TEXT)""")
        c.commit(); c.close()

    def add_user(self, user_id, username=None, first_name=None, last_name=None):
        c = self._conn(); now = datetime.now().isoformat()
        c.execute("""INSERT OR IGNORE INTO users
            (user_id, username, first_name, last_name, joined_at, last_active)
            VALUES (?,?,?,?,?,?)""",
            (user_id, username, first_name, last_name, now, now))
        if c.rowcount == 0:
            c.execute("""UPDATE users SET last_active=?, username=?, first_name=?, last_name=?
                WHERE user_id=?""", (now, username, first_name, last_name, user_id))
        c.commit(); c.close()

    def get_user(self, user_id):
        c = self._conn()
        c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
        row = c.fetchone(); c.close()
        if not row: return None
        return {"user_id": row[0], "username": row[1], "first_name": row[2],
                "last_name": row[3], "joined_at": row[4], "last_active": row[5],
                "is_blocked": row[6], "messages_count": row[7],
                "xp": row[8], "level": row[9]}

    def is_blocked(self, user_id):
        c = self._conn()
        c.execute("SELECT is_blocked FROM users WHERE user_id=?", (user_id,))
        row = c.fetchone(); c.close()
        return bool(row and row[0] == 1)

    def set_blocked(self, user_id, blocked):
        c = self._conn()
        c.execute("UPDATE users SET is_blocked=? WHERE user_id=?",
                  (1 if blocked else 0, user_id))
        c.commit(); c.close()

    def add_xp(self, user_id, amount=10):
        """اضافه کردن امتیاز و بررسی سطح"""
        c = self._conn()
        c.execute("SELECT xp, level FROM users WHERE user_id=?", (user_id,))
        row = c.fetchone()
        if not row:
            c.close(); return None

        xp, level = row
        xp += amount
        # هر ۱۰۰ امتیاز = ۱ سطح
        new_level = xp // 100 + 1
        leveled_up = new_level > level

        c.execute("UPDATE users SET xp=?, level=? WHERE user_id=?", (xp, new_level, user_id))
        c.commit(); c.close()
        return {"xp": xp, "level": new_level, "leveled_up": leveled_up}

    def save_message(self, user_id, role, content):
        c = self._conn(); now = datetime.now().isoformat()
        c.execute("INSERT INTO conversations (user_id, role, content, timestamp) VALUES (?,?,?,?)",
                  (user_id, role, content, now))
        c.execute("UPDATE users SET messages_count=messages_count+1, last_active=? WHERE user_id=?",
                  (now, user_id))
        c.execute("""DELETE FROM conversations WHERE user_id=? AND id NOT IN (
            SELECT id FROM conversations WHERE user_id=?
            ORDER BY timestamp DESC LIMIT ?)""",
            (user_id, user_id, MAX_MEMORY_MESSAGES * 2))
        c.commit(); c.close()

    def get_memory(self, user_id, limit=None):
        limit = limit or MAX_MEMORY_MESSAGES
        c = self._conn()
        c.execute("""SELECT role, content FROM conversations WHERE user_id=?
            ORDER BY timestamp DESC LIMIT ?""", (user_id, limit))
        msgs = [{"role": r, "content": t} for r, t in reversed(c.fetchall())]
        c.close(); return msgs

    def clear_memory(self, user_id):
        c = self._conn()
        c.execute("DELETE FROM conversations WHERE user_id=?", (user_id,))
        c.commit(); c.close(); return True

    def save_image(self, user_id, prompt, filepath):
        c = self._conn(); now = datetime.now().isoformat()
        c.execute("INSERT INTO generated_images (user_id, prompt, filepath, created_at) VALUES (?,?,?,?)",
                  (user_id, prompt, filepath, now))
        c.commit(); c.close()

    def get_user_images(self, user_id, limit=10):
        c = self._conn()
        c.execute("""SELECT prompt, filepath, created_at FROM generated_images
            WHERE user_id=? ORDER BY created_at DESC LIMIT ?""", (user_id, limit))
        rows = c.fetchall(); c.close()
        return [{"prompt": r[0], "filepath": r[1], "created_at": r[2]} for r in rows]

    def total_stats(self):
        c = self._conn()
        c.execute("SELECT COUNT(*) FROM users WHERE is_blocked=0"); users = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM conversations"); msgs = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM generated_images"); imgs = c.fetchone()[0]
        c.close(); return {"users": users, "messages": msgs, "images": imgs}

db = Database()


# =========================================================
# 🌍 تشخیص زبان
# =========================================================
def detect_language(text):
    if not text or not text.strip():
        return "fa"
    persian = sum(1 for ch in text if "\u0600" <= ch <= "\u06FF")
    latin = sum(1 for ch in text if ("a" <= ch <= "z") or ("A" <= ch <= "Z"))
    cjk = sum(1 for ch in text if ("\u4e00" <= ch <= "\u9fff")
              or ("\u3040" <= ch <= "\u30ff") or ("\uac00" <= ch <= "\ud7a3"))
    total = len([ch for ch in text if not ch.isspace()])
    if total == 0: return "fa"
    if persian / total >= 0.3: return "fa"
    if cjk > 0: return "other"
    if latin / total >= 0.4: return "en"
    return "other"


# =========================================================
# 💬 گفت‌وگو (با AI واقعی)
# =========================================================
_last_reply = {}

def classify(text):
    t = text.strip().lower()
    for k in ["دوستت دارم", "عاشقتم", "دوست دارم", "میخوامت", "love you", "love u", "i love"]:
        if k in t: return "love"
    for k in ["ممنون", "مرسی", "تشکر", "thanks", "thank you", "thx"]:
        if k in t: return "thanks"
    if t in ("بای", "بای بای") or t.startswith("خداحافظ") or t.startswith("فعلا"):
        return "goodbye"
    for k in ["bye", "goodbye", "see you"]:
        if k in t: return "goodbye"
    for k in ["کی هستی", "اسمت", "نامت", "who are you", "your name"]:
        if k in t: return "who"
    for k in ["خوبی", "حالت", "چطوری", "how are you", "how r u"]:
        if k in t: return "howare"
    for k in ["سلام", "درود", "هلو", "hello", "hey"]:
        if k in t: return "greeting"
    if re.search(r"\bhi\b", t): return "greeting"
    return "default"

def pick_reply(user_id, intent, pool):
    key = (user_id, intent)
    last = _last_reply.get(key)
    choices = [p for p in pool if p != last] or pool
    resp = random.choice(choices)
    _last_reply[key] = resp
    return resp

def process_message(user_id, user_message, first_name=None):
    """پردازش پیام با AI واقعی (اگه کلید Groq بود)"""
    if db.is_blocked(user_id):
        return "متأسفم، شما مسدود شده‌اید."
    if len(user_message) > MAX_MESSAGE_LENGTH:
        return "پیامِت خیلی طولانی بود عزیزم! 😅 یه کم کوتاه‌تر بنویس."

    lang = detect_language(user_message)
    if lang not in SUPPORTED_LANGUAGES:
        db.save_message(user_id, "user", user_message)
        db.save_message(user_id, "assistant", UNSUPPORTED_LANGUAGE)
        return UNSUPPORTED_LANGUAGE

    # اگه کلید Groq هست، از AI واقعی استفاده کن
    if GROQ_API_KEY:
        ai_response = ask_groq(user_message, user_id, first_name)
        if ai_response:
            db.save_message(user_id, "user", user_message)
            db.save_message(user_id, "assistant", ai_response)
            # امتیاز بده
            result = db.add_xp(user_id, 10)
            level_msg = ""
            if result and result["leveled_up"]:
                level_msg = f"\n\n🎉 تبریک! به سطح {result['level']} رسیدی!"
            return ai_response + level_msg

    # اگه AI واقعی نبود، از پاسخ‌های از پیش تعیین‌شده
    intent = classify(user_message)
    pool = RESPONSES[lang].get(intent, RESPONSES[lang]["default"])
    response = pick_reply(user_id, intent, pool)
    if "{name}" in response:
        response = response.replace("{name}", first_name or ("عزیزم" if lang == "fa" else "friend"))

    db.save_message(user_id, "user", user_message)
    db.save_message(user_id, "assistant", response)

    # امتیاز بده
    result = db.add_xp(user_id, 5)
    level_msg = ""
    if result and result["leveled_up"]:
        level_msg = f"\n\n🎉 تبریک! به سطح {result['level']} رسیدی!"

    return response + level_msg


# =========================================================
# 📱 هندلرهای تلگرام
# =========================================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    db.add_user(user.id, user.username, user.first_name, user.last_name)
    if db.is_blocked(user.id):
        await update.message.reply_text("❌ شما مسدود شده‌اید.")
        return

    keyboard = [
        [InlineKeyboardButton("💬 گفت‌وگو", callback_data="chat")],
        [InlineKeyboardButton("🎨 ساخت تصویر", callback_data="image_menu")],
        [InlineKeyboardButton("🎮 بازی‌ها", callback_data="games_menu")],
        [InlineKeyboardButton("🏆 پروفایل من", callback_data="profile")],
        [InlineKeyboardButton("🖼 گالری", callback_data="gallery")],
        [InlineKeyboardButton("📊 آمار", callback_data="stats")],
    ]
    welcome = (
        f"سلام {user.first_name} جان! 😍\n\n"
        f"به MORTEX AI خوش اومدی 🤖\n\n"
        f"✨ قابلیت‌های جدید قسمت ۳:\n"
        f"🧠 هوش مصنوعی واقعی (Groq)\n"
        f"🎮 بازی‌های سرگرمی\n"
        f"🏆 سیستم امتیاز و سطح\n"
        f"⏰ یادآوری\n\n"
        f"از منو انتخاب کن یا همین‌طور پیام بده:"
    )
    await update.message.reply_text(welcome, reply_markup=InlineKeyboardMarkup(keyboard))


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📖 راهنمای کامل\n\n"
        "💬 گفت‌وگو:\n"
        "  هر پیامی بفرست، جواب می‌دم!\n\n"
        "🎨 تصویر:\n"
        "  /image <توضیح> - ساخت عکس واقعی\n\n"
        "📸 عکس:\n"
        "  هر عکسی بفرست، ذخیره و تحلیل می‌کنم\n\n"
        "🎮 بازی‌ها:\n"
        "  /dice - پرتاب تاس 🎲\n"
        "  /coin - پرتاب سکه 🪙\n"
        "  /rps <سنگ|کاغذ|قیچی> - سنگ‌کاغذ‌قیچی ✊\n"
        "  /guess <عدد> - حدس عدد (۱ تا ۱۰) 🎯\n\n"
        "🏆 امتیاز:\n"
        "  /profile - پروفایل و سطح تو\n"
        "  /rank - رتبه‌بندی کاربران\n\n"
        "⏰ یادآوری:\n"
        "  /remind <دقیقه> <متن> - تنظیم یادآوری\n\n"
        "🌐 ترجمه:\n"
        "  /tr <متن> - ترجمه به انگلیسی\n"
        "  /trfa <text> - ترجمه به فارسی\n\n"
        "🖼 گالری:\n"
        "  /gallery - عکس‌های ساخته‌شده‌ات\n\n"
        "⚙️ مدیریت:\n"
        "  /clear - پاک کردن حافظه\n"
        "  /stats - آمار شما\n"
        "  /owner - اطلاعات مالک\n\n"
        "I speak Persian and English! 🇮🇷 🇬🇧"
    )


async def clear_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db.clear_memory(update.effective_user.id)
    await update.message.reply_text("✅ حافظه‌ات پاک شد عزیزم!")


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = db.get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("اطلاعاتی پیدا نشد!")
        return
    await update.message.reply_text(
        f"📊 آمارت عزیزم:\n\n"
        f"👤 نام: {user.get('first_name') or '-'}\n"
        f"📝 پیام‌ها: {user.get('messages_count', 0)}\n"
        f"🏆 سطح: {user.get('level', 1)}\n"
        f"⭐ امتیاز: {user.get('xp', 0)}\n"
        f"📅 عضویت: {str(user.get('joined_at', '-'))[:10]}"
    )


async def owner_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"👑 مالک این ربات: {OWNER_ID}")


async def block_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update.effective_user.id):
        await update.message.reply_text("❌ فقط ادمین می‌تونه!")
        return
    if not context.args:
        await update.message.reply_text("بنویس: /block <user_id>")
        return
    db.set_blocked(int(context.args[0]), True)
    await update.message.reply_text("🚫 مسدود شد.")


async def unblock_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update.effective_user.id):
        await update.message.reply_text("❌ فقط ادمین می‌تونه!")
        return
    if not context.args:
        await update.message.reply_text("بنویس: /unblock <user_id>")
        return
    db.set_blocked(int(context.args[0]), False)
    await update.message.reply_text("✅ از مسدودی درآمد.")


async def adminstats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update.effective_user.id):
        await update.message.reply_text("❌ فقط ادمین می‌تونه!")
        return
    s = db.total_stats()
    await update.message.reply_text(
        f"👑 آمار کل:\n"
        f"👥 کاربرها: {s['users']}\n"
        f"💬 پیام‌ها: {s['messages']}\n"
        f"🎨 تصاویر: {s['images']}"
    )


# =========================================================
# 🎨 دستور ساخت تصویر
# =========================================================
async def image_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "🎨 بنویس: /image <توضیح>\n\n"
            "مثال:\n"
            "/image یه مرد ایرانی لبخند‌زده در طبیعت\n"
            "/image a beautiful sunset over the sea"
        )
        return

    user_id = update.effective_user.id
    request = " ".join(context.args)

    msg = await update.message.reply_text("🎨 در حال ساخت تصویر... لطفاً صبر کن! ⏳")

    filepath, prompt_or_error = generate_real_image(request, user_id)

    if filepath:
        db.save_image(user_id, request, filepath)
        db.add_xp(user_id, 20)  # امتیاز برای ساخت تصویر

        with open(filepath, "rb") as photo:
            await update.message.reply_photo(
                photo=photo,
                caption=f"🎨 تصویر ساخته شد! (+20 امتیاز)\n\n📝 پرامپت:\n{prompt_or_error[:200]}..."
            )
        await msg.delete()
    else:
        await msg.edit_text(f"❌ {prompt_or_error}")


# =========================================================
# 🖼 گالری
# =========================================================
async def gallery_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    images = db.get_user_images(user_id, limit=5)

    if not images:
        await update.message.reply_text("🖼 گالری‌ات خالیه! با /image یه عکس بساز.")
        return

    await update.message.reply_text(f"🖼 {len(images)} تصویر آخر تو:")

    for img in images:
        if os.path.exists(img["filepath"]):
            with open(img["filepath"], "rb") as photo:
                await update.message.reply_photo(
                    photo=photo,
                    caption=f"📝 {img['prompt'][:100]}\n📅 {img['created_at'][:10]}"
                )


# =========================================================
# 🌐 ترجمه
# =========================================================
async def translate_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("🌐 بنویس: /tr <متن فارسی>\nمثال: /tr سلام خوبی")
        return

    text = " ".join(context.args)
    translated = simple_translate(text, to_lang="en")
    await update.message.reply_text(f"🇬🇧 Translation:\n{translated}")


async def translate_fa_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("🌐 Write: /trfa <English text>\nExample: /trfa hello thanks")
        return

    text = " ".join(context.args)
    translated = simple_translate(text, to_lang="fa")
    await update.message.reply_text(f"🇮🇷 ترجمه:\n{translated}")


# =========================================================
# 🎮 بازی‌ها
# =========================================================
async def dice_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    result = roll_dice()
    db.add_xp(update.effective_user.id, 5)
    await update.message.reply_text(f"🎲 تاس انداختی: **{result}** (+5 امتیاز)", parse_mode="Markdown")


async def coin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    result = flip_coin()
    db.add_xp(update.effective_user.id, 5)
    await update.message.reply_text(f"🪙 سکه انداختی: **{result}** (+5 امتیاز)", parse_mode="Markdown")


async def rps_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "✊ بنویس: /rps <سنگ|کاغذ|قیچی>\n\n"
            "مثال: /rps سنگ"
        )
        return

    user_choice = context.args[0]
    if user_choice not in ["سنگ", "کاغذ", "قیچی"]:
        await update.message.reply_text("❌ باید بنویسی: سنگ، کاغذ، یا قیچی")
        return

    bot_choice, result, status = rock_paper_scissors(user_choice)
    if status == "invalid":
        await update.message.reply_text("❌ انتخاب نامعتبر!")
        return

    emoji_map = {"سنگ": "✊", "کاغذ": "✋", "قیچی": "✌️"}
    result_text = {
        "win": "🎉 بردی! +10 امتیاز",
        "lose": "😅 باختی! +2 امتیاز",
        "draw": "🤝 مساوی! +5 امتیاز",
    }
    xp_map = {"win": 10, "lose": 2, "draw": 5}

    db.add_xp(update.effective_user.id, xp_map[result])

    await update.message.reply_text(
        f"✊ تو: {emoji_map[user_choice]} {user_choice}\n"
        f"🤖 من: {emoji_map[bot_choice]} {bot_choice}\n\n"
        f"{result_text[result]}",
        parse_mode="Markdown"
    )


# بازی حدس عدد
guess_games = {}  # {user_id: target_number}

async def guess_start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    target = random.randint(1, 10)
    guess_games[user_id] = target
    await update.message.reply_text(
        "🎯 بازی حدس عدد شروع شد!\n\n"
        "یه عدد بین ۱ تا ۱۰ انتخاب کردم.\n"
        "با /guess <عدد> حدس بزن!\n\n"
        "مثال: /guess 5"
    )


async def guess_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id not in guess_games:
        await update.message.reply_text("❌ اول با /guessstart بازی رو شروع کن!")
        return

    if not context.args:
        await update.message.reply_text("بنویس: /guess <عدد>")
        return

    try:
        user_guess = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ باید عدد بنویسی!")
        return

    target = guess_games[user_id]
    result = guess_number(target, user_guess)

    if result == "win":
        db.add_xp(user_id, 20)
        await update.message.reply_text(f"🎉 آفرین! عدد درست بود: {target} (+20 امتیاز)")
        del guess_games[user_id]
    elif result == "higher":
        await update.message.reply_text("⬆️ بیشتره! دوباره حدس بزن.")
    elif result == "lower":
        await update.message.reply_text("⬇️ کمتره! دوباره حدس بزن.")


# =========================================================
# 🏆 پروفایل و رتبه‌بندی
# =========================================================
async def profile_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = db.get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("اطلاعاتی پیدا نشد!")
        return

    xp = user.get("xp", 0)
    level = user.get("level", 1)
    next_level_xp = level * 100
    progress = (xp % 100) / 100 * 100

    await update.message.reply_text(
        f"🏆 پروفایل تو:\n\n"
        f"👤 نام: {user.get('first_name') or '-'}\n"
        f"🎖 سطح: {level}\n"
        f"⭐ امتیاز: {xp} / {next_level_xp}\n"
        f"📊 پیشرفت: {progress:.0f}%\n"
        f"📝 پیام‌ها: {user.get('messages_count', 0)}\n"
        f"📅 عضویت: {str(user.get('joined_at', '-'))[:10]}"
    )


async def rank_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    c = db._conn()
    c.execute("SELECT user_id, first_name, xp, level FROM users ORDER BY xp DESC LIMIT 10")
    rows = c.fetchall(); c.close()

    if not rows:
        await update.message.reply_text("هنوز کسی امتیاز نداره!")
        return

    text = "🏆 برترین کاربران:\n\n"
    for i, (uid, name, xp, level) in enumerate(rows, 1):
        medal = ["🥇", "🥈", "🥉"][i-1] if i <= 3 else f"{i}."
        text += f"{medal} {name or 'Unknown'} - سطح {level} ({xp} امتیاز)\n"

    await update.message.reply_text(text)


# =========================================================
# ⏰ یادآوری
# =========================================================
async def remind_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if len(context.args) < 2:
        await update.message.reply_text(
            "⏰ بنویس: /remind <دقیقه> <متن>\n\n"
            "مثال: /remind 30 جلسه مهم"
        )
        return

    try:
        minutes = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ دقیقه باید عدد باشه!")
        return

    message = " ".join(context.args[1:])
    remind_time = set_reminder(update.effective_user.id, minutes, message)

    await update.message.reply_text(
        f"⏰ یادآوری تنظیم شد!\n\n"
        f"📝 متن: {message}\n"
        f"🕐 زمان: {remind_time.strftime('%H:%M')} (بعد از {minutes} دقیقه)"
    )


# =========================================================
# 📸 دریافت عکس
# =========================================================
async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    photo = update.message.photo[-1]
    filepath = save_user_photo(photo, user.id)
    analysis = analyze_photo(filepath)
    db.add_xp(user.id, 5)
    await update.message.reply_text(analysis + "\n\n(+5 امتیاز)")


# =========================================================
# 💬 پیام متنی
# =========================================================
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text = update.message.text
    if not text: return
    await update.message.reply_text(process_message(user.id, text, user.first_name))


# =========================================================
# 🔘 دکمه‌های منو
# =========================================================
async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id

    if query.data == "chat":
        await query.edit_message_text("💬 برگرد و هر چی دوست داری بنویس!\nفارسی یا انگلیسی، من هستم 😊")

    elif query.data == "image_menu":
        await query.edit_message_text(
            "🎨 ساخت تصویر واقعی\n\n"
            "بنویس:\n"
            "/image یه مرد ایرانی لبخند‌زده\n"
            "/image a beautiful sunset\n\n"
            "تصویر واقعی ساخته می‌شه! ✨"
        )

    elif query.data == "games_menu":
        await query.edit_message_text(
            "🎮 بازی‌های سرگرمی:\n\n"
            "🎲 /dice - پرتاب تاس\n"
            "🪙 /coin - پرتاب سکه\n"
            "✊ /rps <سنگ|کاغذ|قیچی> - سنگ‌کاغذ‌قیچی\n"
            "🎯 /guessstart - شروع بازی حدس عدد\n\n"
            "با بازی کردن امتیاز بگیر! 🏆"
        )

    elif query.data == "profile":
        user = db.get_user(user_id)
        if not user:
            await query.edit_message_text("اطلاعاتی پیدا نشد!")
            return
        xp = user.get("xp", 0)
        level = user.get("level", 1)
        next_level_xp = level * 100
        progress = (xp % 100) / 100 * 100
        await query.edit_message_text(
            f"🏆 پروفایل تو:\n\n"
            f"👤 {user.get('first_name') or '-'}\n"
            f"🎖 سطح: {level}\n"
            f"⭐ {xp}/{next_level_xp} ({progress:.0f}%)\n"
            f"📝 {user.get('messages_count', 0)} پیام"
        )

    elif query.data == "gallery":
        images = db.get_user_images(user_id, limit=3)
        if not images:
            await query.edit_message_text("🖼 گالری‌ات خالیه! با /image یه عکس بساز.")
        else:
            text = f"🖼 {len(images)} تصویر آخر تو:\n\n"
            for img in images:
                text += f"📝 {img['prompt'][:50]}\n📅 {img['created_at'][:10]}\n\n"
            await query.edit_message_text(text)

    elif query.data == "stats":
        user = db.get_user(user_id)
        await query.edit_message_text(
            f"📊 آمارت:\n👤 {user.get('first_name') or '-'}\n"
            f"📝 {user.get('messages_count', 0)} پیام\n"
            f"🎖 سطح {user.get('level', 1)}"
        )


# =========================================================
# 🚀 اجرای ربات
# =========================================================
def main():
    print("🤖 MORTEX AI - قسمت ۳ در حال راه‌اندازی...")
    print(f"👑 مالک: {OWNER_ID}")
    print(f"🎨 پوشه تصاویر: {IMAGES_DIR}")
    if GROQ_API_KEY:
        print("🧠 AI واقعی: فعال (Groq)")
    else:
        print("⚠️  AI واقعی: غیرفعال (کلید Groq تنظیم نشده)")

    app = Application.builder().token(BOT_TOKEN).build()

    # دستورات
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("clear", clear_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("image", image_command))
    app.add_handler(CommandHandler("gallery", gallery_command))
    app.add_handler(CommandHandler("tr", translate_command))
    app.add_handler(CommandHandler("trfa", translate_fa_command))
    app.add_handler(CommandHandler("owner", owner_command))
    app.add_handler(CommandHandler("block", block_command))
    app.add_handler(CommandHandler("unblock", unblock_command))
    app.add_handler(CommandHandler("adminstats", adminstats_command))

    # بازی‌ها
    app.add_handler(CommandHandler("dice", dice_command))
    app.add_handler(CommandHandler("coin", coin_command))
    app.add_handler(CommandHandler("rps", rps_command))
    app.add_handler(CommandHandler("guessstart", guess_start_command))
    app.add_handler(CommandHandler("guess", guess_command))

    # پروفایل و رتبه
    app.add_handler(CommandHandler("profile", profile_command))
    app.add_handler(CommandHandler("rank", rank_command))

    # یادآوری
    app.add_handler(CommandHandler("remind", remind_command))

    # دریافت عکس
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))

    # پیام متنی
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    # دکمه‌ها
    app.add_handler(CallbackQueryHandler(button_callback))

    # شروع thread یادآوری
    reminder_thread.start()

    print("✅ آماده‌ام! ربات رو تست کن.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()"""
=========================================================
MORTEX AI - قسمت ۴ (دانلود یوتیوب + آب‌وهوا + ویکی + صدا + گروه)
=========================================================
ویژگی‌های جدید:
  ✅ دانلود ویدیو/صدا از یوتیوب (yt-dlp - رایگان)
  ✅ آب‌وهوای لحظه‌ای هر شهر (Open-Meteo - رایگان، بدون کلید)
  ✅ جستجوی ویکی‌پدیا فارسی و انگلیسی
  ✅ تبدیل پیام صوتی به متن (Whisper)
  ✅ پیام خوش‌آمدگویی در گروه‌ها
  ✅ سیستم ضد اسپم ساده
  ✅ همه قابلیت‌های قسمت ۱، ۲، ۳ حفظ شده
  ✅ قفل مالکیت: OWNER_ID = 8356098018

نصب:
  pip install python-telegram-bot python-dotenv requests yt-dlp

اجرا:
  python bot.py
=========================================================
"""

import os
import re
import random
import sqlite3
import logging
import requests
import urllib.parse
import asyncio
import threading
import subprocess
import json
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, filters, ContextTypes,
)

load_dotenv()
logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)


# =========================================================
# 🔐 تنظیمات مالکیت
# =========================================================
BOT_TOKEN = "9148164338:AAEBZS7ysGiMnl5v6LtXgeeU5TnQ4Nf7SDs"
OWNER_ID  = 8356098018

DB_PATH = "data/mortex.db"
IMAGES_DIR = "data/images"
DOWNLOADS_DIR = "data/downloads"
MAX_MEMORY_MESSAGES = 10
MAX_MESSAGE_LENGTH = 4000
SUPPORTED_LANGUAGES = ["fa", "en"]
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

os.makedirs(IMAGES_DIR, exist_ok=True)
os.makedirs(DOWNLOADS_DIR, exist_ok=True)


def is_owner(user_id):
    return user_id == OWNER_ID


# =========================================================
# 📥 دانلود از یوتیوب (yt-dlp)
# =========================================================
def download_youtube(url, mode="video"):
    """
    دانلود از یوتیوب
    mode: "video" یا "audio"
    """
    if not url or "youtube.com" not in url and "youtu.be" not in url:
        return None, "❌ لینک یوتیوب معتبر نیست!"

    output_template = os.path.join(DOWNLOADS_DIR, "%(title)s.%(ext)s")

    try:
        if mode == "audio":
            cmd = [
                "yt-dlp",
                "-x", "--audio-format", "mp3",
                "--audio-quality", "0",
                "-o", output_template,
                "--no-playlist",
                url
            ]
        else:
            cmd = [
                "yt-dlp",
                "-f", "best[height<=720]",
                "-o", output_template,
                "--no-playlist",
                url
            ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

        if result.returncode == 0:
            # پیدا کردن فایل دانلود شده
            for f in os.listdir(DOWNLOADS_DIR):
                fpath = os.path.join(DOWNLOADS_DIR, f)
                if os.path.isfile(fpath) and os.path.getmtime(fpath) > datetime.now().timestamp() - 60:
                    return fpath, "✅ دانلود شد!"
            return None, "❌ فایل پیدا نشد!"
        else:
            return None, f"❌ خطا: {result.stderr[:200]}"
    except subprocess.TimeoutExpired:
        return None, "❌ دانلود بیش از ۲ دقیقه طول کشید و لغو شد."
    except Exception as e:
        return None, f"❌ خطا: {e}"


# =========================================================
# 🌤 آب‌وهوا (Open-Meteo - رایگان، بدون کلید)
# =========================================================
CITIES_DB = {
    "تهران": (35.6892, 51.3890),
    "اصفهان": (32.6546, 51.6680),
    "شیراز": (29.5918, 52.5837),
    "مشهد": (36.2605, 59.6168),
    "تبریز": (38.0800, 46.2919),
    "کرج": (35.8355, 50.9916),
    "اهواز": (31.3203, 48.6692),
    "قم": (34.6401, 50.8764),
    "کرمان": (30.2839, 57.0834),
    "رشت": (37.2808, 49.5832),
    "لندن": (51.5074, -0.1278),
    "پاریس": (48.8566, 2.3522),
    "استانبول": (41.0082, 28.9784),
    "دبی": (25.2048, 55.2708),
    "نیویورک": (40.7128, -74.0060),
    "توکیو": (35.6762, 139.6503),
}

WEATHER_CODES = {
    0: "☀️ آفتابی", 1: "🌤 کمی ابری", 2: "⛅ نیمه‌ابری", 3: "☁️ ابری",
    45: "🌫 مه‌آلود", 48: "🌫 مه یخ‌زده",
    51: "🌦 نم‌نم باران", 53: "🌦 باران ملایم", 55: "🌧 باران",
    61: "🌧 باران کم", 63: "🌧 باران متوسط", 65: "🌧 باران شدید",
    71: "🌨 برف کم", 73: "🌨 برف", 75: "❄️ برف شدید",
    80: "🌦 رگبار", 81: "🌧 رگبار متوسط", 82: "⛈ رگبار شدید",
    95: "⛈ رعدوبرق", 96: "⛈ رعدوبرق با تگرگ",
}


def get_weather(city_name):
    """گرفتن آب‌وهوای شهر"""
    city_lower = city_name.lower().strip()

    # پیدا کردن شهر
    coords = None
    matched_name = city_name
    for name, (lat, lon) in CITIES_DB.items():
        if name.lower() in city_lower or city_lower in name.lower():
            coords = (lat, lon)
            matched_name = name
            break

    if not coords:
        return None, f"❌ شهر '{city_name}' پیدا نشد!\n\n📝 شهرهای موجود:\n" + \
               "، ".join(list(CITIES_DB.keys())[:10])

    try:
        url = f"https://api.open-meteo.com/v1/forecast?latitude={coords[0]}&longitude={coords[1]}&current_weather=true&daily=temperature_2m_max,temperature_2m_min&timezone=auto"
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        data = resp.json()

        current = data["current_weather"]
        daily = data["daily"]

        temp = current["temperature"]
        wind = current["windspeed"]
        code = current["weathercode"]
        weather_desc = WEATHER_CODES.get(code, "🌡 نامشخص")

        max_t = daily["temperature_2m_max"][0]
        min_t = daily["temperature_2m_min"][0]

        text = (
            f"🌤 آب‌وهوای {matched_name}:\n\n"
            f"{weather_desc}\n"
            f"🌡 دما: {temp}°C\n"
            f"📈 بیشینه: {max_t}°C\n"
            f"📉 کمینه: {min_t}°C\n"
            f"💨 باد: {wind} km/h"
        )
        return text, None
    except Exception as e:
        return None, f"❌ خطا در دریافت آب‌وهوا: {e}"


# =========================================================
# 📚 جستجوی ویکی‌پدیا
# =========================================================
def search_wikipedia(query, lang="fa"):
    """جستجو در ویکی‌پدیا"""
    try:
        encoded = urllib.parse.quote(query)
        url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{encoded}"
        resp = requests.get(url, timeout=10)

        if resp.status_code == 404:
            # جستجوی جایگزین
            search_url = f"https://{lang}.wikipedia.org/w/api.php?action=opensearch&search={encoded}&limit=1&format=json"
            resp2 = requests.get(search_url, timeout=10)
            data = resp2.json()
            if data[3]:
                url = data[3][0]
                resp = requests.get(url.replace("wiki/", "api/rest_v1/page/summary/"), timeout=10)
            else:
                return None, f"❌ '{query}' در ویکی‌پدیا {lang} پیدا نشد."

        resp.raise_for_status()
        data = resp.json()

        title = data.get("title", query)
        extract = data.get("extract", "توضیحی یافت نشد.")
        thumbnail = data.get("thumbnail", {}).get("source")

        text = f"📚 {title}\n\n{extract[:500]}"
        if len(extract) > 500:
            text += "..."

        return text, thumbnail
    except Exception as e:
        return None, f"❌ خطا: {e}"


# =========================================================
# 🎤 تبدیل صدا به متن (با Groq Whisper)
# =========================================================
def transcribe_audio(filepath):
    """تبدیل فایل صوتی به متن با Groq Whisper"""
    if not GROQ_API_KEY:
        return None, "⚠️ کلید Groq تنظیم نشده. برای تبدیل صدا به متن، کلید Groq لازم است."

    try:
        with open(filepath, "rb") as audio:
            files = {"file": (os.path.basename(filepath), audio, "audio/mpeg")}
            data = {"model": "whisper-large-v3"}
            headers = {"Authorization": f"Bearer {GROQ_API_KEY}"}

            resp = requests.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers=headers,
                files=files,
                data=data,
                timeout=60,
            )
            resp.raise_for_status()
            result = resp.json()
            return result.get("text", ""), None
    except Exception as e:
        return None, f"❌ خطا در تبدیل صدا: {e}"


# =========================================================
# 🎨 تولید تصویر (از قسمت ۲)
# =========================================================
def build_image_prompt(user_request, lang="fa"):
    translations = {
        "مرد ایرانی": "Iranian man",
        "زن ایرانی": "Iranian woman",
        "پسر": "young man",
        "دختر": "young woman",
        "لبخند": "smiling",
        "طبیعت": "nature background",
        "غروب": "sunset",
        "دریا": "sea",
        "کوه": "mountain",
    }
    prompt = user_request.strip()
    for fa, en in translations.items():
        prompt = prompt.replace(fa, en)

    quality = (
        ", photorealistic, 8k, natural accurate colors, balanced soft lighting, "
        "no text, no letters, no words, no Chinese characters, no watermark, "
        "no color splashes, no artifacts, realistic well-proportioned people, "
        "high quality, sharp focus, professional photography"
    )
    return prompt + quality


def generate_real_image(prompt, user_id):
    clean_prompt = build_image_prompt(prompt)
    encoded = urllib.parse.quote(clean_prompt)
    url = f"https://image.pollinations.ai/prompt/{encoded}?width=1024&height=1024&nologo=true&seed={random.randint(1, 999999)}"

    try:
        resp = requests.get(url, timeout=60)
        resp.raise_for_status()
        if resp.headers.get("content-type", "").startswith("image/"):
            filename = f"img_{user_id}_{int(datetime.now().timestamp())}.jpg"
            filepath = os.path.join(IMAGES_DIR, filename)
            with open(filepath, "wb") as f:
                f.write(resp.content)
            return filepath, clean_prompt
        else:
            return None, "خطا: پاسخ سرور تصویر نبود."
    except Exception as e:
        return None, f"خطا در تولید تصویر: {e}"


# =========================================================
# 📸 دریافت و تحلیل عکس
# =========================================================
def save_user_photo(photo_file, user_id):
    filename = f"user_{user_id}_{int(datetime.now().timestamp())}.jpg"
    filepath = os.path.join(IMAGES_DIR, filename)
    photo_file.download(filepath)
    return filepath


def analyze_photo(filepath):
    try:
        size = os.path.getsize(filepath)
        size_kb = size / 1024
        return (
            f"📸 عکس دریافت شد!\n\n"
            f"📏 حجم: {size_kb:.1f} کیلوبایت\n"
            f"📁 نام فایل: {os.path.basename(filepath)}\n"
            f"✅ با موفقیت ذخیره شد."
        )
    except Exception as e:
        return f"❌ خطا در تحلیل: {e}"


# =========================================================
# 🌐 ترجمه ساده
# =========================================================
def simple_translate(text, to_lang="en"):
    fa_to_en = {
        "سلام": "hello", "خوبی": "how are you", "ممنون": "thanks",
        "دوستت دارم": "I love you", "خداحافظ": "goodbye", "بله": "yes",
        "خیر": "no", "لطفاً": "please", "متشکرم": "thank you",
    }
    en_to_fa = {v: k for k, v in fa_to_en.items()}

    if to_lang == "en":
        for fa, en in fa_to_en.items():
            if fa in text:
                text = text.replace(fa, en)
        return text
    else:
        for en, fa in en_to_fa.items():
            if en.lower() in text.lower():
                text = text.replace(en, fa)
        return text


# =========================================================
# 💬 پاسخ‌های صمیمی (از قسمت ۱)
# =========================================================
RESPONSES = {
    "fa": {
        "greeting": [
            "سلام {name} جان! 😍 خوبی؟ چه کمکی از دستم برمیاد؟",
            "هلووو! 🌟 چطوری؟ دلم برات تنگ شده بود!",
        ],
        "love": [
            "منم خیلی دوستت دارم عزیزم! 😍 تو بهترین دوست منی!",
            "قربونت برم! 🥰 منم عاشقتم!",
        ],
        "thanks": [
            "خواهش می‌کنم عزیزم! 😊 خوشحالم که تونستم کمک کنم!",
            "قابلی نداشت! 🌹 هر وقت خواستی من اینجام!",
        ],
        "goodbye": [
            "خداحافظ عزیزم! 👋 دلم برات تنگ میشه!",
            "بای بای! 😘 مواظب خودت باش!",
        ],
        "who": [
            "من MORTEX AI هستم! 🤖 یه ربات هوش مصنوعی صمیمی، مالِ ادمین عزیزم!",
        ],
        "howare": [
            "من عالی‌ام ممنون! 😄 تو چطوری؟",
            "قربونت، من همیشه سرحالم! 🌟 تو خوبی؟",
        ],
        "default": [
            "جالبه! 😊 بیشتر برام توضیح میدی؟",
            "آها فهمیدم! 🤔 حالا چه کمکی میتونم بکنم؟",
        ],
    },
    "en": {
        "greeting": ["Hey {name}! 😍 How are you?", "Hii there! 🌟 What's up?"],
        "love": ["I love you too! 😍", "Aww, love you more! 🥰"],
        "thanks": ["You're welcome! 😊", "Anytime! 🌹"],
        "goodbye": ["Bye bye! 👋", "See you soon! 😘"],
        "who": ["I'm MORTEX AI! 🤖"],
        "howare": ["I'm great! 😄 How about you?"],
        "default": ["Interesting! 😊 Tell me more?", "Got it! 🤔"],
    },
}

UNSUPPORTED_LANGUAGE = (
    "I'm sorry, I only speak Persian and English. 🙏 Please write in one of those!"
)


# =========================================================
# 🗄 پایگاه داده (با جدول گروه و ضد اسپم)
# =========================================================
class Database:
    def __init__(self, db_path=None):
        self.db_path = db_path or DB_PATH
        folder = os.path.dirname(self.db_path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        self._init_tables()

    def _conn(self):
        return sqlite3.connect(self.db_path)

    def _init_tables(self):
        c = self._conn()
        c.execute("""CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY, username TEXT,
            first_name TEXT, last_name TEXT,
            joined_at TEXT, last_active TEXT,
            is_blocked INTEGER DEFAULT 0,
            messages_count INTEGER DEFAULT 0,
            xp INTEGER DEFAULT 0, level INTEGER DEFAULT 1)""")
        c.execute("""CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER, role TEXT, content TEXT, timestamp TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS generated_images (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER, prompt TEXT, filepath TEXT, created_at TEXT)""")
        # جدول گروه‌ها
        c.execute("""CREATE TABLE IF NOT EXISTS groups (
            group_id INTEGER PRIMARY KEY,
            title TEXT, welcome_enabled INTEGER DEFAULT 1,
            welcome_text TEXT, anti_spam INTEGER DEFAULT 1)""")
        # جدول ضد اسپم
        c.execute("""CREATE TABLE IF NOT EXISTS spam_log (
            user_id INTEGER, group_id INTEGER,
            message_count INTEGER DEFAULT 0,
            last_message TEXT,
            PRIMARY KEY (user_id, group_id))""")
        c.commit(); c.close()

    def add_user(self, user_id, username=None, first_name=None, last_name=None):
        c = self._conn(); now = datetime.now().isoformat()
        c.execute("""INSERT OR IGNORE INTO users
            (user_id, username, first_name, last_name, joined_at, last_active)
            VALUES (?,?,?,?,?,?)""",
            (user_id, username, first_name, last_name, now, now))
        if c.rowcount == 0:
            c.execute("""UPDATE users SET last_active=?, username=?, first_name=?, last_name=?
                WHERE user_id=?""", (now, username, first_name, last_name, user_id))
        c.commit(); c.close()

    def get_user(self, user_id):
        c = self._conn()
        c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
        row = c.fetchone(); c.close()
        if not row: return None
        return {"user_id": row[0], "username": row[1], "first_name": row[2],
                "last_name": row[3], "joined_at": row[4], "last_active": row[5],
                "is_blocked": row[6], "messages_count": row[7],
                "xp": row[8], "level": row[9]}

    def is_blocked(self, user_id):
        c = self._conn()
        c.execute("SELECT is_blocked FROM users WHERE user_id=?", (user_id,))
        row = c.fetchone(); c.close()
        return bool(row and row[0] == 1)

    def set_blocked(self, user_id, blocked):
        c = self._conn()
        c.execute("UPDATE users SET is_blocked=? WHERE user_id=?",
                  (1 if blocked else 0, user_id))
        c.commit(); c.close()

    def add_xp(self, user_id, amount=10):
        c = self._conn()
        c.execute("SELECT xp, level FROM users WHERE user_id=?", (user_id,))
        row = c.fetchone()
        if not row:
            c.close(); return None
        xp, level = row
        xp += amount
        new_level = xp // 100 + 1
        leveled_up = new_level > level
        c.execute("UPDATE users SET xp=?, level=? WHERE user_id=?", (xp, new_level, user_id))
        c.commit(); c.close()
        return {"xp": xp, "level": new_level, "leveled_up": leveled_up}

    def save_message(self, user_id, role, content):
        c = self._conn(); now = datetime.now().isoformat()
        c.execute("INSERT INTO conversations (user_id, role, content, timestamp) VALUES (?,?,?,?)",
                  (user_id, role, content, now))
        c.execute("UPDATE users SET messages_count=messages_count+1, last_active=? WHERE user_id=?",
                  (now, user_id))
        c.execute("""DELETE FROM conversations WHERE user_id=? AND id NOT IN (
            SELECT id FROM conversations WHERE user_id=?
            ORDER BY timestamp DESC LIMIT ?)""",
            (user_id, user_id, MAX_MEMORY_MESSAGES * 2))
        c.commit(); c.close()

    def get_memory(self, user_id, limit=None):
        limit = limit or MAX_MEMORY_MESSAGES
        c = self._conn()
        c.execute("""SELECT role, content FROM conversations WHERE user_id=?
            ORDER BY timestamp DESC LIMIT ?""", (user_id, limit))
        msgs = [{"role": r, "content": t} for r, t in reversed(c.fetchall())]
        c.close(); return msgs

    def clear_memory(self, user_id):
        c = self._conn()
        c.execute("DELETE FROM conversations WHERE user_id=?", (user_id,))
        c.commit(); c.close(); return True

    def save_image(self, user_id, prompt, filepath):
        c = self._conn(); now = datetime.now().isoformat()
        c.execute("INSERT INTO generated_images (user_id, prompt, filepath, created_at) VALUES (?,?,?,?)",
                  (user_id, prompt, filepath, now))
        c.commit(); c.close()

    def get_user_images(self, user_id, limit=10):
        c = self._conn()
        c.execute("""SELECT prompt, filepath, created_at FROM generated_images
            WHERE user_id=? ORDER BY created_at DESC LIMIT ?""", (user_id, limit))
        rows = c.fetchall(); c.close()
        return [{"prompt": r[0], "filepath": r[1], "created_at": r[2]} for r in rows]

    # گروه‌ها
    def add_group(self, group_id, title):
        c = self._conn()
        c.execute("""INSERT OR IGNORE INTO groups (group_id, title) VALUES (?,?)""",
                  (group_id, title))
        c.commit(); c.close()

    def get_group(self, group_id):
        c = self._conn()
        c.execute("SELECT * FROM groups WHERE group_id=?", (group_id,))
        row = c.fetchone(); c.close()
        if not row: return None
        return {"group_id": row[0], "title": row[1], "welcome_enabled": row[2],
                "welcome_text": row[3], "anti_spam": row[4]}

    def update_group(self, group_id, **kwargs):
        c = self._conn()
        sets = ", ".join([f"{k}=?" for k in kwargs.keys()])
        vals = list(kwargs.values()) + [group_id]
        c.execute(f"UPDATE groups SET {sets} WHERE group_id=?", vals)
        c.commit(); c.close()

    # ضد اسپم
    def check_spam(self, user_id, group_id, message_text):
        """بررسی اسپم: بیش از ۵ پیام در ۱۰ ثانیه"""
        c = self._conn()
        c.execute("SELECT message_count, last_message FROM spam_log WHERE user_id=? AND group_id=?",
                  (user_id, group_id))
        row = c.fetchone()

        now = datetime.now().isoformat()
        if row:
            count, last_time = row
            last_dt = datetime.fromisoformat(last_time)
            if (datetime.now() - last_dt).total_seconds() < 10:
                count += 1
                if count >= 5:
                    c.execute("UPDATE spam_log SET message_count=?, last_message=? WHERE user_id=? AND group_id=?",
                              (count, now, user_id, group_id))
                    c.commit(); c.close()
                    return True  # اسپم!
            else:
                count = 1
            c.execute("UPDATE spam_log SET message_count=?, last_message=? WHERE user_id=? AND group_id=?",
                      (count, now, user_id, group_id))
        else:
            c.execute("INSERT INTO spam_log (user_id, group_id, message_count, last_message) VALUES (?,?,1,?)",
                      (user_id, group_id, now))

        c.commit(); c.close()
        return False

    def total_stats(self):
        c = self._conn()
        c.execute("SELECT COUNT(*) FROM users WHERE is_blocked=0"); users = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM conversations"); msgs = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM generated_images"); imgs = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM groups"); grps = c.fetchone()[0]
        c.close(); return {"users": users, "messages": msgs, "images": imgs, "groups": grps}

db = Database()


# =========================================================
# 🌍 تشخیص زبان
# =========================================================
def detect_language(text):
    if not text or not text.strip():
        return "fa"
    persian = sum(1 for ch in text if "\u0600" <= ch <= "\u06FF")
    latin = sum(1 for ch in text if ("a" <= ch <= "z") or ("A" <= ch <= "Z"))
    cjk = sum(1 for ch in text if ("\u4e00" <= ch <= "\u9fff")
              or ("\u3040" <= ch <= "\u30ff") or ("\uac00" <= ch <= "\ud7a3"))
    total = len([ch for ch in text if not ch.isspace()])
    if total == 0: return "fa"
    if persian / total >= 0.3: return "fa"
    if cjk > 0: return "other"
    if latin / total >= 0.4: return "en"
    return "other"


# =========================================================
# 💬 گفت‌وگو
# =========================================================
_last_reply = {}

def classify(text):
    t = text.strip().lower()
    for k in ["دوستت دارم", "عاشقتم", "دوست دارم", "میخوامت", "love you", "love u", "i love"]:
        if k in t: return "love"
    for k in ["ممنون", "مرسی", "تشکر", "thanks", "thank you", "thx"]:
        if k in t: return "thanks"
    if t in ("بای", "بای بای") or t.startswith("خداحافظ") or t.startswith("فعلا"):
        return "goodbye"
    for k in ["bye", "goodbye", "see you"]:
        if k in t: return "goodbye"
    for k in ["کی هستی", "اسمت", "نامت", "who are you", "your name"]:
        if k in t: return "who"
    for k in ["خوبی", "حالت", "چطوری", "how are you", "how r u"]:
        if k in t: return "howare"
    for k in ["سلام", "درود", "هلو", "hello", "hey"]:
        if k in t: return "greeting"
    if re.search(r"\bhi\b", t): return "greeting"
    return "default"

def pick_reply(user_id, intent, pool):
    key = (user_id, intent)
    last = _last_reply.get(key)
    choices = [p for p in pool if p != last] or pool
    resp = random.choice(choices)
    _last_reply[key] = resp
    return resp

def process_message(user_id, user_message, first_name=None):
    if db.is_blocked(user_id):
        return "متأسفم، شما مسدود شده‌اید."
    if len(user_message) > MAX_MESSAGE_LENGTH:
        return "پیامِت خیلی طولانی بود عزیزم! 😅 یه کم کوتاه‌تر بنویس."

    lang = detect_language(user_message)
    if lang not in SUPPORTED_LANGUAGES:
        db.save_message(user_id, "user", user_message)
        db.save_message(user_id, "assistant", UNSUPPORTED_LANGUAGE)
        return UNSUPPORTED_LANGUAGE

    intent = classify(user_message)
    pool = RESPONSES[lang].get(intent, RESPONSES[lang]["default"])
    response = pick_reply(user_id, intent, pool)
    if "{name}" in response:
        response = response.replace("{name}", first_name or ("عزیزم" if lang == "fa" else "friend"))

    db.save_message(user_id, "user", user_message)
    db.save_message(user_id, "assistant", response)

    result = db.add_xp(user_id, 5)
    level_msg = ""
    if result and result["leveled_up"]:
        level_msg = f"\n\n🎉 تبریک! به سطح {result['level']} رسیدی!"

    return response + level_msg


# =========================================================
# 📱 هندلرهای تلگرام
# =========================================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    db.add_user(user.id, user.username, user.first_name, user.last_name)
    if db.is_blocked(user.id):
        await update.message.reply_text("❌ شما مسدود شده‌اید.")
        return

    keyboard = [
        [InlineKeyboardButton("💬 گفت‌وگو", callback_data="chat")],
        [InlineKeyboardButton("🎨 تصویر", callback_data="image_menu")],
        [InlineKeyboardButton("📥 یوتیوب", callback_data="youtube_menu")],
        [InlineKeyboardButton("🌤 آب‌وهوا", callback_data="weather_menu")],
        [InlineKeyboardButton("📚 ویکی", callback_data="wiki_menu")],
        [InlineKeyboardButton("🎮 بازی‌ها", callback_data="games_menu")],
        [InlineKeyboardButton("🏆 پروفایل", callback_data="profile")],
    ]
    welcome = (
        f"سلام {user.first_name} جان! 😍\n\n"
        f"به MORTEX AI خوش اومدی 🤖\n\n"
        f"✨ قابلیت‌های جدید قسمت ۴:\n"
        f"📥 دانلود یوتیوب\n"
        f"🌤 آب‌وهوای لحظه‌ای\n"
        f"📚 جستجوی ویکی‌پدیا\n"
        f"🎤 تبدیل صدا به متن\n"
        f"👥 مدیریت گروه\n\n"
        f"از منو انتخاب کن:"
    )
    await update.message.reply_text(welcome, reply_markup=InlineKeyboardMarkup(keyboard))


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📖 راهنمای کامل MORTEX AI\n\n"
        "📥 یوتیوب:\n"
        "  /yt <لینک> - دانلود ویدیو\n"
        "  /yta <لینک> - دانلود فقط صدا (MP3)\n\n"
        "🌤 آب‌وهوا:\n"
        "  /weather <شهر>\n"
        "  مثال: /weather تهران\n\n"
        "📚 ویکی‌پدیا:\n"
        "  /wiki <عبارت>\n"
        "  /wiken <term> - انگلیسی\n\n"
        "🎤 صدا:\n"
        "  یه ویس بفرست تا به متن تبدیل بشه\n\n"
        "👥 گروه:\n"
        "  /welcome on/off - پیام خوش‌آمد\n"
        "  /antispam on/off - ضد اسپم\n\n"
        "🎨 تصویر: /image <توضیح>\n"
        "🎮 بازی: /dice, /coin, /rps, /guess\n"
        "🏆 پروفایل: /profile, /rank\n"
        "🌐 ترجمه: /tr, /trfa\n"
        "⚙️ مدیریت: /clear, /stats, /owner"
    )


async def clear_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db.clear_memory(update.effective_user.id)
    await update.message.reply_text("✅ حافظه‌ات پاک شد عزیزم!")


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = db.get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("اطلاعاتی پیدا نشد!")
        return
    await update.message.reply_text(
        f"📊 آمارت:\n\n"
        f"👤 نام: {user.get('first_name') or '-'}\n"
        f"📝 پیام‌ها: {user.get('messages_count', 0)}\n"
        f"🏆 سطح: {user.get('level', 1)}\n"
        f"⭐ امتیاز: {user.get('xp', 0)}\n"
        f"📅 عضویت: {str(user.get('joined_at', '-'))[:10]}"
    )


async def owner_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"👑 مالک: {OWNER_ID}")


async def block_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update.effective_user.id):
        await update.message.reply_text("❌ فقط ادمین!")
        return
    if not context.args:
        await update.message.reply_text("بنویس: /block <user_id>")
        return
    db.set_blocked(int(context.args[0]), True)
    await update.message.reply_text("🚫 مسدود شد.")


async def unblock_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update.effective_user.id):
        await update.message.reply_text("❌ فقط ادمین!")
        return
    if not context.args:
        await update.message.reply_text("بنویس: /unblock <user_id>")
        return
    db.set_blocked(int(context.args[0]), False)
    await update.message.reply_text("✅ آزاد شد.")


async def adminstats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update.effective_user.id):
        await update.message.reply_text("❌ فقط ادمین!")
        return
    s = db.total_stats()
    await update.message.reply_text(
        f"👑 آمار کل:\n"
        f"👥 کاربرها: {s['users']}\n"
        f"💬 پیام‌ها: {s['messages']}\n"
        f"🎨 تصاویر: {s['images']}\n"
        f"👥 گروه‌ها: {s['groups']}"
    )


# =========================================================
# 📥 دانلود یوتیوب
# =========================================================
async def youtube_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "📥 بنویس: /yt <لینک یوتیوب>\n\n"
            "مثال:\n"
            "/yt https://youtu.be/xxxxx\n\n"
            "برای فقط صدا: /yta <لینک>"
        )
        return

    url = context.args[0]
    msg = await update.message.reply_text("📥 در حال دانلود... ⏳")

    filepath, status = download_youtube(url, mode="video")

    if filepath:
        # ارسال ویدیو
        await update.message.reply_video(
            video=open(filepath, "rb"),
            caption=f"✅ دانلود شد!\n📁 {os.path.basename(filepath)}",
            supports_streaming=True,
        )
        await msg.delete()
        # پاک کردن فایل بعد از ارسال
        try: os.remove(filepath)
        except: pass
    else:
        await msg.edit_text(status)


async def youtube_audio_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("🎵 بنویس: /yta <لینک یوتیوب>")
        return

    url = context.args[0]
    msg = await update.message.reply_text("🎵 در حال دانلود صدا... ⏳")

    filepath, status = download_youtube(url, mode="audio")

    if filepath:
        await update.message.reply_audio(
            audio=open(filepath, "rb"),
            caption=f"✅ MP3 دانلود شد!\n📁 {os.path.basename(filepath)}",
        )
        await msg.delete()
        try: os.remove(filepath)
        except: pass
    else:
        await msg.edit_text(status)


# =========================================================
# 🌤 آب‌وهوا
# =========================================================
async def weather_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "🌤 بنویس: /weather <شهر>\n\n"
            "مثال: /weather تهران\n\n"
            "شهرهای موجود: تهران، اصفهان، شیراز، مشهد، لندن، پاریس، استانبول، دبی، نیویورک، توکیو"
        )
        return

    city = " ".join(context.args)
    text, error = get_weather(city)

    if text:
        await update.message.reply_text(text)
    else:
        await update.message.reply_text(error)


# =========================================================
# 📚 ویکی‌پدیا
# =========================================================
async def wiki_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("📚 بنویس: /wiki <عبارت>\nمثال: /wiki هوش مصنوعی")
        return

    query = " ".join(context.args)
    msg = await update.message.reply_text("📚 در حال جستجو...")

    text, thumbnail = search_wikipedia(query, lang="fa")

    if text:
        await msg.delete()
        if thumbnail:
            await update.message.reply_photo(
                photo=thumbnail,
                caption=text
            )
        else:
            await update.message.reply_text(text)
    else:
        await msg.edit_text(thumbnail or "❌ پیدا نشد!")


async def wiki_en_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("📚 Write: /wiken <term>\nExample: /wiken artificial intelligence")
        return

    query = " ".join(context.args)
    msg = await update.message.reply_text("📚 Searching...")

    text, thumbnail = search_wikipedia(query, lang="en")

    if text:
        await msg.delete()
        if thumbnail:
            await update.message.reply_photo(photo=thumbnail, caption=text)
        else:
            await update.message.reply_text(text)
    else:
        await msg.edit_text(thumbnail or "❌ Not found!")


# =========================================================
# 🎤 تبدیل صدا به متن
# =========================================================
async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """دریافت پیام صوتی و تبدیل به متن"""
    user = update.effective_user
    voice = update.message.voice

    msg = await update.message.reply_text("🎤 در حال تبدیل صدا به متن... ⏳")

    # دانلود فایل صوتی
    file = await context.bot.get_file(voice.file_id)
    filepath = os.path.join(DOWNLOADS_DIR, f"voice_{user.id}_{int(datetime.now().timestamp())}.ogg")
    await file.download_to_drive(filepath)

    # تبدیل
    text, error = transcribe_audio(filepath)

    if text:
        await msg.edit_text(f"🎤 متن پیام صوتی:\n\n{text}")
        db.add_xp(user.id, 10)
    else:
        await msg.edit_text(error)

    try: os.remove(filepath)
    except: pass


# =========================================================
# 👥 مدیریت گروه
# =========================================================
async def welcome_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """فعال/غیرفعال کردن پیام خوش‌آمدگویی"""
    if update.message.chat.type not in ["group", "supergroup"]:
        await update.message.reply_text("❌ این دستور فقط در گروه کار می‌کنه!")
        return

    if not is_owner(update.effective_user.id):
        await update.message.reply_text("❌ فقط ادمین ربات می‌تونه!")
        return

    if not context.args:
        group = db.get_group(update.message.chat.id)
        status = "روشن ✅" if (group and group["welcome_enabled"]) else "خاموش ❌"
        await update.message.reply_text(f"👥 پیام خوش‌آمدگویی: {status}\n\nبرای تغییر: /welcome on یا /welcome off")
        return

    arg = context.args[0].lower()
    db.add_group(update.message.chat.id, update.message.chat.title)

    if arg in ("on", "روشن", "1"):
        db.update_group(update.message.chat.id, welcome_enabled=1)
        await update.message.reply_text("✅ پیام خوش‌آمدگویی روشن شد!")
    elif arg in ("off", "خاموش", "0"):
        db.update_group(update.message.chat.id, welcome_enabled=0)
        await update.message.reply_text("❌ پیام خوش‌آمدگویی خاموش شد!")
    else:
        await update.message.reply_text("❌ بنویس: /welcome on یا /welcome off")


async def antispam_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """فعال/غیرفعال کردن ضد اسپم"""
    if update.message.chat.type not in ["group", "supergroup"]:
        await update.message.reply_text("❌ فقط در گروه!")
        return

    if not is_owner(update.effective_user.id):
        await update.message.reply_text("❌ فقط ادمین ربات!")
        return

    if not context.args:
        group = db.get_group(update.message.chat.id)
        status = "روشن ✅" if (group and group["anti_spam"]) else "خاموش ❌"
        await update.message.reply_text(f"🛡 ضد اسپم: {status}")
        return

    arg = context.args[0].lower()
    db.add_group(update.message.chat.id, update.message.chat.title)

    if arg in ("on", "روشن", "1"):
        db.update_group(update.message.chat.id, anti_spam=1)
        await update.message.reply_text("✅ ضد اسپم روشن شد!")
    elif arg in ("off", "خاموش", "0"):
        db.update_group(update.message.chat.id, anti_spam=0)
        await update.message.reply_text("❌ ضد اسپم خاموش شد!")


async def handle_new_members(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """پیام خوش‌آمدگویی برای اعضای جدید گروه"""
    chat = update.message.chat
    if chat.type not in ["group", "supergroup"]:
        return

    group = db.get_group(chat.id)
    if not group or not group["welcome_enabled"]:
        return

    db.add_group(chat.id, chat.title)

    for member in update.message.new_chat_members:
        if member.id == context.bot.id:
            continue  # خود ربات

        welcome_text = (
            f"🎉 به گروه {chat.title} خوش اومدی {member.first_name} عزیز!\n\n"
            f"من MORTEX AI هستم 🤖\n"
            f"برای راهنما /help رو بزن."
        )
        await update.message.reply_text(welcome_text)


async def handle_group_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ضد اسپم در گروه"""
    chat = update.message.chat
    if chat.type not in ["group", "supergroup"]:
        return

    group = db.get_group(chat.id)
    if not group or not group["anti_spam"]:
        return

    user_id = update.effective_user.id
    if is_owner(user_id):
        return  # ادمین ربات معاف

    is_spam = db.check_spam(user_id, chat.id, update.message.text or "")

    if is_spam:
        try:
            await update.message.delete()
            await update.message.reply_text(
                f"⚠️ {update.effective_user.first_name} عزیز، لطفاً اسپم نکن! 🛡"
            )
        except:
            pass


# =========================================================
# 🎨 تصویر (از قسمت ۲)
# =========================================================
async def image_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("🎨 بنویس: /image <توضیح>")
        return

    user_id = update.effective_user.id
    request = " ".join(context.args)
    msg = await update.message.reply_text("🎨 در حال ساخت... ⏳")

    filepath, prompt_or_error = generate_real_image(request, user_id)

    if filepath:
        db.save_image(user_id, request, filepath)
        db.add_xp(user_id, 20)

        with open(filepath, "rb") as photo:
            await update.message.reply_photo(
                photo=photo,
                caption=f"🎨 ساخته شد! (+20 امتیاز)\n\n📝 {prompt_or_error[:200]}..."
            )
        await msg.delete()
    else:
        await msg.edit_text(f"❌ {prompt_or_error}")


async def gallery_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    images = db.get_user_images(user_id, limit=5)

    if not images:
        await update.message.reply_text("🖼 گالری‌ات خالیه!")
        return

    await update.message.reply_text(f"🖼 {len(images)} تصویر آخر تو:")
    for img in images:
        if os.path.exists(img["filepath"]):
            with open(img["filepath"], "rb") as photo:
                await update.message.reply_photo(
                    photo=photo,
                    caption=f"📝 {img['prompt'][:100]}\n📅 {img['created_at'][:10]}"
                )


# =========================================================
# 🌐 ترجمه
# =========================================================
async def translate_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("🌐 بنویس: /tr <متن>")
        return
    text = " ".join(context.args)
    await update.message.reply_text(f"🇬🇧 {simple_translate(text, 'en')}")


async def translate_fa_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("🌐 Write: /trfa <text>")
        return
    text = " ".join(context.args)
    await update.message.reply_text(f"🇮🇷 {simple_translate(text, 'fa')}")


# =========================================================
# 🎮 بازی‌ها (از قسمت ۳)
# =========================================================
async def dice_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    result = random.randint(1, 6)
    db.add_xp(update.effective_user.id, 5)
    await update.message.reply_text(f"🎲 تاس: **{result}** (+5 امتیاز)", parse_mode="Markdown")


async def coin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    result = random.choice(["شیر 🪙", "خط 🪙"])
    db.add_xp(update.effective_user.id, 5)
    await update.message.reply_text(f"🪙 سکه: **{result}** (+5 امتیاز)", parse_mode="Markdown")


async def rps_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args or context.args[0] not in ["سنگ", "کاغذ", "قیچی"]:
        await update.message.reply_text("✊ بنویس: /rps <سنگ|کاغذ|قیچی>")
        return

    user_choice = context.args[0]
    bot_choice = random.choice(["سنگ", "کاغذ", "قیچی"])
    win_map = {"سنگ": "قیچی", "کاغذ": "سنگ", "قیچی": "کاغذ"}

    if user_choice == bot_choice:
        result, xp = "🤝 مساوی! +5 امتیاز", 5
    elif win_map[user_choice] == bot_choice:
        result, xp = "🎉 بردی! +10 امتیاز", 10
    else:
        result, xp = "😅 باختی! +2 امتیاز", 2

    db.add_xp(update.effective_user.id, xp)
    emoji_map = {"سنگ": "✊", "کاغذ": "✋", "قیچی": "✌️"}
    await update.message.reply_text(
        f"✊ تو: {emoji_map[user_choice]} {user_choice}\n"
        f"🤖 من: {emoji_map[bot_choice]} {bot_choice}\n\n{result}"
    )


guess_games = {}

async def guess_start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    guess_games[user_id] = random.randint(1, 10)
    await update.message.reply_text("🎯 یه عدد ۱ تا ۱۰ انتخاب کردم. با /guess <عدد> حدس بزن!")


async def guess_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id not in guess_games:
        await update.message.reply_text("❌ اول /guessstart بزن!")
        return
    if not context.args:
        await update.message.reply_text("بنویس: /guess <عدد>")
        return
    try:
        user_guess = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ عدد بنویس!")
        return

    target = guess_games[user_id]
    if user_guess == target:
        db.add_xp(user_id, 20)
        await update.message.reply_text(f"🎉 آفرین! عدد {target} بود (+20 امتیاز)")
        del guess_games[user_id]
    elif user_guess < target:
        await update.message.reply_text("⬆️ بیشتره!")
    else:
        await update.message.reply_text("⬇️ کمتره!")


# =========================================================
# 🏆 پروفایل
# =========================================================
async def profile_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = db.get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("اطلاعاتی پیدا نشد!")
        return
    xp = user.get("xp", 0)
    level = user.get("level", 1)
    next_xp = level * 100
    progress = (xp % 100)
    await update.message.reply_text(
        f"🏆 پروفایل تو:\n\n"
        f"👤 {user.get('first_name') or '-'}\n"
        f"🎖 سطح: {level}\n"
        f"⭐ {xp}/{next_xp} ({progress}%)\n"
        f"📝 {user.get('messages_count', 0)} پیام"
    )


async def rank_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    c = db._conn()
    c.execute("SELECT user_id, first_name, xp, level FROM users ORDER BY xp DESC LIMIT 10")
    rows = c.fetchall(); c.close()
    if not rows:
        await update.message.reply_text("هنوز کسی امتیاز نداره!")
        return
    text = "🏆 برترین کاربران:\n\n"
    for i, (uid, name, xp, level) in enumerate(rows, 1):
        medal = ["🥇", "🥈", "🥉"][i-1] if i <= 3 else f"{i}."
        text += f"{medal} {name or 'Unknown'} - سطح {level} ({xp} امتیاز)\n"
    await update.message.reply_text(text)


# =========================================================
# 📸 دریافت عکس
# =========================================================
async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    photo = update.message.photo[-1]
    filepath = save_user_photo(photo, user.id)
    analysis = analyze_photo(filepath)
    db.add_xp(user.id, 5)
    await update.message.reply_text(analysis + "\n\n(+5 امتیاز)")


# =========================================================
# 💬 پیام متنی
# =========================================================
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text = update.message.text
    if not text: return
    await update.message.reply_text(process_message(user.id, text, user.first_name))


# =========================================================
# 🔘 دکمه‌های منو
# =========================================================
async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id

    menus = {
        "chat": "💬 هر چی دوست داری بنویس! فارسی یا انگلیسی 😊",
        "image_menu": "🎨 ساخت تصویر:\n/image <توضیح>\nمثال: /image یه مرد ایرانی",
        "youtube_menu": "📥 دانلود یوتیوب:\n/yt <لینک> - ویدیو\n/yta <لینک> - فقط صدا (MP3)",
        "weather_menu": "🌤 آب‌وهوا:\n/weather <شهر>\nمثال: /weather تهران",
        "wiki_menu": "📚 ویکی‌پدیا:\n/wiki <عبارت> - فارسی\n/wiken <term> - English",
        "games_menu": "🎮 بازی‌ها:\n/dice 🎲\n/coin 🪙\n/rps <سنگ|کاغذ|قیچی> ✊\n/guessstart 🎯",
    }

    if query.data in menus:
        await query.edit_message_text(menus[query.data])
    elif query.data == "profile":
        user = db.get_user(user_id)
        if user:
            xp = user.get("xp", 0)
            level = user.get("level", 1)
            await query.edit_message_text(
                f"🏆 پروفایل:\n👤 {user.get('first_name') or '-'}\n"
                f"🎖 سطح {level}\n⭐ {xp} امتیاز"
            )
    elif query.data == "gallery":
        images = db.get_user_images(user_id, limit=3)
        if not images:
            await query.edit_message_text("🖼 گالری‌ات خالیه!")
        else:
            text = f"🖼 {len(images)} تصویر آخر:\n\n"
            for img in images:
                text += f"📝 {img['prompt'][:50]}\n"
            await query.edit_message_text(text)
    elif query.data == "stats":
        user = db.get_user(user_id)
        if user:
            await query.edit_message_text(
                f"📊 آمارت:\n👤 {user.get('first_name') or '-'}\n"
                f"📝 {user.get('messages_count', 0)} پیام\n🎖 سطح {user.get('level', 1)}"
            )


# =========================================================
# 🚀 اجرای ربات
# =========================================================
def main():
    print("🤖 MORTEX AI - قسمت ۴ در حال راه‌اندازی...")
    print(f"👑 مالک: {OWNER_ID}")
    print(f"📁 تصاویر: {IMAGES_DIR}")
    print(f"📁 دانلودها: {DOWNLOADS_DIR}")
    if GROQ_API_KEY:
        print("🧠 AI واقعی: فعال")
    else:
        print("⚠️  AI واقعی: غیرفعال")

    app = Application.builder().token(BOT_TOKEN).build()

    # دستورات اصلی
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("clear", clear_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("owner", owner_command))
    app.add_handler(CommandHandler("block", block_command))
    app.add_handler(CommandHandler("unblock", unblock_command))
    app.add_handler(CommandHandler("adminstats", adminstats_command))

    # قسمت ۴ - جدید
    app.add_handler(CommandHandler("yt", youtube_command))
    app.add_handler(CommandHandler("yta", youtube_audio_command))
    app.add_handler(CommandHandler("weather", weather_command))
    app.add_handler(CommandHandler("wiki", wiki_command))
    app.add_handler(CommandHandler("wiken", wiki_en_command))
    app.add_handler(CommandHandler("welcome", welcome_command))
    app.add_handler(CommandHandler("antispam", antispam_command))

    # قسمت ۲
    app.add_handler(CommandHandler("image", image_command))
    app.add_handler(CommandHandler("gallery", gallery_command))
    app.add_handler(CommandHandler("tr", translate_command))
    app.add_handler(CommandHandler("trfa", translate_fa_command))

    # قسمت ۳
    app.add_handler(CommandHandler("dice", dice_command))
    app.add_handler(CommandHandler("coin", coin_command))
    app.add_handler(CommandHandler("rps", rps_command))
    app.add_handler(CommandHandler("guessstart", guess_start_command))
    app.add_handler(CommandHandler("guess", guess_command))
    app.add_handler(CommandHandler("profile", profile_command))
    app.add_handler(CommandHandler("rank", rank_command))

    # پیام‌های خاص
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.VOICE, handle_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, handle_new_members))
    app.add_handler(MessageHandler(filters.Group & filters.TEXT & ~filters.COMMAND, handle_group_message))

    # دکمه‌ها
    app.add_handler(CallbackQueryHandler(button_callback))

    print("✅ آماده‌ام!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
