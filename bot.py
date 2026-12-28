# -*- coding: utf-8 -*-
"""
MAFA BOT — ULTRA SINGLE FILE (نسخه ۵ قسمتی)
قسمت ۱/۵: هسته / تنظیمات / دیتابیس / کش رسانه روی دیسک / ابزار پایه

نصب پیش‌نیازها:
pip install -U "python-telegram-bot>=21.6" "httpx>=0.27" "Pillow>=10.4" "edge-tts>=7.3.0"

- بدون هیچ سهمیه/کول‌داون داخلی (نامحدود)
- بهینه برای رم ۱۲۸MB: رسانه روی دیسک، همزمانی کم، پاکسازی خودکار
قسمت‌های ۲ تا ۵ را به ترتیب پایین همین فایل پیست کن. تا قسمت ۵ اجرا نکن.
"""
import os
import re
import io
import gc
import json
import time
import math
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
import urllib.parse as up
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta, date

import httpx
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    BotCommand,
    InputFile,
    InputMediaPhoto,
    LinkPreviewOptions,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ChatMemberHandler,
    ContextTypes,
    filters,
)
from telegram.error import Forbidden, RetryAfter, BadRequest, TelegramError

try:
    from PIL import Image, ImageEnhance, ImageSequence
    HAS_PIL = True
except Exception:
    HAS_PIL = False

# ============================================================
# CONFIG
# ============================================================
BOT_NAME = os.getenv("BOT_NAME", "MAFA BOT")
BOT_VERSION = "ULTRA-5"
BOT_USERNAME_CACHE = ""

TOKEN = os.getenv(
    "TELEGRAM_BOT_TOKEN",
    "9148164338:AAEBZS7ysGiMnl5v6LtXgeeU5TnQ4Nf7SDs",
)
ADMIN_ID = int(os.getenv("ADMIN_ID", "8356098018"))
# آیدی/یوزرنیم ادمین به کاربر عادی نمایش داده نمی‌شود.
ADMIN_PUBLIC = ""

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

# ---- بدون محدودیت داخلی ----
DAILY_LIMIT = int(os.getenv("DAILY_LIMIT", "0"))          # 0 = نامحدود
COOLDOWN_SECONDS = float(os.getenv("COOLDOWN_SECONDS", "0"))  # 0 = بدون مکث

# ---- بهینه رم ۱۲۸MB ----
MAX_CONCURRENCY = int(os.getenv("MAX_CONCURRENCY", "3"))
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "25"))
HISTORY_LIMIT = int(os.getenv("HISTORY_LIMIT", "12"))
MSG_KEEP = int(os.getenv("MSG_KEEP", "30"))       # پیام‌های ذخیره‌شده per کاربر
EVENT_KEEP = 600                                  # سقف رویدادهای لاگ

# ---- فکر کردن قبل از جواب (قسمت ۲ استفاده می‌کند) ----
THINK_DEFAULT = int(os.getenv("THINK_DEFAULT", "1"))
AI_RETRIES = int(os.getenv("AI_RETRIES", "3"))

# ---- موتور صدا (قسمت ۲) ----
TTS_VOICE_FA = os.getenv("TTS_VOICE_FA", "fa-IR-DilaraNeural")
TTS_VOICE_EN = os.getenv("TTS_VOICE_EN", "en-US-AriaNeural")
TTS_MAX_CHARS = int(os.getenv("TTS_MAX_CHARS", "4500"))
TTS_CHUNK = int(os.getenv("TTS_CHUNK", "1400"))

# ---- کش رسانه روی دیسک (به‌جای RAM) ----
MEDIA_DIR = os.getenv("MEDIA_DIR", "mafa_cache")
MEDIA_MAX_MB = int(os.getenv("MEDIA_MAX_MB", "35"))   # سقف کل کش روی دیسک
MEDIA_TTL = int(os.getenv("MEDIA_TTL", "1800"))       # ثانیه؛ بعدش پاک می‌شود
os.makedirs(MEDIA_DIR, exist_ok=True)

TEHRAN = timezone(timedelta(hours=3, minutes=30))
START_TS = time.time()
SEM = asyncio.Semaphore(MAX_CONCURRENCY)
HTTP: httpx.AsyncClient | None = None
HTTP_TIMEOUT = httpx.Timeout(120.0, connect=20.0)
HTTP_LIMITS = httpx.Limits(max_connections=12, max_keepalive_connections=6, keepalive_expiry=30)
LP_OFF = LinkPreviewOptions(is_disabled=True)

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.WARNING)

# ============================================================
# TIME / CALENDAR
# ============================================================
def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")

def to_jalali(gy: int, gm: int, gd: int):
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

def j2g(jy: int, jm: int, jd: int):
    jy += 1595
    days = (
        -355668
        + 365 * jy
        + (jy // 33) * 8
        + (((jy % 33) + 3) // 4)
        + jd
        + ((jm - 1) * 31 if jm < 7 else (jm - 7) * 30 + 186)
    )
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

def g2jd(y: int, m: int, d: int) -> int:
    a = (14 - m) // 12
    y2 = y + 4800 - a
    m2 = m + 12 * a - 3
    return d + (153 * m2 + 2) // 5 + 365 * y2 + y2 // 4 - y2 // 100 + y2 // 400 - 32045

def g2i(y: int, m: int, d: int):
    # تقویم قمری قراردادی/تقریبی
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

def now_fa() -> str:
    n = datetime.now(TEHRAN)
    jy, jm, jd = to_jalali(n.year, n.month, n.day)
    return f"{jy}/{jm:02d}/{jd:02d} {n.hour:02d}:{n.minute:02d}"

def fa_time(iso: str) -> str:
    try:
        d = datetime.fromisoformat(iso).astimezone(TEHRAN)
        jy, jm, jd = to_jalali(d.year, d.month, d.day)
        return f"{jy}/{jm:02d}/{jd:02d} {d.hour:02d}:{d.minute:02d}"
    except Exception:
        return iso or "-"

FA_DIG = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

def norm(t: str) -> str:
    return (t or "").translate(FA_DIG)

def is_fa(t: str) -> bool:
    return bool(re.search(r"[\u0600-\u06FF]", t or ""))

def uptime_text() -> str:
    s = int(time.time() - START_TS)
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{d}روز {h}ساعت {m}دقیقه"

def gc_now():
    try:
        gc.collect()
    except Exception:
        pass

# ============================================================
# DATABASE
# ============================================================
class DB:
    def __init__(self, path: str):
        self.c = sqlite3.connect(path, check_same_thread=False)
        self.c.row_factory = sqlite3.Row
        self.c.executescript(
            """
            CREATE TABLE IF NOT EXISTS users(
                id INTEGER PRIMARY KEY,
                name TEXT,
                username TEXT,
                joined TEXT,
                last_seen TEXT,
                blocked INTEGER DEFAULT 0,
                banned INTEGER DEFAULT 0,
                is_admin INTEGER DEFAULT 0,
                xp INTEGER DEFAULT 0,
                coins INTEGER DEFAULT 80,
                streak INTEGER DEFAULT 0,
                last_day TEXT DEFAULT '',
                msgs INTEGER DEFAULT 0,
                day TEXT DEFAULT '',
                day_count INTEGER DEFAULT 0,
                prefs TEXT DEFAULT '{}',
                refs INTEGER DEFAULT 0,
                ref_by INTEGER DEFAULT 0,
                badges TEXT DEFAULT '',
                title TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS events(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT, uid INTEGER, kind TEXT, info TEXT
            );
            CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS msgs(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid INTEGER, role TEXT, content TEXT, ts TEXT
            );
            CREATE INDEX IF NOT EXISTS ix_msgs ON msgs(uid, id);
            CREATE TABLE IF NOT EXISTS tickets(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid INTEGER, opened TEXT, last TEXT,
                status TEXT DEFAULT 'open',
                cat TEXT DEFAULT 'عمومی',
                rating INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS rmap(mid INTEGER PRIMARY KEY, uid INTEGER, tid INTEGER);
            CREATE TABLE IF NOT EXISTS tmsgs(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tid INTEGER, uid INTEGER, role TEXT, text TEXT, ts TEXT
            );
            CREATE TABLE IF NOT EXISTS notes(
                id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, text TEXT, ts TEXT
            );
            CREATE TABLE IF NOT EXISTS todos(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid INTEGER, text TEXT, done INTEGER DEFAULT 0, ts TEXT
            );
            CREATE TABLE IF NOT EXISTS costs(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid INTEGER, amount REAL, cat TEXT, ts TEXT
            );
            CREATE TABLE IF NOT EXISTS habits(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid INTEGER, name TEXT, streak INTEGER DEFAULT 0, last TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS reminders(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid INTEGER, due REAL, text TEXT, kind TEXT DEFAULT 'remind'
            );
            CREATE TABLE IF NOT EXISTS games(
                uid INTEGER, type TEXT, data TEXT, ts TEXT,
                PRIMARY KEY(uid, type)
            );
            CREATE TABLE IF NOT EXISTS canned(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT);
            CREATE TABLE IF NOT EXISTS media_cache(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid INTEGER, kind TEXT, prompt TEXT, ts TEXT
            );
            CREATE INDEX IF NOT EXISTS ix_rem_due ON reminders(due);
            CREATE INDEX IF NOT EXISTS ix_tickets_uid ON tickets(uid, status);
            CREATE INDEX IF NOT EXISTS ix_tmsgs_tid ON tmsgs(tid);
            CREATE INDEX IF NOT EXISTS ix_notes_uid ON notes(uid);
            CREATE INDEX IF NOT EXISTS ix_todos_uid ON todos(uid, done);
            CREATE INDEX IF NOT EXISTS ix_costs_uid ON costs(uid);
            CREATE INDEX IF NOT EXISTS ix_habits_uid ON habits(uid);
            """
        )
        self.c.execute("PRAGMA journal_mode=WAL")
        self.c.execute("PRAGMA synchronous=NORMAL")
        self.c.execute("PRAGMA cache_size=-2000")  # حداکثر ~2MB کش صفحه
        self.commit()

    def commit(self):
        self.c.commit()

    def x(self, q, a=()):
        self.c.execute(q, a)
        self.c.commit()

    def one(self, q, a=()):
        r = self.c.execute(q, a).fetchone()
        return r[0] if r else None

    def rows(self, q, a=()):
        return [dict(r) for r in self.c.execute(q, a).fetchall()]

    def upsert(self, u):
        old = self.one("SELECT id FROM users WHERE id=?", (u.id,))
        t = now_iso()
        if old is None:
            self.x(
                "INSERT INTO users(id,name,username,joined,last_seen) VALUES(?,?,?,?,?)",
                (u.id, u.first_name or "", u.username or "", t, t),
            )
            return True
        self.x(
            "UPDATE users SET name=?,username=?,last_seen=? WHERE id=?",
            (u.first_name or "", u.username or "", t, u.id),
        )
        return False

    def touch(self, uid):
        self.x("UPDATE users SET last_seen=?,msgs=msgs+1 WHERE id=?", (now_iso(), uid))

    def get(self, uid):
        r = self.c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        return dict(r) if r else None

    def set_admin(self, uid, val=True):
        self.x("UPDATE users SET is_admin=? WHERE id=?", (1 if val else 0, uid))

    def is_admin(self, uid):
        if uid == ADMIN_ID:
            return True
        r = self.get(uid)
        return bool(r and r["is_admin"])

    def admins(self):
        return [r["id"] for r in self.rows("SELECT id FROM users WHERE is_admin=1")]

    def kv(self, k, d=""):
        v = self.one("SELECT value FROM kv WHERE key=?", (k,))
        return v if v is not None else d

    def setkv(self, k, v):
        self.x("INSERT OR REPLACE INTO kv(key,value) VALUES(?,?)", (k, str(v)))

    def bump(self, k):
        self.setkv(k, int(self.kv(k, "0")) + 1)

    def log(self, uid, kind, info=""):
        self.x(
            "INSERT INTO events(ts,uid,kind,info) VALUES(?,?,?,?)",
            (now_iso(), uid, kind, str(info)[:300]),
        )
        # جلوگیری از رشد بی‌نهایت لاگ (رم/دیسک)
        self.x("DELETE FROM events WHERE id < COALESCE((SELECT MAX(id) FROM events),0) - ?", (EVENT_KEEP,))

    def events(self, n=20):
        return self.rows("SELECT * FROM events ORDER BY id DESC LIMIT ?", (n,))

    def pref(self, uid, k, d=None):
        try:
            return json.loads(self.get(uid)["prefs"]).get(k, d)
        except Exception:
            return d

    def setpref(self, uid, k, v):
        r = self.get(uid)
        if not r:
            return
        p = json.loads(r["prefs"] or "{}")
        p[k] = v
        self.x("UPDATE users SET prefs=? WHERE id=?", (json.dumps(p, ensure_ascii=False), uid))

    def charge(self, uid):
        # فقط شمارش آماری؛ هیچ محدودیتی اعمال نمی‌شود (DAILY_LIMIT=0)
        r = self.get(uid)
        t = today()
        if r["day"] != t:
            self.x("UPDATE users SET day=?,day_count=1 WHERE id=?", (t, uid))
            return 1
        self.x("UPDATE users SET day_count=day_count+1 WHERE id=?", (uid,))
        return r["day_count"] + 1

    def add_msg(self, uid, role, content):
        self.x(
            "INSERT INTO msgs(uid,role,content,ts) VALUES(?,?,?,?)",
            (uid, role, content[:6000], now_iso()),
        )
        self.x(
            "DELETE FROM msgs WHERE uid=? AND id NOT IN "
            "(SELECT id FROM msgs WHERE uid=? ORDER BY id DESC LIMIT ?)",
            (uid, uid, MSG_KEEP),
        )

    def history(self, uid, n=12):
        r = self.rows(
            "SELECT role,content FROM msgs WHERE uid=? ORDER BY id DESC LIMIT ?",
            (uid, n),
        )
        r.reverse()
        return r

    def clear_history(self, uid):
        self.x("DELETE FROM msgs WHERE uid=?", (uid,))

    def game(self, uid, typ):
        r = self.one("SELECT data FROM games WHERE uid=? AND type=?", (uid, typ))
        return json.loads(r) if r else None

    def setgame(self, uid, typ, data):
        self.x(
            "INSERT OR REPLACE INTO games(uid,type,data,ts) VALUES(?,?,?,?)",
            (uid, typ, json.dumps(data, ensure_ascii=False), now_iso()),
        )

    def delgame(self, uid, typ):
        self.x("DELETE FROM games WHERE uid=? AND type=?", (uid, typ))

    def ticket_open(self, uid, cat="عمومی"):
        t = now_iso()
        self.x(
            "INSERT INTO tickets(uid,opened,last,cat,status) VALUES(?,?,?,?,'open')",
            (uid, t, t, cat),
        )
        return self.one("SELECT last_insert_rowid()")

    def ticket_touch(self, tid):
        self.x("UPDATE tickets SET last=? WHERE id=?", (now_iso(), tid))

    def ticket_close(self, tid):
        self.x("UPDATE tickets SET status='closed' WHERE id=?", (tid,))

    def ticket_latest(self, uid):
        return self.one(
            "SELECT id FROM tickets WHERE uid=? AND status='open' ORDER BY id DESC LIMIT 1",
            (uid,),
        )

    def map_reply(self, mid, uid, tid):
        self.x("INSERT OR REPLACE INTO rmap(mid,uid,tid) VALUES(?,?,?)", (mid, uid, tid))

    def get_map(self, mid):
        r = self.c.execute("SELECT uid,tid FROM rmap WHERE mid=?", (mid,)).fetchone()
        return dict(r) if r else None


db = DB(DB_PATH)

# ============================================================
# ECONOMY / PROFILE
# ============================================================
TITLES = [
    "تازه‌وارد 🌱",
    "کنجکاو 👀",
    "فعال ⚡",
    "حرفه‌ای 🔥",
    "استاد 🧠",
    "افسانه 👑",
    "خدای ربات 🌌",
]

def lvl(xp):
    return min(90, int((max(0, xp) / 40) ** 0.5) + 1)

def title_of(xp):
    return TITLES[min(len(TITLES) - 1, lvl(xp) // 10)]

def bar(cur, mx, n=10):
    f = max(0, min(n, int(cur / max(mx, 1) * n)))
    return "▰" * f + "▱" * (n - f)

async def award(context, uid, xp=0, coins=0):
    r = db.get(uid)
    if not r:
        return
    old = lvl(r["xp"])
    db.x("UPDATE users SET xp=xp+?,coins=coins+? WHERE id=?", (xp, coins, uid))
    new = lvl(r["xp"] + xp)
    if new > old:
        try:
            await context.bot.send_message(
                uid,
                f"🎉 سطح بالا رفت!\nسطح {new} — {title_of(r['xp'] + xp)}",
            )
        except Exception:
            pass

def badges_of(r):
    b = []
    if r["msgs"] >= 1:
        b.append("🌱 شروع")
    if r["msgs"] >= 100:
        b.append("💬 صدتایی")
    if r["msgs"] >= 1000:
        b.append("🗣 هزارتایی")
    if r["streak"] >= 7:
        b.append("🔥 هفته‌آتش")
    if r["streak"] >= 30:
        b.append("🌋 ماه‌آتش")
    if r["coins"] >= 1000:
        b.append("💰 پولدار")
    if r["refs"] >= 5:
        b.append("🤝 معرف")
    if r["xp"] >= 2000:
        b.append("🧠 نابغه")
    if "🥇" in (r["badges"] or ""):
        b.append("🥇 طلایی")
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
    if st in (7, 30, 100):
        db.x("UPDATE users SET coins=coins+? WHERE id=?", (st * 5, uid))

def profile_text(r):
    nx = (lvl(r["xp"])) ** 2 * 40
    return (
        f"╭━━━ 🪪 پروفایل {BOT_NAME} ━━━╮\n"
        f"┃ 👤 {r['name']} {'@' + r['username'] if r['username'] else ''}\n"
        f"┃ 🏷 {r['title'] or title_of(r['xp'])}\n"
        f"┃ 🧠 سطح {lvl(r['xp'])} | XP {r['xp']}\n"
        f"┃ {bar(r['xp'], nx)}\n"
        f"┃ 💰 سکه: {r['coins']} | 🔥 استریک: {r['streak']} روز\n"
        f"┃ 📨 پیام‌ها: {r['msgs']} | 🤝 رفرال: {r['refs']}\n"
        f"┃ 🎖 مدال‌ها: {' '.join(badges_of(r))}\n"
        f"┃ 📅 عضویت: {fa_time(r['joined'])}\n"
        f"╰━━━━━━━━━━━━━━━━━━╯"
    )

# ============================================================
# BASE HELPERS
# ============================================================
def kb(rows):
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(t, callback_data=d) for t, d in row] for row in rows]
    )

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
        [("📖 راهنما", "m:help")],
    ]
    if db.is_admin(uid):
        rows.append([("🛠 پنل مدیریت", "m:admin")])
    return kb(rows)

def support_kb():
    return kb([[("🔚 پایان گفت‌وگو", "sup:close")], [("🔙 منو", "m:main")]])

def offer_support_kb():
    return kb([[("🆘 ارسال به پشتیبانی", "ask:sup")], [("🔙 منو", "m:main")]])

def split_text(t, n=3800):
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
    return out or ["…"]

async def send_long(message, text, reply_markup=None):
    parts = split_text(text)
    for i, p in enumerate(parts):
        mk = reply_markup if i == len(parts) - 1 else None
        try:
            await message.reply_text(p, parse_mode="Markdown", reply_markup=mk, link_preview_options=LP_OFF)
        except BadRequest:
            try:
                await message.reply_text(p, reply_markup=mk, link_preview_options=LP_OFF)
            except RetryAfter as e:
                await asyncio.sleep(e.retry_after + 1)
                await message.reply_text(p, reply_markup=mk, link_preview_options=LP_OFF)
        except RetryAfter as e:
            await asyncio.sleep(e.retry_after + 1)
            try:
                await message.reply_text(p, reply_markup=mk, link_preview_options=LP_OFF)
            except Exception:
                pass

async def safe_edit(q, text, reply_markup=None):
    """ادیت امن: اگر پیام عکس/غیرمتنی باشد کرش نمی‌کند و پیام جدید می‌فرستد."""
    try:
        await q.edit_message_text(text, reply_markup=reply_markup, link_preview_options=LP_OFF)
        return
    except BadRequest as e:
        if "not modified" in str(e).lower():
            return
    except Exception:
        pass
    try:
        await q.message.reply_text(text, reply_markup=reply_markup, link_preview_options=LP_OFF)
    except Exception:
        pass

async def safe_delete(msg):
    try:
        await msg.delete()
    except Exception:
        pass

async def notify_admin(context, text):
    try:
        await context.bot.send_message(ADMIN_ID, text)
    except Exception:
        pass

def user_lock(context, uid):
    locks = context.bot_data.setdefault("locks", {})
    if uid not in locks:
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

async def ffmpeg_convert(data: bytes, in_ext: str, out_ext: str, args: list, timeout=150):
    if not ffmpeg_ok():
        raise RuntimeError("ffmpeg نصب نیست")
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, f"in.{in_ext}")
        dst = os.path.join(td, f"out.{out_ext}")
        with open(src, "wb") as f:
            f.write(data)
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-threads", "1", "-i", src] + args + [dst]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            _, err = await asyncio.wait_for(proc.communicate(), timeout)
        except asyncio.TimeoutError:
            try:
                proc.kill()
                await proc.wait()
            except Exception:
                pass
            raise RuntimeError("زمان پردازش رسانه تمام شد")
        if proc.returncode != 0 or not os.path.exists(dst):
            raise RuntimeError(err.decode(errors="ignore")[-300:])
        with open(dst, "rb") as f:
            return f.read()

async def tg_bytes(file, max_mb=None):
    max_mb = max_mb or MAX_FILE_MB
    if file.file_size and file.file_size > max_mb * 1024 * 1024:
        raise RuntimeError(f"فایل بزرگ‌تر از {max_mb}MB است")
    return bytes(await file.download_as_bytearray())

# ============================================================
# MEDIA DISK CACHE  (رم را نجات می‌دهد: عکس/GIF روی دیسک، نه RAM)
# ============================================================
def cleanup_media():
    """پاکسازی فایل‌های قدیمی + نگه‌داشتن سقف کل کش."""
    try:
        now = time.time()
        items = []
        total = 0
        for name in os.listdir(MEDIA_DIR):
            p = os.path.join(MEDIA_DIR, name)
            try:
                st = os.stat(p)
            except OSError:
                continue
            if now - st.st_mtime > MEDIA_TTL:
                try:
                    os.remove(p)
                except OSError:
                    pass
                continue
            items.append((st.st_mtime, p, st.st_size))
            total += st.st_size
        cap = MEDIA_MAX_MB * 1024 * 1024
        if total > cap:
            for mt, p, sz in sorted(items):
                try:
                    os.remove(p)
                    total -= sz
                except OSError:
                    pass
                if total <= cap * 0.8:
                    break
    except Exception:
        pass

def save_media(context, uid, name, data: bytes):
    """ذخیره رسانه روی دیسک؛ فقط کلید کوچک در user_data می‌ماند."""
    drop_media(context, name)
    cleanup_media()
    key = f"{uid}_{name}_{secrets.token_hex(6)}"
    path = os.path.join(MEDIA_DIR, key)
    with open(path, "wb") as f:
        f.write(data)
    context.user_data[name + "_key"] = key

def load_media(context, name):
    key = context.user_data.get(name + "_key")
    if not key:
        return None
    p = os.path.join(MEDIA_DIR, os.path.basename(key))
    try:
        if os.path.exists(p):
            with open(p, "rb") as f:
                return f.read()
    except Exception:
        return None
    return None

def drop_media(context, name):
    key = context.user_data.pop(name + "_key", None)
    if key:
        try:
            os.remove(os.path.join(MEDIA_DIR, os.path.basename(key)))
        except OSError:
            pass

# ============================================================
# WELCOME / HELP
# ============================================================
WELCOME_DEFAULT = (
    f"🤖 به {BOT_NAME} خوش آمدی!\n"
    "من فقط یک چت‌بات ساده نیستم:\n"
    "💬 جواب هوشمند\n"
    "🎨 ساخت عکس\n"
    "🎞 ساخت GIF واقعی\n"
    "🎭 استیکر\n"
    "🎮 بازی و اقتصاد\n"
    "🧰 ابزارهای کاربردی\n"
    "🆘 پشتیبانی مستقیم\n"
    "هر چی می‌خواهی بگو یا از منو انتخاب کن 👇"
)

HELP_SHORT = (
    "📖 راهنما:\n"
    "/start منو\n"
    "/support پشتیبانی\n"
    "/clear پاک‌کردن حافظه\n"
    "/profile پروفایل\n"
    "/daily جایزه روزانه\n"
    "/imagine توضیح — ساخت عکس\n"
    "/gif توضیح — ساخت GIF\n"
    "/tools ابزارها\n"
    "/games بازی‌ها\n"
    "/id شناسه تو\n"
    "نکته: لازم نیست دستور بلد باشی؛ فقط حرف بزن."
)

# ============================================================
# پایان قسمت ۱ — قسمت ۲ (موتور هوش + فکرکردن / عکس / GIF / استیکر / صدای حرفه‌ای)
# را دقیقاً زیر این خط پیست کن.
# ============================================================# ============================================================
# PART 2 — AI / IMAGE / GIF / STICKER / VOICE ENGINE  (قسمت ۲/۵)
# ============================================================
PERSONAS = {
    "default": ("🤖 پیش‌فرض", "دستیار دقیق، کامل و چندزبانه فارسی‌زبان."),
    "friendly": ("😄 رفیق", "رفیق صمیمی، خودمونی، گرم و شوخ."),
    "formal": ("🎩 رسمی", "بسیار رسمی و اداری، بدون شوخی."),
    "poet": ("🌹 شاعر", "ادبی و شعرگونه پاسخ بده، گاهی بیت بیاور."),
    "teacher": ("🧑‍🏫 معلم", "قدم‌به‌قدم با مثال آموزش بده و آخر سؤال کنترل بپرس."),
    "philosopher": ("🦉 فیلسوف", "عمیق، تحلیلی و با پرسش‌های فکری."),
    "coach": ("💪 مربی", "انگیزشی و عمل‌گرا؛ برنامه عملی بده."),
    "hacker": ("🛡 هکر اخلاقی", "متخصص امنیت فقط با اهداف آموزشی و دفاعی."),
    "kid": ("🧒 کودک", "ساده، شاد و امن برای بچه‌ها."),
    "comedian": ("🎭 کمدین", "طنزپرداز ولی جواب درست و مفید بده."),
    "coder": ("💻 مهندس ارشد", "کد کامل، اجراپذیر، تمیز و حرفه‌ای بنویس."),
    "doctor": ("🩺 مشاور سلامت", "اطلاعات عمومی سلامت بده؛ جایگزین پزشک نیستی، بگو."),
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
    "dream": ("🌙 تعبیر خواب", "تعبیر نمادین و سرگرم‌کننده بده؛ قطعی نیست، بگو."),
}

IMG_STYLES = {
    "real": ("🎬 واقع‌گرایانه", "photorealistic, cinematic lighting, ultra detailed, 8k"),
    "anime": ("🌸 انیمه", "anime style, vibrant colors, studio quality"),
    "3d": ("🧊 سه‌بعدی", "3d render, octane render, high detail, studio lighting"),
    "logo": ("🏷 لوگو", "minimal vector logo, flat design, clean, professional branding"),
    "poster": ("🖼 پوستر", "movie poster style, dramatic composition, typography space"),
    "wall": ("📱 والپیپر", "wallpaper, aesthetic, high resolution, beautiful composition"),
    "cyber": ("🌃 سایبرپانک", "cyberpunk, neon lights, futuristic, blade runner mood"),
    "pixel": ("👾 پیکسل", "pixel art, retro game style, 16bit"),
    "oil": ("🎨 نقاشی", "oil painting, classical art, brush strokes, masterpiece"),
    "fantasy": ("🐉 فانتزی", "epic fantasy art, magical, detailed, concept art"),
}

def _http():
    if HTTP is None:
        raise RuntimeError("HTTP هنوز راه‌اندازی نشده")
    return HTTP

# ---------------- قوانین فهم و تحلیل ----------------
BASE_RULES = (
    "قوانین پاسخ:\n"
    "- به زبان خود کاربر جواب بده (فارسی→فارسی روان، انگلیسی→انگلیسی).\n"
    "- بدون حاشیه، تکرار و حرف اضافه؛ مستقیم برو سر اصل مطلب ولی کامل.\n"
    "- سؤال کوتاه→جواب کوتاه و دقیق؛ سؤال تحلیلی→جواب ساخت‌دار (تیتر/مرحله/مثال).\n"
    "- کد را در بلوک کد مارک‌داون با نام زبان بگذار؛ کد کامل و اجراپذیر.\n"
    "- واقعیت‌سنجی: چیزی را که مطمئن نیستی نساز؛ صادقانه بگو «مطمئن نیستم» و بهترین تخمین را با ذکر عدم قطعیت بده.\n"
    "- لینک/عدد/نقل‌قول جعلی ممنوع.\n"
    "- اصطلاحات عامیانه، فینگلیش و غلط تایپی کاربر را درست تفسیر کن.\n"
    "- اگر درخواست چند برداشت دارد: محتمل‌ترین را بگیر، فرضت را یک خط بگو و کامل جواب بده؛ فقط اگر واقعاً نمی‌شود حدس زد یک سؤال کوتاه بپرس.\n"
    "- هیچ‌وقت نگو «به عنوان هوش مصنوعی...»؛ مثل یک متخصص واقعی جواب بده."
)

THINK_RULES = (
    "روش کار درونی (هرگز مراحل فکر را چاپ نکن، فقط پاسخ نهایی تمیز):\n"
    "۱) اول دقیق بفهم کاربر چه می‌خواهد: هدف واقعی، سطح دانش، لحن، زمینه گفت‌وگو.\n"
    "۲) مسئله را گام‌به‌گام در ذهن تحلیل کن؛ منطق/ریاضی/کد را مرحله‌به‌مرحله بررسی و بازبینی کن.\n"
    "۳) دام‌ها و اشتباهات رایج را چک کن؛ اگر جوابت تناقض دارد اصلاحش کن.\n"
    "۴) بهترین ساختار پاسخ را انتخاب کن و فقط پاسخ نهایی کامل و دقیق را بنویس."
)

