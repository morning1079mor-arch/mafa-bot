# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════╗
║  MAFA BOT — ULTRA v6   (فایل نهایی: ۵ قسمت پشت سر هم)         ║
║  قسمت ۱/۵: هسته، تنظیمات، امنیت، دیتابیس، زبان فارسی، ابزار پایه ║
╚══════════════════════════════════════════════════════════════╝
روش ساخت فایل نهایی:
  ۱) یک فایل بساز: mafa_bot.py
  ۲) قسمت‌های ۱ تا ۵ را به ترتیب داخل همان فایل پیست کن.
  ۳) فقط بعد از پیست کامل قسمت ۵ اجرا کن:  python mafa_bot.py
نیازمندی‌ها:
  pip install "python-telegram-bot>=21.6" httpx
  اختیاری: Pillow (عکس/گیف/استیکر) ، edge-tts (صدا) ، ffmpeg (ویس/استیکر متحرک)
"""
import os
import re
import io
import json
import time
import math
import html
import random
import ast
import asyncio
import logging
import sqlite3
import base64
import secrets
import string
import shutil
import tempfile
import threading
import difflib
import unicodedata
import urllib.parse as up
import xml.etree.ElementTree as ET
from collections import OrderedDict
from datetime import datetime, timezone, timedelta, date

import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import BadRequest, Forbidden, RetryAfter, TelegramError

try:
    from PIL import Image, ImageEnhance, ImageSequence
    HAS_PIL = True
except Exception:
    HAS_PIL = False

# ============================================================
# CONFIG — تنظیمات اصلی
# ============================================================
BOT_NAME = os.getenv("BOT_NAME", "MAFA BOT")
BOT_NAME_FA = "مافا بوت"
BOT_VERSION = "ULTRA-6"
BOT_USERNAME_CACHE = ""

# ⚠️ امنیت: این توکن در چت لو رفته؛ یک‌بار در BotFather با /revoke توکن تازه بگیر
# و از متغیر محیطی TELEGRAM_BOT_TOKEN بده. مقدار پیش‌فرض فقط برای اجرای سریع است.
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9148164338:AAEBZS7ysGiMnl5v6LtXgeeU5TnQ4Nf7SDs")

# ادمین ریشه: فقط همین شناسه؛ توسط هیچ‌کس (حتی ادمین‌های دیگر) قابل عزل/بن نیست.
ADMIN_ID = int(os.getenv("ADMIN_ID", "8356098018"))
ROOT_ADMIN = ADMIN_ID

DB_PATH = os.getenv("DB_PATH", "mafa_ultra.db")

AI_API_KEY = os.getenv("AI_API_KEY", "")
AI_BASE_URL = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
AI_MODEL = os.getenv("CHAT_MODEL", "gpt-4o-mini")
VISION_MODEL = os.getenv("VISION_MODEL", AI_MODEL)
IMAGE_PROVIDER = os.getenv("IMAGE_PROVIDER", "pollinations").lower()
IMAGE_MODEL = os.getenv("IMAGE_MODEL", "flux")
OPENAI_IMAGE_MODEL = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-1")
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")
REPLICATE_API_TOKEN = os.getenv("REPLICATE_API_TOKEN", "")
REPLICATE_VIDEO_VERSION = os.getenv("REPLICATE_VIDEO_VERSION", "")
POLL_TEXT = "https://text.pollinations.ai/"
POLL_IMAGE = "https://image.pollinations.ai/prompt/"

# ---- بودجه منابع (هدف: مصرف رم زیر ~100MB) ----
DAILY_LIMIT = int(os.getenv("DAILY_LIMIT", "120"))
COOLDOWN_SECONDS = float(os.getenv("COOLDOWN_SECONDS", "0.8"))
MAX_CONCURRENCY = int(os.getenv("MAX_CONCURRENCY", "6"))
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "20"))          # سقف دانلود هر فایل
MEDIA_BUDGET_MB = int(os.getenv("MEDIA_BUDGET_MB", "40"))  # سقف کش رسانه در رم
HISTORY_LIMIT = int(os.getenv("HISTORY_LIMIT", "12"))      # حافظه گفتگو
DB_HISTORY_KEEP = 30
MAX_RAM_MB = 100                                           # واچ‌داگ در قسمت ۵

TEHRAN = timezone(timedelta(hours=3, minutes=30))  # ایران از ۱۴۰۲ ساعت تابستانی ندارد
START_TS = time.time()
SEM = asyncio.Semaphore(MAX_CONCURRENCY)
HTTP = None  # در post_init (قسمت ۵) ساخته می‌شود

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s | %(levelname)s | %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

# ============================================================
# TIME / CALENDAR — زمان و سه تقویم
# ============================================================
def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def today():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")

def to_jalali(gy, gm, gd):
    g_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2, gm2, gd2 = gy - 1600, gm - 1, gd - 1
    g = 365 * gy2 + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400
    g += g_m[gm2] + gd2
    if gm2 > 1 and ((gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0):
        g += 1
    j = g - 79
    j_np = j // 12053
    j %= 12053
    jy = 979 + 33 * j_np + 4 * (j // 1461)
    j %= 1461
    if j >= 366:
        jy += (j - 1) // 365
        j = (j - 1) % 365
    if j < 186:
        jm, jd = 1 + j // 31, 1 + j % 31
    else:
        jm, jd = 7 + (j - 186) // 30, 1 + (j - 186) % 30
    return jy, jm, jd

def j2g(jy, jm, jd):
    jy += 1595
    days = (-355668 + 365 * jy + (jy // 33) * 8 + (((jy % 33) + 3) // 4) + jd + ((jm - 1) * 31 if jm < 7 else (jm - 7) * 30 + 186))
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    leap = (gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0
    ml = [0, 31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 1
    while gm <= 12 and gd > ml[gm]:
        gd -= ml[gm]
        gm += 1
    return gy, gm, gd

def g2jd(y, m, d):
    a = (14 - m) // 12
    y2 = y + 4800 - a
    m2 = m + 12 * a - 3
    return d + (153 * m2 + 2) // 5 + 365 * y2 + y2 // 4 - y2 // 100 + y2 // 400 - 32045

def g2i(y, m, d):
    """قمری قراردادی/تقریبی (±۱ روز) — در خروجی همیشه «تقریبی» درج شود."""
    jd = g2jd(y, m, d)
    l = jd - 1948440 + 10632
    n = (l - 1) // 10631
    l = l - 10631 * n + 354
    j = ((10985 - l) // 5316) * ((50 * l) // 17719) + (l // 5670) * ((43 * l) // 15238)
    l = l - ((30 - j) // 15) * ((17719 * j) // 50) - (j // 16) * ((15238 * j) // 43) + 29
    m2 = (24 * l) // 709
    d2 = l - (709 * m2) // 24
    y2 = 30 * n + j - 30
    return y2, m2, d2

def now_fa():
    n = datetime.now(TEHRAN)
    jy, jm, jd = to_jalali(n.year, n.month, n.day)
    return f"{jy}/{jm:02d}/{jd:02d} {n.hour:02d}:{n.minute:02d}"

def fa_time(iso):
    try:
        d = datetime.fromisoformat(iso)
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        d = d.astimezone(TEHRAN)
        jy, jm, jd = to_jalali(d.year, d.month, d.day)
        return f"{jy}/{jm:02d}/{jd:02d} {d.hour:02d}:{d.minute:02d}"
    except Exception:
        return iso or "-"

def uptime_text():
    s = int(time.time() - START_TS)
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{d}روز {h}ساعت {m}دقیقه"

# ============================================================
# FARSI LANGUAGE CORE — درک بهتر فارسی + ضدّ قاطی‌شدن زبان‌ها
# ============================================================
FA_DIG = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
AR_FIX = str.maketrans({"ك": "ک", "ي": "ی", "ة": "ه", "ۀ": "ه", "ؤ": "و", "إ": "ا", "أ": "ا", "ٱ": "ا"})
_DIAC = re.compile(r"[\u064B-\u0652\u0670\u0640]")     # اعراب و کشیده
_MARKS = re.compile(r"[\u200e\u200f\u202a-\u202e]")     # علائم جهت‌دهی مزاحم
# بازه‌های چینی/ژاپنی/کره‌ای + علائم تمام‌عرض — برای پاک‌سازی خروجی مدل
_CJK = re.compile(r"[\u3000-\u303F\u3040-\u30FF\u31F0-\u31FF\u3400-\u4DBF\u4E00-\u9FFF\uAC00-\uD7AF\uFF00-\uFFEF]+")
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

def norm(t):
    """نرمال‌سازی ورودی: ارقام فارسی/عربی، حروف عربی، اعراب، علائم جهت."""
    t = (t or "").translate(FA_DIG).translate(AR_FIX)
    t = _DIAC.sub("", t)
    t = _MARKS.sub("", t)
    return t

def is_fa(t):
    return bool(re.search(r"[\u0600-\u06FF]", t or ""))

def fa_ratio(t):
    letters = [c for c in (t or "") if c.isalpha()]
    if not letters:
        return 0.0
    fa = sum(1 for c in letters if "\u0600" <= c <= "\u06FF")
    return fa / len(letters)

def has_cjk(t):
    return bool(_CJK.search(t or ""))

def clean_model_output(t):
    """پاک‌سازی خروجی مدل: حذف چینی/ژاپنی/کره‌ای، کنترل‌ها، یکدست‌سازی فارسی."""
    t = _CJK.sub("", t or "")
    t = _CTRL.sub("", t)
    t = t.translate(AR_FIX)
    t = _MARKS.sub("", t)
    t = re.sub(r"[ \t]+\n", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()

def needs_retry(t, user_fa):
    """اگر کاربر فارسی نوشته ولی خروجی چینی/بی‌محتوا شد → قسمت ۲ دوباره تلاش می‌کند."""
    if not t or not t.strip():
        return True
    if user_fa and (has_cjk(t) or fa_ratio(t) < 0.15):
        return True
    return False

# قانون زبانی که در پرامپت سیستم همه موتورها تزریق می‌شود (قسمت ۲):
LANG_RULE = (
    "قانون زبان: همیشه و فقط به زبان فارسی روان و طبیعی جواب بده "
    "(مگر کاربر صریحاً زبان دیگری بخواهد یا متن برای ترجمه باشد). "
    "هیچ کاراکتر چینی، ژاپنی یا کره‌ای تولید نکن. "
    "از واژه‌های بیگانه نامفهوم استفاده نکن. کد فقط داخل بلوک کد باشد. "
    "دقیقا به خواسته کاربر پاسخ بده؛ موضوع را عوض نکن؛ اگر مرد خواست مرد، اگر دختر خواست دختر. "
    "اگر مطمئن نیستی صادقانه بگو."
)

# واژگان درک محاوره‌ای (با تحمل غلط تایپی)
LEX = {
    "greet":   ["سلام", "درود", "سلام علیکم", "السلام", "های", "هلو", "hi", "hello", "hey", "صبح بخیر", "شب بخیر"],
    "howru":   ["چطوری", "خوبی", "چه خبر", "چهطوری", "how are you", "احوالت", "روبراهی"],
    "thanks":  ["ممنون", "مرسی", "سپاس", "دمت گرم", "دستت درد نکنه", "تشکر", "thanks", "thank you", "عالی بود", "آفرین"],
    "bye":     ["خداحافظ", "بای", "فعلا", "خدافظ", "میرم", "bye", "goodbye", "یا علی"],
    "who":     ["اسمت چیه", "کی هستی", "تو کی ای", "خودتو معرفی کن", "اسمت", "معرفی", "who are you", "چه کارهایی بلدی"],
    "time":    ["ساعت چنده", "ساعت", "الان ساعت چند", "time", "ساعت چند"],
    "date":    ["تاریخ", "امروز چندمه", "امروز چندم", "چه روزیه", "تاریخ امروز", "date", "امروز"],
    "help":    ["راهنما", "کمک", "help", "چطوری کار میکنی", "آموزش"],
    "menu":    ["منو", "منوی اصلی", "menu", "شروع", "برگرد", "برگشت"],
    "support": ["پشتیبانی", "support", "ادمین", "اپراتور", "شکایت", "مشکل دارم"],
    "image":   ["عکس بساز", "تصویر بساز", "عکس", "تصویر", "بکش", "طراحی کن", "imagine"],
    "gif":     ["گیف", "گیف بساز", "gif", "متحرک", "انیمیشن"],
    "sticker": ["استیکر", "استیکر بساز", "sticker"],
    "joke":    ["جوک", "جوک بگو", "بخندون", "طنز", "joke"],
    "fal":     ["فال", "فال حافظ", "فال بگیر", "حافظ"],
    "games":   ["بازی", "بازی کنیم", "گیم", "games", "حوصله ام سررفته"],
    "tools":   ["ابزار", "ابزارها", "tools"],
    "news":    ["اخبار", "خبر", "news"],
    "weather": ["هوا", "آب و هوا", "هوا چطوره", "weather"],
    "price":   ["قیمت", "دلار", "بیت کوین", "کریپتو", "price", "ارز"],
    "rules":   ["قوانین", "قانون", "rules"],
    "clear":   ["پاک کن", "حافظه پاک", "فراموش کن", "clear"],
    "group":   ["مدیریت گروه", "گروه", "کانال", "مدیریت کانال"],
}
_LEX_FLAT = {k: i for i, ks in LEX.items() for k in ks}
# تحمل غلط تایپی فقط برای نیت‌های محاوره‌ای امن (نه دستورها/اکشن‌ها)
_FUZZ_INTENTS = ("greet", "howru", "thanks", "bye", "who", "time", "date", "menu", "help")
_FUZZ_KEYS = {k: i for i in _FUZZ_INTENTS for k in LEX[i] if len(k) >= 3}

def detect_intent(t):
    """تشخیص نیت پیام‌های کوتاه محاوره‌ای؛ با تحمل غلط تایپی (صلام→سلام)."""
    s = norm(t).lower().strip()
    s = re.sub(r"[!！?؟.,،:;~\-_]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if not s or len(s) > 42:
        return None
    for intent, keys in LEX.items():
        for k in keys:
            if s == k:
                return intent
    words = s.split()
    if len(words) <= 4:
        for intent, keys in LEX.items():
            for k in keys:
                if s.startswith(k + " ") or s.endswith(" " + k):
                    return intent
    m = difflib.get_close_matches(s, list(_FUZZ_KEYS), n=1, cutoff=0.74)
    if m and abs(len(m[0]) - len(s)) <= 2:
        return _FUZZ_KEYS[m[0]]
    return None

def offline_answer(t):
    """جواب‌های فوری و قطعی بدون AI (وقتی موتور نبود)."""
    k = detect_intent(t)
    if k == "greet":
        return "سلام! 🌹 خوش اومدی به مافا بوت. چه کمکی بکنم؟"
    if k == "howru":
        return "عالی! 😄 تو چطوری؟ بگو چه کاری برات انجام بدم."
    if k == "thanks":
        return "خواهش می‌کنم! 🙏 کاری داشتی در خدمتم."
    if k == "bye":
        return "👋 به امید دیدار! هر وقت خواستی برگرد."
    if k == "who":
        return f"من {BOT_NAME_FA} ({BOT_NAME}) هستم 🤖\nدستیار هوشمند فارسی: گفتگو، ساخت عکس و GIF، بازی، ابزار و مدیریت گروه."
    if k == "time":
        return f"🕐 الان: {now_fa()} (به وقت ایران)"
    if k == "date":
        return f"📅 امروز: {now_fa()} (به وقت ایران)"
    s = norm(t or "")
    if "نوروز" in s:
        n = datetime.now(TEHRAN).date()
        jy, _, _ = to_jalali(n.year, n.month, n.day)
        ny = date(*j2g(jy + 1, 1, 1))
        if (ny - n).days <= 0:
            ny = date(*j2g(jy + 2, 1, 1))
        return f"🌸 تا نوروز {(ny - n).days} روز مانده!"
    return None

# ============================================================
# DATABASE — امن در برابر race، با WAL و ایندکس + گروه/کانال
# ============================================================
GROUP_DEFAULTS = {
    "welcome": 1, "welcome_text": "", "rules": "",
    "antilink": 0, "antispam": 1, "lock_all": 0,
    "warn_limit": 3, "warn_action": "mute",     # mute | kick | ban
    "force_channel": "", "del_service": 1,
    "flood_n": 6, "flood_s": 8,                  # ۶ پیام در ۸ ثانیه = اسپم
}

class DB:
    def __init__(self, path):
        self.lock = threading.RLock()
        self.c = sqlite3.connect(path, check_same_thread=False)
        self.c.row_factory = sqlite3.Row
        self.c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY, name TEXT, username TEXT,
            joined TEXT, last_seen TEXT,
            blocked INTEGER DEFAULT 0, banned INTEGER DEFAULT 0, is_admin INTEGER DEFAULT 0,
            xp INTEGER DEFAULT 0, coins INTEGER DEFAULT 80,
            streak INTEGER DEFAULT 0, last_day TEXT DEFAULT '',
            msgs INTEGER DEFAULT 0, day TEXT DEFAULT '', day_count INTEGER DEFAULT 0,
            prefs TEXT DEFAULT '{}', refs INTEGER DEFAULT 0, ref_by INTEGER DEFAULT 0,
            badges TEXT DEFAULT '', title TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, uid INTEGER, kind TEXT, info TEXT);
        CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS msgs(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, role TEXT, content TEXT, ts TEXT);
        CREATE INDEX IF NOT EXISTS ix_msgs ON msgs(uid, id);
        CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, opened TEXT, last TEXT, status TEXT DEFAULT 'open', cat TEXT DEFAULT 'عمومی', rating INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS rmap(mid INTEGER PRIMARY KEY, uid INTEGER, tid INTEGER);
        CREATE TABLE IF NOT EXISTS tmsgs(id INTEGER PRIMARY KEY AUTOINCREMENT, tid INTEGER, uid INTEGER, role TEXT, text TEXT, ts TEXT);
        CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, text TEXT, ts TEXT);
        CREATE TABLE IF NOT EXISTS todos(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, text TEXT, done INTEGER DEFAULT 0, ts TEXT);
        CREATE TABLE IF NOT EXISTS costs(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, amount REAL, cat TEXT, ts TEXT);
        CREATE TABLE IF NOT EXISTS habits(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, name TEXT, streak INTEGER DEFAULT 0, last TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, due REAL, text TEXT, kind TEXT DEFAULT 'remind');
        CREATE INDEX IF NOT EXISTS ix_rem ON reminders(due);
        CREATE TABLE IF NOT EXISTS games(uid INTEGER, type TEXT, data TEXT, ts TEXT, PRIMARY KEY(uid, type));
        CREATE TABLE IF NOT EXISTS canned(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT);
        CREATE TABLE IF NOT EXISTS groups(
            gid INTEGER PRIMARY KEY, title TEXT, username TEXT,
            added TEXT, active INTEGER DEFAULT 1, settings TEXT DEFAULT '{}'
        );
        CREATE TABLE IF NOT EXISTS warns(
            gid INTEGER, uid INTEGER, n INTEGER DEFAULT 0, reasons TEXT DEFAULT '', ts TEXT,
            PRIMARY KEY(gid, uid)
        );
        CREATE TABLE IF NOT EXISTS gfilt(
            id INTEGER PRIMARY KEY AUTOINCREMENT, gid INTEGER, keyword TEXT, reply TEXT
        );
        CREATE INDEX IF NOT EXISTS ix_gfilt ON gfilt(gid, keyword);
        """)
        self.c.execute("PRAGMA journal_mode=WAL")
        self.c.execute("PRAGMA synchronous=NORMAL")
        self.c.commit()

    # ---- پایه ----
    def x(self, q, a=()):
        with self.lock:
            self.c.execute(q, a)
            self.c.commit()

    def one(self, q, a=()):
        with self.lock:
            r = self.c.execute(q, a).fetchone()
        return r[0] if r else None

    def rows(self, q, a=()):
        with self.lock:
            return [dict(r) for r in self.c.execute(q, a).fetchall()]

    # ---- کاربران ----
    def upsert(self, u):
        t = now_iso()
        with self.lock:
            old = self.c.execute("SELECT id FROM users WHERE id=?", (u.id,)).fetchone()
            if old is None:
                self.c.execute(
                    "INSERT INTO users(id,name,username,joined,last_seen) VALUES(?,?,?,?,?)",
                    (u.id, u.first_name or "", u.username or "", t, t))
                self.c.commit()
                return True
            self.c.execute(
                "UPDATE users SET name=?,username=?,last_seen=? WHERE id=?",
                (u.first_name or "", u.username or "", t, u.id))
            self.c.commit()
            return False

    def touch(self, uid):
        self.x("UPDATE users SET last_seen=?,msgs=msgs+1 WHERE id=?", (now_iso(), uid))

    def get(self, uid):
        with self.lock:
            r = self.c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        return dict(r) if r else None

    def is_root(self, uid):
        return uid == ROOT_ADMIN

    def set_admin(self, uid, val=True):
        # ادمین ریشه همیشه ادمین می‌ماند و هرگز عزل نمی‌شود.
        if uid == ROOT_ADMIN:
            self.x("UPDATE users SET is_admin=1 WHERE id=?", (uid,))
            return
        self.x("UPDATE users SET is_admin=? WHERE id=?", (1 if val else 0, uid))

    def is_admin(self, uid):
        if uid == ROOT_ADMIN:
            return True
        r = self.get(uid)
        return bool(r and r["is_admin"])

    def admins(self):
        return [r["id"] for r in self.rows("SELECT id FROM users WHERE is_admin=1")]

    # ---- kv / شمارنده اتمیک ----
    def kv(self, k, d=""):
        v = self.one("SELECT value FROM kv WHERE key=?", (k,))
        return v if v is not None else d

    def setkv(self, k, v):
        self.x("INSERT OR REPLACE INTO kv(key,value) VALUES(?,?)", (k, str(v)))

    def bump(self, k, n=1):
        with self.lock:
            self.c.execute(
                "INSERT INTO kv(key,value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=CAST(value AS INTEGER)+?",
                (k, str(n), n))
            self.c.commit()

    def log(self, uid, kind, info=""):
        self.x("INSERT INTO events(ts,uid,kind,info) VALUES(?,?,?,?)", (now_iso(), uid, kind, str(info)[:300]))

    def events(self, n=20):
        return self.rows("SELECT * FROM events ORDER BY id DESC LIMIT ?", (n,))

    # ---- تنظیمات کاربر ----
    def pref(self, uid, k, d=None):
        try:
            return json.loads(self.get(uid)["prefs"]).get(k, d)
        except Exception:
            return d

    def setpref(self, uid, k, v):
        with self.lock:
            r = self.c.execute("SELECT prefs FROM users WHERE id=?", (uid,)).fetchone()
            if not r:
                return
            p = json.loads(r[0] or "{}")
            p[k] = v
            self.c.execute("UPDATE users SET prefs=? WHERE id=?", (json.dumps(p, ensure_ascii=False), uid))
            self.c.commit()

    def charge(self, uid):
        """شمارش سهمیه روزانه به‌صورت اتمیک (بدون race)."""
        t = today()
        with self.lock:
            self.c.execute(
                "UPDATE users SET day_count=CASE WHEN day=? THEN day_count+1 ELSE 1 END, day=? WHERE id=?",
                (t, t, uid))
            self.c.commit()
            r = self.c.execute("SELECT day_count FROM users WHERE id=?", (uid,)).fetchone()
        return r[0] if r else 1

    # ---- حافظه گفتگو ----
    def add_msg(self, uid, role, content):
        with self.lock:
            self.c.execute("INSERT INTO msgs(uid,role,content,ts) VALUES(?,?,?,?)",
                           (uid, role, (content or "")[:6000], now_iso()))
            self.c.execute(
                "DELETE FROM msgs WHERE uid=? AND id NOT IN "
                "(SELECT id FROM msgs WHERE uid=? ORDER BY id DESC LIMIT ?)",
                (uid, uid, DB_HISTORY_KEEP))
            self.c.commit()

    def history(self, uid, n=None):
        n = n or HISTORY_LIMIT
        r = self.rows("SELECT role,content FROM msgs WHERE uid=? ORDER BY id DESC LIMIT ?", (uid, n))
        r.reverse()
        return r

    def clear_history(self, uid):
        self.x("DELETE FROM msgs WHERE uid=?", (uid,))

    # ---- بازی‌ها ----
    def game(self, uid, typ):
        r = self.one("SELECT data FROM games WHERE uid=? AND type=?", (uid, typ))
        return json.loads(r) if r else None

    def setgame(self, uid, typ, data):
        self.x("INSERT OR REPLACE INTO games(uid,type,data,ts) VALUES(?,?,?,?)",
               (uid, typ, json.dumps(data, ensure_ascii=False), now_iso()))

    def delgame(self, uid, typ):
        self.x("DELETE FROM games WHERE uid=? AND type=?", (uid, typ))

    # ---- تیکت ----
    def ticket_open(self, uid, cat="عمومی"):
        t = now_iso()
        self.x("INSERT INTO tickets(uid,opened,last,cat,status) VALUES(?,?,?,?,'open')", (uid, t, t, cat))
        return self.one("SELECT last_insert_rowid()")

    def ticket_touch(self, tid):
        self.x("UPDATE tickets SET last=? WHERE id=?", (now_iso(), tid))

    def ticket_close(self, tid):
        self.x("UPDATE tickets SET status='closed' WHERE id=?", (tid,))

    def ticket_latest(self, uid):
        return self.one("SELECT id FROM tickets WHERE uid=? AND status='open' ORDER BY id DESC LIMIT 1", (uid,))

    def map_reply(self, mid, uid, tid):
        self.x("INSERT OR REPLACE INTO rmap(mid,uid,tid) VALUES(?,?,?)", (mid, uid, tid))

    def get_map(self, mid):
        with self.lock:
            r = self.c.execute("SELECT uid,tid FROM rmap WHERE mid=?", (mid,)).fetchone()
        return dict(r) if r else None

    # ---- گروه/کانال (هندلرها در قسمت ۴) ----
    def group_upsert(self, chat):
        t = now_iso()
        with self.lock:
            old = self.c.execute("SELECT gid FROM groups WHERE gid=?", (chat.id,)).fetchone()
            if old is None:
                self.c.execute("INSERT INTO groups(gid,title,username,added) VALUES(?,?,?,?)",
                               (chat.id, chat.title or "", getattr(chat, "username", "") or "", t))
            else:
                self.c.execute("UPDATE groups SET title=?,username=?,active=1 WHERE gid=?",
                               (chat.title or "", getattr(chat, "username", "") or "", chat.id))
            self.c.commit()

    def group_left(self, gid):
        self.x("UPDATE groups SET active=0 WHERE gid=?", (gid,))

    def gsettings(self, gid):
        r = self.one("SELECT settings FROM groups WHERE gid=?", (gid,))
        s = dict(GROUP_DEFAULTS)
        try:
            s.update(json.loads(r or "{}"))
        except Exception:
            pass
        return s

    def gset(self, gid, k, v):
        with self.lock:
            r = self.c.execute("SELECT settings FROM groups WHERE gid=?", (gid,)).fetchone()
            try:
                s = json.loads(r[0]) if r and r[0] else {}
            except Exception:
                s = {}
            s[k] = v
            if r is None:
                self.c.execute("INSERT INTO groups(gid,title,added,settings) VALUES(?,?,?,?)",
                               (gid, "", now_iso(), json.dumps(s, ensure_ascii=False)))
            else:
                self.c.execute("UPDATE groups SET settings=? WHERE gid=?",
                               (json.dumps(s, ensure_ascii=False), gid))
            self.c.commit()

    def warn_add(self, gid, uid, reason=""):
        with self.lock:
            r = self.c.execute("SELECT n,reasons FROM warns WHERE gid=? AND uid=?", (gid, uid)).fetchone()
            if r is None:
                self.c.execute("INSERT INTO warns(gid,uid,n,reasons,ts) VALUES(?,?,1,?,?)",
                               (gid, uid, reason[:120], now_iso()))
                self.c.commit()
                return 1
            n = r[0] + 1
            reasons = (r[1] + " | " + reason)[:400] if reason else r[1]
            self.c.execute("UPDATE warns SET n=?,reasons=?,ts=? WHERE gid=? AND uid=?",
                           (n, reasons, now_iso(), gid, uid))
            self.c.commit()
            return n

    def warn_reset(self, gid, uid):
        self.x("DELETE FROM warns WHERE gid=? AND uid=?", (gid, uid))

    def warn_count(self, gid, uid):
        return self.one("SELECT n FROM warns WHERE gid=? AND uid=?", (gid, uid)) or 0

    def gfilt_set(self, gid, keyword, reply):
        kw = norm(keyword).lower().strip()[:60]
        self.x("DELETE FROM gfilt WHERE gid=? AND keyword=?", (gid, kw))
        self.x("INSERT INTO gfilt(gid,keyword,reply) VALUES(?,?,?)", (gid, kw, reply[:1500]))

    def gfilt_get(self, gid, text):
        s = norm(text).lower()
        for r in self.rows("SELECT keyword,reply FROM gfilt WHERE gid=?", (gid,)):
            if r["keyword"] and r["keyword"] in s:
                return r["reply"]
        return None

db = DB(DB_PATH)

# ============================================================
# MEMORY GUARD — کش رسانه با سقف رم (LRU)
# ============================================================
class MediaCache:
    """کش عکس/GIF در رم با بودجه مشخص؛ قدیمی‌ها خودکار حذف می‌شوند."""
    def __init__(self, budget_mb):
        self.budget = int(budget_mb) * 1024 * 1024
        self.used = 0
        self.d = OrderedDict()
        self.lock = threading.Lock()

    def set(self, uid, key, data):
        if not data:
            return
        k = (uid, key)
        with self.lock:
            old = self.d.pop(k, None)
            if old is not None:
                self.used -= len(old)
            if len(data) > self.budget // 2:      # رسانه غول‌پیکر اصلاً کش نشود
                return
            self.d[k] = data
            self.used += len(data)
            while self.used > self.budget and self.d:
                _, v = self.d.popitem(last=False)
                self.used -= len(v)

    def get(self, uid, key):
        k = (uid, key)
        with self.lock:
            v = self.d.get(k)
            if v is not None:
                self.d.move_to_end(k)
            return v

    def drop_user(self, uid):
        with self.lock:
            for k in [k for k in self.d if k[0] == uid]:
                self.used -= len(self.d.pop(k))

MEDIA = MediaCache(MEDIA_BUDGET_MB)

def ram_mb():
    """مصرف رم فعلی (اگر psutil نبود، از /proc می‌خواند)."""
    try:
        import psutil
        return psutil.Process().memory_info().rss / (1024 * 1024)
    except Exception:
        try:
            with open("/proc/self/status") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        return int(line.split()[1]) / 1024
        except Exception:
            pass
    return 0.0

# ============================================================
# ECONOMY BASE — سطح/لقب/نوار پیشرفت
# ============================================================
TITLES = ["تازه‌وارد 🌱", "کنجکاو 👀", "فعال ⚡", "حرفه‌ای 🔥", "استاد 🧠", "افسانه 👑", "خدای ربات 🌌"]

def lvl(xp):
    return min(90, int((max(0, xp) / 40) ** 0.5) + 1)

def title_of(xp):
    return TITLES[min(len(TITLES) - 1, lvl(xp) // 10)]

def bar(cur, mx, n=10):
    f = max(0, min(n, int(cur / max(mx, 1) * n)))
    return "▰" * f + "▱" * (n - f)

# ============================================================
# BASE HELPERS — کیبورد، ارسال امن، حالت‌ها، رسانه
# ============================================================
def kb(rows):
    return InlineKeyboardMarkup([[InlineKeyboardButton(t, callback_data=d) for t, d in row] for row in rows])

def back_kb():
    return kb([[("🔙 منوی اصلی", "m:main")]])

def main_kb(uid):
    rows = [
        [("💬 هوش مصنوعی", "m:chat"), ("🪄 جادوی AI", "m:magic")],
        [("🎨 عکس بساز", "m:image"), ("🎞 GIF بساز", "m:gif")],
        [("🎮 بازی‌ها", "m:games"), ("🧰 ابزارها", "m:tools")],
        [("👤 میز کار", "m:desk"), ("🆘 پشتیبانی", "m:support")],
        [("🎁 جایزه روزانه", "m:daily"), ("🏆 برترین‌ها", "m:top")],
        [("🪪 پروفایل", "m:profile"), ("⚙️ تنظیمات", "m:set")],
        [("👥 گروه و کانال", "m:groups"), ("📖 راهنما", "m:help")],
    ]
    if db.is_admin(uid):
        rows.append([("🛠 پنل مدیریت", "m:admin")])
    return kb(rows)

def support_kb():
    return kb([[("🔚 پایان گفت‌وگو", "sup:close")], [("🔙 منو", "m:main")]])

def offer_support_kb():
    return kb([[("🆘 ارسال به پشتیبانی", "ask:sup")], [("🔙 منو", "m:main")]])

def split_text(t, n=3500):
    """تکه‌کردن امن متن (باگ rfind=-1 و برش وسط مارک‌داون رفع شد)."""
    t = t or "…"
    out = []
    while len(t) > n:
        c = t.rfind("\n", 0, n)
        if c < n // 2:
            c = t.rfind(" ", 0, n)
        if c < n // 2:
            c = n
        out.append(t[:c])
        t = t[c:].lstrip("\n")
    if t:
        out.append(t)
    return out

def to_html(t):
    """مارک‌داون ساده → HTML امن تلگرام (رفع خطاهای parse نسخه قبل)."""
    parts = (t or "").split("```")
    out = []
    for i, p in enumerate(parts):
        if i % 2:  # داخل بلوک کد
            first, _, rest = p.partition("\n")
            body = rest if re.fullmatch(r"[A-Za-z0-9_+\-]{0,20}", first.strip()) else p
            out.append("<pre>" + html.escape(body.strip("\n")) + "</pre>")
        else:
            e = html.escape(p)
            e = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", e)
            e = re.sub(r"\*\*([^*\n]+)\*\*", r"<b>\1</b>", e)
            out.append(e)
    return "".join(out)

async def send_long(message, text, reply_markup=None):
    text = clean_model_output(text)
    parts = split_text(text)
    for i, p in enumerate(parts):
        mk = reply_markup if i == len(parts) - 1 else None
        try:
            await message.reply_text(to_html(p), parse_mode="HTML", reply_markup=mk, disable_web_page_preview=True)
        except BadRequest:
            try:
                await message.reply_text(p, reply_markup=mk, disable_web_page_preview=True)
            except TelegramError:
                pass

async def safe_delete(msg):
    try:
        await msg.delete()
    except Exception:
        pass

async def notify_admin(context, text):
    try:
        await context.bot.send_message(ROOT_ADMIN, text)
    except Exception:
        pass

def user_lock(context, uid):
    locks = context.bot_data.setdefault("locks", {})
    if uid not in locks:
        if len(locks) > 4000:                     # مهار رشد رم
            for k in list(locks)[:2000]:
                if not locks[k].locked():
                    locks.pop(k, None)
        locks[uid] = asyncio.Lock()
    return locks[uid]

def set_mode(context, mode, **data):
    context.user_data["mode"] = mode
    context.user_data.setdefault("md", {}).update(data)

def clear_mode(context):
    context.user_data["mode"] = ""
    context.user_data["md"] = {}

def get_mode(context):
    return context.user_data.get("mode", "")

def ffmpeg_ok():
    return shutil.which("ffmpeg") is not None

async def ffmpeg_convert(data, in_ext, out_ext, args, timeout=150):
    if not ffmpeg_ok():
        raise RuntimeError("ffmpeg نصب نیست")
    if len(data) > MAX_FILE_MB * 1024 * 1024:
        raise RuntimeError(f"ورودی بزرگ‌تر از {MAX_FILE_MB}MB است")
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, f"in.{in_ext}")
        dst = os.path.join(td, f"out.{out_ext}")
        with open(src, "wb") as f:
            f.write(data)
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-threads", "2", "-i", src] + args + [dst]
        proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            _, err = await asyncio.wait_for(proc.communicate(), timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            raise RuntimeError("زمان پردازش رسانه تمام شد")
        if proc.returncode != 0 or not os.path.exists(dst):
            raise RuntimeError(err.decode(errors="ignore")[-300:])
        if os.path.getsize(dst) > MAX_FILE_MB * 1024 * 1024:
            raise RuntimeError("خروجی رسانه بیش از حد بزرگ شد")
        with open(dst, "rb") as f:
            return f.read()

async def tg_bytes(file, max_mb=None):
    max_mb = max_mb or MAX_FILE_MB
    if file.file_size and file.file_size > max_mb * 1024 * 1024:
        raise RuntimeError(f"فایل بزرگ‌تر از {max_mb}MB است")
    return bytes(await file.download_as_bytearray())

# ---- کش ادمین گروه‌ها (کاهش فشار API) ----
GADMIN_CACHE = {}   # (gid,uid) -> (ts, bool)

async def is_group_admin(context, gid, uid):
    if uid == ROOT_ADMIN:
        return True
    k = (gid, uid)
    now = time.time()
    hit = GADMIN_CACHE.get(k)
    if hit and now - hit[0] < 300:
        return hit[1]
    try:
        m = await context.bot.get_chat_member(gid, uid)
        ok = m.status in ("administrator", "creator")
    except Exception:
        ok = False
    if len(GADMIN_CACHE) > 6000:
        GADMIN_CACHE.clear()
    GADMIN_CACHE[k] = (now, ok)
    return ok

# ============================================================
# SAFE CALC — ماشین‌حساب امن (باگ whitelist و توان رفع شد)
# ============================================================
CALC_FUNCS = {
    "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "log": math.log10, "ln": math.log, "abs": abs, "round": round, "pow": pow,
    "floor": math.floor, "ceil": math.ceil,
}
_CALC_NODES = (
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Call, ast.Name, ast.Load,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod, ast.FloorDiv, ast.USub, ast.UAdd,
)

def _const_val(n):
    """ارزش عبارت کاملاً ثابت (برای سقف توان)؛ اگر غیرثابت/خطرناک بود None."""
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
        return n.value
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
        v = _const_val(n.operand)
        return None if v is None else (-v if isinstance(n.op, ast.USub) else v)
    if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.FloorDiv, ast.Pow)):
        a, b = _const_val(n.left), _const_val(n.right)
        if a is None or b is None:
            return None
        try:
            if isinstance(n.op, ast.Add): return a + b
            if isinstance(n.op, ast.Sub): return a - b
            if isinstance(n.op, ast.Mult): return a * b
            if isinstance(n.op, ast.Div): return a / b
            if isinstance(n.op, ast.Mod): return a % b
            if isinstance(n.op, ast.FloorDiv): return a // b
            if isinstance(n.op, ast.Pow):
                if abs(b) > 64 or abs(a) > 10 ** 6:
                    return None
                return a ** b
        except Exception:
            return None
    return None

def safe_calc(expr):
    e = norm(expr).strip().lower().replace("^", "**").replace("×", "*").replace("÷", "/")
    e = re.sub(r"\bpi\b", str(math.pi), e).replace("π", str(math.pi))
    if not e or len(e) > 120 or not re.search(r"\d", e):
        return None
    if re.search(r"[^\w\s\.\+\-\*/%\(\),]", e):
        return None
    try:
        node = ast.parse(e, mode="eval")
        for n in ast.walk(node):
            if not isinstance(n, _CALC_NODES):
                return None
            if isinstance(n, ast.Call):
                if not isinstance(n.func, ast.Name) or n.func.id not in CALC_FUNCS:
                    return None
                if n.keywords or len(n.args) > 2:
                    return None
                if n.func.id == "pow":
                    if len(n.args) != 2:
                        return None
                    pv = _const_val(n.args[1])
                    if pv is None or abs(pv) > 64:
                        return None
            elif isinstance(n, ast.Name):
                if n.id not in CALC_FUNCS and n.id != "e":
                    return None
            elif isinstance(n, ast.Constant):
                if not isinstance(n.value, (int, float)):
                    return None
                if isinstance(n.value, int) and n.value.bit_length() > 4096:
                    return None
            elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow):
                pv = _const_val(n.right)
                if pv is None or abs(pv) > 64:
                    return None
        v = eval(compile(node, "<calc>", "eval"), {"__builtins__": {}}, {**CALC_FUNCS, "e": math.e})
        if isinstance(v, float):
            if math.isnan(v) or math.isinf(v):
                return None
            return round(v, 8)
        if isinstance(v, int) and v.bit_length() > 4096:
            return None
        return v
    except Exception:
        return None

# ============================================================
# SMALL UTILS — عدد به حروف، رنگ
# ============================================================
def num2fa(n):
    if n == 0:
        return "صفر"
    if n < 0:
        return "منفی " + num2fa(-n)
    if n >= 10 ** 12:
        return "عدد خیلی بزرگ است"
    y = ["", "یک", "دو", "سه", "چهار", "پنج", "شش", "هفت", "هشت", "نه"]
    d = ["ده", "یازده", "دوازده", "سیزده", "چهارده", "پانزده", "شانزده", "هفده", "هجده", "نوزده"]
    t = ["", "", "بیست", "سی", "چهل", "پنجاه", "شصت", "هفتاد", "هشتاد", "نود"]
    h = ["", "صد", "دویست", "سیصد", "چهارصد", "پانصد", "ششصد", "هفتصد", "هشتصد", "نهصد"]
    def three(x):
        p = []
        if x >= 100:
            p.append(h[x // 100]); x %= 100
        if 10 <= x < 20:
            p.append(d[x - 10])
        else:
            if x >= 20:
                p.append(t[x // 10]); x %= 10
            if x:
                p.append(y[x])
        return " و ".join(p)
    out = []
    for val, name in [(10 ** 9, "میلیارد"), (10 ** 6, "میلیون"), (1000, "هزار")]:
        if n >= val:
            out.append(three(n // val) + " " + name); n %= val
    if n:
        out.append(three(n))
    return " و ".join(out)

def hex2rgb(h):
    """باگ نسخه قبل: HSL بدون Hue بود → حالا HSL کامل."""
    h = (h or "").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6 or not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        return None
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    mx, mn = max(r, g, b) / 255, min(r, g, b) / 255
    l = (mx + mn) / 2
    if mx == mn:
        hue = 0.0
        s = 0.0
    else:
        dd = mx - mn
        s = dd / (2 - mx - mn if l > 0.5 else mx + mn)
        rr, gg, bb = r / 255, g / 255, b / 255
        if mx == rr:
            hue = (gg - bb) / dd + (6 if gg < bb else 0)
        elif mx == gg:
            hue = (bb - rr) / dd + 2
        else:
            hue = (rr - gg) / dd + 4
        hue *= 60
    return f"RGB({r},{g},{b}) | HSL({round(hue)}°, {round(s * 100)}%, {round(l * 100)}%)"

# ============================================================
# TEXTS — خوش‌آمد و راهنما
# ============================================================
WELCOME_DEFAULT = (
    f"🤖 به {BOT_NAME_FA} | {BOT_NAME} خوش آمدی!\n"
    "من یک دستیار کامل فارسی‌ام:\n"
    "💬 گفت‌وگوی هوشمند و دقیق\n"
    "🎨 ساخت عکس حرفه‌ای\n"
    "🎞 ساخت GIF واقعی\n"
    "🎭 استیکر ثابت و متحرک\n"
    "🎮 بازی و اقتصاد سکه\n"
    "🧰 ده‌ها ابزار کاربردی\n"
    "👥 مدیریت گروه و کانال\n"
    "🆘 پشتیبانی مستقیم\n"
    "هر چی می‌خواهی بگو یا از منو انتخاب کن 👇"
)

HELP_SHORT = (
    "📖 راهنمای سریع:\n"
    "/start منو | /support پشتیبانی | /clear پاک‌کردن حافظه\n"
    "/imagine توضیح — عکس | /gif توضیح — گیف | /say متن — صدا\n"
    "/games بازی‌ها | /tools ابزارها | /profile پروفایل | /daily جایزه\n"
    "نکته: لازم نیست دستور بلد باشی؛ فقط حرف بزن. 🙂"
)# ============================================================
# PART 2 — AI / IMAGE / GIF / STICKER / VOICE ENGINE  (قسمت ۲/۵)
# ============================================================
from telegram import InputFile, InputMediaPhoto

def _http():
    if HTTP is None:
        raise RuntimeError("HTTP هنوز راه‌اندازی نشده")
    return HTTP

async def _award(context, uid, xp=0, coins=0):
    """پاداش مستقل از ترتیب قسمت‌ها: اگر award (قسمت ۳) بود همان، وگرنه اعمال مستقیم."""
    fn = globals().get("award")
    if callable(fn):
        try:
            await fn(context, uid, xp=xp, coins=coins)
            return
        except Exception:
            pass
    if xp or coins:
        db.x("UPDATE users SET xp=xp+?,coins=coins+? WHERE id=?", (xp, coins, uid))

# ---------------- PERSONAS / MAGIC ----------------
PERSONAS = {
    "default": ("🤖 پیش‌فرض", "دستیار دقیق، کامل و فارسی‌زبان."),
    "friendly": ("😄 رفیق", "رفیق صمیمی، خودمونی، گرم و شوخ."),
    "formal": ("🎩 رسمی", "بسیار رسمی و اداری، بدون شوخی."),
    "poet": ("🌹 شاعر", "ادبی و شعرگونه پاسخ بده، گاهی بیت بیاور."),
    "teacher": ("🧑‍🏫 معلم", "قدم‌به‌قدم با مثال آموزش بده و آخر یک سؤال کنترل بپرس."),
    "philosopher": ("🦉 فیلسوف", "عمیق، تحلیلی و با پرسش‌های فکری."),
    "coach": ("💪 مربی", "انگیزشی و عمل‌گرا؛ برنامه عملی بده."),
    "hacker": ("🛡 هکر اخلاقی", "متخصص امنیت فقط با اهداف آموزشی و دفاعی."),
    "kid": ("🧒 کودک", "ساده، شاد و امن برای بچه‌ها."),
    "comedian": ("🎭 کمدین", "طنزپرداز ولی جواب درست و مفید بده."),
    "coder": ("💻 مهندس ارشد", "کد کامل، اجراپذیر، تمیز و حرفه‌ای بنویس."),
    "doctor": ("🩺 مشاور سلامت", "اطلاعات عمومی سلامت بده؛ بگو جایگزین پزشک نیستی."),
    "researcher": ("🔬 پژوهشگر", "منظم، منبع‌محور، با تفکیک واقعیت از گمان."),
    "lawyer": ("⚖️ مشاور حقوقی", "اطلاعات حقوقی عمومی بده؛ بگو جایگزین وکیل نیستی."),
    "calm": ("🫂 همراه آرام", "همدل، آرام و بدون قضاوت؛ کوتاه و گرم جواب بده."),
}

AI_MAGIC = {
    "sum": ("📝 خلاصه‌ساز", "متن را نکته‌به‌نکته و دقیق فارسی خلاصه کن."),
    "tr": ("🌐 مترجم", "فارسی را به انگلیسی روان و بقیه زبان‌ها را به فارسی روان ترجمه کن. فقط ترجمه."),
    "rew": ("✍️ بازنویس", "متن را روان‌تر، منسجم‌تر و حرفه‌ای‌تر بازنویسی کن."),
    "email": ("📧 ایمیل‌نویس", "ایمیل حرفه‌ای با موضوع، متن و امضا بنویس."),
    "code": ("💻 کدنویس", "کد کامل و اجراپذیر با توضیح کوتاه بنویس."),
    "debug": ("🐞 دیباگر", "باگ را پیدا کن، علت را بگو و نسخه اصلاح‌شده کامل بده."),
    "explain": ("🔍 توضیح کد", "کد را خط‌به‌خط به زبان ساده توضیح بده."),
    "regex": ("🧩 Regexساز", "regex دقیق با توضیح و مثال بده."),
    "idea": ("💡 ایده‌پرداز", "۱۰ ایده خلاقانه، غیرتکراری و عملی بده."),
    "story": ("📖 داستان‌نویس", "داستان کوتاه جذاب فارسی بنویس."),
    "poem": ("🌹 شعرنو", "شعر نو یا کلاسیک زیبا بسرای."),
    "resume": ("📄 رزومه‌ساز", "رزومه حرفه‌ای و ATS-friendly بساز."),
    "letter": ("🏢 نامه اداری", "نامه رسمی اداری فارسی بنویس."),
    "debate": ("⚖️ مناظره", "هر دو طرف موضوع را قوی و منصفانه استدلال کن."),
    "eli5": ("🧒 ساده‌ساز", "موضوع را مثل بچه ۵ ساله ساده توضیح بده."),
    "socratic": ("❓ سقراط", "فقط سؤال بپرس تا کاربر خودش به جواب برسد."),
    "interview": ("🎤 مصاحبه‌گر", "مصاحبه شغلی بگیر، سؤال بپرس و فیدبک بده."),
    "lang": ("🗣 معلم زبان", "مکالمه آموزش زبان؛ غلط‌های کاربر را اصلاح کن."),
    "listen": ("🫂 همدل", "شنونده همدل باش؛ جایگزین متخصص نیستی."),
    "biz": ("📈 مشاور کسب‌وکار", "تحلیل بازار، استراتژی و برنامه عملی بده."),
    "fit": ("🏋️ مربی بدن", "برنامه تمرین/تغذیه عمومی بده؛ پزشک نیستی."),
    "chef": ("🍳 آشپز", "با مواد موجود دستور پخت دقیق بده."),
    "travel": ("✈️ برنامه سفر", "برنامه سفر روزبه‌روز با هزینه تقریبی بده."),
    "caption": ("📸 کپشن اینستا", "کپشن جذاب + ۱۵ هشتگ فارسی/انگلیسی بده."),
    "seo": ("🔎 سئو", "تحلیل سئو، کلمات کلیدی و پیشنهاد بهبود بده."),
    "sql": ("🗄 SQL", "کوئری SQL دقیق با توضیح بنویس."),
    "excel": ("📊 اکسل", "فرمول اکسل دقیق با مثال بده."),
    "git": ("🌿 گیت", "دستور git و رفع مشکل را توضیح بده."),
    "linux": ("🐧 لینوکس", "دستور لینوکس و رفع خطا را بده."),
    "dream": ("🌙 تعبیر خواب", "تعبیر نمادین و سرگرم‌کننده بده؛ بگو قطعی نیست."),
    "yt": ("🎬 سناریو ویدیو", "سناریو کوتاه ویدیو با قلاب اول، بدنه و دعوت به اقدام بنویس."),
    "ads": ("📣 متن تبلیغاتی", "۵ متن تبلیغاتی کوتاه، متفاوت و متقاعدکننده بنویس."),
    "brand": ("🏷 نام برند", "۱۰ نام برند خلاق با دلیل کوتاه و بررسی تلفظ بده."),
    "plan": ("🗓 برنامه مطالعه", "برنامه مطالعه/کار هفتگی واقع‌بینانه و قابل اجرا بده."),
}

# ---------------- IMAGE STYLES / SIZES ----------------
IMG_STYLES = {
    "real": ("🎬 واقع‌گرایانه", "photorealistic, cinematic lighting, ultra detailed, natural colors, 8k"),
    "portrait": ("👤 پرتره استودیویی", "professional studio portrait, 85mm lens, shallow depth of field, softbox lighting, bokeh background"),
    "anime": ("🌸 انیمه", "anime style, vibrant colors, clean lineart, studio quality"),
    "3d": ("🧊 سه‌بعدی", "3d render, octane render, high detail, studio lighting, subsurface scattering"),
    "logo": ("🏷 لوگو", "minimal vector logo, flat design, clean, professional branding, white background"),
    "poster": ("🖼 پوستر", "movie poster style, dramatic composition, bold typography space"),
    "wall": ("📱 والپیپر", "wallpaper, aesthetic, high resolution, beautiful composition"),
    "cyber": ("🌃 سایبرپانک", "cyberpunk, neon lights, futuristic, rainy street, blade runner mood"),
    "pixel": ("👾 پیکسل", "pixel art, retro game style, 16bit, limited palette"),
    "oil": ("🎨 نقاشی رنگ‌روغن", "oil painting, classical art, visible brush strokes, masterpiece"),
    "water": ("💧 آبرنگ", "watercolor painting, soft washes, paper texture, delicate"),
    "sketch": ("✏️ طراحی مدادی", "pencil sketch, graphite shading, hand drawn, detailed linework"),
    "fantasy": ("🐉 فانتزی", "epic fantasy art, magical atmosphere, detailed concept art"),
    "product": ("📦 محصول", "product photography, clean studio background, soft reflections, commercial quality"),
    "food": ("🍽 غذا", "food photography, appetizing, macro detail, natural window light"),
    "arch": ("🏛 معماری", "architectural photography, wide angle, golden hour, symmetrical composition"),
}
IMG_SIZES = {"square": (1.0, 1.0), "portrait": (0.78, 1.0), "landscape": (1.0, 0.78),
             "wide": (1.0, 0.5625), "story": (0.5625, 1.0)}
IMG_SIZE_FA = {"auto": "خودکار", "square": "مربع", "portrait": "عمودی", "landscape": "افقی",
               "wide": "عریض", "story": "استوری"}

def pick_size(prompt, key="auto", base=1024):
    if key not in IMG_SIZES or key == "auto":
        t = norm(prompt or "").lower()
        if re.search(r"(عمودی|پرتره|استوری|تمام.?قد|portrait|vertical|story)", t):
            key = "portrait"
        elif re.search(r"(افقی|واید|پانوراما|بنر|landscape|wide|banner)", t):
            key = "landscape"
        elif re.search(r"(والپیپر|wallpaper)", t):
            key = "story"
        else:
            key = "square"
    rw, rh = IMG_SIZES.get(key, (1.0, 1.0))
    w = max(256, min(1536, int(base * rw) // 8 * 8))
    h = max(256, min(1536, int(base * rh) // 8 * 8))
    return w, h

# ---------------- واژه‌نامه تصویر (درک دقیق فارسی) ----------------
FA_IMG_WORDS = {
    "مرد": "man", "آقا": "man", "زن": "woman", "خانم": "woman", "دختر": "young woman",
    "پسر": "young man", "کودک": "child", "بچه": "child", "نوزاد": "baby",
    "پیرمرد": "old man", "پیرزن": "old woman", "جوان": "young", "ورزشکار": "athlete",
    "گربه": "cat", "سگ": "dog", "اسب": "horse", "شیر": "lion", "ببر": "tiger",
    "پرنده": "bird", "اژدها": "dragon", "ماهی": "fish", "پروانه": "butterfly",
    "ماشین": "car", "خودرو": "car", "موتور": "motorcycle", "هواپیما": "airplane",
    "کشتی": "ship", "قطار": "train", "دوچرخه": "bicycle",
    "شهر": "city", "خیابان": "street", "خانه": "house", "اتاق": "room", "کاخ": "palace",
    "مسجد": "mosque", "قلعه": "castle", "پل": "bridge", "بازار": "bazaar",
    "جنگل": "forest", "دریا": "sea", "اقیانوس": "ocean", "ساحل": "beach", "کوه": "mountain",
    "بیابان": "desert", "کویر": "desert", "رودخانه": "river", "آبشار": "waterfall",
    "گل": "flower", "درخت": "tree", "باغ": "garden", "آسمان": "sky", "ابر": "cloud",
    "ستاره": "star", "ماه": "moon", "خورشید": "sun", "فضا": "space", "کهکشان": "galaxy",
    "سیاره": "planet", "برف": "snow", "باران": "rain", "آتش": "fire", "آب": "water",
    "قرمز": "red", "آبی": "blue", "سبز": "green", "زرد": "yellow", "سیاه": "black",
    "سفید": "white", "طلایی": "golden", "نقره": "silver", "بنفش": "purple",
    "نارنجی": "orange", "صورتی": "pink", "قهوه": "brown",
    "زیبا": "beautiful", "قدیمی": "vintage", "مدرن": "modern", "لوکس": "luxury",
    "بزرگ": "large", "کوچک": "small", "خندان": "smiling", "غمگین": "sad",
    "آرام": "calm", "قوی": "strong", "شجاع": "brave",
    "لباس": "clothing", "کت": "suit", "پیراهن": "shirt", "کلاه": "hat",
    "عینک": "glasses", "کفش": "shoes", "traditional": "traditional",
    "شب": "night", "روز": "day", "غروب": "sunset", "طلوع": "sunrise", "مه": "fog",
    "نور": "light", "سایه": "shadow", "کتاب": "book", "میز": "table", "صندلی": "chair",
    "غذا": "food", "کیک": "cake", "میوه": "fruit", "ورزش": "sport", "فوتبال": "football",
    "موسیقی": "music", "گیتار": "guitar", "رقص": "dance", "لوگو": "logo",
    "پوستر": "poster", "والپیپر": "wallpaper", "نقاشی": "painting", "طراحی": "drawing",
}
FA_IMG_PHRASES = [("تمام قد", "full body"), ("تمام‌قد", "full body"), ("نمای نزدیک", "close-up"),
                  ("نمای باز", "wide shot"), ("رنگ روغن", "oil painting"), ("سه بعدی", "3d render")]
_SUBJECT_KEYS = ("مرد", "آقا", "زن", "خانم", "دختر", "پسر", "کودک", "بچه", "نوزاد",
                 "پیرمرد", "پیرزن", "گربه", "سگ", "اسب", "شیر", "ببر", "پرنده", "اژدها",
                 "ماشین", "خودرو")
_PLURAL = {"man": "men|man", "woman": "women|woman", "young woman": "young women|young woman",
           "young man": "young men|young man", "child": "children|child", "baby": "babies|baby",
           "old man": "old men|old man", "old woman": "old women|old woman",
           "cat": "cats|cat", "dog": "dogs|dog", "horse": "horses|horse", "lion": "lions|lion",
           "tiger": "tigers|tiger", "bird": "birds|bird", "dragon": "dragons|dragon", "car": "cars|car"}
_PEOPLE_SUB = {"man", "woman", "young woman", "young man", "child", "baby", "old man", "old woman"}
_PEOPLE_EN = ("man", "men", "woman", "women", "girl", "boy", "child", "baby", "person",
              "people", "portrait", "face", "lady", "guy", "kid", "teen", "elderly", "human")

def fa_subjects(t):
    """موضوع‌های حیاتی جملهٔ فارسی (نباید در ترجمه گم شوند)."""
    s = norm(t or "").lower()
    out = []
    for k in _SUBJECT_KEYS:
        if re.search(r"(?<![\w\u0600-\u06FF])" + re.escape(k) + r"(?![\w\u0600-\u06FF])", s):
            en = FA_IMG_WORDS.get(k)
            if en and en not in out:
                out.append(en)
    return out

def has_people(fa_text, en_text=""):
    if set(fa_subjects(fa_text)) & _PEOPLE_SUB:
        return True
    e = (en_text or "").lower()
    return any(re.search(r"\b" + w + r"\b", e) for w in _PEOPLE_EN)

def _fallback_translate(t):
    """ترجمهٔ آفلاین و امن: موضوع هرگز عوض نمی‌شود."""
    s = norm(t or "").lower()
    out, seen = [], set()
    for fa, en in FA_IMG_PHRASES:
        if fa in s and en not in seen:
            out.append(en); seen.add(en)
    s = re.sub(r"[^\w\u0600-\u06FF\s]+", " ", s)
    for w in s.split():
        en = FA_IMG_WORDS.get(w)
        if en and en not in seen:
            out.append(en); seen.add(en)
    return ", ".join(out)

# ---------------- گارد محتوای تصویر ----------------
_SEX_EN = re.compile(r"\b(nude|nudes|naked|nsfw|porn|porno|pornographic|xxx|sex|sexual|sexy|erotic|erotica|fetish|topless|bottomless|genitals?|nipples?|penis|vagina|orgasm|hardcore|hentai|rule34)\b", re.I)
_SEX_FA = re.compile(r"(لخت|برهنه|بدون\s*لباس|بی\s*لباس|سکس|سکسی|جنسی|پورن|پورنو|شهوانی|برهنگی|آلت\s*تناسلی|آمیزش)")
_MINOR = re.compile(r"(کودک|بچه|طفل|نوجوان|دختربچه|پسربچه|زیر\s*18|\bchild\b|\bkid\b|\btoddler\b|\bminor\b|\bunderage\b|\bteen\b|\bteenager\b|\bloli\b|\bshota\b)", re.I)

def image_policy(prompt):
    t = norm(prompt or "")
    sexual = bool(_SEX_EN.search(t) or _SEX_FA.search(t))
    minor = bool(_MINOR.search(t))
    if sexual and minor:
        db.log(0, "policy", "blocked minor+sexual")
        return False, "⛔ این درخواست رد شد. ساخت محتوای جنسی از کودکان/نوجوانان به‌هیچ‌وجه انجام نمی‌شود."
    if sexual:
        return False, ("⛔ ساخت محتوای جنسی یا برهنه انجام نمی‌شود.\n"
                       "می‌توانم پرترهٔ هنری، فشن، ورزشی، سینمایی یا هر صحنهٔ غیرجنسی بسازم. 🙂")
    return True, ""

# ---------------- AI TEXT ----------------
def _poll_text_extract(r):
    t = (r.text or "").strip()
    try:
        j = r.json()
        if isinstance(j, dict):
            if "choices" in j:
                return (j["choices"][0]["message"].get("content") or "").strip()
            if "content" in j:
                return str(j["content"]).strip()
        if isinstance(j, str):
            return j.strip()
    except Exception:
        pass
    return t

async def ai_raw(msgs, max_tokens=1400, model=None, temperature=0.7, user_fa=None):
    """موتور هوش: کلید اختصاصی → موتور رایگان؛ با گارد زبان و تلاش مجدد."""
    h = _http()
    if user_fa is None:
        u = ""
        for m in reversed(msgs):
            if m.get("role") == "user":
                c = m.get("content")
                u = c if isinstance(c, str) else " ".join(
                    p.get("text", "") for p in c if isinstance(p, dict))
                break
        user_fa = is_fa(u)
    msgs = list(msgs)
    if user_fa:
        msgs = [{"role": "system", "content": LANG_RULE}] + msgs
    last_err = None
    async with SEM:
        for attempt in range(3):
            if AI_API_KEY:
                try:
                    payload = {"model": model or AI_MODEL, "messages": msgs,
                               "max_tokens": max_tokens, "temperature": temperature}
                    r = await h.post(AI_BASE_URL + "/chat/completions",
                                     headers={"Authorization": "Bearer " + AI_API_KEY},
                                     json=payload, timeout=90)
                    if r.status_code == 400 and "max_tokens" in (r.text or ""):
                        payload["max_completion_tokens"] = payload.pop("max_tokens")
                        r = await h.post(AI_BASE_URL + "/chat/completions",
                                         headers={"Authorization": "Bearer " + AI_API_KEY},
                                         json=payload, timeout=90)
                    if r.status_code == 200:
                        j = r.json()
                        txt = clean_model_output(j["choices"][0]["message"].get("content") or "")
                        if txt and not needs_retry(txt, user_fa):
                            db.bump("ai_calls")
                            return txt
                        last_err = RuntimeError("خروجی نامعتبر/زبان اشتباه")
                    else:
                        last_err = RuntimeError(f"api {r.status_code}")
                except Exception as e:
                    last_err = e
            try:
                r = await h.post(POLL_TEXT, json={"messages": msgs, "model": "openai"}, timeout=120)
                if r.status_code == 200:
                    txt = clean_model_output(_poll_text_extract(r))
                    if txt and not needs_retry(txt, user_fa):
                        db.bump("ai_calls")
                        return txt
                    last_err = RuntimeError("خروجی نامعتبر/زبان اشتباه")
                else:
                    last_err = RuntimeError(f"text {r.status_code}")
            except Exception as e:
                last_err = e
            await asyncio.sleep(1.0 + attempt)
        try:
            s_txt = "\n".join(m["content"] for m in msgs
                              if m.get("role") == "system" and isinstance(m.get("content"), str))
            u_txt = "\n".join(m["content"] for m in msgs
                              if m.get("role") == "user" and isinstance(m.get("content"), str))
            prompt = (s_txt + "\n" + u_txt).strip()
            r = await h.get(POLL_TEXT + up.quote(prompt[:1500], safe=""),
                            params={"model": "openai"}, timeout=120)
            r.raise_for_status()
            txt = clean_model_output(r.text)
            if txt:
                db.bump("ai_calls")
                return txt
        except Exception as e:
            last_err = e
    raise last_err or RuntimeError("موتور هوش پاسخ نداد")

async def ai_chat(uid, text, persona=None):
    persona = persona or db.pref(uid, "persona", "default")
    sys_p = (f"تو {BOT_NAME_FA} ({BOT_NAME}) هستی. "
             + PERSONAS.get(persona, PERSONAS["default"])[1] + " " + LANG_RULE)
    hist = db.history(uid, HISTORY_LIMIT)
    msgs = [{"role": "system", "content": sys_p}] + hist + [{"role": "user", "content": text}]
    out = await ai_raw(msgs, 1600, user_fa=is_fa(text))
    db.add_msg(uid, "user", text)
    db.add_msg(uid, "assistant", out)
    return out

async def ai_vision(uid, data, caption=""):
    if len(data) > MAX_FILE_MB * 1024 * 1024:
        raise RuntimeError(f"عکس بزرگ‌تر از {MAX_FILE_MB}MB است")
    b64 = base64.b64encode(data).decode()
    msgs = [
        {"role": "system", "content": LANG_RULE},
        {"role": "user", "content": [
            {"type": "text", "text": caption or "این تصویر را کامل و دقیق به فارسی تحلیل کن."},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
        ]},
    ]
    h = _http()
    async with SEM:
        if AI_API_KEY:
            try:
                r = await h.post(AI_BASE_URL + "/chat/completions",
                                 headers={"Authorization": "Bearer " + AI_API_KEY},
                                 json={"model": VISION_MODEL, "messages": msgs, "max_tokens": 1200},
                                 timeout=120)
                if r.status_code == 200:
                    txt = clean_model_output(r.json()["choices"][0]["message"].get("content") or "")
                    if txt:
                        db.bump("vision_calls")
                        return txt
            except Exception:
                pass
        r = await h.post(POLL_TEXT, json={"messages": msgs, "model": "openai"}, timeout=150)
        r.raise_for_status()
        txt = clean_model_output(_poll_text_extract(r))
        if not txt:
            raise RuntimeError("تحلیل تصویر ناموفق")
        db.bump("vision_calls")
        return txt

async def ai_stt(data, fname, mime):
    if not AI_API_KEY:
        raise RuntimeError("تبدیل صدا به متن نیاز به کلید AI دارد")
    h = _http()
    async with SEM:
        r = await h.post(AI_BASE_URL + "/audio/transcriptions",
                         headers={"Authorization": "Bearer " + AI_API_KEY},
                         files={"file": (fname, data, mime)},
                         data={"model": os.getenv("STT_MODEL", "whisper-1")}, timeout=120)
        r.raise_for_status()
        db.bump("stt_calls")
        return clean_model_output(r.json().get("text") or "")

# ---------------- VOICE ----------------
async def tts(text):
    text = (text or "")[:1800]
    if not text.strip():
        return None, None
    try:
        import edge_tts
        voice = "fa-IR-DilaraNeural" if is_fa(text) else "en-US-AriaNeural"
        buf = io.BytesIO()
        comm = edge_tts.Communicate(text, voice)
        async for ch in comm.stream():
            if ch.get("type") == "audio":
                buf.write(ch["data"])
        if buf.tell() > 1000:
            db.bump("tts_calls")
            return buf.getvalue(), "mp3"
    except Exception:
        pass
    if AI_API_KEY:
        try:
            r = await _http().post(AI_BASE_URL + "/audio/speech",
                                   headers={"Authorization": "Bearer " + AI_API_KEY},
                                   json={"model": os.getenv("TTS_MODEL", "tts-1"), "voice": "alloy",
                                         "input": text[:2000], "response_format": "mp3"}, timeout=90)
            if r.status_code == 200 and len(r.content) > 1000:
                db.bump("tts_calls")
                return r.content, "mp3"
        except Exception:
            pass
    try:
        r = await _http().get(POLL_TEXT + up.quote(text[:600], safe=""),
                              params={"model": "openai-audio", "voice": "alloy"}, timeout=90)
        ct = r.headers.get("content-type", "")
        if r.status_code == 200 and ("audio" in ct or len(r.content) > 3000):
            db.bump("tts_calls")
            return r.content, "mp3"
    except Exception:
        pass
    return None, None

async def speak_flow(update, context, text):
    data, ext = await tts(text)
    if not data:
        await soft_fail(update, context, "تبدیل به صدا")
        return
    if ffmpeg_ok():
        try:
            ogg = await ffmpeg_convert(data, "mp3", "ogg",
                                       ["-c:a", "libopus", "-b:a", "32k", "-vn", "-application", "voip"])
            await update.effective_message.reply_voice(InputFile(ogg, filename="mafa.ogg"))
            return
        except Exception:
            pass
    await update.effective_message.reply_audio(InputFile(data, filename="mafa.mp3"), title=BOT_NAME)

# ---------------- SUPPORT ----------------
async def forward_to_admin(update, context, m, tid=None, ack=True):
    uid = update.effective_user.id
    if tid is None:
        tid = db.ticket_latest(uid) or db.ticket_open(uid, "عمومی")
    db.ticket_touch(tid)
    txt = m.text or m.caption or "[رسانه]"
    db.x("INSERT INTO tmsgs(tid,uid,role,text,ts) VALUES(?,?,?,?,?)", (tid, uid, "user", txt, now_iso()))
    try:
        await context.bot.send_message(ROOT_ADMIN,
                                       f"🎫 درخواست #{tid} | {now_fa()}\n↩️ برای پاسخ، روی پیام کپی‌شده ریپلای کن.")
        cp = await context.bot.copy_message(ROOT_ADMIN, m.chat_id, m.message_id)
        db.map_reply(cp.message_id, uid, tid)
        db.log(uid, "support", f"تیکت #{tid}")
        if ack:
            await m.reply_text("📨 درخواستت ثبت شد؛ به‌زودی پاسخ می‌گیری. 🙏", reply_markup=support_kb())
    except Exception as e:
        db.log(uid, "error", f"forward: {e}")
        if ack:
            await m.reply_text("📨 درخواستت در صف پیگیری ثبت شد.", reply_markup=support_kb())

async def escalate_to_support(update, context, reason=""):
    uid = update.effective_user.id
    tid = db.ticket_latest(uid) or db.ticket_open(uid, reason or "عمومی")
    db.log(uid, "support", reason or "escalate")
    await forward_to_admin(update, context, update.effective_message, tid, ack=True)

async def soft_fail(update, context, reason, err=None):
    """خطای رسانه: بدون اسپم پنل ادمین؛ کاربر خودش تصمیم می‌گیرد."""
    uid = update.effective_user.id if update.effective_user else 0
    db.log(uid, "error", f"{reason}: {str(err)[:160]}")
    try:
        await update.effective_message.reply_text(
            f"⚠️ {reason} الان انجام نشد.\n"
            "یک‌بار دیگر امتحان کن یا توضیح را کوتاه‌تر و دقیق‌تر بنویس.\n"
            "اگر تکرار شد، بفرست پشتیبانی.",
            reply_markup=offer_support_kb())
    except Exception:
        pass

# ---------------- IMAGE ENGINE ----------------
async def en_prompt(prompt):
    """ترجمهٔ وفادار به پرامپت؛ موضوع (مرد/زن/دختر/پسر/…) هرگز گم یا عوض نمی‌شود."""
    p = (prompt or "").strip()
    if not p:
        return "beautiful detailed artwork, high quality"
    if not is_fa(p):
        return clean_model_output(p)[:900]
    subs = fa_subjects(p)
    try:
        out = await ai_raw([
            {"role": "system", "content":
                "You translate image prompts from Persian to English. Preserve EXACTLY the subject "
                "(gender, age group, count), clothing, colors, setting, action and style. "
                "Never replace the subject with another one. Never add or remove people. "
                "Output ONLY the English prompt, no explanation, no quotes."},
            {"role": "user", "content": p[:900]},
        ], 220, temperature=0.2, user_fa=False)
        en = clean_model_output(out)
        en = re.sub(r"^(here is|translation|prompt)\s*[:\-]\s*", "", en, flags=re.I).strip().strip('"')
        if en and not has_cjk(en):
            missing = [s for s in subs
                       if not re.search(r"\b(" + _PLURAL.get(s, re.escape(s)) + r")\b", en.lower())]
            if missing:
                en = en + ", " + ", ".join(missing)
            return en[:900]
    except Exception:
        pass
    return (_fallback_translate(p) or "beautiful detailed scene, high quality")[:900]

def build_image_prompt(en, style=None, people=False):
    parts = [(en or "").strip().rstrip(",")]
    if style and style in IMG_STYLES:
        parts.append(IMG_STYLES[style][1])
    if people:
        parts.append("natural human anatomy, correct proportions, realistic skin texture, "
                     "detailed expressive eyes, well-formed hands, natural pose")
    parts.append("high detail, sharp focus, professional composition, best quality")
    return ", ".join(x for x in parts if x)[:1200]

def _is_image_bytes(b):
    """باگ نسخه قبل: صفحهٔ خطای HTML هم به‌عنوان عکس قبول می‌شد."""
    if not b or len(b) < 64:
        return False
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return True
    if b[:3] == b"\xff\xd8\xff":
        return True
    if b[:6] in (b"GIF87a", b"GIF89a"):
        return True
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return True
    if b[:2] == b"BM":
        return True
    return False

def _openai_size(w, h):
    if OPENAI_IMAGE_MODEL.startswith("dall-e"):
        return "1792x1024" if w > h else "1024x1792" if h > w else "1024x1024"
    return "1536x1024" if w > h else "1024x1536" if h > w else "1024x1024"

async def _openai_image(hc, prompt, w, h):
    payload = {"model": OPENAI_IMAGE_MODEL, "prompt": prompt[:4000], "size": _openai_size(w, h), "n": 1}
    if OPENAI_IMAGE_MODEL.startswith("dall-e"):
        payload["response_format"] = "b64_json"
    r = await hc.post(AI_BASE_URL + "/images/generations",
                      headers={"Authorization": "Bearer " + AI_API_KEY}, json=payload, timeout=240)
    r.raise_for_status()
    it = r.json()["data"][0]
    data = base64.b64decode(it["b64_json"]) if it.get("b64_json") else (await hc.get(it["url"], timeout=180)).content
    if not _is_image_bytes(data):
        raise RuntimeError("خروجی تصویر معتبر نبود")
    return data

async def gen_image(prompt, w=1024, h=1024, seed=None, model=None):
    hc = _http()
    prompt = clean_model_output(prompt)[:1200]
    w = max(256, min(1536, int(w)))
    h = max(256, min(1536, int(h)))
    seed = int(seed) if seed is not None else random.randint(1, 2 ** 31 - 1)
    last_err = None
    async with SEM:
        if IMAGE_PROVIDER == "openai" and AI_API_KEY:
            try:
                data = await _openai_image(hc, prompt, w, h)
                db.bump("img_calls")
                return data
            except Exception as e:
                last_err = e
        for i, mdl in enumerate([model or IMAGE_MODEL, "turbo"]):
            for attempt in range(2):
                try:
                    params = {"width": w, "height": h,
                              "seed": seed + attempt * 101 + i * 7919,
                              "nologo": "true", "private": "true",
                              "enhance": "true", "safe": "true", "model": mdl}
                    r = await hc.get(POLL_IMAGE + up.quote(prompt[:900], safe=""),
                                     params=params, timeout=200, follow_redirects=True)
                    if r.status_code == 200 and _is_image_bytes(r.content):
                        db.bump("img_calls")
                        return r.content
                    last_err = RuntimeError(f"image {r.status_code}")
                except Exception as e:
                    last_err = e
                await asyncio.sleep(1.5 + attempt)
        if AI_API_KEY and IMAGE_PROVIDER != "openai":
            try:
                data = await _openai_image(hc, prompt, w, h)
                db.bump("img_calls")
                return data
            except Exception as e:
                last_err = e
    raise last_err or RuntimeError("ساخت تصویر ناموفق")

def media_params(uid):
    beast = int(db.pref(uid, "beast", 0) or 0)
    return {"img": 1280 if beast else 1024,
            "gif": 512 if beast else 448,
            "frames": 8 if beast else 6,
            "gframes": 16 if beast else 12,
            "speed": int(db.pref(uid, "gspeed", 120) or 120),
            "effect": db.pref(uid, "geffect", "zoom") or "zoom"}

def put_media(context, uid, kind, data):
    MEDIA.set(uid, kind, data)

def get_media(context, uid, kind):
    return MEDIA.get(uid, kind)

# ---------------- PIL / GIF ----------------
def square_crop(im, side):
    w, h = im.size
    s = min(w, h)
    x, y = (w - s) // 2, (h - s) // 2
    return im.crop((x, y, x + s, y + s)).resize((side, side), Image.LANCZOS)

def _gif_save(frames, speed):
    """ذخیرهٔ GIF با پالت مشترک → حجم کمتر، فشار کمتر به سرور."""
    try:
        pal_src = frames[0].convert("P", palette=Image.ADAPTIVE, colors=128)
        pal = [f.quantize(palette=pal_src, dither=0) for f in frames]
    except Exception:
        pal = frames
    buf = io.BytesIO()
    pal[0].save(buf, "GIF", save_all=True, append_images=pal[1:],
                duration=speed, loop=0, optimize=True, disposal=2)
    return buf.getvalue()

def make_gif_from_frames(frames_bytes, speed=120, size=512, zoom=True, blend=True):
    if not HAS_PIL:
        raise RuntimeError("Pillow نصب نیست")
    size = max(128, min(640, int(size)))
    frames_bytes = frames_bytes[:16]
    ims = [Image.open(io.BytesIO(b)).convert("RGB") for b in frames_bytes]
    n = len(ims)
    if n == 0:
        raise RuntimeError("فریمی ساخته نشد")
    out = []
    for i, im in enumerate(ims):
        im = square_crop(im, int(size * 1.25))
        W = im.width
        if zoom and n > 1:
            w = min(W, max(8, int(size * (1.0 + 0.12 * (i / (n - 1))))))
            c = (W - w) // 2
            im = im.crop((c, c, c + w, c + w))
        out.append(im.resize((size, size), Image.LANCZOS))
    if blend and n > 1:
        smooth = []
        for i in range(n):
            smooth.append(out[i])
            smooth.append(Image.blend(out[i], out[(i + 1) % n], 0.5))
        out = smooth
        speed = max(40, int(speed / 2))
    return _gif_save(out, max(40, int(speed)))

def effect_gif(img_bytes, frames=12, speed=100, effect="zoom", size=512):
    if not HAS_PIL:
        raise RuntimeError("Pillow نصب نیست")
    size = max(128, min(640, int(size)))
    frames = max(4, min(32, int(frames)))
    src = square_crop(Image.open(io.BytesIO(img_bytes)).convert("RGB"), int(size * 1.4))
    W = src.width
    out = []
    for i in range(frames):
        t = i / max(frames - 1, 1)
        if effect == "zoom":
            w = int(size * (1.32 - 0.28 * t))
            x = y = (W - w) // 2
        elif effect == "pan":
            w = int(size * 1.15)
            x = int((W - w) * t)
            y = (W - w) // 2
        elif effect == "shake":
            w = int(size * 1.15)
            cx = cy = (W - w) // 2
            x = cx + int(9 * math.sin(i * 1.7))
            y = cy + int(9 * math.cos(i * 2.3))
        elif effect == "swing":
            w = int(size * 1.15)
            cx = cy = (W - w) // 2
            x = cx + int((W - w) * 0.4 * math.sin(2 * math.pi * t))
            y = cy
        else:
            w = int(size * 1.15)
            x = y = (W - w) // 2
        w = max(8, min(W, w))
        x = max(0, min(W - w, x))
        y = max(0, min(W - w, y))
        fr = src.crop((x, y, x + w, y + w)).resize((size, size), Image.LANCZOS)
        if effect == "pulse":
            fr = ImageEnhance.Brightness(fr).enhance(0.85 + 0.30 * math.sin(2 * math.pi * t))
        if effect == "hue":
            fr = ImageEnhance.Color(fr).enhance(0.6 + 0.9 * t)
        out.append(fr)
    return _gif_save(out, max(40, int(speed)))

def webp_sticker(img_bytes):
    """باگ نسخه قبل: اگر حجم >512KB می‌شد همان را برمی‌گرداند → حالا واقعاً کوچک می‌شود."""
    if not HAS_PIL:
        raise RuntimeError("Pillow نصب نیست")
    im = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
    for side, q in ((512, 92), (512, 82), (448, 76), (384, 70), (320, 64), (256, 58), (192, 50)):
        small = im.copy()
        small.thumbnail((side, side), Image.LANCZOS)
        canvas = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
        canvas.paste(small, ((512 - small.width) // 2, (512 - small.height) // 2))
        buf = io.BytesIO()
        canvas.save(buf, "WEBP", quality=q, method=6)
        if buf.tell() <= 512 * 1024:
            return buf.getvalue()
    raise RuntimeError("حجم استیکر قابل کاهش نبود")

def gif_first_frame(gif_bytes):
    if not HAS_PIL:
        raise RuntimeError("Pillow نصب نیست")
    im = Image.open(io.BytesIO(gif_bytes))
    im.seek(0)
    buf = io.BytesIO()
    im.convert("RGBA").save(buf, "PNG")
    return buf.getvalue()

async def webm_sticker(gif_bytes):
    if not ffmpeg_ok():
        raise RuntimeError("ffmpeg نصب نیست")
    vf = "scale=512:512:force_original_aspect_ratio=decrease,scale=trunc(iw/2)*2:trunc(ih/2)*2,fps=15"
    base = ["-c:v", "libvpx-vp9", "-b:v", "0", "-pix_fmt", "yuv420p", "-an", "-loop", "0"]
    tries = [
        (vf, ["-t", "3", "-crf", "40", "-deadline", "good", "-cpu-used", "4"]),
        (vf.replace("512", "384").replace("fps=15", "fps=12"),
         ["-t", "3", "-crf", "50", "-deadline", "good", "-cpu-used", "5"]),
        (vf.replace("512", "256").replace("fps=15", "fps=10"),
         ["-t", "2", "-crf", "56", "-deadline", "realtime", "-cpu-used", "8"]),
    ]
    last = None
    for v, extra in tries:
        try:
            webm = await ffmpeg_convert(gif_bytes, "gif", "webm", ["-vf", v] + base + extra)
            if len(webm) <= 256 * 1024:
                return webm
            last = RuntimeError("حجم زیاد")
        except Exception as e:
            last = e
    raise last or RuntimeError("استیکر متحرک ساخته نشد")

# ---------------- MEDIA RESULTS / FLOWS ----------------
async def send_image_result(message, context, uid, data, prompt, style=None, wh=None):
    put_media(context, uid, "img", data)
    context.user_data["last_prompt"] = prompt
    cap = f"🎨 {prompt[:600]}"
    extra = []
    if style and style in IMG_STYLES:
        extra.append(IMG_STYLES[style][0])
    if wh:
        extra.append(f"{wh[0]}×{wh[1]}")
    if extra:
        cap += "\n🧩 " + " | ".join(extra)
    await message.reply_photo(
        photo=data, caption=cap[:1000],
        reply_markup=kb([
            [("🔄 دوباره", "img:again"), ("🧩 ۴ نسخه", "img:quad")],
            [("🎞 GIF کن", "img:gif"), ("🎭 استیکر", "img:st")],
            [("🎨 استایل و اندازه", "img:cfg")],
            [("🔙 منو", "m:main")],
        ]))

async def send_gif_result(message, context, uid, data, caption):
    put_media(context, uid, "gif", data)
    await message.reply_animation(
        animation=InputFile(data, filename="mafa.gif"), caption=caption[:900],
        reply_markup=kb([
            [("📥 فایل GIF", "gif:dl"), ("🎭 استیکر متحرک", "gif:webm")],
            [("🖼 استیکر ثابت", "gif:webp")],
            [("🔙 منو", "m:main")],
        ]))

async def image_flow(update, context, prompt, style=None):
    uid = update.effective_user.id
    ok, msg = image_policy(prompt)
    if not ok:
        await update.effective_message.reply_text(msg, reply_markup=back_kb())
        return
    mp = media_params(uid)
    style = style or db.pref(uid, "img_style", "real")
    w, h = pick_size(prompt, db.pref(uid, "img_size", "auto"), mp["img"])
    wait = await update.effective_message.reply_text("🎨 دارم می‌سازم… (تا ۲ دقیقه)")
    try:
        en = await en_prompt(prompt)
        full = build_image_prompt(en, style, has_people(prompt, en))
        try:
            await wait.edit_text("🎨 طراحی صحنه و رندر…")
        except Exception:
            pass
        data = await gen_image(full, w, h)
        await safe_delete(wait)
        await send_image_result(update.effective_message, context, uid, data, prompt, style, (w, h))
        await _award(context, uid, xp=3)
    except Exception as e:
        await safe_delete(wait)
        await soft_fail(update, context, "ساخت عکس", e)

async def quad_flow(update, context, prompt):
    uid = update.effective_user.id
    ok, msg = image_policy(prompt)
    if not ok:
        await update.effective_message.reply_text(msg, reply_markup=back_kb())
        return
    wait = await update.effective_message.reply_text("🧩 ساخت ۴ نسخه…")
    try:
        en = await en_prompt(prompt)
        full = build_image_prompt(en, db.pref(uid, "img_style", "real"), has_people(prompt, en))
        seed = random.randint(1, 2 ** 31 - 1)
        results = await asyncio.gather(
            *[gen_image(full, 768, 768, seed=seed + i * 77) for i in range(4)],
            return_exceptions=True)
        good = [b for b in results if isinstance(b, bytes) and _is_image_bytes(b)]
        if not good:
            raise RuntimeError("هیچ نسخه‌ای ساخته نشد")
        await safe_delete(wait)
        await update.effective_message.reply_media_group([InputMediaPhoto(media=b) for b in good[:4]])
        await send_image_result(update.effective_message, context, uid, good[0], prompt,
                                db.pref(uid, "img_style", "real"), (768, 768))
        await _award(context, uid, xp=5)
    except Exception as e:
        await safe_delete(wait)
        await soft_fail(update, context, "ساخت ۴ نسخه", e)

async def gif_text_flow(update, context, prompt):
    uid = update.effective_user.id
    ok, msg = image_policy(prompt)
    if not ok:
        await update.effective_message.reply_text(msg, reply_markup=back_kb())
        return
    mp = media_params(uid)
    n = mp["frames"]
    wait = await update.effective_message.reply_text(f"🎞 ساخت GIF… (۰/{n})")
    try:
        if (db.pref(uid, "gif_engine", "frames") == "replicate"
                and REPLICATE_API_TOKEN and REPLICATE_VIDEO_VERSION and ffmpeg_ok()):
            data = await replicate_gif(prompt)
        else:
            en = await en_prompt(prompt)
            base = build_image_prompt(en, db.pref(uid, "img_style", "real"), has_people(prompt, en))
            seed = random.randint(1, 2 ** 31 - 1)
            frames = []
            for i in range(n):
                try:
                    await wait.edit_text(f"🎞 فریم {i + 1}/{n} …")
                except Exception:
                    pass
                fp = (f"{base}, animation frame {i + 1} of {n}, same scene, same characters, "
                      "same camera angle, subtle motion progression, consistent lighting")
                frames.append(await gen_image(fp, 768, 768, seed=seed))
            try:
                await wait.edit_text("🎞 چسباندن و بهینه‌سازی فریم‌ها…")
            except Exception:
                pass
            data = await asyncio.to_thread(make_gif_from_frames, frames, mp["speed"], mp["gif"], True, True)
        await safe_delete(wait)
        await send_gif_result(update.effective_message, context, uid, data, f"🎞 {prompt[:600]}")
        db.bump("gif_calls")
        await _award(context, uid, xp=6)
    except Exception as e:
        await safe_delete(wait)
        await soft_fail(update, context, "ساخت GIF", e)

async def gif_photo_flow(update, context, img_bytes):
    uid = update.effective_user.id
    mp = media_params(uid)
    wait = await update.effective_message.reply_text("🎞 متحرک‌سازی عکس تو…")
    try:
        data = await asyncio.to_thread(effect_gif, img_bytes, mp["gframes"], mp["speed"],
                                       mp["effect"], mp["gif"])
        await safe_delete(wait)
        await send_gif_result(update.effective_message, context, uid, data, "🎞 GIF از عکس تو")
        db.bump("gif_calls")
        await _award(context, uid, xp=4)
    except Exception as e:
        await safe_delete(wait)
        await soft_fail(update, context, "GIF از عکس", e)

async def sticker_flow(update, context, prompt=None, img_bytes=None):
    uid = update.effective_user.id
    if prompt:
        ok, msg = image_policy(prompt)
        if not ok:
            await update.effective_message.reply_text(msg, reply_markup=back_kb())
            return
    wait = await update.effective_message.reply_text("🎭 ساخت استیکر…")
    try:
        if img_bytes is None:
            en = await en_prompt(prompt or "یک شخصیت بامزه و ساده")
            full = build_image_prompt(en, None, False)
            img_bytes = await gen_image(full + ", sticker design, die-cut, thick white outline, plain white background",
                                        768, 768)
        webp = await asyncio.to_thread(webp_sticker, img_bytes)
        await safe_delete(wait)
        await update.effective_message.reply_sticker(InputFile(webp, filename="mafa.webp"))
        db.bump("sticker_calls")
        await _award(context, uid, xp=3)
    except Exception as e:
        await safe_delete(wait)
        await soft_fail(update, context, "ساخت استیکر", e)

async def replicate_gif(prompt):
    h = _http()
    r = await h.post("https://api.replicate.com/v1/predictions",
                     headers={"Authorization": "Bearer " + REPLICATE_API_TOKEN},
                     json={"version": REPLICATE_VIDEO_VERSION, "input": {"prompt": prompt}}, timeout=60)
    r.raise_for_status()
    pred = r.json()
    get_url = pred["urls"]["get"]
    for _ in range(60):
        await asyncio.sleep(4)
        pr = await h.get(get_url, headers={"Authorization": "Bearer " + REPLICATE_API_TOKEN}, timeout=60)
        pred = pr.json()
        if pred.get("status") == "succeeded":
            break
        if pred.get("status") in ("failed", "canceled"):
            raise RuntimeError(str(pred.get("error"))[:200])
    else:
        raise RuntimeError("زمان ساخت ویدیو تمام شد")
    out = pred.get("output")
    url = out[0] if isinstance(out, list) and out else out
    if not isinstance(url, str):
        raise RuntimeError("خروجی ویدیو نامعتبر")
    video = (await h.get(url, timeout=180)).content
    return await ffmpeg_convert(
        video, "mp4", "gif",
        ["-vf", "fps=12,scale=480:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse"])

# ---------------- IMAGE SETTINGS ----------------
def img_cfg_kb(uid):
    st = db.pref(uid, "img_style", "real")
    sz = db.pref(uid, "img_size", "auto")
    b = int(db.pref(uid, "beast", 0) or 0)
    return kb([
        [("🎬 استایل: " + IMG_STYLES.get(st, IMG_STYLES["real"])[0], "img:style")],
        [("📐 اندازه: " + IMG_SIZE_FA.get(sz, "خودکار"), "img:size")],
        [("🦁 کیفیت بالا: " + ("روشن" if b else "خاموش"), "img:beast")],
        [("🔙 منو", "m:main")],
    ])

async def cb_img_cfg(update, context):
    uid = update.effective_user.id
    await update.callback_query.message.reply_text("🎨 تنظیمات عکس:", reply_markup=img_cfg_kb(uid))

async def cb_img_style(update, context):
    uid = update.effective_user.id
    ks = list(IMG_STYLES)
    cur = db.pref(uid, "img_style", "real")
    nxt = ks[(ks.index(cur) + 1) % len(ks)] if cur in ks else ks[0]
    db.setpref(uid, "img_style", nxt)
    await update.callback_query.message.reply_text(
        "🎬 استایل: " + IMG_STYLES[nxt][0], reply_markup=img_cfg_kb(uid))

async def cb_img_size(update, context):
    uid = update.effective_user.id
    ks = ["auto", "square", "portrait", "landscape", "wide", "story"]
    cur = db.pref(uid, "img_size", "auto")
    nxt = ks[(ks.index(cur) + 1) % len(ks)] if cur in ks else "auto"
    db.setpref(uid, "img_size", nxt)
    await update.callback_query.message.reply_text(
        "📐 اندازه: " + IMG_SIZE_FA[nxt], reply_markup=img_cfg_kb(uid))

async def cb_img_beast(update, context):
    uid = update.effective_user.id
    db.setpref(uid, "beast", 0 if int(db.pref(uid, "beast", 0) or 0) else 1)
    await update.callback_query.message.reply_text("🦁 کیفیت بالا تغییر کرد.", reply_markup=img_cfg_kb(uid))

# ---------------- MEDIA CALLBACKS ----------------
async def cb_img_again(update, context):
    q = update.callback_query
    prompt = context.user_data.get("last_prompt")
    if not prompt:
        set_mode(context, "image")
        await q.message.reply_text("🎨 توضیح تصویر را بفرست:", reply_markup=back_kb())
        return
    await image_flow(update, context, prompt)

async def cb_img_quad(update, context):
    q = update.callback_query
    prompt = context.user_data.get("last_prompt")
    if not prompt:
        set_mode(context, "quad")
        await q.message.reply_text("🧩 توضیح را بفرست:", reply_markup=back_kb())
        return
    await quad_flow(update, context, prompt)

async def cb_img_gif(update, context):
    uid = update.effective_user.id
    data = get_media(context, uid, "img")
    if not data:
        await update.callback_query.message.reply_text("🎞 اول یک عکس بساز یا بفرست.")
        return
    await gif_photo_flow(update, context, data)

async def cb_img_st(update, context):
    uid = update.effective_user.id
    data = get_media(context, uid, "img")
    if not data:
        await update.callback_query.message.reply_text("🎭 اول یک عکس بساز یا بفرست.")
        return
    await sticker_flow(update, context, img_bytes=data)

async def cb_img_vision(update, context):
    uid = update.effective_user.id
    data = get_media(context, uid, "img")
    if not data:
        await update.callback_query.answer("اول عکس بفرست", show_alert=True)
        return
    await update.callback_query.answer("👁 تحلیل…")
    try:
        out = await ai_vision(uid, data, "")
        await send_long(update.callback_query.message, out)
    except Exception as e:
        await soft_fail(update, context, "تحلیل عکس", e)

async def cb_gif_dl(update, context):
    uid = update.effective_user.id
    data = get_media(context, uid, "gif")
    if not data:
        await update.callback_query.answer("اول یک GIF بساز", show_alert=True)
        return
    await update.callback_query.message.reply_document(InputFile(data, filename="mafa.gif"),
                                                       caption="📥 فایل GIF خام")

async def cb_gif_webp(update, context):
    uid = update.effective_user.id
    data = get_media(context, uid, "gif")
    if not data:
        await update.callback_query.answer("اول یک GIF بساز", show_alert=True)
        return
    await update.callback_query.answer("🎭 ساخت استیکر ثابت…")
    try:
        png = await asyncio.to_thread(gif_first_frame, data)
        webp = await asyncio.to_thread(webp_sticker, png)
        await update.callback_query.message.reply_sticker(InputFile(webp, filename="mafa.webp"))
    except Exception as e:
        await soft_fail(update, context, "استیکر ثابت", e)

async def cb_gif_webm(update, context):
    uid = update.effective_user.id
    data = get_media(context, uid, "gif")
    if not data:
        await update.callback_query.answer("اول یک GIF بساز", show_alert=True)
        return
    if not ffmpeg_ok():
        await update.callback_query.answer("استیکر متحرک ffmpeg می‌خواهد؛ نسخهٔ ثابت را بزن.", show_alert=True)
        return
    await update.callback_query.answer("🎭 ساخت استیکر متحرک…")
    try:
        webm = await webm_sticker(data)
        await update.callback_query.message.reply_sticker(InputFile(webm, filename="mafa.webm"))
    except Exception as e:
        await soft_fail(update, context, "استیکر متحرک", e)

# ---------------- MAGIC FLOW ----------------
async def ai_magic_flow(update, context, key, text):
    if key not in AI_MAGIC:
        return
    wait = await update.effective_message.reply_text("🪄 در حال انجام…")
    try:
        out = await ai_raw([{"role": "system", "content": AI_MAGIC[key][1] + " " + LANG_RULE},
                            {"role": "user", "content": text}], 1600, user_fa=is_fa(text))
        await safe_delete(wait)
        await send_long(update.effective_message, out)
        await _award(context, update.effective_user.id, xp=3)
    except Exception as e:
        await safe_delete(wait)
        await soft_fail(update, context, AI_MAGIC[key][0], e)# ============================================================
# PART 3 — ECONOMY / DATA / GAMES / TOOLS / SUPPORT / DESK  (قسمت ۳/۵)
# ============================================================
import hashlib
import uuid as _uuid

# ---------------- ECONOMY / PROFILE ----------------
async def award(context, uid, xp=0, coins=0):
    r = db.get(uid)
    if not r:
        return
    if xp and float(db.pref(uid, "boost", 0) or 0) > time.time():
        xp *= 2
    old = lvl(r["xp"])
    db.x("UPDATE users SET xp=xp+?,coins=MAX(0,coins+?) WHERE id=?", (xp, coins, uid))
    new = lvl(r["xp"] + xp)
    if new > old:
        try:
            await context.bot.send_message(
                uid, f"🎉 سطح بالا رفت!\nسطح {new} — {title_of(r['xp'] + xp)}")
        except Exception:
            pass

def badges_of(r):
    b = []
    if r["msgs"] >= 1: b.append("🌱 شروع")
    if r["msgs"] >= 100: b.append("💬 صدتایی")
    if r["msgs"] >= 1000: b.append("🗣 هزارتایی")
    if r["msgs"] >= 5000: b.append("🏛 کهنه‌کار")
    if r["streak"] >= 7: b.append("🔥 هفته‌آتش")
    if r["streak"] >= 30: b.append("🌋 ماه‌آتش")
    if r["streak"] >= 100: b.append("☄️ صدروزه")
    if r["coins"] >= 1000: b.append("💰 پولدار")
    if r["coins"] >= 10000: b.append("🏦 سرمایه‌دار")
    if r["refs"] >= 5: b.append("🤝 معرف")
    if r["refs"] >= 25: b.append("📣 مبلغ")
    if r["xp"] >= 2000: b.append("🧠 نابغه")
    if r["xp"] >= 10000: b.append("🌌 فرادانش")
    if "🥇" in (r["badges"] or ""): b.append("🥇 طلایی")
    return b or ["—"]

def touch_day(uid):
    r = db.get(uid)
    if not r:
        return
    t = today()
    if r["last_day"] == t:
        return
    y = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    st = r["streak"] + 1 if r["last_day"] == y else 1
    db.x("UPDATE users SET last_day=?,streak=? WHERE id=?", (t, st, uid))
    if st in (7, 30, 100, 365):
        db.x("UPDATE users SET coins=coins+? WHERE id=?", (st * 5, uid))

def profile_text(r):
    if not r:
        return "پروفایلی نیست."
    L = lvl(r["xp"])
    lo = (L - 1) ** 2 * 40
    hi = L ** 2 * 40
    uname = ("@" + r["username"]) if r["username"] else ""
    return (
        f"╭━━━ 🪪 پروفایل {BOT_NAME_FA} ━━━╮\n"
        f"┃ 👤 {r['name']} {uname}\n"
        f"┃ 🏷 {r['title'] or title_of(r['xp'])}\n"
        f"┃ 🧠 سطح {L} | XP {r['xp']}\n"
        f"┃ {bar(r['xp'] - lo, max(1, hi - lo))} تا سطح {L + 1}\n"
        f"┃ 💰 سکه: {r['coins']} | 🔥 استریک: {r['streak']} روز\n"
        f"┃ 📨 پیام‌ها: {r['msgs']} | 🤝 رفرال: {r['refs']}\n"
        f"┃ 🎖 مدال‌ها: {' '.join(badges_of(r))}\n"
        f"┃ 📅 عضویت: {fa_time(r['joined'])}\n"
        f"╰━━━━━━━━━━━━━━━━━━╯"
    )

# ---------------- DATA BANKS (بزرگ‌شده) ----------------
HAFEZ = [
    ("الا یا ایها الساقی ادر کأساً و ناولها / که عشق آسان نمود اول ولی افتاد مشکل‌ها", "عشق آسان می‌نماید اما آزمون دارد؛ صبور باش."),
    ("یوسف گم‌گشته بازآید به کنعان غم مخور / کلبه احزان شود روزی گلستان غم مخور", "از دست‌رفته‌ها برمی‌گردند؛ غم مخور."),
    ("رسید مژده که ایام غم نخواهد ماند / چنان نماند چنین نیز هم نخواهد ماند", "هیچ وضعیتی پایدار نیست؛ روز خوب هم می‌آید."),
    ("در بیابان گر به شوق کعبه خواهی زد قدم / سرزنش‌ها گر کند خار مغیلان غم مخور", "هدف بزرگ سختی بزرگ دارد؛ ادامه بده."),
    ("غلام همت آنم که زیر چرخ کبود / ز هر چه رنگ تعلق پذیرد آزاد است", "آزادگی و رهایی؛ سبک‌بار زندگی کن."),
    ("هرگز نمیرد آنکه دلش زنده شد به عشق / ثبت است بر جریده عالم دوام ما", "عشق جاودانه است؛ دل زنده نگه دار."),
    ("صبر و ظفر هر دو دوستان قدیمند / بر اثر صبر نوبت ظفر آید", "صبر کلید پیروزی است."),
    ("همت عالی طلب جام مرصع گو مباش / رند را آب عنب یاقوت رمانی بود", "ساده بگیر؛ بلند بخواه."),
    ("مژده ای دل که مسیحا نفسی می‌آید / که ز انفاس خوشش بوی کسی می‌آید", "خبر خوش در راه است؛ امیدوار باش."),
    ("عیب رندان مکن ای زاهد پاکیزه سرشت / که گناه دگران بر تو نخواهند نوشت", "قضاوت نکن؛ هرکس بار خودش را دارد."),
    ("بیا تا گل برافشانیم و می در ساغر اندازیم / فلک را سقف بشکافیم و طرحی نو دراندازیم", "وقت تغییر و نوآوری است."),
    ("گر چه وصالش نه به کوشش دهند / هر چه توانی به طلب برسان", "تلاش کن، حتی اگر تضمینی نیست."),
    ("سحر با باد می‌گفتم حدیث آرزومندی / خطاب آمد که واثق شو به الطاف خداوندی", "به لطف هستی اعتماد کن."),
    ("به حسن و خلق و وفا کس به یار ما نرسد / تو را در این سخن انکار کار ما نرسد", "به آنچه داری وفادار بمان."),
    ("دلا معاش چنان کن که گر بلغزد پای / فرشته‌ات به دو دست دعا نگه دارد", "طوری زندگی کن که پشتوانهٔ نیکی داشته باشی."),
    ("خوشتر ز عیش و صحبت و باغ و بهار چیست / ساقی کجاست گو سبب انتظار چیست", "لحظه را دریاب؛ فرصت‌ها زودگذرند."),
]

JOKES = [
    "به کامپیوتر گفتم چرا سردته؟ گفت ویندوزم بازه 😐",
    "رفتم مصاحبه گفتم نقطه قوتم پشتکاره؛ گفتن فردا بیا 😂",
    "به وای‌فای گفتم دوستم داری؟ گفت سیگنال ضعیفه نمی‌شنوم 📶",
    "گفتم برنامه‌نویسم، گفتن پس چرا زندگی‌ت باگ داره؟ گفتم دیباگ کردم فیچر شد 🐞",
    "به گوشی گفتم شارژت کمه، گفت تو هم انرژیت کمه 💸",
    "گفتم رژیم گرفتم، یخچال گفت دروغ نگو ما همدیگه رو می‌شناسیم 🍕",
    "معلم ریاضی گفت ایکس رو پیدا کن، گفتم رفته با وای 💔",
    "گفتم قهوه بخورم بیدار شم، قهوه گفت من قهوه‌ام نه معجزه ☕",
    "به کد گفتم کار کن، گفت روی سیستم من کار می‌کنه 🤷",
    "به گربه گفتم کار کن، گفت من مدیرم تو کار کن 🐱",
    "گفتم پس‌انداز کنم، خرج‌ها گفتن ما تیمی هستیم 💰",
    "به ساعت گفتم چند وقته منتظرم، گفت عقربه‌هام خسته شد 🕐",
    "به پرینتر گفتم چاپ کن، گفت کاغذ ندارم بهانه‌ات چیه؟ 🖨",
    "رفتم باشگاه، تردمیل گفت اول تو راه بیفت بعد من 🏃",
    "به باتری گفتم چرا خسته‌ای؟ گفت چون همیشه منفی‌ام 🔋",
    "گفتم آپدیت کنم، گفت الان نه، وسط کارم! ⏳",
    "به یخچال گفتم چیزی داری؟ گفت نور دارم، غذا نه 🧊",
    "معلم گفت جمع‌بندی کن، گفتم استاد من فقط تفریق بلدم ➖",
    "به اینترنت گفتم سرعتت کمه، گفت صبر ایوب می‌خواد 🐢",
    "گفتم داکر یاد بگیرم، گفت اول خودت رو کانتینر کن 📦",
    "به لپ‌تاپ گفتم چرا داغی؟ گفت ۴۰ تب باز داری، تو هم داغ می‌کردی 🔥",
    "گفتم بکاپ بگیرم، هارد گفت دیر شد رفیق 💀",
    "به ماشین گفتم روشن شو، گفت بنزین کو؟ 🚗",
    "رفتم دکتر گفتم استرس دارم، گفت نوتیفیکیشن‌هاتو خاموش کن 📵",
    "به تقویم گفتم چقدر شنبه‌ها زیادن! گفت من فقط می‌شمارم 📅",
    "گفتم ورزش کنم، کفش گفت من هم دلم می‌خواد بیرون برم 👟",
    "به کد گفتم چرا کار نمی‌کنی؟ گفت سمیکالن کو؟ ؛",
    "گفتم رمز عبور قوی بذارم، گفت ۱۲۳۴۵۶ هم قویه برای هکرها 😑",
    "به هدفون گفتم چرا گره می‌خوری؟ گفت این هنر منه 🎧",
    "گفتم کتاب بخونم، کتاب گفت اول گردگیری کن 📚",
    "به آسانسور گفتم عجله دارم، گفت من طبقه‌طبقه پیش می‌رم 🛗",
    "گفتم پول دربیارم، بازار گفت اول مهارت بیار 📉",
    "به دوربین گفتم خوب عکس بگیر، گفت سوژه‌ام coopération نداره 📷",
    "گفتم زبان یاد بگیرم، گفت اول الفبا، بعد رؤیا 🔤",
    "به چای گفتم سرد شدی، گفت تو هم دیر اومدی 🍵",
    "گفتم زود بخوابم، گوشی گفت یک ویدیو دیگه فقط 📱",
    "به کیبورد گفتم چرا اشتباه می‌زنی؟ گفت انگشت‌های توئه ⌨️",
    "گفتم منظم باشم، میز گفت من که همیشه شلوغم 🗂",
    "به اسپیکر گفتم آروم‌تر، گفت ولوم دست منه 🔊",
    "گفتم سفر برم، کیف گفت من آماده‌ام، جیب تو نه 🧳",
]

FACTS = [
    "مغز انسان حدود ۲۰٪ انرژی بدن را می‌سوزاند.",
    "عسل هرگز فاسد نمی‌شود؛ عسل ۳۰۰۰ ساله هم خوراکی بوده است.",
    "اختاپوس سه قلب و خون آبی دارد.",
    "نور خورشید ۸ دقیقه و ۲۰ ثانیه تا زمین می‌آید.",
    "قلب میگو در سرش است.",
    "الماس و گرافیت هر دو کربن‌اند.",
    "آب داغ گاهی سریع‌تر از آب سرد یخ می‌زند (اثر امپمبا).",
    "قلب نهنگ آبی به اندازه یک خودروی کوچک است.",
    "چشم انسان حدود ۱۰ میلیون رنگ را تشخیص می‌دهد.",
    "فضا کاملاً بی‌صداست چون محیطی برای انتشار صوت ندارد.",
    "ماه هر سال ۳.۸ سانتی‌متر از زمین دور می‌شود.",
    "زبان هم مثل اثر انگشت الگوی یکتا دارد.",
    "کوسه‌ها قبل از درخت‌ها وجود داشتند.",
    "دلفین‌ها همدیگر را با «اسم» صدا می‌زنند.",
    "قلب انسان روزی حدود ۱۰۰ هزار بار می‌زند.",
    "استخوان در واحد وزن از فولاد مقاوم‌تر است.",
    "موز از نظر گیاه‌شناسی توت (berry) است ولی توت‌فرنگی نه.",
    "زنبور عسل می‌تواند چهرهٔ انسان را به خاطر بسپارد.",
    "درختان از طریق شبکهٔ قارچی ریشه با هم تبادل مواد می‌کنند.",
    "بدن انسان حدود ۳۷ تریلیون سلول دارد.",
    "کبد تنها عضوی است که می‌تواند بخش از دست‌رفته را بازسازی کند.",
    "اثر انگشت کوالا شبیه انسان است.",
    "یک روز در سیارهٔ زهره از یک سالش طولانی‌تر است.",
    "در مریخ غروب آفتاب آبی‌رنگ است.",
    "صدای دلفین تا ۲۵ کیلومتر زیر آب شنیده می‌شود.",
    "چشم شترمرغ از مغزش بزرگ‌تر است.",
    "انسان‌ها و زرافه‌ها هر دو ۷ مهرهٔ گردن دارند.",
    "برق آذرخش می‌تواند هوا را تا ۳۰ هزار درجه گرم کند.",
    "کتابخانهٔ اسکندریه در مصر باستان حدود ۵۰۰ هزار طومار داشت.",
    "اولین برنامه‌نویس تاریخ یک زن بود: آدا لاولیس.",
    "واژهٔ «باگ» از یک پروانهٔ واقعی داخل رلهٔ کامپیوتر آمد.",
    "کد مورس برای SOS سه نقطه، سه خط، سه نقطه است.",
    "هر ثانیه حدود ۴ کودک در جهان متولد می‌شود.",
    "قلب ماهی فقط دو حفره دارد.",
    "خون خرچنگ نعل‌اسبی آبی و در پزشکی برای تست سم استفاده می‌شود.",
    "زمین تنها سیاره‌ای است که نامش از خدای رومی گرفته نشده.",
    "آب در ۴ درجهٔ سلسیوس بیشترین چگالی را دارد.",
    "مغز هنگام خواب هم تقریباً به اندازهٔ بیداری فعال است.",
    "اثر «دژاوو» از تأخیر کوتاه در پردازش حافظه می‌آید.",
    "بوی باران اسم علمی دارد: پتریکور.",
]

RIDDLES = [
    ("چیست که هرچه بیشتر برداری بزرگ‌تر می‌شود؟", "گودال"),
    ("شهر دارد اما خانه نه، کوه دارد اما درخت نه؟", "نقشه"),
    ("مال توست اما دیگران بیشتر استفاده می‌کنند؟", "اسمت"),
    ("بالا می‌رود اما پایین نمی‌آید؟", "سن"),
    ("بی‌زبان سخن می‌گوید؟", "کتاب"),
    ("هرچه بشویی کثیف‌تر می‌شود؟", "آب"),
    ("شب می‌آید بی‌خواندن، روز می‌رود بی‌رفتن؟", "ستاره"),
    ("همه جا هست اما دیده نمی‌شود؟", "هوا"),
    ("سر دارد دم ندارد؟", "سکه"),
    ("بی‌دندان گاز می‌گیرد؟", "سرما"),
    ("چه چیزی همیشه جلویت است اما دیده نمی‌شود؟", "آینده"),
    ("چه چیزی را می‌شکنی بدون اینکه لمسش کنی؟", "قول"),
    ("چه چیزی پر است اما وزن ندارد؟", "سوراخ"),
    ("چه چیزی دارد چشم اما نمی‌بیند؟", "سوزن"),
    ("چه چیزی می‌دود اما پا ندارد؟", "زمان"),
    ("چه چیزی خشک می‌کند و خودش خیس می‌شود؟", "حوله"),
    ("چه چیزی بالا می‌رود و پایین می‌آید اما تکان نمی‌خورد؟", "پله"),
    ("چه چیزی یک‌بار می‌سوزد و دیگر روشن نمی‌شود؟", "کبریت"),
    ("چه چیزی را هرچه بکشی کوتاه‌تر می‌شود؟", "سیگار"),
    ("چه چیزی در اتاق است اما جا نمی‌گیرد؟", "نور"),
    ("چه چیزی چهار پا دارد اما راه نمی‌رود؟", "میز"),
    ("چه چیزی گردن دارد اما سر ندارد؟", "بطری"),
    ("چه چیزی دندان دارد اما نمی‌جود؟", "شانه"),
    ("چه چیزی دست دارد اما انگشت ندارد؟", "ساعت"),
    ("چه چیزی روزی دو بار می‌میرد و زنده می‌شود؟", "خواب"),
    ("چه چیزی هرچه تقسیم کنی بیشتر می‌شود؟", "محبت"),
    ("چه چیزی بی‌صدا فریاد می‌زند؟", "سکوت"),
    ("چه چیزی را می‌دهی و هنوز داری؟", "قول"),
    ("چه چیزی همیشه می‌آید اما هرگز نمی‌رسد؟", "فردا"),
    ("چه چیزی سیاه است و سفید است و سرخ است؟", "روزنامه"),
]
RIDDLE_ALTS = {
    "اسمت": ["اسم", "نام", "اسم من"], "سن": ["عمر", "سن من"],
    "آینده": ["آینده", "فردا"], "قول": ["قول", "پیمان", "عهد"],
    "سوراخ": ["سوراخ", "چاله"], "زمان": ["زمان", "وقت", "ساعت"],
    "پله": ["پله", "راه پله"], "محبت": ["محبت", "عشق", "مهربانی"],
    "روزنامه": ["روزنامه", "جریده"],
}

QUIZ = [
    ("پایتخت استرالیا؟", ["سیدنی", "کانبرا", "ملبورن", "پرث"], 1, "جغرافیا"),
    ("بزرگ‌ترین سیاره؟", ["زمین", "زحل", "مشتری", "نپتون"], 2, "نجوم"),
    ("سریع‌ترین حیوان خشکی؟", ["شیر", "یوزپلنگ", "اسب", "خرگوش"], 1, "جانوری"),
    ("نماد طلا؟", ["Ag", "Au", "Gd", "Go"], 1, "شیمی"),
    ("نویسنده شاهنامه؟", ["حافظ", "سعدی", "فردوسی", "مولوی"], 2, "ادبیات"),
    ("کوچک‌ترین کشور؟", ["موناکو", "واتیکان", "سان‌مارینو", "لیختن‌اشتاین"], 1, "جغرافیا"),
    ("استخوان بدن بالغ؟", ["۲۰۶", "۳۰۰", "۱۸۰", "۲۵۰"], 0, "بدن"),
    ("سیاره سرخ؟", ["زهره", "مریخ", "عطارد", "اورانوس"], 1, "نجوم"),
    ("واحد مقاومت؟", ["ولت", "آمپر", "اهم", "وات"], 2, "فیزیک"),
    ("بلندترین قله؟", ["دماوند", "اورست", "کلیمانجارو", "آلپ"], 1, "جغرافیا"),
    ("زبان برزیل؟", ["اسپانیایی", "پرتغالی", "انگلیسی", "فرانسوی"], 1, "جغرافیا"),
    ("پایتخت ژاپن؟", ["پکن", "توکیو", "سئول", "بانکوک"], 1, "جغرافیا"),
    ("بزرگ‌ترین اقیانوس؟", ["اطلس", "هند", "آرام", "منجمد"], 2, "جغرافیا"),
    ("سازنده نسبیت؟", ["نیوتن", "انیشتین", "بور", "هاوکینگ"], 1, "علم"),
    ("قلب چند حفره دارد؟", ["۲", "۳", "۴", "۵"], 2, "بدن"),
    ("فرمول آب؟", ["CO2", "H2O", "O2", "NaCl"], 1, "شیمی"),
    ("پایتخت کانادا؟", ["تورنتو", "اتاوا", "ونکوور", "مونترال"], 1, "جغرافیا"),
    ("خالق مونالیزا؟", ["ون‌گوگ", "داوینچی", "پیکاسو", "رامبراند"], 1, "هنر"),
    ("بلندترین حیوان؟", ["فیل", "زرافه", "شتر", "اسب"], 1, "جانوری"),
    ("پایتخت مصر؟", ["قاهره", "اسکندریه", "جیزه", "اقصر"], 0, "جغرافیا"),
    ("سرعت نور تقریباً؟", ["۳۰۰ هزار km/s", "۳۰ هزار km/s", "۳ میلیون km/s", "۳۰۰۰ km/s"], 0, "فیزیک"),
    ("واحد توان؟", ["ژول", "وات", "نیوتن", "پاسکال"], 1, "فیزیک"),
    ("بزرگ‌ترین بیابان گرم؟", ["گبی", "صحرا", "کویر لوت", "آتاباما"], 1, "جغرافیا"),
    ("اختاپوس چند قلب دارد؟", ["۱", "۲", "۳", "۴"], 2, "جانوری"),
    ("خالق مثنوی؟", ["حافظ", "مولوی", "عطار", "سعدی"], 1, "ادبیات"),
    ("نماد نقره؟", ["Ag", "Au", "Si", "Sr"], 0, "شیمی"),
    ("پایتخت ترکیه؟", ["استانبول", "آنکارا", "ازمیر", "بورسا"], 1, "جغرافیا"),
    ("طولانی‌ترین رود جهان؟", ["نیل", "آمازون", "یانگ‌تسه", "می‌سی‌سی‌پی"], 0, "جغرافیا"),
    ("اولین انسان در فضا؟", ["آرمسترانگ", "گاگارین", "ترشکوا", "گلن"], 1, "تاریخ"),
    ("واحد فرکانس؟", ["هرتز", "دسی‌بل", "لوکس", "کلوین"], 0, "فیزیک"),
    ("بزرگ‌ترین عضو بدن؟", ["کبد", "پوست", "ریه", "مغز"], 1, "بدن"),
    ("پایتخت ایران در دوره صفوی؟", ["شیراز", "اصفهان", "تبریز", "تهران"], 1, "تاریخ"),
    ("سیاره با حلقهٔ معروف؟", ["مریخ", "زحل", "زهره", "عطارد"], 1, "نجوم"),
    ("pH آب خالص؟", ["۵", "۷", "۹", "۱۰"], 1, "شیمی"),
    ("سازندهٔ تلفن؟", ["ادیسون", "بل", "تسلا", "مارکونی"], 1, "تاریخ"),
    ("پایتخت آلمان؟", ["مونیخ", "برلین", "هامبورگ", "کلن"], 1, "جغرافیا"),
    ("بزرگ‌ترین قاره؟", ["آفریقا", "آسیا", "اروپا", "آمریکا"], 1, "جغرافیا"),
    ("واحد فشار؟", ["پاسکال", "ژول", "وات", "آمپر"], 0, "فیزیک"),
    ("نویسندهٔ گلستان؟", ["سعدی", "حافظ", "فردوسی", "بیدل"], 0, "ادبیات"),
    ("DNA مخفف چیست؟", ["دئوکسی ریبونوکلئیک اسید", "دی‌نیترو اسید", "دو رشتهٔ نوکلئوتید", "هیچ‌کدام"], 0, "زیست"),
    ("پایتخت اسپانیا؟", ["بارسلون", "مادرید", "سویا", "والنسیا"], 1, "جغرافیا"),
    ("کدام حیوان تخم‌گذار پستاندار است؟", ["کانگورو", "پلاتی‌پوس", "کوالا", "خفاش"], 1, "جانوری"),
    ("واحد انرژی؟", ["ژول", "نیوتن", "پاسکال", "هرتز"], 0, "فیزیک"),
    ("بلندترین آبشار جهان؟", ["نیاگارا", "آنجل", "ویکتوریا", "ایگواسو"], 1, "جغرافیا"),
    ("پایتخت روسیه؟", ["سن‌پترزبورگ", "مسکو", "کازان", "سوچی"], 1, "جغرافیا"),
    ("کدام سیاره گرم‌ترین است؟", ["عطارد", "زهره", "مریخ", "مشتری"], 1, "نجوم"),
    ("خالق نظریه تکامل؟", ["مندل", "داروین", "لامارک", "واتسون"], 1, "زیست"),
    ("پایتخت ایتالیا؟", ["میلان", "رم", "ناپل", "تورین"], 1, "جغرافیا"),
    ("کدام فلز در دمای اتاق مایع است؟", ["سدیم", "جیوه", "قلع", "روی"], 1, "شیمی"),
    ("واحد شدت روشنایی؟", ["کاندلا", "لوکس", "لومن", "وات"], 0, "فیزیک"),
]

WORDS = [
    ("برنامه", "نرم‌افزار"), ("خورشید", "ستارهٔ ما"), ("کتابخانه", "جای کتاب"),
    ("ستاره", "در آسمان شب"), ("دریا", "آب بزرگ"), ("کامپیوتر", "ماشین محاسبه"),
    ("پرنده", "پرواز می‌کند"), ("آسمان", "بالای سر"), ("قهرمان", "برنده"),
    ("دوستی", "رابطهٔ خوب"), ("زندگی", "بودن"), ("پیروزی", "موفقیت"),
    ("اندیشه", "فکر"), ("فرهنگ", "ارزش‌های جامعه"), ("دانش", "علم"),
    ("هنر", "خلاقیت"), ("موسیقی", "صدا و ریتم"), ("طبیعت", "بیرون شهر"),
    ("کهکشان", "مجموعه ستاره"), ("آینده", "پیش رو"), ("کوهستان", "بلندی"),
    ("باران", "از ابر"), ("پنجره", "در دیوار"), ("آینه", "بازتاب"),
    ("شمع", "روشنایی کوچک"), ("قطار", "روی ریل"), ("چراغ", "نور خانه"),
    ("دفتر", "برای نوشتن"), ("مداد", "نوشت‌افزار"), ("قاشق", "ابزار غذا"),
    ("فرش", "زیرانداز"), ("گلدان", "جای گل"), ("سایه", "همراهِ نور"),
    ("بهار", "فصل گل"), ("زمستان", "فصل سرما"), ("پروانه", "حشرهٔ رنگی"),
    ("درخت", "چوب و برگ"), ("رودخانه", "آب جاری"), ("شن", "دانهٔ ساحل"),
    ("بادبان", "روی قایق"), ("لنگر", "نگه‌دارندهٔ کشتی"), ("قطب‌نما", "جهت‌یاب"),
    ("تلسکوپ", "دیدن دور"), ("میکروسکوپ", "دیدن ریز"), ("آزمایش", "امتحان علمی"),
    ("پیام", "حرف فرستاده"), ("نامه", "روی کاغذ"), ("تمبر", "روی پاکت"),
    ("کلید", "بازکننده"), ("قفل", "بسته‌نگه‌دار"), ("ساعت", "زمان‌سنج"),
    ("تقویم", "روزها"), ("نقشه", "راهنمای مسیر"), ("چمدان", "بار سفر"),
    ("بلیت", "اجازهٔ سفر"), ("ایستگاه", "محل توقف"), ("پل", "روی رود"),
    ("فانوس", "چراغ قدیمی"), ("آتش", "گرما و نور"), ("برف", "سفید و سرد"),
]

QUOTES = [
    "«تنها راه انجام کار بزرگ، دوست داشتن کاری است که می‌کنی.» — استیو جابز",
    "«موفقیت یعنی از شکستی به شکست دیگر رفتن بدون از دست دادن اشتیاق.» — چرچیل",
    "«آینده به کسانی تعلق دارد که به زیبایی رؤیاهایشان ایمان دارند.» — الانور روزولت",
    "«سخت‌کوشی استعداد را شکست می‌دهد وقتی استعداد سخت‌کوشی نکند.»",
    "«هر روز صبح دو انتخاب داری: بخوابی و رؤیا ببینی، یا بیدار شوی و دنبالش بروی.»",
    "«کسی که کوه را جابه‌جا کرد، از برداشتن سنگ‌های کوچک شروع کرد.» — کنفوسیوس",
    "«بهترین زمان کاشتن درخت بیست سال پیش بود؛ دومین بهترین زمان، الان است.»",
    "«شجاعت ترس نداشتن نیست؛ ادامه دادن با وجود ترس است.»",
    "«آنچه ما را متوقف می‌کند دیوار نیست، بلکه ترس از دیوار است.»",
    "«دانش سرمایه است، اما عمل سود آن.»",
    "«آرامش از درون می‌آید؛ آن را بیرون نجوی.» — بودا",
    "«هر استادی زمانی مبتدی بوده که تسلیم نشده.»",
    "«کیفیت یعنی درست انجام دادن کار وقتی کسی نگاه نمی‌کند.» — هنری فورد",
    "«ساده‌ترین راه، همیشه آسان‌ترین راه نیست.»",
    "«اگر می‌خواهی سریع بروی تنها برو؛ اگر می‌خواهی دور بروی با دیگران برو.»",
    "«شکست پایان نیست؛ تسلیم شدن پایان است.»",
    "«ذهن مثل چتر نجات است؛ فقط وقتی باز باشد کار می‌کند.»",
    "«به جای شمردن روزها، روزها را قابل شمردن کن.»",
    "«تو نمی‌توانی امواج را متوقف کنی، اما می‌توانی موج‌سواری یاد بگیری.»",
    "«بزرگ‌ترین افتخار در نیفتادن نیست، در هر بار برخاستن است.»",
    "«کلماتی که به خودت می‌گویی، سرنوشتت را می‌سازند.»",
    "«صبر تلخ است اما شیرین‌ترین میوه‌ها را می‌دهد.» — سعدی",
    "«کار امروز را به فردا مینداز؛ فردا هم کار خودش را دارد.»",
    "«هرکس در زندگی‌اش یک بار شانس می‌آورد؛ مهم این است که آماده باشد.»",
    "«تغییر سخت است، اما ماندن در جای اشتباه سخت‌تر.»",
]

PROVERBS = [
    ("قطره قطره جمع گردد وانگهی دریا شود", "پس‌انداز کوچک، نتیجهٔ بزرگ."),
    ("کار نیکو کردن از پر کردن است", "تکرار و تمرین، مهارت می‌آورد."),
    ("از تو حرکت از خدا برکت", "تلاش تو + یاری هستی."),
    ("هر که بامش بیش برفش بیشتر", "مسئولیت بزرگ‌تر، دردسر بیشتر."),
    ("جوجه را آخر پاییز می‌شمارند", "نتیجه را در پایان بسنج."),
    ("دیوار موش دارد موش گوش دارد", "مراقب حرف‌هایت باش."),
    ("آشپز که دوتا شد آش یا شور می‌شود یا بی‌نمک", "مدیریت چندگانه نتیجه را خراب می‌کند."),
    ("مار گزیده از ریسمان سیاه و سفید می‌ترسد", "تجربهٔ تلخ، احتیاط می‌آورد."),
    ("با یک گل بهار نمی‌شود", "یک نشانه کافی نیست."),
    ("کوه به کوه نمی‌رسد آدم به آدم می‌رسد", "دنیا کوچک است."),
    ("نابرده رنج گنج میسر نمی‌شود", "بدون زحمت نتیجه‌ای نیست."),
    ("هر که طاووس خواهد جور هندوستان کشد", "هدف بزرگ، هزینه دارد."),
    ("دوست آن باشد که گیرد دست دوست", "دوست واقعی در سختی معلوم می‌شود."),
    ("چراغی که به خانه رواست به مسجد حرام است", "اولویت با نزدیکان است."),
    ("گر صبر کنی ز غوره حلوا سازی", "صبر نتیجه می‌دهد."),
    ("شنیدن کی بود مانند دیدن", "تجربهٔ مستقیم فرق دارد."),
    ("عقل سالم در بدن سالم است", "سلامت جسم و ذهن به هم bağlı‌اند."),
    ("هر سخن وقتی و هر نکته مکانی دارد", "زمان و جای مناسب مهم است."),
    ("آب که از سر گذشت چه یک وجب چه صد وجب", "وقتی کار از کار گذشت فرق ندارد."),
    ("توانا بود هر که دانا بود", "دانش، قدرت است."),
]

WYR = [
    ("پرواز کنی", "نامرئی شوی"), ("ذهن بخوانی", "آینده ببینی"),
    ("همیشه راست بگویی", "همیشه سکوت کنی"), ("بی‌نیاز از خواب", "بی‌نیاز از غذا"),
    ("سفر به گذشته", "سفر به آینده"), ("در جنگل گم شوی", "در شهر شلوغ"),
    ("همه زبان‌ها بلد باشی", "همه سازها بزنی"), ("ثروت بی‌شهرت", "شهرت بی‌ثروت"),
    ("یک روز رئیس‌جمهور", "یک سال دانشمند"), ("دریا کنار کلبه", "کوهستان کلبه"),
    ("حافظهٔ کامل", "خلاقیت بی‌پایان"), ("همیشه ۲۰ ساله", "همیشه ۴۰ ساله و ثروتمند"),
    ("بدون اینترنت یک ماه", "بدون قهوه یک ماه"), ("کار رؤیایی کم‌درآمد", "کار خسته‌کننده پردرآمد"),
    ("هر روز یک کتاب", "هر روز یک فیلم"), ("تنها سفر کنی", "با گروه بزرگ"),
    ("زمستان ابدی", "تابستان ابدی"), ("حیوان‌ها را بفهمی", "با گیاهان حرف بزنی"),
    ("یک استعداد فوق‌العاده", "ده مهارت خوب"), ("شروع دوباره از کودکی", "ادامه با همین تجربه"),
    ("بی‌گوشی یک هفته", "بی‌تلویزیون یک ماه"), ("صبح زود بیدار", "شب دیر بخواب"),
    ("شهرت جهانی", "آرامش کامل"), ("هدیهٔ شگفت‌انگیز بدهی", "بگیری"),
    ("همیشه خوش‌شانس", "همیشه پرتلاش"),
]

TRUTHS = [
    "آخرین باری که از ته دل خندیدی کی بود؟",
    "بزرگ‌ترین ترست چیست؟",
    "چه چیزی را دوست داری در خودت تغییر دهی؟",
    "بهترین نصیحتی که گرفتی چه بود؟",
    "کدام خاطره همیشه حالت را خوب می‌کند؟",
    "اگر یک روز نامرئی شوی چه می‌کنی؟",
    "چه مهارتی را دوست داری یاد بگیری؟",
    "آخرین کتابی که خواندی؟",
    "کدام شهر را برای زندگی انتخاب می‌کنی؟",
    "چه چیزی باعث می‌شود احساس غرور کنی؟",
    "بدترین بهانه‌ای که برای دیر رسیدن آوردی؟",
    "اگر یک هفته اینترنت نباشد چه می‌کنی؟",
    "کدام غذا را هرگز امتحان نمی‌کنی؟",
    "چه چیزی در دوستی برایت مهم‌تر است؟",
    "آخرین بار کِی از کسی معذرت‌خواهی کردی؟",
    "اگر می‌توانستی یک قانون عوض کنی، کدام؟",
    "چه چیزی سریع عصبانی‌ات می‌کند؟",
    "بزرگ‌ترین رؤیای کودکی‌ات چه بود؟",
    "کدام آهنگ را حفظی؟",
    "چه چیزی را همیشه به تعویق می‌اندازی؟",
]
DARES = [
    "یک شعر دو بیتی همین الان بسرای.",
    "با سه ایموجی یک داستان بگو.",
    "ده ثانیه بدون نفس عمیق تایپ کن!",
    "یک تعریف صادقانه از خودت بنویس.",
    "یک جوک بساز که کلمهٔ «ربات» توش باشد.",
    "اسم پنج حیوان را برعکس بنویس.",
    "یک جمله بگو که همهٔ کلماتش با «س» شروع شود.",
    "سه چیز که امروز بابتشان شکرگزاری بنویس.",
    "یک اسم برای این ربات پیشنهاد بده.",
    "با حروف «مافا» چهار کلمه بساز.",
    "یک هدف کوچک برای امروز بنویس و انجامش بده.",
    "یک پیام محبت‌آمیز برای کسی بفرست.",
    "پنج کلمهٔ هم‌قافیه با «ماه» بنویس.",
    "یک چیستان جدید طراحی کن.",
    "یک خاطرهٔ خنده‌دار در دو خط تعریف کن.",
    "بدون استفاده از حرف «ا» یک جمله بنویس.",
    "سه ورزش که دوست داری را نام ببر و یکی را امروز انجام بده.",
    "یک ضرب‌المثل را به زبان امروزی بازنویسی کن.",
]

EMOJI_Q = [
    ("🦁👑", "شیرشاه"), ("🕷🕸👨", "مرد عنکبوتی"), ("❄️👸", "فروزن"),
    ("🐟🔍", "در جستجوی نمو"), ("🚢🧊💔", "تایتانیک"), ("🦖🏞", "پارک ژوراسیک"),
    ("👨‍🚀🌕", "سفر به ماه"), ("🐼🥋", "پاندای کونگ‌فوکار"), ("🤖❤️", "وال-ای"),
    ("🧙‍♂️⚡👓", "هری پاتر"), ("💍🌋", "ارباب حلقه‌ها"), ("🦇🃏", "بتمن"),
    ("🐝🍯", "زنبور عسل"), ("🌹🕯🏰", "دیو و دلبر"), ("🚗⚡🕰", "بازگشت به آینده"),
    ("👽📞🏠", "ئی‌تی"), ("🦈🏖", "آرواره‌ها"), ("🐒🍌", "کینگ‌کونگ"),
    ("🧊🚢🐧", "عصر یخبندان"), ("👨‍🍳🐀", "راتاتویی"), ("🎈🏠👴", "بالا"),
    ("🐉🦷", "چگونه اژدهای خود را تربیت کنیم"), ("🧞‍♂️🪔", "علاءالدین"),
    ("🐔🥚🏃", "فرار مرغی"), ("🌊🛶🐠", "موانا"),
]

MONSTERS = [
    ("گوبلین ضعیف", 18, 4, 12), ("گرگ خاکستری", 26, 6, 18), ("اسکلت شمشیرزن", 34, 8, 26),
    ("عنکبوت غول‌پیکر", 42, 10, 34), ("روح سرگردان", 50, 12, 45), ("شیطان آتش", 60, 14, 60),
    ("ترول غار", 70, 16, 80), ("اژدهای جوان", 90, 18, 120), ("شکارچی سایه", 105, 21, 150),
    ("گولم سنگی", 125, 24, 190), ("جادوگر تاریکی", 145, 28, 240), ("مار دریایی", 170, 32, 300),
    ("شوالیهٔ نفرین‌شده", 200, 36, 380), ("اژدهای کهن", 260, 44, 520),
]
BOSSES = [("شاه گوبلین‌ها", 160, 22, 400), ("ارباب سایه‌ها", 320, 40, 900), ("اژدهای سیاه", 520, 55, 2000)]

MORSE = {
    **{c: v for c, v in zip(string.ascii_uppercase,
        ".- -... -.-. -.. . ..-. --. .... .. .--- -.- .-.. -- -. --- .--. --.- .-. ... - ..- ...- .-- -..- -.-- --..".split())},
    **{str(i): v for i, v in enumerate("----- .---- ..--- ...-- ....- ..... -.... --... ---.. ----.".split())},
}

CITIES = [("تهران", 3.5), ("لندن", 0), ("نیویورک", -5), ("توکیو", 9), ("دبی", 4),
          ("استانبول", 3), ("پاریس", 1), ("سیدنی", 11), ("مسکو", 3), ("پکن", 8),
          ("دهلی", 5.5), ("برلین", 1), ("لس‌آنجلس", -8), ("تورنتو", -5),
          ("بانکوک", 7), ("سنگاپور", 8)]

UNITS = {
    "length": {"m": 1, "km": 1000, "cm": .01, "mm": .001, "mi": 1609.344, "ft": .3048, "in": .0254, "yd": .9144},
    "weight": {"kg": 1, "g": .001, "mg": 1e-6, "lb": .453592, "oz": .0283495, "t": 1000},
    "data": {"b": 1, "kb": 1024, "mb": 1048576, "gb": 1073741824, "tb": 1099511627776},
    "speed": {"ms": 1, "kmh": 1 / 3.6, "mph": .44704, "kn": .514444},
    "time": {"s": 1, "m": 60, "h": 3600, "d": 86400, "wk": 604800},
    "area": {"m2": 1, "km2": 1e6, "cm2": 1e-4, "ha": 1e4, "acre": 4046.8564224, "ft2": .09290304},
    "volume": {"l": 1, "ml": .001, "m3": 1000, "gal": 3.785411784, "cup": .24},
    "energy": {"j": 1, "kj": 1000, "cal": 4.184, "kcal": 4184, "wh": 3600, "kwh": 3.6e6},
}
UNIT_FA = {
    "کیلومترمربع": "km2", "مترمربع": "m2", "سانتی‌متر": "cm", "سانتی متر": "cm",
    "میلی‌متر": "mm", "میلی متر": "mm", "کیلومتر": "km", "متر": "m", "مایل": "mi",
    "فوت": "ft", "اینچ": "in", "یارد": "yd",
    "کیلوگرم": "kg", "کیلو": "kg", "میلی‌گرم": "mg", "گرم": "g", "پوند": "lb",
    "اونس": "oz", "تن": "t",
    "ترابایت": "tb", "گیگابایت": "gb", "مگابایت": "mb", "کیلوبایت": "kb", "بایت": "b",
    "میلی‌لیتر": "ml", "لیتر": "l", "گالن": "gal",
    "ثانیه": "s", "دقیقه": "m", "ساعت": "h", "روز": "d", "هفته": "wk",
    "سلسیوس": "c", "فارنهایت": "f", "کلوین": "k",
    "هکتار": "ha", "جریب": "acre", "ژول": "j", "کیلوژول": "kj",
    "کیلوکالری": "kcal", "کالری": "cal", "کیلووات ساعت": "kwh",
}

# ---------------- encode / when helpers (باگ‌گیری‌شده) ----------------
def _rot13(t):
    out = []
    for c in t:
        if "a" <= c <= "z":
            out.append(chr((ord(c) - 97 + 13) % 26 + 97))
        elif "A" <= c <= "Z":
            out.append(chr((ord(c) - 65 + 13) % 26 + 65))
        else:
            out.append(c)
    return "".join(out)

def _caesar(t, sh):
    """باگ نسخه قبل: حروف فارسی را هم شیفت می‌داد و خراب می‌کرد → فقط ASCII."""
    out = []
    for c in t:
        if "a" <= c <= "z":
            out.append(chr((ord(c) - 97 + sh) % 26 + 97))
        elif "A" <= c <= "Z":
            out.append(chr((ord(c) - 65 + sh) % 26 + 65))
        else:
            out.append(c)
    return "".join(out)

def enc_dec(t, kind, d):
    try:
        if kind == "b64":
            return base64.b64encode(t.encode()).decode() if d == "e" else base64.b64decode(t).decode()
        if kind == "b32":
            return base64.b32encode(t.encode()).decode() if d == "e" else base64.b32decode(t.upper().strip()).decode()
        if kind == "rot13":
            return _rot13(t)
        if kind == "hex":
            return t.encode().hex() if d == "e" else bytes.fromhex(t.strip()).decode()
        if kind == "bin":
            return (" ".join(format(b, "08b") for b in t.encode()) if d == "e"
                    else bytes(int(x, 2) for x in t.split()).decode())
        if kind == "url":
            return up.quote(t, safe="") if d == "e" else up.unquote(t)
        if kind == "rev":
            return t[::-1]
        if kind == "caesar":
            return _caesar(t, 3 if d == "e" else -3)
        if kind == "morse":
            if d == "e":
                return " / ".join(" ".join(MORSE.get(c, "?") for c in w) for w in t.upper().split())
            inv = {v: k for k, v in MORSE.items()}
            return " ".join("".join(inv.get(c, "?") for c in w.split()) for w in t.split(" / "))
    except Exception:
        return None
    return None

def conv_unit(t):
    s = norm(t or "").strip().lower()
    for fa, en in sorted(UNIT_FA.items(), key=lambda x: -len(x[0])):
        s = s.replace(fa, " " + en + " ")
    s = s.replace("->", " to ").replace("=", " to ").replace("به", " to ").replace("در", " to ")
    s = re.sub(r"\s+", " ", s).strip()
    m = re.match(r"^([0-9]+(?:\.[0-9]+)?)\s*([a-z0-9]+)\s*to\s*([a-z0-9]+)$", s)
    if not m:
        return None
    v, a, b = float(m[1]), m[2], m[3]
    if a in ("c", "f", "k") and b in ("c", "f", "k"):
        x = v + 273.15 if a == "c" else (v + 459.67) * 5 / 9 if a == "f" else v
        r = x - 273.15 if b == "c" else x * 9 / 5 - 459.67 if b == "f" else x
        return f"{v}°{a.upper()} = {round(r, 4)}°{b.upper()}"
    for fam in UNITS.values():
        if a in fam and b in fam:
            return f"{v:g} {a} = {round(v * fam[a] / fam[b], 8):g} {b}"
    return None

def parse_when(t):
    s = re.sub(r"\s+", " ", norm(t or "").strip())
    m = re.match(r"^(\d+)\s*(m|min|دقیقه|h|hour|ساعت|d|day|روز)\s+(.+)$", s, re.I)
    if m:
        u = m[2].lower()
        mult = {"m": 60, "min": 60, "دقیقه": 60, "h": 3600, "hour": 3600,
                "ساعت": 3600, "d": 86400, "day": 86400, "روز": 86400}[u]
        return time.time() + int(m[1]) * mult, m[3]
    m = re.match(r"^(\d{1,2}):(\d{2})\s+(.+)$", s)
    if m and int(m[1]) < 24 and int(m[2]) < 60:
        n = datetime.now(TEHRAN)
        due = n.replace(hour=int(m[1]), minute=int(m[2]), second=0, microsecond=0)
        if due <= n:
            due += timedelta(days=1)
        return due.timestamp(), m[3]
    m = re.match(r"^(\d{4})[/-](\d{1,2})[/-](\d{1,2})\s+(\d{1,2}):(\d{2})\s+(.+)$", s)
    if m:
        try:
            y, mo, d, hh, mm = (int(m[i]) for i in range(1, 6))
            if hh > 23 or mm > 59:
                return None
            gy, gm, gd = (y, mo, d) if y > 1700 else j2g(y, mo, d)
            due = datetime(gy, gm, gd, hh, mm, tzinfo=TEHRAN)
            return due.timestamp(), m[6]
        except Exception:
            return None
    return None

def conv_base(t):
    names = {"dec": 10, "bin": 2, "hex": 16, "oct": 8, "دهدهی": 10, "دودویی": 2, "هگز": 16}
    a = norm(t or "").lower().split()
    if len(a) != 3 or a[1] not in names or a[2] not in names or len(a[0]) > 40:
        return None
    try:
        v = int(a[0], names[a[1]])
        if abs(v) > 10 ** 30:
            return None
        b = names[a[2]]
        s = {10: str(v), 2: bin(v)[2:], 16: hex(v)[2:], 8: oct(v)[2:]}[b]
        return f"{a[0]} ({a[1]}) = {s} ({a[2]})"
    except Exception:
        return None

def clean_fa_text(t):
    s = norm(t or "")
    s = re.sub(r"[ \t]{2,}", " ", s)
    s = re.sub(r"\s+([،.!؟?:;])", r"\1", s)
    s = re.sub(r"([،.!؟?:;])(?=\S)", r"\1 ", s)
    for suf in ("می ", "نمی ", "ها ", "های ", "هایی ", "ای ", "تر ", "ترین "):
        s = s.replace(suf, suf.strip() + "\u200c")
    return s.strip()

# ---------------- FREE APIS ----------------
async def api_get(url, **kw):
    r = await _http().get(url, **kw)
    r.raise_for_status()
    if len(r.content) > 6 * 1024 * 1024:
        raise RuntimeError("پاسخ سرویس بیش از حد بزرگ است")
    return r

async def wx_weather(city):
    r = await api_get(f"https://wttr.in/{up.quote(city)}?format=j1&lang=fa", timeout=20)
    j = r.json()
    c = j["current_condition"][0]
    desc = (c.get("lang_fa") or [{}])[0].get("value") or c["weatherDesc"][0]["value"]
    out = [f"🌤 {city}: {c['temp_C']}°C — {desc}",
           f"💧 رطوبت {c['humidity']}% | 💨 باد {c['windspeedKmph']}km/h | 👁 دید {c.get('visibility','?')}km"]
    for d in j.get("weather", [])[:3]:
        out.append(f"📅 {d['date']}: {d['mintempC']}° تا {d['maxtempC']}°")
    return "\n".join(out)

async def wx_wiki(q):
    r = await api_get("https://fa.wikipedia.org/w/api.php",
                      params={"action": "opensearch", "search": q, "limit": 1, "format": "json"}, timeout=20)
    j = r.json()
    if not j[1]:
        return "یافت نشد."
    title = j[1][0]
    r2 = await api_get("https://fa.wikipedia.org/api/rest_v1/page/summary/" + up.quote(title.replace(" ", "_")), timeout=20)
    s = r2.json()
    link = s.get("content_urls", {}).get("desktop", {}).get("page", "")
    return f"📚 {s.get('title')}\n{s.get('extract', '—')}\n🔗 {link}"

async def wx_ddg(q):
    if TAVILY_API_KEY:
        try:
            r = await _http().post("https://api.tavily.com/search",
                                   json={"api_key": TAVILY_API_KEY, "query": q, "max_results": 3,
                                         "include_answer": True}, timeout=25)
            if r.status_code == 200:
                j = r.json()
                ans = j.get("answer") or ""
                src = "\n".join("🔗 " + x.get("url", "") for x in j.get("results", [])[:3])
                if ans:
                    return f"🔎 {ans}\n{src}"
        except Exception:
            pass
    r = await api_get("https://api.duckduckgo.com/", params={"q": q, "format": "json", "no_html": 1}, timeout=20)
    j = r.json()
    if j.get("AbstractText"):
        return f"🔎 {j['AbstractText']}\n🔗 {j.get('AbstractURL', '')}"
    rel = j.get("RelatedTopics", [])
    if rel and isinstance(rel[0], dict):
        return "🔎 " + rel[0].get("Text", "") + "\n🔗 " + rel[0].get("FirstURL", "")
    return "نتیجهٔ فوری نبود؛ /wiki را امتحان کن."

async def wx_news(src):
    feeds = {"bbc": "https://feeds.bbci.co.uk/persian/rss.xml",
             "zoomit": "https://www.zoomit.ir/feed/",
             "isna": "https://www.isna.ir/rss",
             "irna": "https://www.irna.ir/rss",
             "varzesh3": "https://www.varzesh3.com/rss/all"}
    if src not in feeds:
        return "منبع نامعتبر."
    r = await api_get(feeds[src], timeout=20)
    root = ET.fromstring(r.content)
    items = root.findall(".//item")[:7]
    return "\n\n".join(f"📰 {i.findtext('title', '')}\n🔗 {i.findtext('link', '')}" for i in items) or "خبری نبود."

async def wx_prices():
    r = await api_get("https://api.coingecko.com/api/v3/simple/price",
                      params={"ids": "bitcoin,ethereum,dogecoin,tron,litecoin,tether,solana",
                              "vs_currencies": "usd"}, timeout=20)
    j = r.json()
    fa = {"bitcoin": "بیت‌کوین", "ethereum": "اتریوم", "dogecoin": "دوج", "tron": "ترون",
          "litecoin": "لایت‌کوین", "tether": "تتر", "solana": "سولانا"}
    out = ["💱 کریپتو (CoinGecko):"] + [f"• {fa.get(k, k)}: {v['usd']:,}$" for k, v in j.items()]
    try:
        r2 = await api_get("https://open.er-api.com/v6/latest/USD", timeout=15)
        out.append(f"\n💵 دلار (نرخ رسمی): {int(r2.json()['rates']['IRR']):,} ریال")
    except Exception:
        pass
    return "\n".join(out)

async def wx_dict(w):
    r = await api_get(f"https://api.dictionaryapi.dev/api/v2/entries/en/{up.quote(w)}", timeout=20)
    j = r.json()[0]
    out = [f"📖 {j['word']} {j.get('phonetic', '')}"]
    for m in j.get("meanings", [])[:3]:
        out.append(f"[{m['partOfSpeech']}] {m['definitions'][0]['definition']}")
    return "\n".join(out)

async def wx_tr(t):
    pair = "fa|en" if is_fa(t) else "en|fa"
    r = await api_get("https://api.mymemory.translated.net/get",
                      params={"q": t[:450], "langpair": pair}, timeout=20)
    return clean_model_output(r.json()["responseData"]["translatedText"]) + "\n(سرویس رایگان MyMemory)"

async def wx_short(u):
    if not re.match(r"^https?://", u or ""):
        return "⚠️ لینک باید با http:// یا https:// شروع شود."
    r = await api_get("https://is.gd/create.php", params={"format": "simple", "url": u}, timeout=20)
    return r.text.strip()

async def wx_qr(text):
    r = await api_get("https://api.qrserver.com/v1/create-qr-code/",
                      params={"size": "400x400", "data": text[:900]}, timeout=25)
    return r.content

# ---------------- GAMES ----------------
async def _greply(update, text, markup=None):
    q = update.callback_query
    if q:
        try:
            await q.edit_message_text(text, reply_markup=markup)
            return
        except Exception:
            try:
                await q.message.reply_text(text, reply_markup=markup)
                return
            except Exception:
                return
    await update.effective_message.reply_text(text, reply_markup=markup)

def games_kb():
    return kb([
        [("🎯 حدس عدد", "g:guess"), ("✊ سنگ‌کاغذ‌قیچی", "g:rps")],
        [("⭕ دوز با AI", "g:ttt"), ("🔤 حدس کلمه", "g:hang")],
        [("🧠 کوییز", "g:quiz"), ("🧮 چالش ریاضی", "g:math")],
        [("😀 ایموجی‌کوییز", "g:emoji"), ("🧩 حافظه", "g:mem")],
        [("🔗 واژه‌زنجیر", "g:chain"), ("🤔 چیستان", "g:riddle")],
        [("⚔️ RPG", "g:rpg"), ("📖 داستان تعاملی", "g:story")],
        [("🎲 تاس", "g:dice"), ("🎰 شرط", "g:bet")],
        [("⚖️ دو راهی", "g:wyr"), ("🎭 جرأت/حقیقت", "g:td")],
        [("🔮 فال حافظ", "g:fal"), ("😂 جوک", "g:joke")],
        [("💡 دانستنی", "g:fact"), ("📜 ضرب‌المثل", "g:proverb")],
        [("✨ جمله انگیزشی", "g:quote")],
        [("🔙 منو", "m:main")],
    ])

async def game_guess(update, context):
    db.setgame(update.effective_user.id, "guess", {"n": random.randint(1, 100), "tries": 7})
    await _greply(update, "🎯 عددی بین ۱ تا ۱۰۰ انتخاب کردم.\n۷ فرصت داری؛ عدد را بفرست!", back_kb())

async def game_rps(update, context, choice=None):
    uid = update.effective_user.id
    r = db.get(uid)
    if not r or r["coins"] < 10:
        await _greply(update, "💰 حداقل ۱۰ سکه لازم داری.", back_kb())
        return
    if choice is None:
        await _greply(update, "✊✋✌️ انتخاب کن (شرط ۱۰ سکه):",
                      kb([[("✊ سنگ", "rps:0"), ("✋ کاغذ", "rps:1"), ("✌️ قیچی", "rps:2")],
                          [("🔙", "m:games")]]))
        return
    choice = max(0, min(2, int(choice)))
    b = random.randint(0, 2)
    names = ["سنگ", "کاغذ", "قیچی"]
    win = (choice - b) % 3 == 1
    draw = choice == b
    delta = 0 if draw else (15 if win else -10)
    db.x("UPDATE users SET coins=MAX(0,coins+?) WHERE id=?", (delta, uid))
    await award(context, uid, xp=5 if win else 1)
    res = "🤝 مساوی" if draw else "🎉 بردی! +15💰" if win else "😅 باختی -10💰"
    await _greply(update, f"من: {names[b]} | تو: {names[choice]}\n{res}", back_kb())

_TTT_LINES = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)]

def _ttt_win(b, p):
    return any(all(b[i] == p for i in l) for l in _TTT_LINES)

def _ttt_best(b):
    memo = {}
    def mm(bd, me, depth):
        key = ("".join(bd), me)
        if key in memo:
            return memo[key]
        if _ttt_win(bd, "O"):
            return 10 - depth
        if _ttt_win(bd, "X"):
            return depth - 10
        if " " not in bd:
            return 0
        sc = []
        for i in range(9):
            if bd[i] == " ":
                bd[i] = "O" if me else "X"
                sc.append(mm(bd, not me, depth + 1))
                bd[i] = " "
        v = max(sc) if me else min(sc)
        memo[key] = v
        return v
    best, bi = -99, 0
    for i in range(9):
        if b[i] == " ":
            b[i] = "O"
            s = mm(b, False, 1)
            b[i] = " "
            if s > best:
                best, bi = s, i
    return bi

def _ttt_kb(b):
    sym = {" ": "⬜", "X": "❌", "O": "⭕"}
    return kb([[(sym[b[r * 3 + c]], f"ttt:{r * 3 + c}") for c in range(3)] for r in range(3)]
              + [[("🔄 جدید", "g:ttt"), ("🔙", "m:games")]])

async def game_ttt(update, context, move=None):
    uid = update.effective_user.id
    g = db.game(uid, "ttt") or {"b": [" "] * 9}
    if (move is not None and 0 <= move < 9 and g["b"][move] == " "
            and not _ttt_win(g["b"], "X") and not _ttt_win(g["b"], "O")):
        g["b"][move] = "X"
        if not _ttt_win(g["b"], "X") and " " in g["b"]:
            g["b"][_ttt_best(g["b"])] = "O"
        db.setgame(uid, "ttt", g)
    b = g["b"]
    msg = "⭕ دوز با AI (تو ❌)"
    if _ttt_win(b, "X"):
        msg = "🎉 بردی! +30💰"
        db.x("UPDATE users SET coins=coins+30 WHERE id=?", (uid,))
        await award(context, uid, xp=20)
        db.delgame(uid, "ttt")
    elif _ttt_win(b, "O"):
        msg = "🤖 من بردم! دوباره؟"
        db.delgame(uid, "ttt")
    elif " " not in b:
        msg = "🤝 مساوی! +5💰"
        db.x("UPDATE users SET coins=coins+5 WHERE id=?", (uid,))
        db.delgame(uid, "ttt")
    await _greply(update, msg, _ttt_kb(b))

async def game_hang(update, context):
    w, hint = random.choice(WORDS)
    db.setgame(update.effective_user.id, "hang", {"w": w, "hint": hint, "ok": [], "bad": [], "left": 6})
    await _greply(update, f"🔤 حدس کلمه! ۶ جان\n💡 راهنما: {hint}\n{'⬜' * len(w)}\nیک حرف یا کل کلمه را بفرست.", back_kb())

def _hang_show(g):
    return (" ".join(c if c in g["ok"] else "⬜" for c in g["w"])
            + f"\n💡 {g.get('hint', '')}"
            + f"\nجان: {'❤️' * g['left']}{'🖤' * (6 - g['left'])}"
            + f"\nغلط‌ها: {' '.join(g['bad']) or '—'}")

async def game_quiz(update, context, pick=None):
    uid = update.effective_user.id
    g = db.game(uid, "quiz")
    if pick is None or not g:
        seen = db.pref(uid, "quiz_seen", []) or []
        pool = [i for i in range(len(QUIZ)) if i not in seen] or list(range(len(QUIZ)))
        i = random.choice(pool)
        seen = (seen + [i])[-25:]
        db.setpref(uid, "quiz_seen", seen)
        db.setgame(uid, "quiz", {"i": i})
        q, opts, _, cat = QUIZ[i]
        await _greply(update, f"🧠 [{cat}] {q}",
                      kb([[(o, f"quiz:{j}") for j, o in enumerate(opts)]] + [[("🔙", "m:games")]]))
        return
    q, opts, correct, cat = QUIZ[g["i"]]
    ok = pick == correct
    if ok:
        db.x("UPDATE users SET coins=coins+10 WHERE id=?", (uid,))
        await award(context, uid, xp=10)
    db.delgame(uid, "quiz")
    await _greply(update, "✅ درست! +10💰" if ok else f"❌ غلط. جواب: {opts[correct]}", back_kb())

async def game_math(update, context):
    a, b, op = random.randint(2, 30), random.randint(2, 15), random.choice(["+", "-", "*"])
    ans = {"+": a + b, "-": a - b, "*": a * b}[op]
    db.setgame(update.effective_user.id, "math", {"ans": ans, "round": 1, "score": 0})
    await _greply(update, f"🧮 چالش ۳ مرحله‌ای!\nمرحله ۱: {a} {op} {b} = ?", back_kb())

async def game_bet(update, context):
    uid = update.effective_user.id
    if time.time() - float(db.pref(uid, "bet_t", 0) or 0) < 20:
        await _greply(update, "⏳ هر ۲۰ ثانیه یک شرط.", back_kb())
        return
    if db.get(uid)["coins"] < 20:
        await _greply(update, "💰 حداقل ۲۰ سکه.", back_kb())
        return
    db.setpref(uid, "bet_t", time.time())
    win = random.random() < 0.45
    db.x("UPDATE users SET coins=MAX(0,coins+?) WHERE id=?", (25 if win else -20, uid))
    await _greply(update, "🎰 " + ("🎉 بردی! +25💰" if win else "💨 باختی -20💰"), back_kb())

async def game_dice(update, context):
    d = await update.effective_message.reply_dice()
    await asyncio.sleep(3)
    await update.effective_message.reply_text(f"🎲 تاس تو: {d.dice.value}", back_kb())

async def game_fal(update, context):
    f = random.choice(HAFEZ)
    await _greply(update, f"🔮 فال حافظ:\n{f[0]}\n\n💫 تعبیر: {f[1]}", back_kb())

async def game_joke(update, context):
    await _greply(update, "😂 " + random.choice(JOKES), back_kb())

async def game_fact(update, context):
    await _greply(update, "💡 " + random.choice(FACTS), back_kb())

async def game_quote(update, context):
    await _greply(update, "✨ " + random.choice(QUOTES), back_kb())

async def game_proverb(update, context):
    p = random.choice(PROVERBS)
    await _greply(update, f"📜 {p[0]}\n💬 یعنی: {p[1]}", back_kb())

async def game_riddle(update, context):
    r = random.choice(RIDDLES)
    db.setgame(update.effective_user.id, "riddle", {"a": r[1]})
    await _greply(update, "🤔 " + r[0] + "\nجواب را بفرست!", back_kb())

async def game_emoji(update, context):
    e, a = random.choice(EMOJI_Q)
    db.setgame(update.effective_user.id, "emoji", {"a": a})
    await _greply(update, f"😀 اسم فیلم/کارتون را حدس بزن:\n{e}\n(جواب را بنویس)", back_kb())

async def game_wyr(update, context, pick=None):
    uid = update.effective_user.id
    g = db.game(uid, "wyr")
    if pick is None or not g:
        i = random.randrange(len(WYR))
        db.setgame(uid, "wyr", {"i": i})
        a, b = WYR[i]
        await _greply(update, "⚖️ کدام را انتخاب می‌کنی؟",
                      kb([[(a, "wyr:0")], [(b, "wyr:1")], [("🔄 بعدی", "g:wyr")], [("🔙", "m:games")]]))
        return
    a, b = WYR[g["i"]]
    chosen = a if pick == 0 else b
    pct = random.randint(35, 65)
    db.delgame(uid, "wyr")
    await award(context, uid, xp=2)
    await _greply(update, f"⚖️ تو: «{chosen}»\n📊 حدود {pct}٪ مثل تو انتخاب کردند.",
                  kb([[("🔄 بعدی", "g:wyr")], [("🔙", "m:games")]]))

async def game_td(update, context, kind=None):
    if kind is None:
        await _greply(update, "🎭 جرأت یا حقیقت؟",
                      kb([[("❓ حقیقت", "td:t"), ("💪 جرأت", "td:d")], [("🔙", "m:games")]]))
        return
    txt = random.choice(TRUTHS) if kind == "t" else random.choice(DARES)
    await award(context, update.effective_user.id, xp=2)
    await _greply(update, ("❓ " if kind == "t" else "💪 ") + txt,
                  kb([[("🔄 بعدی", "g:td")], [("🔙", "m:games")]]))

async def game_memory(update, context):
    seq = "".join(random.choice("۱۲۳۴۵۶۷۸۹") for _ in range(5))
    db.setgame(update.effective_user.id, "mem", {"s": seq, "len": 5})
    await _greply(update, f"🧩 این دنباله را ۵ ثانیه به خاطر بسپار:\n\n{seq}\n\nبعد از ۵ ثانیه بدون نگاه، تکرارش کن.", back_kb())

async def game_chain(update, context):
    w = random.choice(WORDS)[0]
    db.setgame(update.effective_user.id, "chain", {"last": w[-1], "used": [w], "score": 0})
    await _greply(update, f"🔗 واژه‌زنجیر! من: «{w}»\nحالا کلمه‌ای بگو که با «{w[-1]}» شروع شود.", back_kb())

def _rpg_new():
    return {"hp": 100, "max": 100, "atk": 12, "arm": 0, "gold": 30, "lvl": 1, "pot": 1, "mob": None, "kills": 0}

def _rpg_stat(g):
    return (f"⚔️ جنگجو سطح {g['lvl']}\n❤️ {g['hp']}/{g['max']} {bar(g['hp'], g['max'])}\n"
            f"🗡 حمله {g['atk']} | 🛡 زره {g.get('arm', 0)} | 💰 طلا {g['gold']} | 🧪 {g['pot']} | ☠️ {g.get('kills', 0)}")

def _rpg_kb(g):
    rows = [[("🗺 کاوش", "rpg:explore"), ("🛌 استراحت(10طلا)", "rpg:rest")],
            [("🧪 معجون(" + str(g["pot"]) + ")", "rpg:potion"), ("🛒 فروشگاه", "rpg:shop")],
            [("📊 وضعیت", "rpg:stat"), ("🔙 خروج", "m:games")]]
    if g["mob"]:
        rows.insert(0, [("⚔️ حمله", "rpg:attack"), ("🏃 فرار", "rpg:flee")])
    return kb(rows)

async def game_rpg(update, context, act=None):
    uid = update.effective_user.id
    g = db.game(uid, "rpg") or _rpg_new()
    msg = ""
    if act == "explore":
        roll = random.random()
        if g["lvl"] >= 5 and roll < 0.12:
            m = random.choice(BOSSES)
            g["mob"] = {"name": "👑 " + m[0], "hp": m[1], "atk": m[2], "gold": m[3], "boss": True}
            msg = f"👑 باس ظاهر شد: {m[0]}! ❤️{m[1]} 🗡{m[2]}"
        elif roll < 0.72:
            m = random.choice(MONSTERS[:min(len(MONSTERS), g["lvl"] + 2)])
            g["mob"] = {"name": m[0], "hp": m[1], "atk": m[2], "gold": m[3]}
            msg = f"⚠️ {m[0]} ظاهر شد! ❤️{m[1]} 🗡{m[2]}"
        else:
            loot = random.randint(5, 25)
            g["gold"] += loot
            msg = f"💰 گنج: +{loot} طلا"
    elif act == "attack" and g["mob"]:
        d = random.randint(max(1, g["atk"] - 3), g["atk"] + 5)
        g["mob"]["hp"] -= d
        msg = f"⚔️ {d} آسیب زدی!"
        if g["mob"]["hp"] <= 0:
            reward = g["mob"]["gold"]
            g["gold"] += reward
            g["kills"] = g.get("kills", 0) + 1
            g["lvl"] += 1
            g["max"] += 10
            g["hp"] = g["max"]
            g["atk"] += 2
            msg += f"\n🏆 کشتی! +{reward}طلا | سطح {g['lvl']}"
            g["mob"] = None
            await award(context, uid, xp=15, coins=5)
        else:
            raw = random.randint(max(1, g["mob"]["atk"] - 2), g["mob"]["atk"] + 3)
            hd = max(1, raw - g.get("arm", 0))
            g["hp"] -= hd
            msg += f"\n🩸 {hd} آسیب خوردی!"
            if g["hp"] <= 0:
                msg += "\n💀 مُردی! از نو..."
                g = _rpg_new()
                await award(context, uid, xp=3)
    elif act == "flee":
        g["mob"] = None
        msg = "🏃 فرار کردی!"
    elif act == "rest":
        if g["gold"] >= 10:
            g["gold"] -= 10
            g["hp"] = g["max"]
            msg = "🛌 کامل درمان شدی."
        else:
            msg = "💰 طلا کافی نیست."
    elif act == "potion":
        if g["pot"] > 0:
            g["pot"] -= 1
            g["hp"] = min(g["max"], g["hp"] + 40)
            msg = "🧪 +40❤️"
        else:
            msg = "🧪 معجون نداری."
    elif act == "shop":
        db.setgame(uid, "rpg", g)
        await _greply(update, "🛒 فروشگاه:\n🧪 معجون ۱۵ طلا | 🗡 شمشیر ۴۰ طلا (+4 حمله) | 🛡 زره ۶۰ طلا (+3 دفاع)",
                      kb([[("🧪 معجون", "rpg:buyp"), ("🗡 شمشیر", "rpg:buys")],
                          [("🛡 زره", "rpg:buya"), ("🔙 برگشت", "rpg:stat")]]))
        return
    elif act in ("buyp", "buys", "buya"):
        if act == "buyp" and g["gold"] >= 15:
            g["gold"] -= 15; g["pot"] += 1; msg = "🧪 خریدی!"
        elif act == "buys" and g["gold"] >= 40:
            g["gold"] -= 40; g["atk"] += 4; msg = "🗡 +4 حمله!"
        elif act == "buya" and g["gold"] >= 60:
            g["gold"] -= 60; g["arm"] = g.get("arm", 0) + 3; msg = "🛡 +3 دفاع!"
        else:
            msg = "💰 طلا کافی نیست."
    db.setgame(uid, "rpg", g)
    text = (msg + "\n" if msg else "") + _rpg_stat(g)
    if g["mob"]:
        text += f"\n👹 {g['mob']['name']} ❤️{g['mob']['hp']}"
    await _greply(update, text, _rpg_kb(g))

async def rpg_buy(update, context, item):
    act = {"potion": "buyp", "sword": "buys", "armor": "buya"}.get(item)
    if not act:
        await update.effective_message.reply_text("🛒 /rpgbuy potion|sword|armor")
        return
    await game_rpg(update, context, act)

async def game_story(update, context, choice=None):
    uid = update.effective_user.id
    g = db.game(uid, "story") or {"hist": []}
    if choice:
        g["hist"].append("انتخاب کاربر: " + choice)
    else:
        g["hist"] = ["شروع داستان؛ ژانر تصادفی جذاب"]
    try:
        msgs = [{"role": "system", "content":
                 "داستان تعاملی فارسی بساز. هر بار یک صحنهٔ کوتاه ۳ خطی و دقیقاً ۳ انتخاب شماره‌دار بده. "
                 "بعد از حدود ۶ صحنه پایان بده. " + LANG_RULE}]
        msgs += [{"role": "user", "content": h} for h in g["hist"][-6:]]
        out = await ai_raw(msgs, 500, user_fa=True)
        g["hist"].append(out)
        db.setgame(uid, "story", g)
        await _greply(update, out, kb([[("۱", "story:1"), ("۲", "story:2"), ("۳", "story:3")],
                                       [("🔚 پایان", "story:end")], [("🔙", "m:games")]]))
    except Exception as e:
        await soft_fail(update, context, "داستان تعاملی", e)

async def text_game_handler(update, context, text):
    """بازی‌های متنی فعال؛ اگر مصرف شد True."""
    uid = update.effective_user.id
    t = norm(text).strip()

    g = db.game(uid, "guess")
    if g and t.isdigit():
        n = int(t)
        g["tries"] -= 1
        if n == g["n"]:
            db.delgame(uid, "guess")
            db.x("UPDATE users SET coins=coins+20 WHERE id=?", (uid,))
            await award(context, uid, xp=15)
            await update.effective_message.reply_text("🎉 درست! +20💰", reply_markup=back_kb())
            return True
        if g["tries"] <= 0:
            db.delgame(uid, "guess")
            await update.effective_message.reply_text(f"😅 تمام! عدد {g['n']} بود.", reply_markup=back_kb())
            return True
        db.setgame(uid, "guess", g)
        hint = "⬆️ بالاتر" if n < g["n"] else "⬇️ پایین‌تر"
        await update.effective_message.reply_text(f"{hint} | فرصت: {g['tries']}")
        return True

    g = db.game(uid, "hang")
    if g:
        s = t.replace(" ", "")
        if len(s) == 1:
            ch = s
            if ch in g["w"]:
                if ch not in g["ok"]:
                    g["ok"].append(ch)
            elif ch not in g["bad"]:
                g["bad"].append(ch)
                g["left"] -= 1
        elif 2 <= len(s) <= 20:
            if s == g["w"]:
                g["ok"] = list(set(g["w"]))
            else:
                g["left"] -= 1
                g["bad"].append(s[:6])
        else:
            return False
        if all(x in g["ok"] for x in g["w"]):
            db.delgame(uid, "hang")
            db.x("UPDATE users SET coins=coins+25 WHERE id=?", (uid,))
            await award(context, uid, xp=15)
            await update.effective_message.reply_text(f"🎉 کلمه «{g['w']}»! +25💰", reply_markup=back_kb())
            return True
        if g["left"] <= 0:
            db.delgame(uid, "hang")
            await update.effective_message.reply_text(f"💀 باختی! کلمه «{g['w']}»", reply_markup=back_kb())
            return True
        db.setgame(uid, "hang", g)
        await update.effective_message.reply_text(_hang_show(g))
        return True

    g = db.game(uid, "math")
    if g and re.fullmatch(r"-?\d+", t):
        ok = int(t) == g["ans"]
        g["score"] += int(ok)
        g["round"] += 1
        if g["round"] > 3:
            db.delgame(uid, "math")
            reward = g["score"] * 8
            db.x("UPDATE users SET coins=coins+? WHERE id=?", (reward, uid))
            await award(context, uid, xp=g["score"] * 5)
            await update.effective_message.reply_text(f"🏁 پایان! {g['score']}/3 → +{reward}💰", reply_markup=back_kb())
            return True
        hi = 20 + g["round"] * 15
        a, b, op = random.randint(2, hi), random.randint(2, 15), random.choice(["+", "-", "*"])
        g["ans"] = {"+": a + b, "-": a - b, "*": a * b}[op]
        db.setgame(uid, "math", g)
        await update.effective_message.reply_text(f"{'✅' if ok else '❌'} مرحله {g['round']}: {a} {op} {b} = ?")
        return True

    g = db.game(uid, "riddle")
    if g and 1 <= len(t) <= 40:
        ans = norm(g["a"]).strip()
        alts = [ans] + [norm(x) for x in RIDDLE_ALTS.get(g["a"], [])]
        ok = any(a and a in norm(text).lower() for a in alts)
        db.delgame(uid, "riddle")
        if ok:
            db.x("UPDATE users SET coins=coins+10 WHERE id=?", (uid,))
            await award(context, uid, xp=8)
        await update.effective_message.reply_text("🎉 درست! +10💰" if ok else "🙈 جواب: " + g["a"],
                                                  reply_markup=back_kb())
        return True

    g = db.game(uid, "emoji")
    if g and 1 <= len(t) <= 40:
        ok = norm(g["a"]).replace(" ", "") in norm(text).lower().replace(" ", "")
        db.delgame(uid, "emoji")
        if ok:
            db.x("UPDATE users SET coins=coins+12 WHERE id=?", (uid,))
            await award(context, uid, xp=8)
        await update.effective_message.reply_text("🎉 درست! +12💰" if ok else "🙈 جواب: " + g["a"],
                                                  reply_markup=back_kb())
        return True

    g = db.game(uid, "mem")
    if g and re.fullmatch(r"[0-9]{3,12}", t):
        ok = t == g["s"]
        db.delgame(uid, "mem")
        if ok:
            db.x("UPDATE users SET coins=coins+15 WHERE id=?", (uid,))
            await award(context, uid, xp=10)
        await update.effective_message.reply_text("🧩 عالی! +15💰" if ok else f"🙈 درستش: {g['s']}",
                                                  reply_markup=back_kb())
        return True

    g = db.game(uid, "chain")
    if g and re.fullmatch(r"[\u0600-\u06FF]{2,20}", t):
        if t[0] != g["last"]:
            await update.effective_message.reply_text(f"⚠️ باید با «{g['last']}» شروع شود.")
            return True
        if t in g["used"]:
            await update.effective_message.reply_text("⚠️ تکراری است!")
            return True
        g["used"].append(t)
        g["score"] += 1
        pool = [w for w, _ in WORDS if w[0] == t[-1] and w not in g["used"]]
        if not pool:
            db.delgame(uid, "chain")
            db.x("UPDATE users SET coins=coins+? WHERE id=?", (g["score"] * 5, uid))
            await award(context, uid, xp=g["score"] * 3)
            await update.effective_message.reply_text(
                f"🏆 من کلمه ندارم! بردی {g['score']} دور → +{g['score'] * 5}💰", reply_markup=back_kb())
            return True
        w = random.choice(pool)
        g["used"].append(w)
        g["last"] = w[-1]
        db.setgame(uid, "chain", g)
        await update.effective_message.reply_text(f"🔗 من: «{w}»\nنوبت تو با «{w[-1]}» (امتیاز {g['score']})")
        return True
    return False

# ---------------- TOOLS ----------------
def tools_kb():
    return kb([
        [("🔢 ماشین‌حساب", "t:calc"), ("📐 تبدیل واحد", "t:unit")],
        [("📅 سه تقویم", "t:date"), ("🎂 سن", "t:age")],
        [("🔐 رمزساز", "t:pass"), ("🧬 کدگذاری", "t:enc")],
        [("🔢 عدد به حروف", "t:n2f"), ("📊 شمارش", "t:count")],
        [("🌍 ساعت جهانی", "t:clock"), ("🎨 رنگ", "t:color")],
        [("🌤 آب‌وهوا", "t:weather"), ("💱 قیمت‌ها", "t:price")],
        [("📰 اخبار", "t:news"), ("📚 ویکی", "t:wiki")],
        [("🔎 جستجو", "t:search"), ("🌐 ترجمه", "t:tr")],
        [("📖 لغت", "t:dict"), ("🔗 کوتاه‌کننده", "t:short")],
        [("📱 QR", "t:qr"), ("💰 مالی", "t:fin")],
        [("🔒 هش", "t:hash"), ("🆔 UUID", "t:uuid")],
        [("🔁 تبدیل مبنا", "t:base"), ("🧹 پاک‌سازی متن", "t:clean")],
        [("🔙 منو", "m:main")],
    ])

async def tool_calc(update, context, text=None):
    if not text:
        set_mode(context, "calc")
        await update.effective_message.reply_text("🔢 عبارت را بفرست (sqrt, sin, log, ^):", reply_markup=back_kb())
        return
    v = safe_calc(text)
    await update.effective_message.reply_text(f"🧮 {v}" if v is not None else "⚠️ نفهمیدم.", reply_markup=back_kb())

async def tool_unit(update, context, text=None):
    if not text:
        set_mode(context, "unit")
        await update.effective_message.reply_text("📐 مثال: 10 km mi | 30 c f | ۱۰ کیلومتر به مایل", reply_markup=back_kb())
        return
    await update.effective_message.reply_text(conv_unit(text) or "⚠️ نفهمیدم.", reply_markup=back_kb())

async def tool_date(update, context, text=None):
    if not text:
        set_mode(context, "date")
        await update.effective_message.reply_text("📅 تاریخ: 1405/10/06 یا 2026-12-27", reply_markup=back_kb())
        return
    t = norm(text).strip().replace("-", "/")
    p = [int(x) for x in t.split("/") if x.isdigit()]
    if len(p) != 3:
        await update.effective_message.reply_text("⚠️ فرمت سال/ماه/روز")
        return
    try:
        y, mo, d = p
        if y > 1700:
            gy, gm, gd = y, mo, d
            jy, jm, jd = to_jalali(y, mo, d)
        else:
            jy, jm, jd = y, mo, d
            gy, gm, gd = j2g(y, mo, d)
        iy, im, idd = g2i(gy, gm, gd)
        wd = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"][date(gy, gm, gd).weekday()]
        await update.effective_message.reply_text(
            f"📅 شمسی: {jy}/{jm:02d}/{jd:02d}\n🌍 میلادی: {gy}/{gm:02d}/{gd:02d}\n"
            f"🌙 قمری(تقریبی): {iy}/{im:02d}/{idd:02d}\n📆 {wd}", reply_markup=back_kb())
    except Exception:
        await update.effective_message.reply_text("⚠️ تاریخ نامعتبر.", reply_markup=back_kb())

def _next_bday(gm, gd, n):
    for y in (n.year, n.year + 1, n.year + 2):
        try:
            d = date(y, gm, gd)
        except ValueError:
            d = date(y, gm, 28)
        if d >= n:
            return d
    return date(n.year + 1, gm, 28)

async def tool_age(update, context, text=None):
    if not text:
        set_mode(context, "age")
        await update.effective_message.reply_text("🎂 تولدت (شمسی): 1380-05-15", reply_markup=back_kb())
        return
    try:
        y, mo, d = [int(x) for x in norm(text).replace("-", "/").split("/")]
        gy, gm, gd = j2g(y, mo, d)
        b = date(gy, gm, gd)
        n = datetime.now(TEHRAN).date()
        if b > n:
            raise ValueError
        days = (n - b).days
        nb = _next_bday(gm, gd, n)
        await update.effective_message.reply_text(
            f"🎂 سن: {days // 365} سال\n📆 {days:,} روز زندگی\n⏳ تولد بعدی: {(nb - n).days} روز",
            reply_markup=back_kb())
    except Exception:
        await update.effective_message.reply_text("⚠️ فرمت: 1380-05-15", reply_markup=back_kb())

async def tool_pass(update, context, text=None):
    n = int(norm(text)) if text and norm(text).isdigit() else 16
    n = max(8, min(64, n))
    pool = string.ascii_letters + string.digits + "!@#$%^&*-_=+"
    while True:
        p = "".join(secrets.choice(pool) for _ in range(n))
        if (any(c.islower() for c in p) and any(c.isupper() for c in p)
                and any(c.isdigit() for c in p) and any(c in "!@#$%^&*-_=+" for c in p)):
            break
    await update.effective_message.reply_text(f"🔐 رمز امن:\n{p}", reply_markup=back_kb())

async def tool_enc_menu(update, context, d="e"):
    await update.effective_message.reply_text("🧬 کدگذاری:", reply_markup=kb([
        [(t, f"enc:{d}:{k}") for k, t in [("b64", "Base64"), ("b32", "Base32"), ("morse", "مورس")]],
        [(t, f"enc:{d}:{k}") for k, t in [("hex", "هگز"), ("bin", "باینری"), ("url", "URL")]],
        [(t, f"enc:{d}:{k}") for k, t in [("rot13", "ROT13"), ("caesar", "سزار"), ("rev", "برعکس")]],
        [("🔙 منو", "m:tools")]]))

async def tool_num2fa(update, context, text=None):
    if not text:
        set_mode(context, "n2f")
        await update.effective_message.reply_text("🔢 عدد را بفرست:", reply_markup=back_kb())
        return
    try:
        await update.effective_message.reply_text("📝 " + num2fa(int(norm(text))), reply_markup=back_kb())
    except Exception:
        await update.effective_message.reply_text("⚠️ عدد صحیح بفرست.")

async def tool_count(update, context, text=None):
    if not text:
        set_mode(context, "count")
        await update.effective_message.reply_text("📊 متن را بفرست:", reply_markup=back_kb())
        return
    words = len(text.split())
    await update.effective_message.reply_text(
        f"📊 کاراکتر: {len(text)} | بدون فاصله: {len(re.sub(r'\\s', '', text))}\n"
        f"کلمه: {words} | خط: {text.count(chr(10)) + 1} | زمان مطالعه: ~{max(1, words // 200)} دقیقه",
        reply_markup=back_kb())

async def tool_clock(update, context):
    n = datetime.now(timezone.utc)
    await update.effective_message.reply_text(
        "🌍 ساعت جهانی:\n" + "\n".join(f"• {c}: {(n + timedelta(hours=h)).strftime('%H:%M')}" for c, h in CITIES),
        reply_markup=back_kb())

async def tool_color(update, context, text=None):
    if not text:
        pal = ["#" + "".join(random.choice("0123456789ABCDEF") for _ in range(6)) for _ in range(5)]
        set_mode(context, "color")
        await update.effective_message.reply_text("🎨 پالت:\n" + " | ".join(pal) + "\nیا هگز بفرست:", reply_markup=back_kb())
        return
    await update.effective_message.reply_text(hex2rgb(text) or "⚠️ هگز نامعتبر.", reply_markup=back_kb())

async def tool_hash(update, context, text=None):
    if not text:
        set_mode(context, "hash")
        await update.effective_message.reply_text("🔒 متن را بفرست:", reply_markup=back_kb())
        return
    b = text.encode()
    await update.effective_message.reply_text(
        f"🔒 SHA256:\n{hashlib.sha256(b).hexdigest()}\n\nSHA1:\n{hashlib.sha1(b).hexdigest()}\n\n"
        f"MD5 (فقط چک‌سام):\n{hashlib.md5(b).hexdigest()}", reply_markup=back_kb())

async def tool_uuid(update, context):
    await update.effective_message.reply_text(
        f"🆔 UUID4:\n{_uuid.uuid4()}\n\n🔑 توکن ۳۲:\n{secrets.token_urlsafe(24)}", reply_markup=back_kb())

async def tool_base(update, context, text=None):
    if not text:
        set_mode(context, "base")
        await update.effective_message.reply_text("🔁 مثال: 255 dec hex | 1010 bin dec", reply_markup=back_kb())
        return
    await update.effective_message.reply_text(conv_base(text) or "⚠️ نفهمیدم.", reply_markup=back_kb())

async def tool_clean(update, context, text=None):
    if not text:
        set_mode(context, "clean")
        await update.effective_message.reply_text("🧹 متن را بفرست تا نیم‌فاصله و فاصله‌ها مرتب شود:", reply_markup=back_kb())
        return
    await update.effective_message.reply_text("🧹 نتیجه:\n" + clean_fa_text(text), reply_markup=back_kb())

async def _api_tool(update, context, text, mode, fn, need_text=True):
    if need_text and not text:
        set_mode(context, mode)
        await update.effective_message.reply_text("بفرست:", reply_markup=back_kb())
        return
    w = await update.effective_message.reply_text("⏳ دریافت...")
    try:
        out = await fn(text) if need_text else await fn()
        await safe_delete(w)
        await send_long(update.effective_message, out, back_kb())
    except Exception:
        try:
            await w.edit_text("⚠️ سرویس در دسترس نیست؛ بعداً دوباره.")
        except Exception:
            pass

async def tool_weather(update, context, text=None):
    await _api_tool(update, context, text or "Tehran", "weather", wx_weather)

async def tool_wiki(update, context, text=None):
    await _api_tool(update, context, text, "wiki", wx_wiki)

async def tool_search(update, context, text=None):
    await _api_tool(update, context, text, "search", wx_ddg)

async def tool_tr(update, context, text=None):
    if not text:
        set_mode(context, "tr")
        await update.effective_message.reply_text("🌐 متن را بفرست:", reply_markup=back_kb())
        return
    w = await update.effective_message.reply_text("🌐 ترجمه...")
    try:
        if AI_API_KEY:
            out = await ai_raw([{"role": "system", "content": AI_MAGIC["tr"][1]},
                                {"role": "user", "content": text}], 900, user_fa=False)
        else:
            out = await wx_tr(text)
        await safe_delete(w)
        await send_long(update.effective_message, out, back_kb())
    except Exception:
        try:
            await w.edit_text("⚠️ ترجمه ناموفق.")
        except Exception:
            pass

async def tool_dict(update, context, text=None):
    await _api_tool(update, context, text, "dict", wx_dict)

async def tool_short(update, context, text=None):
    await _api_tool(update, context, text, "short", wx_short)

async def tool_price(update, context):
    await _api_tool(update, context, None, "price", wx_prices, need_text=False)

async def tool_news_menu(update, context):
    await update.effective_message.reply_text("📰 منبع:", reply_markup=kb([
        [("بی‌بی‌سی", "news:bbc"), ("زومیت", "news:zoomit")],
        [("ایسنا", "news:isna"), ("ایرنا", "news:irna")],
        [("ورزش۳", "news:varzesh3")], [("🔙", "m:tools")]]))

async def tool_news(update, context, src):
    w = await update.effective_message.reply_text("📰 دریافت...")
    try:
        out = await wx_news(src)
        await safe_delete(w)
        await send_long(update.effective_message, out, back_kb())
    except Exception:
        try:
            await w.edit_text("⚠️ ناموفق.")
        except Exception:
            pass

async def tool_qr(update, context, text=None):
    if not text:
        set_mode(context, "qr")
        await update.effective_message.reply_text("📱 متن/لینک برای QR:", reply_markup=back_kb())
        return
    try:
        await update.effective_message.reply_photo(await wx_qr(text), caption="📱 QR")
    except Exception:
        await update.effective_message.reply_text("⚠️ QR ناموفق.")

async def tool_fin_menu(update, context):
    await update.effective_message.reply_text(
        "💰 ابزار مالی:\n/loan مبلغ نرخ٪ سال\n/off قیمت درصد\n/percent عدد درصد\n/bmi قدcm وزنkg\n/water وزنkg",
        reply_markup=back_kb())

async def tool_loan(update, context, text):
    try:
        a = norm(text).split()
        p, r, y = float(a[0]), float(a[1]) / 1200, int(a[2]) * 12
        if p <= 0 or y <= 0:
            raise ValueError
        q = p * r * (1 + r) ** y / ((1 + r) ** y - 1) if r else p / y
        await update.effective_message.reply_text(
            f"🏦 قسط ماهانه: {q:,.0f}\nجمع: {q * y:,.0f}\nسود: {q * y - p:,.0f}", reply_markup=back_kb())
    except Exception:
        await update.effective_message.reply_text("فرمت: /loan 100000000 23 3")

async def tool_off(update, context, text):
    try:
        a = norm(text).split()
        p, d = float(a[0]), float(a[1])
        await update.effective_message.reply_text(
            f"🏷 تخفیف: {p * d / 100:,.0f}\nنهایی: {p * (1 - d / 100):,.0f}", reply_markup=back_kb())
    except Exception:
        await update.effective_message.reply_text("فرمت: /off 500000 30")

async def tool_percent(update, context, text):
    try:
        a = norm(text).split()
        x, y = float(a[0]), float(a[1])
        await update.effective_message.reply_text(f"٪ {y} از {x} = {x * y / 100:,.2f}", reply_markup=back_kb())
    except Exception:
        await update.effective_message.reply_text("فرمت: /percent 200 15")

async def tool_bmi(update, context, text):
    try:
        a = norm(text).split()
        h, w = float(a[0]) / 100, float(a[1])
        if h <= 0:
            raise ValueError
        b = w / h ** 2
        s = "لاغر" if b < 18.5 else "نرمال ✅" if b < 25 else "اضافه‌وزن" if b < 30 else "چاق"
        await update.effective_message.reply_text(f"⚖️ BMI: {b:.1f} — {s}\n(جایگزین نظر پزشک نیست)", reply_markup=back_kb())
    except Exception:
        await update.effective_message.reply_text("فرمت: /bmi 175 70")

async def tool_water(update, context, text):
    try:
        await update.effective_message.reply_text(
            f"💧 آب روزانه: {float(norm(text)) * 0.033:.1f} لیتر (تقریبی)", reply_markup=back_kb())
    except Exception:
        await update.effective_message.reply_text("فرمت: /water 70")

# ---------------- SUPPORT ----------------
async def support_open(update, context):
    st = "🟢 آنلاین" if db.kv("sup", "online") == "online" else "🔴 آفلاین (پیامت ثبت می‌شود)"
    await update.effective_message.reply_text(f"🆘 پشتیبانی {st}\nدسته را انتخاب کن:", reply_markup=kb([
        [("🔧 فنی", "s:cat:فنی"), ("💰 مالی", "s:cat:مالی")],
        [("🐞 باگ", "s:cat:باگ"), ("💡 پیشنهاد", "s:cat:پیشنهاد")],
        [("💬 سایر", "s:cat:سایر")], [("🔙 منو", "m:main")]]))

async def support_start(update, context, cat):
    uid = update.effective_user.id
    tid = db.ticket_open(uid, cat)
    set_mode(context, "support", tid=tid)
    db.log(uid, "support", f"تیکت #{tid} ({cat})")
    await update.effective_message.reply_text(
        f"🎫 تیکت #{tid} باز شد ({cat}).\nپیامت را بفرست؛ پاسخ را همین‌جا می‌گیری.", reply_markup=support_kb())

async def support_relay(update, context, uid, tid, m):
    try:
        await context.bot.send_message(uid, f"📨 پاسخ پشتیبانی (تیکت #{tid}):")
        await context.bot.copy_message(uid, ROOT_ADMIN, m.message_id)
        db.x("INSERT INTO tmsgs(tid,uid,role,text,ts) VALUES(?,?,?,?,?)",
             (tid, ROOT_ADMIN, "admin", m.text or m.caption or "[رسانه]", now_iso()))
        db.ticket_touch(tid)
        db.log(uid, "reply", f"تیکت #{tid}")
        await m.reply_text("✅ ارسال شد.")
    except Forbidden:
        db.x("UPDATE users SET blocked=1 WHERE id=?", (uid,))
        db.log(uid, "leave", "مسدود")
        await m.reply_text("⚠️ کاربر ربات را مسدود کرده.")
    except Exception as e:
        await m.reply_text("⚠️ ارسال ناموفق: " + str(e)[:120])

async def support_close(update, context, tid):
    uid = db.one("SELECT uid FROM tickets WHERE id=?", (tid,))
    db.ticket_close(tid)
    if uid:
        try:
            await context.bot.send_message(uid, "🔚 تیکت بسته شد. چه امتیازی می‌دهی؟",
                                           reply_markup=kb([[("⭐" * i, f"rate:{tid}:{i}") for i in range(1, 6)]]))
        except Exception:
            pass

async def support_rate(update, context, tid, n):
    n = max(1, min(5, int(n)))
    db.x("UPDATE tickets SET rating=? WHERE id=?", (n, tid))
    await update.effective_message.reply_text("🙏 ممنون از امتیازت! " + "⭐" * n, reply_markup=back_kb())

async def support_transcript(update, context, tid):
    rows = db.rows("SELECT * FROM tmsgs WHERE tid=? ORDER BY id", (tid,))
    txt = (f"رونوشت تیکت #{tid}\n" + "\n".join(
        f"[{fa_time(r['ts'])}] {'کاربر' if r['role'] == 'user' else 'پشتیبانی'}: {r['text']}" for r in rows))
    await update.effective_message.reply_document(InputFile(txt.encode(), filename=f"ticket_{tid}.txt"))

# ---------------- DESK ----------------
def desk_kb():
    return kb([
        [("📝 یادداشت", "p:note"), ("📃 یادداشت‌ها", "p:notes")],
        [("✅ افزودن کار", "p:todoadd"), ("📋 کارها", "p:todo")],
        [("💸 ثبت خرج", "p:costadd"), ("📊 خرج‌ها", "p:cost")],
        [("🔁 افزودن عادت", "p:habitadd"), ("📈 عادت‌ها", "p:habit")],
        [("⏰ یادآور جدید", "p:remadd"), ("🗓 یادآورها", "p:rem")],
        [("💌 کپسول زمان", "p:cap")],
        [("🔙 منو", "m:main")],
    ])

async def desk_note(update, context, text=None):
    if not text:
        set_mode(context, "note")
        await update.effective_message.reply_text("📝 متن یادداشت را بفرست:", reply_markup=back_kb())
        return
    db.x("INSERT INTO notes(uid,text,ts) VALUES(?,?,?)", (update.effective_user.id, text[:2000], now_iso()))
    await update.effective_message.reply_text("📝 ذخیره شد.", reply_markup=back_kb())

async def desk_notes(update, context):
    rows = db.rows("SELECT * FROM notes WHERE uid=? ORDER BY id DESC LIMIT 15", (update.effective_user.id,))
    if not rows:
        await update.effective_message.reply_text("📝 یادداشتی نیست.", reply_markup=back_kb())
        return
    txt = "\n".join(f"#{r['id']} {r['text'][:120]}" for r in rows)
    await update.effective_message.reply_text(txt, reply_markup=kb([
        [("🗑 حذف آخرین", "p:delnote")], [("🔙", "m:desk")]]))

async def desk_todo(update, context, text=None):
    if not text:
        set_mode(context, "todo")
        await update.effective_message.reply_text("✅ متن کار را بفرست:", reply_markup=back_kb())
        return
    db.x("INSERT INTO todos(uid,text,ts) VALUES(?,?,?)", (update.effective_user.id, text[:300], now_iso()))
    await desk_todos(update, context)

async def desk_todos(update, context):
    rows = db.rows("SELECT * FROM todos WHERE uid=? AND done=0 ORDER BY id DESC LIMIT 12", (update.effective_user.id,))
    if not rows:
        await update.effective_message.reply_text("✅ کاری نمانده!", reply_markup=back_kb())
        return
    await update.effective_message.reply_text("✅ کارها (بزن انجام شود):",
        kb([[(f"⬜ {r['text'][:28]}", f"todo:{r['id']}")] for r in rows] + [[("🔙", "m:desk")]]))

async def desk_todo_done(update, context, tid):
    db.x("UPDATE todos SET done=1 WHERE id=? AND uid=?", (tid, update.effective_user.id))
    await award(context, update.effective_user.id, xp=3)
    await update.effective_message.reply_text("✅ انجام شد! +3XP", reply_markup=back_kb())

async def desk_cost(update, context, text=None):
    if not text:
        set_mode(context, "cost")
        await update.effective_message.reply_text("💸 مبلغ و دسته: 50000 غذا", reply_markup=back_kb())
        return
    a = norm(text).split()
    try:
        amt = float(a[0])
    except Exception:
        await update.effective_message.reply_text("⚠️ مبلغ عددی نیست.")
        return
    db.x("INSERT INTO costs(uid,amount,cat,ts) VALUES(?,?,?,?)",
         (update.effective_user.id, amt, " ".join(a[1:])[:40] or "سایر", now_iso()))
    await update.effective_message.reply_text("💸 ثبت شد.", reply_markup=back_kb())

async def desk_costs(update, context):
    uid = update.effective_user.id
    rows = db.rows("SELECT cat,SUM(amount) s FROM costs WHERE uid=? GROUP BY cat ORDER BY s DESC", (uid,))
    tot = sum(r["s"] for r in rows)
    mon = db.one("SELECT COALESCE(SUM(amount),0) FROM costs WHERE uid=? AND ts LIKE ?", (uid, today()[:7] + "%")) or 0
    body = "\n".join(f"• {r['cat']}: {r['s']:,.0f}" for r in rows) or "—"
    await update.effective_message.reply_text(f"💸 خرج‌ها:\n{body}\nجمع کل: {tot:,.0f}\nاین ماه: {mon:,.0f}",
                                              reply_markup=back_kb())

async def desk_habit(update, context, text=None):
    if not text:
        set_mode(context, "habit")
        await update.effective_message.reply_text("🔁 نام عادت را بفرست:", reply_markup=back_kb())
        return
    db.x("INSERT INTO habits(uid,name) VALUES(?,?)", (update.effective_user.id, text[:60]))
    await desk_habits(update, context)

async def desk_habits(update, context):
    rows = db.rows("SELECT * FROM habits WHERE uid=? LIMIT 10", (update.effective_user.id,))
    if not rows:
        await update.effective_message.reply_text("🔁 عادتی نیست.", reply_markup=back_kb())
        return
    await update.effective_message.reply_text("🔁 عادت‌ها (امروز بزن ✅):",
        kb([[(f"{r['name'][:24]} 🔥{r['streak']}", f"hab:{r['id']}")] for r in rows] + [[("🔙", "m:desk")]]))

async def desk_habit_check(update, context, hid):
    uid = update.effective_user.id
    rows = db.rows("SELECT * FROM habits WHERE id=? AND uid=?", (hid, uid))
    if not rows:
        return
    r = rows[0]
    t = today()
    if r["last"] == t:
        await update.effective_message.reply_text("امروز زدی ✅", reply_markup=back_kb())
        return
    y = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    st = r["streak"] + 1 if r["last"] == y else 1
    db.x("UPDATE habits SET streak=?,last=? WHERE id=?", (st, t, hid))
    await award(context, uid, xp=5, coins=5)
    await update.effective_message.reply_text(f"🔥 {r['name']} — استریک {st}! +5💰", reply_markup=back_kb())

async def desk_remind(update, context, text=None):
    if not text:
        set_mode(context, "remind")
        await update.effective_message.reply_text(
            "⏰ مثال:\n10m متن\n۱۰ دقیقه متن\n14:30 متن\n1405/10/06 12:00 متن", reply_markup=back_kb())
        return
    p = parse_when(text)
    if not p:
        await update.effective_message.reply_text("⚠️ فرمت نفهمیدم.")
        return
    due, txt = p
    db.x("INSERT INTO reminders(uid,due,text,kind) VALUES(?,?,?,'remind')", (update.effective_user.id, due, txt[:500]))
    await update.effective_message.reply_text(
        f"⏰ تنظیم شد: {fa_time(datetime.fromtimestamp(due, timezone.utc).isoformat())}", reply_markup=back_kb())

async def desk_reminds(update, context):
    rows = db.rows("SELECT * FROM reminders WHERE uid=? ORDER BY due LIMIT 12", (update.effective_user.id,))
    if not rows:
        await update.effective_message.reply_text("⏰ یادآوری نیست.", reply_markup=back_kb())
        return
    await update.effective_message.reply_text("⏰ یادآورها (بزن حذف شود):",
        kb([[(f"🗑 {fa_time(datetime.fromtimestamp(r['due'], timezone.utc).isoformat())} {r['text'][:14]}",
              f"rem:{r['id']}")] for r in rows] + [[("🔙", "m:desk")]]))

async def desk_capsule(update, context, text=None):
    if not text:
        set_mode(context, "capsule")
        await update.effective_message.reply_text("💌 نامه به آینده:\n1405/12/29 12:00 متن", reply_markup=back_kb())
        return
    p = parse_when(text)
    if not p or p[0] < time.time() + 3600:
        await update.effective_message.reply_text("⚠️ حداقل ۱ ساعت بعد.")
        return
    db.x("INSERT INTO reminders(uid,due,text,kind) VALUES(?,?,?,'capsule')",
         (update.effective_user.id, p[0], p[1][:1000]))
    await update.effective_message.reply_text("💌 کپسول زمان بسته شد! در موعد مقرر می‌رسد.", reply_markup=back_kb())

# ---------------- ECONOMY UI ----------------
async def eco_daily(update, context):
    uid = update.effective_user.id
    r = db.get(uid)
    t = today()
    if db.pref(uid, "bonus") == t:
        await update.effective_message.reply_text("🎁 امروز گرفتی! فردا بیا.", reply_markup=back_kb())
        return
    amt = 20 + random.randint(0, 30) + min(r["streak"], 30)
    db.setpref(uid, "bonus", t)
    db.x("UPDATE users SET coins=coins+? WHERE id=?", (amt, uid))
    await award(context, uid, xp=5)
    await update.effective_message.reply_text(f"🎁 +{amt}💰 (استریک {r['streak']} روز)", reply_markup=back_kb())

async def eco_shop(update, context):
    await update.effective_message.reply_text(
        f"🛍 فروشگاه | 💰 {db.get(update.effective_user.id)['coins']}", reply_markup=kb([
            [("🏷 لقب دلخواه — 500💰", "shop:title"), ("⚡ XP دوبرابر ۲۴ساعته — 300💰", "shop:boost")],
            [("➕ سهمیه اضافه — 200💰", "shop:quota"), ("🎖 مدال طلایی — 1000💰", "shop:badge")],
            [("🔙 منو", "m:main")]]))

async def eco_buy(update, context, item):
    uid = update.effective_user.id
    r = db.get(uid)
    cost = {"title": 500, "boost": 300, "quota": 200, "badge": 1000}.get(item)
    if cost is None:
        return
    if r["coins"] < cost:
        await update.effective_message.reply_text("💰 کافی نیست!", reply_markup=back_kb())
        return
    if item == "title":
        set_mode(context, "shop_title")
        await update.effective_message.reply_text("🏷 لقبت را بفرست (۲۴ کاراکتر):", reply_markup=back_kb())
        return
    if item == "badge" and "🥇" in (r["badges"] or ""):
        await update.effective_message.reply_text("🎖 این مدال را داری!", reply_markup=back_kb())
        return
    db.x("UPDATE users SET coins=MAX(0,coins-?) WHERE id=?", (cost, uid))
    if item == "boost":
        db.setpref(uid, "boost", time.time() + 86400)
    if item == "quota":
        db.setpref(uid, "extra_quota", int(db.pref(uid, "extra_quota", 0) or 0) + 20)
    if item == "badge":
        db.x("UPDATE users SET badges=badges||' 🥇' WHERE id=?", (uid,))
    await update.effective_message.reply_text("✅ خرید انجام شد!", reply_markup=back_kb())

async def eco_give(update, context, text):
    """انتقال اتمیک سکه (باگ race نسخه قبل رفع شد)."""
    try:
        a = norm(text).split()
        to, amt = int(a[0]), int(a[1])
        me = update.effective_user.id
        if amt < 10 or me == to or not db.get(to):
            raise ValueError
        with db.lock:
            cur = db.c.execute("SELECT coins FROM users WHERE id=?", (me,)).fetchone()
            if not cur or cur[0] < amt:
                await update.effective_message.reply_text("💰 کافی نیست.")
                return
            db.c.execute("UPDATE users SET coins=coins-? WHERE id=?", (amt, me))
            db.c.execute("UPDATE users SET coins=coins+? WHERE id=?", (amt, to))
            db.c.commit()
        db.log(me, "coin", f"حواله {amt} به {to}")
        await update.effective_message.reply_text("✅ حواله شد.")
        try:
            await context.bot.send_message(to, f"💰 {amt} سکه هدیه گرفتی!")
        except Exception:
            pass
    except Exception:
        await update.effective_message.reply_text("⚠️ /give شناسه مقدار (حداقل ۱۰)")

async def eco_top(update, context, kind="xp"):
    col = {"xp": "xp", "coins": "coins", "refs": "refs", "streak": "streak"}.get(kind, "xp")
    fa = {"xp": "🧠 XP", "coins": "💰 سکه", "refs": "🤝 رفرال", "streak": "🔥 استریک"}
    rows = db.rows(f"SELECT name,{col} v FROM users WHERE banned=0 ORDER BY {col} DESC LIMIT 10")
    txt = f"🏆 برترین‌ها — {fa.get(kind, '🧠 XP')}\n" + "\n".join(
        f"{i + 1}. {r['name']} — {r['v']}" for i, r in enumerate(rows))
    await update.effective_message.reply_text(txt, reply_markup=kb([
        [("🧠", "top:xp"), ("💰", "top:coins"), ("🤝", "top:refs"), ("🔥", "top:streak")],
        [("🔙", "m:main")]]))

async def eco_ref(update, context):
    uname = BOT_USERNAME_CACHE or (await context.bot.get_me()).username
    await update.effective_message.reply_text(
        f"🔗 لینک رفرال تو:\nhttps://t.me/{uname}?start=ref_{update.effective_user.id}\nهر دعوت = 50💰+30XP",
        reply_markup=back_kb())

# ---------------- MODE DISPATCHER ----------------
async def handle_mode_text(update, context, mode, text):
    """حالت‌های متنی غیرادمین؛ اگر مصرف شد True."""
    clear_mode(context)
    simple = {
        "calc": tool_calc, "unit": tool_unit, "date": tool_date, "age": tool_age,
        "n2f": tool_num2fa, "count": tool_count, "color": tool_color,
        "weather": tool_weather, "wiki": tool_wiki, "search": tool_search,
        "tr": tool_tr, "dict": tool_dict, "short": tool_short, "qr": tool_qr,
        "hash": tool_hash, "base": tool_base, "clean": tool_clean,
        "note": desk_note, "todo": desk_todo, "cost": desk_cost, "habit": desk_habit,
        "remind": desk_remind, "capsule": desk_capsule,
    }
    if mode in simple:
        await simple[mode](update, context, text)
        return True
    if mode == "say":
        await speak_flow(update, context, text); return True
    if mode == "image":
        await image_flow(update, context, text); return True
    if mode == "gif":
        await gif_text_flow(update, context, text); return True
    if mode == "quad":
        await quad_flow(update, context, text); return True
    if mode == "sticker":
        await sticker_flow(update, context, prompt=text); return True
    if mode == "gifphoto":
        await update.effective_message.reply_text("🖼 یک عکس بفرست تا متحرکش کنم.", reply_markup=back_kb()); return True
    if mode == "shop_title":
        if len(text) <= 24:
            db.x("UPDATE users SET title=? WHERE id=?", (text, update.effective_user.id))
            await update.effective_message.reply_text("🏷 لقب ثبت شد!", reply_markup=back_kb())
        else:
            await update.effective_message.reply_text("⚠️ حداکثر ۲۴ کاراکتر.", reply_markup=back_kb())
        return True
    if mode.startswith("enc:"):
        parts = mode.split(":")
        if len(parts) == 3:
            v = enc_dec(text, parts[2], parts[1])
            await update.effective_message.reply_text(v or "⚠️ ناموفق.", reply_markup=back_kb())
        return True
    if mode.startswith("ai:"):
        await ai_magic_flow(update, context, mode[3:], text)
        return True
    return False

# ---------------- CHECKER LOOP (یادآور + صبح + واچ‌داگ رم) ----------------
async def checker_loop(app):
    while True:
        try:
            now = time.time()
            for r in db.rows("SELECT * FROM reminders WHERE due<=? ORDER BY due LIMIT 200", (now,)):
                try:
                    icon = "💌 کپسول زمان از گذشته!" if r["kind"] == "capsule" else "⏰ یادآور!"
                    await app.bot.send_message(r["uid"], f"{icon}\n{r['text']}")
                except Forbidden:
                    db.x("UPDATE users SET blocked=1 WHERE id=?", (r["uid"],))
                except RetryAfter as e:
                    await asyncio.sleep(float(e.retry_after) + 1)
                except Exception:
                    pass
                db.x("DELETE FROM reminders WHERE id=?", (r["id"],))
                await asyncio.sleep(0.05)

            n = datetime.now(TEHRAN)
            t = today()
            if n.hour == 8 and db.kv("last_daily") != t:
                db.setkv("last_daily", t)
                ids = [r["id"] for r in db.rows("SELECT id FROM users WHERE blocked=0 AND banned=0")]
                for uid in ids:
                    if db.pref(uid, "daily", 0):
                        try:
                            await app.bot.send_message(uid, f"🌅 بسته صبحگاهی\n🔮 {random.choice(HAFEZ)[0]}\n"
                                                            f"💡 {random.choice(FACTS)}\n✨ {random.choice(QUOTES)}")
                        except Forbidden:
                            db.x("UPDATE users SET blocked=1 WHERE id=?", (uid,))
                        except Exception:
                            pass
                        await asyncio.sleep(0.12)

            used = ram_mb()
            if used and used > MAX_RAM_MB:
                logging.warning("RAM %.1fMB > %sMB — پاک‌سازی کش", used, MAX_RAM_MB)
                with MEDIA.lock:
                    while MEDIA.used > MEDIA.budget // 2 and MEDIA.d:
                        _, v = MEDIA.d.popitem(last=False)
                        MEDIA.used -= len(v)
                GADMIN_CACHE.clear()
                db.log(0, "warn", f"ram {used:.0f}MB")

            if db.kv("last_vac") != t:
                db.setkv("last_vac", t)
                db.x("DELETE FROM events WHERE id NOT IN (SELECT id FROM events ORDER BY id DESC LIMIT 5000)")
                db.x("DELETE FROM tmsgs WHERE id NOT IN (SELECT id FROM tmsgs ORDER BY id DESC LIMIT 8000)")
        except Exception as e:
            logging.warning("checker: %s", e)
        await asyncio.sleep(30)# ============================================================
# PART 4 — GROUP & CHANNEL MANAGEMENT  (قسمت ۴/۵)
# ============================================================
from telegram import ChatPermissions

# ---------------- تنظیمات تکمیلی گروه ----------------
GROUP_EXTRA = {
    "ai": 0,              # پاسخ هوشمند در گروه (فقط ریپلای به ربات یا منشن)
    "antifwd": 0,         # حذف پیام فورواردی
    "anti_at": 0,         # حذف @منشن
    "mute_new": 0,        # سکوت عضو تازه‌وارد
    "mute_new_min": 5,
    "badwords": [],       # واژه‌های ممنوع (لیست)
    "bad_action": "warn", # warn | del
    "night": 0,           # قفل شبانه ۰۰:۳۰ تا ۰۶:۰۰ به وقت ایران
    "report": 1,          # دستور /report فعال باشد
    "sig": 0,             # امضای زیر پست کانال
    "sig_text": "",
    "channel": "",        # کانال پیوندشده (@username یا -100...)
    "link_group": 0,      # ارسال خودکار پست کانال به این گروه
    "welcome_kb": 1,      # دکمهٔ قوانین زیر خوش‌آمد
}

def gcfg(gid):
    s = db.gsettings(gid)
    for k, v in GROUP_EXTRA.items():
        s.setdefault(k, v)
    return s

def gset(gid, key, val):
    db.gset(gid, key, val)

def gtoggle(gid, key):
    cur = int(gcfg(gid).get(key, 0) or 0)
    gset(gid, key, 0 if cur else 1)
    return not cur

# ---------------- کش‌های سبک (با سقف) ----------------
FLOOD = {}            # (gid,uid) -> [ts,...]
BOT_MEM = {}          # gid -> (ts, ChatMember)
GADMINS = {}          # gid -> (ts, [ids])
GSEEN = {}            # gid -> ts  (ثبت گروه حداکثر هر ۱ ساعت)
WSEEN = {}            # (gid,uid) -> ts (ضد خوش‌آمد تکراری)
GAI_T = {}            # gid -> ts (ضد اسپم هوش گروه)

def _cap_cache(d, limit, cut):
    if len(d) > limit:
        for k in list(d)[:cut]:
            d.pop(k, None)

# ---------------- دسترسی‌ها ----------------
async def bot_member(context, gid):
    hit = BOT_MEM.get(gid)
    now = time.time()
    if hit and now - hit[0] < 300:
        return hit[1]
    try:
        me = await context.bot.get_chat_member(gid, context.bot.id)
    except Exception:
        me = None
    _cap_cache(BOT_MEM, 3000, 1500)
    BOT_MEM[gid] = (now, me)
    return me

async def bot_has(context, gid, right):
    m = await bot_member(context, gid)
    if m is None:
        return False
    if getattr(m, "status", "") == "creator":
        return True
    return bool(getattr(m, right, False))

async def group_admin_ids(context, gid):
    hit = GADMINS.get(gid)
    now = time.time()
    if hit and now - hit[0] < 600:
        return hit[1]
    ids = []
    try:
        for a in await context.bot.get_chat_administrators(gid):
            ids.append(a.user.id)
    except Exception:
        ids = []
    _cap_cache(GADMINS, 2000, 1000)
    GADMINS[gid] = (now, ids)
    return ids

async def target_is_admin(context, gid, uid):
    if uid == ROOT_ADMIN:
        return True
    try:
        m = await context.bot.get_chat_member(gid, uid)
        return m.status in ("administrator", "creator")
    except Exception:
        return False

async def is_gadmin(context, gid, uid):
    return await is_group_admin(context, gid, uid)

# ---------------- سکوت / اخراج / بن ----------------
PERM_NONE = ChatPermissions(
    can_send_messages=False, can_send_audios=False, can_send_documents=False,
    can_send_photos=False, can_send_videos=False, can_send_video_notes=False,
    can_send_voice_notes=False, can_send_polls=False, can_send_other_messages=False,
    can_add_web_page_previews=False, can_change_info=False, can_invite_users=False,
    can_pin_messages=False, can_manage_topics=False,
)
PERM_OK = ChatPermissions(
    can_send_messages=True, can_send_audios=True, can_send_documents=True,
    can_send_photos=True, can_send_videos=True, can_send_video_notes=True,
    can_send_voice_notes=True, can_send_polls=True, can_send_other_messages=True,
    can_add_web_page_previews=True, can_change_info=False, can_invite_users=True,
    can_pin_messages=False, can_manage_topics=False,
)

def _parse_minutes(t, default=60):
    s = norm(t or "").strip().lower()
    m = re.fullmatch(r"(\d+)\s*([mhd]?)", s)
    if not m:
        return default
    n = int(m[1])
    mult = {"": 1, "m": 1, "h": 60, "d": 1440}[m[2]]
    return max(1, min(525600, n * mult))

async def mute_user(context, gid, uid, minutes=60):
    if not await bot_has(context, gid, "can_restrict_members"):
        return False, "ربات دسترسی «محدودکردن اعضا» ندارد."
    if await target_is_admin(context, gid, uid):
        return False, "نمی‌توان مدیر را محدود کرد."
    try:
        until = datetime.now(timezone.utc) + timedelta(minutes=minutes)
        await context.bot.restrict_chat_member(gid, uid, PERM_NONE, until_date=until)
        return True, f"🔇 {minutes} دقیقه سکوت."
    except Exception as e:
        return False, str(e)[:120]

async def unmute_user(context, gid, uid):
    if not await bot_has(context, gid, "can_restrict_members"):
        return False, "ربات دسترسی «محدودکردن اعضا» ندارد."
    try:
        await context.bot.restrict_chat_member(gid, uid, PERM_OK)
        return True, "🔊 آزاد شد."
    except Exception as e:
        return False, str(e)[:120]

async def ban_user(context, gid, uid, forever=True):
    if not await bot_has(context, gid, "can_restrict_members"):
        return False, "ربات دسترسی «مسدودکردن اعضا» ندارد."
    if await target_is_admin(context, gid, uid):
        return False, "نمی‌توان مدیر را مسدود کرد."
    try:
        await context.bot.ban_chat_member(gid, uid)
        return True, "⛔ مسدود شد."
    except Exception as e:
        return False, str(e)[:120]

async def unban_user(context, gid, uid):
    if not await bot_has(context, gid, "can_restrict_members"):
        return False, "ربات دسترسی «مسدودکردن اعضا» ندارد."
    try:
        await context.bot.unban_chat_member(gid, uid, only_if_banned=True)
        return True, "✅ آزاد شد."
    except Exception as e:
        return False, str(e)[:120]

async def kick_user(context, gid, uid):
    ok, msg = await ban_user(context, gid, uid)
    if not ok:
        return ok, msg
    await asyncio.sleep(0.4)
    try:
        await context.bot.unban_chat_member(gid, uid, only_if_banned=True)
    except Exception:
        pass
    return True, "👢 اخراج شد (می‌تواند برگردد)."

# ---------------- تشخیص تخلف ----------------
_LINK_RE = re.compile(
    r"(https?://|www\.|t\.me/|telegram\.me/|tg://|joinchat/|\+[a-z0-9]{12,}|"
    r"[a-z0-9][a-z0-9\-]{2,}\.(ir|com|net|org|info|xyz|top|site|online|shop|app|dev|me|co|io|link|club|fun|space|website|store|tech|blog|news|tv|gg|ly|to|cc|ws|biz|pro|live|media|world|today|life)\b)",
    re.I)
_AT_RE = re.compile(r"(?<!\w)@[A-Za-z0-9_]{4,}")

def has_link(t):
    return bool(_LINK_RE.search(t or ""))

def has_at(t):
    return bool(_AT_RE.search(t or ""))

def has_badword(t, words):
    s = norm(t or "").lower()
    for w in words or []:
        w = norm(str(w)).lower().strip()
        if w and w in s:
            return w
    return None

def is_forwarded(m):
    return bool(getattr(m, "forward_origin", None) or getattr(m, "forward_date", None))

def night_locked():
    n = datetime.now(TEHRAN)
    mins = n.hour * 60 + n.minute
    return mins >= 30 or mins < 360      # ۰۰:۳۰ تا ۰۶:۰۰

async def flood_hit(gid, uid, s):
    key = (gid, uid)
    now = time.time()
    arr = [t for t in FLOOD.get(key, []) if now - t < s["flood_s"]]
    arr.append(now)
    FLOOD[key] = arr[-20:]
    _cap_cache(FLOOD, 8000, 4000)
    return len(arr) >= max(3, int(s["flood_n"]))

async def del_msg(context, gid, mid):
    try:
        await context.bot.delete_message(gid, mid)
        return True
    except Exception:
        return False

# ---------------- موتور اخطار ----------------
async def warn_user(update, context, gid, uid, reason=""):
    s = gcfg(gid)
    if await target_is_admin(context, gid, uid):
        return None
    n = db.warn_add(gid, uid, reason)
    limit = max(1, int(s["warn_limit"]))
    m = update.effective_message
    if n >= limit:
        act = s["warn_action"]
        if act == "kick":
            ok, msg = await kick_user(context, gid, uid)
        elif act == "ban":
            ok, msg = await ban_user(context, gid, uid)
        else:
            ok, msg = await mute_user(context, gid, uid, 60)
        db.warn_reset(gid, uid)
        try:
            await m.reply_text(f"⚠️ اخطارها کامل شد ({n}/{limit}) → {msg}")
        except Exception:
            pass
        return n
    try:
        await m.reply_text(f"⚠️ اخطار {n}/{limit}" + (f"\nعلت: {reason}" if reason else ""))
    except Exception:
        pass
    return n

# ---------------- پنل تنظیمات گروه ----------------
def _onoff(v):
    return "✅" if int(v or 0) else "❌"

def group_panel_text(gid):
    s = gcfg(gid)
    ch = s["force_channel"] or "—"
    linked = s["channel"] or "—"
    return (
        f"⚙️ تنظیمات گروه\n"
        f"🆔 {gid}\n"
        f"👋 خوش‌آمد: {_onoff(s['welcome'])} | 🧹 حذف پیام ورود/خروج: {_onoff(s['del_service'])}\n"
        f"🔗 ضدلینک: {_onoff(s['antilink'])} | 🐢 ضداسپم: {_onoff(s['antispam'])} "
        f"({s['flood_n']} پیام / {s['flood_s']} ثانیه)\n"
        f"📤 ضدفوروارد: {_onoff(s['antifwd'])} | 🏷 ضدمَنشن: {_onoff(s['anti_at'])}\n"
        f"🚫 واژه‌های ممنوع: {len(s['badwords'])} مورد ({s['bad_action']})\n"
        f"🔒 قفل کامل: {_onoff(s['lock_all'])} | 🌙 قفل شبانه: {_onoff(s['night'])}\n"
        f"🤐 سکوت عضو جدید: {_onoff(s['mute_new'])} ({s['mute_new_min']} دقیقه)\n"
        f"⚠️ سقف اخطار: {s['warn_limit']} | اقدام: {s['warn_action']}\n"
        f"📢 عضویت اجباری: {ch}\n"
        f"📣 کانال پیوندی: {linked} | ارسال خودکار به گروه: {_onoff(s['link_group'])}\n"
        f"🤖 هوش در گروه: {_onoff(s['ai'])} | 🚩 /report: {_onoff(s['report'])}\n\n"
        f"برای تغییر، دکمه‌ها را بزن. دستورها: /ghelp"
    )

def group_kb(gid):
    s = gcfg(gid)
    g = str(gid)
    return kb([
        [("👋 خوش‌آمد " + _onoff(s["welcome"]), f"gp:{g}:welcome"),
         ("🧹 پیام سرویس " + _onoff(s["del_service"]), f"gp:{g}:del_service")],
        [("🔗 ضدلینک " + _onoff(s["antilink"]), f"gp:{g}:antilink"),
         ("🐢 ضداسپم " + _onoff(s["antispam"]), f"gp:{g}:antispam")],
        [("📤 ضدفوروارد " + _onoff(s["antifwd"]), f"gp:{g}:antifwd"),
         ("🏷 ضدمَنشن " + _onoff(s["anti_at"]), f"gp:{g}:anti_at")],
        [("🔒 قفل کامل " + _onoff(s["lock_all"]), f"gp:{g}:lock_all"),
         ("🌙 قفل شبانه " + _onoff(s["night"]), f"gp:{g}:night")],
        [("🤐 عضو جدید " + _onoff(s["mute_new"]), f"gp:{g}:mute_new"),
         ("⏱ مدت سکوت", f"gp:{g}:mute_new_min")],
        [("⚠️ سقف اخطار: " + str(s["warn_limit"]), f"gp:{g}:warn_limit"),
         ("اقدام: " + s["warn_action"], f"gp:{g}:warn_action")],
        [("🌊 حد فلود", f"gp:{g}:flood"),
         ("🚫 واژه‌ممنوع: " + s["bad_action"], f"gp:{g}:bad_action")],
        [("🤖 هوش " + _onoff(s["ai"]), f"gp:{g}:ai"),
         ("🚩 گزارش " + _onoff(s["report"]), f"gp:{g}:report")],
        [("📣 امضای کانال " + _onoff(s["sig"]), f"gp:{g}:sig"),
         ("🔁 پست→گروه " + _onoff(s["link_group"]), f"gp:{g}:link_group")],
        [("📜 قوانین", f"gp:{g}:rules"), ("✏️ متن خوش‌آمد", f"gp:{g}:wtext")],
        [("📊 آمار گروه", f"gp:{g}:stats"), ("❌ بستن", f"gp:{g}:close")],
    ])

async def cb_group_panel(update, context, gid, key):
    q = update.callback_query
    uid = update.effective_user.id
    if not await is_gadmin(context, gid, uid):
        await q.answer("⛔ فقط مدیران گروه", show_alert=True)
        return
    s = gcfg(gid)
    note = ""
    if key in ("welcome", "del_service", "antilink", "antispam", "antifwd", "anti_at",
               "lock_all", "night", "mute_new", "ai", "report", "sig", "link_group", "welcome_kb"):
        gtoggle(gid, key)
    elif key == "warn_limit":
        opts = [2, 3, 4, 5, 7, 10]
        cur = int(s["warn_limit"])
        gset(gid, "warn_limit", opts[(opts.index(cur) + 1) % len(opts)] if cur in opts else 3)
    elif key == "warn_action":
        opts = ["mute", "kick", "ban"]
        gset(gid, "warn_action", opts[(opts.index(s["warn_action"]) + 1) % len(opts)]
             if s["warn_action"] in opts else "mute")
    elif key == "bad_action":
        gset(gid, "bad_action", "del" if s["bad_action"] == "warn" else "warn")
    elif key == "mute_new_min":
        opts = [2, 5, 10, 30, 60]
        cur = int(s["mute_new_min"])
        gset(gid, "mute_new_min", opts[(opts.index(cur) + 1) % len(opts)] if cur in opts else 5)
    elif key == "flood":
        opts = [(6, 8), (8, 10), (10, 15), (4, 6)]
        cur = (int(s["flood_n"]), int(s["flood_s"]))
        nxt = opts[(opts.index(cur) + 1) % len(opts)] if cur in opts else opts[0]
        gset(gid, "flood_n", nxt[0]); gset(gid, "flood_s", nxt[1])
    elif key == "rules":
        await q.message.reply_text("📜 قوانین:\n" + (s["rules"] or "تنظیم نشده. /setrules متن"),
                                   reply_markup=back_kb())
        return
    elif key == "wtext":
        await q.message.reply_text(
            "✏️ متن خوش‌آمد را با /setwelcome بفرست.\n"
            "متغیرها: {name} {group} {count} {username}\n"
            "مثال: /setwelcome سلام {name} عزیز به {group} خوش آمدی 🌹")
        return
    elif key == "stats":
        await q.message.reply_text(group_stats_text(gid))
        return
    elif key == "close":
        await safe_delete(q.message)
        return
    try:
        await q.edit_message_text(group_panel_text(gid), reply_markup=group_kb(gid))
    except Exception:
        try:
            await q.message.reply_text(group_panel_text(gid), reply_markup=group_kb(gid))
        except Exception:
            pass
    if note:
        await q.answer(note)

def group_stats_text(gid):
    w = db.one("SELECT COUNT(*) FROM warns WHERE gid=?", (gid,)) or 0
    f = db.one("SELECT COUNT(*) FROM gfilt WHERE gid=?", (gid,)) or 0
    s = gcfg(gid)
    return (f"📊 آمار گروه {gid}\n"
            f"⚠️ کاربران دارای اخطار: {w}\n"
            f"💬 پاسخ آماده: {f}\n"
            f"🚫 واژه ممنوع: {len(s['badwords'])}\n"
            f"🕐 {now_fa()}")

def groups_list_text():
    rows = db.rows("SELECT gid,title,active FROM groups ORDER BY added DESC LIMIT 25")
    if not rows:
        return "گروهی ثبت نشده."
    return "👥 گروه‌ها:\n" + "\n".join(
        f"{'🟢' if r['active'] else '🔴'} {r['title'] or '—'} 🆔{r['gid']}" for r in rows)

# ---------------- خوش‌آمد / عضویت ----------------
def _fill_welcome(t, user, chat, count):
    return (t.replace("{name}", user.first_name or "کاربر")
             .replace("{username}", ("@" + user.username) if user.username else (user.first_name or ""))
             .replace("{group}", chat.title or "گروه")
             .replace("{count}", str(count)))

async def welcome_new(context, chat, user):
    gid = chat.id
    key = (gid, user.id)
    now = time.time()
    if now - WSEEN.get(key, 0) < 60:
        return
    WSEEN[key] = now
    _cap_cache(WSEEN, 6000, 3000)
    s = gcfg(gid)
    db.group_upsert(chat)
    if s["mute_new"] and await bot_has(context, gid, "can_restrict_members"):
        await mute_user(context, gid, user.id, int(s["mute_new_min"]))
    if not int(s["welcome"]):
        return
    try:
        count = await context.bot.get_chat_member_count(gid)
    except Exception:
        count = 0
    txt = s["welcome_text"] or "سلام {name} عزیز 🌹\nبه {group} خوش آمدی!\n👥 اعضا: {count}\n📜 قوانین را بخوان."
    rows = []
    if int(s["welcome_kb"]):
        rows.append([("📜 قوانین گروه", f"grules:{gid}")])
    if s["force_channel"]:
        ch = s["force_channel"]
        link = ch if str(ch).startswith("http") else "https://t.me/" + str(ch).lstrip("@")
        rows.append([("📢 کانال ما", link)])
    try:
        await context.bot.send_message(gid, _fill_welcome(txt, user, chat, count),
                                       reply_markup=kb(rows) if rows else None)
    except Exception:
        pass

async def on_group_member(update, context):
    """ChatMemberHandler برای عضویت/خروج در گروه."""
    cm = update.chat_member
    if not cm or cm.chat.type == "private":
        return
    old = cm.old_chat_member.status
    new = cm.new_chat_member.status
    gid = cm.chat.id
    db.group_upsert(cm.chat)
    if new in ("member",) and old in ("left", "kicked"):
        if cm.new_chat_member.user.is_bot:
            return
        await welcome_new(context, cm.chat, cm.new_chat_member.user)
    elif new in ("left", "kicked") and old in ("member", "administrator"):
        db.log(cm.new_chat_member.user.id, "leave", f"گروه {gid}")

async def on_my_member_group(update, context):
    """وقتی خود ربات به گروه اضافه/حذف می‌شود."""
    cm = update.my_chat_member
    if not cm or cm.chat.type == "private":
        return
    st = cm.new_chat_member.status
    if st in ("member", "administrator"):
        db.group_upsert(cm.chat)
        db.log(cm.from_user.id, "join", f"افزوده به {cm.chat.title}")
        try:
            await context.bot.send_message(
                cm.chat.id,
                f"👋 {BOT_NAME_FA} آمد!\n"
                "برای فعال‌سازی مدیریت، مرا ادمین کن با دسترسی حذف پیام و محدودکردن اعضا.\n"
                "سپس /panel را بزن.\n📖 راهنما: /ghelp")
        except Exception:
            pass
        await notify_admin(context, f"➕ گروه جدید: {cm.chat.title} 🆔{cm.chat.id}")
    elif st in ("left", "kicked"):
        db.group_left(cm.chat.id)
        await notify_admin(context, f"➖ خروج از گروه 🆔{cm.chat.id}")

# ---------------- عضویت اجباری گروه ----------------
async def force_join_group(update, context, gid, uid):
    s = gcfg(gid)
    ch = s["force_channel"]
    if not ch or await is_gadmin(context, gid, uid):
        return True
    try:
        m = await context.bot.get_chat_member(ch, uid)
        if m.status in ("member", "administrator", "creator"):
            return True
    except Exception:
        return True     # اگر ربات در کانال ادمین نیست، سخت‌گیری نکن
    link = str(ch) if str(ch).startswith("http") else "https://t.me/" + str(ch).lstrip("@")
    try:
        await update.effective_message.reply_text(
            "📢 برای فعالیت در گروه، اول عضو کانال شو:",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📢 عضویت", url=link)],
                [InlineKeyboardButton("✅ بررسی عضویت", callback_data=f"gchk:{gid}")],
            ]))
    except Exception:
        pass
    return False

async def cb_group_check_join(update, context, gid):
    q = update.callback_query
    uid = update.effective_user.id
    s = gcfg(gid)
    ch = s["force_channel"]
    ok = True
    if ch:
        try:
            m = await context.bot.get_chat_member(ch, uid)
            ok = m.status in ("member", "administrator", "creator")
        except Exception:
            ok = True
    if ok:
        await q.answer("✅ عضویت تأیید شد", show_alert=True)
        await safe_delete(q.message)
    else:
        await q.answer("هنوز عضو نشدی 🙂", show_alert=True)

# ---------------- پردازندهٔ اصلی پیام گروه ----------------
async def on_group_message(update, context):
    m = update.effective_message
    chat = update.effective_chat
    if not m or not chat or chat.type == "private":
        return
    gid = chat.id
    usr = update.effective_user
    if not usr or usr.is_bot:
        return

    now = time.time()
    if now - GSEEN.get(gid, 0) > 3600:
        GSEEN[gid] = now
        _cap_cache(GSEEN, 3000, 1500)
        db.group_upsert(chat)

    s = gcfg(gid)

    # پیام‌های سرویس (ورود/خروج/پین/...)
    if m.new_chat_members:
        if int(s["del_service"]) and await bot_has(context, gid, "can_delete_messages"):
            await del_msg(context, gid, m.message_id)
        for u in m.new_chat_members:
            if not u.is_bot:
                await welcome_new(context, chat, u)
        return
    if m.left_chat_member:
        if int(s["del_service"]) and await bot_has(context, gid, "can_delete_messages"):
            await del_msg(context, gid, m.message_id)
        return
    if (m.group_chat_created or m.supergroup_chat_created or m.pinned_message
            or m.channel_chat_created or getattr(m, "message_auto_delete_timer_changed", None)):
        if int(s["del_service"]) and await bot_has(context, gid, "can_delete_messages"):
            await del_msg(context, gid, m.message_id)
        return

    if await is_gadmin(context, gid, usr.id):
        return      # مدیران از فیلترها معاف‌اند

    text = m.text or m.caption or ""
    can_del = await bot_has(context, gid, "can_delete_messages")

    # قفل کامل / قفل شبانه
    if int(s["lock_all"]) or (int(s["night"]) and night_locked()):
        if can_del:
            await del_msg(context, gid, m.message_id)
        return

    # ضد فوروارد
    if int(s["antifwd"]) and is_forwarded(m):
        if can_del:
            await del_msg(context, gid, m.message_id)
        await warn_user(update, context, gid, usr.id, "پیام فورواردی")
        return

    # ضد لینک
    if int(s["antilink"]) and has_link(text):
        if can_del:
            await del_msg(context, gid, m.message_id)
        await warn_user(update, context, gid, usr.id, "ارسال لینک")
        return

    # ضد منشن
    if int(s["anti_at"]) and has_at(text):
        if can_del:
            await del_msg(context, gid, m.message_id)
        await warn_user(update, context, gid, usr.id, "منشن @")
        return

    # واژه‌های ممنوع
    bad = has_badword(text, s["badwords"])
    if bad:
        if can_del:
            await del_msg(context, gid, m.message_id)
        if s["bad_action"] == "warn":
            await warn_user(update, context, gid, usr.id, "واژهٔ ممنوع")
        return

    # ضد اسپم (فلود)
    if int(s["antispam"]) and await flood_hit(gid, usr.id, s):
        if can_del:
            await del_msg(context, gid, m.message_id)
        ok, msg = await mute_user(context, gid, usr.id, 5)
        if ok:
            try:
                await m.reply_text(f"🐢 اسپم شناسایی شد. {msg}")
            except Exception:
                pass
        return

    # عضویت اجباری
    if not await force_join_group(update, context, gid, usr.id):
        if can_del:
            await del_msg(context, gid, m.message_id)
        return

    # پاسخ‌های آمادهٔ گروه
    if text:
        rep = db.gfilt_get(gid, text)
        if rep:
            try:
                await m.reply_text(rep)
            except Exception:
                pass
            return

    # هوش مصنوعی در گروه (فقط ریپلای به ربات یا منشن)
    if int(s["ai"]) and text:
        botname = BOT_USERNAME_CACHE or ""
        replied_bot = bool(m.reply_to_message and m.reply_to_message.from_user
                           and m.reply_to_message.from_user.id == context.bot.id)
        mentioned = bool(botname and ("@" + botname.lower()) in text.lower())
        if (replied_bot or mentioned) and now - GAI_T.get(gid, 0) > 4:
            GAI_T[gid] = now
            _cap_cache(GAI_T, 3000, 1500)
            q = text.replace("@" + botname, "").strip() if botname else text
            if q:
                try:
                    out = await ai_chat(usr.id, q)
                    await send_long(m, out[:3000])
                except Exception:
                    try:
                        await m.reply_text("⚠️ الان پاسخ نداد؛ بعداً دوباره.")
                    except Exception:
                        pass
    return

# ---------------- کانال: امضا + ارسال خودکار ----------------
async def on_channel_post(update, context):
    p = update.channel_post or update.edited_channel_post
    if not p:
        return
    cid = p.chat.id
    uname = ("@" + p.chat.username) if p.chat.username else str(cid)
    row = db.one("SELECT gid FROM groups WHERE settings LIKE ?", ('%"channel": "' + str(cid) + '"%',))
    gid = row
    if not gid:
        for r in db.rows("SELECT gid,settings FROM groups WHERE active=1 LIMIT 300"):
            s = gcfg(r["gid"])
            if str(s["channel"]) in (uname, str(cid)):
                gid = r["gid"]
                break
    s = gcfg(gid) if gid else dict(GROUP_EXTRA)

    # امضای زیر پست
    if int(s.get("sig", 0)) and s.get("sig_text") and update.channel_post:
        sig = s["sig_text"].strip()
        try:
            if p.text and sig not in p.text:
                await context.bot.edit_message_text(
                    p.text + "\n\n" + sig, chat_id=cid, message_id=p.message_id,
                    disable_web_page_preview=True)
            elif p.caption and sig not in p.caption:
                await context.bot.edit_message_caption(
                    chat_id=cid, message_id=p.message_id, caption=(p.caption + "\n\n" + sig)[:1024])
        except Exception:
            pass

    # ارسال خودکار پست کانال به گروه پیوندی
    if gid and int(s.get("link_group", 0)) and update.channel_post:
        try:
            await context.bot.copy_message(gid, cid, p.message_id)
        except Exception:
            pass

# ---------------- دکوریتور دسترسی مدیر گروه ----------------
def _gadmin_only(f):
    async def w(update, context):
        m = update.effective_message
        chat = update.effective_chat
        if not chat or chat.type == "private":
            await m.reply_text("ℹ️ این دستور مخصوص گروه است.")
            return
        if not await is_gadmin(context, chat.id, update.effective_user.id):
            await m.reply_text("⛔ فقط مدیران گروه.")
            return
        await f(update, context)
    return w

def _args(context):
    return " ".join(context.args) if context.args else ""

async def _resolve_target(update, context, arg=None):
    m = update.effective_message
    if m.reply_to_message and m.reply_to_message.from_user:
        return m.reply_to_message.from_user.id, m.reply_to_message.from_user.first_name
    a = norm(arg or "").strip()
    if not a:
        return None, None
    if a.lstrip("-").isdigit():
        return int(a), str(a)
    if a.startswith("@"):
        try:
            c = await context.bot.get_chat(a)
            return c.id, (c.first_name or a)
        except Exception:
            return None, None
    return None, None

# ---------------- دستورهای گروه ----------------
GHELP = (
    "👥 راهنمای مدیریت گروه\n"
    "/panel — پنل تنظیمات (مدیران)\n"
    "/rules — قوانین | /setrules متن\n"
    "/setwelcome متن — خوش‌آمد ({name} {group} {count})\n"
    "/warn [ریپلای یا آیدی] علت — اخطار\n"
    "/unwarn — پاک‌کردن اخطارها | /warns — تعداد\n"
    "/mute 30 — سکوت (m/h/d) | /unmute\n"
    "/kick | /ban | /unban\n"
    "/lock | /unlock — قفل کامل گروه\n"
    "/antilink on|off | /antispam on|off\n"
    "/filter کلید | پاسخ — پاسخ آماده | /filters | /delfilter\n"
    "/badword add واژه | del واژه | list\n"
    "/forcejoin @کانال | /forcejoin off\n"
    "/channel @کانال — کانال پیوندی | /sig on|off | /sigtext متن\n"
    "/post متن — ارسال به کانال | /postphoto (ریپلای عکس)\n"
    "/del (ریپلای) | /purge (ریپلای، تا ۱۰۰ پیام) | /pin (ریپلای) | /unpin\n"
    "/report (ریپلای) — گزارش به مدیران\n"
    "/gid — شناسه گروه\n"
)

async def gcmd_help(update, context):
    await update.effective_message.reply_text(GHELP)

async def gcmd_gid(update, context):
    c = update.effective_chat
    await update.effective_message.reply_text(
        f"🆔 چت: {c.id}\n👤 تو: {update.effective_user.id}\nنوع: {c.type}")

async def cmd_rules(update, context):
    """در گروه قوانین گروه، در خصوصی قوانین ربات. (در قسمت ۵ دوباره تعریف نشود)"""
    c = update.effective_chat
    if c and c.type != "private":
        s = gcfg(c.id)
        txt = s["rules"] or "قوانینی ثبت نشده. مدیران: /setrules متن"
    else:
        txt = db.kv("rules", "احترام متقابل، بدون اسپم، بدون محتوای غیرقانونی.")
    await update.effective_message.reply_text("📜 قوانین:\n" + txt)

@_gadmin_only
async def gcmd_panel(update, context):
    gid = update.effective_chat.id
    db.group_upsert(update.effective_chat)
    await update.effective_message.reply_text(group_panel_text(gid), reply_markup=group_kb(gid))

@_gadmin_only
async def gcmd_setrules(update, context):
    t = _args(context)
    if not t:
        await update.effective_message.reply_text("📜 /setrules متن قوانین")
        return
    gset(update.effective_chat.id, "rules", t[:2000])
    await update.effective_message.reply_text("✅ قوانین ذخیره شد.")

@_gadmin_only
async def gcmd_setwelcome(update, context):
    t = _args(context)
    gid = update.effective_chat.id
    if not t or t == "-":
        gset(gid, "welcome_text", "")
        await update.effective_message.reply_text("✅ متن خوش‌آمد پیش‌فرض شد.")
        return
    gset(gid, "welcome_text", t[:1000])
    gset(gid, "welcome", 1)
    await update.effective_message.reply_text("✅ خوش‌آمد ذخیره شد:\n" + t[:400])

@_gadmin_only
async def gcmd_toggle(update, context, key):
    a = _args(context).lower()
    gid = update.effective_chat.id
    if a in ("on", "1", "روشن"):
        gset(gid, key, 1); v = 1
    elif a in ("off", "0", "خاموش"):
        gset(gid, key, 0); v = 0
    else:
        v = 1 if gtoggle(gid, key) else 0
    await update.effective_message.reply_text(f"{'✅ روشن' if v else '❌ خاموش'} شد: {key}")

async def gcmd_antilink(update, context):
    if not await is_gadmin(context, update.effective_chat.id, update.effective_user.id):
        return
    await gcmd_toggle(update, context, "antilink")

async def gcmd_antispam(update, context):
    if not await is_gadmin(context, update.effective_chat.id, update.effective_user.id):
        return
    await gcmd_toggle(update, context, "antispam")

@_gadmin_only
async def gcmd_lock(update, context):
    gset(update.effective_chat.id, "lock_all", 1)
    await update.effective_message.reply_text("🔒 گروه قفل شد. /unlock برای بازکردن.")

@_gadmin_only
async def gcmd_unlock(update, context):
    gset(update.effective_chat.id, "lock_all", 0)
    await update.effective_message.reply_text("🔓 گروه باز شد.")

@_gadmin_only
async def gcmd_warn(update, context):
    a = context.args or []
    gid = update.effective_chat.id
    uid, name = await _resolve_target(update, context, a[0] if a else None)
    if not uid:
        await update.effective_message.reply_text("⚠️ روی پیام کاربر ریپلای کن یا آیدی بده.")
        return
    reason = " ".join(a[1:]) if (a and str(a[0]).lstrip("-").isdigit()) else " ".join(a)
    n = await warn_user(update, context, gid, uid, reason[:120])
    if n is None:
        await update.effective_message.reply_text("ℹ️ مدیران اخطار نمی‌گیرند.")

@_gadmin_only
async def gcmd_unwarn(update, context):
    a = context.args or []
    gid = update.effective_chat.id
    uid, _ = await _resolve_target(update, context, a[0] if a else None)
    if not uid:
        await update.effective_message.reply_text("⚠️ ریپلای یا آیدی لازم است.")
        return
    db.warn_reset(gid, uid)
    await update.effective_message.reply_text("✅ اخطارها پاک شد.")

async def gcmd_warns(update, context):
    gid = update.effective_chat.id
    m = update.effective_message
    uid, _ = await _resolve_target(update, context, _args(context) or None)
    uid = uid or update.effective_user.id
    n = db.warn_count(gid, uid)
    lim = gcfg(gid)["warn_limit"]
    await m.reply_text(f"⚠️ اخطارها: {n}/{lim}")

@_gadmin_only
async def gcmd_mute(update, context):
    a = context.args or []
    gid = update.effective_chat.id
    m = update.effective_message
    if m.reply_to_message:
        uid, name = await _resolve_target(update, context)
        dur = a[0] if a else "60"
    else:
        uid, name = await _resolve_target(update, context, a[0] if a else None)
        dur = a[1] if len(a) > 1 else "60"
    if not uid:
        await m.reply_text("⚠️ /mute 30 (روی پیام ریپلای) یا /mute آیدی 30")
        return
    ok, msg = await mute_user(context, gid, uid, _parse_minutes(dur))
    await m.reply_text(("✅ " if ok else "⚠️ ") + msg)

@_gadmin_only
async def gcmd_unmute(update, context):
    uid, _ = await _resolve_target(update, context, _args(context) or None)
    if not uid:
        await update.effective_message.reply_text("⚠️ ریپلای یا آیدی لازم است.")
        return
    ok, msg = await unmute_user(context, update.effective_chat.id, uid)
    await update.effective_message.reply_text(("✅ " if ok else "⚠️ ") + msg)

@_gadmin_only
async def gcmd_kick(update, context):
    uid, _ = await _resolve_target(update, context, _args(context) or None)
    if not uid:
        await update.effective_message.reply_text("⚠️ ریپلای یا آیدی لازم است.")
        return
    ok, msg = await kick_user(context, update.effective_chat.id, uid)
    await update.effective_message.reply_text(("✅ " if ok else "⚠️ ") + msg)

@_gadmin_only
async def gcmd_ban(update, context):
    uid, _ = await _resolve_target(update, context, _args(context) or None)
    if not uid:
        await update.effective_message.reply_text("⚠️ ریپلای یا آیدی لازم است.")
        return
    ok, msg = await ban_user(context, update.effective_chat.id, uid)
    await update.effective_message.reply_text(("✅ " if ok else "⚠️ ") + msg)

@_gadmin_only
async def gcmd_unban(update, context):
    uid, _ = await _resolve_target(update, context, _args(context) or None)
    if not uid:
        await update.effective_message.reply_text("⚠️ ریپلای یا آیدی لازم است.")
        return
    ok, msg = await unban_user(context, update.effective_chat.id, uid)
    await update.effective_message.reply_text(("✅ " if ok else "⚠️ ") + msg)

@_gadmin_only
async def gcmd_filter(update, context):
    t = _args(context)
    if "|" not in t:
        await update.effective_message.reply_text("💬 فرمت: /filter کلید | پاسخ")
        return
    k, v = t.split("|", 1)
    if not k.strip() or not v.strip():
        await update.effective_message.reply_text("⚠️ کلید و پاسخ لازم است.")
        return
    db.gfilt_set(update.effective_chat.id, k.strip(), v.strip())
    await update.effective_message.reply_text("✅ پاسخ آماده ثبت شد: " + k.strip()[:40])

@_gadmin_only
async def gcmd_filters(update, context):
    gid = update.effective_chat.id
    rows = db.rows("SELECT id,keyword FROM gfilt WHERE gid=? ORDER BY id DESC LIMIT 25", (gid,))
    if not rows:
        await update.effective_message.reply_text("💬 پاسخ آماده‌ای نیست. /filter کلید | پاسخ")
        return
    await update.effective_message.reply_text(
        "💬 پاسخ‌های آماده (برای حذف بزن):",
        kb([[(f"🗑 {r['keyword'][:28]}", f"gfd:{r['id']}")] for r in rows]))

async def cb_group_filter_del(update, context, fid):
    gid = db.one("SELECT gid FROM gfilt WHERE id=?", (fid,))
    if not gid:
        await update.callback_query.answer("یافت نشد", show_alert=True)
        return
    if not await is_gadmin(context, gid, update.effective_user.id):
        await update.callback_query.answer("⛔ فقط مدیران", show_alert=True)
        return
    db.x("DELETE FROM gfilt WHERE id=?", (fid,))
    await update.callback_query.answer("🗑 حذف شد")
    await gcmd_filters(update, context)

@_gadmin_only
async def gcmd_badword(update, context):
    a = context.args or []
    gid = update.effective_chat.id
    s = gcfg(gid)
    words = list(s["badwords"])
    if not a:
        await update.effective_message.reply_text("🚫 /badword add واژه | del واژه | list")
        return
    op = a[0].lower()
    if op == "list":
        await update.effective_message.reply_text("🚫 " + (", ".join(words) if words else "خالی"))
        return
    if len(a) < 2:
        await update.effective_message.reply_text("⚠️ واژه را بنویس.")
        return
    w = norm(" ".join(a[1:])).lower().strip()[:40]
    if op == "add":
        if w not in words:
            words.append(w)
        gset(gid, "badwords", words[:100])
        await update.effective_message.reply_text("✅ اضافه شد: " + w)
    elif op in ("del", "rm", "remove"):
        words = [x for x in words if x != w]
        gset(gid, "badwords", words)
        await update.effective_message.reply_text("🗑 حذف شد: " + w)

@_gadmin_only
async def gcmd_forcejoin(update, context):
    a = _args(context).strip()
    gid = update.effective_chat.id
    if not a or a.lower() in ("off", "-", "خاموش"):
        gset(gid, "force_channel", "")
        await update.effective_message.reply_text("❌ عضویت اجباری خاموش شد.")
        return
    gset(gid, "force_channel", a)
    await update.effective_message.reply_text(
        "📢 عضویت اجباری: " + a + "\n⚠️ ربات باید در آن کانال ادمین باشد.")

@_gadmin_only
async def gcmd_channel(update, context):
    a = _args(context).strip()
    gid = update.effective_chat.id
    if not a or a in ("-", "off"):
        gset(gid, "channel", "")
        await update.effective_message.reply_text("❌ کانال پیوندی حذف شد.")
        return
    gset(gid, "channel", a)
    await update.effective_message.reply_text("📣 کانال پیوندی: " + a + "\nاکنون /sig on و /post متن")

@_gadmin_only
async def gcmd_sig(update, context):
    await gcmd_toggle(update, context, "sig")

@_gadmin_only
async def gcmd_sigtext(update, context):
    t = _args(context)
    if not t:
        await update.effective_message.reply_text("✍️ /sigtext متن امضا")
        return
    gset(update.effective_chat.id, "sig_text", t[:200])
    gset(update.effective_chat.id, "sig", 1)
    await update.effective_message.reply_text("✅ امضا ثبت شد.")

def _linked_channel(update):
    s = gcfg(update.effective_chat.id)
    return s["channel"] or s["force_channel"]

@_gadmin_only
async def gcmd_post(update, context):
    ch = _linked_channel(update)
    t = _args(context)
    if not ch or not t:
        await update.effective_message.reply_text("📣 /channel @کانال سپس /post متن")
        return
    s = gcfg(update.effective_chat.id)
    body = t + ("\n\n" + s["sig_text"] if int(s["sig"]) and s["sig_text"] else "")
    try:
        await context.bot.send_message(ch, body, disable_web_page_preview=True)
        await update.effective_message.reply_text("✅ در کانال منتشر شد.")
    except Exception as e:
        await update.effective_message.reply_text("⚠️ ارسال ناموفق: " + str(e)[:120] +
                                                  "\nربات باید ادمین کانال با حق ارسال باشد.")

@_gadmin_only
async def gcmd_postphoto(update, context):
    ch = _linked_channel(update)
    m = update.effective_message
    if not ch or not m.reply_to_message or not m.reply_to_message.photo:
        await update.effective_message.reply_text("📣 روی یک عکس ریپلای کن و /postphoto بزن.")
        return
    s = gcfg(update.effective_chat.id)
    cap = (m.reply_to_message.caption or "")
    if int(s["sig"]) and s["sig_text"]:
        cap = (cap + "\n\n" + s["sig_text"])[:1024]
    try:
        await context.bot.send_photo(ch, m.reply_to_message.photo[-1].file_id, caption=cap)
        await m.reply_text("✅ عکس در کانال منتشر شد.")
    except Exception as e:
        await m.reply_text("⚠️ " + str(e)[:120])

@_gadmin_only
async def gcmd_del(update, context):
    m = update.effective_message
    if not m.reply_to_message:
        await m.reply_text("🗑 روی پیام موردنظر ریپلای کن.")
        return
    if not await bot_has(context, m.chat.id, "can_delete_messages"):
        await m.reply_text("⚠️ ربات حق حذف پیام ندارد.")
        return
    ok = await del_msg(context, m.chat.id, m.reply_to_message.message_id)
    await del_msg(context, m.chat.id, m.message_id)
    if not ok:
        await m.reply_text("⚠️ حذف نشد (پیام خیلی قدیمی است؟)")

@_gadmin_only
async def gcmd_purge(update, context):
    m = update.effective_message
    if not m.reply_to_message:
        await m.reply_text("🧹 روی پیام شروع ریپلای کن و /purge بزن (تا ۱۰۰ پیام).")
        return
    if not await bot_has(context, m.chat.id, "can_delete_messages"):
        await m.reply_text("⚠️ ربات حق حذف پیام ندارد.")
        return
    start = m.reply_to_message.message_id
    end = m.message_id
    if end - start > 200:
        await m.reply_text("⚠️ بازه خیلی بزرگ است؛ حداکثر ۲۰۰ پیام.")
        return
    n = 0
    for mid in range(start, end + 1):
        if await del_msg(context, m.chat.id, mid):
            n += 1
        await asyncio.sleep(0.06)
    try:
        await context.bot.send_message(m.chat.id, f"🧹 {n} پیام پاک شد.")
    except Exception:
        pass

@_gadmin_only
async def gcmd_pin(update, context):
    m = update.effective_message
    if not m.reply_to_message:
        await m.reply_text("📌 روی پیام ریپلای کن.")
        return
    if not await bot_has(context, m.chat.id, "can_pin_messages"):
        await m.reply_text("⚠️ ربات حق سنجاق‌کردن ندارد.")
        return
    try:
        await context.bot.pin_chat_message(m.chat.id, m.reply_to_message.message_id,
                                           disable_notification=True)
        await m.reply_text("📌 سنجاق شد.")
    except Exception as e:
        await m.reply_text("⚠️ " + str(e)[:120])

@_gadmin_only
async def gcmd_unpin(update, context):
    try:
        await context.bot.unpin_chat_message(update.effective_chat.id)
        await update.effective_message.reply_text("📌 برداشته شد.")
    except Exception as e:
        await update.effective_message.reply_text("⚠️ " + str(e)[:120])

async def gcmd_report(update, context):
    m = update.effective_message
    chat = update.effective_chat
    if chat.type == "private":
        return
    if not int(gcfg(chat.id)["report"]):
        return
    if not m.reply_to_message:
        await m.reply_text("🚩 روی پیام متخلف ریپلای کن و /report بزن.")
        return
    ids = await group_admin_ids(context, chat.id)
    mentions = " ".join(f"[\u2063](tg://user?id={i})" for i in ids[:5] if i != context.bot.id)
    db.log(update.effective_user.id, "report", f"{chat.id}:{m.reply_to_message.message_id}")
    try:
        await m.reply_text(f"🚩 گزارش شد و به مدیران اطلاع داده شد. {mentions}",
                           parse_mode="Markdown")
    except Exception:
        await m.reply_text("🚩 گزارش ثبت شد.")

async def cb_group_rules(update, context, gid):
    s = gcfg(gid)
    await update.callback_query.answer()
    try:
        await update.callback_query.message.reply_text("📜 قوانین:\n" + (s["rules"] or "ثبت نشده."))
    except Exception:
        pass

# ---------------- راهنمای اتصال به قسمت ۵ ----------------
# در main() این‌ها را اضافه کن (بعد از CommandHandlerهای خصوصی):
#   CommandHandler("ghelp", gcmd_help), CommandHandler("gid", gcmd_gid),
#   CommandHandler("rules", cmd_rules), CommandHandler("panel", gcmd_panel),
#   CommandHandler("setrules", gcmd_setrules), CommandHandler("setwelcome", gcmd_setwelcome),
#   CommandHandler("warn", gcmd_warn), CommandHandler("unwarn", gcmd_unwarn), CommandHandler("warns", gcmd_warns),
#   CommandHandler("mute", gcmd_mute), CommandHandler("unmute", gcmd_unmute),
#   CommandHandler("kick", gcmd_kick), CommandHandler("ban", gcmd_ban), CommandHandler("unban", gcmd_unban),
#   CommandHandler("lock", gcmd_lock), CommandHandler("unlock", gcmd_unlock),
#   CommandHandler("antilink", gcmd_antilink), CommandHandler("antispam", gcmd_antispam),
#   CommandHandler("filter", gcmd_filter), CommandHandler("filters", gcmd_filters),
#   CommandHandler("badword", gcmd_badword), CommandHandler("forcejoin", gcmd_forcejoin),
#   CommandHandler("channel", gcmd_channel), CommandHandler("sig", gcmd_sig), CommandHandler("sigtext", gcmd_sigtext),
#   CommandHandler("post", gcmd_post), CommandHandler("postphoto", gcmd_postphoto),
#   CommandHandler("del", gcmd_del), CommandHandler("purge", gcmd_purge),
#   CommandHandler("pin", gcmd_pin), CommandHandler("unpin", gcmd_unpin), CommandHandler("report", gcmd_report),
#   ChatMemberHandler(on_group_member, ChatMemberHandler.CHAT_MEMBER),
#   MessageHandler(filters.StatusUpdate.ALL, on_group_message),
#   MessageHandler(filters.ChatType.GROUPS & ~filters.COMMAND, on_group_message),
#   MessageHandler(filters.ChatType.CHANNEL, on_channel_post),
# در on_callback:
#   gp:<gid>:<key> → cb_group_panel | gchk:<gid> → cb_group_check_join
#   grules:<gid> → cb_group_rules | gfd:<id> → cb_group_filter_del
# در on_my_member (قسمت ۵): اگر chat.type != private → on_my_member_group(update, context)
# allowed_updates باید شامل CHAT_MEMBER و CHANNEL_POST هم باشد.# ============================================================
# PART 4.5 — MAFA BRAIN v7  (مغز متفکر: فهم → فکر → پاسخ → بازبینی)
# جای این بلوک: دقیقاً بین قسمت ۴ و قسمت ۵
# ============================================================
import json as _bjson

BRAIN_VER = "BRAIN-7"
BRAIN_CFG = {
    "plan_tokens": 650,
    "answer_tokens": 2400,
    "repair_tokens": 2000,
    "hist": 10,
    "deadline": 165,      # بودجهٔ کل زمان یک پاسخ (ثانیه)
}
COOLDOWN_SECONDS = 0.3    # کاهش مکث آزاردهندهٔ روتر

# ---------------- ۱) فهم ورودی ----------------
_PINGLISH = {
    "salam": "سلام", "slm": "سلام", "hi": "سلام", "hello": "سلام",
    "chetori": "چطوری", "chetor": "چطور", "khoobi": "خوبی", "khubi": "خوبی",
    "merci": "ممنون", "mamnoon": "ممنون", "mamnun": "ممنون", "thanks": "ممنون",
    "bye": "خداحافظ", "khodafez": "خداحافظ", "esmet": "اسمت",
    "komak": "کمک", "help": "راهنما", "lotfan": "لطفا", "are": "آره", "na": "نه",
    "ok": "باشه", "chi": "چی", "chie": "چیه", "chikar": "چه کار",
}
_TYPO = {
    "صلام": "سلام", "سلم": "سلام", "سلاام": "سلام",
    "خدافظ": "خداحافظ", "خدافط": "خداحافظ",
    "ممنوم": "ممنون", "ممنونم": "ممنون", "مرصی": "مرسی",
    "چطوری؟": "چطوری", "خوبی؟": "خوبی",
    "نیخوام": "نمی‌خوام", "میخام": "می‌خوام", "نمیدونم": "نمی‌دونم",
    "علکی": "الکی", "سحبت": "صحبت", "کلمل": "کامل",
}
_STOP = {"این", "اون", "است", "هست", "که", "چی", "چیه", "چطور", "چگونه", "برای",
         "از", "به", "با", "را", "من", "تو", "ما", "شما", "یک", "یه", "در", "و",
         "هم", "تا", "اگر", "آیا", "لطفا", "لطفاً", "بگو", "بده", "کن", "می"}

def _brain_unstretch(t):
    def rep(m):
        c = m.group(1)
        return c * 2 if c.isalpha() else m.group(0)
    return re.sub(r"(.)\1{2,}", rep, t or "")

def brain_norm(t):
    """نرمال‌سازی برای فهم ماشین (متن اصلی کاربر دست‌نخورده به مدل می‌رود)."""
    s = norm(t or "")
    s = _brain_unstretch(s)
    s = s.replace("\u200c", " ")
    s = re.sub(r"[!！?؟.,،:;~\-_]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    low = s.lower()
    if re.fullmatch(r"[a-z\s]{2,40}", low):
        ws = [_PINGLISH.get(w, w) for w in low.split()]
        if any(w in _PINGLISH.values() for w in ws):
            s = " ".join(ws)
    for a, b in _TYPO.items():
        s = s.replace(a, b)
    return s.strip()

_QUESTIONY = re.compile(r"(چطور|چگونه|چرا|چیست|چیه|آیا|کدام|کدوم|چه فرقی|توضیح|آموزش|راهنمایی کن|یعنی)")

def _brain_action(s):
    """اکشن واقعی (نه سؤال دربارهٔ آن اکشن)."""
    if not s or len(s) > 70 or _QUESTIONY.search(s):
        return None
    if re.search(r"(عکس|تصویر|پوستر|والپیپر|لوگو)", s) and re.search(r"(بساز|بکش|طراحی|درست کن|میخوام|می خوام)", s):
        return "image"
    if re.fullmatch(r"(عکس|تصویر|عکس بساز|تصویر بساز)", s):
        return "image"
    if re.search(r"(گیف|gif|متحرک|انیمیشن)", s) and re.search(r"(بساز|درست کن|میخوام)", s):
        return "gif"
    if re.fullmatch(r"(گیف|گیف بساز|gif)", s):
        return "gif"
    if re.fullmatch(r"(منو|منوی اصلی|menu|برگرد|برگشت|شروع)", s):
        return "menu"
    if re.fullmatch(r"(راهنما|کمک|help)", s):
        return "help"
    if re.fullmatch(r"(پشتیبانی|support|اپراتور|ادمین)", s):
        return "support"
    if re.fullmatch(r"(بازی|بازی ها|بازیها|games|گیم)", s):
        return "games"
    if re.fullmatch(r"(ابزار|ابزارها|tools)", s):
        return "tools"
    if re.fullmatch(r"(حافظه پاک|پاک کن|فراموش کن|clear)", s):
        return "clear"
    return None

_TALK = {
    "greet": ["سلام", "درود", "سلام علیکم", "های", "هلو", "hi", "hello", "صبح بخیر", "شب بخیر"],
    "howru": ["چطوری", "خوبی", "چه خبر", "چطوری تو", "احوالت"],
    "thanks": ["ممنون", "مرسی", "سپاس", "دمت گرم", "تشکر", "thanks", "دستت درد نکنه"],
    "bye": ["خداحافظ", "بای", "فعلا", "bye", "یا علی", "میرم"],
    "who": ["اسمت چیه", "کی هستی", "تو کی ای", "خودتو معرفی کن", "اسمت"],
    "time": ["ساعت", "ساعت چنده", "الان ساعت چند", "ساعت چند"],
    "date": ["تاریخ", "امروز چندمه", "تاریخ امروز", "امروز چندم", "چه روزیه"],
}

def _brain_smalltalk(s):
    """فقط وقتی پیام واقعاً همان عبارت کوتاه است — نه وقتی سؤال واقعی دارد."""
    if not s or len(s) > 32 or len(s.split()) > 5:
        return None
    for k, arr in _TALK.items():
        if s in arr:
            return k
    m = difflib.get_close_matches(s, [x for a in _TALK.values() for x in a if len(x) >= 3],
                                  n=1, cutoff=0.86)
    if m:
        for k, arr in _TALK.items():
            if m[0] in arr:
                return k
    return None

def detect_intent(t):
    """جایگزین نسخهٔ قسمت ۱: دیگر سؤال واقعی را با جواب آماده نمی‌بلعد."""
    s = brain_norm(t)
    if not s:
        return None
    return _brain_action(s) or _brain_smalltalk(s)

def offline_answer(t):
    """فقط احوال‌پرسی خالص؛ بقیه می‌رود به مغز."""
    s = brain_norm(t)
    k = _brain_smalltalk(s)
    if not k:
        return None
    h = datetime.now(TEHRAN).hour
    if k == "greet":
        base = "صبح بخیر" if 5 <= h < 12 else "ظهر بخیر" if 12 <= h < 17 else "عصر بخیر" if 17 <= h < 21 else "سلام"
        return random.choice([f"{base}! 🌹 چه کاری برات انجام بدم؟",
                              f"{base} 🙂 بگو چه می‌خواهی.",
                              f"{base}! در خدمتم."])
    if k == "howru":
        return random.choice(["خوبم، ممنون 🙂 تو چطوری؟ چه کمکی بکنم؟",
                              "روبراهم! بگو چه کار داریم.",
                              "عالی 😄 چه کاری برات انجام بدم؟"])
    if k == "thanks":
        return random.choice(["خواهش می‌کنم 🙏", "قربانت 🙂 کاری داشتی بگو.", "خواهش! در خدمتم."])
    if k == "bye":
        return random.choice(["👋 به امید دیدار!", "مراقب خودت باش 👋", "فعلاً 🙂 هر وقت خواستی برگرد."])
    if k == "who":
        return (f"من {BOT_NAME_FA} ({BOT_NAME}) هستم 🤖\n"
                "می‌فهمم چه می‌خواهی، روش فکر می‌کنم، بعد جواب کامل می‌دهم.\n"
                "گفتگو، عکس، گیف، بازی، ابزار و مدیریت گروه.")
    if k == "time":
        return "🕐 الان: " + now_fa() + " (به وقت ایران)"
    if k == "date":
        n = datetime.now(TEHRAN)
        wd = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"][n.weekday()]
        return f"📅 امروز {wd} — {now_fa()} (به وقت ایران)"
    return None

# ---------------- ۲) تحلیل معنایی ----------------
_KIND_RX = [
    ("code", r"(کد|برنامه|اسکریپت|تابع|کلاس|باگ|ارور|خطا|پایتون|python|javascript|جاوا|sql|html|css|api|سرور|دیتابیس)"),
    ("emotional", r"(ناراحت|استرس|اضطراب|غمگین|افسرد|تنهام|خسته ام|خسته‌ام|ناامید|حال بد)"),
    ("health", r"(درد|بیماری|دارو|علائم|درمان|سلامت|پزشک|تب|سردرد)"),
    ("legal", r"(قرارداد|قانون|حقوقی|شکایت|دادگاه|وکیل|ارث)"),
    ("finance", r"(سرمایه|وام|بورس|ارز دیجیتال|سود|مالیات|قسط|تورم)"),
    ("creative", r"(داستان|شعر|کپشن|سناریو|ایده|نام برند|متن تبلیغ)"),
    ("opinion", r"(نظرت|فکر می کنی|فکر میکنی|کدوم بهتر|کدام بهتر|بهتره)"),
    ("task", r"(بنویس|بساز|طراحی کن|خلاصه کن|ترجمه کن|مرتب کن|بازنویسی|لیست کن|برنامه ریزی)"),
]

def brain_analyze(t, uid=0):
    s = brain_norm(t)
    words = s.split()
    fa = is_fa(t)
    kind = "question"
    for k, rx in _KIND_RX:
        if re.search(rx, s):
            kind = k
            break
    else:
        if len(words) <= 3 and "؟" not in t and "?" not in t:
            kind = "smalltalk"

    asks = []
    for part in re.split(r"[؟?\n]+| همچنین | و اینکه ", t):
        p = (part or "").strip(" .،,؛;:-")
        if len(p) >= 6:
            asks.append(p)
    nums = re.findall(r"(?:^|\n)\s*[0-9۰-۹]+[\).\-]\s*(.+)", t)
    if len(nums) > 1:
        asks = [x.strip() for x in nums]
    if not asks:
        asks = [t.strip()]
    asks = asks[:6]

    cx = 0
    if len(t) > 220: cx += 1
    if len(asks) > 1: cx += 1
    if kind in ("code", "health", "legal", "finance"): cx += 1
    if re.search(r"(چرا|تحلیل|مقایسه|اثبات|بهینه|معماری|استدلال|قدم به قدم)", s): cx += 1
    cx = min(3, cx)

    needs = []
    for rx, tag in [(r"(کوتاه|خلاصه|مختصر)", "کوتاه"), (r"(کامل|جامع|با جزئیات|دقیق)", "کامل"),
                    (r"(قدم به قدم|مرحله به مرحله|گام به گام)", "قدم‌به‌قدم"),
                    (r"(مثال|نمونه)", "با مثال"), (r"(جدول)", "جدول"),
                    (r"(فقط کد|بدون توضیح)", "فقط کد"), (r"(لیست|فهرست)", "لیست"),
                    (r"(به انگلیسی|english)", "خروجی انگلیسی"), (r"(ساده|مثل بچه)", "خیلی ساده")]:
        if re.search(rx, s):
            needs.append(tag)

    hist = db.history(uid, 2) if uid else []
    follow = bool(hist) and (len(words) <= 6 or bool(re.search(r"^(اون|همون|این|بیشتر|چرا|مثال|خب|پس|ادامه)", s)))

    return {"s": s, "fa": fa, "kind": kind, "asks": asks, "complexity": cx,
            "needs": needs, "follow": follow, "words": len(words)}

# ---------------- ۳) داده‌های قطعی (ضد توهم) ----------------
def brain_facts(t):
    s = brain_norm(t)
    facts = []
    if re.search(r"(ساعت|الان چند|time)", s):
        facts.append("زمان دقیق الان به وقت ایران: " + now_fa())
    if re.search(r"(تاریخ|امروز|چندمه|چندم|date)", s):
        n = datetime.now(TEHRAN)
        wd = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"][n.weekday()]
        facts.append(f"تاریخ امروز ایران: {now_fa()} — روز {wd}")
    for m in re.findall(r"[0-9۰-۹][0-9۰-۹\.\+\-\*/\^\(\)\s×÷%]{2,40}", t or ""):
        v = safe_calc(m)
        if v is not None:
            facts.append(f"محاسبهٔ دقیق: {m.strip()} = {v}")
        if len(facts) >= 7:
            break
    try:
        u = conv_unit(s)
        if u:
            facts.append("تبدیل واحد دقیق: " + u)
    except Exception:
        pass
    if "نوروز" in s:
        n = datetime.now(TEHRAN).date()
        jy, _, _ = to_jalali(n.year, n.month, n.day)
        ny = date(*j2g(jy + 1, 1, 1))
        if (ny - n).days <= 0:
            ny = date(*j2g(jy + 2, 1, 1))
        facts.append(f"روزهای باقی‌مانده تا نوروز: {(ny - n).days}")
    return facts[:8]

# ---------------- ۴) موتور مدل (قوی‌تر + ضد چینی) ----------------
async def ai_raw(msgs, max_tokens=1400, model=None, temperature=0.7, user_fa=None):
    h = _http()
    if user_fa is None:
        u = ""
        for m in reversed(msgs):
            if m.get("role") == "user":
                c = m.get("content")
                u = c if isinstance(c, str) else " ".join(
                    p.get("text", "") for p in c if isinstance(p, dict))
                break
        user_fa = is_fa(u)
    msgs = list(msgs)
    if user_fa:
        msgs = [{"role": "system", "content": LANG_RULE +
                 " اگر پاسخ فارسی نیست یا کاراکتر چینی دارد، آن را ننویس؛ فقط فارسی بنویس."}] + msgs
    last_err = None
    async with SEM:
        if AI_API_KEY:
            for attempt in range(2):
                try:
                    payload = {"model": model or AI_MODEL, "messages": msgs,
                               "max_tokens": max_tokens, "temperature": temperature}
                    r = await h.post(AI_BASE_URL + "/chat/completions",
                                     headers={"Authorization": "Bearer " + AI_API_KEY},
                                     json=payload, timeout=110)
                    if r.status_code == 400 and "max_tokens" in (r.text or ""):
                        payload["max_completion_tokens"] = payload.pop("max_tokens")
                        r = await h.post(AI_BASE_URL + "/chat/completions",
                                         headers={"Authorization": "Bearer " + AI_API_KEY},
                                         json=payload, timeout=110)
                    if r.status_code == 200:
                        txt = clean_model_output(r.json()["choices"][0]["message"].get("content") or "")
                        if txt and not needs_retry(txt, user_fa):
                            db.bump("ai_calls")
                            return txt
                        last_err = RuntimeError("خروجی نامعتبر")
                    else:
                        last_err = RuntimeError("api " + str(r.status_code))
                except Exception as e:
                    last_err = e
                await asyncio.sleep(0.6)
        for mdl in ("openai", "openai-fast", "mistral"):
            try:
                r = await h.post(POLL_TEXT, json={"messages": msgs, "model": mdl}, timeout=110)
                if r.status_code == 200:
                    txt = clean_model_output(_poll_text_extract(r))
                    if txt and not needs_retry(txt, user_fa):
                        db.bump("ai_calls")
                        return txt
                    last_err = RuntimeError("خروجی نامعتبر")
                else:
                    last_err = RuntimeError("text " + str(r.status_code))
            except Exception as e:
                last_err = e
            await asyncio.sleep(0.8)
        try:
            s_txt = "\n".join(m["content"] for m in msgs
                              if m.get("role") == "system" and isinstance(m.get("content"), str))
            u_txt = "\n".join(m["content"] for m in msgs
                              if m.get("role") == "user" and isinstance(m.get("content"), str))
            r = await h.get(POLL_TEXT + up.quote((s_txt + "\n" + u_txt)[:1500], safe=""),
                            params={"model": "openai"}, timeout=110)
            if r.status_code == 200:
                txt = clean_model_output(r.text)
                if txt:
                    db.bump("ai_calls")
                    return txt
        except Exception as e:
            last_err = e
    raise last_err or RuntimeError("موتور هوش پاسخ نداد")

# ---------------- ۵) فکر کردن (نقشهٔ پاسخ) ----------------
_PLAN_SYS = (
    "تو موتور تحلیل یک دستیار فارسی هستی. پیام کاربر را دقیق و کامل تحلیل کن. "
    "فقط یک JSON معتبر برگردان، بدون هیچ متن اضافه و بدون بلوک کد. "
    "ساختار دقیق:\n"
    '{"intent":"خلاصهٔ دقیق خواستهٔ کاربر",'
    '"asks":["هر چیزی که کاربر خواسته، جداگانه"],'
    '"approach":"بهترین روش پاسخ در ۲ جمله",'
    '"key_points":["نکته‌های ضروری که باید در پاسخ باشد"],'
    '"pitfalls":["اشتباه رایج یا جایی که نباید توهم زد"],'
    '"format":"قالب مناسب پاسخ",'
    '"need_clarify":false,"clarify":""}\n'
    "اگر پیام واقعاً مبهم است و بدون توضیح نمی‌شود جواب داد، need_clarify را true کن و در clarify یک سؤال کوتاه بنویس."
)

def _parse_json(raw):
    t = (raw or "").strip()
    t = re.sub(r"^```[a-zA-Z]*\s*", "", t)
    t = re.sub(r"```$", "", t).strip()
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j <= i:
        return None
    try:
        d = _bjson.loads(t[i:j + 1])
        return d if isinstance(d, dict) else None
    except Exception:
        return None

async def _brain_plan(text, an, uid):
    hist = db.history(uid, 4)
    ctx = "\n".join(("کاربر: " if h["role"] == "user" else "دستیار: ") + h["content"][:220]
                    for h in hist)
    hint = (f"تحلیل اولیه: نوع={an['kind']} پیچیدگی={an['complexity']} "
            f"خواسته‌ها={len(an['asks'])} قالب‌های خواسته‌شده={','.join(an['needs']) or '-'}")
    body = (("گفتگوی اخیر:\n" + ctx + "\n\n") if ctx else "") + hint + "\n\nپیام کاربر:\n" + text[:2500]
    try:
        raw = await ai_raw([{"role": "system", "content": _PLAN_SYS},
                            {"role": "user", "content": body}],
                           BRAIN_CFG["plan_tokens"], temperature=0.2, user_fa=False)
        d = _parse_json(raw)
        if d:
            if not isinstance(d.get("asks"), list) or not d["asks"]:
                d["asks"] = an["asks"]
            return d
    except Exception:
        pass
    return {"intent": text[:120], "asks": an["asks"], "approach": "",
            "key_points": [], "pitfalls": [], "format": "", "need_clarify": False, "clarify": ""}

# ---------------- ۶) پاسخ‌سازی ----------------
def _answer_system(persona, an, plan, facts, depth):
    p = [f"تو {BOT_NAME_FA} ({BOT_NAME}) هستی؛ دستیار فارسی دقیق و باهوش.",
         PERSONAS.get(persona, PERSONAS["default"])[1], LANG_RULE]
    p.append("سبک پاسخ: اول جواب اصلی را مستقیم بده، بعد جزئیات لازم. "
             "تعارف و مقدمه‌چینی نکن. جملهٔ کلیشه‌ای مثل «به عنوان یک هوش مصنوعی» ننویس. "
             "سؤال را دوباره تکرار نکن. حرف اضافه و تعریف از خودت نگو.")
    if an["kind"] == "emotional":
        p.append("کاربر حال روحی خوبی ندارد: اول همدلی کوتاه و واقعی، بعد یک راهکار عملی کوچک. نصیحت طولانی نکن.")
    if an["kind"] == "code":
        p.append("کد کامل و اجراپذیر بده، داخل بلوک ``` با نام زبان. بعدش توضیح کوتاه. اگر فرضی گرفتی بگو.")
    if an["kind"] in ("health", "legal", "finance"):
        p.append("اطلاعات عمومی و دقیق بده، ریسک‌ها را بگو، و یک‌بار کوتاه یادآوری کن جایگزین متخصص نیستی.")
    asks = (plan or {}).get("asks") or an["asks"]
    if len(asks) > 1:
        p.append("کاربر چند خواسته دارد؛ به همهٔ این‌ها جداگانه و کامل پاسخ بده:\n- " +
                 "\n- ".join(str(a)[:200] for a in asks[:6]))
    if (plan or {}).get("approach"):
        p.append("روش پیشنهادی پاسخ: " + str(plan["approach"])[:400])
    kp = (plan or {}).get("key_points") or []
    if kp:
        p.append("این نکته‌ها حتماً باید در پاسخ باشند:\n- " + "\n- ".join(str(x)[:180] for x in kp[:8]))
    pit = (plan or {}).get("pitfalls") or []
    if pit:
        p.append("از این اشتباه‌ها پرهیز کن: " + "؛ ".join(str(x)[:120] for x in pit[:5]))
    if facts:
        p.append("این داده‌ها همین الان محاسبه/بررسی شده‌اند و قطعی‌اند؛ دقیقاً از همین‌ها استفاده کن:\n- " +
                 "\n- ".join(facts))
    if an["needs"]:
        p.append("قالب‌های خواسته‌شده توسط کاربر را رعایت کن: " + "، ".join(an["needs"]))
    if an["follow"]:
        p.append("این پیام ادامهٔ گفتگوی قبلی است؛ از контекст قبلی استفاده کن و از صفر شروع نکن.".replace("контекст", "زمینه"))
    p.append("ضد توهم: عدد، لینک، منبع، تاریخ یا اسم جعلی نساز. اگر مطمئن نیستی صریح بگو "
             "«مطمئن نیستم» و بگو چطور می‌شود بررسی کرد. اگر چیزی را نمی‌دانی، صادقانه بگو.")
    if depth == "deep":
        p.append("عمیق و کامل جواب بده؛ مرحله‌به‌مرحله فکر کن ولی فقط نتیجهٔ نهایی مرتب را بنویس.")
    return "\n".join(p)

def _brain_polish(t):
    t = clean_model_output(t or "")
    t = re.sub(r"^(به عنوان|به‌عنوان) یک (هوش مصنوعی|مدل زبانی|ربات)[^\n]*\n+", "", t)
    t = re.sub(r"^\s*(سؤال شما|در پاسخ به سؤال شما)[^\n]*\n+", "", t)
    if t.count("```") % 2 == 1:
        t += "\n```"
    return re.sub(r"\n{3,}", "\n\n", t).strip()

def _covered(ask, ans):
    a = brain_norm(ans).lower()
    ws = [w for w in brain_norm(ask).lower().split() if len(w) >= 3 and w not in _STOP]
    if not ws:
        return True
    hit = sum(1 for w in ws[:8] if w in a)
    return hit >= max(1, min(3, len(ws[:8]) // 3))

def _needs_fix(ans, asks, user_fa):
    if not ans or len(ans.strip()) < 25:
        return "پاسخ خیلی کوتاه یا خالی است"
    if needs_retry(ans, user_fa):
        return "زبان پاسخ اشتباه است؛ باید فارسی روان باشد"
    if ans.count("```") % 2 == 1:
        return "بلوک کد ناقص است"
    miss = [a for a in asks[:6] if not _covered(a, ans)]
    if miss and len(asks) > 1:
        return "این بخش‌های سؤال بی‌جواب مانده: " + " | ".join(m[:90] for m in miss[:3])
    return None

async def _brain_repair(text, ans, problem, sys_p, an):
    try:
        out = await ai_raw([
            {"role": "system", "content": sys_p +
             "\n\nبازبینی: پاسخ قبلی این ایراد را دارد: " + problem +
             "\nپاسخ نهایی اصلاح‌شده و کامل را بنویس. فقط خودِ پاسخ، بدون توضیح دربارهٔ اصلاح."},
            {"role": "user", "content": "سؤال کاربر:\n" + text[:2000] +
             "\n\nپاسخ قبلی (ناقص):\n" + (ans or "")[:2500]},
        ], BRAIN_CFG["repair_tokens"], temperature=0.35, user_fa=an["fa"])
        return out or ans
    except Exception:
        return ans

def _brain_depth(uid, text, an):
    pref = db.pref(uid, "brain", "auto")
    if pref in ("fast", "normal", "deep"):
        return pref
    s = brain_norm(text)
    if s.startswith("عمیق") or "دقیق و کامل" in s:
        return "deep"
    if s.startswith("سریع") or "کوتاه جواب بده" in s:
        return "fast"
    if an["complexity"] >= 2 or len(an["asks"]) > 1 or an["kind"] in ("code", "health", "legal", "finance"):
        return "deep"
    if an["kind"] in ("question", "task", "opinion", "emotional", "creative"):
        return "normal"
    return "fast"

# ---------------- ۷) خط لولهٔ اصلی ----------------
async def ai_chat(uid, text, persona=None):
    t0 = time.time()
    text = (text or "").strip()
    if not text:
        return "پیامت خالی بود 🙂 بگو چه کاری برات انجام بدم."
    persona = persona or db.pref(uid, "persona", "default")
    an = brain_analyze(text, uid)
    facts = brain_facts(text)
    depth = _brain_depth(uid, text, an)

    plan = None
    if depth in ("normal", "deep"):
        plan = await _brain_plan(text, an, uid)
        if (plan or {}).get("need_clarify") and len(text) < 28 and not an["follow"]:
            q = str(plan.get("clarify") or "").strip()
            if q:
                db.add_msg(uid, "user", text)
                db.add_msg(uid, "assistant", q)
                return q

    sys_p = _answer_system(persona, an, plan, facts, depth)
    hist = db.history(uid, BRAIN_CFG["hist"])
    msgs = [{"role": "system", "content": sys_p}] + hist + [{"role": "user", "content": text}]
    temp = 0.8 if an["kind"] == "creative" else 0.35
    ans = await ai_raw(msgs, BRAIN_CFG["answer_tokens"], temperature=temp, user_fa=an["fa"])
    ans = _brain_polish(ans)

    problem = _needs_fix(ans, an["asks"], an["fa"])
    if depth == "deep" and not problem and len(ans) < 180 and an["complexity"] >= 2:
        problem = "پاسخ برای این سؤال پیچیده خیلی سطحی است؛ کامل‌تر و دقیق‌تر بنویس"
    if problem and time.time() - t0 < BRAIN_CFG["deadline"]:
        ans = _brain_polish(await _brain_repair(text, ans, problem, sys_p, an))

    if not ans:
        ans = ("متأسفانه الان جواب مطمئنی نتونستم بسازم. "
               "سؤالت رو کمی دقیق‌تر یا کوتاه‌تر بپرس تا درست جواب بدم.")
    db.add_msg(uid, "user", text)
    db.add_msg(uid, "assistant", ans)
    db.bump("brain_calls")
    db.log(uid, "brain", f"{depth}/{an['kind']}/{int(time.time()-t0)}s")
    return ans

# ---------------- ۸) تحلیل تصویر هم دقیق‌تر ----------------
async def ai_vision(uid, data, caption=""):
    if len(data) > MAX_FILE_MB * 1024 * 1024:
        raise RuntimeError(f"عکس بزرگ‌تر از {MAX_FILE_MB}MB است")
    b64 = base64.b64encode(data).decode()
    q = (caption or "").strip() or "این تصویر را دقیق و کامل به فارسی تحلیل کن: چه می‌بینی، جزئیات مهم، و اگر متنی هست آن را بخوان."
    msgs = [
        {"role": "system", "content": LANG_RULE +
         " دقیق نگاه کن. چیزی که در تصویر نیست را حدس نزن. اگر مطمئن نیستی بگو."},
        {"role": "user", "content": [
            {"type": "text", "text": q},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
        ]},
    ]
    h = _http()
    async with SEM:
        if AI_API_KEY:
            try:
                r = await h.post(AI_BASE_URL + "/chat/completions",
                                 headers={"Authorization": "Bearer " + AI_API_KEY},
                                 json={"model": VISION_MODEL, "messages": msgs, "max_tokens": 1300},
                                 timeout=120)
                if r.status_code == 200:
                    txt = clean_model_output(r.json()["choices"][0]["message"].get("content") or "")
                    if txt:
                        db.bump("vision_calls")
                        return txt
            except Exception:
                pass
        r = await h.post(POLL_TEXT, json={"messages": msgs, "model": "openai"}, timeout=150)
        r.raise_for_status()
        txt = clean_model_output(_poll_text_extract(r))
        if not txt:
            raise RuntimeError("تحلیل تصویر ناموفق")
        db.bump("vision_calls")
        return txt

# ---------------- ۹) دستورهای اختیاری مغز ----------------
async def cmd_think(update, context):
    uid = update.effective_user.id
    order = ["auto", "fast", "normal", "deep"]
    cur = db.pref(uid, "brain", "auto")
    nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "auto"
    db.setpref(uid, "brain", nxt)
    fa = {"auto": "خودکار", "fast": "سریع (۱ مرحله)", "normal": "معمولی (فهم+فکر+جواب)",
          "deep": "عمیق (فهم+فکر+جواب+بازبینی)"}
    await update.effective_message.reply_text("🧠 حالت فکر: " + fa[nxt], reply_markup=back_kb())

async def cmd_brain(update, context):
    uid = update.effective_user.id
    await update.effective_message.reply_text(
        f"🧠 {BRAIN_VER}\n"
        f"حالت: {db.pref(uid, 'brain', 'auto')}\n"
        f"موتور: {'کلید اختصاصی ✅' if AI_API_KEY else 'رایگان 🆓 (کیفیت پایین‌تر)'}\n"
        f"مدل: {AI_MODEL if AI_API_KEY else 'pollinations'}\n"
        f"پاسخ‌های ساخته‌شده: {db.kv('brain_calls', '0')}\n"
        f"خط لوله: فهم → داده‌های قطعی → نقشهٔ فکر → پاسخ → بازبینی",
        reply_markup=back_kb())# ============================================================
# PART 5 — MENUS / ROUTER / ADMIN / COMMANDS / MAIN  (قسمت ۵/۵)
# ============================================================
from telegram import (
    Update, BotCommand, BotCommandScopeDefault,
    BotCommandScopeAllPrivateChats, BotCommandScopeAllGroupChats,
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ChatMemberHandler, ContextTypes, filters,
)

HELP_FULL = (
    f"📖 راهنمای {BOT_NAME_FA} | {BOT_NAME} {BOT_VERSION}\n\n"
    "💬 فقط حرف بزن؛ جواب می‌گیری (لازم نیست دستور بلد باشی).\n\n"
    "🎨 رسانه\n"
    "/imagine توضیح — عکس | /quad توضیح — ۴ نسخه\n"
    "/gif توضیح — گیف | /sticker توضیح — استیکر | /say متن — صدا\n"
    "/beast — کیفیت بالا\n\n"
    "🎮 بازی\n"
    "/games | /guess /rps /ttt /hang /quiz /mathg /rpg /story\n"
    "/emoji /mem /chain /wyr /td\n"
    "/fal /joke /fact /quote /proverb /riddle\n\n"
    "🧰 ابزار\n"
    "/tools | /calc /unit /dateconv /age /pass /encode /decode\n"
    "/num2fa /count /clock /color /hash /uuid /base /clean\n"
    "/weather /price /news /wiki /search /tr /dict /short /qr\n"
    "/fin /loan /off /percent /bmi /water\n\n"
    "👤 میز کار\n"
    "/desk | /note /notes /todo /todos /cost /costs\n"
    "/habit /habits /remind /reminds /capsule\n\n"
    "💰 اقتصاد\n"
    "/profile /daily /top /shop /give id مقدار\n\n"
    "👥 گروه و کانال\n"
    "/panel /ghelp /rules /warn /mute /kick /ban /lock\n"
    "/antilink /antispam /filter /badword /forcejoin\n"
    "/channel /sig /sigtext /post /postphoto /del /purge /pin\n\n"
    "🆘 سایر\n"
    "/support /clear /cancel /id /stop /ping /uptime\n"
)

# ---------------- منوها ----------------
def magic_kb():
    keys = list(AI_MAGIC)
    rows = [[(AI_MAGIC[k][0], "ai:" + k) for k in keys[i:i + 2]] for i in range(0, len(keys), 2)]
    rows.append([("🔙 منو", "m:main")])
    return kb(rows)

def set_kb(uid):
    p = db.pref(uid, "persona", "default")
    v = int(db.pref(uid, "voice", 0) or 0)
    d = int(db.pref(uid, "daily", 0) or 0)
    b = int(db.pref(uid, "beast", 0) or 0)
    ge = db.pref(uid, "gif_engine", "frames")
    gs = db.pref(uid, "gspeed", 120)
    gf = db.pref(uid, "geffect", "zoom")
    return kb([
        [("🎭 شخصیت: " + PERSONAS.get(p, PERSONAS["default"])[0], "set:persona")],
        [("🔊 پاسخ صوتی: " + ("روشن" if v else "خاموش"), "set:voice"),
         ("🌅 بسته صبح: " + ("روشن" if d else "خاموش"), "set:daily")],
        [("🦁 کیفیت بالا: " + ("روشن" if b else "خاموش"), "set:beast")],
        [("🎞 موتور GIF: " + ("ویدیوی AI" if ge == "replicate" else "فریم AI"), "set:gengine"),
         ("⏱ " + str(gs) + "ms", "set:gspeed")],
        [("✨ افکت: " + str(gf), "set:geffect")],
        [("🎨 تنظیمات عکس", "img:cfg")],
        [("🏷 لقب (فروشگاه)", "shop:title")],
        [("🔙 منو", "m:main")],
    ])

def admin_kb():
    sup = "🟢 آنلاین" if db.kv("sup", "online") == "online" else "🔴 آفلاین"
    return kb([
        [("📊 آمار", "a:stats"), ("👥 کاربران", "a:users")],
        [("📋 رویدادها", "a:events"), ("🎫 تیکت‌ها", "a:tickets")],
        [("👥 گروه‌ها", "a:groups"), ("💾 بکاپ", "a:backup")],
        [("📣 همگانی", "a:bc"), ("⚙️ سقف روزانه", "a:limit")],
        [("🚫 بن", "a:ban"), ("✅ آنبن", "a:unban")],
        [("🔎 پرونده", "a:whois"), ("💰 هدیه سکه", "a:gcoin")],
        [("🧠 هدیه XP", "a:gxp"), (sup, "a:status")],
        [("🔧 تعمیر: " + ("روشن" if db.kv("maint") == "1" else "خاموش"), "a:maint")],
        [("📢 کانال: " + (db.kv("channel") or "ندارد"), "a:channel")],
        [("✏️ خوش‌آمد", "a:welcome"), ("📜 قوانین", "a:rules")],
        [("📮 پاسخ آماده", "a:canned"), ("🧹 پاک‌سازی", "a:vacuum")],
        [("🔙 منو", "m:main")],
    ])

def stats_text():
    t = today()
    return (
        f"📊 آمار {BOT_NAME} {BOT_VERSION}\n"
        f"👥 کاربران: {db.one('SELECT COUNT(*) FROM users')}\n"
        f"🟢 فعال امروز: {db.one('SELECT COUNT(*) FROM users WHERE last_seen LIKE ?', (t + '%',))}\n"
        f"🔴 مسدود: {db.one('SELECT COUNT(*) FROM users WHERE blocked=1')} | "
        f"🚫 بن: {db.one('SELECT COUNT(*) FROM users WHERE banned=1')}\n"
        f"📨 پیام‌ها: {db.one('SELECT COALESCE(SUM(msgs),0) FROM users')}\n"
        f"👥 گروه‌ها: {db.one('SELECT COUNT(*) FROM groups WHERE active=1')}\n"
        f"🎫 تیکت باز: {db.one('SELECT COUNT(*) FROM tickets WHERE status=\'open\'')}\n"
        f"⭐ رضایت: {db.one('SELECT ROUND(AVG(rating),2) FROM tickets WHERE rating>0') or '—'}\n"
        f"🤖 AI: {db.kv('ai_calls','0')} | 🎨 عکس: {db.kv('img_calls','0')} | "
        f"🎞 گیف: {db.kv('gif_calls','0')} | 🎭 استیکر: {db.kv('sticker_calls','0')}\n"
        f"⚠️ خطا: {db.one('SELECT COUNT(*) FROM events WHERE kind=\'error\'')}\n"
        f"🧠 رم: {ram_mb():.0f}MB / {MAX_RAM_MB}MB | کش رسانه: {MEDIA.used // 1024}KB\n"
        f"⏱ آپ‌تایم: {uptime_text()}\n⏰ {now_fa()}"
    )

def users_text():
    rows = db.rows("SELECT * FROM users ORDER BY last_seen DESC LIMIT 12")
    return "👥 اخیر:\n" + "\n".join(
        f"{'🔴' if r['blocked'] else '🟢'} {r['name']} 🆔{r['id']} 💰{r['coins']} 🧠{r['xp']}"
        for r in rows)

def events_text():
    fa = {"join": "🟢 ورود", "leave": "🔴 خروج", "back": "🔁 برگشت", "support": "🎫 تیکت",
          "reply": "📨 پاسخ", "bc": "📣 همگانی", "error": "⚠️ خطا", "ban": "🚫 بن",
          "unban": "✅ آزاد", "coin": "💰 سکه", "ref": "🤝 رفرال", "report": "🚩 گزارش",
          "warn": "🧠 رم", "policy": "⛔ سیاست"}
    return "📋 رویدادها:\n" + "\n".join(
        f"{fa.get(e['kind'], e['kind'])} 🆔{e['uid']} {fa_time(e['ts'])} {e['info'][:60]}"
        for e in db.events(14))

def tickets_text():
    rows = db.rows("SELECT * FROM tickets WHERE status='open' ORDER BY last DESC LIMIT 12")
    return "🎫 باز:\n" + ("\n".join(
        f"#{r['id']} 🆔{r['uid']} {r['cat']} → /close {r['id']}" for r in rows) or "—")

# ---------------- عضویت اجباری سراسری ----------------
async def force_join_ok(update, context):
    ch = db.kv("channel")
    uid = update.effective_user.id
    if not ch or db.is_admin(uid):
        return True
    cached = context.user_data.get("fj_t", 0)
    if context.user_data.get("fj") and time.time() - cached < 600:
        return True
    try:
        m = await context.bot.get_chat_member(ch, uid)
        if m.status in ("member", "administrator", "creator"):
            context.user_data["fj"] = True
            context.user_data["fj_t"] = time.time()
            return True
    except Exception:
        return True
    link = ch if ch.startswith("http") else "https://t.me/" + ch.lstrip("@")
    try:
        await update.effective_message.reply_text(
            "📢 برای استفاده، اول عضو کانال شو:",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📢 عضویت در کانال", url=link)],
                [InlineKeyboardButton("✅ بررسی عضویت", callback_data="chk:join")],
            ]))
    except Exception:
        pass
    return False

# ---------------- حالت‌های ادمین ----------------
async def admin_mode(update, context, m, mode):
    t = (m.text or "").strip()
    clear_mode(context)
    if mode == "a_bc":
        context.user_data["bc"] = t
        await m.reply_text("📣 پیش‌نمایش:\n" + t[:800],
                           reply_markup=kb([[("همه", "bc:all"), ("فعال امروز", "bc:active")],
                                            [("❌ لغو", "bc:no")]]))
        return
    if mode == "a_welcome":
        db.setkv("welcome", t); await m.reply_text("✅ خوش‌آمد ذخیره شد."); return
    if mode == "a_rules":
        db.setkv("rules", t); await m.reply_text("✅ قوانین ذخیره شد."); return
    if mode == "a_channel":
        db.setkv("channel", "" if t in ("-", "off") else t)
        await m.reply_text("✅ کانال: " + (t or "خاموش")); return
    parts = norm(t).split()
    if not parts or not parts[0].lstrip("-").isdigit():
        await m.reply_text("⚠️ شناسه عددی بفرست (مثال: 123456789 500)."); return
    uid = int(parts[0])
    amt = int(parts[1]) if len(parts) > 1 and parts[1].lstrip("-").isdigit() else 100
    if mode == "a_limit":
        db.setkv("limit", str(max(1, uid))); await m.reply_text("✅ سقف روزانه: " + str(uid)); return
    if mode == "a_ban":
        if uid == ROOT_ADMIN:
            await m.reply_text("⛔ ادمین ریشه قابل بن نیست."); return
        db.x("UPDATE users SET banned=1 WHERE id=?", (uid,)); db.log(uid, "ban", "admin")
        await m.reply_text("🚫 بن شد."); return
    if mode == "a_unban":
        db.x("UPDATE users SET banned=0 WHERE id=?", (uid,)); db.log(uid, "unban", "admin")
        await m.reply_text("✅ آزاد شد."); return
    if mode == "a_gcoin":
        db.x("UPDATE users SET coins=MAX(0,coins+?) WHERE id=?", (amt, uid))
        db.log(uid, "coin", f"{amt:+}"); await m.reply_text(f"💰 {amt:+}"); return
    if mode == "a_gxp":
        db.x("UPDATE users SET xp=MAX(0,xp+?) WHERE id=?", (amt, uid))
        await m.reply_text(f"🧠 {amt:+}"); return
    if mode == "a_whois":
        r = db.get(uid)
        await m.reply_text(profile_text(r) if r else "کاربر یافت نشد."); return

async def do_broadcast(context, text, chat_id, active=False):
    if active:
        rows = db.rows("SELECT id FROM users WHERE blocked=0 AND banned=0 AND last_seen LIKE ?",
                       (today() + "%",))
    else:
        rows = db.rows("SELECT id FROM users WHERE blocked=0 AND banned=0")
    ids = [r["id"] for r in rows]
    ok = fail = 0
    context.bot_data["bc_stop"] = False
    try:
        prog = await context.bot.send_message(chat_id, f"📣 شروع ارسال به {len(ids)} نفر…")
    except Exception:
        prog = None
    for i, uid in enumerate(ids, 1):
        if context.bot_data.get("bc_stop"):
            break
        try:
            await context.bot.send_message(uid, "📣 " + text)
            ok += 1
        except RetryAfter as e:
            await asyncio.sleep(float(e.retry_after) + 1)
            try:
                await context.bot.send_message(uid, "📣 " + text); ok += 1
            except Exception:
                fail += 1
        except Forbidden:
            db.x("UPDATE users SET blocked=1 WHERE id=?", (uid,)); fail += 1
        except Exception:
            fail += 1
        if prog and i % 50 == 0:
            try:
                await prog.edit_text(f"📣 {i}/{len(ids)} | ✅{ok} ❌{fail}",
                                     reply_markup=kb([[("⛔ توقف", "bc:stop")]]))
            except Exception:
                pass
        await asyncio.sleep(0.1)
    db.log(ROOT_ADMIN, "bc", f"{ok}/{fail}")
    try:
        if prog:
            await prog.edit_text(f"📣 پایان: ✅{ok} ❌{fail}")
        else:
            await context.bot.send_message(chat_id, f"📣 پایان: ✅{ok} ❌{fail}")
    except Exception:
        pass

# ---------------- ROUTER پیام خصوصی ----------------
async def on_message(update, context):
    m = update.effective_message
    if not m or update.edited_message or m.chat.type != "private":
        return
    usr = update.effective_user
    if not usr or usr.is_bot:
        return
    uid = usr.id
    db.upsert(usr)
    db.touch(uid)
    touch_day(uid)
    r = db.get(uid)
    if r and r["banned"] and not db.is_admin(uid):
        await m.reply_text("🚫 دسترسی تو مسدود است.")
        return
    if db.is_admin(uid) and m.reply_to_message:
        mp = db.get_map(m.reply_to_message.message_id)
        if mp:
            await support_relay(update, context, mp["uid"], mp["tid"], m)
            return
    if db.kv("maint") == "1" and not db.is_admin(uid):
        await m.reply_text("🔧 ربات در حالت تعمیر است؛ کمی بعد برگرد 🙏")
        return
    if not await force_join_ok(update, context):
        return

    async with user_lock(context, uid):
        mode = get_mode(context)
        if db.is_admin(uid) and mode.startswith("a_"):
            await admin_mode(update, context, m, mode)
            return
        if mode == "support":
            await forward_to_admin(update, context, m, db.ticket_latest(uid))
            return

        if m.text:
            t = m.text.strip()
            if mode and await handle_mode_text(update, context, mode, t):
                return
            if await text_game_handler(update, context, t):
                return
            intent = detect_intent(t)
            if intent == "menu":
                clear_mode(context)
                await m.reply_text("📋 منو:", reply_markup=main_kb(uid)); return
            if intent == "help":
                await send_long(m, HELP_FULL, back_kb()); return
            if intent == "support":
                await support_open(update, context); return
            if intent == "games":
                await m.reply_text("🎮 بازی‌ها:", reply_markup=games_kb()); return
            if intent == "tools":
                await m.reply_text("🧰 ابزارها:", reply_markup=tools_kb()); return
            if intent == "clear":
                db.clear_history(uid)
                await m.reply_text("🗑 حافظه پاک شد.", reply_markup=back_kb()); return
            if intent == "image":
                set_mode(context, "image")
                await m.reply_text("🎨 توضیح تصویر را بفرست:", reply_markup=back_kb()); return
            if intent == "gif":
                set_mode(context, "gif")
                await m.reply_text("🎞 توضیح گیف را بفرست:", reply_markup=back_kb()); return
            off = offline_answer(t)
            if off:
                await m.reply_text(off, reply_markup=back_kb()); return
            v = safe_calc(t)
            if v is not None:
                await m.reply_text(f"🧮 {v}"); return
            if not db.is_admin(uid):
                if time.time() - context.user_data.get("t", 0) < COOLDOWN_SECONDS:
                    return
                context.user_data["t"] = time.time()
                limit = int(db.kv("limit", str(DAILY_LIMIT)))
                quota = limit + int(db.pref(uid, "extra_quota", 0) or 0)
                if db.charge(uid) > quota:
                    await m.reply_text(
                        f"⛔ سهمیه امروز تمام شد ({quota} پیام).\nفردا ریست می‌شود یا از فروشگاه سهمیه بگیر.",
                        reply_markup=kb([[("🛍 فروشگاه", "m:shop")], [("🔙 منو", "m:main")]]))
                    return
            w = await m.reply_text("🧠 …")
            try:
                out = await ai_chat(uid, t)
                await safe_delete(w)
                await send_long(m, out)
                await award(context, uid, xp=2)
                if int(db.pref(uid, "voice", 0) or 0):
                    await speak_flow(update, context, out[:800])
            except Exception as e:
                await safe_delete(w)
                db.log(uid, "error", f"chat: {str(e)[:120]}")
                await m.reply_text("⚠️ موتور هوش الان پاسخ نداد. کمی بعد دوباره بپرس.",
                                   reply_markup=offer_support_kb())
            return

        if m.photo:
            context.user_data["last_mid"] = m.message_id
            try:
                data = await tg_bytes(await m.photo[-1].get_file())
            except Exception as e:
                await soft_fail(update, context, "دریافت عکس", e); return
            if mode == "gifphoto":
                clear_mode(context)
                await gif_photo_flow(update, context, data)
                return
            put_media(context, uid, "img", data)
            context.user_data["last_prompt"] = m.caption or ""
            try:
                out = await ai_vision(uid, data, m.caption or "")
                await send_long(m, out, kb([[("🎞 GIF کن", "img:gif"), ("🎭 استیکر", "img:st")],
                                            [("🔙 منو", "m:main")]]))
            except Exception:
                await m.reply_text("🖼 عکست را گرفتم؛ چه کار کنم؟",
                                   reply_markup=kb([[("🎞 GIF کن", "img:gif"), ("🎭 استیکر", "img:st")],
                                                    [("👁 تحلیل", "img:vision")],
                                                    [("🆘 پشتیبانی", "ask:sup")]]))
            return

        if m.voice or m.audio:
            if not AI_API_KEY:
                await m.reply_text("🎙 تبدیل صدا به متن نیاز به کلید AI دارد.\n"
                                   "می‌توانی متن را بنویسی یا به پشتیبانی بفرستی.",
                                   reply_markup=offer_support_kb())
                return
            try:
                f = await (m.voice or m.audio).get_file()
                data = await tg_bytes(f)
                txt = await ai_stt(data, "v.ogg" if m.voice else "a.mp3",
                                   "audio/ogg" if m.voice else (m.audio.mime_type or "audio/mpeg"))
                if not txt.strip():
                    raise RuntimeError("متن خالی")
                await m.reply_text("📝 " + txt[:3000])
                out = await ai_chat(uid, txt)
                await send_long(m, out)
            except Exception as e:
                await soft_fail(update, context, "پیام صوتی", e)
            return

        if m.document:
            context.user_data["last_mid"] = m.message_id
            name = (m.document.file_name or "").lower()
            if name.endswith((".png", ".jpg", ".jpeg", ".webp")):
                try:
                    data = await tg_bytes(await m.document.get_file())
                except Exception as e:
                    await soft_fail(update, context, "دریافت فایل", e); return
                put_media(context, uid, "img", data)
                if mode == "gifphoto":
                    clear_mode(context)
                    await gif_photo_flow(update, context, data); return
                await m.reply_text("🖼 تصویر را گرفتم.",
                                   reply_markup=kb([[("🎞 GIF کن", "img:gif"), ("🎭 استیکر", "img:st")],
                                                    [("👁 تحلیل", "img:vision")], [("🔙 منو", "m:main")]]))
                return
            await m.reply_text("📄 این نوع فایل را پردازش نمی‌کنم. عکس بفرست یا متن بنویس.",
                               reply_markup=offer_support_kb())
            return

        if m.sticker:
            try:
                data = await tg_bytes(await m.sticker.get_file())
                put_media(context, uid, "img", data)
                await m.reply_text("🎭 استیکرت را گرفتم؛ می‌توانم متحرکش کنم.",
                                   reply_markup=kb([[("🎞 GIF کن", "img:gif")],
                                                    [("🔙 منو", "m:main")]]))
            except Exception:
                await m.reply_text("🎭 استیکر را گرفتم.", reply_markup=back_kb())
            return

        if m.dice:
            await m.reply_dice(emoji=m.dice.emoji)
            return

        context.user_data["last_mid"] = m.message_id
        await m.reply_text("✅ پیامت را گرفتم. اگر پاسخ دقیق می‌خواهی بفرستم پشتیبانی؟",
                           reply_markup=offer_support_kb())

# ---------------- ROUTER کال‌بک ----------------
async def on_callback(update, context):
    q = update.callback_query
    try:
        await q.answer()
    except Exception:
        pass
    d = q.data or ""
    usr = update.effective_user
    uid = usr.id
    db.upsert(usr)

    if d == "chk:join":
        context.user_data["fj"] = False
        if await force_join_ok(update, context):
            try:
                await q.edit_message_text("✅ عضویت تأیید شد!", reply_markup=main_kb(uid))
            except Exception:
                pass
        else:
            await q.answer("هنوز عضو نشدی 🙂", show_alert=True)
        return

    # ---- منوی اصلی ----
    if d == "m:main":
        clear_mode(context)
        try:
            await q.edit_message_text("📋 منو:", reply_markup=main_kb(uid))
        except Exception:
            await q.message.reply_text("📋 منو:", reply_markup=main_kb(uid))
        return
    if d == "m:chat":
        clear_mode(context)
        await q.message.reply_text("💬 بپرس؛ جواب می‌گیری.", reply_markup=back_kb()); return
    if d == "m:magic":
        await q.message.reply_text("🪄 جادوی AI:", reply_markup=magic_kb()); return
    if d == "m:image":
        set_mode(context, "image")
        await q.message.reply_text("🎨 توضیح تصویر را بفرست:", reply_markup=back_kb()); return
    if d == "m:gif":
        set_mode(context, "gif")
        await q.message.reply_text("🎞 توضیح گیف را بفرست (یا عکس بفرست تا متحرک کنم):",
                                   reply_markup=back_kb()); return
    if d == "m:games":
        await q.message.reply_text("🎮 بازی‌ها:", reply_markup=games_kb()); return
    if d == "m:tools":
        await q.message.reply_text("🧰 ابزارها:", reply_markup=tools_kb()); return
    if d == "m:desk":
        await q.message.reply_text("👤 میز کار:", reply_markup=desk_kb()); return
    if d == "m:support":
        await support_open(update, context); return
    if d == "m:daily":
        await eco_daily(update, context); return
    if d == "m:top":
        await eco_top(update, context, "xp"); return
    if d == "m:profile":
        await q.message.reply_text(profile_text(db.get(uid)),
                                   reply_markup=kb([[("🛍 فروشگاه", "m:shop"), ("🔗 رفرال", "m:ref")],
                                                    [("🔙", "m:main")]])); return
    if d == "m:shop":
        await eco_shop(update, context); return
    if d == "m:ref":
        await eco_ref(update, context); return
    if d == "m:set":
        await q.message.reply_text("⚙️ تنظیمات:", reply_markup=set_kb(uid)); return
    if d == "m:help":
        await send_long(q.message, HELP_FULL, back_kb()); return
    if d == "m:groups":
        txt = ("👥 گروه و کانال\n"
               "۱) مرا به گروه اضافه کن و ادمین کن (حذف پیام + محدودکردن اعضا).\n"
               "۲) در گروه /panel را بزن.\n"
               "۳) کانال: مرا ادمین کانال کن، بعد در گروه /channel @کانال و /sig on.\n\n" + GHELP)
        await send_long(q.message, txt, back_kb()); return
    if d == "m:admin":
        if db.is_admin(uid):
            await q.message.reply_text("🛠 پنل مدیریت:", reply_markup=admin_kb())
        else:
            await q.answer("⛔ دسترسی نداری", show_alert=True)
        return

    # ---- تنظیمات ----
    if d.startswith("set:"):
        k = d[4:]
        if k == "persona":
            ks = list(PERSONAS); cur = db.pref(uid, "persona", "default")
            db.setpref(uid, "persona", ks[(ks.index(cur) + 1) % len(ks)] if cur in ks else ks[0])
        elif k in ("voice", "daily", "beast"):
            db.setpref(uid, k, 0 if int(db.pref(uid, k, 0) or 0) else 1)
        elif k == "gengine":
            db.setpref(uid, "gif_engine",
                       "frames" if db.pref(uid, "gif_engine", "frames") == "replicate" else "replicate")
        elif k == "gspeed":
            opts = [80, 120, 160, 220]; cur = int(db.pref(uid, "gspeed", 120) or 120)
            db.setpref(uid, "gspeed", opts[(opts.index(cur) + 1) % len(opts)] if cur in opts else 120)
        elif k == "geffect":
            opts = ["zoom", "pan", "shake", "swing", "pulse", "hue"]
            cur = db.pref(uid, "geffect", "zoom")
            db.setpref(uid, "geffect", opts[(opts.index(cur) + 1) % len(opts)] if cur in opts else "zoom")
        try:
            await q.edit_message_text("⚙️ تنظیمات:", reply_markup=set_kb(uid))
        except Exception:
            await q.message.reply_text("⚙️ تنظیمات:", reply_markup=set_kb(uid))
        return

    # ---- اقتصاد ----
    if d.startswith("top:"):
        k = d[4:]
        await eco_top(update, context, k if k in ("xp", "coins", "refs", "streak") else "xp"); return
    if d.startswith("shop:"):
        await eco_buy(update, context, d[5:]); return

    # ---- بازی‌ها ----
    if d.startswith("g:"):
        k = d[2:]
        if k == "guess": await game_guess(update, context)
        elif k == "rps": await game_rps(update, context)
        elif k == "ttt": db.delgame(uid, "ttt"); await game_ttt(update, context)
        elif k == "hang": await game_hang(update, context)
        elif k == "quiz": await game_quiz(update, context)
        elif k == "math": await game_math(update, context)
        elif k == "emoji": await game_emoji(update, context)
        elif k == "mem": await game_memory(update, context)
        elif k == "chain": await game_chain(update, context)
        elif k == "riddle": await game_riddle(update, context)
        elif k == "rpg": await game_rpg(update, context, "stat")
        elif k == "story": await game_story(update, context)
        elif k == "dice": await game_dice(update, context)
        elif k == "bet": await game_bet(update, context)
        elif k == "wyr": await game_wyr(update, context)
        elif k == "td": await game_td(update, context)
        elif k == "fal": await game_fal(update, context)
        elif k == "joke": await game_joke(update, context)
        elif k == "fact": await game_fact(update, context)
        elif k == "quote": await game_quote(update, context)
        elif k == "proverb": await game_proverb(update, context)
        return
    if d.startswith("rps:"):
        await game_rps(update, context, int(d[4:])); return
    if d.startswith("ttt:"):
        await game_ttt(update, context, int(d[4:])); return
    if d.startswith("quiz:"):
        await game_quiz(update, context, int(d[5:])); return
    if d.startswith("wyr:"):
        await game_wyr(update, context, int(d[4:])); return
    if d.startswith("td:"):
        await game_td(update, context, d[3:]); return
    if d.startswith("rpg:"):
        await game_rpg(update, context, d[4:]); return
    if d.startswith("story:"):
        if d == "story:end":
            db.delgame(uid, "story")
            await q.message.reply_text("📖 پایان داستان.", reply_markup=games_kb())
        else:
            await game_story(update, context, d[6:])
        return

    # ---- ابزارها ----
    if d.startswith("t:"):
        k = d[2:]
        if k == "calc": await tool_calc(update, context)
        elif k == "unit": await tool_unit(update, context)
        elif k == "date": await tool_date(update, context)
        elif k == "age": await tool_age(update, context)
        elif k == "pass": await tool_pass(update, context)
        elif k == "enc": await tool_enc_menu(update, context)
        elif k == "n2f": await tool_num2fa(update, context)
        elif k == "count": await tool_count(update, context)
        elif k == "clock": await tool_clock(update, context)
        elif k == "color": await tool_color(update, context)
        elif k == "hash": await tool_hash(update, context)
        elif k == "uuid": await tool_uuid(update, context)
        elif k == "base": await tool_base(update, context)
        elif k == "clean": await tool_clean(update, context)
        elif k == "weather": await tool_weather(update, context)
        elif k == "price": await tool_price(update, context)
        elif k == "news": await tool_news_menu(update, context)
        elif k == "wiki": await tool_wiki(update, context)
        elif k == "search": await tool_search(update, context)
        elif k == "tr": await tool_tr(update, context)
        elif k == "dict": await tool_dict(update, context)
        elif k == "short": await tool_short(update, context)
        elif k == "qr": await tool_qr(update, context)
        elif k == "fin": await tool_fin_menu(update, context)
        return
    if d.startswith("enc:"):
        set_mode(context, d)
        await q.message.reply_text("🧬 متن را بفرست:", reply_markup=back_kb()); return
    if d.startswith("ai:"):
        key = d[3:]
        if key in AI_MAGIC:
            set_mode(context, d)
            await q.message.reply_text(AI_MAGIC[key][0] + "\nمتن را بفرست:", reply_markup=back_kb())
        return
    if d.startswith("news:"):
        await tool_news(update, context, d[5:]); return

    # ---- میز کار ----
    if d.startswith("p:"):
        k = d[2:]
        if k == "note": await desk_note(update, context)
        elif k == "notes": await desk_notes(update, context)
        elif k == "todoadd": await desk_todo(update, context)
        elif k == "todo": await desk_todos(update, context)
        elif k == "costadd": await desk_cost(update, context)
        elif k == "cost": await desk_costs(update, context)
        elif k == "habitadd": await desk_habit(update, context)
        elif k == "habit": await desk_habits(update, context)
        elif k == "remadd": await desk_remind(update, context)
        elif k == "rem": await desk_reminds(update, context)
        elif k == "cap": await desk_capsule(update, context)
        elif k == "delnote":
            db.x("DELETE FROM notes WHERE id=(SELECT MAX(id) FROM notes WHERE uid=?)", (uid,))
            await q.message.reply_text("🗑 حذف شد.", reply_markup=desk_kb())
        return
    if d.startswith("todo:"):
        await desk_todo_done(update, context, int(d[5:])); return
    if d.startswith("hab:"):
        await desk_habit_check(update, context, int(d[4:])); return
    if d.startswith("rem:"):
        db.x("DELETE FROM reminders WHERE id=? AND uid=?", (int(d[4:]), uid))
        await q.message.reply_text("🗑 حذف شد.", reply_markup=desk_kb()); return

    # ---- پشتیبانی ----
    if d.startswith("s:cat:"):
        await support_start(update, context, d[6:]); return
    if d == "sup:close":
        tid = db.ticket_latest(uid)
        clear_mode(context)
        if tid:
            await support_close(update, context, tid)
        await q.message.reply_text("🔚 بسته شد.", reply_markup=main_kb(uid)); return
    if d.startswith("rate:"):
        p = d.split(":")
        if len(p) == 3:
            await support_rate(update, context, int(p[1]), int(p[2]))
        return
    if d == "ask:sup":
        mid = context.user_data.get("last_mid")
        tid = db.ticket_latest(uid) or db.ticket_open(uid, "عمومی")
        set_mode(context, "support", tid=tid)
        if mid:
            try:
                await context.bot.send_message(ROOT_ADMIN, f"🎫 درخواست #{tid} | {now_fa()}\n"
                                                           "↩️ روی پیام کپی‌شده ریپلای کن.")
                cp = await context.bot.copy_message(ROOT_ADMIN, uid, mid)
                db.map_reply(cp.message_id, uid, tid)
                db.x("INSERT INTO tmsgs(tid,uid,role,text,ts) VALUES(?,?,?,?,?)",
                     (tid, uid, "user", "[پیام ارجاعی]", now_iso()))
                db.log(uid, "support", f"تیکت #{tid}")
                await q.message.reply_text("📨 به پشتیبانی ارسال شد.", reply_markup=support_kb())
                return
            except Exception:
                pass
        await q.message.reply_text("🆘 پیامت را بفرست:", reply_markup=support_kb()); return

    # ---- رسانه ----
    if d == "img:gif": await cb_img_gif(update, context); return
    if d == "img:st": await cb_img_st(update, context); return
    if d == "img:again": await cb_img_again(update, context); return
    if d == "img:quad": await cb_img_quad(update, context); return
    if d == "img:vision": await cb_img_vision(update, context); return
    if d == "img:cfg": await cb_img_cfg(update, context); return
    if d == "img:style": await cb_img_style(update, context); return
    if d == "img:size": await cb_img_size(update, context); return
    if d == "img:beast": await cb_img_beast(update, context); return
    if d == "gif:dl": await cb_gif_dl(update, context); return
    if d == "gif:webp": await cb_gif_webp(update, context); return
    if d == "gif:webm": await cb_gif_webm(update, context); return

    # ---- گروه/کانال ----
    if d.startswith("gp:"):
        p = d.split(":", 2)
        if len(p) == 3:
            await cb_group_panel(update, context, int(p[1]), p[2])
        return
    if d.startswith("gchk:"):
        await cb_group_check_join(update, context, int(d[5:])); return
    if d.startswith("grules:"):
        await cb_group_rules(update, context, int(d[7:])); return
    if d.startswith("gfd:"):
        await cb_group_filter_del(update, context, int(d[4:])); return

    # ---- ادمین ----
    if d.startswith("bc:") and db.is_admin(uid):
        if d == "bc:stop":
            context.bot_data["bc_stop"] = True
            await q.answer("⛔ توقف درخواست شد", show_alert=True); return
        text = context.user_data.pop("bc", None)
        if d == "bc:no" or not text:
            await q.message.reply_text("❌ لغو شد.", reply_markup=admin_kb()); return
        if context.bot_data.get("bc_busy"):
            await q.answer("⏳ ارسال قبلی در جریان است", show_alert=True); return
        context.bot_data["bc_busy"] = True
        await q.message.reply_text("📣 شروع شد…")
        async def _run():
            try:
                await do_broadcast(context, text, uid, d == "bc:active")
            finally:
                context.bot_data["bc_busy"] = False
        context.application.create_task(_run())
        return

    if d.startswith("a:"):
        if not db.is_admin(uid):
            await q.answer("⛔ دسترسی نداری", show_alert=True); return
        k = d[2:]
        if k == "stats":
            await q.message.reply_text(stats_text(), reply_markup=admin_kb())
        elif k == "users":
            await q.message.reply_text(users_text(), reply_markup=admin_kb())
        elif k == "events":
            await q.message.reply_text(events_text(), reply_markup=admin_kb())
        elif k == "tickets":
            await q.message.reply_text(tickets_text(), reply_markup=admin_kb())
        elif k == "groups":
            await q.message.reply_text(groups_list_text(), reply_markup=admin_kb())
        elif k == "backup":
            await _send_backup(update, context)
        elif k == "vacuum":
            db.x("DELETE FROM events WHERE id NOT IN (SELECT id FROM events ORDER BY id DESC LIMIT 3000)")
            db.x("DELETE FROM tmsgs WHERE id NOT IN (SELECT id FROM tmsgs ORDER BY id DESC LIMIT 5000)")
            with MEDIA.lock:
                MEDIA.d.clear(); MEDIA.used = 0
            GADMIN_CACHE.clear(); FLOOD.clear(); BOT_MEM.clear(); GADMINS.clear()
            await q.message.reply_text("🧹 پاک‌سازی شد. رم: " + f"{ram_mb():.0f}MB",
                                       reply_markup=admin_kb())
        elif k == "status":
            db.setkv("sup", "offline" if db.kv("sup", "online") == "online" else "online")
            await q.message.reply_text("🛠 وضعیت پشتیبانی تغییر کرد.", reply_markup=admin_kb())
        elif k == "maint":
            db.setkv("maint", "0" if db.kv("maint") == "1" else "1")
            await q.message.reply_text("🛠 حالت تعمیر تغییر کرد.", reply_markup=admin_kb())
        elif k == "canned":
            rows = db.rows("SELECT * FROM canned ORDER BY id DESC LIMIT 15")
            await q.message.reply_text("📮 پاسخ آماده:\n" + ("\n".join(
                f"#{r['id']} {r['text'][:60]}" for r in rows) or "—") +
                "\n/canned add متن | /quick uid id", reply_markup=admin_kb())
        elif k in ("bc", "ban", "unban", "whois", "limit", "gcoin", "gxp", "welcome", "rules", "channel"):
            set_mode(context, "a_" + k)
            hints = {"bc": "📣 متن همگانی:", "ban": "🚫 شناسه کاربر:", "unban": "✅ شناسه کاربر:",
                     "whois": "🔎 شناسه کاربر:", "limit": "⚙️ عدد سقف روزانه:",
                     "gcoin": "💰 شناسه و مقدار (مثال: 123 500):",
                     "gxp": "🧠 شناسه و مقدار:", "welcome": "✏️ متن خوش‌آمد:",
                     "rules": "📜 متن قوانین:", "channel": "📢 @کانال یا - برای خاموش:"}
            await q.message.reply_text(hints[k], reply_markup=back_kb())
        return

# ---------------- عضویت خصوصی ----------------
async def on_my_member(update, context):
    cm = update.my_chat_member
    if not cm:
        return
    if cm.chat.type != "private":
        await on_my_member_group(update, context)
        return
    uid = cm.from_user.id
    new = cm.new_chat_member.status
    if new == "kicked":
        db.x("UPDATE users SET blocked=1 WHERE id=?", (uid,))
        db.log(uid, "leave", "مسدودکردن ربات")
    elif new == "member":
        r = db.get(uid)
        db.x("UPDATE users SET blocked=0 WHERE id=?", (uid,))
        if r and r["blocked"]:
            db.log(uid, "back", "برگشت")
            await notify_admin(context, f"🔁 برگشت: 🆔{uid}")

# ---------------- دستورها ----------------
async def cmd_start(update, context):
    if update.effective_chat.type != "private":
        await update.effective_message.reply_text(
            f"👋 {BOT_NAME_FA} اینجاست.\n/panel برای مدیریت گروه | /ghelp راهنما")
        return
    usr = update.effective_user
    new = db.upsert(usr)
    if new:
        db.log(usr.id, "join", "کاربر جدید")
        if context.args and context.args[0].startswith("ref_"):
            try:
                inv = int(context.args[0][4:])
                if inv != usr.id and db.get(inv):
                    db.x("UPDATE users SET ref_by=? WHERE id=?", (inv, usr.id))
                    db.x("UPDATE users SET refs=refs+1,coins=coins+50,xp=xp+30 WHERE id=?", (inv,))
                    db.log(inv, "ref", f"دعوت {usr.id}")
                    await context.bot.send_message(inv, "🤝 یک نفر با لینک تو آمد! +50💰 +30XP")
            except Exception:
                pass
        await notify_admin(context, f"🟢 کاربر جدید: {usr.first_name} 🆔{usr.id} | "
                                    f"کل: {db.one('SELECT COUNT(*) FROM users')}")
    else:
        r = db.get(usr.id)
        if r and r["blocked"]:
            db.x("UPDATE users SET blocked=0 WHERE id=?", (usr.id,))
            db.log(usr.id, "back", "برگشت با /start")
    clear_mode(context)
    await update.effective_message.reply_text(db.kv("welcome", WELCOME_DEFAULT),
                                              reply_markup=main_kb(usr.id))

async def cmd_help(update, context):
    await send_long(update.effective_message, HELP_FULL, back_kb())

async def cmd_menu(update, context):
    clear_mode(context)
    await update.effective_message.reply_text("📋 منو:", reply_markup=main_kb(update.effective_user.id))

async def cmd_cancel(update, context):
    clear_mode(context)
    await update.effective_message.reply_text("✅ از حالت فعلی خارج شدی.",
                                              reply_markup=main_kb(update.effective_user.id))

async def cmd_clear(update, context):
    db.clear_history(update.effective_user.id)
    await update.effective_message.reply_text("🗑 حافظه گفتگو پاک شد.", reply_markup=back_kb())

async def cmd_id(update, context):
    await update.effective_message.reply_text(
        f"🆔 تو: {update.effective_user.id}\n💬 چت: {update.effective_chat.id}")

async def cmd_stop(update, context):
    uid = update.effective_user.id
    db.x("UPDATE users SET blocked=1 WHERE id=?", (uid,))
    db.log(uid, "leave", "/stop")
    await update.effective_message.reply_text("👋 پیام‌ها قطع شد. برای برگشت /start بزن.")

async def cmd_support(update, context): await support_open(update, context)
async def cmd_profile(update, context):
    await update.effective_message.reply_text(
        profile_text(db.get(update.effective_user.id)),
        reply_markup=kb([[("🛍 فروشگاه", "m:shop"), ("🔗 رفرال", "m:ref")], [("🔙", "m:main")]]))
async def cmd_daily(update, context): await eco_daily(update, context)
async def cmd_top(update, context):
    k = _args(context) or "xp"
    await eco_top(update, context, k if k in ("xp", "coins", "refs", "streak") else "xp")
async def cmd_shop(update, context): await eco_shop(update, context)
async def cmd_give(update, context): await eco_give(update, context, _args(context))
async def cmd_games(update, context):
    await update.effective_message.reply_text("🎮 بازی‌ها:", reply_markup=games_kb())
async def cmd_tools(update, context):
    await update.effective_message.reply_text("🧰 ابزارها:", reply_markup=tools_kb())
async def cmd_desk(update, context):
    await update.effective_message.reply_text("👤 میز کار:", reply_markup=desk_kb())
async def cmd_magic(update, context):
    await update.effective_message.reply_text("🪄 جادوی AI:", reply_markup=magic_kb())

async def cmd_note(update, context): await desk_note(update, context, _args(context))
async def cmd_notes(update, context): await desk_notes(update, context)
async def cmd_todo(update, context): await desk_todo(update, context, _args(context))
async def cmd_todos(update, context): await desk_todos(update, context)
async def cmd_cost(update, context): await desk_cost(update, context, _args(context))
async def cmd_costs(update, context): await desk_costs(update, context)
async def cmd_habit(update, context): await desk_habit(update, context, _args(context))
async def cmd_habits(update, context): await desk_habits(update, context)
async def cmd_remind(update, context): await desk_remind(update, context, _args(context))
async def cmd_reminds(update, context): await desk_reminds(update, context)
async def cmd_capsule(update, context): await desk_capsule(update, context, _args(context))

async def cmd_fal(update, context): await game_fal(update, context)
async def cmd_joke(update, context): await game_joke(update, context)
async def cmd_fact(update, context): await game_fact(update, context)
async def cmd_quote(update, context): await game_quote(update, context)
async def cmd_proverb(update, context): await game_proverb(update, context)
async def cmd_riddle(update, context): await game_riddle(update, context)
async def cmd_emoji(update, context): await game_emoji(update, context)
async def cmd_wyr(update, context): await game_wyr(update, context)
async def cmd_td(update, context): await game_td(update, context)
async def cmd_mem(update, context): await game_memory(update, context)
async def cmd_chain(update, context): await game_chain(update, context)
async def cmd_guess(update, context): await game_guess(update, context)
async def cmd_rps(update, context): await game_rps(update, context)
async def cmd_ttt(update, context):
    db.delgame(update.effective_user.id, "ttt"); await game_ttt(update, context)
async def cmd_hang(update, context): await game_hang(update, context)
async def cmd_quiz(update, context): await game_quiz(update, context)
async def cmd_mathg(update, context): await game_math(update, context)
async def cmd_rpg(update, context): await game_rpg(update, context, "stat")
async def cmd_rpgbuy(update, context): await rpg_buy(update, context, _args(context))
async def cmd_story(update, context): await game_story(update, context)

async def cmd_calc(update, context): await tool_calc(update, context, _args(context))
async def cmd_unit(update, context): await tool_unit(update, context, _args(context))
async def cmd_dateconv(update, context): await tool_date(update, context, _args(context))
async def cmd_age(update, context): await tool_age(update, context, _args(context))
async def cmd_pass(update, context): await tool_pass(update, context, _args(context))
async def cmd_encode(update, context): await tool_enc_menu(update, context, "e")
async def cmd_decode(update, context): await tool_enc_menu(update, context, "d")
async def cmd_num2fa(update, context): await tool_num2fa(update, context, _args(context))
async def cmd_count(update, context): await tool_count(update, context, _args(context))
async def cmd_clock(update, context): await tool_clock(update, context)
async def cmd_color(update, context): await tool_color(update, context, _args(context))
async def cmd_hash(update, context): await tool_hash(update, context, _args(context))
async def cmd_uuid(update, context): await tool_uuid(update, context)
async def cmd_base(update, context): await tool_base(update, context, _args(context))
async def cmd_clean(update, context): await tool_clean(update, context, _args(context))
async def cmd_weather(update, context): await tool_weather(update, context, _args(context))
async def cmd_price(update, context): await tool_price(update, context)
async def cmd_news(update, context): await tool_news_menu(update, context)
async def cmd_wiki(update, context): await tool_wiki(update, context, _args(context))
async def cmd_search(update, context): await tool_search(update, context, _args(context))
async def cmd_tr(update, context): await tool_tr(update, context, _args(context))
async def cmd_dict(update, context): await tool_dict(update, context, _args(context))
async def cmd_short(update, context): await tool_short(update, context, _args(context))
async def cmd_qr(update, context): await tool_qr(update, context, _args(context))
async def cmd_fin(update, context): await tool_fin_menu(update, context)
async def cmd_loan(update, context): await tool_loan(update, context, _args(context))
async def cmd_off(update, context): await tool_off(update, context, _args(context))
async def cmd_percent(update, context): await tool_percent(update, context, _args(context))
async def cmd_bmi(update, context): await tool_bmi(update, context, _args(context))
async def cmd_water(update, context): await tool_water(update, context, _args(context))

async def cmd_imagine(update, context):
    a = _args(context)
    if a:
        await image_flow(update, context, a)
    else:
        set_mode(context, "image")
        await update.effective_message.reply_text("🎨 توضیح تصویر را بفرست:", reply_markup=back_kb())

async def cmd_gif(update, context):
    a = _args(context)
    if a:
        await gif_text_flow(update, context, a)
    else:
        set_mode(context, "gif")
        await update.effective_message.reply_text("🎞 توضیح گیف را بفرست:", reply_markup=back_kb())

async def cmd_sticker(update, context):
    a = _args(context)
    if a:
        await sticker_flow(update, context, prompt=a)
    else:
        set_mode(context, "sticker")
        await update.effective_message.reply_text("🎭 توضیح استیکر را بفرست:", reply_markup=back_kb())

async def cmd_quad(update, context):
    a = _args(context)
    if a:
        await quad_flow(update, context, a)
    else:
        set_mode(context, "quad")
        await update.effective_message.reply_text("🧩 توضیح را بفرست:", reply_markup=back_kb())

async def cmd_say(update, context):
    a = _args(context)
    if a:
        await speak_flow(update, context, a)
    else:
        set_mode(context, "say")
        await update.effective_message.reply_text("🔊 متن را بفرست:", reply_markup=back_kb())

async def cmd_gifphoto(update, context):
    set_mode(context, "gifphoto")
    await update.effective_message.reply_text("🖼 عکس را بفرست تا متحرکش کنم.", reply_markup=back_kb())

async def cmd_beast(update, context):
    uid = update.effective_user.id
    cur = int(db.pref(uid, "beast", 0) or 0)
    db.setpref(uid, "beast", 0 if cur else 1)
    await update.effective_message.reply_text(
        "🦁 کیفیت بالا: " + ("خاموش" if cur else "روشن (عکس ۱۲۸۰، گیف ۸ فریم)"), reply_markup=back_kb())

async def cmd_ping(update, context):
    t0 = time.time()
    msg = await update.effective_message.reply_text("🏓 …")
    try:
        await msg.edit_text(f"🏓 پونگ! {int((time.time() - t0) * 1000)}ms | رم {ram_mb():.0f}MB")
    except Exception:
        pass

async def cmd_uptime(update, context):
    await update.effective_message.reply_text("⏱ آپ‌تایم: " + uptime_text())

# ---------------- دستورهای ادمین ----------------
def _admin(f):
    async def w(update, context):
        if not db.is_admin(update.effective_user.id):
            await update.effective_message.reply_text("⛔ فقط ادمین.")
            return
        await f(update, context)
    return w

def _root(f):
    async def w(update, context):
        if update.effective_user.id != ROOT_ADMIN:
            await update.effective_message.reply_text("⛔ فقط ادمین ریشه.")
            return
        await f(update, context)
    return w

@_admin
async def cmd_admin(update, context):
    await update.effective_message.reply_text("🛠 پنل مدیریت:", reply_markup=admin_kb())

@_admin
async def cmd_status(update, context):
    a = context.args or []
    if not a or a[0] not in ("online", "offline"):
        await update.effective_message.reply_text("/status online|offline [یادداشت]"); return
    db.setkv("sup", a[0]); db.setkv("sup_note", " ".join(a[1:]))
    await update.effective_message.reply_text("✅ وضعیت: " + a[0])

@_admin
async def cmd_to(update, context):
    a = context.args or []
    if len(a) < 2:
        await update.effective_message.reply_text("/to id متن"); return
    try:
        await context.bot.send_message(int(norm(a[0])), "📨 پیام پشتیبانی:\n" + " ".join(a[1:]))
        await update.effective_message.reply_text("✅ ارسال شد.")
    except Exception as e:
        await update.effective_message.reply_text("⚠️ " + str(e)[:120])

@_admin
async def cmd_close(update, context):
    a = context.args or []
    if not a:
        await update.effective_message.reply_text("/close id"); return
    await support_close(update, context, int(norm(a[0])))
    await update.effective_message.reply_text("✅ بسته شد.")

@_admin
async def cmd_admin_ban(update, context):
    a = context.args or []
    if not a:
        await update.effective_message.reply_text("/ban id"); return
    uid = int(norm(a[0]))
    if uid == ROOT_ADMIN:
        await update.effective_message.reply_text("⛔ ادمین ریشه قابل بن نیست."); return
    db.x("UPDATE users SET banned=1 WHERE id=?", (uid,)); db.log(uid, "ban", "admin")
    await update.effective_message.reply_text("🚫 بن شد.")

@_admin
async def cmd_admin_unban(update, context):
    a = context.args or []
    if not a:
        await update.effective_message.reply_text("/unban id"); return
    db.x("UPDATE users SET banned=0 WHERE id=?", (int(norm(a[0])),))
    await update.effective_message.reply_text("✅ آزاد شد.")

async def cmd_ban_router(update, context):
    if update.effective_chat.type == "private":
        await cmd_admin_ban(update, context)
    else:
        await gcmd_ban(update, context)

async def cmd_unban_router(update, context):
    if update.effective_chat.type == "private":
        await cmd_admin_unban(update, context)
    else:
        await gcmd_unban(update, context)

@_admin
async def cmd_whois(update, context):
    a = context.args or []
    if not a:
        await update.effective_message.reply_text("/whois id"); return
    r = db.get(int(norm(a[0])))
    await update.effective_message.reply_text(profile_text(r) if r else "یافت نشد.")

@_admin
async def cmd_stats(update, context):
    await update.effective_message.reply_text(stats_text(), reply_markup=admin_kb())

@_admin
async def cmd_grant(update, context):
    a = context.args or []
    if len(a) < 3 or a[0] not in ("coin", "xp"):
        await update.effective_message.reply_text("/grant coin|xp id مقدار"); return
    uid, amt = int(norm(a[1])), int(norm(a[2]))
    col = "coins" if a[0] == "coin" else "xp"
    db.x(f"UPDATE users SET {col}=MAX(0,{col}+?) WHERE id=?", (amt, uid))
    db.log(uid, "coin" if col == "coins" else "xp", f"{amt:+}")
    await update.effective_message.reply_text(f"✅ {amt:+} {col}")

@_root
async def cmd_setadmin(update, context):
    a = context.args or []
    if len(a) < 2 or a[1] not in ("on", "off"):
        await update.effective_message.reply_text("/setadmin id on|off"); return
    uid = int(norm(a[0]))
    if uid == ROOT_ADMIN:
        await update.effective_message.reply_text("ℹ️ ادمین ریشه همیشه ادمین است."); return
    if not db.get(uid):
        await update.effective_message.reply_text("⚠️ کاربر یافت نشد."); return
    db.set_admin(uid, a[1] == "on")
    await update.effective_message.reply_text("✅ دسترسی تغییر کرد.")

@_admin
async def cmd_canned(update, context):
    a = context.args or []
    if not a:
        await update.effective_message.reply_text("/canned add متن | /canned list | /canned del id"); return
    if a[0] == "add":
        db.x("INSERT INTO canned(text) VALUES(?)", (" ".join(a[1:])[:1000],))
        await update.effective_message.reply_text("✅ ثبت شد.")
    elif a[0] == "del" and len(a) > 1:
        db.x("DELETE FROM canned WHERE id=?", (int(norm(a[1])),))
        await update.effective_message.reply_text("🗑 حذف شد.")
    else:
        rows = db.rows("SELECT * FROM canned ORDER BY id DESC LIMIT 20")
        await update.effective_message.reply_text(
            "\n".join(f"#{r['id']} {r['text'][:80]}" for r in rows) or "خالی")

@_admin
async def cmd_quick(update, context):
    a = context.args or []
    if len(a) < 2:
        await update.effective_message.reply_text("/quick uid canned_id"); return
    txt = db.one("SELECT text FROM canned WHERE id=?", (int(norm(a[1])),))
    if not txt:
        await update.effective_message.reply_text("⚠️ یافت نشد."); return
    try:
        await context.bot.send_message(int(norm(a[0])), "📨 پشتیبانی:\n" + txt)
        await update.effective_message.reply_text("✅ ارسال شد.")
    except Exception as e:
        await update.effective_message.reply_text("⚠️ " + str(e)[:120])

@_admin
async def cmd_transcript(update, context):
    a = context.args or []
    if not a:
        await update.effective_message.reply_text("/transcript id"); return
    await support_transcript(update, context, int(norm(a[0])))

@_admin
async def cmd_groups(update, context):
    await update.effective_message.reply_text(groups_list_text(), reply_markup=admin_kb())

async def _send_backup(update, context):
    try:
        with open(DB_PATH, "rb") as f:
            data = f.read()
        if len(data) > 45 * 1024 * 1024:
            await update.effective_message.reply_text("⚠️ دیتابیس بزرگ‌تر از ۴۵MB است.")
            return
        await context.bot.send_document(ROOT_ADMIN, InputFile(data, filename="mafa_backup.db"),
                                        caption=f"💾 بکاپ {now_fa()}")
    except Exception as e:
        await update.effective_message.reply_text("⚠️ بکاپ ناموفق: " + str(e)[:120])

@_root
async def cmd_backup(update, context):
    await _send_backup(update, context)

@_admin
async def cmd_setlimit(update, context):
    a = context.args or []
    if not a or not norm(a[0]).isdigit():
        await update.effective_message.reply_text("/setlimit عدد"); return
    db.setkv("limit", str(max(1, int(norm(a[0])))))
    await update.effective_message.reply_text("✅ سقف روزانه: " + norm(a[0]))

async def cmd_unknown(update, context):
    if update.effective_chat.type == "private":
        await update.effective_message.reply_text("🤔 این دستور را ندارم. /help", reply_markup=back_kb())

# ---------------- ERROR / INIT / MAIN ----------------
async def on_error(update, context):
    logging.exception("ERROR", exc_info=context.error)
    uid = update.effective_user.id if (update and update.effective_user) else 0
    db.log(uid, "error", str(context.error)[:200])
    if update and update.effective_message:
        try:
            await update.effective_message.reply_text("⚠️ یک خطای داخلی رخ داد؛ ثبت شد. ادامه بده.")
        except Exception:
            pass

async def post_init(app):
    global HTTP, BOT_USERNAME_CACHE
    HTTP = httpx.AsyncClient(
        timeout=httpx.Timeout(120.0, connect=20.0),
        limits=httpx.Limits(max_connections=40, max_keepalive_connections=15),
        follow_redirects=True,
        headers={"User-Agent": f"{BOT_NAME}/{BOT_VERSION}"},
    )
    me = await app.bot.get_me()
    BOT_USERNAME_CACHE = me.username or ""
    if not db.get(ROOT_ADMIN):
        db.upsert(type("U", (), {"id": ROOT_ADMIN, "first_name": "ROOT", "username": ""})())
    db.set_admin(ROOT_ADMIN, True)

    private_cmds = [
        BotCommand("start", "منو"), BotCommand("help", "راهنما"),
        BotCommand("imagine", "ساخت عکس"), BotCommand("gif", "ساخت گیف"),
        BotCommand("sticker", "ساخت استیکر"), BotCommand("say", "تبدیل به صدا"),
        BotCommand("games", "بازی‌ها"), BotCommand("tools", "ابزارها"),
        BotCommand("desk", "میز کار"), BotCommand("profile", "پروفایل"),
        BotCommand("daily", "جایزه روزانه"), BotCommand("shop", "فروشگاه"),
        BotCommand("support", "پشتیبانی"), BotCommand("clear", "پاک‌کردن حافظه"),
        BotCommand("cancel", "خروج از حالت"), BotCommand("id", "شناسه"),
        BotCommand("admin", "پنل مدیریت"),
    ]
    group_cmds = [
        BotCommand("panel", "پنل تنظیمات گروه"), BotCommand("ghelp", "راهنمای گروه"),
        BotCommand("rules", "قوانین"), BotCommand("warn", "اخطار"),
        BotCommand("mute", "سکوت"), BotCommand("unmute", "رفع سکوت"),
        BotCommand("kick", "اخراج"), BotCommand("ban", "مسدود"),
        BotCommand("lock", "قفل گروه"), BotCommand("unlock", "بازکردن گروه"),
        BotCommand("antilink", "ضدلینک"), BotCommand("antispam", "ضداسپم"),
        BotCommand("filters", "پاسخ‌های آماده"), BotCommand("report", "گزارش تخلف"),
        BotCommand("gid", "شناسه گروه"),
    ]
    try:
        await app.bot.set_my_commands(private_cmds, scope=BotCommandScopeAllPrivateChats())
        await app.bot.set_my_commands(group_cmds, scope=BotCommandScopeAllGroupChats())
        await app.bot.set_my_commands(private_cmds[:10], scope=BotCommandScopeDefault())
        await app.bot.set_my_description(f"{BOT_NAME_FA} — دستیار هوشمند فارسی: گفتگو، عکس، گیف، بازی، ابزار و مدیریت گروه.")
        await app.bot.set_my_short_description("دستیار هوشمند فارسی 🤖")
    except Exception as e:
        logging.warning("set_commands: %s", e)

    port = int(os.getenv("PORT", "0"))
    if port:
        async def health(rdr, w):
            try:
                await rdr.read(1024)
                body = b"OK"
                w.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\n" + body)
                await w.drain()
            except Exception:
                pass
            finally:
                try:
                    w.close()
                except Exception:
                    pass
        try:
            app.bot_data["health"] = await asyncio.start_server(health, "0.0.0.0", port)
        except Exception as e:
            logging.warning("health server: %s", e)

    app.bot_data["checker"] = app.create_task(checker_loop(app))
    await notify_admin(context=None, text="") if False else None
    try:
        await app.bot.send_message(
            ROOT_ADMIN,
            f"🤖 {BOT_NAME} {BOT_VERSION} روشن شد\n"
            f"🔑 موتور: {'کلید اختصاصی ✅' if AI_API_KEY else 'رایگان 🆓'}\n"
            f"🖼 Pillow: {'✅' if HAS_PIL else '❌'} | 🎬 ffmpeg: {'✅' if ffmpeg_ok() else '❌'}\n"
            f"🧠 رم: {ram_mb():.0f}MB | ⏰ {now_fa()}")
    except Exception:
        pass

async def post_shutdown(app):
    global HTTP
    task = app.bot_data.get("checker")
    if task:
        task.cancel()
    srv = app.bot_data.get("health")
    if srv:
        srv.close()
        try:
            await srv.wait_closed()
        except Exception:
            pass
    if HTTP:
        await HTTP.aclose()
        HTTP = None
    logging.info("shutdown complete")

def main():
    if not TOKEN or ":" not in TOKEN:
        raise SystemExit("⛔ توکن تنظیم نشده (TELEGRAM_BOT_TOKEN).")
    app = (Application.builder()
           .token(TOKEN)
           .concurrent_updates(int(os.getenv("CONCURRENT_UPDATES", "16")))
           .post_init(post_init)
           .post_shutdown(post_shutdown)
           .build())

    CMDS = {
        "start": cmd_start, "help": cmd_help, "menu": cmd_menu, "cancel": cmd_cancel,
        "clear": cmd_clear, "id": cmd_id, "stop": cmd_stop, "support": cmd_support,
        "profile": cmd_profile, "daily": cmd_daily, "top": cmd_top, "shop": cmd_shop,
        "give": cmd_give, "games": cmd_games, "tools": cmd_tools, "desk": cmd_desk,
        "magic": cmd_magic, "note": cmd_note, "notes": cmd_notes, "todo": cmd_todo,
        "todos": cmd_todos, "cost": cmd_cost, "costs": cmd_costs, "habit": cmd_habit,
        "habits": cmd_habits, "remind": cmd_remind, "reminds": cmd_reminds, "capsule": cmd_capsule,
        "fal": cmd_fal, "joke": cmd_joke, "fact": cmd_fact, "quote": cmd_quote,
        "proverb": cmd_proverb, "riddle": cmd_riddle, "emoji": cmd_emoji, "wyr": cmd_wyr,
        "td": cmd_td, "mem": cmd_mem, "chain": cmd_chain, "guess": cmd_guess, "rps": cmd_rps,
        "ttt": cmd_ttt, "hang": cmd_hang, "quiz": cmd_quiz, "mathg": cmd_mathg, "rpg": cmd_rpg,
        "rpgbuy": cmd_rpgbuy, "story": cmd_story, "calc": cmd_calc, "unit": cmd_unit,
        "dateconv": cmd_dateconv, "age": cmd_age, "pass": cmd_pass, "encode": cmd_encode,
        "decode": cmd_decode, "num2fa": cmd_num2fa, "count": cmd_count, "clock": cmd_clock,
        "color": cmd_color, "hash": cmd_hash, "uuid": cmd_uuid, "base": cmd_base,
        "clean": cmd_clean, "weather": cmd_weather, "price": cmd_price, "news": cmd_news,
        "wiki": cmd_wiki, "search": cmd_search, "tr": cmd_tr, "dict": cmd_dict,
        "short": cmd_short, "qr": cmd_qr, "fin": cmd_fin, "loan": cmd_loan, "off": cmd_off,
        "percent": cmd_percent, "bmi": cmd_bmi, "water": cmd_water, "imagine": cmd_imagine,
        "gif": cmd_gif, "gifphoto": cmd_gifphoto, "sticker": cmd_sticker, "quad": cmd_quad,
        "say": cmd_say, "beast": cmd_beast, "ping": cmd_ping, "uptime": cmd_uptime,
        # ادمین
        "admin": cmd_admin, "status": cmd_status, "to": cmd_to, "close": cmd_close,
        "whois": cmd_whois, "stats": cmd_stats, "grant": cmd_grant, "setadmin": cmd_setadmin,
        "canned": cmd_canned, "quick": cmd_quick, "transcript": cmd_transcript,
        "groups": cmd_groups, "backup": cmd_backup, "setlimit": cmd_setlimit,
        # گروه/کانال (قسمت ۴)
        "rules": cmd_rules, "ghelp": gcmd_help, "gid": gcmd_gid, "panel": gcmd_panel,
        "setrules": gcmd_setrules, "setwelcome": gcmd_setwelcome, "warn": gcmd_warn,
        "unwarn": gcmd_unwarn, "warns": gcmd_warns, "mute": gcmd_mute, "unmute": gcmd_unmute,
        "kick": gcmd_kick, "ban": cmd_ban_router, "unban": cmd_unban_router,
        "lock": gcmd_lock, "unlock": gcmd_unlock, "antilink": gcmd_antilink,
        "antispam": gcmd_antispam, "filter": gcmd_filter, "filters": gcmd_filters,
        "badword": gcmd_badword, "forcejoin": gcmd_forcejoin, "channel": gcmd_channel,
        "sig": gcmd_sig, "sigtext": gcmd_sigtext, "post": gcmd_post,
        "postphoto": gcmd_postphoto, "del": gcmd_del, "purge": gcmd_purge,
        "pin": gcmd_pin, "unpin": gcmd_unpin, "report": gcmd_report,
    }
    for name, fn in CMDS.items():
        app.add_handler(CommandHandler(name, fn))

    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(ChatMemberHandler(on_my_member, ChatMemberHandler.MY_CHAT_MEMBER))
    app.add_handler(ChatMemberHandler(on_group_member, ChatMemberHandler.CHAT_MEMBER))
    app.add_handler(MessageHandler(filters.ChatType.CHANNEL, on_channel_post))
    app.add_handler(MessageHandler(filters.ChatType.GROUPS & filters.StatusUpdate.ALL, on_group_message))
    app.add_handler(MessageHandler(filters.ChatType.GROUPS & ~filters.COMMAND, on_group_message))
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & ~filters.COMMAND, on_message))
    app.add_handler(MessageHandler(filters.COMMAND, cmd_unknown))
    app.add_error_handler(on_error)

    logging.info("🚀 %s %s starting…", BOT_NAME, BOT_VERSION)
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)

if __name__ == "__main__":
    main()