DEEP_ANALYST = (
    "تو تحلیلگر ارشد هستی. سؤال کاربر را کالبدشکافی کن: هدف واقعی، نکات کلیدی، "
    "دام‌ها و اشتباهات رایج، بهترین ساختار پاسخ نهایی. حداکثر ۸ خط فارسی. "
    "پاسخ نهایی نده؛ فقط نقشه تحلیل را بده."
)

def _clean_ai_text(t):
    t = (t or "").strip()
    t = re.sub(r"\n-{3,}\n[\s\S]*?(pollinations|sponsor|advert)[\s\S]*$", "", t, flags=re.I)
    t = re.sub(r"(?im)^.*(?:support\s+pollinations|pollinations\.ai\s+is\s+supported).*$\n?", "", t)
    return t.strip()

async def _status(w, txt):
    if w is None:
        return
    try:
        await w.edit_text(txt)
    except Exception:
        pass

# ---------------- AI TEXT ----------------
async def ai_raw(msgs, max_tokens=1400, model=None, temperature=0.7):
    """موتور هوش: کلید اختصاصی → رایگان چندمدلی → GET؛ با ریترای ضد۴۲۹."""
    h = _http()
    last_err = None
    if AI_API_KEY:
        payload = {
            "model": model or AI_MODEL,
            "messages": msgs,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        for attempt in range(AI_RETRIES):
            try:
                async with SEM:
                    r = await h.post(
                        AI_BASE_URL + "/chat/completions",
                        headers={"Authorization": "Bearer " + AI_API_KEY},
                        json=payload,
                        timeout=120,
                    )
                if r.status_code == 400 and "max_tokens" in r.text and "max_completion_tokens" not in payload:
                    payload["max_completion_tokens"] = payload.pop("max_tokens")
                    continue
                if r.status_code == 200:
                    j = r.json()
                    out = (j["choices"][0]["message"].get("content") or "").strip()
                    if out:
                        db.bump("ai_calls")
                        return _clean_ai_text(out)
                    last_err = RuntimeError("پاسخ خالی")
                elif r.status_code in (429, 500, 502, 503, 504):
                    last_err = RuntimeError(f"api {r.status_code}")
                    await asyncio.sleep(min(20, 2 ** attempt + random.random()))
                    continue
                else:
                    last_err = RuntimeError(f"api {r.status_code}")
                    break
            except Exception as e:
                last_err = e
                await asyncio.sleep(1 + attempt)
    # ---- موتور رایگان بدون کلید: چند مدل + ریترای ----
    for model_name in ("openai", "mistral"):
        for attempt in range(AI_RETRIES):
            try:
                async with SEM:
                    r = await h.post(
                        POLL_TEXT,
                        json={"messages": msgs, "model": model_name},
                        timeout=150,
                    )
                if r.status_code == 200:
                    txt = r.text.strip()
                    out = ""
                    try:
                        j = r.json()
                        if isinstance(j, dict) and "choices" in j:
                            out = (j["choices"][0]["message"].get("content") or "").strip()
                        elif isinstance(j, str):
                            out = j.strip()
                    except Exception:
                        out = ""
                    if not out:
                        out = txt
                    if out and not out.lower().startswith(("error", "internal server error")):
                        db.bump("ai_calls")
                        return _clean_ai_text(out)
                    last_err = RuntimeError("پاسخ خالی")
                elif r.status_code == 429:
                    wait = 4 + attempt * 4 + random.random() * 2
                    try:
                        wait = max(wait, float(r.headers.get("retry-after", 0)))
                    except Exception:
                        pass
                    last_err = RuntimeError("429")
                    await asyncio.sleep(min(wait, 30))
                    continue
                else:
                    last_err = RuntimeError(f"text {r.status_code}")
                    break
            except Exception as e:
                last_err = e
                await asyncio.sleep(2 + attempt * 2)
    # ---- آخرین تلاش: GET ----
    try:
        sys = "\n".join(m["content"] for m in msgs if m.get("role") == "system" and isinstance(m.get("content"), str))
        usr = "\n".join(m["content"] for m in msgs if m.get("role") == "user" and isinstance(m.get("content"), str))
        prompt = (sys + "\n" + usr).strip()
        if prompt:
            async with SEM:
                r = await h.get(
                    POLL_TEXT + up.quote(prompt[:1500], safe=""),
                    params={"model": "openai"},
                    timeout=150,
                )
            if r.status_code == 200 and r.text.strip():
                db.bump("ai_calls")
                return _clean_ai_text(r.text)
            last_err = RuntimeError(f"get {r.status_code}")
    except Exception as e:
        last_err = e
    raise last_err or RuntimeError("موتور هوش پاسخ نداد")

async def ai_chat(uid, text, persona=None, status_msg=None):
    persona = persona or db.pref(uid, "persona", "default")
    think = int(db.pref(uid, "think", THINK_DEFAULT))
    deep = int(db.pref(uid, "deep", 0))
    sys = (
        f"تو {BOT_NAME} هستی. "
        + PERSONAS.get(persona, PERSONAS["default"])[1]
        + "\n" + BASE_RULES
        + ("\n" + THINK_RULES if think else "")
    )
    hist = db.history(uid, HISTORY_LIMIT)
    msgs = [{"role": "system", "content": sys}] + hist + [{"role": "user", "content": text}]
    if deep:
        await _status(status_msg, "🧠 در حال تحلیل عمیق سؤال...")
        try:
            plan = await ai_raw(
                [{"role": "system", "content": DEEP_ANALYST}, {"role": "user", "content": text}],
                400,
                temperature=0.3,
            )
            msgs[-1]["content"] = text + "\n\n[تحلیل اولیه — فقط برای تو، چاپ نکن]:\n" + plan
        except Exception:
            pass
        await _status(status_msg, "✍️ در حال نوشتن پاسخ نهایی...")
    elif think:
        await _status(status_msg, "🧠 در حال فهمیدن و تحلیل...")
    out = await ai_raw(msgs, 1800)
    db.add_msg(uid, "user", text)
    db.add_msg(uid, "assistant", out)
    return out

async def ai_vision(uid, data, caption=""):
    img = data
    if HAS_PIL:
        try:
            def _small():
                im = Image.open(io.BytesIO(data)).convert("RGB")
                im.thumbnail((1024, 1024), Image.LANCZOS)
                b = io.BytesIO()
                im.save(b, "JPEG", quality=85)
                im.close()
                return b.getvalue()
            img = await asyncio.to_thread(_small)
        except Exception:
            img = data
    b64 = base64.b64encode(img).decode()
    msgs = [
        {"role": "system", "content": "تو تحلیلگر دقیق تصویر هستی. به زبان کاربر کامل، دقیق و بدون حاشیه تحلیل کن."},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": caption or "این تصویر را کامل و دقیق تحلیل کن؛ متن‌های داخلش را هم بخوان."},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
            ],
        },
    ]
    return await ai_raw(msgs, 1400, model=VISION_MODEL)

async def ai_stt(data, fname, mime):
    if not AI_API_KEY:
        raise RuntimeError("STT نیاز به کلید دارد")
    h = _http()
    async with SEM:
        r = await h.post(
            AI_BASE_URL + "/audio/transcriptions",
            headers={"Authorization": "Bearer " + AI_API_KEY},
            files={"file": (fname, data, mime)},
            data={"model": os.getenv("STT_MODEL", "whisper-1")},
            timeout=120,
        )
    r.raise_for_status()
    db.bump("stt_calls")
    return (r.json().get("text") or "").strip()

# ---------------- VOICE ENGINE (حرفه‌ای) ----------------
def _tts_clean(text):
    t = re.sub(r"```[\s\S]*?```", " (کد در پیام متنی هست) ", text or "")
    t = re.sub(r"`([^`]*)`", r"\1", t)
    t = re.sub(r"https?://\S+", " لینک ", t)
    t = re.sub(r"[*_#>`\[\]()]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t

def _tts_chunks(text):
    text = (text or "")[:TTS_MAX_CHARS]
    n = TTS_CHUNK
    parts = []
    while len(text) > n:
        c = max(
            text.rfind(". ", 0, n),
            text.rfind("\n", 0, n),
            text.rfind("، ", 0, n),
            text.rfind(" ", 0, n),
        )
        if c < n // 2:
            c = n
        parts.append(text[:c].strip())
        text = text[c:].strip()
    if text:
        parts.append(text)
    return parts or [" "]

async def _tts_edge(text):
    import edge_tts  # نیاز: edge-tts>=7.3.0
    voice = TTS_VOICE_FA if is_fa(text) else TTS_VOICE_EN
    buf = io.BytesIO()
    for piece in _tts_chunks(text):
        comm = edge_tts.Communicate(piece, voice)
        got = 0
        async for ch in comm.stream():
            if ch.get("type") == "audio":
                buf.write(ch["data"])
                got += len(ch["data"])
        if got == 0:
            raise RuntimeError("edge audio empty")
    return buf.getvalue()

async def tts(text):
    """سه موتور پشتیبان: edge → pollinations audio → OpenAI tts."""
    text = _tts_clean(text)
    if not text:
        return None, None
    for attempt in range(2):
        try:
            data = await _tts_edge(text)
            if len(data) > 1000:
                db.bump("tts_calls")
                return data, "mp3"
        except Exception:
            await asyncio.sleep(1 + attempt)
    try:
        h = _http()
        async with SEM:
            r = await h.get(
                POLL_TEXT + up.quote(text[:600], safe=""),
                params={"model": "openai-audio", "voice": "alloy"},
                timeout=120,
            )
        ct = r.headers.get("content-type", "")
        if r.status_code == 200 and ("audio" in ct or len(r.content) > 3000):
            db.bump("tts_calls")
            return r.content, "mp3"
    except Exception:
        pass
    if AI_API_KEY:
        try:
            h = _http()
            async with SEM:
                r = await h.post(
                    AI_BASE_URL + "/audio/speech",
                    headers={"Authorization": "Bearer " + AI_API_KEY},
                    json={"model": "tts-1", "voice": "alloy", "input": text[:2000], "response_format": "mp3"},
                    timeout=120,
                )
            if r.status_code == 200:
                db.bump("tts_calls")
                return r.content, "mp3"
        except Exception:
            pass
    return None, None

async def speak_flow(update, context, text):
    m = update.effective_message
    w = await m.reply_text("🔊 در حال ساخت صدا...")
    try:
        data, ext = await tts(text)
    except Exception:
        data, ext = None, None
    if not data:
        await safe_delete(w)
        await escalate_to_support(update, context, "درخواست صدا")
        return
    if ffmpeg_ok():
        try:
            ogg = await ffmpeg_convert(
                data, "mp3", "ogg",
                ["-c:a", "libopus", "-b:a", "32k", "-vn", "-application", "voip", "-ac", "1", "-ar", "24000"],
            )
            await safe_delete(w)
            await m.reply_voice(InputFile(ogg, filename="mafa.ogg"))
            del ogg
            gc_now()
            return
        except Exception:
            pass
    await safe_delete(w)
    await m.reply_audio(InputFile(data, filename="mafa.mp3"), title=BOT_NAME, performer=BOT_NAME)
    gc_now()

# ---------------- SUPPORT ESCALATION (بدون نمایش آیدی ادمین) ----------------
async def forward_to_admin(update, context, m, tid=None, ack=True):
    uid = update.effective_user.id
    if tid is None:
        tid = db.ticket_latest(uid) or db.ticket_open(uid, "عمومی")
    db.ticket_touch(tid)
    txt = m.text or m.caption or "[رسانه]"
    db.x("INSERT INTO tmsgs(tid,uid,role,text,ts) VALUES(?,?,?,?,?)", (tid, uid, "user", txt, now_iso()))
    try:
        await context.bot.send_message(
            ADMIN_ID,
            f"🎫 درخواست #{tid} | {now_fa()}\n↩️ برای پاسخ، روی پیام کپی‌شده ریپلای کن.",
        )
        cp = await context.bot.copy_message(ADMIN_ID, m.chat_id, m.message_id)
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

# ---------------- IMAGE ENGINE ----------------
async def en_prompt(prompt):
    if not is_fa(prompt):
        return prompt
    try:
        return await ai_raw(
            [
                {"role": "system", "content": "Translate this image prompt to English. Keep style, lighting, camera keywords. Output ONLY the prompt."},
                {"role": "user", "content": prompt},
            ],
            220,
            temperature=0.2,
        )
    except Exception:
        return prompt

def _openai_size(w, h):
    if OPENAI_IMAGE_MODEL.startswith("dall-e"):
        if w > h:
            return "1792x1024"
        if h > w:
            return "1024x1792"
        return "1024x1024"
    if w > h:
        return "1536x1024"
    if h > w:
        return "1024x1536"
    return "1024x1024"

async def gen_image(prompt, w=1024, h=1024, seed=None, model=None):
    hc = _http()
    if IMAGE_PROVIDER == "openai" and AI_API_KEY:
        size = _openai_size(w, h)
        payload = {"model": OPENAI_IMAGE_MODEL, "prompt": prompt[:4000], "size": size, "n": 1}
        if OPENAI_IMAGE_MODEL.startswith("dall-e"):
            payload["response_format"] = "b64_json"
        async with SEM:
            r = await hc.post(
                AI_BASE_URL + "/images/generations",
                headers={"Authorization": "Bearer " + AI_API_KEY},
                json=payload,
                timeout=180,
            )
        r.raise_for_status()
        it = r.json()["data"][0]
        data = base64.b64decode(it["b64_json"]) if it.get("b64_json") else (await hc.get(it["url"])).content
        db.bump("img_calls")
        return data
    seed = seed if seed is not None else random.randint(1, 999999)
    models = [model or IMAGE_MODEL]
    if "turbo" not in models:
        models.append("turbo")
    last_err = None
    for md in models:
        for attempt in range(AI_RETRIES + 1):
            try:
                url = (
                    POLL_IMAGE
                    + up.quote(prompt[:900], safe="")
                    + f"?width={w}&height={h}&seed={seed}&nologo=true&model={md}&enhance=true"
                )
                async with SEM:
                    r = await hc.get(url, timeout=240, follow_redirects=True)
                if r.status_code == 429:
                    wait = 15 + attempt * 15
                    try:
                        wait = max(wait, float(r.headers.get("retry-after", 0)))
                    except Exception:
                        pass
                    last_err = RuntimeError("429")
                    await asyncio.sleep(min(wait, 60))
                    continue
                r.raise_for_status()
                ct = r.headers.get("content-type", "")
                if len(r.content) < 1000 or "text" in ct or "json" in ct:
                    raise RuntimeError("تصویر خالی برگشت")
                db.bump("img_calls")
                return r.content
            except Exception as e:
                last_err = e
                await asyncio.sleep(3 + attempt * 3)
        seed = random.randint(1, 999999)
    raise last_err or RuntimeError("ساخت تصویر ناموفق")

def media_params(uid):
    beast = int(db.pref(uid, "beast", 0))
    return {
        "img": 1280 if beast else 1024,
        "gif": 640 if beast else 512,
        "frames": 8 if beast else 5,
        "gframes": 14 if beast else 10,
        "speed": int(db.pref(uid, "gspeed", 120)),
        "effect": db.pref(uid, "geffect", "zoom"),
    }

# ---------------- PIL / GIF ----------------
def square_crop(im, side):
    w, h = im.size
    s = min(w, h)
    x, y = (w - s) // 2, (h - s) // 2
    return im.crop((x, y, x + s, y + s)).resize((side, side), Image.LANCZOS)

def make_gif_from_frames(frames_bytes, speed=120, size=512, zoom=True):
    if not HAS_PIL:
        raise RuntimeError("Pillow نصب نیست")
    out = []
    n = len(frames_bytes)
    for i, b in enumerate(frames_bytes):
        im = Image.open(io.BytesIO(b)).convert("RGB")
        im = square_crop(im, int(size * 1.25))
        if zoom and n > 1:
            f = 1.0 + 0.14 * (i / (n - 1))
            w = int(size * f)
            c = (im.width - w) // 2
            im = im.crop((c, c, c + w, c + w))
        out.append(im.resize((size, size), Image.LANCZOS))
        im.close()
    buf = io.BytesIO()
    out[0].save(buf, "GIF", save_all=True, append_images=out[1:], duration=speed, loop=0, optimize=True)
    for im in out:
        im.close()
    return buf.getvalue()

def effect_gif(img_bytes, frames=10, speed=100, effect="zoom", size=512):
    if not HAS_PIL:
        raise RuntimeError("Pillow نصب نیست")
    frames = max(4, min(32, int(frames)))
    src = square_crop(Image.open(io.BytesIO(img_bytes)).convert("RGB"), int(size * 1.35))
    W = src.width
    out = []
    for i in range(frames):
        t = i / max(frames - 1, 1)
        if effect == "zoom":
            w = int(size * (1.30 - 0.28 * t))
            x = y = (W - w) // 2
        elif effect == "pan":
            w = int(size * 1.15)
            x = int((W - w) * t)
            y = (W - w) // 2
        elif effect == "shake":
            w = int(size * 1.15)
            cx = cy = (W - w) // 2
            x = max(0, min(W - w, cx + int(9 * math.sin(i * 1.7))))
            y = max(0, min(W - w, cy + int(9 * math.cos(i * 2.3))))
        elif effect == "pulse":
            w = int(size * 1.15)
            x = y = (W - w) // 2
        else:
            w = int(size * 1.15)
            x = y = (W - w) // 2
        fr = src.crop((x, y, x + w, y + w)).resize((size, size), Image.LANCZOS)
        if effect == "pulse":
            fr = ImageEnhance.Brightness(fr).enhance(0.85 + 0.30 * math.sin(2 * math.pi * t))
        if effect == "hue":
            fr = ImageEnhance.Color(fr).enhance(0.6 + 0.9 * t)
        out.append(fr)
    src.close()
    buf = io.BytesIO()
    out[0].save(buf, "GIF", save_all=True, append_images=out[1:], duration=speed, loop=0, optimize=True)
    for im in out:
        im.close()
    return buf.getvalue()

def webp_sticker(img_bytes):
    if not HAS_PIL:
        raise RuntimeError("Pillow نصب نیست")
    im = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
    im.thumbnail((512, 512), Image.LANCZOS)
    canvas = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    canvas.paste(im, ((512 - im.width) // 2, (512 - im.height) // 2))
    im.close()
    res = None
    for q in (92, 85, 78, 70, 60):
        buf = io.BytesIO()
        canvas.save(buf, "WEBP", quality=q)
        res = buf.getvalue()
        if buf.tell() <= 512 * 1024:
            break
    canvas.close()
    return res

def gif_first_frame(gif_bytes):
    if not HAS_PIL:
        raise RuntimeError("Pillow نصب نیست")
    im = Image.open(io.BytesIO(gif_bytes))
    im.seek(0)
    buf = io.BytesIO()
    im.convert("RGBA").save(buf, "PNG")
    im.close()
    return buf.getvalue()

async def webm_sticker(gif_bytes):
    vf = "scale=512:512:force_original_aspect_ratio=decrease,scale=trunc(iw/2)*2:trunc(ih/2)*2,fps=15"
    webm = await ffmpeg_convert(
        gif_bytes, "gif", "webm",
        ["-t", "3", "-vf", vf, "-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "42", "-pix_fmt", "yuv420p", "-an", "-loop", "0"],
    )
    if len(webm) > 256 * 1024:
        webm = await ffmpeg_convert(
            gif_bytes, "gif", "webm",
            ["-t", "3", "-vf", vf.replace("512", "384").replace("fps=15", "fps=12"),
             "-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "52", "-pix_fmt", "yuv420p", "-an", "-loop", "0"],
        )
    if len(webm) > 256 * 1024:
        raise RuntimeError("حجم استیکر زیاد شد")
    return webm

# ---------------- MEDIA FLOWS ----------------
async def send_image_result(message, context, data, prompt):
    save_media(context, message.chat_id, "last_img", data)
    context.user_data["last_prompt"] = prompt
    await message.reply_photo(
        photo=data,
        caption=f"🎨 {prompt[:700]}",
        reply_markup=kb([
            [("🎞 GIF کن", "img:gif"), ("🎭 استیکر کن", "img:st")],
            [("🔄 دوباره", "img:again"), ("🧩 ۴ نسخه", "img:quad")],
            [("🔙 منو", "m:main")],
        ]),
    )

async def send_gif_result(message, context, data, caption):
    save_media(context, message.chat_id, "last_gif", data)
    await message.reply_animation(
        animation=InputFile(data, filename="mafa.gif"),
        caption=caption[:900],
        reply_markup=kb([
            [("📥 فایل GIF", "gif:dl"), ("🎭 استیکر متحرک", "gif:webm")],
            [("🖼 استیکر ثابت", "gif:webp")],
            [("🔙 منو", "m:main")],
        ]),
    )

async def image_flow(update, context, prompt, style=None):
    uid = update.effective_user.id
    mp = media_params(uid)
    w = await update.effective_message.reply_text("🎨 دارم می‌سازم... (تا ۲ دقیقه)")
    try:
        p = await en_prompt(prompt)
        if style and style in IMG_STYLES:
            p = f"{p}, {IMG_STYLES[style][1]}"
        data = await gen_image(p, mp["img"], mp["img"])
        await safe_delete(w)
        await send_image_result(update.effective_message, context, data, prompt)
        await award(context, uid, xp=3)
    except Exception as e:
        db.log(uid, "error", f"image: {e}")
        await safe_delete(w)
        await escalate_to_support(update, context, "ساخت عکس")
    gc_now()

async def gif_text_flow(update, context, prompt):
    uid = update.effective_user.id
    mp = media_params(uid)
    n = mp["frames"]
    w = await update.effective_message.reply_text(f"🎞 ساخت GIF واقعی... (۰/{n})")
    try:
        if db.pref(uid, "gif_engine", "frames") == "replicate" and REPLICATE_API_TOKEN and REPLICATE_VIDEO_VERSION and ffmpeg_ok():
            data = await replicate_gif(prompt)
        else:
            p = await en_prompt(prompt)
            seed = random.randint(1, 999999)
            frames = []
            for i in range(n):
                await _status(w, f"🎞 فریم {i + 1}/{n} ...")
                fp = f"{p}, animation frame {i + 1} of {n}, subtle motion progression, same scene, same characters, cinematic consistency"
                frames.append(await gen_image(fp, 768, 768, seed=seed))
            await _status(w, "🎞 چسباندن فریم‌ها...")
            data = await asyncio.to_thread(make_gif_from_frames, frames, mp["speed"], mp["gif"], True)
            del frames
        await safe_delete(w)
        await send_gif_result(update.effective_message, context, data, f"🎞 {prompt[:600]}")
        db.bump("gif_calls")
        await award(context, uid, xp=6)
    except Exception as e:
        db.log(uid, "error", f"gif: {e}")
        await safe_delete(w)
        await escalate_to_support(update, context, "ساخت GIF")
    gc_now()

async def gif_photo_flow(update, context, img_bytes):
    uid = update.effective_user.id
    mp = media_params(uid)
    w = await update.effective_message.reply_text("🎞 متحرک‌سازی...")
    try:
        data = await asyncio.to_thread(effect_gif, img_bytes, mp["gframes"], mp["speed"], mp["effect"], mp["gif"])
        await safe_delete(w)
        await send_gif_result(update.effective_message, context, data, "🎞 GIF متحرک واقعی از عکس تو")
        db.bump("gif_calls")
        await award(context, uid, xp=4)
    except Exception as e:
        db.log(uid, "error", f"gifphoto: {e}")
        await safe_delete(w)
        await escalate_to_support(update, context, "GIF از عکس")
    gc_now()

async def sticker_flow(update, context, prompt=None, img_bytes=None):
    uid = update.effective_user.id
    w = await update.effective_message.reply_text("🎭 ساخت استیکر...")
    try:
        if img_bytes is None:
            p = await en_prompt(prompt or "a cute mascot character, sticker style, white background")
            img_bytes = await gen_image(p + ", sticker design, die-cut, white background", 768, 768)
        webp = await asyncio.to_thread(webp_sticker, img_bytes)
        await safe_delete(w)
        await update.effective_message.reply_sticker(InputFile(webp, filename="mafa.webp"))
        db.bump("sticker_calls")
        await award(context, uid, xp=3)
    except Exception as e:
        db.log(uid, "error", f"sticker: {e}")
        await safe_delete(w)
        await escalate_to_support(update, context, "استیکر")
    gc_now()

async def quad_flow(update, context, prompt):
    uid = update.effective_user.id
    w = await update.effective_message.reply_text("🧩 ساخت ۴ نسخه...")
    try:
        p = await en_prompt(prompt)
        seed = random.randint(1, 999999)
        media = []
        for i in range(4):
            b = await gen_image(p, 768, 768, seed=seed + i * 77)
            media.append(InputMediaPhoto(media=b))
        await safe_delete(w)
        await update.effective_message.reply_media_group(media)
        await award(context, uid, xp=5)
    except Exception as e:
        db.log(uid, "error", f"quad: {e}")
        await safe_delete(w)
        await escalate_to_support(update, context, "۴ نسخه")
    gc_now()

async def replicate_gif(prompt):
    h = _http()
    r = await h.post(
        "https://api.replicate.com/v1/predictions",
        headers={"Authorization": "Bearer " + REPLICATE_API_TOKEN},
        json={"version": REPLICATE_VIDEO_VERSION, "input": {"prompt": prompt}},
        timeout=60,
    )
    r.raise_for_status()
    pred = r.json()
    get_url = pred["urls"]["get"]
    for _ in range(60):
        await asyncio.sleep(4)
        pr = await h.get(get_url, headers={"Authorization": "Bearer " + REPLICATE_API_TOKEN}, timeout=60)
        pred = pr.json()
        if pred["status"] == "succeeded":
            break
        if pred["status"] in ("failed", "canceled"):
            raise RuntimeError(str(pred.get("error"))[:200])
    else:
        raise RuntimeError("زمان ویدیو تمام شد")
    out = pred["output"]
    url = out[0] if isinstance(out, list) else out
    video = (await h.get(url, timeout=180)).content
    return await ffmpeg_convert(
        video, "mp4", "gif",
        ["-vf", "fps=12,scale=480:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse"],
    )

# ---------------- MEDIA CALLBACK ACTIONS ----------------
async def cb_gif_dl(update, context):
    q = update.callback_query
    data = load_media(context, "last_gif")
    if not data:
        await q.answer("اول یک GIF بساز", show_alert=True)
        return
    await q.answer()
    await q.message.reply_document(InputFile(data, filename="mafa.gif"), caption="📥 فایل GIF خام")

async def cb_gif_webp(update, context):
    q = update.callback_query
    data = load_media(context, "last_gif")
    if not data:
        await q.answer("اول یک GIF بساز", show_alert=True)
        return
    await q.answer("🎭 ساخت استیکر ثابت...")
    try:
        png = await asyncio.to_thread(gif_first_frame, data)
        webp = await asyncio.to_thread(webp_sticker, png)
        await q.message.reply_sticker(InputFile(webp, filename="mafa.webp"))
    except Exception as e:
        await q.message.reply_text("📨 درخواست استیکر ثبت شد.")
        db.log(update.effective_user.id, "error", f"webp: {e}")
    gc_now()

async def cb_gif_webm(update, context):
    q = update.callback_query
    data = load_media(context, "last_gif")
    if not data:
        await q.answer("اول یک GIF بساز", show_alert=True)
        return
    if not ffmpeg_ok():
        await q.answer("استیکر متحرک نیاز به ffmpeg دارد؛ نسخه ثابت را بزن.", show_alert=True)
        return
    await q.answer("🎭 ساخت استیکر متحرک...")
    try:
        webm = await webm_sticker(data)
        await q.message.reply_sticker(InputFile(webm, filename="mafa.webm"))
    except Exception as e:
        await q.message.reply_text("📨 درخواست ثبت شد؛ نسخه ثابت را امتحان کن.")
        db.log(update.effective_user.id, "error", f"webm: {e}")
    gc_now()

async def cb_img_again(update, context):
    q = update.callback_query
    await q.answer()
    prompt = context.user_data.get("last_prompt")
    if not prompt:
        await q.message.reply_text("🎨 توضیح تصویر را بفرست:")
        set_mode(context, "image")
        return
    await image_flow(update, context, prompt)

async def cb_img_gif(update, context):
    q = update.callback_query
    await q.answer()
    data = load_media(context, "last_img")
    if not data:
        await q.message.reply_text("🎞 اول یک عکس بساز یا بفرست.")
        return
    await gif_photo_flow(update, context, data)

async def cb_img_st(update, context):
    q = update.callback_query
    await q.answer()
    data = load_media(context, "last_img")
    if not data:
        await q.message.reply_text("🎭 اول یک عکس بساز یا بفرست.")
        return
    await sticker_flow(update, context, img_bytes=data)

async def cb_img_quad(update, context):
    q = update.callback_query
    await q.answer()
    prompt = context.user_data.get("last_prompt")
    if not prompt:
        await q.message.reply_text("🧩 توضیح را بفرست:")
        set_mode(context, "quad")
        return
    await quad_flow(update, context, prompt)

async def ai_magic_flow(update, context, key, text):
    if key not in AI_MAGIC:
        return
    w = await update.effective_message.reply_text("🪄 در حال تحلیل و انجام...")
    try:
        out = await ai_raw(
            [
                {"role": "system", "content": AI_MAGIC[key][1] + "\n" + BASE_RULES + "\n" + THINK_RULES},
                {"role": "user", "content": text},
            ],
            1600,
        )
        await safe_delete(w)
        await send_long(update.effective_message, out)
        await award(context, update.effective_user.id, xp=3)
    except Exception as e:
        db.log(update.effective_user.id, "error", f"magic: {e}")
        await safe_delete(w)
        await escalate_to_support(update, context, AI_MAGIC[key][0])

# ============================================================
# پایان قسمت ۲ — قسمت ۳ (داده / بازی‌ها / ابزارها / پشتیبانی / میز کار / اقتصاد)
# را دقیقاً زیر این خط پیست کن.
# ============================================================# ============================================================
# PART 3 — DATA / GAMES / TOOLS / SUPPORT / DESK / ECONOMY  (قسمت ۳/۵)
# ============================================================
HAFEZ = [
    ("الا یا ایها الساقی ادر کأساً و ناولها / که عشق آسان نمود اول ولی افتاد مشکل‌ها", "عشق آسان می‌نماید اما آزمون دارد؛ صبور باش."),
    ("یوسف گم‌گشته بازآید به کنعان غم مخور / کلبه احزان شود روزی گلستان غم مخور", "از دست‌رفته‌ها برمی‌گردند؛ غم مخور."),
    ("رسید مژده که ایام غم نخواهد ماند / چنان نماند چنین نیز هم نخواهد ماند", "هیچ وضعیتی پایدار نیست؛ روز خوب هم می‌آید."),
    ("در بیابان گر به شوق کعبه خواهی زد قدم / سرزنش‌ها گر کند خار مغیلان غم مخور", "هدف بزرگ سختی بزرگ دارد؛ ادامه بده."),
    ("غلام همت آنم که زیر چرخ کبود / ز هر چه رنگ تعلق پذیرد آزاد است", "آزادگی و رهایی؛ سبک‌بار زندگی کن."),
    ("هرگز نمیرد آنکه دلش زنده شد به عشق / ثبت است بر جریده عالم دوام ما", "عشق جاودانه است؛ دل زنده نگه دار."),
    ("صبر و ظفر هر دو دوستان قدیمند / بر اثر صبر نوبت ظفر آید", "صبر کلید پیروزی است."),
    ("همت عالی طلب جام مرصع گو مباش / رند را آب عنب یاقوت رمانی بود", "ساده بگیر؛ بلند بخواه."),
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
]
FACTS = [
    "مغز انسان حدود ۲۰٪ انرژی بدن را می‌سوزاند.",
    "عسل هرگز فاسد نمی‌شود.",
    "اختاپوس سه قلب دارد.",
    "نور خورشید ۸ دقیقه و ۲۰ ثانیه تا زمین می‌آید.",
    "قلب میگو در سرش است.",
    "الماس و گرافیت هر دو کربن‌اند.",
    "آب داغ گاهی سریع‌تر از آب سرد یخ می‌زند (اثر امپمبا).",
    "قلب نهنگ آبی به اندازه یک خودرو است.",
    "چشم انسان حدود ۱۰ میلیون رنگ می‌بیند.",
    "فضا کاملاً بی‌صداست.",
    "ماه هر سال ۳.۸ سانتی‌متر دور می‌شود.",
    "زبان اثر انگشت یکتا دارد.",
    "کوسه‌ها قبل از درخت‌ها وجود داشتند.",
    "دلفین‌ها همدیگر را با اسم صدا می‌زنند.",
    "قلب انسان روزی حدود ۱۰۰ هزار بار می‌زند.",
    "استخوان‌ها از بتن محکم‌ترند.",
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
]
QUIZ = [
    ("پایتخت استرالیا؟", ["سیدنی", "کانبرا", "ملبورن", "پرث"], 1),
    ("بزرگ‌ترین سیاره؟", ["زمین", "زحل", "مشتری", "نپتون"], 2),
    ("سریع‌ترین حیوان خشکی؟", ["شیر", "یوزپلنگ", "اسب", "خرگوش"], 1),
    ("نماد طلا؟", ["Ag", "Au", "Gd", "Go"], 1),
    ("نویسنده شاهنامه؟", ["حافظ", "سعدی", "فردوسی", "مولوی"], 2),
    ("کوچک‌ترین کشور؟", ["موناکو", "واتیکان", "سان‌مارینو", "لیختن‌اشتاین"], 1),
    ("استخوان بدن بالغ؟", ["۲۰۶", "۳۰۰", "۱۸۰", "۲۵۰"], 0),
    ("سیاره سرخ؟", ["زهره", "مریخ", "عطارد", "اورانوس"], 1),
    ("واحد مقاومت؟", ["ولت", "آمپر", "اهم", "وات"], 2),
    ("بلندترین قله؟", ["دماوند", "اورست", "کلیمانجارو", "آلپ"], 1),
    ("زبان برزیل؟", ["اسپانیایی", "پرتغالی", "انگلیسی", "فرانسوی"], 1),
    ("پایتخت ژاپن؟", ["پکن", "توکیو", "سئول", "بانکوک"], 1),
    ("بزرگ‌ترین اقیانوس؟", ["اطلس", "هند", "آرام", "منجمد"], 2),
    ("سازنده نسبیت؟", ["نیوتن", "انیشتین", "بور", "هاوکینگ"], 1),
    ("قلب چند حفره دارد؟", ["۲", "۳", "۴", "۵"], 2),
    ("شیمی آب؟", ["CO2", "H2O", "O2", "NaCl"], 1),
    ("پایتخت کانادا؟", ["تورنتو", "اتاوا", "ونکوور", "مونترال"], 1),
    ("خالق مونالیزا؟", ["ون‌گوگ", "داوینچی", "پیکاسو", "رامبراند"], 1),
    ("بلندترین حیوان؟", ["فیل", "زرافه", "شتر", "اسب"], 1),
    ("پایتخت مصر؟", ["قاهره", "اسکندریه", "جیزه", "اقصر"], 0),
]
WORDS = ["برنامه", "خورشید", "کتابخانه", "ستاره", "دریا", "کامپیوتر", "پرنده", "آسمان", "قهرمان", "دوستی", "زندگی", "پیروزی", "اندیشه", "فرهنگ", "دانش", "هنر", "موسیقی", "طبیعت", "کهکشان", "آینده"]
MONSTERS = [
    ("گوبلین ضعیف", 18, 4, 12), ("گرگ خاکستری", 26, 6, 18), ("اسکلت شمشیرزن", 34, 8, 26),
    ("عنکبوت غول‌پیکر", 42, 10, 34), ("شیطان آتش", 60, 14, 60), ("اژدهای جوان", 90, 18, 120),
    ("روح سرگردان", 50, 12, 45), ("ترول غار", 70, 16, 80),
]
MORSE = {
    **{c: v for c, v in zip(string.ascii_uppercase, ".- -... -.-. -.. . ..-. --. .... .. .--- -.- .-.. -- -. --- .--. --.- .-. ... - ..- ...- .-- -..- -.-- --..".split())},
    **{str(i): v for i, v in enumerate("----- .---- ..--- ...-- ....- ..... -.... --... ---.. ----.".split())},
}
CITIES = [("تهران", 3.5), ("لندن", 0), ("نیویورک", -5), ("توکیو", 9), ("دبی", 4), ("استانبول", 3), ("پاریس", 1), ("سیدنی", 11)]
UNITS = {
    "length": {"m": 1, "km": 1000, "cm": .01, "mm": .001, "mi": 1609.344, "ft": .3048, "in": .0254, "yd": .9144},
    "weight": {"kg": 1, "g": .001, "mg": 1e-6, "lb": .453592, "oz": .0283495, "t": 1000},
    "data": {"mb": 1, "kb": .001, "gb": 1000, "tb": 1e6},
    "speed": {"ms": 1, "kmh": 1 / 3.6, "mph": .44704, "kn": .514444},
    "time": {"s": 1, "m": 60, "h": 3600, "d": 86400, "wk": 604800},
}

# ---------------- calc / encode helpers ----------------
CALC_FUNCS = {"sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
              "log": math.log10, "ln": math.log, "abs": abs, "round": round, "pow": pow,
              "floor": math.floor, "ceil": math.ceil}

def safe_calc(expr):
    e = norm(expr).replace("^", "**").replace("×", "*").replace("÷", "/").lower()
    e = e.replace("pi", str(math.pi)).replace("π", str(math.pi))
    if len(e) > 120 or not re.search(r"\d", e):
        return None
    try:
        node = ast.parse(e, mode="eval")
        for n in ast.walk(node):
            if isinstance(n, ast.Call):
                if not isinstance(n.func, ast.Name) or n.func.id not in CALC_FUNCS:
                    return None
            elif isinstance(n, ast.Name):
                if n.id not in CALC_FUNCS and n.id != "e":
                    return None
            elif isinstance(n, ast.Pow):
                # فقط توان عددی ثابت و کوچک؛ جلوگیری از انفجار محاسبه
                if not isinstance(n.right, ast.Constant) or not isinstance(n.right.value, (int, float)) or abs(n.right.value) > 64:
                    return None
            elif isinstance(n, ast.Constant):
                if not isinstance(n.value, (int, float)):
                    return None
            elif not isinstance(n, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Add, ast.Sub,
                                    ast.Mult, ast.Div, ast.Pow, ast.Mod, ast.FloorDiv,
                                    ast.USub, ast.UAdd, ast.Load)):
                return None
        v = eval(compile(node, "<c>", "eval"), {"__builtins__": {}}, {**CALC_FUNCS, "e": math.e})
        return round(v, 8) if isinstance(v, float) else v
    except Exception:
        return None

def num2fa(n):
    if n == 0:
        return "صفر"
    if n < 0:
        return "منفی " + num2fa(-n)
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

def conv_unit(t):
    m = re.match(r"^\s*([0-9.]+)\s*([a-zA-Z]+)\s*(?:to|به|->)\s*([a-zA-Z]+)\s*$", norm(t), re.I)
    if not m:
        return None
    v, a, b = float(m[1]), m[2].lower(), m[3].lower()
    if a in ("c", "f", "k") and b in ("c", "f", "k"):
        if a == "c":
            x = v + 273.15
        elif a == "f":
            x = (v + 459.67) * 5 / 9
        else:
            x = v
        r = x - 273.15 if b == "c" else x * 9 / 5 - 459.67 if b == "f" else x
        return f"{v}°{a.upper()} = {round(r, 4)}°{b.upper()}"
    for fam in UNITS.values():
        if a in fam and b in fam:
            return f"{v} {a} = {round(v * fam[a] / fam[b], 6)} {b}"
    return None

def hex2rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return None
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except Exception:
        return None
    r_, g_, b_ = r / 255, g / 255, b / 255
    mx, mn = max(r_, g_, b_), min(r_, g_, b_)
    l = (mx + mn) / 2
    dd = mx - mn
    s = 0 if dd == 0 else dd / (2 - mx - mn if l > .5 else mx + mn)
    if dd == 0:
        hu = 0
    elif mx == r_:
        hu = ((g_ - b_) / dd) % 6
    elif mx == g_:
        hu = (b_ - r_) / dd + 2
    else:
        hu = (r_ - g_) / dd + 4
    return f"RGB({r},{g},{b}) | HSL({round(hu * 60)}°, {round(s * 100)}%, {round(l * 100)}%)"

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
    out = []
    for c in t:
        if c.isalpha():
            base = 65 if c.isupper() else 97
            out.append(chr((ord(c) - base + sh) % 26 + base))
        else:
            out.append(c)
    return "".join(out)

def enc_dec(t, kind, d):
    try:
        if kind == "b64":
            if d == "e":
                return base64.b64encode(t.encode()).decode()
            return base64.b64decode(t + "=" * (-len(t) % 4)).decode()
        if kind == "rot13":
            return _rot13(t)
        if kind == "hex":
            return t.encode().hex() if d == "e" else bytes.fromhex(t).decode()
        if kind == "bin":
            return " ".join(format(b, "08b") for b in t.encode()) if d == "e" else bytes(int(x, 2) for x in t.split()).decode()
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

def parse_when(t):
    t = norm(t).strip()
    m = re.match(r"^(\d+)\s*([mhd])\s+(.+)$", t, re.I)
    if m:
        return time.time() + int(m[1]) * {"m": 60, "h": 3600, "d": 86400}[m[2].lower()], m[3]
    m = re.match(r"^(\d{1,2}):(\d{2})\s+(.+)$", t)
    if m:
        n = datetime.now(TEHRAN)
        due = n.replace(hour=int(m[1]), minute=int(m[2]), second=0, microsecond=0)
        if due <= n:
            due += timedelta(days=1)
        return due.timestamp(), m[3]
    m = re.match(r"^(\d{4})/(\d{1,2})/(\d{1,2})\s+(\d{1,2}):(\d{2})\s+(.+)$", t)
    if m:
        gy, gm, gd = j2g(int(m[1]), int(m[2]), int(m[3]))
        due = datetime(gy, gm, gd, int(m[4]), int(m[5]), tzinfo=TEHRAN)
        return due.timestamp(), m[6]
    return None

# ---------------- free APIs ----------------
async def api_get(url, **kw):
    kw.setdefault("timeout", 25)
    kw.setdefault("follow_redirects", True)
    r = await _http().get(url, **kw)
    r.raise_for_status()
    return r

async def wx_weather(city):
    r = await api_get(f"https://wttr.in/{up.quote(city)}?format=j1&lang=fa")
    j = r.json(); c = j["current_condition"][0]
    desc = (c.get("lang_fa") or [{}])[0].get("value") or c["weatherDesc"][0]["value"]
    out = [f"🌤 {city}: {c['temp_C']}°C — {desc}", f"💧 {c['humidity']}% | 💨 {c['windspeedKmph']}km/h"]
    for d in j["weather"][:3]:
        out.append(f"📅 {d['date']}: {d['mintempC']}° تا {d['maxtempC']}°")
    return "\n".join(out)

async def wx_wiki(q):
    for lang in ("fa", "en"):
        try:
            r = await api_get(f"https://{lang}.wikipedia.org/w/api.php", params={"action": "opensearch", "search": q, "limit": 1, "format": "json"})
            j = r.json()
            if not j[1]:
                continue
            title = j[1][0]
            r2 = await api_get(f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/" + up.quote(title.replace(" ", "_")))
            s = r2.json()
            return f"📚 {s.get('title')}\n{s.get('extract', '—')}\n🔗 {s.get('content_urls', {}).get('desktop', {}).get('page', '')}"
        except Exception:
            continue
    return "یافت نشد."

async def wx_ddg(q):
    r = await api_get("https://api.duckduckgo.com/", params={"q": q, "format": "json", "no_html": 1})
    j = r.json()
    if j.get("AbstractText"):
        return f"🔎 {j['AbstractText']}\n🔗 {j.get('AbstractURL', '')}"
    rel = j.get("RelatedTopics", [])
    if rel and isinstance(rel[0], dict):
        return "🔎 " + rel[0].get("Text", "") + "\n🔗 " + rel[0].get("FirstURL", "")
    return "نتیجه فوری نبود؛ /wiki را امتحان کن."

async def wx_news(src):
    feeds = {"bbc": "https://feeds.bbci.co.uk/persian/rss.xml", "zoomit": "https://www.zoomit.ir/feed/", "isna": "https://www.isna.ir/rss"}
    r = await api_get(feeds[src])
    root = ET.fromstring(r.content)
    items = root.findall(".//item")[:7]
    return "\n\n".join(f"📰 {i.findtext('title', '')}\n🔗 {i.findtext('link', '')}" for i in items) or "خبری نبود."

async def wx_prices():
    r = await api_get("https://api.coingecko.com/api/v3/simple/price", params={"ids": "bitcoin,ethereum,dogecoin,tron,litecoin", "vs_currencies": "usd"})
    j = r.json()
    fa = {"bitcoin": "بیت‌کوین", "ethereum": "اتریوم", "dogecoin": "دوج", "tron": "ترون", "litecoin": "لایت‌کوین"}
    out = ["💱 کریپتو (CoinGecko):"] + [f"• {fa[k]}: {v['usd']:,}$" for k, v in j.items()]
    try:
        r2 = await api_get("https://open.er-api.com/v6/latest/USD")
        out.append(f"\n💵 دلار (نرخ رسمی): {int(r2.json()['rates']['IRR']):,} ریال")
    except Exception:
        pass
    return "\n".join(out)

async def wx_dict(w):
    r = await api_get(f"https://api.dictionaryapi.dev/api/v2/entries/en/{up.quote(w)}")
    j = r.json()[0]
    out = [f"📖 {j['word']} {j.get('phonetic', '')}"]
    for m in j["meanings"][:3]:
        out.append(f"[{m['partOfSpeech']}] {m['definitions'][0]['definition']}")
    return "\n".join(out)

async def wx_tr(t):
    pair = "fa|en" if is_fa(t) else "en|fa"
    r = await api_get("https://api.mymemory.translated.net/get", params={"q": t[:450], "langpair": pair})
    return r.json()["responseData"]["translatedText"] + "\n(سرویس رایگان MyMemory)"

async def wx_short(u):
    r = await api_get("https://is.gd/create.php", params={"format": "simple", "url": u})
    txt = r.text.strip()
    if not txt.startswith("http"):
        raise RuntimeError(txt[:80])
    return txt

async def wx_qr(text):
    r = await api_get("https://api.qrserver.com/v1/create-qr-code/", params={"size": "400x400", "data": text})
    return r.content

# ---------------- games ----------------
async def _greply(update, text, markup=None):
    q = update.callback_query
    if q:
        await safe_edit(q, text, markup)
    else:
        await update.effective_message.reply_text(text, reply_markup=markup)

async def game_guess(update, context):
    db.setgame(update.effective_user.id, "guess", {"n": random.randint(1, 100), "tries": 7})
    await _greply(update, "🎯 عددی بین ۱ تا ۱۰۰ انتخاب کردم. ۷ فرصت داری؛ عدد را بفرست!", back_kb())

async def game_rps(update, context, choice=None):
    uid = update.effective_user.id
    r = db.get(uid)
    if r["coins"] < 10:
        await _greply(update, "💰 حداقل ۱۰ سکه لازم داری.", back_kb()); return
    if choice is None:
        await _greply(update, "✊✋✌️ انتخاب کن (شرط ۱۰ سکه):", kb([[("✊ سنگ", "rps:0"), ("✋ کاغذ", "rps:1"), ("✌️ قیچی", "rps:2")], [("🔙", "m:games")]])); return
    b = random.randint(0, 2)
    names = ["سنگ", "کاغذ", "قیچی"]
    win = (choice - b) % 3 == 1
    draw = choice == b
    delta = 0 if draw else (15 if win else -10)
    db.x("UPDATE users SET coins=coins+? WHERE id=?", (delta, uid))
    await award(context, uid, xp=5 if win else 1)
    await _greply(update, f"من: {names[b]} | تو: {names[choice]}\n{'🤝 مساوی' if draw else '🎉 بردی! +15💰' if win else '😅 باختی -10💰'}", back_kb())

def _ttt_win(b, p):
    L = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)]
    return any(all(b[i] == p for i in l) for l in L)

def _ttt_best(b):
    memo = {}
    def mm(bd, me):
        key = (tuple(bd), me)
        if key in memo:
            return memo[key]
        if _ttt_win(bd, "O"):
            res = 1
        elif _ttt_win(bd, "X"):
            res = -1
        elif " " not in bd:
            res = 0
        else:
            sc = []
            for i in range(9):
                if bd[i] == " ":
                    bd[i] = "O" if me else "X"
                    sc.append(mm(bd, not me))
                    bd[i] = " "
            res = max(sc) if me else min(sc)
        memo[key] = res
        return res
    best, bi = -2, 0
    for i in range(9):
        if b[i] == " ":
            b[i] = "O"; s = mm(b, False); b[i] = " "
            if s > best:
                best, bi = s, i
    return bi

def _ttt_kb(b):
    sym = {" ": "⬜", "X": "❌", "O": "⭕"}
    return kb([[(sym[b[r * 3 + c]], f"ttt:{r * 3 + c}") for c in range(3)] for r in range(3)] + [[("🔄 جدید", "g:ttt"), ("🔙", "m:games")]])

async def game_ttt(update, context, move=None):
    uid = update.effective_user.id
    g = db.game(uid, "ttt") or {"b": [" "] * 9}
    if move is not None and g["b"][move] == " " and not _ttt_win(g["b"], "X") and not _ttt_win(g["b"], "O"):
        g["b"][move] = "X"
        if not _ttt_win(g["b"], "X") and " " in g["b"]:
            g["b"][_ttt_best(g["b"])] = "O"
    db.setgame(uid, "ttt", g)
    b = g["b"]
    msg = "⭕ دوز با AI (تو ❌)"
    if _ttt_win(b, "X"):
        msg = "🎉 بردی! +30💰"; db.x("UPDATE users SET coins=coins+30 WHERE id=?", (uid,)); await award(context, uid, xp=20); db.delgame(uid, "ttt")
    elif _ttt_win(b, "O"):
        msg = "🤖 من بردم! دوباره؟"; db.delgame(uid, "ttt")
    elif " " not in b:
        msg = "🤝 مساوی! +5💰"; db.x("UPDATE users SET coins=coins+5 WHERE id=?", (uid,)); db.delgame(uid, "ttt")
    await _greply(update, msg, _ttt_kb(b))

async def game_hang(update, context):
    w = random.choice(WORDS)
    db.setgame(update.effective_user.id, "hang", {"w": w, "ok": [], "bad": [], "left": 6})
    await _greply(update, f"🔤 حدس کلمه! ۶ جان\n{'⬜' * len(w)}\nیک حرف بفرست.", back_kb())

def _hang_show(g):
    return " ".join(c if c in g["ok"] else "⬜" for c in g["w"]) + f"\nجان: {'❤️' * g['left']}{'🖤' * (6 - g['left'])}\nغلط‌ها: {' '.join(g['bad']) or '—'}"

async def game_quiz(update, context, pick=None):
    uid = update.effective_user.id
    g = db.game(uid, "quiz")
    if pick is None or not g:
        i = random.randrange(len(QUIZ))
        db.setgame(uid, "quiz", {"i": i})
        q, opts, _ = QUIZ[i]
        rows = [[(o, f"quiz:{j}") for j, o in enumerate(opts[:2])],
                [(o, f"quiz:{j + 2}") for j, o in enumerate(opts[2:])],
                [("🔙", "m:games")]]
        await _greply(update, f"🧠 {q}", kb(rows)); return
    q, opts, correct = QUIZ[g["i"]]
    ok = pick == correct
    if ok:
        db.x("UPDATE users SET coins=coins+10 WHERE id=?", (uid,)); await award(context, uid, xp=10)
    db.delgame(uid, "quiz")
    await _greply(update, "✅ درست! +10💰" if ok else f"❌ غلط. جواب: {opts[correct]}", back_kb())

async def game_math(update, context):
    a, b, op = random.randint(2, 30), random.randint(2, 15), random.choice(["+", "-", "*"])
    ans = {"+": a + b, "-": a - b, "*": a * b}[op]
    db.setgame(update.effective_user.id, "math", {"ans": ans, "round": 1, "score": 0})
    await _greply(update, f"🧮 چالش ۳ مرحله‌ای!\nمرحله ۱: {a} {op} {b} = ?", back_kb())

async def game_bet(update, context):
    uid = update.effective_user.id
    if db.get(uid)["coins"] < 20:
        await _greply(update, "💰 حداقل ۲۰ سکه.", back_kb()); return
    win = random.random() < 0.45
    db.x("UPDATE users SET coins=coins+? WHERE id=?", (25 if win else -20, uid))
    await _greply(update, "🎰 " + ("🎉 بردی! +25💰" if win else "💨 باختی -20💰"), back_kb())

async def game_dice(update, context):
    d = await update.effective_message.reply_dice()
    await asyncio.sleep(3)
    await update.effective_message.reply_text(f"🎲 تاس تو: {d.dice.value}", reply_markup=back_kb())

async def game_fal(update, context):
    f = random.choice(HAFEZ)
    await _greply(update, f"🔮 فال حافظ:\n{f[0]}\n💫 تعبیر: {f[1]}", back_kb())

async def game_joke(update, context):
    await _greply(update, "😂 " + random.choice(JOKES), back_kb())

async def game_fact(update, context):
    await _greply(update, "💡 " + random.choice(FACTS), back_kb())

async def game_riddle(update, context):
    r = random.choice(RIDDLES)
    db.setgame(update.effective_user.id, "riddle", {"a": r[1]})
    await _greply(update, "🤔 " + r[0] + "\nجواب را بفرست!", back_kb())

def _rpg_new():
    return {"hp": 100, "max": 100, "atk": 12, "gold": 30, "lvl": 1, "pot": 1, "mob": None}

def _rpg_stat(g):
    return f"⚔️ جنگجو سطح {g['lvl']}\n❤️ {g['hp']}/{g['max']} {bar(g['hp'], g['max'])}\n🗡 حمله {g['atk']} | 💰 طلا {g['gold']} | 🧪 {g['pot']}"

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
        if random.random() < 0.7:
            m = random.choice(MONSTERS[:min(len(MONSTERS), g["lvl"] + 2)])
            g["mob"] = {"name": m[0], "hp": m[1], "atk": m[2], "gold": m[3]}
            msg = f"⚠️ {m[0]} ظاهر شد! ❤️{m[1]} 🗡{m[2]}"
        else:
            loot = random.randint(5, 25); g["gold"] += loot; msg = f"💰 گنج: +{loot} طلا"
    elif act == "attack" and g["mob"]:
        d = random.randint(g["atk"] - 3, g["atk"] + 5); g["mob"]["hp"] -= d
        msg = f"⚔️ {d} آسیب زدی!"
        if g["mob"]["hp"] <= 0:
            g["gold"] += g["mob"]["gold"]; g["lvl"] += 1; g["max"] += 10; g["hp"] = g["max"]; g["atk"] += 2
            msg += f"\n🏆 کشتی! +{g['mob']['gold']}طلا | سطح {g['lvl']}"; g["mob"] = None
            await award(context, uid, xp=15)
        else:
            hd = random.randint(g["mob"]["atk"] - 2, g["mob"]["atk"] + 3); g["hp"] -= hd
            msg += f"\n🩸 {hd} آسیب خوردی!"
            if g["hp"] <= 0:
                msg += "\n💀 مُردی! از نو..."; g = _rpg_new(); await award(context, uid, xp=3)
    elif act == "flee":
        g["mob"] = None; msg = "🏃 فرار کردی!"
    elif act == "rest":
        if g["gold"] >= 10:
            g["gold"] -= 10; g["hp"] = g["max"]; msg = "🛌 کامل درمان شدی."
        else:
            msg = "💰 طلا کافی نیست."
    elif act == "potion":
        if g["pot"] > 0:
            g["pot"] -= 1; g["hp"] = min(g["max"], g["hp"] + 40); msg = "🧪 +40❤️"
        else:
            msg = "🧪 معجون نداری."
    elif act == "shop":
        msg = "🛒 /rpgbuy potion (15طلا) | /rpgbuy sword (40طلا +4🗡)"
    db.setgame(uid, "rpg", g)
    text = (msg + "\n" if msg else "") + _rpg_stat(g) + (f"\n👹 {g['mob']['name']} ❤️{g['mob']['hp']}" if g["mob"] else "")
    await _greply(update, text, _rpg_kb(g))

async def rpg_buy(update, context, item):
    uid = update.effective_user.id
    g = db.game(uid, "rpg")
    if not g:
        await update.effective_message.reply_text("⚔️ اول /rpg"); return
    if item == "potion" and g["gold"] >= 15:
        g["gold"] -= 15; g["pot"] += 1; msg = "🧪 خریدی!"
    elif item == "sword" and g["gold"] >= 40:
        g["gold"] -= 40; g["atk"] += 4; msg = "🗡 +4 حمله!"
    else:
        msg = "💰 کافی نیست یا نامعتبر."
    db.setgame(uid, "rpg", g)
    await update.effective_message.reply_text(msg + "\n" + _rpg_stat(g), reply_markup=_rpg_kb(g))

async def game_story(update, context, choice=None):
    uid = update.effective_user.id
    g = db.game(uid, "story") or {"hist": []}
    if choice:
        g["hist"].append("انتخاب کاربر: " + choice)
    else:
        g["hist"] = ["شروع داستان؛ ژانر تصادفی جذاب"]
    try:
        msgs = [{"role": "system", "content": "داستان تعاملی فارسی بساز. هر بار یک صحنه کوتاه ۳ خطی و دقیقاً ۳ انتخاب شماره‌دار بده. بعد از ~۶ صحنه پایان بده."}]
        msgs += [{"role": "user", "content": h} for h in g["hist"][-6:]]
        out = await ai_raw(msgs, 500)
        g["hist"].append(out)
        db.setgame(uid, "story", g)
        await _greply(update, out, kb([[("۱", "story:1"), ("۲", "story:2"), ("۳", "story:3")], [("🔚 پایان", "story:end")], [("🔙", "m:games")]]))
    except Exception:
        await escalate_to_support(update, context, "داستان تعاملی")

async def text_game_handler(update, context, text):
    """بازی‌های متنی فعال؛ اگر مصرف شد True برمی‌گرداند."""
    uid = update.effective_user.id
    t = norm(text).strip()
    g = db.game(uid, "guess")
    if g and t.isdigit():
        n = int(t); g["tries"] -= 1
        if n == g["n"]:
            db.delgame(uid, "guess"); db.x("UPDATE users SET coins=coins+20 WHERE id=?", (uid,)); await award(context, uid, xp=15)
            await update.effective_message.reply_text("🎉 درست! +20💰", reply_markup=back_kb()); return True
        if g["tries"] <= 0:
            db.delgame(uid, "guess"); await update.effective_message.reply_text(f"😅 تمام! عدد {g['n']} بود.", reply_markup=back_kb()); return True
        db.setgame(uid, "guess", g)
        await update.effective_message.reply_text(f"{'⬆️ بالاتر' if n < g['n'] else '⬇️ پایین‌تر'} | فرصت: {g['tries']}"); return True
    g = db.game(uid, "hang")
    if g and len(text.strip()) == 1:
        ch = text.strip()
        if ch in g["w"]:
            if ch not in g["ok"]:
                g["ok"].append(ch)
        elif ch not in g["bad"]:
            g["bad"].append(ch); g["left"] -= 1
        if all(x in g["ok"] for x in g["w"]):
            db.delgame(uid, "hang"); db.x("UPDATE users SET coins=coins+25 WHERE id=?", (uid,)); await award(context, uid, xp=15)
            await update.effective_message.reply_text(f"🎉 کلمه «{g['w']}»! +25💰", reply_markup=back_kb()); return True
        if g["left"] <= 0:
            db.delgame(uid, "hang"); await update.effective_message.reply_text(f"💀 باختی! کلمه «{g['w']}»", reply_markup=back_kb()); return True
        db.setgame(uid, "hang", g)
        await update.effective_message.reply_text(_hang_show(g)); return True
    g = db.game(uid, "math")
    if g and re.fullmatch(r"-?\d+", t):
        ok = int(t) == g["ans"]
        g["score"] += ok; g["round"] += 1
        if g["round"] > 3:
            db.delgame(uid, "math"); reward = g["score"] * 8
            db.x("UPDATE users SET coins=coins+? WHERE id=?", (reward, uid)); await award(context, uid, xp=g["score"] * 5)
            await update.effective_message.reply_text(f"🏁 پایان! {g['score']}/3 → +{reward}💰", reply_markup=back_kb()); return True
        a, b, op = random.randint(2, 40), random.randint(2, 15), random.choice(["+", "-", "*"])
        g["ans"] = {"+": a + b, "-": a - b, "*": a * b}[op]
        db.setgame(uid, "math", g)
        await update.effective_message.reply_text(f"{'✅' if ok else '❌'} مرحله {g['round']}: {a} {op} {b} = ?"); return True
    g = db.game(uid, "riddle")
    if g:
        a = g["a"].replace(" ", "").replace("‌", "")
        tx = text.replace(" ", "").replace("‌", "")
        ok = g["a"] in text or a in tx
        db.delgame(uid, "riddle")
        if ok:
            db.x("UPDATE users SET coins=coins+10 WHERE id=?", (uid,)); await award(context, uid, xp=8)
        await update.effective_message.reply_text("🎉 درست! +10💰" if ok else "🙈 جواب: " + g["a"], reply_markup=back_kb()); return True
    return False

# ---------------- tools ----------------
async def tool_calc(update, context, text=None):
    if not text:
        set_mode(context, "calc"); await update.effective_message.reply_text("🔢 عبارت را بفرست (sqrt, sin, log, ^):", reply_markup=back_kb()); return
    v = safe_calc(text)
    await update.effective_message.reply_text(f"🧮 {v}" if v is not None else "⚠️ نفهمیدم.", reply_markup=back_kb())

async def tool_unit(update, context, text=None):
    if not text:
        set_mode(context, "unit"); await update.effective_message.reply_text("📐 مثال: 10 km mi | 30 c f", reply_markup=back_kb()); return
    await update.effective_message.reply_text(conv_unit(text) or "⚠️ نفهمیدم.", reply_markup=back_kb())

async def tool_date(update, context, text=None):
    if not text:
        set_mode(context, "date"); await update.effective_message.reply_text("📅 تاریخ: 1405/10/03 یا 2026-12-24", reply_markup=back_kb()); return
    t = norm(text).strip().replace("-", "/")
    p = [int(x) for x in t.split("/") if x.isdigit()]
    if len(p) != 3:
        await update.effective_message.reply_text("⚠️ فرمت سال/ماه/روز"); return
    y, mo, d = p
    try:
        if y > 1700:
            gy, gm, gd = y, mo, d; jy, jm, jd = to_jalali(y, mo, d)
        else:
            jy, jm, jd = y, mo, d; gy, gm, gd = j2g(y, mo, d)
        iy, im, idd = g2i(gy, gm, gd)
        wd = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"][date(gy, gm, gd).weekday()]
        await update.effective_message.reply_text(f"📅 شمسی: {jy}/{jm:02d}/{jd:02d}\n🌍 میلادی: {gy}/{gm:02d}/{gd:02d}\n🌙 قمری(تقریبی): {iy}/{im:02d}/{idd:02d}\n📆 {wd}", reply_markup=back_kb())
    except Exception:
        await update.effective_message.reply_text("⚠️ تاریخ نامعتبر.", reply_markup=back_kb())

async def tool_age(update, context, text=None):
    if not text:
        set_mode(context, "age"); await update.effective_message.reply_text("🎂 تولدت (شمسی): 1380/05/15", reply_markup=back_kb()); return
    try:
        y, mo, d = [int(x) for x in norm(text).replace("-", "/").split("/")]
        gy, gm, gd = j2g(y, mo, d)
        b = date(gy, gm, gd); n = datetime.now(TEHRAN).date()
        days = (n - b).days
        try:
            nb = date(n.year, gm, gd)
        except ValueError:
            nb = date(n.year, gm, 28)
        if nb < n:
            try:
                nb = date(n.year + 1, gm, gd)
            except ValueError:
                nb = date(n.year + 1, gm, 28)
        await update.effective_message.reply_text(f"🎂 سن: ~{days // 365} سال\n📆 {days:,} روز زندگی\n⏳ تولد بعدی: {(nb - n).days} روز", reply_markup=back_kb())
    except Exception:
        await update.effective_message.reply_text("⚠️ فرمت: 1380/05/15", reply_markup=back_kb())

async def tool_pass(update, context, text=None):
    n = int(norm(text)) if text and norm(text).isdigit() else 16
    n = max(8, min(64, n))
    p = "".join(secrets.choice(string.ascii_letters + string.digits + "!@#$%^&*") for _ in range(n))
    await update.effective_message.reply_text(f"🔐 رمز امن:\n{p}", reply_markup=back_kb())

async def tool_enc_menu(update, context, d="e"):
    await update.effective_message.reply_text("🧬 کدگذاری:", reply_markup=kb([
        [(t, f"enc:{d}:{k}") for k, t in [("b64", "Base64"), ("morse", "مورس"), ("hex", "هگز")]],
        [(t, f"enc:{d}:{k}") for k, t in [("bin", "باینری"), ("rot13", "ROT13"), ("caesar", "سزار")]],
        [("🔙 منو", "m:tools")]]))

async def tool_num2fa(update, context, text=None):
    if not text:
        set_mode(context, "n2f"); await update.effective_message.reply_text("🔢 عدد را بفرست:", reply_markup=back_kb()); return
    try:
        await update.effective_message.reply_text("📝 " + num2fa(int(norm(text))), reply_markup=back_kb())
    except Exception:
        await update.effective_message.reply_text("⚠️ عدد صحیح بفرست.")

async def tool_count(update, context, text=None):
    if not text:
        set_mode(context, "count"); await update.effective_message.reply_text("📊 متن را بفرست:", reply_markup=back_kb()); return
    await update.effective_message.reply_text(f"📊 کاراکتر: {len(text)} | بدون فاصله: {len(text.replace(' ', ''))} | کلمه: {len(text.split())} | خط: {text.count(chr(10)) + 1}", reply_markup=back_kb())

async def tool_clock(update, context):
    n = datetime.now(timezone.utc)
    await update.effective_message.reply_text("🌍 ساعت جهانی:\n" + "\n".join(f"• {c}: {(n + timedelta(hours=h)).strftime('%H:%M')}" for c, h in CITIES), reply_markup=back_kb())

async def tool_color(update, context, text=None):
    if not text:
        pal = ["#" + "".join(random.choice("0123456789ABCDEF") for _ in range(6)) for _ in range(5)]
        await update.effective_message.reply_text("🎨 پالت:\n" + " | ".join(pal) + "\nیا هگز بفرست:", reply_markup=back_kb())
        set_mode(context, "color"); return
    await update.effective_message.reply_text(hex2rgb(text) or "⚠️ هگز نامعتبر.", reply_markup=back_kb())

async def _api_tool(update, context, text, mode, fn, need_text=True):
    if need_text and not text:
        set_mode(context, mode); await update.effective_message.reply_text("بفرست:", reply_markup=back_kb()); return
    w = await update.effective_message.reply_text("⏳ دریافت...")
    try:
        out = await fn(text) if need_text else await fn()
        await safe_delete(w)
        await send_long(update.effective_message, str(out))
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
        set_mode(context, "tr"); await update.effective_message.reply_text("🌐 متن را بفرست:", reply_markup=back_kb()); return
    w = await update.effective_message.reply_text("🌐 ترجمه...")
    try:
        try:
            out = await ai_raw([{"role": "system", "content": AI_MAGIC["tr"][1]}, {"role": "user", "content": text}], 900)
        except Exception:
            out = await wx_tr(text)
        await safe_delete(w)
        await send_long(update.effective_message, out)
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
    await update.effective_message.reply_text("📰 منبع:", reply_markup=kb([[("بی‌بی‌سی", "news:bbc"), ("زومیت", "news:zoomit"), ("ایسنا", "news:isna")], [("🔙", "m:tools")]]))

async def tool_news(update, context, src):
    w = await update.effective_message.reply_text("📰 دریافت...")
    try:
        out = await wx_news(src)
        await safe_delete(w)
        await send_long(update.effective_message, out)
    except Exception:
        try:
            await w.edit_text("⚠️ ناموفق.")
        except Exception:
            pass

async def tool_qr(update, context, text=None):
    if not text:
        set_mode(context, "qr"); await update.effective_message.reply_text("📱 متن/لینک برای QR:", reply_markup=back_kb()); return
    try:
        await update.effective_message.reply_photo(await wx_qr(text), caption="📱 QR")
    except Exception:
        await update.effective_message.reply_text("⚠️ QR ناموفق.")

async def tool_fin_menu(update, context):
    await update.effective_message.reply_text("💰 ابزار مالی:\n/loan مبلغ نرخ٪ سال\n/off قیمت درصد\n/percent عدد درصد\n/bmi قدcm وزنkg\n/water وزنkg", reply_markup=back_kb())

async def tool_loan(update, context, text):
    try:
        a = norm(text).split()
        p, r, y = float(a[0]), float(a[1]) / 1200, int(a[2]) * 12
        q = p * r * (1 + r) ** y / ((1 + r) ** y - 1) if r else p / y
        await update.effective_message.reply_text(f"🏦 قسط ماهانه: {q:,.0f}\nجمع: {q * y:,.0f}\nسود: {q * y - p:,.0f}", reply_markup=back_kb())
    except Exception:
        await update.effective_message.reply_text("فرمت: /loan 100000000 23 3")

async def tool_off(update, context, text):
    try:
        a = norm(text).split(); p, d = float(a[0]), float(a[1])
        await update.effective_message.reply_text(f"🏷 تخفیف: {p * d / 100:,.0f}\nنهایی: {p * (1 - d / 100):,.0f}", reply_markup=back_kb())
    except Exception:
        await update.effective_message.reply_text("فرمت: /off 500000 30")

async def tool_percent(update, context, text):
    try:
        a = norm(text).split(); x, y = float(a[0]), float(a[1])
        await update.effective_message.reply_text(f"٪ {y} از {x} = {x * y / 100:,.2f}", reply_markup=back_kb())
    except Exception:
        await update.effective_message.reply_text("فرمت: /percent 200 15")

async def tool_bmi(update, context, text):
    try:
        a = norm(text).split(); h, w = float(a[0]) / 100, float(a[1]); b = w / h ** 2
        s = "لاغر" if b < 18.5 else "نرمال ✅" if b < 25 else "اضافه‌وزن" if b < 30 else "چاق"
        await update.effective_message.reply_text(f"⚖️ BMI: {b:.1f} — {s}", reply_markup=back_kb())
    except Exception:
        await update.effective_message.reply_text("فرمت: /bmi 175 70")

async def tool_water(update, context, text):
    try:
        await update.effective_message.reply_text(f"💧 آب روزانه: {float(norm(text)) * 0.033:.1f} لیتر", reply_markup=back_kb())
    except Exception:
        await update.effective_message.reply_text("فرمت: /water 70")

# ---------------- support ----------------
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
    await update.effective_message.reply_text(f"🎫 تیکت #{tid} باز شد ({cat}).\nپیامت را بفرست؛ پاسخ را همین‌جا می‌گیری.", reply_markup=support_kb())

async def support_relay(update, context, uid, tid, m):
    try:
        await context.bot.send_message(uid, f"📨 پاسخ پشتیبانی (تیکت #{tid}):")
        await context.bot.copy_message(uid, ADMIN_ID, m.message_id)
        db.x("INSERT INTO tmsgs(tid,uid,role,text,ts) VALUES(?,?,?,?,?)", (tid, ADMIN_ID, "admin", m.text or m.caption or "[رسانه]", now_iso()))
        db.ticket_touch(tid)
        db.log(uid, "reply", f"تیکت #{tid}")
        await m.reply_text("✅ ارسال شد.")
    except Forbidden:
        db.x("UPDATE users SET blocked=1 WHERE id=?", (uid,)); db.log(uid, "leave", "مسدود")
        await m.reply_text("⚠️ کاربر ربات را مسدود کرده.")

async def support_close(update, context, tid):
    uid = db.one("SELECT uid FROM tickets WHERE id=?", (tid,))
    db.ticket_close(tid)
    if uid:
        try:
            await context.bot.send_message(uid, "🔚 تیکت بسته شد. چه امتیازی می‌دهی؟", reply_markup=kb([[("⭐" * i, f"rate:{tid}:{i}") for i in range(1, 6)]]))
        except Exception:
            pass

async def support_rate(update, context, tid, n):
    db.x("UPDATE tickets SET rating=? WHERE id=?", (n, tid))
    await update.effective_message.reply_text("🙏 ممنون از امتیازت! " + "⭐" * n, reply_markup=back_kb())

async def support_transcript(update, context, tid):
    rows = db.rows("SELECT * FROM tmsgs WHERE tid=? ORDER BY id", (tid,))
    txt = f"رونوشت تیکت #{tid}\n" + "\n".join(f"[{fa_time(r['ts'])}] {'کاربر' if r['role'] == 'user' else 'پشتیبانی'}: {r['text']}" for r in rows)
    await update.effective_message.reply_document(InputFile(txt.encode(), filename=f"ticket_{tid}.txt"))

# ---------------- desk ----------------
async def desk_note(update, context, text=None):
    if not text:
        set_mode(context, "note"); await update.effective_message.reply_text("📝 متن یادداشت را بفرست:", reply_markup=back_kb()); return
    db.x("INSERT INTO notes(uid,text,ts) VALUES(?,?,?)", (update.effective_user.id, text, now_iso()))
    await update.effective_message.reply_text("📝 ذخیره شد.", reply_markup=back_kb())

async def desk_notes(update, context):
    rows = db.rows("SELECT * FROM notes WHERE uid=? ORDER BY id DESC LIMIT 15", (update.effective_user.id,))
    if not rows:
        await update.effective_message.reply_text("📝 یادداشتی نیست.", reply_markup=back_kb()); return
    await update.effective_message.reply_text("\n".join(f"#{r['id']} {r['text']}" for r in rows), reply_markup=kb([[("🗑 حذف آخرین", "p:delnote")], [("🔙", "m:desk")]]))

async def desk_todo(update, context, text=None):
    if not text:
        set_mode(context, "todo"); await update.effective_message.reply_text("✅ متن کار را بفرست:", reply_markup=back_kb()); return
    db.x("INSERT INTO todos(uid,text,ts) VALUES(?,?,?)", (update.effective_user.id, text, now_iso()))
    await desk_todos(update, context)

async def desk_todos(update, context):
    rows = db.rows("SELECT * FROM todos WHERE uid=? AND done=0 ORDER BY id DESC LIMIT 12", (update.effective_user.id,))
    if not rows:
        await update.effective_message.reply_text("✅ کاری نمانده!", reply_markup=back_kb()); return
    await update.effective_message.reply_text("✅ کارها (بزن انجام شود):", reply_markup=kb([[(f"⬜ {r['text'][:24]}", f"todo:{r['id']}")] for r in rows] + [[("🔙", "m:desk")]]))

async def desk_todo_done(update, context, tid):
    db.x("UPDATE todos SET done=1 WHERE id=? AND uid=?", (tid, update.effective_user.id))
    await award(context, update.effective_user.id, xp=3)
    await update.effective_message.reply_text("✅ انجام شد! +3XP", reply_markup=back_kb())

async def desk_cost(update, context, text=None):
    if not text:
        set_mode(context, "cost"); await update.effective_message.reply_text("💸 مبلغ و دسته: 50000 غذا", reply_markup=back_kb()); return
    a = norm(text).split()
    try:
        amt = float(a[0])
    except Exception:
        await update.effective_message.reply_text("⚠️ مبلغ عددی نیست."); return
    db.x("INSERT INTO costs(uid,amount,cat,ts) VALUES(?,?,?,?)", (update.effective_user.id, amt, " ".join(a[1:]) or "سایر", now_iso()))
    await update.effective_message.reply_text("💸 ثبت شد.", reply_markup=back_kb())

async def desk_costs(update, context):
    rows = db.rows("SELECT cat,SUM(amount) s FROM costs WHERE uid=? GROUP BY cat ORDER BY s DESC", (update.effective_user.id,))
    tot = sum(r["s"] for r in rows)
    await update.effective_message.reply_text("💸 خرج‌ها:\n" + ("\n".join(f"• {r['cat']}: {r['s']:,.0f}" for r in rows) or "—") + f"\nجمع: {tot:,.0f}", reply_markup=back_kb())

async def desk_habit(update, context, text=None):
    if not text:
        set_mode(context, "habit"); await update.effective_message.reply_text("🔁 نام عادت را بفرست:", reply_markup=back_kb()); return
    db.x("INSERT INTO habits(uid,name) VALUES(?,?)", (update.effective_user.id, text))
    await desk_habits(update, context)

async def desk_habits(update, context):
    rows = db.rows("SELECT * FROM habits WHERE uid=? LIMIT 10", (update.effective_user.id,))
    if not rows:
        await update.effective_message.reply_text("🔁 عادتی نیست.", reply_markup=back_kb()); return
    await update.effective_message.reply_text("🔁 عادت‌ها (امروز بزن ✅):", reply_markup=kb([[(f"{r['name']} 🔥{r['streak']}", f"hab:{r['id']}")] for r in rows] + [[("🔙", "m:desk")]]))

async def desk_habit_check(update, context, hid):
    uid = update.effective_user.id
    r = db.c.execute("SELECT * FROM habits WHERE id=? AND uid=?", (hid, uid)).fetchone()
    if not r:
        return
    t = today()
    if r["last"] == t:
        await update.effective_message.reply_text("امروز زدی ✅", reply_markup=back_kb()); return
    y = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    st = r["streak"] + 1 if r["last"] == y else 1
    db.x("UPDATE habits SET streak=?,last=? WHERE id=?", (st, t, hid))
    await award(context, uid, xp=5, coins=5)
    await update.effective_message.reply_text(f"🔥 {r['name']} — استریک {st}! +5💰", reply_markup=back_kb())

async def desk_remind(update, context, text=None):
    if not text:
        set_mode(context, "remind"); await update.effective_message.reply_text("⏰ مثال:\n10m متن\n14:30 متن\n1405/10/05 12:00 متن", reply_markup=back_kb()); return
    p = parse_when(text)
    if not p:
        await update.effective_message.reply_text("⚠️ فرمت نفهمیدم."); return
    due, txt = p
    db.x("INSERT INTO reminders(uid,due,text,kind) VALUES(?,?,?,'remind')", (update.effective_user.id, due, txt))
    await update.effective_message.reply_text(f"⏰ تنظیم شد: {fa_time(datetime.fromtimestamp(due, timezone.utc).isoformat())}", reply_markup=back_kb())

async def desk_reminds(update, context):
    rows = db.rows("SELECT * FROM reminders WHERE uid=? ORDER BY due LIMIT 12", (update.effective_user.id,))
    if not rows:
        await update.effective_message.reply_text("⏰ یادآوری نیست.", reply_markup=back_kb()); return
    await update.effective_message.reply_text("⏰ یادآورها:", reply_markup=kb([[(f"🗑 {r['text'][:18]}", f"rem:{r['id']}")] for r in rows] + [[("🔙", "m:desk")]]))

async def desk_capsule(update, context, text=None):
    if not text:
        set_mode(context, "capsule"); await update.effective_message.reply_text("💌 نامه به آینده:\n1405/12/29 12:00 متن", reply_markup=back_kb()); return
    p = parse_when(text)
    if not p or p[0] < time.time() + 3600:
        await update.effective_message.reply_text("⚠️ حداقل ۱ ساعت بعد."); return
    db.x("INSERT INTO reminders(uid,due,text,kind) VALUES(?,?,?,'capsule')", (update.effective_user.id, p[0], p[1]))
    await update.effective_message.reply_text("💌 کپسول زمان بسته شد! در موعد مقرر می‌رسد.", reply_markup=back_kb())

# ---------------- economy ----------------
async def eco_daily(update, context):
    uid = update.effective_user.id
    r = db.get(uid); t = today()
    if db.pref(uid, "bonus") == t:
        await update.effective_message.reply_text("🎁 امروز گرفتی! فردا بیا.", reply_markup=back_kb()); return
    amt = 20 + random.randint(0, 30) + min(r["streak"], 30)
    db.setpref(uid, "bonus", t)
    db.x("UPDATE users SET coins=coins+? WHERE id=?", (amt, uid))
    await award(context, uid, xp=5)
    await update.effective_message.reply_text(f"🎁 +{amt}💰 (استریک {r['streak']} روز)", reply_markup=back_kb())

async def eco_shop(update, context):
    await update.effective_message.reply_text(f"🛍 فروشگاه | 💰 {db.get(update.effective_user.id)['coins']}", reply_markup=kb([
        [("🏷 لقب دلخواه — 500💰", "shop:title"), ("⚡ XP دوبرابر ۲۴ساعته — 300💰", "shop:boost")],
        [("➕ سهمیه اضافه — 200💰", "shop:quota"), ("🎖 مدال طلایی — 1000💰", "shop:badge")],
        [("🔙 منو", "m:main")]]))

async def eco_buy(update, context, item):
    uid = update.effective_user.id
    r = db.get(uid)
    if item == "quota":
        await update.effective_message.reply_text("♾ ربات نامحدود است؛ سهمیه اضافه لازم نیست! سکه‌ات کم نشد.", reply_markup=back_kb())
        return
    cost = {"title": 500, "boost": 300, "badge": 1000}.get(item)
    if cost is None:
        return
    if r["coins"] < cost:
        await update.effective_message.reply_text("💰 کافی نیست!", reply_markup=back_kb()); return
    if item == "title":
        set_mode(context, "shop_title"); await update.effective_message.reply_text("🏷 لقبت را بفرست (۲۴ کاراکتر):", reply_markup=back_kb()); return
    db.x("UPDATE users SET coins=coins-? WHERE id=?", (cost, uid))
    if item == "boost":
        db.setpref(uid, "boost", time.time() + 86400)
    if item == "badge":
        db.x("UPDATE users SET badges=badges||' 🥇' WHERE id=?", (uid,))
    await update.effective_message.reply_text("✅ خرید انجام شد!", reply_markup=back_kb())

async def eco_give(update, context, text):
    try:
        a = norm(text).split(); to, amt = int(a[0]), int(a[1])
        me = update.effective_user.id
        if amt < 10 or me == to or not db.get(to):
            raise ValueError
        if db.get(me)["coins"] < amt:
            await update.effective_message.reply_text("💰 کافی نیست."); return
        db.c.execute("UPDATE users SET coins=coins-? WHERE id=?", (amt, me))
        db.c.execute("UPDATE users SET coins=coins+? WHERE id=?", (amt, to))
        db.commit()
        db.log(me, "coin", f"حواله {amt} به {to}")
        await update.effective_message.reply_text("✅ حواله شد.")
        try:
            await context.bot.send_message(to, f"💰 {amt} سکه هدیه گرفتی!")
        except Exception:
            pass
    except Exception:
        await update.effective_message.reply_text("⚠️ /give شناسه مقدار (حداقل ۱۰)")

async def eco_top(update, context, kind="xp"):
    col = {"xp": "xp", "coins": "coins", "refs": "refs", "streak": "streak"}[kind]
    fa = {"xp": "🧠 XP", "coins": "💰 سکه", "refs": "🤝 رفرال", "streak": "🔥 استریک"}
    rows = db.rows(f"SELECT name,{col} v FROM users ORDER BY {col} DESC LIMIT 10")
    txt = f"🏆 برترین‌ها — {fa[kind]}\n" + "\n".join(f"{i + 1}. {r['name']} — {r['v']}" for i, r in enumerate(rows))
    await update.effective_message.reply_text(txt, reply_markup=kb([[("🧠", "top:xp"), ("💰", "top:coins"), ("🤝", "top:refs"), ("🔥", "top:streak")], [("🔙", "m:main")]]))

async def eco_ref(update, context):
    un = BOT_USERNAME_CACHE
    if not un:
        me = await context.bot.get_me()
        un = me.username or ""
    await update.effective_message.reply_text(f"🔗 لینک رفرال تو:\nhttps://t.me/{un}?start=ref_{update.effective_user.id}\nهر دعوت = 50💰+30XP", reply_markup=back_kb())

# ---------------- mode text dispatcher ----------------
async def handle_mode_text(update, context, mode, text):
    """حالت‌های متنی غیرادمین؛ اگر مصرف شد True."""
    clear_mode(context)
    if mode == "calc":
        await tool_calc(update, context, text); return True
    if mode == "unit":
        await tool_unit(update, context, text); return True
    if mode == "date":
        await tool_date(update, context, text); return True
    if mode == "age":
        await tool_age(update, context, text); return True
    if mode == "n2f":
        await tool_num2fa(update, context, text); return True
    if mode == "count":
        await tool_count(update, context, text); return True
    if mode == "color":
        await tool_color(update, context, text); return True
    if mode == "weather":
        await tool_weather(update, context, text); return True
    if mode == "wiki":
        await tool_wiki(update, context, text); return True
    if mode == "search":
        await tool_search(update, context, text); return True
    if mode == "tr":
        await tool_tr(update, context, text); return True
    if mode == "dict":
        await tool_dict(update, context, text); return True
    if mode == "short":
        await tool_short(update, context, text); return True
    if mode == "qr":
        await tool_qr(update, context, text); return True
    if mode == "note":
        await desk_note(update, context, text); return True
    if mode == "todo":
        await desk_todo(update, context, text); return True
    if mode == "cost":
        await desk_cost(update, context, text); return True
    if mode == "habit":
        await desk_habit(update, context, text); return True
    if mode == "remind":
        await desk_remind(update, context, text); return True
    if mode == "capsule":
        await desk_capsule(update, context, text); return True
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
    if mode == "shop_title":
        if len(text) <= 24:
            db.x("UPDATE users SET title=? WHERE id=?", (text, update.effective_user.id))
            await update.effective_message.reply_text("🏷 لقب ثبت شد!", reply_markup=back_kb())
        else:
            await update.effective_message.reply_text("⚠️ حداکثر ۲۴ کاراکتر.", reply_markup=back_kb())
        return True
    if mode.startswith("enc:"):
        _, d, k = mode.split(":")
        v = enc_dec(text, k, d)
        await update.effective_message.reply_text(v or "⚠️ ناموفق.", reply_markup=back_kb()); return True
    if mode.startswith("ai:"):
        await ai_magic_flow(update, context, mode[3:], text); return True
    return False

# ---------------- checker loop (سبک برای رم ۱۲۸MB) ----------------
async def checker_loop(app):
    cycle = 0
    while True:
        try:
            now = time.time()
            for r in db.rows("SELECT * FROM reminders WHERE due<=? ORDER BY due LIMIT 50", (now,)):
                icon = "💌 کپسول زمان از گذشته!" if r["kind"] == "capsule" else "⏰ یادآور!"
                try:
                    await app.bot.send_message(r["uid"], f"{icon}\n{r['text']}")
                except RetryAfter as e:
                    await asyncio.sleep(e.retry_after + 1)
                    try:
                        await app.bot.send_message(r["uid"], f"{icon}\n{r['text']}")
                    except Exception:
                        pass
                except Forbidden:
                    db.x("UPDATE users SET blocked=1 WHERE id=?", (r["uid"],))
                except Exception:
                    pass
                db.x("DELETE FROM reminders WHERE id=?", (r["id"],))
            n = datetime.now(TEHRAN); t = today()
            if n.hour == 8 and db.kv("last_daily") != t:
                db.setkv("last_daily", t)
                off = 0
                while True:
                    ids = db.rows("SELECT id FROM users WHERE blocked=0 AND banned=0 ORDER BY id LIMIT 200 OFFSET ?", (off,))
                    if not ids:
                        break
                    for row in ids:
                        if db.pref(row["id"], "daily", 0):
                            try:
                                await app.bot.send_message(row["id"], f"🌅 بسته صبحگاهی\n🔮 {random.choice(HAFEZ)[0]}\n💡 {random.choice(FACTS)}")
                            except Forbidden:
                                db.x("UPDATE users SET blocked=1 WHERE id=?", (row["id"],))
                            except Exception:
                                pass
                            await asyncio.sleep(0.12)
                    off += 200
            cycle += 1
            if cycle % 10 == 0:
                cleanup_media()
                db.x("DELETE FROM games WHERE ts < ?", ((datetime.now(timezone.utc) - timedelta(days=7)).isoformat(timespec="seconds"),))
                gc_now()
        except Exception as e:
            logging.warning("checker: %s", e)
        await asyncio.sleep(30)

# ============================================================
# پایان قسمت ۳ — قسمت ۴ (منوها / روتر / تنظیمات فکر / ادمین)
# را دقیقاً زیر این خط پیست کن.
# ============================================================# ============================================================
# PART 4 — MENUS / ROUTER / SETTINGS / ADMIN  (قسمت ۴/۵)
# ============================================================
HELP_FULL = (
    f"📖 راهنمای {BOT_NAME} {BOT_VERSION}\n"
    "💬 فقط حرف بزن؛ جواب می‌گیری.\n"
    "🎨 /imagine توضیح — ساخت عکس\n"
    "🎞 /gif توضیح — ساخت GIF واقعی\n"
    "🎭 /sticker توضیح — ساخت استیکر\n"
    "🧩 /quad توضیح — ۴ نسخه\n"
    "🔊 /say متن — تبدیل به صدا\n"
    "🧠 /think — فکر کردن قبل جواب | /think deep — تحلیل عمیق دوبل\n"
    "🎮 /games بازی‌ها | /guess /rps /ttt /hang /quiz /mathg /rpg /story\n"
    "🧰 /tools ابزارها | /calc /unit /dateconv /age /pass /encode /decode /num2fa /count /clock /color\n"
    "🌐 /weather شهر | /price | /news | /wiki عبارت | /search عبارت | /tr متن | /dict کلمه | /short لینک | /qr متن\n"
    "💰 /loan /off /percent /bmi /water\n"
    "👤 /profile | /daily | /top | /shop | /give id مقدار\n"
    "📝 /note متن | /notes | /todo متن | /todos | /cost مبلغ دسته | /costs | /habit نام | /habits\n"
    "⏰ /remind 10m متن | /reminds | /capsule تاریخ متن\n"
    "🆘 /support پشتیبانی\n"
    "🧠 /clear حافظه | /cancel خروج از حالت | /id | /stop\n"
    "🦁 /beast حالت قدرتمند\n"
    "ادمین: /admin /status /to /close /ban /unban /whois /stats /grant /canned /quick /transcript\n"
)

def games_kb():
    return kb([
        [("🎯 حدس عدد", "g:guess"), ("✊ سنگ‌کاغذ‌قیچی", "g:rps")],
        [("⭕ دوز با AI", "g:ttt"), ("🔤 حدس کلمه", "g:hang")],
        [("🧠 کوییز", "g:quiz"), ("🧮 چالش ریاضی", "g:math")],
        [("⚔️ RPG", "g:rpg"), ("📖 داستان تعاملی", "g:story")],
        [("🎲 تاس", "g:dice"), ("🎰 شرط", "g:bet")],
        [("🔮 فال حافظ", "g:fal"), ("😂 جوک", "g:joke")],
        [("💡 دانستنی", "g:fact"), ("🤔 چیستان", "g:riddle")],
        [("🔙 منو", "m:main")],
    ])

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
        [("🔙 منو", "m:main")],
    ])

def desk_kb():
    return kb([
        [("📝 یادداشت", "p:note"), ("📃 یادداشت‌ها", "p:notes")],
        [("✅ کارها", "p:todo"), ("💸 خرج‌ها", "p:cost")],
        [("🔁 عادت‌ها", "p:habit"), ("⏰ یادآورها", "p:rem")],
        [("💌 کپسول زمان", "p:cap")],
        [("🔙 منو", "m:main")],
    ])

def magic_kb():
    keys = list(AI_MAGIC)
    rows = [[(AI_MAGIC[k][0], "ai:" + k) for k in keys[i:i + 2]] for i in range(0, len(keys), 2)]
    rows.append([("🔙 منو", "m:main")])
    return kb(rows)

def set_kb(uid):
    p = db.pref(uid, "persona", "default")
    v = db.pref(uid, "voice", 0)
    d = db.pref(uid, "daily", 0)
    b = db.pref(uid, "beast", 0)
    th = int(db.pref(uid, "think", THINK_DEFAULT))
    dp = int(db.pref(uid, "deep", 0))
    ge = db.pref(uid, "gif_engine", "frames")
    gs = db.pref(uid, "gspeed", 120)
    gf = db.pref(uid, "geffect", "zoom")
    return kb([
        [("🎭 شخصیت: " + PERSONAS.get(p, PERSONAS["default"])[0], "set:persona")],
        [("🧠 فکر کردن: " + ("روشن" if th else "خاموش"), "set:think"),
         ("🔬 تحلیل عمیق: " + ("روشن" if dp else "خاموش"), "set:deep")],
        [("🔊 صوتی: " + ("روشن" if v else "خاموش"), "set:voice"), ("🌅 صبح: " + ("روشن" if d else "خاموش"), "set:daily")],
        [("🦁 BEAST: " + ("روشن" if b else "خاموش"), "set:beast")],
        [("🎞 موتور GIF: " + ("ویدیوی AI" if ge == "replicate" else "فریم AI"), "set:gengine"), ("⏱ " + str(gs) + "ms", "set:gspeed")],
        [("✨ افکت: " + str(gf), "set:geffect")],
        [("🏷 لقب (فروشگاه)", "shop:title")],
        [("🔙 منو", "m:main")],
    ])

def admin_kb():
    sup = "🟢 آنلاین" if db.kv("sup", "online") == "online" else "🔴 آفلاین"
    return kb([
        [("📊 آمار", "a:stats"), ("👥 کاربران", "a:users")],
        [("📋 ورود/خروج", "a:events"), ("🎫 تیکت‌ها", "a:tickets")],
        [("📣 همگانی", "a:bc"), ("⚙️ سقف", "a:limit")],
        [("🚫 بن", "a:ban"), ("✅ آنبن", "a:unban")],
        [("🔎 پرونده", "a:whois"), ("💰 هدیه سکه", "a:gcoin")],
        [("🧠 هدیه XP", "a:gxp"), (sup, "a:status")],
        [("🔧 تعمیر: " + ("روشن" if db.kv("maint") == "1" else "خاموش"), "a:maint")],
        [("📢 کانال: " + (db.kv("channel") or "ندارد"), "a:channel")],
        [("✏️ خوش‌آمد", "a:welcome"), ("📜 قوانین", "a:rules")],
        [("📈 گزارش: " + ("روشن" if db.kv("report") == "1" else "خاموش"), "a:report")],
        [("📮 پاسخ آماده", "a:canned")],
        [("🔙 منو", "m:main")],
    ])

def stats_text():
    t = today()
    users = db.one("SELECT COUNT(*) FROM users")
    active = db.one("SELECT COUNT(*) FROM users WHERE last_seen LIKE ?", (t + "%",))
    blocked = db.one("SELECT COUNT(*) FROM users WHERE blocked=1")
    banned = db.one("SELECT COUNT(*) FROM users WHERE banned=1")
    msgs = db.one("SELECT COALESCE(SUM(msgs),0) FROM users")
    open_t = db.one("SELECT COUNT(*) FROM tickets WHERE status='open'")
    sat = db.one("SELECT ROUND(AVG(rating),2) FROM tickets WHERE rating>0") or "—"
    errs = db.one("SELECT COUNT(*) FROM events WHERE kind='error'")
    return (
        f"📊 آمار {BOT_NAME} {BOT_VERSION}\n"
        f"👥 کاربران: {users}\n"
        f"🟢 فعال امروز: {active}\n"
        f"🔴 مسدود: {blocked} | 🚫 بن: {banned}\n"
        f"📨 پیام‌ها: {msgs}\n"
        f"🎫 تیکت باز: {open_t}\n"
        f"⭐ رضایت: {sat}\n"
        f"🤖 AI: {db.kv('ai_calls', '0')} | 🎨 عکس: {db.kv('img_calls', '0')} | 🎞 GIF: {db.kv('gif_calls', '0')}\n"
        f"⚠️ خطا: {errs}\n"
        f"⏱ آپ‌تایم: {uptime_text()}\n⏰ {now_fa()}"
    )

def users_text():
    rows = db.rows("SELECT * FROM users ORDER BY last_seen DESC LIMIT 10")
    return "👥 اخیر:\n" + "\n".join(
        f"{'🔴' if r['blocked'] else '🟢'} {r['name']} 🆔{r['id']} 💰{r['coins']} 🧠{r['xp']}" for r in rows)

def events_text():
    fa = {"join": "🟢 ورود", "leave": "🔴 خروج", "back": "🔁 برگشت", "support": "🎫 تیکت", "reply": "📨 پاسخ",
          "bc": "📣 همگانی", "error": "⚠️ خطا", "ban": "🚫 بن", "unban": "✅ آزاد", "coin": "💰 سکه", "ref": "🤝 رفرال"}
    return "📋 رویدادها:\n" + "\n".join(
        f"{fa.get(e['kind'], e['kind'])} 🆔{e['uid']} {fa_time(e['ts'])} {e['info']}" for e in db.events(14))

def tickets_text():
    rows = db.rows("SELECT * FROM tickets WHERE status='open' ORDER BY last DESC LIMIT 12")
    return "🎫 باز:\n" + ("\n".join(f"#{r['id']} 🆔{r['uid']} {r['cat']} → /close {r['id']}" for r in rows) or "—")

def offline_answer(t):
    s = (t or "").lower()
    if re.search(r"سلام|درود|hi|hello", s):
        return "سلام! 🌹 چه کمکی بکنم؟"
    if re.search(r"چطوری|خوبی", s):
        return "عالی! 😄 تو چطوری؟"
    if re.search(r"اسمت|کی هستی", s):
        return f"من {BOT_NAME} هستم 🤖"
    if re.search(r"ساعت|time", s):
        return f"🕐 {now_fa()}"
    if re.search(r"تاریخ|امروز|چندمه", s):
        return f"📅 {now_fa()}"
    if re.search(r"ممنون|مرسی|thanks", s):
        return "خواهش! 🙏"
    if re.search(r"بای|خداحافظ", s):
        return "👋 به امید دیدار!"
    if re.search(r"سازنده|developer", s):
        return "سازنده‌ام یک توسعه‌دهنده مستقل است 👨‍💻"
    if re.search(r"نوروز", s):
        n = datetime.now(TEHRAN).date()
        jy, _, _ = to_jalali(n.year, n.month, n.day)
        ny = date(*j2g(jy + 1, 1, 1))
        return f"🌸 تا نوروز {(ny - n).days} روز مانده!"
    return None

async def force_join_ok(update, context):
    ch = db.kv("channel")
    if not ch or db.is_admin(update.effective_user.id):
        return True
    if context.user_data.get("fj"):
        return True
    try:
        m = await context.bot.get_chat_member(ch, update.effective_user.id)
        if m.status in ("member", "administrator", "creator"):
            context.user_data["fj"] = True
            return True
    except Exception:
        return True
    link = ch if ch.startswith("http") else "https://t.me/" + ch.lstrip("@")
    await update.effective_message.reply_text(
        "📢 برای استفاده، اول عضو کانال شو:",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("📢 عضویت در کانال", url=link)],
            [InlineKeyboardButton("✅ بررسی عضویت", callback_data="chk:join")],
        ]),
    )
    return False

# ---------------- think command (قسمت ۵ ثبتش می‌کند) ----------------
async def cmd_think(update, context):
    uid = update.effective_user.id
    a = (context.args[0].lower() if context.args else "")
    if a in ("deep", "عمیق"):
        cur = int(db.pref(uid, "deep", 0))
        db.setpref(uid, "deep", 0 if cur else 1)
        msg = "🔬 تحلیل عمیق: " + ("روشن" if not cur else "خاموش")
    else:
        cur = int(db.pref(uid, "think", THINK_DEFAULT))
        db.setpref(uid, "think", 0 if cur else 1)
        msg = "🧠 فکر کردن قبل جواب: " + ("روشن" if not cur else "خاموش")
    await update.effective_message.reply_text(
        msg + "\n/think — فکر | /think deep — تحلیل عمیق دوبل", reply_markup=set_kb(uid))

# ---------------- admin text modes ----------------
async def admin_mode(update, context, m, mode):
    t = (m.text or "").strip()
    clear_mode(context)
    if mode == "a_bc":
        context.user_data["bc"] = t
        await m.reply_text("📣 پیش‌نمایش:\n" + t[:800], reply_markup=kb([[("همه", "bc:all"), ("فعال امروز", "bc:active")], [("❌ لغو", "bc:no")]]))
        return
    if mode == "a_welcome":
        db.setkv("welcome", t); await m.reply_text("✅ ذخیره شد."); return
    if mode == "a_rules":
        db.setkv("rules", t); await m.reply_text("✅ ذخیره شد."); return
    if mode == "a_channel":
        db.setkv("channel", "" if t == "-" else t); await m.reply_text("✅ کانال: " + (t or "خاموش")); return
    if not norm(t).isdigit():
        await m.reply_text("⚠️ عدد بفرست."); return
    uid = int(norm(t))
    if mode == "a_limit":
        db.setkv("limit", t); await m.reply_text("✅ سقف ثبت شد (فقط آماری؛ ربات نامحدود است)."); return
    if mode == "a_ban":
        if uid != ADMIN_ID:
            db.x("UPDATE users SET banned=1 WHERE id=?", (uid,)); db.log(uid, "ban", "")
        await m.reply_text("🚫"); return
    if mode == "a_unban":
        db.x("UPDATE users SET banned=0 WHERE id=?", (uid,)); db.log(uid, "unban", ""); await m.reply_text("✅"); return
    if mode == "a_gcoin":
        db.x("UPDATE users SET coins=coins+100 WHERE id=?", (uid,)); db.log(uid, "coin", "+100"); await m.reply_text("💰 +100"); return
    if mode == "a_gxp":
        db.x("UPDATE users SET xp=xp+100 WHERE id=?", (uid,)); await m.reply_text("🧠 +100"); return
    if mode == "a_whois":
        r = db.get(uid)
        await m.reply_text(profile_text(r) if r else "نیست."); return

async def do_broadcast(context, text, chat_id, active=False):
    ok = fail = 0
    off = 0
    while True:
        q = "SELECT id FROM users WHERE blocked=0 AND banned=0"
        a = []
        if active:
            q += " AND last_seen LIKE ?"
            a.append(today() + "%")
        q += " ORDER BY id LIMIT 200 OFFSET ?"
        a.append(off)
        rows = db.rows(q, tuple(a))
        if not rows:
            break
        for r in rows:
            uid = r["id"]
            try:
                await context.bot.send_message(uid, "📣 " + text)
                ok += 1
            except RetryAfter as e:
                await asyncio.sleep(e.retry_after + 1)
                try:
                    await context.bot.send_message(uid, "📣 " + text)
                    ok += 1
                except Exception:
                    fail += 1
            except Forbidden:
                db.x("UPDATE users SET blocked=1 WHERE id=?", (uid,)); db.log(uid, "leave", "مسدود هنگام همگانی"); fail += 1
            except Exception:
                fail += 1
            await asyncio.sleep(0.12)
        off += 200
    db.log(ADMIN_ID, "bc", f"{ok}/{fail}")
    await context.bot.send_message(chat_id, f"📣 پایان: ✅{ok} ❌{fail}")

# ---------------- MESSAGE ROUTER ----------------
async def on_message(update, context):
    m = update.effective_message
    if not m or update.edited_message or m.chat.type != "private":
        return
    usr = update.effective_user
    db.upsert(usr)
    db.touch(usr.id)
    touch_day(usr.id)
    uid = usr.id
    r = db.get(uid)
    if r["banned"] and not db.is_admin(uid):
        await m.reply_text("🚫 دسترسی مسدود است.")
        return
    if db.is_admin(uid) and m.reply_to_message:
        mp = db.get_map(m.reply_to_message.message_id)
        if mp:
            await support_relay(update, context, mp["uid"], mp["tid"], m)
            return
    if db.kv("maint") == "1" and not db.is_admin(uid):
        await m.reply_text("🔧 ربات در حالت تعمیر است؛ بعداً بیا 🙏")
        return
    if not await force_join_ok(update, context):
        return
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
        if re.search(r"پشتیبانی|support", t, re.I):
            await support_open(update, context)
            return
        v = safe_calc(t)
        if v is not None:
            await m.reply_text(f"🧮 {v}")
            return
        db.charge(uid)  # فقط آمار؛ هیچ محدودیتی اعمال نمی‌شود
        w = await m.reply_text("🧠 ...")
        try:
            async with user_lock(context, uid):
                boost = (db.pref(uid, "boost", 0) or 0) > time.time()
                out = await ai_chat(uid, t, status_msg=w)
            await safe_delete(w)
            await send_long(m, out)
            await award(context, uid, xp=4 if boost else 2)
            if db.pref(uid, "voice", 0):
                await speak_flow(update, context, out)
        except Exception as e:
            await safe_delete(w)
            off = offline_answer(t)
            if off:
                await m.reply_text(off, reply_markup=back_kb())
            else:
                db.log(uid, "error", f"chat: {e}")
                await escalate_to_support(update, context, "پاسخ هوشمند")
        return
    if m.photo:
        context.user_data["last_mid"] = m.message_id
        if mode in ("gif", "gifphoto"):
            clear_mode(context)
            try:
                data = await tg_bytes(await m.photo[-1].get_file())
                await gif_photo_flow(update, context, data)
            except Exception:
                await escalate_to_support(update, context, "GIF از عکس")
            return
        try:
            data = await tg_bytes(await m.photo[-1].get_file())
        except Exception:
            await m.reply_text("⚠️ دانلود عکس ناموفق.")
            return
        save_media(context, uid, "last_img", data)
        context.user_data["last_prompt"] = m.caption or ""
        w = await m.reply_text("👁 در حال تحلیل تصویر...")
        try:
            out = await ai_vision(uid, data, m.caption or "")
            await safe_delete(w)
            await send_long(m, out, kb([[("🎞 GIF کن", "img:gif"), ("🎭 استیکر کن", "img:st")], [("🔙 منو", "m:main")]]))
            await award(context, uid, xp=2)
        except Exception:
            await safe_delete(w)
            await m.reply_text("🖼 عکست را گرفتم؛ چه کار کنم؟", reply_markup=kb([
                [("🎞 GIF کن", "img:gif"), ("🎭 استیکر کن", "img:st")],
                [("👁 تحلیل", "img:vision")],
                [("🆘 پشتیبانی", "ask:sup")],
            ]))
        gc_now()
        return
    if m.voice or m.audio:
        if AI_API_KEY:
            try:
                f = await (m.voice or m.audio).get_file()
                data = bytes(await f.download_as_bytearray())
                txt = await ai_stt(data, "v.ogg" if m.voice else "a.mp3", "audio/ogg" if m.voice else (m.audio.mime_type or "audio/mpeg"))
                await m.reply_text("📝 " + txt[:3000])
                out = await ai_chat(uid, txt)
                await send_long(m, out)
                return
            except Exception:
                pass
        await escalate_to_support(update, context, "پیام صوتی")
        return
    if m.document:
        context.user_data["last_mid"] = m.message_id
        name = (m.document.file_name or "").lower()
        if name.endswith((".png", ".jpg", ".jpeg", ".webp")):
            try:
                data = await tg_bytes(await m.document.get_file())
                save_media(context, uid, "last_img", data)
                context.user_data["last_prompt"] = m.caption or ""
                await m.reply_text("🖼 تصویر را گرفتم.", reply_markup=kb([[("🎞 GIF کن", "img:gif"), ("🎭 استیکر کن", "img:st")], [("👁 تحلیل", "img:vision")], [("🆘 پشتیبانی", "ask:sup")]]))
            except Exception:
                await m.reply_text("⚠️ دانلود ناموفق.")
            return
        await escalate_to_support(update, context, "فایل")
        return
    if m.sticker:
        await m.reply_sticker(m.sticker.file_id)
        return
    if m.dice:
        await m.reply_dice(emoji=m.dice.emoji)
        return
    context.user_data["last_mid"] = m.message_id
    await m.reply_text("✅ پیامت را گرفتم؛ اگر جواب دقیق خواستی بفرستم پشتیبانی؟", reply_markup=offer_support_kb())

# ---------------- vision callback ----------------
async def cb_img_vision(update, context):
    q = update.callback_query
    data = load_media(context, "last_img")
    if not data:
        await q.answer("اول عکس بفرست", show_alert=True)
        return
    await q.answer("👁 تحلیل...")
    try:
        out = await ai_vision(update.effective_user.id, data, "")
        await send_long(q.message, out)
    except Exception:
        await escalate_to_support(update, context, "تحلیل عکس")
    gc_now()

# ---------------- CALLBACK ROUTER ----------------
async def on_callback(update, context):
    q = update.callback_query
    try:
        await q.answer()
    except Exception:
        pass
    d = q.data
    uid = update.effective_user.id
    db.upsert(update.effective_user)
    try:
        if d == "chk:join":
            context.user_data["fj"] = False
            if await force_join_ok(update, context):
                await safe_edit(q, "✅ عضویت تأیید شد!", main_kb(uid))
            else:
                await q.answer("هنوز عضو نشدی", show_alert=True)
            return
        if d == "m:main":
            clear_mode(context); await safe_edit(q, "📋 منو:", main_kb(uid)); return
        if d == "m:chat":
            clear_mode(context); await safe_edit(q, "💬 بپرس؛ جواب می‌گیری.", back_kb()); return
        if d == "m:magic":
            await safe_edit(q, "🪄 جادوی AI:", magic_kb()); return
        if d == "m:image":
            set_mode(context, "image"); await safe_edit(q, "🎨 توضیح تصویر را بفرست:", back_kb()); return
        if d == "m:gif":
            set_mode(context, "gif"); await safe_edit(q, "🎞 توضیح GIF را بفرست (یا عکس بفرست تا متحرک کنم):", back_kb()); return
        if d == "m:games":
            await safe_edit(q, "🎮 بازی‌ها:", games_kb()); return
        if d == "m:tools":
            await safe_edit(q, "🧰 ابزارها:", tools_kb()); return
        if d == "m:desk":
            await safe_edit(q, "👤 میز کار:", desk_kb()); return
        if d == "m:support":
            await support_open(update, context); return
        if d == "m:daily":
            await eco_daily(update, context); return
        if d == "m:top":
            await eco_top(update, context, "xp"); return
        if d == "m:profile":
            await safe_edit(q, profile_text(db.get(uid)), kb([[("🛍 فروشگاه", "m:shop"), ("🔗 رفرال", "m:ref")], [("🔙", "m:main")]])); return
        if d == "m:shop":
            await eco_shop(update, context); return
        if d == "m:ref":
            await eco_ref(update, context); return
        if d == "m:set":
            await safe_edit(q, "⚙️ تنظیمات:", set_kb(uid)); return
        if d == "m:help":
            await send_long(q.message, HELP_FULL, back_kb()); return
        if d == "m:admin":
            if db.is_admin(uid):
                await safe_edit(q, "🛠 پنل:", admin_kb())
            else:
                await q.answer("⛔", show_alert=True)
            return
        if d.startswith("top:"):
            k = d[4:]
            await eco_top(update, context, k if k in ("xp", "coins", "refs", "streak") else "xp"); return
        if d.startswith("shop:"):
            await eco_buy(update, context, d[5:]); return
        if d.startswith("set:"):
            k = d[4:]
            if k == "persona":
                ks = list(PERSONAS); cur = db.pref(uid, "persona", "default")
                db.setpref(uid, "persona", ks[(ks.index(cur) + 1) % len(ks)] if cur in ks else ks[0])
            elif k == "think":
                db.setpref(uid, "think", 0 if int(db.pref(uid, "think", THINK_DEFAULT)) else 1)
            elif k == "deep":
                db.setpref(uid, "deep", 0 if int(db.pref(uid, "deep", 0)) else 1)
            elif k == "voice":
                db.setpref(uid, "voice", 0 if db.pref(uid, "voice", 0) else 1)
            elif k == "daily":
                db.setpref(uid, "daily", 0 if db.pref(uid, "daily", 0) else 1)
            elif k == "beast":
                db.setpref(uid, "beast", 0 if db.pref(uid, "beast", 0) else 1)
            elif k == "gengine":
                db.setpref(uid, "gif_engine", "frames" if db.pref(uid, "gif_engine", "frames") == "replicate" else "replicate")
            elif k == "gspeed":
                opts = [80, 120, 160, 220]; cur = db.pref(uid, "gspeed", 120)
                db.setpref(uid, "gspeed", opts[(opts.index(cur) + 1) % len(opts)] if cur in opts else 120)
            elif k == "geffect":
                opts = ["zoom", "pan", "shake", "pulse", "hue"]; cur = db.pref(uid, "geffect", "zoom")
                db.setpref(uid, "geffect", opts[(opts.index(cur) + 1) % len(opts)] if cur in opts else "zoom")
            await safe_edit(q, "⚙️ تنظیمات:", set_kb(uid)); return
        if d.startswith("g:"):
            k = d[2:]
            if k == "guess": await game_guess(update, context)
            elif k == "rps": await game_rps(update, context)
            elif k == "ttt": db.delgame(uid, "ttt"); await game_ttt(update, context)
            elif k == "hang": await game_hang(update, context)
            elif k == "quiz": await game_quiz(update, context)
            elif k == "math": await game_math(update, context)
            elif k == "rpg": await game_rpg(update, context, "stat")
            elif k == "story": await game_story(update, context)
            elif k == "dice": await game_dice(update, context)
            elif k == "bet": await game_bet(update, context)
            elif k == "fal": await game_fal(update, context)
            elif k == "joke": await game_joke(update, context)
            elif k == "fact": await game_fact(update, context)
            elif k == "riddle": await game_riddle(update, context)
            return
        if d.startswith("rps:"): await game_rps(update, context, int(d[4:])); return
        if d.startswith("ttt:"): await game_ttt(update, context, int(d[4:])); return
        if d.startswith("quiz:"): await game_quiz(update, context, int(d[5:])); return
        if d.startswith("rpg:"): await game_rpg(update, context, d[4:]); return
        if d.startswith("story:"):
            if d == "story:end":
                db.delgame(uid, "story"); await safe_edit(q, "📖 پایان داستان.", games_kb())
            else:
                await game_story(update, context, d[6:])
            return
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
            set_mode(context, d); await safe_edit(q, "🧬 متن را بفرست:", back_kb()); return
        if d.startswith("ai:"):
            key = d[3:]
            if key in AI_MAGIC:
                set_mode(context, d); await safe_edit(q, AI_MAGIC[key][0] + "\nمتن را بفرست:", back_kb())
            return
        if d.startswith("news:"):
            await tool_news(update, context, d[5:]); return
        if d.startswith("p:"):
            k = d[2:]
            if k == "note": await desk_note(update, context)
            elif k == "notes": await desk_notes(update, context)
            elif k == "todo": await desk_todos(update, context)
            elif k == "cost": await desk_costs(update, context)
            elif k == "habit": await desk_habits(update, context)
            elif k == "rem": await desk_reminds(update, context)
            elif k == "cap": await desk_capsule(update, context)
            elif k == "delnote":
                db.x("DELETE FROM notes WHERE id=(SELECT MAX(id) FROM notes WHERE uid=?)", (uid,))
                await safe_edit(q, "🗑 حذف شد.", desk_kb())
            return
        if d.startswith("todo:"): await desk_todo_done(update, context, int(d[5:])); return
        if d.startswith("hab:"): await desk_habit_check(update, context, int(d[4:])); return
        if d.startswith("rem:"):
            db.x("DELETE FROM reminders WHERE id=? AND uid=?", (int(d[4:]), uid))
            await safe_edit(q, "🗑 حذف شد.", desk_kb()); return
        if d.startswith("s:cat:"): await support_start(update, context, d[6:]); return
        if d == "sup:close":
            tid = db.ticket_latest(uid)
            clear_mode(context)
            if tid:
                await support_close(update, context, tid)
            await safe_edit(q, "🔚 بسته شد.", main_kb(uid)); return
        if d.startswith("rate:"):
            _, tid, n = d.split(":")
            await support_rate(update, context, int(tid), int(n)); return
        if d == "ask:sup":
            mid = context.user_data.get("last_mid")
            tid = db.ticket_latest(uid) or db.ticket_open(uid, "عمومی")
            set_mode(context, "support", tid=tid)
            if mid:
                try:
                    await context.bot.send_message(ADMIN_ID, f"🎫 درخواست #{tid} | {now_fa()}\n↩️ روی پیام کپی‌شده ریپلای کن.")
                    cp = await context.bot.copy_message(ADMIN_ID, uid, mid)
                    db.map_reply(cp.message_id, uid, tid)
                    db.x("INSERT INTO tmsgs(tid,uid,role,text,ts) VALUES(?,?,?,?,?)", (tid, uid, "user", "[پیام ارجاعی]", now_iso()))
                    db.log(uid, "support", f"تیکت #{tid}")
                    await safe_edit(q, "📨 به پشتیبانی ارسال شد.", support_kb())
                except Exception:
                    await safe_edit(q, "🆘 پیامت را بفرست:", support_kb())
            else:
                await safe_edit(q, "🆘 پیامت را بفرست:", support_kb())
            return
        if d == "img:gif": await cb_img_gif(update, context); return
        if d == "img:st": await cb_img_st(update, context); return
        if d == "img:again": await cb_img_again(update, context); return
        if d == "img:quad": await cb_img_quad(update, context); return
        if d == "img:vision": await cb_img_vision(update, context); return
        if d == "gif:dl": await cb_gif_dl(update, context); return
        if d == "gif:webp": await cb_gif_webp(update, context); return
        if d == "gif:webm": await cb_gif_webm(update, context); return
        if d.startswith("a:") and db.is_admin(uid):
            k = d[2:]
            if k == "stats": await safe_edit(q, stats_text(), admin_kb())
            elif k == "users": await safe_edit(q, users_text(), admin_kb())
            elif k == "events": await safe_edit(q, events_text(), admin_kb())
            elif k == "tickets": await safe_edit(q, tickets_text(), admin_kb())
            elif k == "status":
                db.setkv("sup", "offline" if db.kv("sup", "online") == "online" else "online")
                await safe_edit(q, "🛠", admin_kb())
            elif k == "maint":
                db.setkv("maint", "0" if db.kv("maint") == "1" else "1")
                await safe_edit(q, "🛠", admin_kb())
            elif k == "report":
                db.setkv("report", "0" if db.kv("report") == "1" else "1")
                await safe_edit(q, "🛠", admin_kb())
            elif k == "canned":
                rows = db.rows("SELECT * FROM canned LIMIT 15")
                await safe_edit(q, "📮 پاسخ آماده:\n" + ("\n".join(f"#{r['id']} {r['text']}" for r in rows) or "—") + "\n/canned add متن | /quick uid id", admin_kb())
            elif k in ("bc", "ban", "unban", "whois", "limit", "gcoin", "gxp", "welcome", "rules", "channel"):
                set_mode(context, "a_" + k)
                hints = {"bc": "📣 متن همگانی:", "ban": "🚫 شناسه:", "unban": "✅ شناسه:", "whois": "🔎 شناسه:",
                         "limit": "⚙️ عدد سقف (آماری؛ ربات نامحدود):", "gcoin": "💰 شناسه:", "gxp": "🧠 شناسه:",
                         "welcome": "✏️ متن خوش‌آمد:", "rules": "📜 متن قوانین:", "channel": "📢 @کانال یا - :"}
                await safe_edit(q, hints[k], back_kb())
            return
        if d.startswith("bc:") and db.is_admin(uid):
            text = context.user_data.pop("bc", None)
            if d == "bc:no" or not text:
                await safe_edit(q, "❌ لغو.", admin_kb()); return
            if context.bot_data.get("bc_busy"):
                await q.answer("⏳ مشغول", show_alert=True); return
            context.bot_data["bc_busy"] = True
            await safe_edit(q, "📣 شروع...")
            async def run():
                try:
                    await do_broadcast(context, text, uid, d == "bc:active")
                finally:
                    context.bot_data["bc_busy"] = False
            context.application.create_task(run())
            return
    except Exception as e:
        db.log(uid, "error", f"cb {d}: {e}")

# ---------------- MEMBER (join/leave) ----------------
async def on_member(update, context):
    cm = update.my_chat_member
    if not cm or cm.chat.type != "private":
        return
    uid = cm.from_user.id
    new = cm.new_chat_member.status
    if new == "kicked":
        db.x("UPDATE users SET blocked=1 WHERE id=?", (uid,))
        db.log(uid, "leave", "مسدودکردن ربات")
        await notify_admin(context, f"🔴 خروج: 🆔{uid}")
    elif new == "member":
        r = db.get(uid)
        db.x("UPDATE users SET blocked=0 WHERE id=?", (uid,))
        if r and r["blocked"]:
            db.log(uid, "back", "برگشت")
            await notify_admin(context, f"🔁 برگشت: 🆔{uid}")

# ============================================================
# پایان قسمت ۴ — قسمت ۵ (دستورات / خطا / راه‌اندازی / main)
# را دقیقاً زیر این خط پیست کن.
# ============================================================# ============================================================
# PART 5 — COMMANDS / ERROR / INIT / MAIN  (قسمت ۵/۵ — پایانی)
# ============================================================
from telegram.error import Conflict

# ---------------- COMMANDS ----------------
async def cmd_start(update, context):
    if update.effective_chat.type != "private":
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
        await notify_admin(context, f"🟢 ورود جدید: {usr.first_name} 🆔{usr.id} | کل: {db.one('SELECT COUNT(*) FROM users')}")
    else:
        r = db.get(usr.id)
        if r and r["blocked"]:
            db.x("UPDATE users SET blocked=0 WHERE id=?", (usr.id,))
            db.log(usr.id, "back", "برگشت با /start")
    clear_mode(context)
    await update.effective_message.reply_text(db.kv("welcome", WELCOME_DEFAULT), reply_markup=main_kb(usr.id))

def _args(context):
    return " ".join(context.args) if context.args else None

async def cmd_help(update, context): await send_long(update.effective_message, HELP_FULL, back_kb())
async def cmd_menu(update, context): clear_mode(context); await update.effective_message.reply_text("📋 منو:", reply_markup=main_kb(update.effective_user.id))
async def cmd_cancel(update, context): clear_mode(context); await update.effective_message.reply_text("✅ خارج شدی.", reply_markup=main_kb(update.effective_user.id))
async def cmd_clear(update, context): db.clear_history(update.effective_user.id); await update.effective_message.reply_text("🗑 حافظه پاک شد.", reply_markup=back_kb())
async def cmd_id(update, context): await update.effective_message.reply_text(f"🆔 {update.effective_user.id}")
async def cmd_stop(update, context):
    uid = update.effective_user.id
    db.x("UPDATE users SET blocked=1 WHERE id=?", (uid,)); db.log(uid, "leave", "/stop")
    await update.effective_message.reply_text("👋 خارج شدی؛ برگشتی /start بزن.")
async def cmd_support(update, context): await support_open(update, context)
async def cmd_profile(update, context): await update.effective_message.reply_text(profile_text(db.get(update.effective_user.id)), reply_markup=kb([[("🛍 فروشگاه", "m:shop"), ("🔗 رفرال", "m:ref")], [("🔙", "m:main")]]))
async def cmd_daily(update, context): await eco_daily(update, context)
async def cmd_top(update, context):
    k = _args(context) or "xp"
    await eco_top(update, context, k if k in ("xp", "coins", "refs", "streak") else "xp")
async def cmd_shop(update, context): await eco_shop(update, context)
async def cmd_give(update, context): await eco_give(update, context, _args(context) or "")
async def cmd_rules(update, context): await update.effective_message.reply_text("📜 قوانین:\n" + db.kv("rules", "احترام متقابل، بدون اسپم، بدون محتوای غیرقانونی."), reply_markup=back_kb())
async def cmd_games(update, context): await update.effective_message.reply_text("🎮 بازی‌ها:", reply_markup=games_kb())
async def cmd_tools(update, context): await update.effective_message.reply_text("🧰 ابزارها:", reply_markup=tools_kb())
async def cmd_desk(update, context): await update.effective_message.reply_text("👤 میز کار:", reply_markup=desk_kb())
async def cmd_magic(update, context): await update.effective_message.reply_text("🪄 جادوی AI:", reply_markup=magic_kb())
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
async def cmd_riddle(update, context): await game_riddle(update, context)
async def cmd_guess(update, context): await game_guess(update, context)
async def cmd_rps(update, context): await game_rps(update, context)
async def cmd_ttt(update, context): db.delgame(update.effective_user.id, "ttt"); await game_ttt(update, context)
async def cmd_hang(update, context): await game_hang(update, context)
async def cmd_quiz(update, context): await game_quiz(update, context)
async def cmd_mathg(update, context): await game_math(update, context)
async def cmd_rpg(update, context): await game_rpg(update, context, "stat")
async def cmd_rpgbuy(update, context): await rpg_buy(update, context, _args(context) or "")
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
async def cmd_loan(update, context): await tool_loan(update, context, _args(context) or "")
async def cmd_off(update, context): await tool_off(update, context, _args(context) or "")
async def cmd_percent(update, context): await tool_percent(update, context, _args(context) or "")
async def cmd_bmi(update, context): await tool_bmi(update, context, _args(context) or "")
async def cmd_water(update, context): await tool_water(update, context, _args(context) or "")

async def cmd_imagine(update, context):
    a = _args(context)
    if a:
        await image_flow(update, context, a)
    else:
        set_mode(context, "image"); await update.effective_message.reply_text("🎨 توضیح تصویر را بفرست:", reply_markup=back_kb())

async def cmd_gif(update, context):
    a = _args(context)
    if a:
        await gif_text_flow(update, context, a)
    else:
        set_mode(context, "gif"); await update.effective_message.reply_text("🎞 توضیح GIF را بفرست (یا عکس بفرست):", reply_markup=back_kb())

async def cmd_sticker(update, context):
    a = _args(context)
    if a:
        await sticker_flow(update, context, prompt=a)
    else:
        set_mode(context, "sticker"); await update.effective_message.reply_text("🎭 توضیح استیکر را بفرست:", reply_markup=back_kb())

async def cmd_quad(update, context):
    a = _args(context)
    if a:
        await quad_flow(update, context, a)
    else:
        set_mode(context, "quad"); await update.effective_message.reply_text("🧩 توضیح را بفرست:", reply_markup=back_kb())

async def cmd_say(update, context):
    a = _args(context)
    if a:
        await speak_flow(update, context, a)
    else:
        set_mode(context, "say"); await update.effective_message.reply_text("🔊 متن را بفرست:", reply_markup=back_kb())

async def cmd_beast(update, context):
    uid = update.effective_user.id
    cur = db.pref(uid, "beast", 0)
    db.setpref(uid, "beast", 0 if cur else 1)
    await update.effective_message.reply_text("🦁 BEAST: " + ("روشن (عکس ۱۲۸۰، GIF ۸ فریم)" if not cur else "خاموش"), reply_markup=back_kb())

async def cmd_ping(update, context):
    t0 = time.time()
    await update.effective_message.reply_text(f"🏓 پونگ! {int((time.time() - t0) * 1000)}ms")

async def cmd_uptime(update, context):
    await update.effective_message.reply_text("⏱ آپ‌تایم: " + uptime_text())

def _admin(f):
    async def w(update, context):
        if not db.is_admin(update.effective_user.id):
            await update.effective_message.reply_text("⛔ فقط ادمین.")
            return
        await f(update, context)
    return w

@_admin
async def cmd_admin(update, context): await update.effective_message.reply_text("🛠 پنل:", reply_markup=admin_kb())

@_admin
async def cmd_status(update, context):
    a = context.args
    if not a or a[0] not in ("online", "offline"):
        await update.effective_message.reply_text("/status online|offline [یادداشت]"); return
    db.setkv("sup", a[0]); db.setkv("sup_note", " ".join(a[1:]))
    await update.effective_message.reply_text("✅ " + a[0])

@_admin
async def cmd_to(update, context):
    if len(context.args) < 2:
        await update.effective_message.reply_text("/to id متن"); return
    try:
        await context.bot.send_message(int(norm(context.args[0])), "📨 پیام پشتیبانی:\n" + " ".join(context.args[1:]))
        await update.effective_message.reply_text("✅")
    except Exception as e:
        await update.effective_message.reply_text(str(e)[:120])

@_admin
async def cmd_close(update, context):
    if not context.args:
        await update.effective_message.reply_text("/close id"); return
    await support_close(update, context, int(norm(context.args[0])))
    await update.effective_message.reply_text("✅ بسته شد.")

@_admin
async def cmd_ban(update, context):
    if not context.args:
        await update.effective_message.reply_text("/ban id"); return
    uid = int(norm(context.args[0]))
    if uid != ADMIN_ID:
        db.x("UPDATE users SET banned=1 WHERE id=?", (uid,)); db.log(uid, "ban", "")
    await update.effective_message.reply_text("🚫")

@_admin
async def cmd_unban(update, context):
    if not context.args:
        await update.effective_message.reply_text("/unban id"); return
    db.x("UPDATE users SET banned=0 WHERE id=?", (int(norm(context.args[0])),))
    await update.effective_message.reply_text("✅")

@_admin
async def cmd_whois(update, context):
    if not context.args:
        await update.effective_message.reply_text("/whois id"); return
    r = db.get(int(norm(context.args[0])))
    await update.effective_message.reply_text(profile_text(r) if r else "نیست.")

@_admin
async def cmd_stats(update, context): await update.effective_message.reply_text(stats_text())

@_admin
async def cmd_grant(update, context):
    if len(context.args) < 3 or context.args[0] not in ("coin", "xp"):
        await update.effective_message.reply_text("/grant coin|xp id مقدار"); return
    uid, amt = int(norm(context.args[1])), int(norm(context.args[2]))
    col = "coins" if context.args[0] == "coin" else "xp"
    db.x(f"UPDATE users SET {col}={col}+? WHERE id=?", (amt, uid))
    await update.effective_message.reply_text("✅")

@_admin
async def cmd_canned(update, context):
    if not context.args:
        await update.effective_message.reply_text("/canned add متن | /canned list"); return
    if context.args[0] == "add":
        db.x("INSERT INTO canned(text) VALUES(?)", (" ".join(context.args[1:]),))
        await update.effective_message.reply_text("✅")
    else:
        rows = db.rows("SELECT * FROM canned LIMIT 20")
        await update.effective_message.reply_text("\n".join(f"#{r['id']} {r['text']}" for r in rows) or "خالی")

@_admin
async def cmd_quick(update, context):
    if len(context.args) < 2:
        await update.effective_message.reply_text("/quick uid canned_id"); return
    txt = db.one("SELECT text FROM canned WHERE id=?", (int(norm(context.args[1])),))
    if txt:
        await context.bot.send_message(int(norm(context.args[0])), "📨 پشتیبانی:\n" + txt)
        await update.effective_message.reply_text("✅")
    else:
        await update.effective_message.reply_text("⚠️ پاسخ آماده یافت نشد.")

@_admin
async def cmd_transcript(update, context):
    if not context.args:
        await update.effective_message.reply_text("/transcript id"); return
    await support_transcript(update, context, int(norm(context.args[0])))

async def cmd_unknown(update, context):
    await update.effective_message.reply_text("🤔 /help", reply_markup=back_kb())

# ---------------- ERROR ----------------
async def on_error(update, context):
    err = context.error
    if isinstance(err, Conflict):
        logging.error("⛔ دو نمونه همزمان از ربات اجرا شده؛ یکی را خاموش کن.")
    logging.exception("ERR", exc_info=err)
    uid = update.effective_user.id if update and update.effective_user else 0
    try:
        db.log(uid, "error", str(err)[:200])
    except Exception:
        pass
    # خطاهای شبکه/تلگرام گذرا هستند؛ به کاربر پیام نده
    if isinstance(err, (TelegramError, httpx.HTTPError, asyncio.TimeoutError)):
        return
    if update and update.effective_message:
        try:
            await update.effective_message.reply_text("⚠️ خطای داخلی ثبت شد؛ ادامه بده.")
        except Exception:
            pass

# ---------------- INIT / SHUTDOWN ----------------
async def notify_admin_simple(app, text):
    try:
        await app.bot.send_message(ADMIN_ID, text)
    except Exception:
        pass

async def post_init(app):
    global HTTP, BOT_USERNAME_CACHE
    HTTP = httpx.AsyncClient(timeout=HTTP_TIMEOUT, limits=HTTP_LIMITS, follow_redirects=True)
    cleanup_media()
    me = await app.bot.get_me()
    BOT_USERNAME_CACHE = me.username or ""
    if db.get(ADMIN_ID):
        db.set_admin(ADMIN_ID, True)
    else:
        db.x("INSERT OR IGNORE INTO users(id,name,joined,last_seen,is_admin) VALUES(?,?,?,?,1)",
             (ADMIN_ID, "ADMIN", now_iso(), now_iso()))
    await app.bot.set_my_commands([
        BotCommand("start", "منو"), BotCommand("support", "پشتیبانی"), BotCommand("imagine", "ساخت عکس"),
        BotCommand("gif", "ساخت GIF"), BotCommand("say", "تبدیل به صدا"), BotCommand("think", "فکر کردن قبل جواب"),
        BotCommand("games", "بازی‌ها"), BotCommand("tools", "ابزارها"), BotCommand("profile", "پروفایل"),
        BotCommand("daily", "جایزه"), BotCommand("help", "راهنما"), BotCommand("clear", "پاک‌کردن حافظه"),
        BotCommand("id", "شناسه"), BotCommand("admin", "مدیریت"),
    ])
    logging.info("🧩 PIL=%s | ffmpeg=%s", HAS_PIL, ffmpeg_ok())
    try:
        import edge_tts  # noqa: F401
    except Exception:
        logging.warning("edge-tts نصب نیست؛ موتور صدا از پشتیبان استفاده می‌کند. pip install -U 'edge-tts>=7.3.0'")
    port = int(os.getenv("PORT", "0"))
    if port:
        async def health(rdr, w):
            try:
                await rdr.read(1024)
                w.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK")
                await w.drain()
            except Exception:
                pass
            finally:
                try:
                    w.close()
                except Exception:
                    pass
        app.bot_data["health"] = await asyncio.start_server(health, "0.0.0.0", port)
    app.bot_data["checker"] = app.create_task(checker_loop(app))
    await notify_admin_simple(app, f"🤖 {BOT_NAME} {BOT_VERSION} روشن شد | AI: {'✅کلید' if AI_API_KEY else '🆓رایگان'} | {now_fa()}")

async def post_shutdown(app):
    global HTTP
    t = app.bot_data.get("checker")
    if t:
        t.cancel()
        try:
            await t
        except asyncio.CancelledError:
            pass
        except Exception:
            pass
    hs = app.bot_data.get("health")
    if hs:
        hs.close()
        try:
            await hs.wait_closed()
        except Exception:
            pass
    if HTTP:
        await HTTP.aclose()
        HTTP = None
    try:
        db.c.close()
    except Exception:
        pass

# ---------------- MAIN ----------------
def main():
    app = (
        Application.builder()
        .token(TOKEN)
        .concurrent_updates(8)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    CMDS = {
        "start": cmd_start, "help": cmd_help, "menu": cmd_menu, "cancel": cmd_cancel, "clear": cmd_clear,
        "id": cmd_id, "stop": cmd_stop, "support": cmd_support, "profile": cmd_profile, "daily": cmd_daily,
        "top": cmd_top, "shop": cmd_shop, "give": cmd_give, "rules": cmd_rules, "games": cmd_games,
        "tools": cmd_tools, "desk": cmd_desk, "magic": cmd_magic, "note": cmd_note, "notes": cmd_notes,
        "todo": cmd_todo, "todos": cmd_todos, "cost": cmd_cost, "costs": cmd_costs, "habit": cmd_habit,
        "habits": cmd_habits, "remind": cmd_remind, "reminds": cmd_reminds, "capsule": cmd_capsule,
        "fal": cmd_fal, "joke": cmd_joke, "fact": cmd_fact, "riddle": cmd_riddle, "guess": cmd_guess,
        "rps": cmd_rps, "ttt": cmd_ttt, "hang": cmd_hang, "quiz": cmd_quiz, "mathg": cmd_mathg,
        "rpg": cmd_rpg, "rpgbuy": cmd_rpgbuy, "story": cmd_story, "calc": cmd_calc, "unit": cmd_unit,
        "dateconv": cmd_dateconv, "age": cmd_age, "pass": cmd_pass, "encode": cmd_encode, "decode": cmd_decode,
        "num2fa": cmd_num2fa, "count": cmd_count, "clock": cmd_clock, "color": cmd_color, "weather": cmd_weather,
        "price": cmd_price, "news": cmd_news, "wiki": cmd_wiki, "search": cmd_search, "tr": cmd_tr,
        "dict": cmd_dict, "short": cmd_short, "qr": cmd_qr, "fin": cmd_fin, "loan": cmd_loan, "off": cmd_off,
        "percent": cmd_percent, "bmi": cmd_bmi, "water": cmd_water, "imagine": cmd_imagine, "gif": cmd_gif,
        "sticker": cmd_sticker, "quad": cmd_quad, "say": cmd_say, "think": cmd_think, "beast": cmd_beast,
        "ping": cmd_ping, "uptime": cmd_uptime, "admin": cmd_admin, "status": cmd_status, "to": cmd_to,
        "close": cmd_close, "ban": cmd_ban, "unban": cmd_unban, "whois": cmd_whois, "stats": cmd_stats,
        "grant": cmd_grant, "canned": cmd_canned, "quick": cmd_quick, "transcript": cmd_transcript,
    }
    for k, f in CMDS.items():
        app.add_handler(CommandHandler(k, f))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(ChatMemberHandler(on_member, ChatMemberHandler.MY_CHAT_MEMBER))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND & ~filters.StatusUpdate.ALL, on_message))
    app.add_handler(MessageHandler(filters.COMMAND, cmd_unknown))
    app.add_error_handler(on_error)
    logging.info("🚀 %s %s starting", BOT_NAME, BOT_VERSION)
    app.run_polling(
        allowed_updates=[Update.MESSAGE, Update.CALLBACK_QUERY, Update.MY_CHAT_MEMBER],
        drop_pending_updates=True,
    )# ============================================================
# 🚑 EMERGENCY RAM PATCH — قبل از دو خط آخر فایل پیست شود
# رسانه از RAM به دیسک می‌رود + همزمانی کم + پاکسازی خودکار
# ============================================================
import gc as _gc

MAX_CONCURRENCY = int(os.getenv("MAX_CONCURRENCY", "2"))
HISTORY_LIMIT = int(os.getenv("HISTORY_LIMIT", "8"))
SEM = asyncio.Semaphore(MAX_CONCURRENCY)
MSG_KEEP = 24
EVENT_KEEP = 400
MEDIA_DIR = os.getenv("MEDIA_DIR", "mafa_cache")
MEDIA_MAX_MB = int(os.getenv("MEDIA_MAX_MB", "25"))
MEDIA_TTL = int(os.getenv("MEDIA_TTL", "1200"))
os.makedirs(MEDIA_DIR, exist_ok=True)

def gc_now():
    try:
        _gc.collect()
    except Exception:
        pass

def ram_mb():
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) // 1024
    except Exception:
        pass
    return 0

# ---------------- disk media cache ----------------
def cleanup_media():
    try:
        now = time.time()
        items = []
        total = 0
        for name in os.listdir(MEDIA_DIR):
            p = os.path.join(MEDIA_DIR, name)
            if not os.path.isfile(p):
                continue
            try:
                st = os.stat(p)
            except OSError:
                continue
            if now - st.st_mtime > MEDIA_TTL:
                try:
                    os.remove(p)
                except OSError:
                    pass
                continue
            items.append((st.st_mtime, p, st.st_size))
            total += st.st_size
        cap = MEDIA_MAX_MB * 1024 * 1024
        if total > cap:
            for mt, p, sz in sorted(items):
                try:
                    os.remove(p)
                    total -= sz
                except OSError:
                    pass
                if total <= cap * 0.8:
                    break
    except Exception:
        pass

def drop_media(context, name):
    key = context.user_data.pop(name + "_key", None)
    if key:
        try:
            os.remove(os.path.join(MEDIA_DIR, os.path.basename(key)))
        except OSError:
            pass

def save_media(context, uid, name, data):
    drop_media(context, name)
    cleanup_media()
    key = f"{uid}_{name}_{secrets.token_hex(5)}"
    with open(os.path.join(MEDIA_DIR, key), "wb") as f:
        f.write(data)
    context.user_data[name + "_key"] = key

def load_media(context, name):
    key = context.user_data.get(name + "_key")
    if not key:
        return None
    p = os.path.join(MEDIA_DIR, os.path.basename(key))
    try:
        if os.path.exists(p):
            with open(p, "rb") as f:
                return f.read()
    except Exception:
        return None
    return None

# ---------------- DB trim (رم/دیسک) ----------------
def _db_add_msg(self, uid, role, content):
    self.x("INSERT INTO msgs(uid,role,content,ts) VALUES(?,?,?,?)",
           (uid, role, content[:4000], now_iso()))
    self.x("DELETE FROM msgs WHERE uid=? AND id NOT IN "
           "(SELECT id FROM msgs WHERE uid=? ORDER BY id DESC LIMIT ?)",
           (uid, uid, MSG_KEEP))
DB.add_msg = _db_add_msg

def _db_log(self, uid, kind, info=""):
    self.x("INSERT INTO events(ts,uid,kind,info) VALUES(?,?,?,?)",
           (now_iso(), uid, kind, str(info)[:200]))
    self.x("DELETE FROM events WHERE id < COALESCE((SELECT MAX(id) FROM events),0) - ?",
           (EVENT_KEEP,))
DB.log = _db_log

try:
    db.c.execute("PRAGMA synchronous=NORMAL")
    db.c.execute("PRAGMA cache_size=-1500")
    db.commit()
except Exception:
    pass

# ---------------- PIL: بستن تصاویر (نشتی رم) ----------------
def make_gif_from_frames(frames_bytes, speed=120, size=512, zoom=True):
    if not HAS_PIL:
        raise RuntimeError("Pillow نصب نیست")
    out = []
    n = len(frames_bytes)
    for i, b in enumerate(frames_bytes):
        src = Image.open(io.BytesIO(b)).convert("RGB")
        im = square_crop(src, int(size * 1.25))
        src.close()
        if zoom and n > 1:
            f = 1.0 + 0.14 * (i / (n - 1))
            w = int(size * f)
            c = (im.width - w) // 2
            im2 = im.crop((c, c, c + w, c + w))
            im.close()
            im = im2
        out.append(im.resize((size, size), Image.LANCZOS))
        im.close()
    buf = io.BytesIO()
    out[0].save(buf, "GIF", save_all=True, append_images=out[1:],
                duration=speed, loop=0, optimize=True)
    for im in out:
        im.close()
    del out
    gc_now()
    return buf.getvalue()

def effect_gif(img_bytes, frames=10, speed=100, effect="zoom", size=512):
    if not HAS_PIL:
        raise RuntimeError("Pillow نصب نیست")
    frames = max(4, min(24, int(frames)))
    base = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    src = square_crop(base, int(size * 1.35))
    base.close()
    W = src.width
    out = []
    for i in range(frames):
        t = i / max(frames - 1, 1)
        if effect == "zoom":
            w = int(size * (1.30 - 0.28 * t)); x = y = (W - w) // 2
        elif effect == "pan":
            w = int(size * 1.15); x = int((W - w) * t); y = (W - w) // 2
        elif effect == "shake":
            w = int(size * 1.15); cx = cy = (W - w) // 2
            x = max(0, min(W - w, cx + int(9 * math.sin(i * 1.7))))
            y = max(0, min(W - w, cy + int(9 * math.cos(i * 2.3))))
        else:
            w = int(size * 1.15); x = y = (W - w) // 2
        fr = src.crop((x, y, x + w, y + w)).resize((size, size), Image.LANCZOS)
        if effect == "pulse":
            fr = ImageEnhance.Brightness(fr).enhance(0.85 + 0.30 * math.sin(2 * math.pi * t))
        if effect == "hue":
            fr = ImageEnhance.Color(fr).enhance(0.6 + 0.9 * t)
        out.append(fr)
    src.close()
    buf = io.BytesIO()
    out[0].save(buf, "GIF", save_all=True, append_images=out[1:],
                duration=speed, loop=0, optimize=True)
    for im in out:
        im.close()
    del out
    gc_now()
    return buf.getvalue()

def webp_sticker(img_bytes):
    if not HAS_PIL:
        raise RuntimeError("Pillow نصب نیست")
    im = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
    im.thumbnail((512, 512), Image.LANCZOS)
    canvas = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    canvas.paste(im, ((512 - im.width) // 2, (512 - im.height) // 2))
    im.close()
    res = None
    for q in (92, 85, 78, 70, 60):
        buf = io.BytesIO()
        canvas.save(buf, "WEBP", quality=q)
        res = buf.getvalue()
        if buf.tell() <= 512 * 1024:
            break
    canvas.close()
    gc_now()
    return res

def gif_first_frame(gif_bytes):
    if not HAS_PIL:
        raise RuntimeError("Pillow نصب نیست")
    im = Image.open(io.BytesIO(gif_bytes))
    im.seek(0)
    buf = io.BytesIO()
    im.convert("RGBA").save(buf, "PNG")
    im.close()
    return buf.getvalue()

# ---------------- رسانه روی دیسک به‌جای RAM ----------------
async def send_image_result(message, context, data, prompt):
    save_media(context, message.chat_id, "last_img", data)
    context.user_data["last_prompt"] = prompt
    await message.reply_photo(
        photo=data,
        caption=f"🎨 {prompt[:700]}",
        reply_markup=kb([
            [("🎞 GIF کن", "img:gif"), ("🎭 استیکر کن", "img:st")],
            [("🔄 دوباره", "img:again"), ("🧩 ۴ نسخه", "img:quad")],
            [("🔙 منو", "m:main")],
        ]),
    )

async def send_gif_result(message, context, data, caption):
    save_media(context, message.chat_id, "last_gif", data)
    await message.reply_animation(
        animation=InputFile(data, filename="mafa.gif"),
        caption=caption[:900],
        reply_markup=kb([
            [("📥 فایل GIF", "gif:dl"), ("🎭 استیکر متحرک", "gif:webm")],
            [("🖼 استیکر ثابت", "gif:webp")],
            [("🔙 منو", "m:main")],
        ]),
    )

async def cb_gif_dl(update, context):
    q = update.callback_query
    data = load_media(context, "last_gif")
    if not data:
        await q.answer("اول یک GIF بساز", show_alert=True); return
    await q.answer()
    await q.message.reply_document(InputFile(data, filename="mafa.gif"), caption="📥 فایل GIF خام")

async def cb_gif_webp(update, context):
    q = update.callback_query
    data = load_media(context, "last_gif")
    if not data:
        await q.answer("اول یک GIF بساز", show_alert=True); return
    await q.answer("🎭 ساخت استیکر ثابت...")
    try:
        png = await asyncio.to_thread(gif_first_frame, data)
        webp = await asyncio.to_thread(webp_sticker, png)
        await q.message.reply_sticker(InputFile(webp, filename="mafa.webp"))
    except Exception as e:
        db.log(update.effective_user.id, "error", f"webp: {e}")
    gc_now()

async def cb_gif_webm(update, context):
    q = update.callback_query
    data = load_media(context, "last_gif")
    if not data:
        await q.answer("اول یک GIF بساز", show_alert=True); return
    if not ffmpeg_ok():
        await q.answer("استیکر متحرک نیاز به ffmpeg دارد؛ نسخه ثابت را بزن.", show_alert=True); return
    await q.answer("🎭 ساخت استیکر متحرک...")
    try:
        webm = await webm_sticker(data)
        await q.message.reply_sticker(InputFile(webm, filename="mafa.webm"))
    except Exception as e:
        db.log(update.effective_user.id, "error", f"webm: {e}")
    gc_now()

async def cb_img_gif(update, context):
    q = update.callback_query
    await q.answer()
    data = load_media(context, "last_img")
    if not data:
        await q.message.reply_text("🎞 اول یک عکس بساز یا بفرست."); return
    await gif_photo_flow(update, context, data)

async def cb_img_st(update, context):
    q = update.callback_query
    await q.answer()
    data = load_media(context, "last_img")
    if not data:
        await q.message.reply_text("🎭 اول یک عکس بساز یا بفرست."); return
    await sticker_flow(update, context, img_bytes=data)

async def cb_img_vision(update, context):
    q = update.callback_query
    data = load_media(context, "last_img")
    if not data:
        await q.answer("اول عکس بفرست", show_alert=True); return
    await q.answer("👁 تحلیل...")
    try:
        out = await ai_vision(update.effective_user.id, data, "")
        await send_long(q.message, out)
    except Exception:
        await escalate_to_support(update, context, "تحلیل عکس")
    gc_now()

# ---------------- انتقال خودکار RAM → دیسک ----------------
_orig_on_message = on_message
async def on_message(update, context):
    try:
        await _orig_on_message(update, context)
    finally:
        uid = update.effective_user.id if update.effective_user else 0
        moved = False
        for name in ("last_img", "last_gif"):
            data = context.user_data.pop(name, None)
            if data:
                try:
                    save_media(context, uid, name, data)
                    moved = True
                except Exception:
                    pass
        if moved:
            gc_now()

_orig_on_callback = on_callback
async def on_callback(update, context):
    try:
        await _orig_on_callback(update, context)
    except BadRequest as e:
        if "not modified" in str(e).lower():
            return
        try:
            await update.callback_query.message.reply_text(
                "📋 منو:", reply_markup=main_kb(update.effective_user.id))
        except Exception:
            pass
    except Exception as e:
        try:
            db.log(update.effective_user.id if update.effective_user else 0, "error", f"cb: {e}")
        except Exception:
            pass
    finally:
        moved = False
        for name in ("last_img", "last_gif"):
            data = context.user_data.pop(name, None)
            if data:
                try:
                    save_media(context, update.effective_user.id, name, data)
                    moved = True
                except Exception:
                    pass
        if moved:
            gc_now()

# ---------------- رفع ۲ کرش قطعی ----------------
async def game_quiz(update, context, pick=None):
    uid = update.effective_user.id
    g = db.game(uid, "quiz")
    if pick is None or not g:
        i = random.randrange(len(QUIZ))
        db.setgame(uid, "quiz", {"i": i})
        q, opts, _ = QUIZ[i]
        rows = [[(o, f"quiz:{j}") for j, o in enumerate(opts[:2])],
                [(o, f"quiz:{j + 2}") for j, o in enumerate(opts[2:])],
                [("🔙", "m:games")]]
        await _greply(update, f"🧠 {q}", kb(rows)); return
    q, opts, correct = QUIZ[g["i"]]
    ok = pick == correct
    if ok:
        db.x("UPDATE users SET coins=coins+10 WHERE id=?", (uid,))
        await award(context, uid, xp=10)
    db.delgame(uid, "quiz")
    await _greply(update, "✅ درست! +10💰" if ok else f"❌ غلط. جواب: {opts[correct]}", back_kb())

def safe_calc(expr):
    e = norm(expr).replace("^", "**").replace("×", "*").replace("÷", "/").lower()
    e = e.replace("pi", str(math.pi)).replace("π", str(math.pi))
    if len(e) > 120 or not re.search(r"\d", e):
        return None
    try:
        node = ast.parse(e, mode="eval")
        for n in ast.walk(node):
            if isinstance(n, ast.Call):
                if not isinstance(n.func, ast.Name) or n.func.id not in CALC_FUNCS:
                    return None
            elif isinstance(n, ast.Name):
                if n.id not in CALC_FUNCS and n.id != "e":
                    return None
            elif isinstance(n, ast.Pow):
                if not isinstance(n.right, ast.Constant) or not isinstance(n.right.value, (int, float)) or abs(n.right.value) > 64:
                    return None
            elif isinstance(n, ast.Constant):
                if not isinstance(n.value, (int, float)):
                    return None
            elif not isinstance(n, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Add, ast.Sub,
                                    ast.Mult, ast.Div, ast.Pow, ast.Mod, ast.FloorDiv,
                                    ast.USub, ast.UAdd, ast.Load)):
                return None
        v = eval(compile(node, "<c>", "eval"), {"__builtins__": {}}, {**CALC_FUNCS, "e": math.e})
        return round(v, 8) if isinstance(v, float) else v
    except Exception:
        return None

# ---------------- حلقه سبک + جاروی رم ----------------
async def checker_loop(app):
    cycle = 0
    while True:
        try:
            now = time.time()
            for r in db.rows("SELECT * FROM reminders WHERE due<=? ORDER BY due LIMIT 50", (now,)):
                icon = "💌 کپسول زمان از گذشته!" if r["kind"] == "capsule" else "⏰ یادآور!"
                try:
                    await app.bot.send_message(r["uid"], f"{icon}\n{r['text']}")
                except Forbidden:
                    db.x("UPDATE users SET blocked=1 WHERE id=?", (r["uid"],))
                except Exception:
                    pass
                db.x("DELETE FROM reminders WHERE id=?", (r["id"],))
            n = datetime.now(TEHRAN); t = today()
            if n.hour == 8 and db.kv("last_daily") != t:
                db.setkv("last_daily", t)
                off = 0
                while True:
                    ids = db.rows("SELECT id FROM users WHERE blocked=0 AND banned=0 ORDER BY id LIMIT 200 OFFSET ?", (off,))
                    if not ids:
                        break
                    for row in ids:
                        if db.pref(row["id"], "daily", 0):
                            try:
                                await app.bot.send_message(row["id"], f"🌅 بسته صبحگاهی\n🔮 {random.choice(HAFEZ)[0]}\n💡 {random.choice(FACTS)}")
                            except Forbidden:
                                db.x("UPDATE users SET blocked=1 WHERE id=?", (row["id"],))
                            except Exception:
                                pass
                            await asyncio.sleep(0.15)
                    off += 200
            cycle += 1
            if cycle % 10 == 0:
                cleanup_media()
                db.x("DELETE FROM games WHERE ts < ?",
                     ((datetime.now(timezone.utc) - timedelta(days=7)).isoformat(timespec="seconds"),))
                gc_now()
                logging.info("🧹 RAM: %sMB", ram_mb())
        except Exception as e:
            logging.warning("checker: %s", e)
        await asyncio.sleep(30)

async def ram_sweeper(app):
    while True:
        await asyncio.sleep(600)
        try:
            cut30 = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat(timespec="seconds")
            cut1h = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(timespec="seconds")
            db.x("DELETE FROM tmsgs WHERE ts < ?", (cut30,))
            db.x("DELETE FROM rmap WHERE mid NOT IN (SELECT mid FROM rmap ORDER BY mid DESC LIMIT 500)")
            active = {r["id"] for r in db.rows("SELECT id FROM users WHERE last_seen > ?", (cut1h,))}
            for uid in list(app.user_data.keys()):
                if uid not in active:
                    app.user_data.pop(uid, None)
            locks = app.bot_data.get("locks", {})
            for uid in list(locks.keys()):
                if uid not in active and not locks[uid].locked():
                    locks.pop(uid, None)
            cleanup_media()
            gc_now()
            logging.info("🧹 جارو | RAM: %sMB | users: %s", ram_mb(), len(app.user_data))
        except Exception as e:
            logging.warning("sweeper: %s", e)

# ---------------- دستورات جدید ----------------
async def cmd_ram(update, context):
    if not db.is_admin(update.effective_user.id):
        await update.effective_message.reply_text("⛔ فقط ادمین."); return
    try:
        cache_n = len([n for n in os.listdir(MEDIA_DIR) if os.path.isfile(os.path.join(MEDIA_DIR, n))])
    except Exception:
        cache_n = 0
    await update.effective_message.reply_text(
        f"🧠 RAM: {ram_mb()}MB / 128MB\n"
        f"⚙️ همزمانی: {MAX_CONCURRENCY}\n"
        f"💾 فایل کش: {cache_n}\n"
        f"👥 user_data: {len(context.application.user_data)}\n"
        f"⏱ {uptime_text()}")

async def cmd_clean(update, context):
    if not db.is_admin(update.effective_user.id):
        await update.effective_message.reply_text("⛔ فقط ادمین."); return
    cleanup_media()
    gc_now()
    await update.effective_message.reply_text(f"🧹 پاکسازی شد.\n🧠 RAM: {ram_mb()}MB")

# ---------------- INIT / SHUTDOWN / MAIN ----------------
async def post_init(app):
    global HTTP, BOT_USERNAME_CACHE
    HTTP = httpx.AsyncClient(
        timeout=httpx.Timeout(120.0, connect=20.0),
        limits=httpx.Limits(max_connections=10, max_keepalive_connections=5, keepalive_expiry=30),
        follow_redirects=True,
    )
    cleanup_media()
    me = await app.bot.get_me()
    BOT_USERNAME_CACHE = me.username or ""
    if db.get(ADMIN_ID):
        db.set_admin(ADMIN_ID, True)
    else:
        db.x("INSERT OR IGNORE INTO users(id,name,joined,last_seen,is_admin) VALUES(?,?,?,?,1)",
             (ADMIN_ID, "ADMIN", now_iso(), now_iso()))
    await app.bot.set_my_commands([
        BotCommand("start", "منو"), BotCommand("support", "پشتیبانی"), BotCommand("imagine", "ساخت عکس"),
        BotCommand("gif", "ساخت GIF"), BotCommand("say", "تبدیل به صدا"), BotCommand("games", "بازی‌ها"),
        BotCommand("tools", "ابزارها"), BotCommand("profile", "پروفایل"), BotCommand("daily", "جایزه"),
        BotCommand("help", "راهنما"), BotCommand("clear", "پاک‌کردن حافظه"), BotCommand("id", "شناسه"),
        BotCommand("ram", "مصرف رم"), BotCommand("admin", "مدیریت"),
    ])
    logging.info("🧩 PIL=%s | ffmpeg=%s | RAM=%sMB", HAS_PIL, ffmpeg_ok(), ram_mb())
    port = int(os.getenv("PORT", "0"))
    if port:
        async def health(rdr, w):
            try:
                await rdr.read(1024)
                w.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK")
                await w.drain()
            except Exception:
                pass
            finally:
                try:
                    w.close()
                except Exception:
                    pass
        app.bot_data["health"] = await asyncio.start_server(health, "0.0.0.0", port)
    app.bot_data["checker"] = app.create_task(checker_loop(app))
    app.bot_data["sweeper"] = app.create_task(ram_sweeper(app))
    await notify_admin_simple(app, f"🤖 {BOT_NAME} روشن شد (نسخه سبک) | RAM: {ram_mb()}MB | {now_fa()}")

async def post_shutdown(app):
    global HTTP
    for k in ("checker", "sweeper"):
        t = app.bot_data.get(k)
        if t:
            t.cancel()
            try:
                await t
            except asyncio.CancelledError:
                pass
            except Exception:
                pass
    hs = app.bot_data.get("health")
    if hs:
        hs.close()
        try:
            await hs.wait_closed()
        except Exception:
            pass
    if HTTP:
        await HTTP.aclose()
        HTTP = None
    try:
        db.c.close()
    except Exception:
        pass

def main():
    app = (Application.builder()
           .token(TOKEN)
           .concurrent_updates(int(os.getenv("CONCURRENT_UPDATES", "6")))
           .post_init(post_init)
           .post_shutdown(post_shutdown)
           .build())
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("cmd_") and name != "cmd_unknown" and asyncio.iscoroutinefunction(fn):
            app.add_handler(CommandHandler(name[4:], fn))
            n += 1
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(ChatMemberHandler(on_member, ChatMemberHandler.MY_CHAT_MEMBER))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND & ~filters.StatusUpdate.ALL, on_message))
    app.add_handler(MessageHandler(filters.COMMAND, cmd_unknown))
    app.add_error_handler(on_error)
    logging.info("🚀 %s %s | %s commands | RAM patch active", BOT_NAME, BOT_VERSION, n)
    app.run_polling(
        allowed_updates=[Update.MESSAGE, Update.CALLBACK_QUERY, Update.MY_CHAT_MEMBER],
        drop_pending_updates=True,
    )# ============================================================
# 💬 BLOCK H — GROUP/CHANNEL TALK + EDITABLE HELP
# ============================================================
db.c.executescript("""
CREATE TABLE IF NOT EXISTS groups(id INTEGER PRIMARY KEY, title TEXT, s TEXT DEFAULT '{}', added TEXT, active INTEGER DEFAULT 1);
""")
db.commit()

_HT_CACHE = {}

def _hg_get(gid):
    now = time.time()
    c = _HT_CACHE.get(gid)
    if c and now - c[0] < 30:
        return c[1]
    row = db.one("SELECT s FROM groups WHERE id=?", (gid,))
    try:
        d = json.loads(row) if row else {}
    except Exception:
        d = {}
    if not isinstance(d, dict):
        d = {}
    if len(_HT_CACHE) > 300:
        _HT_CACHE.clear()
    _HT_CACHE[gid] = (now, d)
    return d

def _hg_set(gid, **kw):
    db.x("INSERT OR IGNORE INTO groups(id,title,added) VALUES(?,?,?)", (gid, "", now_iso()))
    d = dict(_hg_get(gid))
    d.update(kw)
    db.x("UPDATE groups SET s=? WHERE id=?", (json.dumps(d, ensure_ascii=False), gid))
    _HT_CACHE.pop(gid, None)

# ---------------- راهنمای قابل‌ویرایش ----------------
async def cmd_help(update, context):
    txt = db.kv("help", "")
    if not txt.strip():
        if db.is_admin(update.effective_user.id):
            await update.effective_message.reply_text(
                "📖 راهنما خالی است.\nبا /sethelp بنویسش (یا - برای خالی).")
        return
    await send_long(update.effective_message, txt, back_kb())

async def cmd_sethelp(update, context):
    if not db.is_admin(update.effective_user.id):
        await update.effective_message.reply_text("⛔ فقط ادمین."); return
    m = update.effective_message
    a = _args(context)
    if a is None and m.reply_to_message:
        a = m.reply_to_message.text or m.reply_to_message.caption
    if a is None:
        set_mode(context, "a_help")
        await m.reply_text("📖 متن راهنما را بفرست (چند خطی هم می‌شه).\nبرای خالی شدن فقط بفرست: -",
                           reply_markup=back_kb())
        return
    db.setkv("help", "" if a.strip() == "-" else a)
    await m.reply_text("✅ راهنما خالی شد." if a.strip() == "-" else "✅ راهنما ذخیره شد.")

# ---------------- کانال ----------------
async def cmd_channel(update, context):
    if not db.is_admin(update.effective_user.id):
        await update.effective_message.reply_text("⛔ فقط ادمین."); return
    a = _args(context)
    if not a:
        await update.effective_message.reply_text(
            f"📢 کانال پست: {db.kv('post_channel') or '—'}\n/channel @آیدی   (یا - برای خاموش)")
        return
    db.setkv("post_channel", "" if a.strip() == "-" else a.strip())
    await update.effective_message.reply_text("✅ ثبت شد. ربات باید ادمین کانال باشد.")

async def _h_send_channel(update, context, text):
    ch = db.kv("post_channel")
    if not ch:
        await update.effective_message.reply_text("📢 اول /channel @آیدی را ست کن."); return
    try:
        await context.bot.send_message(ch, text, link_preview_options=LP_OFF)
        await update.effective_message.reply_text("✅ در کانال منتشر شد.")
    except Exception as e:
        await update.effective_message.reply_text(f"⚠️ نشد: {str(e)[:120]}\nربات باید ادمین کانال باشد.")

async def cmd_post(update, context):
    if not db.is_admin(update.effective_user.id):
        await update.effective_message.reply_text("⛔ فقط ادمین."); return
    m = update.effective_message
    a = _args(context)
    if a is None and m.reply_to_message:
        a = m.reply_to_message.text or m.reply_to_message.caption
    if a is None:
        set_mode(context, "h_post")
        await m.reply_text("📢 متن پست را بفرست:", reply_markup=back_kb()); return
    await _h_send_channel(update, context, a)

async def cmd_postai(update, context):
    if not db.is_admin(update.effective_user.id):
        await update.effective_message.reply_text("⛔ فقط ادمین."); return
    a = _args(context)
    if not a:
        await update.effective_message.reply_text("🧠 /postai موضوع پست"); return
    w = await update.effective_message.reply_text("🧠 در حال نوشتن پست...")
    try:
        out = await ai_raw([
            {"role": "system", "content": f"تو {BOT_NAME} هستی. یک پست کانال فارسی جذاب، کوتاه و حرفه‌ای بنویس؛ ایموجی مناسب، بدون حاشیه، حداکثر ۸ خط."},
            {"role": "user", "content": a}], 700)
        await safe_delete(w)
        await _h_send_channel(update, context, out)
    except Exception:
        await safe_delete(w)
        await update.effective_message.reply_text("⚠️ نوشته نشد؛ بعداً دوباره.")

# ---------------- گفت‌وگو در گروه ----------------
_H_NAME_RE = re.compile(r"^\s*(مافا|mafa|ربات|بات|bot)\b[,:\s]*", re.I)

def _h_addressed(m, context):
    t = (m.text or m.caption or "")
    if not t:
        return None
    rm = m.reply_to_message
    if rm and rm.from_user and rm.from_user.id == context.bot.id:
        return t
    un = (BOT_USERNAME_CACHE or "").lower()
    if un and ("@" + un) in t.lower():
        return re.sub(r"@" + re.escape(un), "", t, flags=re.I).strip()
    mm = _H_NAME_RE.match(t)
    if mm:
        return t[mm.end():].strip()
    return None

async def _h_answer(m, context, q):
    if not q:
        return
    w = await m.reply_text("🧠 ...")
    try:
        sys = (f"تو {BOT_NAME} هستی و در گروه «{m.chat.title or ''}» گفت‌وگو می‌کنی. "
               "به زبان کاربر، کوتاه، دقیق و مفید جواب بده (حداکثر ۶ خط مگر توضیح بیشتر خواسته شود). "
               "بدون حاشیه و تکرار. اگر مطمئن نیستی صادقانه بگو.")
        out = await ai_raw([{"role": "system", "content": sys},
                            {"role": "user", "content": q}], 900)
        await safe_delete(w)
        await send_long(m, out)
    except Exception as e:
        await safe_delete(w)
        db.log(0, "error", f"gtalk: {e}")
        try:
            await m.reply_text("⚠️ الان نتونستم جواب بدم؛ کمی بعد دوباره بپرس.")
        except Exception:
            pass

if "on_group" in globals():
    _h_prev_group = globals()["on_group"]
else:
    async def _h_prev_group(update, context):
        return

async def on_group(update, context):
    m = update.effective_message
    if not m or m.chat.type not in ("group", "supergroup"):
        await _h_prev_group(update, context); return
    gid = m.chat.id
    db.x("INSERT OR IGNORE INTO groups(id,title,added) VALUES(?,?,?)", (gid, m.chat.title or "", now_iso()))
    usr = update.effective_user
    uid = usr.id if usr else 0
    t = (m.text or m.caption or "").strip()

    if t.startswith("/"):
        parts = t.split()
        cmd = parts[0][1:].split("@")[0].lower()
        arg = t[len(parts[0]):].strip()
        if cmd == "talk":
            ok = uid == ADMIN_ID
            if not ok:
                try:
                    cm = await context.bot.get_chat_member(gid, uid)
                    ok = cm.status in ("creator", "administrator")
                except Exception:
                    ok = False
            if not ok:
                return
            val = 1 if arg.lower() in ("on", "روشن", "1") else 0
            _hg_set(gid, talk=val)
            await m.reply_text("💬 گفت‌وگوی گروه: " + ("روشن ✅" if val else "خاموش 🔇"))
            return
        if cmd == "help":
            txt = db.kv("help", "")
            if txt.strip():
                await send_long(m, txt)
            return
        if cmd == "ai":
            if not arg:
                await m.reply_text("🧠 /ai سؤال"); return
            await _h_answer(m, context, arg); return
        await _h_prev_group(update, context); return

    if not usr or usr.is_bot:
        await _h_prev_group(update, context); return
    if not _hg_get(gid).get("talk", 1) and uid != ADMIN_ID:
        await _h_prev_group(update, context); return
    q = _h_addressed(m, context)
    if q:
        await _h_answer(m, context, q); return
    await _h_prev_group(update, context)

# ---------------- روترها ----------------
_h_prev_mode = handle_mode_text
async def handle_mode_text(update, context, mode, text):
    if mode == "a_help":
        clear_mode(context)
        if db.is_admin(update.effective_user.id):
            db.setkv("help", "" if text.strip() == "-" else text)
            await update.effective_message.reply_text("✅ ذخیره شد.", reply_markup=main_kb(update.effective_user.id))
        return True
    if mode == "h_post":
        clear_mode(context)
        if db.is_admin(update.effective_user.id):
            await _h_send_channel(update, context, text)
        return True
    return await _h_prev_mode(update, context, mode, text)

_h_prev_cb = on_callback
async def on_callback(update, context):
    d = update.callback_query.data or ""
    if d == "m:help":
        q = update.callback_query
        try:
            await q.answer()
        except Exception:
            pass
        txt = db.kv("help", "")
        if txt.strip():
            await send_long(q.message, txt, back_kb())
        elif db.is_admin(update.effective_user.id):
            await safe_edit(q, "📖 راهنما خالی است.\n/sethelp", back_kb())
        return
    await _h_prev_cb(update, context)

_h_prev_init = post_init
async def post_init(app):
    await _h_prev_init(app)
    app.add_handler(MessageHandler(filters.ChatType.GROUPS, on_group), group=-2)
    logging.info("💬 group talk + editable help active")# ============================================================
# 🛡 BLOCK FIX — GROUP CRASH GUARD
# ============================================================
_guard_prev_group = on_group
async def on_group(update, context):
    try:
        await _guard_prev_group(update, context)
    except Exception as e:
        try:
            db.log(0, "error", f"group: {type(e).__name__}: {e}")
        except Exception:
            pass
        try:
            logging.exception("GROUP ERR", exc_info=e)
        except Exception:
            pass

_guard_prev_member = on_member
async def on_member(update, context):
    try:
        await _guard_prev_member(update, context)
    except Exception as e:
        try:
            db.log(0, "error", f"member: {type(e).__name__}: {e}")
        except Exception:
            pass# ============================================================
# 💬 BLOCK T — GROUP TALK PRO (جایگزین نهایی گفت‌وگوی گروه)
# ============================================================
db.c.executescript("""
CREATE TABLE IF NOT EXISTS groups(id INTEGER PRIMARY KEY, title TEXT, s TEXT DEFAULT '{}', added TEXT, active INTEGER DEFAULT 1);
""")
db.commit()

_GT_CACHE = {}
_GT_RING = {}

def _gt_get(gid):
    now = time.time()
    c = _GT_CACHE.get(gid)
    if c and now - c[0] < 30:
        return c[1]
    row = db.one("SELECT s FROM groups WHERE id=?", (gid,))
    try:
        d = json.loads(row) if row else {}
    except Exception:
        d = {}
    if not isinstance(d, dict):
        d = {}
    d.setdefault("talk", 1)
    if len(_GT_CACHE) > 300:
        _GT_CACHE.clear()
    _GT_CACHE[gid] = (now, d)
    return d

def _gt_set(gid, **kw):
    db.x("INSERT OR IGNORE INTO groups(id,title,added) VALUES(?,?,?)", (gid, "", now_iso()))
    d = dict(_gt_get(gid))
    d.update(kw)
    db.x("UPDATE groups SET s=? WHERE id=?", (json.dumps(d, ensure_ascii=False), gid))
    _GT_CACHE.pop(gid, None)

def _gt_ring(gid, name, text):
    r = _GT_RING.setdefault(gid, [])
    r.append((name, text))
    del r[:-6]
    if len(_GT_RING) > 150:
        for k in list(_GT_RING.keys())[:60]:
            _GT_RING.pop(k, None)

def _gt_addressed(m, context):
    t = (m.text or m.caption or "")
    if not t:
        return None
    rm = m.reply_to_message
    if rm and rm.from_user and rm.from_user.id == context.bot.id:
        return t
    un = (BOT_USERNAME_CACHE or "").lower()
    if un and ("@" + un) in t.lower():
        return re.sub(r"@" + re.escape(un), "", t, flags=re.I).strip()
    mm = re.match(r"^\s*(مافا|mafa|ربات|بات|bot)\b[,:\s]*(.*)$", t, re.I | re.S)
    if mm:
        return mm[2].strip() or t
    return None

async def _gt_is_admin(context, gid, uid):
    if uid == ADMIN_ID:
        return True
    try:
        cm = await context.bot.get_chat_member(gid, uid)
        return cm.status in ("creator", "administrator")
    except Exception:
        return False

async def _gt_ai(m, context, q, gid):
    if not q:
        return
    ring = _GT_RING.get(gid, [])
    sys = (
        f"تو {BOT_NAME} هستی و داری در گروه «{m.chat.title or ''}» گفت‌وگو می‌کنی. "
        "پیام‌های اخیر گروه به‌عنوان زمینه داده می‌شود. به زبان کاربر، گرم، دقیق و مفید جواب بده. "
        "حداکثر ۸ خط مگر توضیح بیشتر خواسته شود. بدون حاشیه و تکرار. کد در بلوک مارک‌داون. "
        "اگر مطمئن نیستی صادقانه بگو. هرگز لینک یا عدد جعلی نساز."
    )
    msgs = [{"role": "system", "content": sys}]
    msgs += [{"role": "user", "content": f"{n}: {t}"} for n, t in ring[-5:]]
    msgs.append({"role": "user", "content": q})
    w = await m.reply_text("🧠 ...")
    try:
        out = await ai_raw(msgs, 900)
        await safe_delete(w)
        await send_long(m, out)
    except Exception:
        await safe_delete(w)
        try:
            await m.reply_text("⚠️ الان نمی‌تونم جواب بدم؛ کمی بعد دوباره بپرس.")
        except Exception:
            pass

async def _gt_gimg(m, context, prompt):
    w = await m.reply_text("🎨 دارم می‌سازم... (تا ۲ دقیقه)")
    try:
        p = await en_prompt(prompt)
        data = await gen_image(p, 1024, 1024)
        await safe_delete(w)
        await m.reply_photo(photo=data, caption=f"🎨 {prompt[:400]}")
    except Exception:
        await safe_delete(w)
        try:
            await m.reply_text("⚠️ ساخت عکس ناموفق؛ بعداً دوباره.")
        except Exception:
            pass

async def _gt_quiz_start(m, context, gid):
    i = random.randrange(len(QUIZ))
    q, opts, correct = QUIZ[i]
    db.setgame(gid, "gq", {"i": i, "done": []})
    rows = [[(opts[j], f"gq:{gid}:{j}") for j in range(0, 2)],
            [(opts[j], f"gq:{gid}:{j}") for j in range(2, 4)]]
    await m.reply_text(f"🧠 کوییز گروه!\n{q}\n⏱ اولین جواب درست = ۱۰ سکه", reply_markup=kb(rows))

async def _gt_quiz_answer(update, context, d):
    q = update.callback_query
    try:
        _, gids, idxs = d.split(":", 2)
        gid, idx = int(gids), int(idxs)
    except Exception:
        await q.answer("خطا", show_alert=True); return
    g = db.game(gid, "gq")
    if not g:
        await q.answer("کوییز تمام شده", show_alert=True); return
    uid = update.effective_user.id
    if uid in g["done"]:
        await q.answer("قبلاً جواب دادی", show_alert=True); return
    g["done"].append(uid)
    db.setgame(gid, "gq", g)
    qq, opts, correct = QUIZ[g["i"]]
    if idx == correct:
        db.delgame(gid, "gq")
        db.x("UPDATE users SET coins=coins+10 WHERE id=?", (uid,))
        await q.answer("🎉 درست!", show_alert=True)
        await q.message.reply_text(f"🏆 {update.effective_user.first_name} برد! +10💰\n✅ جواب: {opts[correct]}")
    else:
        await q.answer("❌ غلط", show_alert=True)
        if len(g["done"]) >= 8:
            db.delgame(gid, "gq")
            await q.message.reply_text(f"⏹ کوییز تمام شد. جواب: {opts[correct]}")

if "on_group" in globals():
    _gt_prev = globals()["on_group"]
else:
    async def _gt_prev(update, context):
        return

async def on_group(update, context):
    m = update.effective_message
    if not m or m.chat.type not in ("group", "supergroup"):
        await _gt_prev(update, context); return
    gid = m.chat.id
    db.x("INSERT OR IGNORE INTO groups(id,title,added) VALUES(?,?,?)", (gid, m.chat.title or "", now_iso()))
    usr = update.effective_user
    uid = usr.id if usr else 0
    t = (m.text or m.caption or "").strip()
    if t and not t.startswith("/") and usr and not usr.is_bot:
        _gt_ring(gid, usr.first_name or "?", t[:200])

    if t.startswith("/"):
        parts = t.split()
        cmd = parts[0][1:].split("@")[0].lower()
        arg = t[len(parts[0]):].strip()
        if cmd == "talk":
            if not await _gt_is_admin(context, gid, uid):
                return
            val = {"off": 0, "0": 0, "on": 1, "1": 1, "all": 2, "2": 2}.get(arg.lower(), 1)
            _gt_set(gid, talk=val)
            await m.reply_text("💬 حالت گفت‌وگو: " + {0: "خاموش 🔇", 1: "فقط وقتی خطابم کنی 🙋", 2: "به همه پیام‌ها 💬"}[val])
            return
        if cmd == "ai":
            await _gt_ai(m, context, arg or None, gid); return
        if cmd == "gimg":
            if arg:
                await _gt_gimg(m, context, arg)
            else:
                await m.reply_text("🎨 /gimg توضیح تصویر")
            return
        if cmd == "gquiz":
            await _gt_quiz_start(m, context, gid); return
        if cmd == "gjoke":
            await m.reply_text("😂 " + random.choice(JOKES)); return
        if cmd == "gfact":
            await m.reply_text("💡 " + random.choice(FACTS)); return
        if cmd == "gfal":
            f = random.choice(HAFEZ)
            await m.reply_text(f"🔮 فال حافظ:\n{f[0]}\n💫 {f[1]}"); return
        if cmd == "gtop":
            rows = db.rows("SELECT name,coins v FROM users ORDER BY coins DESC LIMIT 5")
            await m.reply_text("🏆 ثروتمندترین‌ها:\n" + "\n".join(f"{i+1}. {r['name']} — {r['v']}💰" for i, r in enumerate(rows)))
            return
        await _gt_prev(update, context); return

    if not usr or usr.is_bot:
        await _gt_prev(update, context); return
    s = _gt_get(gid)
    mode = int(s.get("talk", 1))
    if mode == 0 and uid != ADMIN_ID:
        await _gt_prev(update, context); return
    q = _gt_addressed(m, context)
    if q:
        await _gt_ai(m, context, q, gid); return
    if mode == 2 and t:
        await _gt_ai(m, context, t, gid); return
    await _gt_prev(update, context)

_gt_prev_cb = on_callback
async def on_callback(update, context):
    d = update.callback_query.data or ""
    if d.startswith("gq:"):
        await _gt_quiz_answer(update, context, d); return
    await _gt_prev_cb(update, context)

_gt_prev_init = post_init
async def post_init(app):
    await _gt_prev_init(app)
    app.add_handler(MessageHandler(filters.ChatType.GROUPS, on_group), group=-3)
    logging.info("💬 GROUP TALK PRO active")# ============================================================
# 🛡 BLOCK S2 — SHIELD + GROUP TALK v2  (آخرِ همه بلوک‌ها)
# ============================================================
db.c.executescript("""
CREATE TABLE IF NOT EXISTS groups(id INTEGER PRIMARY KEY, title TEXT, s TEXT DEFAULT '{}', added TEXT, active INTEGER DEFAULT 1);
""")
db.commit()

_S2_CACHE = {}

def _s2_get(gid):
    now = time.time()
    c = _S2_CACHE.get(gid)
    if c and now - c[0] < 30:
        return c[1]
    row = db.one("SELECT s FROM groups WHERE id=?", (gid,))
    try:
        d = json.loads(row) if row else {}
    except Exception:
        d = {}
    if not isinstance(d, dict):
        d = {}
    d.setdefault("talk", 1)
    if len(_S2_CACHE) > 300:
        _S2_CACHE.clear()
    _S2_CACHE[gid] = (now, d)
    return d

def _s2_set(gid, **kw):
    db.x("INSERT OR IGNORE INTO groups(id,title,added) VALUES(?,?,?)", (gid, "", now_iso()))
    d = dict(_s2_get(gid)); d.update(kw)
    db.x("UPDATE groups SET s=? WHERE id=?", (json.dumps(d, ensure_ascii=False), gid))
    _S2_CACHE.pop(gid, None)

def _s2_log(tag, e):
    try:
        db.log(0, "error", f"{tag}: {type(e).__name__}: {str(e)[:150]}")
    except Exception:
        pass
    try:
        logging.exception("S2 %s", tag, exc_info=e)
    except Exception:
        pass

async def cmd_gver(update, context):
    await update.effective_message.reply_text(
        "🛡 SHIELD v2 فعال | گروه‌ها: " + str(db.one("SELECT COUNT(*) FROM groups") or 0))

def _s2_addressed(m, context):
    t = (m.text or m.caption or "")
    if not t:
        return None
    rm = m.reply_to_message
    if rm and rm.from_user and rm.from_user.id == context.bot.id:
        return t
    un = (BOT_USERNAME_CACHE or "").lower()
    if un and ("@" + un) in t.lower():
        return re.sub(r"@" + re.escape(un), "", t, flags=re.I).strip()
    mm = re.match(r"^\s*(مافا|mafa|ربات|بات|bot)\b[,:\s]*(.*)$", t, re.I | re.S)
    if mm:
        return mm[2].strip() or t
    return None

async def _s2_ai(m, context, q):
    w = None
    try:
        w = await m.reply_text("🧠 ...")
    except Exception:
        w = None
    try:
        sys = (f"تو {BOT_NAME} هستی و در گروه «{m.chat.title or ''}» گفت‌وگو می‌کنی. "
               "به زبان کاربر، کوتاه و دقیق و مفید جواب بده (حداکثر ۸ خط). بدون حاشیه و تکرار. "
               "کد در بلوک مارک‌داون. اگر مطمئن نیستی صادقانه بگو.")
        out = await ai_raw([{"role": "system", "content": sys},
                            {"role": "user", "content": q}], 900)
        if w:
            await safe_delete(w)
        await send_long(m, out)
    except Exception as e:
        if w:
            await safe_delete(w)
        _s2_log("gtalk", e)

if "on_group" in globals():
    _s2_prev_group = globals()["on_group"]
else:
    async def _s2_prev_group(update, context):
        return

async def on_group(update, context):
    m = update.effective_message
    if not m or m.chat.type not in ("group", "supergroup"):
        return
    gid = m.chat.id
    try:
        db.x("INSERT OR IGNORE INTO groups(id,title,added) VALUES(?,?,?)",
             (gid, m.chat.title or "", now_iso()))
    except Exception:
        pass
    usr = update.effective_user
    uid = usr.id if usr else 0
    t = (m.text or m.caption or "").strip()
    try:
        if t.startswith("/"):
            parts = t.split()
            cmd = parts[0][1:].split("@")[0].lower()
            arg = t[len(parts[0]):].strip()
            if cmd == "talk":
                val = {"off": 0, "0": 0, "on": 1, "1": 1, "all": 2, "2": 2}.get(arg.lower(), 1)
                _s2_set(gid, talk=val)
                await m.reply_text("💬 حالت: " + {0: "خاموش 🔇", 1: "فقط خطاب 🙋", 2: "همه 💬"}[val])
                return
            if cmd == "ai":
                if arg:
                    await _s2_ai(m, context, arg)
                else:
                    await m.reply_text("🧠 /ai سؤال")
                return
            await _s2_prev_group(update, context)
            return
        if not usr or usr.is_bot:
            await _s2_prev_group(update, context); return
        mode = int(_s2_get(gid).get("talk", 1))
        q = _s2_addressed(m, context)
        if q:
            await _s2_ai(m, context, q)
            return
        if mode == 2 and t:
            await _s2_ai(m, context, t)
            return
        if mode == 0:
            return
        await _s2_prev_group(update, context)
    except Exception as e:
        _s2_log("group", e)

_s2_prev_msg = on_message
async def on_message(update, context):
    try:
        await _s2_prev_msg(update, context)
    except Exception as e:
        _s2_log("msg", e)
        if update.effective_message and update.effective_message.chat.type == "private":
            try:
                await update.effective_message.reply_text("⚠️ خطا: " + str(e)[:120])
            except Exception:
                pass

_s2_prev_cb = on_callback
async def on_callback(update, context):
    try:
        await _s2_prev_cb(update, context)
    except Exception as e:
        _s2_log("cb", e)

_s2_prev_member = on_member
async def on_member(update, context):
    try:
        await _s2_prev_member(update, context)
    except Exception as e:
        _s2_log("member", e)

_s2_prev_init = post_init
async def post_init(app):
    await _s2_prev_init(app)
    app.add_handler(MessageHandler(filters.ChatType.GROUPS, on_group), group=-5)
    logging.info("🛡 SHIELD v2 + group talk active")# ============================================================
# 🩹 DB MIGRATION — تعمیر ستون‌های جدول groups (یک‌بار موقع بالا آمدن)
# ============================================================
try:
    _cols = [r[1] for r in db.c.execute("PRAGMA table_info(groups)").fetchall()]
except Exception:
    _cols = []
if not _cols:
    db.c.execute(
        "CREATE TABLE groups(id INTEGER PRIMARY KEY, title TEXT, "
        "s TEXT DEFAULT '{}', added TEXT, active INTEGER DEFAULT 1)"
    )
else:
    for _n, _d in (("title", "TEXT"), ("s", "TEXT DEFAULT '{}'"),
                   ("added", "TEXT"), ("active", "INTEGER DEFAULT 1")):
        if _n not in _cols:
            try:
                db.c.execute("ALTER TABLE groups ADD COLUMN %s %s" % (_n, _d))
            except Exception:
                pass
db.c.execute(
    "CREATE TABLE IF NOT EXISTS gwarns(gid INTEGER, uid INTEGER, "
    "n INTEGER DEFAULT 0, ts TEXT, PRIMARY KEY(gid,uid))"
)
db.c.commit()
logging.info("🩹 groups schema ok: %s",
             [r[1] for r in db.c.execute("PRAGMA table_info(groups)").fetchall()])
# ============================================================
# 🧠 بلوک A — اتصال به مخزن مغز
# ============================================================
BRAIN_URL = os.getenv("BRAIN_URL", "")
BRAIN_PATH = "brain_cache.json"
BRAIN_REFRESH = 900

def _brain_disk():
    try:
        if os.path.exists(BRAIN_PATH):
            with open(BRAIN_PATH, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                return d
    except Exception:
        pass
    return {}

BRAIN = _brain_disk()

async def brain_fetch():
    global BRAIN
    if not BRAIN_URL:
        return False
    try:
        r = await _http().get(BRAIN_URL, timeout=20, follow_redirects=True)
        if r.status_code != 200 or len(r.content) > 300000:
            return False
        d = r.json()
        if not isinstance(d, dict):
            return False
        BRAIN = d
        with open(BRAIN_PATH, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        return True
    except Exception as e:
        logging.warning("brain: %s", e)
        return False

def brain_get(k, default=None):
    v = BRAIN.get(k, default)
    return default if v is None else v

async def brain_loop(app):
    while True:
        await asyncio.sleep(BRAIN_REFRESH)
        await brain_fetch()

async def cmd_brain(update, context):
    if not db.is_admin(update.effective_user.id):
        await update.effective_message.reply_text("⛔ فقط ادمین."); return
    if context.args and context.args[0].lower() == "reload":
        ok = await brain_fetch()
        await update.effective_message.reply_text("🧠 " + ("✅ آپدیت شد" if ok else "❌ نشد"))
        return
    await update.effective_message.reply_text(
        f"🧠 Brain\n🔗 مخزن: {'✅ وصل' if BRAIN_URL else '❌ ست نشده'}\n"
        f"📦 نسخه: {BRAIN.get('version', '—')}\n"
        f"🔑 بخش‌ها: {', '.join(list(BRAIN.keys())[:8]) or '—'}\n"
        f"/brain reload")# ============================================================
# 💬 بلوک B — گفت‌وگو در گروه
# ============================================================
try:
    db.c.execute("CREATE TABLE groups(id INTEGER PRIMARY KEY, title TEXT, s TEXT DEFAULT '{}', added TEXT, active INTEGER DEFAULT 1)")
    db.c.commit()
except Exception:
    pass

_GT_C = {}

def _gt_s(gid):
    now = time.time()
    c = _GT_C.get(gid)
    if c and now - c[0] < 30:
        return c[1]
    row = db.one("SELECT s FROM groups WHERE id=?", (gid,))
    try:
        d = json.loads(row) if row else {}
    except Exception:
        d = {}
    if not isinstance(d, dict):
        d = {}
    d.setdefault("talk", 1)
    if len(_GT_C) > 300:
        _GT_C.clear()
    _GT_C[gid] = (now, d)
    return d

def _gt_set(gid, **kw):
    db.x("INSERT OR IGNORE INTO groups(id,title,added) VALUES(?,?,?)", (gid, "", now_iso()))
    d = dict(_gt_s(gid)); d.update(kw)
    db.x("UPDATE groups SET s=? WHERE id=?", (json.dumps(d, ensure_ascii=False), gid))
    _GT_C.pop(gid, None)

def _gt_addr(m, context):
    t = (m.text or m.caption or "")
    if not t:
        return None
    rm = m.reply_to_message
    if rm and rm.from_user and rm.from_user.id == context.bot.id:
        return t
    un = (BOT_USERNAME_CACHE or "").lower()
    if un and ("@" + un) in t.lower():
        return re.sub(r"@" + re.escape(un), "", t, flags=re.I).strip()
    mm = re.match(r"^\s*(مافا|mafa|ربات|بات|bot)\b[,:\s]*(.*)$", t, re.I | re.S)
    if mm:
        return mm[2].strip() or t
    return None

async def _gt_ai(m, context, q):
    if not q:
        return
    w = await m.reply_text("🧠 ...")
    try:
        sys = (f"تو {BOT_NAME} هستی و در گروه «{m.chat.title or ''}» گفت‌وگو می‌کنی. "
               "به زبان کاربر، کوتاه و دقیق جواب بده (حداکثر ۸ خط). بدون حاشیه. "
               "اگر مطمئن نیستی صادقانه بگو.")
        rules = brain_get("chat_rules", "")
        if rules:
            sys += " " + str(rules)
        out = await ai_raw([{"role": "system", "content": sys},
                            {"role": "user", "content": q}], 900)
        await safe_delete(w)
        await send_long(m, out)
    except Exception:
        await safe_delete(w)

async def cmd_talk(update, context):
    gid = update.effective_chat.id
    if update.effective_chat.type == "private":
        await update.effective_message.reply_text("این دستور فقط در گروه کار می‌کند."); return
    val = {"off": 0, "0": 0, "on": 1, "1": 1, "all": 2, "2": 2}.get(
        (context.args[0].lower() if context.args else ""), 1)
    _gt_set(gid, talk=val)
    await update.effective_message.reply_text(
        "💬 حالت: " + {0: "خاموش 🔇", 1: "فقط خطاب 🙋", 2: "همه 💬"}[val])

async def on_group_talk(update, context):
    m = update.effective_message
    if not m or m.chat.type not in ("group", "supergroup"):
        return
    gid = m.chat.id
    usr = update.effective_user
    uid = usr.id if usr else 0
    t = (m.text or m.caption or "").strip()
    try:
        db.x("INSERT OR IGNORE INTO groups(id,title,added) VALUES(?,?,?)",
             (gid, m.chat.title or "", now_iso()))
    except Exception:
        pass
    try:
        if t.startswith("/"):
            cmd = t[1:].split("@")[0].split()[0].lower()
            arg = t[len(t.split()[0]):].strip()
            if cmd == "talk":
                val = {"off":0,"0":0,"on":1,"1":1,"all":2,"2":2}.get(arg.lower(), 1)
                _gt_set(gid, talk=val)
                await m.reply_text("💬 حالت: " + {0:"خاموش 🔇",1:"فقط خطاب 🙋",2:"همه 💬"}[val])
                return
            if cmd == "ai":
                if arg:
                    await _gt_ai(m, context, arg)
                else:
                    await m.reply_text("🧠 /ai سؤال")
                return
            return
        if not usr or usr.is_bot:
            return
        mode = int(_gt_s(gid).get("talk", 1))
        q = _gt_addr(m, context)
        if q:
            await _gt_ai(m, context, q); return
        if mode == 2 and t:
            await _gt_ai(m, context, t); return
    except Exception:
        pass

_brain_prev_init = post_init
async def post_init(app):
    await _brain_prev_init(app)
    await brain_fetch()
    app.bot_data["brain_task"] = app.create_task(brain_loop(app))
    app.add_handler(CommandHandler("brain", cmd_brain))
    app.add_handler(CommandHandler("talk", cmd_talk))
    app.add_handler(MessageHandler(filters.ChatType.GROUPS, on_group_talk), group=-10)
    logging.info("🧠 BRAIN + 💬 GROUP active")# ============================================================
# 🏁 MASTER BLOCK — بالاتر از دو خط آخر
# ============================================================
import gc as _gc

DAILY_LIMIT = 0
COOLDOWN_SECONDS = 0.0
HISTORY_LIMIT = 8
MAX_CONCURRENCY = 2
SEM = asyncio.Semaphore(MAX_CONCURRENCY)
MSG_KEEP = 24
EVENT_KEEP = 400
MEDIA_DIR = os.getenv("MEDIA_DIR", "mafa_cache")
MEDIA_MAX_MB = 25
MEDIA_TTL = 1200
os.makedirs(MEDIA_DIR, exist_ok=True)

def gc_now():
    try:
        _gc.collect()
    except Exception:
        pass

def ram_mb():
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) // 1024
    except Exception:
        pass
    return 0

def cleanup_media():
    try:
        now = time.time(); items = []; total = 0
        for name in os.listdir(MEDIA_DIR):
            p = os.path.join(MEDIA_DIR, name)
            if not os.path.isfile(p):
                continue
            try:
                st = os.stat(p)
            except OSError:
                continue
            if now - st.st_mtime > MEDIA_TTL:
                try:
                    os.remove(p)
                except OSError:
                    pass
                continue
            items.append((st.st_mtime, p, st.st_size)); total += st.st_size
        cap = MEDIA_MAX_MB * 1024 * 1024
        if total > cap:
            for mt, p, sz in sorted(items):
                try:
                    os.remove(p); total -= sz
                except OSError:
                    pass
                if total <= cap * 0.8:
                    break
    except Exception:
        pass

def drop_media(context, name):
    key = context.user_data.pop(name + "_key", None)
    if key:
        try:
            os.remove(os.path.join(MEDIA_DIR, os.path.basename(key)))
        except OSError:
            pass

def save_media(context, uid, name, data):
    drop_media(context, name); cleanup_media()
    key = f"{uid}_{name}_{secrets.token_hex(5)}"
    with open(os.path.join(MEDIA_DIR, key), "wb") as f:
        f.write(data)
    context.user_data[name + "_key"] = key

def load_media(context, name):
    key = context.user_data.get(name + "_key")
    if not key:
        return None
    p = os.path.join(MEDIA_DIR, os.path.basename(key))
    try:
        if os.path.exists(p):
            with open(p, "rb") as f:
                return f.read()
    except Exception:
        return None
    return None

def _db_add_msg(self, uid, role, content):
    self.x("INSERT INTO msgs(uid,role,content,ts) VALUES(?,?,?,?)", (uid, role, content[:4000], now_iso()))
    self.x("DELETE FROM msgs WHERE uid=? AND id NOT IN (SELECT id FROM msgs WHERE uid=? ORDER BY id DESC LIMIT ?)", (uid, uid, MSG_KEEP))
DB.add_msg = _db_add_msg

def _db_log(self, uid, kind, info=""):
    self.x("INSERT INTO events(ts,uid,kind,info) VALUES(?,?,?,?)", (now_iso(), uid, kind, str(info)[:200]))
    self.x("DELETE FROM events WHERE id < COALESCE((SELECT MAX(id) FROM events),0) - ?", (EVENT_KEEP,))
DB.log = _db_log

try:
    db.c.execute("PRAGMA synchronous=NORMAL")
    db.c.execute("PRAGMA cache_size=-1500")
    db.commit()
except Exception:
    pass

async def send_image_result(message, context, data, prompt):
    save_media(context, message.chat_id, "last_img", data)
    context.user_data["last_prompt"] = prompt
    await message.reply_photo(photo=data, caption=f"🎨 {prompt[:700]}", reply_markup=kb([
        [("🎞 GIF کن", "img:gif"), ("🎭 استیکر کن", "img:st")],
        [("🔄 دوباره", "img:again"), ("🧩 ۴ نسخه", "img:quad")],
        [("🔙 منو", "m:main")]]))

async def send_gif_result(message, context, data, caption):
    save_media(context, message.chat_id, "last_gif", data)
    await message.reply_animation(animation=InputFile(data, filename="mafa.gif"), caption=caption[:900], reply_markup=kb([
        [("📥 فایل GIF", "gif:dl"), ("🎭 استیکر متحرک", "gif:webm")],
        [("🖼 استیکر ثابت", "gif:webp")],
        [("🔙 منو", "m:main")]]))

async def cb_gif_dl(update, context):
    q = update.callback_query; data = load_media(context, "last_gif")
    if not data:
        await q.answer("اول یک GIF بساز", show_alert=True); return
    await q.answer()
    await q.message.reply_document(InputFile(data, filename="mafa.gif"), caption="📥 فایل GIF خام")

async def cb_gif_webp(update, context):
    q = update.callback_query; data = load_media(context, "last_gif")
    if not data:
        await q.answer("اول یک GIF بساز", show_alert=True); return
    await q.answer("🎭 ساخت استیکر...")
    try:
        png = gif_first_frame(data)
        webp = await asyncio.to_thread(webp_sticker, png)
        await q.message.reply_sticker(InputFile(webp, filename="mafa.webp"))
    except Exception:
        pass
    gc_now()

async def cb_gif_webm(update, context):
    q = update.callback_query; data = load_media(context, "last_gif")
    if not data:
        await q.answer("اول یک GIF بساز", show_alert=True); return
    if not ffmpeg_ok():
        await q.answer("ffmpeg لازم است", show_alert=True); return
    await q.answer("🎭 ساخت استیکر متحرک...")
    try:
        webm = await webm_sticker(data)
        await q.message.reply_sticker(InputFile(webm, filename="mafa.webm"))
    except Exception:
        pass
    gc_now()

async def cb_img_gif(update, context):
    q = update.callback_query; await q.answer()
    data = load_media(context, "last_img")
    if not data:
        await q.message.reply_text("🎞 اول عکس بساز یا بفرست."); return
    await gif_photo_flow(update, context, data)

async def cb_img_st(update, context):
    q = update.callback_query; await q.answer()
    data = load_media(context, "last_img")
    if not data:
        await q.message.reply_text("🎭 اول عکس بساز یا بفرست."); return
    await sticker_flow(update, context, img_bytes=data)

async def cb_img_vision(update, context):
    q = update.callback_query; data = load_media(context, "last_img")
    if not data:
        await q.answer("اول عکس بفرست", show_alert=True); return
    await q.answer("👁 تحلیل...")
    try:
        out = await ai_vision(update.effective_user.id, data, "")
        await send_long(q.message, out)
    except Exception:
        pass
    gc_now()

# ---------------- مغز (GitHub) ----------------
try:
    if not BRAIN_URL:
        BRAIN_URL = "https://raw.githubusercontent.com/morning1079mor-arch/mafa-bot-Dita-/main/brain.json"
except NameError:
    BRAIN_URL = "https://raw.githubusercontent.com/morning1079mor-arch/mafa-bot-Dita-/main/brain.json"
BRAIN_PATH = "brain_cache.json"
BRAIN = {}

async def brain_fetch():
    global BRAIN
    if not BRAIN_URL:
        return False
    try:
        r = await _http().get(BRAIN_URL, timeout=20, follow_redirects=True)
        if r.status_code != 200 or len(r.content) > 300000:
            return False
        d = r.json()
        if not isinstance(d, dict):
            return False
        BRAIN = d
        with open(BRAIN_PATH, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        return True
    except Exception:
        return False

def brain_get(k, default=None):
    v = BRAIN.get(k, default)
    return default if v is None else v

async def brain_loop(app):
    while True:
        await asyncio.sleep(900)
        await brain_fetch()

async def cmd_brain(update, context):
    if not db.is_admin(update.effective_user.id):
        await update.effective_message.reply_text("⛔ فقط ادمین."); return
    if context.args and context.args[0].lower() == "reload":
        ok = await brain_fetch()
        await update.effective_message.reply_text("🧠 " + ("✅ آپدیت شد" if ok else "❌ نشد"))
        return
    await update.effective_message.reply_text(
        f"🧠 Brain\n🔗 مخزن: {'✅ وصل' if BRAIN_URL else '❌'}\n📦 نسخه: {BRAIN.get('version', '—')}\n/brain reload")

_ar_prev = ai_raw
async def ai_raw(msgs, max_tokens=1400, model=None, temperature=0.7):
    rules = brain_get("chat_rules", "")
    try:
        if rules and msgs and msgs[0].get("role") == "system":
            c = msgs[0].get("content")
            if isinstance(c, str) and BOT_NAME in c:
                msgs = [dict(msgs[0])] + list(msgs[1:])
                msgs[0]["content"] = c + "\n" + str(rules)
    except Exception:
        pass
    return await _ar_prev(msgs, max_tokens, model, temperature)

# ---------------- گروه ----------------
if not db.one("SELECT name FROM sqlite_master WHERE type='table' AND name='groups'"):
    db.c.execute("CREATE TABLE groups(id INTEGER PRIMARY KEY, title TEXT, s TEXT DEFAULT '{}', added TEXT, active INTEGER DEFAULT 1)")
    db.c.commit()
else:
    _mc = [r[1] for r in db.c.execute("PRAGMA table_info(groups)").fetchall()]
    for _n, _d in (("title", "TEXT"), ("s", "TEXT DEFAULT '{}'"), ("added", "TEXT"), ("active", "INTEGER DEFAULT 1")):
        if _n not in _mc:
            try:
                db.c.execute("ALTER TABLE groups ADD COLUMN %s %s" % (_n, _d))
            except Exception:
                pass
    db.c.commit()

_F_C = {}

def _f_get(gid):
    now = time.time()
    c = _F_C.get(gid)
    if c and now - c[0] < 30:
        return c[1]
    row = db.one("SELECT s FROM groups WHERE id=?", (gid,))
    try:
        d = json.loads(row) if row else {}
    except Exception:
        d = {}
    if not isinstance(d, dict):
        d = {}
    d.setdefault("talk", 1)
    if len(_F_C) > 300:
        _F_C.clear()
    _F_C[gid] = (now, d)
    return d

def _f_set(gid, **kw):
    db.x("INSERT OR IGNORE INTO groups(id,title,added) VALUES(?,?,?)", (gid, "", now_iso()))
    d = dict(_f_get(gid)); d.update(kw)
    db.x("UPDATE groups SET s=? WHERE id=?", (json.dumps(d, ensure_ascii=False), gid))
    _F_C.pop(gid, None)

def _f_addr(m, context):
    t = (m.text or m.caption or "")
    if not t:
        return None
    rm = m.reply_to_message
    if rm and rm.from_user and rm.from_user.id == context.bot.id:
        return t
    un = (BOT_USERNAME_CACHE or "").lower()
    if un and ("@" + un) in t.lower():
        return re.sub(r"@" + re.escape(un), "", t, flags=re.I).strip()
    mm = re.match(r"^\s*(مافا|mafa|ربات|بات|bot)\b[,:\s]*(.*)$", t, re.I | re.S)
    if mm:
        return mm[2].strip() or t
    return None

async def _f_ai(m, context, q):
    if not q:
        return
    w = None
    try:
        w = await m.reply_text("🧠 ...")
    except Exception:
        w = None
    try:
        sys = (f"تو {BOT_NAME} هستی و در گروه «{m.chat.title or ''}» گفت‌وگو می‌کنی. "
               "به زبان کاربر، کوتاه و دقیق جواب بده (حداکثر ۸ خط). بدون حاشیه. اگر مطمئن نیستی صادقانه بگو.")
        out = await ai_raw([{"role": "system", "content": sys}, {"role": "user", "content": q}], 900)
        if w:
            await safe_delete(w)
        await send_long(m, out)
    except Exception:
        if w:
            await safe_delete(w)

def _f_filter(update):
    m = update.effective_message
    if not m or update.edited_message:
        return False
    if m.chat.type not in ("group", "supergroup"):
        return False
    if m.new_chat_members or m.left_chat_member:
        return False
    t = (m.text or "")
    if t.startswith("/"):
        return t[1:].split("@")[0].split()[0].lower() in ("talk", "ai", "ram")
    return True

async def on_group_final(update, context):
    m = update.effective_message
    gid = m.chat.id
    usr = update.effective_user
    uid = usr.id if usr else 0
    t = (m.text or m.caption or "").strip()
    try:
        db.x("INSERT OR IGNORE INTO groups(id,title,added) VALUES(?,?,?)", (gid, m.chat.title or "", now_iso()))
    except Exception:
        pass
    try:
        if t.startswith("/"):
            parts = t.split()
            cmd = parts[0][1:].split("@")[0].lower()
            arg = t[len(parts[0]):].strip()
            if cmd == "talk":
                val = {"off": 0, "0": 0, "on": 1, "1": 1, "all": 2, "2": 2}.get(arg.lower(), 1)
                _f_set(gid, talk=val)
                await m.reply_text("💬 حالت: " + {0: "خاموش 🔇", 1: "فقط خطاب 🙋", 2: "همه 💬"}[val])
                return
            if cmd == "ai":
                if arg:
                    await _f_ai(m, context, arg)
                else:
                    await m.reply_text("🧠 /ai سؤال")
                return
            return
        if not usr or usr.is_bot:
            return
        mode = int(_f_get(gid).get("talk", 1))
        q = _f_addr(m, context)
        if q:
            await _f_ai(m, context, q); return
        if mode == 2 and t:
            await _f_ai(m, context, t); return
    except Exception:
        pass

# ---------------- سپر + انتقال RAM→دیسک ----------------
_m_prev = on_message
async def on_message(update, context):
    try:
        await _m_prev(update, context)
    except Exception as e:
        try:
            db.log(0, "error", f"msg: {type(e).__name__}: {str(e)[:120]}")
        except Exception:
            pass
        if update.effective_message and update.effective_message.chat.type == "private":
            try:
                await update.effective_message.reply_text("⚠️ خطا: " + str(e)[:120])
            except Exception:
                pass
    finally:
        uid = update.effective_user.id if update.effective_user else 0
        moved = False
        for name in ("last_img", "last_gif"):
            data = context.user_data.pop(name, None)
            if data:
                try:
                    save_media(context, uid, name, data); moved = True
                except Exception:
                    pass
        if moved:
            gc_now()

_cb_prev = on_callback
async def on_callback(update, context):
    try:
        await _cb_prev(update, context)
    except Exception as e:
        try:
            db.log(0, "error", f"cb: {type(e).__name__}: {str(e)[:120]}")
        except Exception:
            pass

_mb_prev = on_member
async def on_member(update, context):
    try:
        await _mb_prev(update, context)
    except Exception as e:
        try:
            db.log(0, "error", f"member: {type(e).__name__}: {str(e)[:120]}")
        except Exception:
            pass

async def cmd_ram(update, context):
    if not db.is_admin(update.effective_user.id):
        await update.effective_message.reply_text("⛔ فقط ادمین."); return
    n = len([x for x in os.listdir(MEDIA_DIR) if os.path.isfile(os.path.join(MEDIA_DIR, x))])
    await update.effective_message.reply_text(f"🧠 RAM: {ram_mb()}MB | همزمانی: {MAX_CONCURRENCY} | کش: {n}")

# ---------------- راه‌اندازی ----------------
_pi_prev = post_init
async def post_init(app):
    global HTTP
    await _pi_prev(app)
    try:
        old = HTTP
        HTTP = httpx.AsyncClient(timeout=httpx.Timeout(120, connect=20),
                                 limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
                                 follow_redirects=True)
        if old:
            await old.aclose()
    except Exception:
        pass
    await brain_fetch()
    app.bot_data["brain_task"] = app.create_task(brain_loop(app))
    app.add_handler(MessageHandler(_f_filter, on_group_final), group=-100)
    logging.info("🏁 MASTER ready | RAM %sMB", ram_mb())

def main():
    app = (Application.builder().token(TOKEN)
           .concurrent_updates(6)
           .post_init(post_init).post_shutdown(post_shutdown).build())
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("cmd_") and name != "cmd_unknown" and asyncio.iscoroutinefunction(fn):
            app.add_handler(CommandHandler(name[4:], fn)); n += 1
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(ChatMemberHandler(on_member, ChatMemberHandler.MY_CHAT_MEMBER))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND & ~filters.StatusUpdate.ALL, on_message))
    app.add_handler(MessageHandler(filters.COMMAND, cmd_unknown))
    app.add_error_handler(on_error)
    logging.info("🚀 MASTER | %s commands", n)
    app.run_polling(allowed_updates=[Update.MESSAGE, Update.CALLBACK_QUERY, Update.MY_CHAT_MEMBER],
                    drop_pending_updates=True)
if __name__ == "__main__":
    main()
