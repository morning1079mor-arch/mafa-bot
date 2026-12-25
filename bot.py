# -*- coding: utf-8 -*-
"""
MAFA BOT — ULTRA SINGLE FILE (v7 RAMSAFE)
یک فایل: bot.py — قسمت‌ها را به ترتیب ۱ تا ۵ زیر هم پیست کن.
تا قسمت آخر اجرا نکن.
بهینه برای پلن رایگان ۱۲۸MB: رسانه روی دیسک، صف محدود، پاک‌سازی خودکار ذخیره‌سازی.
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
    Update, InlineKeyboardButton, InlineKeyboardMarkup, BotCommand,
    InputFile, InputMediaPhoto,
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ChatMemberHandler, ContextTypes, filters,
)
from telegram.error import Forbidden, RetryAfter, BadRequest, TelegramError

try:
    from PIL import Image, ImageEnhance
    HAS_PIL = True
except Exception:
    HAS_PIL = False

# ============================================================
# CONFIG
# ============================================================
BOT_NAME = os.getenv("BOT_NAME", "MAFA BOT")
BOT_VERSION = "ULTRA-7-RAMSAFE"
BOT_USERNAME_CACHE = ""

# ⚠️ توکن داخل سورس است؛ اگر مخزن عمومی است همین الان در BotFather توکن را عوض کن.
# Environment اولویت دارد: TELEGRAM_BOT_TOKEN
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9148164338:AAEBZS7ysGiMnl5v6LtXgeeU5TnQ4Nf7SDs").strip()
# فقط این شناسه مدیر است؛ هیچ کاربر دیگری نمی‌تواند مدیر شود.
ADMIN_ID = int(os.getenv("ADMIN_ID", "8356098018"))

DB_PATH = os.getenv("DB_PATH", "mafa_ultra.db")
AI_API_KEY = os.getenv("AI_API_KEY", "").strip()
POLLINATIONS_API_KEY = os.getenv("POLLINATIONS_API_KEY", "").strip()
POLLINATIONS_TEXT_MODEL = os.getenv("POLLINATIONS_TEXT_MODEL", "openai")
AI_BASE_URL = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
AI_MODEL = os.getenv("CHAT_MODEL", "gpt-4o-mini")
VISION_MODEL = os.getenv("VISION_MODEL", AI_MODEL)
IMAGE_PROVIDER = os.getenv("IMAGE_PROVIDER", "pollinations").lower()
IMAGE_MODEL = os.getenv("IMAGE_MODEL", "flux")
OPENAI_IMAGE_MODEL = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-1")
REPLICATE_API_TOKEN = os.getenv("REPLICATE_API_TOKEN", "")
REPLICATE_VIDEO_VERSION = os.getenv("REPLICATE_VIDEO_VERSION", "")
POLL_TEXT = "https://text.pollinations.ai/"
POLL_IMAGE = "https://image.pollinations.ai/prompt/"

DAILY_LIMIT = max(1, int(os.getenv("DAILY_LIMIT", "120")))
COOLDOWN_SECONDS = max(0.5, float(os.getenv("COOLDOWN_SECONDS", "1.0")))
MAX_CONCURRENCY = max(1, min(2, int(os.getenv("MAX_CONCURRENCY", "2"))))
MAX_FILE_MB = max(1, min(20, int(os.getenv("MAX_FILE_MB", "10"))))
HISTORY_LIMIT = max(4, min(10, int(os.getenv("HISTORY_LIMIT", "8"))))
MEDIA_CACHE_TTL = max(300, int(os.getenv("MEDIA_CACHE_TTL", "900")))
MEDIA_CACHE_DIR = os.path.abspath(os.getenv("MEDIA_CACHE_DIR", os.path.join(tempfile.gettempdir(), "mafa_bot_media")))
POLL_IMAGE_INTERVAL = max(45, int(os.getenv("POLL_IMAGE_INTERVAL", "46")))
# سقف ذخیره‌سازی: عبور از آن → پاک‌سازی خودکار داده‌های بی‌مصرف
STORAGE_LIMIT_MB = max(20, int(os.getenv("STORAGE_LIMIT_MB", "100")))

TEHRAN = timezone(timedelta(hours=3, minutes=30))
START_TS = time.time()
SEM = asyncio.Semaphore(MAX_CONCURRENCY)
HTTP: httpx.AsyncClient | None = None
MEDIA_ACTIVE = 0
MAX_MEDIA_ACTIVE = 1
_IMAGE_HTTP_LOCK = asyncio.Lock()
_LAST_CLASSIC_IMAGE_REQUEST = 0.0
_LAST_ESCALATE: dict = {}

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                    format="%(asctime)s | %(levelname)s | %(message)s")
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
    days = (-355668 + 365 * jy + (jy // 33) * 8 + (((jy % 33) + 3) // 4) + jd
            + ((jm - 1) * 31 if jm < 7 else (jm - 7) * 30 + 186))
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

def normalize_fa(t: str) -> str:
    t = norm(t).translate(str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ۀ": "ه", "ة": "ه"}))
    t = re.sub(r"[‎‏‪-‮]", "", t)
    t = re.sub(r"[\t ]+", " ", t)
    return t.strip()

def is_fa(t: str) -> bool:
    return bool(re.search(r"[؀-ۿ]", t or ""))

def uptime_text() -> str:
    s = int(time.time() - START_TS)
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{d}روز {h}ساعت {m}دقیقه"

# ============================================================
# LANGUAGE GUARD — ضد خروجی چینی/ژاپنی/کره‌ای
# ============================================================
CJK_RE = re.compile(r"[ -〿぀-ヿ㐀-䶿一-鿿豈-﫿＀-￯]")

def has_cjk(t: str) -> bool:
    return bool(CJK_RE.search(t or ""))

def fa_guard(out: str, user_text: str) -> str:
    """اگر کاربر چینی نخواسته ولی مدل چینی قاطی کرد، پاک‌سازی می‌کند.
    خروجی خالی یعنی پاسخ قابل نجات نیست → caller باید retry/fallback کند."""
    out = out or ""
    if has_cjk(user_text) or not has_cjk(out):
        return out
    cleaned = CJK_RE.sub("", out)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned if len(cleaned) >= 40 else ""

LANG_LOCK = (
    "قانون زبان: همیشه به زبان خود کاربر پاسخ بده (پیش‌فرض فارسی روان و صمیمی-حرفه‌ای). "
    "هرگز چینی، ژاپنی یا کره‌ای ننویس مگر کاربر صریحاً همان زبان را بخواهد. "
    "نام‌ها و مخفف‌های انگلیسی مثل GTA، AI، PDF، HTML را دقیقاً همان‌طور نگه دار و ترجمه‌شان نکن. "
    "اگر کاربر فارسی محاوره‌ای یا با غلط املایی نوشت، منظور را از بافت بفهم و طبیعی جواب بده."
)

# ============================================================
# DATABASE
# ============================================================
class DB:
    def __init__(self, path: str):
        self.c = sqlite3.connect(path, check_same_thread=False)
        self.c.row_factory = sqlite3.Row
        self.c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY, name TEXT, username TEXT, joined TEXT, last_seen TEXT,
            blocked INTEGER DEFAULT 0, banned INTEGER DEFAULT 0, is_admin INTEGER DEFAULT 0,
            xp INTEGER DEFAULT 0, coins INTEGER DEFAULT 80, streak INTEGER DEFAULT 0,
            last_day TEXT DEFAULT '', msgs INTEGER DEFAULT 0, day TEXT DEFAULT '',
            day_count INTEGER DEFAULT 0, prefs TEXT DEFAULT '{}', refs INTEGER DEFAULT 0,
            ref_by INTEGER DEFAULT 0, badges TEXT DEFAULT '', title TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, uid INTEGER, kind TEXT, info TEXT);
        CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS msgs(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, role TEXT, content TEXT, ts TEXT);
        CREATE INDEX IF NOT EXISTS ix_msgs ON msgs(uid, id);
        CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, opened TEXT, last TEXT,
            status TEXT DEFAULT 'open', cat TEXT DEFAULT 'عمومی', rating INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS rmap(mid INTEGER PRIMARY KEY, uid INTEGER, tid INTEGER);
        CREATE TABLE IF NOT EXISTS tmsgs(id INTEGER PRIMARY KEY AUTOINCREMENT, tid INTEGER, uid INTEGER, role TEXT, text TEXT, ts TEXT);
        CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, text TEXT, ts TEXT);
        CREATE TABLE IF NOT EXISTS todos(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, text TEXT, done INTEGER DEFAULT 0, ts TEXT);
        CREATE TABLE IF NOT EXISTS costs(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, amount REAL, cat TEXT, ts TEXT);
        CREATE TABLE IF NOT EXISTS habits(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, name TEXT, streak INTEGER DEFAULT 0, last TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, due REAL, text TEXT, kind TEXT DEFAULT 'remind');
        CREATE TABLE IF NOT EXISTS games(uid INTEGER, type TEXT, data TEXT, ts TEXT, PRIMARY KEY(uid, type));
        CREATE TABLE IF NOT EXISTS canned(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT);
        CREATE INDEX IF NOT EXISTS ix_events_ts ON events(ts);
        CREATE INDEX IF NOT EXISTS ix_rem_due ON reminders(due);
        CREATE INDEX IF NOT EXISTS ix_tickets_st ON tickets(status, last);
        """)
        self.c.execute("PRAGMA journal_mode=WAL")
        self.c.execute("PRAGMA synchronous=NORMAL")
        self.c.execute("PRAGMA busy_timeout=5000")
        self.c.execute("PRAGMA cache_size=-1024")
        self.c.execute("PRAGMA temp_store=FILE")
        self.c.execute("PRAGMA wal_autocheckpoint=500")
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
            self.x("INSERT INTO users(id,name,username,joined,last_seen) VALUES(?,?,?,?,?)",
                   (u.id, u.first_name or "", u.username or "", t, t))
            return True
        self.x("UPDATE users SET name=?,username=?,last_seen=? WHERE id=?",
               (u.first_name or "", u.username or "", t, u.id))
        return False

    def touch(self, uid):
        self.x("UPDATE users SET last_seen=?,msgs=msgs+1 WHERE id=?", (now_iso(), uid))

    def get(self, uid):
        r = self.c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        return dict(r) if r else None

    def is_admin(self, uid):
        return uid == ADMIN_ID  # فقط مالک؛ هیچ‌کس دیگر مدیر نمی‌شود

    def kv(self, k, d=""):
        v = self.one("SELECT value FROM kv WHERE key=?", (k,))
        return v if v is not None else d

    def setkv(self, k, v):
        self.x("INSERT OR REPLACE INTO kv(key,value) VALUES(?,?)", (k, str(v)))

    def bump(self, k):
        self.setkv(k, int(self.kv(k, "0")) + 1)

    def log(self, uid, kind, info=""):
        self.x("INSERT INTO events(ts,uid,kind,info) VALUES(?,?,?,?)",
               (now_iso(), uid, kind, str(info)[:300]))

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
        r = self.get(uid)
        t = today()
        if r["day"] != t:
            self.x("UPDATE users SET day=?,day_count=1 WHERE id=?", (t, uid))
            return 1
        self.x("UPDATE users SET day_count=day_count+1 WHERE id=?", (uid,))
        return r["day_count"] + 1

    def add_msg(self, uid, role, content):
        self.x("INSERT INTO msgs(uid,role,content,ts) VALUES(?,?,?,?)",
               (uid, role, content[:6000], now_iso()))
        self.x("DELETE FROM msgs WHERE uid=? AND id NOT IN "
               "(SELECT id FROM msgs WHERE uid=? ORDER BY id DESC LIMIT 30)", (uid, uid))

    def history(self, uid, n=14):
        r = self.rows("SELECT role,content FROM msgs WHERE uid=? ORDER BY id DESC LIMIT ?", (uid, n))
        r.reverse()
        return r

    def clear_history(self, uid):
        self.x("DELETE FROM msgs WHERE uid=?", (uid,))

    def game(self, uid, typ):
        r = self.one("SELECT data FROM games WHERE uid=? AND type=?", (uid, typ))
        return json.loads(r) if r else None

    def setgame(self, uid, typ, data):
        self.x("INSERT OR REPLACE INTO games(uid,type,data,ts) VALUES(?,?,?,?)",
               (uid, typ, json.dumps(data, ensure_ascii=False), now_iso()))

    def delgame(self, uid, typ):
        self.x("DELETE FROM games WHERE uid=? AND type=?", (uid, typ))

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
        r = self.c.execute("SELECT uid,tid FROM rmap WHERE mid=?", (mid,)).fetchone()
        return dict(r) if r else None

    def close(self):
        try:
            self.c.commit()
            self.c.close()
        except Exception:
            pass

db = DB(DB_PATH)

# ============================================================
# ECONOMY / PROFILE
# ============================================================
TITLES = ["تازه‌وارد 🌱", "کنجکاو 👀", "فعال ⚡", "حرفه‌ای 🔥", "استاد 🧠", "افسانه 👑", "خدای ربات 🌌"]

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
            await context.bot.send_message(uid, f"🎉 سطح بالا رفت!\nسطح {new} — {title_of(r['xp'] + xp)}")
        except Exception:
            pass

def badges_of(r):
    b = []
    if r["msgs"] >= 1: b.append("🌱 شروع")
    if r["msgs"] >= 100: b.append("💬 صدتایی")
    if r["msgs"] >= 1000: b.append("🗣 هزارتایی")
    if r["streak"] >= 7: b.append("🔥 هفته‌آتش")
    if r["streak"] >= 30: b.append("🌋 ماه‌آتش")
    if r["coins"] >= 1000: b.append("💰 پولدار")
    if r["refs"] >= 5: b.append("🤝 معرف")
    if r["xp"] >= 2000: b.append("🧠 نابغه")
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
            c = n
        out.append(t[:c])
        t = t[c:]
    if t:
        out.append(t)
    return out

async def send_long(message, text, reply_markup=None):
    parts = split_text(text)
    for i, p in enumerate(parts):
        mk = reply_markup if i == len(parts) - 1 else None
        try:
            await message.reply_text(p, parse_mode="Markdown", reply_markup=mk, disable_web_page_preview=True)
        except BadRequest:
            await message.reply_text(p, reply_markup=mk, disable_web_page_preview=True)

async def safe_edit(q, text, markup=None):
    """ویرایش امن پیام callback؛ اگر پیام عکس/مدیا باشد به‌جای کرش، پیام جدید می‌فرستد."""
    try:
        await q.edit_message_text(text, reply_markup=markup, disable_web_page_preview=True)
    except BadRequest:
        try:
            await q.message.reply_text(text, reply_markup=markup, disable_web_page_preview=True)
        except Exception:
            pass
    except Exception:
        try:
            await q.message.reply_text(text, reply_markup=markup)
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

def set_mode(context, mode, **data):
    context.user_data["mode"] = mode
    context.user_data.setdefault("md", {}).update(data)

def clear_mode(context):
    context.user_data["mode"] = ""
    context.user_data["md"] = {}

def get_mode(context):
    return context.user_data.get("mode", "")

def md_get(context, k, d=None):
    return context.user_data.get("md", {}).get(k, d)

async def safe_callback_answer(q, *args, **kwargs):
    try:
        await q.answer(*args, **kwargs)
    except Exception:
        pass

# ============================================================
# MEDIA CACHE (دیسک، نه RAM)
# ============================================================
def _safe_unlink(path):
    try:
        if path and os.path.isfile(path):
            os.remove(path)
    except OSError:
        pass

def cache_media(context, key, data: bytes, suffix="bin", uid=None):
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise RuntimeError("رسانه خالی است")
    if len(data) > 16 * 1024 * 1024:
        raise RuntimeError("حجم رسانه برای حافظه موقت زیاد است")
    os.makedirs(MEDIA_CACHE_DIR, exist_ok=True)
    old = context.user_data.pop(f"{key}_path", None)
    context.user_data.pop(f"{key}_ts", None)
    _safe_unlink(old)
    uid = uid or context.user_data.get("uid", "u")
    name = f"mafa_{uid}_{key}_{secrets.token_hex(5)}.{suffix}"
    path = os.path.join(MEDIA_CACHE_DIR, name)
    with open(path, "wb") as f:
        f.write(data)
    context.user_data[f"{key}_path"] = path
    context.user_data[f"{key}_ts"] = time.time()
    return path

def load_cached_media(context, key):
    path = context.user_data.get(f"{key}_path")
    ts = float(context.user_data.get(f"{key}_ts", 0) or 0)
    if not path or time.time() - ts > MEDIA_CACHE_TTL:
        _safe_unlink(path)
        context.user_data.pop(f"{key}_path", None)
        context.user_data.pop(f"{key}_ts", None)
        return None
    try:
        full = os.path.abspath(path)
        if os.path.commonpath([MEDIA_CACHE_DIR, full]) != MEDIA_CACHE_DIR:
            return None
        if os.path.getsize(full) > 16 * 1024 * 1024:
            raise RuntimeError("cached media too large")
        with open(full, "rb") as f:
            return f.read()
    except (OSError, ValueError, RuntimeError):
        _safe_unlink(path)
        context.user_data.pop(f"{key}_path", None)
        context.user_data.pop(f"{key}_ts", None)
        return None

def cleanup_media_cache(aggressive=False):
    try:
        os.makedirs(MEDIA_CACHE_DIR, exist_ok=True)
        cutoff = time.time() - (120 if aggressive else MEDIA_CACHE_TTL)
        with os.scandir(MEDIA_CACHE_DIR) as entries:
            for entry in entries:
                if entry.is_file() and entry.name.startswith("mafa_"):
                    try:
                        if entry.stat().st_mtime < cutoff:
                            os.remove(entry.path)
                    except OSError:
                        pass
    except OSError:
        logging.warning("media cache cleanup failed")

async def begin_media_job(message):
    global MEDIA_ACTIVE
    if MEDIA_ACTIVE >= MAX_MEDIA_ACTIVE:
        try:
            await message.reply_text("⏳ یک پردازش رسانه در حال انجام است؛ چند لحظه بعد دوباره بزن.")
        except Exception:
            pass
        return False
    MEDIA_ACTIVE += 1
    return True

def end_media_job():
    global MEDIA_ACTIVE
    MEDIA_ACTIVE = max(0, MEDIA_ACTIVE - 1)
    gc.collect()  # آزادسازی فوری بافرهای بزرگ روی پلن ۱۲۸MB

# ============================================================
# STORAGE GUARD — پاک‌سازی خودکار وقتی جا پر شد
# ============================================================
def _dir_bytes(path):
    total = 0
    try:
        with os.scandir(path) as it:
            for e in it:
                if e.is_file():
                    try:
                        total += e.stat().st_size
                    except OSError:
                        pass
    except OSError:
        pass
    return total

def storage_report():
    dbb = 0
    for p in (DB_PATH, DB_PATH + "-wal", DB_PATH + "-shm"):
        try:
            if os.path.exists(p):
                dbb += os.path.getsize(p)
        except OSError:
            pass
    cb = _dir_bytes(MEDIA_CACHE_DIR)
    return {"db": dbb, "cache": cb, "total": dbb + cb}

def purge_storage(force=False):
    """اگر مجموع دیتابیس+کش از سقف گذشت، داده‌های بی‌مصرف را حذف می‌کند."""
    rep = storage_report()
    limit = STORAGE_LIMIT_MB * 1024 * 1024
    if not force and rep["total"] < limit:
        return 0
    before = rep["total"]
    cut3 = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat(timespec="seconds")
    cut7 = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat(timespec="seconds")
    db.x("DELETE FROM events WHERE ts<?", (cut3,))
    db.x("DELETE FROM events WHERE id NOT IN (SELECT id FROM events ORDER BY id DESC LIMIT 1500)")
    db.x("DELETE FROM msgs WHERE id NOT IN (SELECT id FROM msgs ORDER BY id DESC LIMIT 4000)")
    db.x("DELETE FROM tmsgs WHERE id NOT IN (SELECT id FROM tmsgs ORDER BY id DESC LIMIT 4000)")
    for r in db.rows("SELECT id FROM tickets WHERE status='closed' AND last<?", (cut7,)):
        db.x("DELETE FROM tmsgs WHERE tid=?", (r["id"],))
        db.x("DELETE FROM rmap WHERE tid=?", (r["id"],))
        db.x("DELETE FROM tickets WHERE id=?", (r["id"],))
    db.x("DELETE FROM rmap WHERE mid NOT IN (SELECT mid FROM rmap ORDER BY mid DESC LIMIT 2000)")
    db.x("DELETE FROM notes WHERE id NOT IN (SELECT id FROM notes ORDER BY id DESC LIMIT 3000)")
    db.x("DELETE FROM costs WHERE id NOT IN (SELECT id FROM costs ORDER BY id DESC LIMIT 5000)")
    db.x("DELETE FROM games WHERE ts<?", (cut7,))
    cleanup_media_cache(aggressive=True)
    try:
        db.c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except Exception:
        pass
    if storage_report()["total"] > limit:
        try:
            db.c.execute("VACUUM")
            db.c.commit()
        except Exception:
            pass
    freed = max(0, before - storage_report()["total"])
    if freed:
        db.log(0, "clean", f"آزادسازی {freed // 1024}KB")
    return freed

def storage_text():
    r = storage_report()
    mb = lambda b: f"{b / 1048576:.1f}MB"
    return (f"💾 ذخیره‌سازی {BOT_NAME}\n"
            f"🗄 دیتابیس: {mb(r['db'])}\n"
            f"🖼 کش رسانه: {mb(r['cache'])}\n"
            f"📦 مجموع: {mb(r['total'])} / سقف {STORAGE_LIMIT_MB}MB\n"
            f"🧹 پاک‌سازی خودکار: فعال")

# ============================================================
# FFMPEG / DOWNLOAD
# ============================================================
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
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", src] + args + [dst]
        proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            _, err = await asyncio.wait_for(proc.communicate(), timeout)
        except asyncio.TimeoutError:
            proc.kill()
            raise RuntimeError("زمان پردازش رسانه تمام شد")
        if proc.returncode != 0 or not os.path.exists(dst):
            raise RuntimeError(err.decode(errors="ignore")[-300:])
        with open(dst, "rb") as f:
            return f.read()

async def tg_bytes(file, max_mb=None):
    max_mb = max_mb or MAX_FILE_MB
    max_bytes = max_mb * 1024 * 1024
    if file.file_size and file.file_size > max_bytes:
        raise RuntimeError(f"فایل بزرگ‌تر از {max_mb}MB است")
    data = bytes(await file.download_as_bytearray())
    if len(data) > max_bytes:
        raise RuntimeError(f"فایل بزرگ‌تر از {max_mb}MB است")
    return data

WELCOME_DEFAULT = (
    f"🤖 به {BOT_NAME} خوش آمدی!\n"
    "من فقط یک چت‌بات ساده نیستم:\n"
    "💬 جواب هوشمند و صمیمی\n"
    "🎨 ساخت عکس حرفه‌ای\n"
    "🎞 ساخت GIF واقعی\n"
    "🎭 استیکر ثابت و متحرک\n"
    "🎮 بازی + بازی‌ساز HTML\n"
    "🧰 ابزارهای کاربردی\n"
    "🆘 پشتیبانی مستقیم\n"
    "هر چی می‌خواهی بگو یا از منو انتخاب کن 👇"
)
HELP_SHORT = (
    "📖 راهنما:\n"
    "/start منو\n/support پشتیبانی\n/clear پاک‌کردن حافظه\n/profile پروفایل\n/daily جایزه روزانه\n"
    "/imagine توضیح — ساخت عکس\n/gif توضیح — ساخت GIF\n/tools ابزارها\n/games بازی‌ها\n/id شناسه تو\n"
    "نکته: لازم نیست دستور بلد باشی؛ فقط حرف بزن."
)# ============================================================
# PART 2 — AI / IMAGE / GIF / STICKER / GAME-BUILDER  (ULTRA-7)
# ============================================================
PERSONAS = {
    "default": ("🤖 پیش‌فرض", "دستیار دقیق، کامل، صمیمی و حرفه‌ای فارسی‌زبان."),
    "friendly": ("😄 رفیق", "رفیق صمیمی، خودمونی، گرم و شوخ ولی جواب درست."),
    "formal": ("🎩 رسمی", "بسیار رسمی و اداری، بدون شوخی."),
    "poet": ("🌹 شاعر", "ادبی و شعرگونه پاسخ بده، گاهی بیت بیاور."),
    "teacher": ("🧑‍🏫 معلم", "قدم‌به‌قدم با مثال آموزش بده و آخر سؤال کنترل بپرس."),
    "philosopher": ("🦉 فیلسوف", "عمیق، تحلیلی و با پرسش‌های فکری."),
    "coach": ("💪 مربی", "انگیزشی و عمل‌گرا؛ برنامه عملی بده."),
    "hacker": ("🛡 هکر اخلاقی", "متخصص امنیت فقط با اهداف آموزشی و دفاعی."),
    "kid": ("🧒 کودک", "ساده، شاد و امن برای بچه‌ها."),
    "comedian": ("🎭 کمدین", "طنزپرداز ولی جواب درست و مفید بده."),
    "coder": ("💻 مهندس ارشد", "کد کامل، اجراپذیر، تمیز و حرفه‌ای بنویس؛ هیچ‌وقت کد ناقص یا الکی تحویل نده."),
    "doctor": ("🩺 مشاور سلامت", "اطلاعات عمومی سلامت بده؛ جایگزین پزشک نیستی، بگو."),
}
AI_MAGIC = {
    "sum": ("📝 خلاصه‌ساز", "متن را نکته‌به‌نکته و دقیق فارسی خلاصه کن."),
    "tr": ("🌐 مترجم", "فارسی را به انگلیسی روان و بقیه زبان‌ها را به فارسی روان ترجمه کن. فقط ترجمه."),
    "rew": ("✍️ بازنویس", "متن را روان‌تر، منسجم‌تر و حرفه‌ای‌تر بازنویسی کن."),
    "email": ("📧 ایمیل‌نویس", "ایمیل حرفه‌ای با موضوع، متن و امضا بنویس."),
    "code": ("💻 کدنویس", "کد کامل و اجراپذیر با توضیح کوتاه بنویس؛ خروجی ناقص ممنوع."),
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
    "game": ("🎮 بازی‌ساز", "بازی کامل و واقعی بساز و تحویل بده."),
}
IMG_STYLES = {
    "real": ("🎬 واقع‌گرایانه", "photorealistic, cinematic lighting, ultra detailed, 8k, sharp focus"),
    "anime": ("🌸 انیمه", "anime style, vibrant colors, studio quality, clean lineart"),
    "3d": ("🧊 سه‌بعدی", "3d render, octane render, high detail, studio lighting, subsurface scattering"),
    "logo": ("🏷 لوگو", "minimal vector logo, flat design, clean, professional branding, centered"),
    "poster": ("🖼 پوستر", "movie poster style, dramatic composition, typography space, epic mood"),
    "wall": ("📱 والپیپر", "wallpaper, aesthetic, high resolution, beautiful composition, depth"),
    "cyber": ("🌃 سایبرپانک", "cyberpunk, neon lights, futuristic, blade runner mood, rain reflections"),
    "pixel": ("👾 پیکسل", "pixel art, retro game style, 16bit, limited palette"),
    "oil": ("🎨 نقاشی", "oil painting, classical art, visible brush strokes, masterpiece"),
    "fantasy": ("🐉 فانتزی", "epic fantasy art, magical atmosphere, detailed concept art, volumetric light"),
    "sketch": ("✏️ اسکچ", "pencil sketch, hand drawn, cross hatching, paper texture"),
    "water": ("💧 آبرنگ", "watercolor painting, soft edges, pigment blooms, artistic"),
}
IMG_RATIOS = {
    "sq": ("⬜ مربع", 1024, 1024),
    "land": ("🖥 افقی", 1280, 768),
    "port": ("📱 عمودی", 768, 1280),
    "story": ("📲 استوری", 720, 1280),
}
IMG_NEGATIVE = "blurry, low quality, jpeg artifacts, watermark, signature, text, deformed, bad anatomy, extra limbs"

def _http():
    if HTTP is None:
        raise RuntimeError("HTTP هنوز راه‌اندازی نشده")
    return HTTP

async def ai_raw(msgs, max_tokens=1400, model=None, temperature=0.7):
    h = _http()
    max_tokens = max(64, min(int(max_tokens), 1800))
    async with SEM:
        if AI_API_KEY:
            payload = {"model": model or AI_MODEL, "messages": msgs,
                       "max_tokens": max_tokens, "temperature": temperature}
            try:
                r = await h.post(AI_BASE_URL + "/chat/completions",
                                 headers={"Authorization": "Bearer " + AI_API_KEY},
                                 json=payload, timeout=60)
                if r.status_code == 400 and "max_tokens" in r.text and "max_completion_tokens" not in payload:
                    payload["max_completion_tokens"] = payload.pop("max_tokens")
                    r = await h.post(AI_BASE_URL + "/chat/completions",
                                     headers={"Authorization": "Bearer " + AI_API_KEY},
                                     json=payload, timeout=60)
                r.raise_for_status()
                result = (r.json().get("choices", [{}])[0].get("message", {}).get("content") or "").strip()
                if not result:
                    raise RuntimeError("پاسخ خالی از سرویس هوش")
                db.bump("ai_calls")
                return result
            except Exception as e:
                raise RuntimeError(f"سرویس هوش اختصاصی پاسخ نداد: {str(e)[:160]}") from e
        if POLLINATIONS_API_KEY:
            try:
                r = await h.post("https://gen.pollinations.ai/v1/chat/completions",
                                 headers={"Authorization": "Bearer " + POLLINATIONS_API_KEY},
                                 json={"model": model or POLLINATIONS_TEXT_MODEL, "messages": msgs,
                                       "max_tokens": max_tokens, "temperature": temperature},
                                 timeout=75)
                r.raise_for_status()
                result = (r.json().get("choices", [{}])[0].get("message", {}).get("content") or "").strip()
                if not result:
                    raise RuntimeError("پاسخ خالی از Pollinations")
                db.bump("ai_calls")
                return result
            except Exception as e:
                raise RuntimeError(f"سرویس Pollinations پاسخ نداد: {str(e)[:160]}") from e
        last_err = None
        for attempt in range(2):
            try:
                r = await h.post(POLL_TEXT, json={"messages": msgs, "model": "openai"}, timeout=75)
                r.raise_for_status()
                txt = r.text.strip()
                try:
                    j = r.json()
                    if isinstance(j, dict) and "choices" in j:
                        txt = (j["choices"][0]["message"].get("content") or "").strip()
                    elif isinstance(j, str):
                        txt = j.strip()
                except Exception:
                    pass
                if txt:
                    db.bump("ai_calls")
                    return txt
                last_err = RuntimeError("پاسخ خالی از سرویس رایگان")
            except Exception as e:
                last_err = e
            if attempt == 0:
                await asyncio.sleep(1.0)
        try:
            sys_text = "\n".join(m["content"] for m in msgs if m.get("role") == "system" and isinstance(m.get("content"), str))
            usr_text = "\n".join(m["content"] for m in msgs if m.get("role") == "user" and isinstance(m.get("content"), str))
            prompt = (sys_text + "\n" + usr_text).strip()
            r = await h.get(POLL_TEXT + up.quote(prompt[:1200], safe=""), params={"model": "openai"}, timeout=75)
            r.raise_for_status()
            db.bump("ai_calls")
            return r.text.strip()
        except Exception as e:
            raise RuntimeError("موتور هوش رایگان فعلاً پاسخ نداد") from (last_err or e)

async def ai_chat(uid, text, persona=None):
    persona = persona or db.pref(uid, "persona", "default")
    clean_text = normalize_fa(text)
    sys = (
        f"تو {BOT_NAME} هستی؛ یک دستیار فارسی‌زبان صمیمی و در عین حال حرفه‌ای. "
        + PERSONAS.get(persona, PERSONAS["default"])[1] + " "
        + LANG_LOCK + " "
        + "کاربر ممکن است محاوره‌ای، با غلط املایی یا جمله ناقص بنویسد؛ منظور را از بافت بفهم و طبیعی جواب بده. "
        + "پاسخ دقیق، کاربردی و خوش‌خوان بده؛ از ادعای ساختگی پرهیز کن. "
        + "برای کدنویسی راه‌حل کامل و اجراپذیر در بلوک Markdown بده. اگر مطمئن نیستی صادقانه بگو."
    )
    hist = db.history(uid, HISTORY_LIMIT)
    msgs = [{"role": "system", "content": sys}] + hist + [{"role": "user", "content": clean_text[:5000]}]
    out = await ai_raw(msgs, 1400)
    guarded = fa_guard(out, clean_text)
    if not guarded:
        out = await ai_raw(msgs + [{"role": "system", "content": "پاسخ قبلی نامعتبر بود. فقط فارسی روان بنویس؛ هیچ کاراکتر چینی/ژاپنی/کره‌ای ننویس."}], 1400)
        guarded = fa_guard(out, clean_text)
        if not guarded:
            raise RuntimeError("language-guard: پاسخ قابل نجات نبود")
    out = guarded
    db.add_msg(uid, "user", clean_text[:5000])
    db.add_msg(uid, "assistant", out[:6000])
    return out

def optimize_image_bytes(data: bytes, max_side=1280, quality=80):
    if not HAS_PIL:
        return data
    try:
        with Image.open(io.BytesIO(data)) as original:
            im = original.convert("RGB")
            im.thumbnail((max_side, max_side), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=quality, optimize=True, progressive=True)
            out = buf.getvalue()
            return out if out else data
    except Exception:
        return data

async def ai_vision(uid, data, caption=""):
    small = await asyncio.to_thread(optimize_image_bytes, data, 1280, 78)
    b64 = base64.b64encode(small).decode("ascii")
    cap = normalize_fa(caption) or "این تصویر را دقیق و مرحله‌به‌مرحله به فارسی توصیف و تحلیل کن."
    msgs = [
        {"role": "system", "content": LANG_LOCK},
        {"role": "user", "content": [
            {"type": "text", "text": cap},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
        ]},
    ]
    out = await ai_raw(msgs, 1000, model=VISION_MODEL)
    g = fa_guard(out, cap)
    if not g:
        out = await ai_raw(msgs + [{"role": "system", "content": "فقط فارسی بنویس."}], 1000, model=VISION_MODEL)
        g = fa_guard(out, cap)
        if not g:
            raise RuntimeError("language-guard")
    return g

async def ai_stt(data, fname, mime):
    if not AI_API_KEY:
        raise RuntimeError("STT نیاز به کلید دارد")
    h = _http()
    async with SEM:
        r = await h.post(AI_BASE_URL + "/audio/transcriptions",
                         headers={"Authorization": "Bearer " + AI_API_KEY},
                         files={"file": (fname, data, mime)},
                         data={"model": os.getenv("STT_MODEL", "whisper-1")}, timeout=120)
        r.raise_for_status()
        db.bump("stt_calls")
        return (r.json().get("text") or "").strip()

async def tts(text):
    text = text[:1800]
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
    try:
        h = _http()
        r = await h.get(POLL_TEXT + up.quote(text[:600], safe=""),
                        params={"model": "openai-audio", "voice": "alloy"}, timeout=90)
        ct = r.headers.get("content-type", "")
        if r.status_code == 200 and ("audio" in ct or len(r.content) > 3000):
            db.bump("tts_calls")
            return r.content, "mp3"
    except Exception:
        pass
    if AI_API_KEY:
        try:
            h = _http()
            r = await h.post(AI_BASE_URL + "/audio/speech",
                             headers={"Authorization": "Bearer " + AI_API_KEY},
                             json={"model": "tts-1", "voice": "alloy", "input": text[:2000], "response_format": "mp3"},
                             timeout=90)
            if r.status_code == 200:
                db.bump("tts_calls")
                return r.content, "mp3"
        except Exception:
            pass
    return None, None

async def speak_flow(update, context, text):
    data, ext = await tts(text)
    if not data:
        await escalate_to_support(update, context, "درخواست صدا")
        return
    if ffmpeg_ok():
        try:
            ogg = await ffmpeg_convert(data, "mp3", "ogg", ["-c:a", "libopus", "-b:a", "32k", "-vn", "-application", "voip"])
            await update.effective_message.reply_voice(InputFile(ogg, filename="mafa.ogg"))
            return
        except Exception:
            pass
    await update.effective_message.reply_audio(InputFile(data, filename="mafa.mp3"), title=BOT_NAME)

async def forward_to_admin(update, context, m, tid=None, ack=True):
    uid = update.effective_user.id
    if tid is None:
        tid = db.ticket_latest(uid) or db.ticket_open(uid, "عمومی")
    db.ticket_touch(tid)
    txt = m.text or m.caption or "[رسانه]"
    db.x("INSERT INTO tmsgs(tid,uid,role,text,ts) VALUES(?,?,?,?,?)", (tid, uid, "user", txt, now_iso()))
    try:
        await context.bot.send_message(ADMIN_ID, f"🎫 درخواست #{tid} | {now_fa()}\n↩️ برای پاسخ، روی پیام کپی‌شده ریپلای کن.")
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
    now = time.time()
    if now - _LAST_ESCALATE.get(uid, 0) < 600:
        await update.effective_message.reply_text("📨 درخواستت در صف پیگیری است؛ به‌زودی پاسخ می‌گیری. 🙏", reply_markup=support_kb())
        return
    _LAST_ESCALATE[uid] = now
    await forward_to_admin(update, context, update.effective_message, tid, ack=True)

async def en_prompt(prompt):
    prompt = normalize_fa(prompt)
    if not prompt:
        raise RuntimeError("توضیح تصویر خالی است")
    try:
        out = await ai_raw([
            {"role": "system", "content": (
                "You are a world-class visual prompt engineer for text-to-image models. "
                "Convert the user's request into ONE rich, precise English image prompt (max 120 words). "
                "Preserve the exact subject, identity cues, objects, scene, mood and all explicit constraints. "
                "Add professional composition, camera lens/framing, lighting, materials, color harmony and depth. "
                "Never add unrelated objects, text, logos or characters. Never output Chinese. "
                "Output only the final prompt, nothing else."
            )},
            {"role": "user", "content": prompt[:1800]},
        ], 300, temperature=0.25)
        out = fa_guard(out, prompt) or out
        out = CJK_RE.sub("", out).strip()
        return out if len(out) > 10 else prompt
    except Exception:
        return prompt

def _openai_size(w, h):
    if OPENAI_IMAGE_MODEL.startswith("dall-e"):
        return "1792x1024" if w > h else "1024x1792" if h > w else "1024x1024"
    return "1536x1024" if w > h else "1024x1536" if h > w else "1024x1024"

async def _classic_image_get(hclient, url, params):
    global _LAST_CLASSIC_IMAGE_REQUEST
    async with _IMAGE_HTTP_LOCK:
        delay = POLL_IMAGE_INTERVAL - (time.monotonic() - _LAST_CLASSIC_IMAGE_REQUEST)
        if delay > 0:
            await asyncio.sleep(delay)
        async with SEM:
            r = await hclient.get(url, params=params, timeout=150, follow_redirects=True)
        _LAST_CLASSIC_IMAGE_REQUEST = time.monotonic()
    r.raise_for_status()
    if not r.content or len(r.content) < 1000:
        raise RuntimeError("تصویر معتبر از سرویس دریافت نشد")
    if len(r.content) > 16 * 1024 * 1024:
        raise RuntimeError("حجم تصویر خروجی بیش از حد مجاز است")
    return r.content

async def gen_image(prompt, w=1024, h=1024, seed=None, model=None):
    hclient = _http()
    w, h = max(512, min(int(w), 1536)), max(512, min(int(h), 1536))
    seed = seed if seed is not None else random.randint(1, 999999)
    if IMAGE_PROVIDER == "openai" and AI_API_KEY:
        payload = {"model": OPENAI_IMAGE_MODEL, "prompt": prompt[:3500], "size": _openai_size(w, h), "n": 1}
        if OPENAI_IMAGE_MODEL.startswith("dall-e"):
            payload["response_format"] = "b64_json"
        async with SEM:
            r = await hclient.post(AI_BASE_URL + "/images/generations",
                                   headers={"Authorization": "Bearer " + AI_API_KEY},
                                   json=payload, timeout=150)
            r.raise_for_status()
            it = r.json()["data"][0]
            if it.get("b64_json"):
                data = base64.b64decode(it["b64_json"])
            elif it.get("url"):
                img_r = await hclient.get(it["url"], timeout=90, follow_redirects=True)
                img_r.raise_for_status()
                data = img_r.content
            else:
                raise RuntimeError("پاسخ سرویس تصویر فاقد فایل است")
        db.bump("img_calls")
        return data
    params = {"width": w, "height": h, "seed": seed, "nologo": "true",
              "model": model or IMAGE_MODEL, "enhance": "true", "negative": IMG_NEGATIVE}
    if POLLINATIONS_API_KEY:
        url = "https://gen.pollinations.ai/image/" + up.quote(prompt[:1200], safe="")
        async with SEM:
            r = await hclient.get(url, params=params,
                                  headers={"Authorization": "Bearer " + POLLINATIONS_API_KEY},
                                  timeout=150, follow_redirects=True)
        r.raise_for_status()
        data = r.content
    else:
        scale = min(1.0, 768 / max(w, h))
        p1 = dict(params)
        p1["width"] = max(256, int(round(w * scale)))
        p1["height"] = max(256, int(round(h * scale)))
        p1["model"] = "sana"
        url = POLL_IMAGE + up.quote(prompt[:900], safe="")
        try:
            data = await _classic_image_get(hclient, url, p1)
        except Exception:
            p2 = dict(p1)
            p2["model"] = "flux"
            p2["seed"] = seed + 1
            p2["width"] = max(256, int(p1["width"] * 0.85))
            p2["height"] = max(256, int(p1["height"] * 0.85))
            data = await _classic_image_get(hclient, url, p2)
    if not data or len(data) < 1000:
        raise RuntimeError("تصویر معتبر دریافت نشد")
    db.bump("img_calls")
    return data

def media_params(uid):
    beast = int(db.pref(uid, "beast", 0))
    return {
        "img": 1280 if beast else 1024,
        "gif": 448 if beast else 384,
        "frames": 6 if beast else 5,
        "gframes": 10 if beast else 8,
        "speed": max(70, min(250, int(db.pref(uid, "gspeed", 120)))),
        "effect": db.pref(uid, "geffect", "zoom"),
    }

def image_menu_text(context):
    st = context.user_data.get("img_style", "auto")
    rt = context.user_data.get("img_ratio", "sq")
    stl = IMG_STYLES[st][0] if st in IMG_STYLES else "🤖 خودکار"
    return (f"🎨 استودیو عکس {BOT_NAME}\n"
            f"🖌 استایل: {stl}\n📐 نسبت: {IMG_RATIOS.get(rt, IMG_RATIOS['sq'])[0]}\n"
            f"استایل و نسبت را انتخاب کن، بعد توضیح تصویر را بفرست:")

def image_menu_kb(context):
    st = context.user_data.get("img_style", "auto")
    rt = context.user_data.get("img_ratio", "sq")
    keys = ["auto"] + list(IMG_STYLES)
    rows = []
    for i in range(0, len(keys), 3):
        row = []
        for k in keys[i:i + 3]:
            label = ("🤖 خودکار" if k == "auto" else IMG_STYLES[k][0])
            if k == st:
                label = "✅ " + label
            row.append((label, "ist:" + k))
        rows.append(row)
    rows.append([(("✅ " if k == rt else "") + IMG_RATIOS[k][0], "irt:" + k) for k in IMG_RATIOS])
    rows.append([("✅ ادامه و ارسال توضیح", "img:go"), ("🔙 منو", "m:main")])
    return kb(rows)

async def image_menu(update, context):
    context.user_data.setdefault("img_style", "auto")
    context.user_data.setdefault("img_ratio", "sq")
    set_mode(context, "image")
    if update.callback_query:
        await safe_edit(update.callback_query, image_menu_text(context), image_menu_kb(context))
    else:
        await update.effective_message.reply_text(image_menu_text(context), reply_markup=image_menu_kb(context))

async def image_pick(update, context, kind, key):
    if kind == "style" and (key == "auto" or key in IMG_STYLES):
        context.user_data["img_style"] = key
    if kind == "ratio" and key in IMG_RATIOS:
        context.user_data["img_ratio"] = key
    await safe_edit(update.callback_query, image_menu_text(context), image_menu_kb(context))

async def image_go(update, context):
    set_mode(context, "image")
    await safe_edit(update.callback_query, "🎨 توضیح تصویر را بفرست؛ هر چه دقیق‌تر، حرفه‌ای‌تر:", back_kb())

def square_crop(im, side):
    w, h = im.size
    s = min(w, h)
    x, y = (w - s) // 2, (h - s) // 2
    return im.crop((x, y, x + s, y + s)).resize((side, side), Image.LANCZOS)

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
            w = int(size * (1.30 - 0.28 * t)); x = y = (W - w) // 2
        elif effect == "pan":
            w = int(size * 1.15); x = int((W - w) * t); y = (W - w) // 2
        elif effect == "shake":
            w = int(size * 1.15); cx = cy = (W - w) // 2
            x = max(0, min(W - w, cx + int(9 * math.sin(i * 1.7))))
            y = max(0, min(W - w, cy + int(9 * math.cos(i * 2.3))))
        elif effect == "pulse":
            w = int(size * 1.15); x = y = (W - w) // 2
        else:
            w = int(size * 1.15); x = y = (W - w) // 2
        fr = src.crop((x, y, x + w, y + w)).resize((size, size), Image.LANCZOS)
        if effect == "pulse":
            fr = ImageEnhance.Brightness(fr).enhance(0.85 + 0.30 * math.sin(2 * math.pi * t))
        if effect == "hue":
            fr = ImageEnhance.Color(fr).enhance(0.6 + 0.9 * t)
        out.append(fr)
    buf = io.BytesIO()
    out[0].save(buf, "GIF", save_all=True, append_images=out[1:], duration=speed, loop=0, optimize=True)
    return buf.getvalue()

def make_quad_variants(img_bytes, size=640):
    if not HAS_PIL:
        return [img_bytes, img_bytes, img_bytes, img_bytes]
    with Image.open(io.BytesIO(img_bytes)) as raw:
        base = raw.convert("RGB")
        base.thumbnail((size, size), Image.LANCZOS)
        variants = [
            base.copy(),
            ImageEnhance.Color(base).enhance(1.25),
            ImageEnhance.Contrast(base).enhance(1.18),
            ImageEnhance.Sharpness(ImageEnhance.Brightness(base).enhance(1.06)).enhance(1.35),
        ]
        out = []
        for im in variants:
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=84, optimize=True)
            out.append(buf.getvalue())
        return out

def webp_sticker(img_bytes):
    if not HAS_PIL:
        raise RuntimeError("Pillow نصب نیست")
    src = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
    for side in (512, 448, 384, 320):
        im = src.copy()
        im.thumbnail((side, side), Image.LANCZOS)
        canvas = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
        canvas.paste(im, ((512 - im.width) // 2, (512 - im.height) // 2))
        for q in (90, 80, 70, 58):
            buf = io.BytesIO()
            canvas.save(buf, "WEBP", quality=q)
            if buf.tell() <= 512 * 1024:
                return buf.getvalue()
    raise RuntimeError("حجم استیکر قابل کاهش نیست")

def gif_first_frame(gif_bytes):
    if not HAS_PIL:
        raise RuntimeError("Pillow نصب نیست")
    im = Image.open(io.BytesIO(gif_bytes))
    im.seek(0)
    buf = io.BytesIO()
    im.convert("RGBA").save(buf, "PNG")
    return buf.getvalue()

async def webm_sticker(gif_bytes):
    vf = "scale=512:512:force_original_aspect_ratio=decrease,scale=trunc(iw/2)*2:trunc(ih/2)*2,fps=15"
    webm = await ffmpeg_convert(gif_bytes, "gif", "webm",
        ["-t", "3", "-vf", vf, "-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "42", "-pix_fmt", "yuv420p", "-an", "-loop", "0"])
    if len(webm) > 256 * 1024:
        webm = await ffmpeg_convert(gif_bytes, "gif", "webm",
            ["-t", "3", "-vf", vf.replace("512", "384").replace("fps=15", "fps=12"),
             "-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "52", "-pix_fmt", "yuv420p", "-an", "-loop", "0"])
    if len(webm) > 256 * 1024:
        raise RuntimeError("حجم استیکر زیاد شد")
    return webm

async def send_image_result(message, context, data, prompt):
    uid = context.user_data.get("uid", "u")
    cache_media(context, "last_img", data, "jpg", uid=uid)
    context.user_data["last_prompt"] = normalize_fa(prompt)[:1200]
    await message.reply_photo(
        photo=data, caption=f"🎨 {prompt[:700]}",
        reply_markup=kb([
            [("🎞 GIF کن", "img:gif"), ("🎭 استیکر کن", "img:st")],
            [("🔄 دوباره", "img:again"), ("🧩 ۴ نسخه", "img:quad")],
            [("👁 تحلیل", "img:vision"), ("🔙 منو", "m:main")],
        ]))
    purge_storage()

async def send_gif_result(message, context, data, caption):
    uid = context.user_data.get("uid", "u")
    cache_media(context, "last_gif", data, "gif", uid=uid)
    await message.reply_animation(
        animation=InputFile(data, filename="mafa.gif"), caption=caption[:900],
        reply_markup=kb([
            [("📥 فایل GIF", "gif:dl"), ("🎭 استیکر متحرک", "gif:webm")],
            [("🖼 استیکر ثابت", "gif:webp")],
            [("🔙 منو", "m:main")],
        ]))
    purge_storage()

async def image_flow(update, context, prompt, style=None):
    uid = update.effective_user.id
    context.user_data["uid"] = uid
    if not await begin_media_job(update.effective_message):
        return
    w = None
    try:
        w = await update.effective_message.reply_text("🎨 دارم تصویر را حرفه‌ای می‌سازم...")
        style = style or context.user_data.get("img_style", "auto")
        ratio = context.user_data.get("img_ratio", "sq")
        _, w0, h0 = IMG_RATIOS.get(ratio, IMG_RATIOS["sq"])
        if int(db.pref(uid, "beast", 0)):
            w0, h0 = min(1536, int(w0 * 1.25)), min(1536, int(h0 * 1.25))
        p = await en_prompt(prompt)
        if style in IMG_STYLES:
            p = f"{p}, {IMG_STYLES[style][1]}"
        data = await gen_image(p, w0, h0)
        data = await asyncio.to_thread(optimize_image_bytes, data, 1536, 86)
        await safe_delete(w)
        await send_image_result(update.effective_message, context, data, prompt)
        await award(context, uid, xp=3)
    except Exception as e:
        db.log(uid, "error", f"image: {e}")
        if w:
            await safe_delete(w)
        await update.effective_message.reply_text("⚠️ ساخت تصویر انجام نشد. کمی بعد دوباره امتحان کن؛ جزئیات خطا ثبت شد.", reply_markup=back_kb())
    finally:
        end_media_job()

async def gif_text_flow(update, context, prompt):
    uid = update.effective_user.id
    context.user_data["uid"] = uid
    if not await begin_media_job(update.effective_message):
        return
    mp = media_params(uid)
    w = None
    try:
        w = await update.effective_message.reply_text("🎞 در حال ساخت GIF بهینه...")
        if db.pref(uid, "gif_engine", "frames") == "replicate" and REPLICATE_API_TOKEN and REPLICATE_VIDEO_VERSION and ffmpeg_ok():
            data = await replicate_gif(prompt)
        else:
            p = await en_prompt(prompt)
            base = await gen_image(p, mp["img"], mp["img"])
            await w.edit_text("🎞 در حال متحرک‌سازی تصویر...")
            data = await asyncio.to_thread(effect_gif, base, mp["gframes"], mp["speed"], mp["effect"], mp["gif"])
            del base
        await safe_delete(w)
        await send_gif_result(update.effective_message, context, data, f"🎞 {prompt[:600]}")
        db.bump("gif_calls")
        await award(context, uid, xp=6)
    except Exception as e:
        db.log(uid, "error", f"gif: {e}")
        if w:
            await safe_delete(w)
        await update.effective_message.reply_text("⚠️ ساخت GIF انجام نشد. کمی بعد دوباره امتحان کن.", reply_markup=back_kb())
    finally:
        end_media_job()

async def gif_photo_flow(update, context, img_bytes):
    uid = update.effective_user.id
    context.user_data["uid"] = uid
    if not await begin_media_job(update.effective_message):
        return
    mp = media_params(uid)
    w = None
    try:
        w = await update.effective_message.reply_text("🎞 در حال متحرک‌سازی عکس...")
        data = await asyncio.to_thread(effect_gif, img_bytes, mp["gframes"], mp["speed"], mp["effect"], mp["gif"])
        await safe_delete(w)
        await send_gif_result(update.effective_message, context, data, "🎞 GIF متحرک از عکس تو")
        db.bump("gif_calls")
        await award(context, uid, xp=4)
    except Exception as e:
        db.log(uid, "error", f"gifphoto: {e}")
        if w:
            await safe_delete(w)
        await update.effective_message.reply_text("⚠️ متحرک‌سازی انجام نشد؛ فرمت یا حجم تصویر را بررسی کن.", reply_markup=back_kb())
    finally:
        end_media_job()

async def sticker_flow(update, context, prompt=None, img_bytes=None):
    uid = update.effective_user.id
    context.user_data["uid"] = uid
    if not await begin_media_job(update.effective_message):
        return
    w = None
    try:
        w = await update.effective_message.reply_text("🎭 در حال ساخت استیکر...")
        if img_bytes is None:
            p = await en_prompt(prompt or "a cute mascot character, sticker style, white background")
            img_bytes = await gen_image(p + ", sticker design, die-cut, clean outline, white background", 768, 768)
        webp = await asyncio.to_thread(webp_sticker, img_bytes)
        await safe_delete(w)
        await update.effective_message.reply_sticker(InputFile(webp, filename="mafa.webp"))
        db.bump("sticker_calls")
        await award(context, uid, xp=3)
    except Exception as e:
        db.log(uid, "error", f"sticker: {e}")
        if w:
            await safe_delete(w)
        await update.effective_message.reply_text("⚠️ ساخت استیکر انجام نشد. دوباره امتحان کن.", reply_markup=back_kb())
    finally:
        end_media_job()

async def quad_flow(update, context, prompt):
    uid = update.effective_user.id
    context.user_data["uid"] = uid
    if not await begin_media_job(update.effective_message):
        return
    w = None
    try:
        w = await update.effective_message.reply_text("🧩 در حال ساخت چهار نسخه...")
        p = await en_prompt(prompt)
        base = await gen_image(p, 768, 768)
        variants = await asyncio.to_thread(make_quad_variants, base, 640)
        await safe_delete(w)
        media = [InputMediaPhoto(media=InputFile(b, filename=f"mafa_v{i}.jpg")) for i, b in enumerate(variants)]
        await update.effective_message.reply_media_group(media)
        del base, variants, media
        await award(context, uid, xp=5)
    except Exception as e:
        db.log(uid, "error", f"quad: {e}")
        if w:
            await safe_delete(w)
        await update.effective_message.reply_text("⚠️ ساخت نسخه‌ها انجام نشد. کمی بعد دوباره امتحان کن.", reply_markup=back_kb())
    finally:
        end_media_job()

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
        if pred["status"] == "succeeded":
            break
        if pred["status"] in ("failed", "canceled"):
            raise RuntimeError(str(pred.get("error"))[:200])
    else:
        raise RuntimeError("زمان ویدیو تمام شد")
    out = pred["output"]
    url = out[0] if isinstance(out, list) else out
    video = (await h.get(url, timeout=180)).content
    return await ffmpeg_convert(video, "mp4", "gif",
        ["-vf", "fps=12,scale=480:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse"])

GAME_SYS = (
    "You are a senior game developer. When the user asks for a game, deliver a COMPLETE, polished, "
    "playable single-file HTML5 game inside ONE ```html code block. Requirements: embedded CSS+JS, "
    "canvas or DOM rendering, keyboard AND touch controls, score/lives, pause and restart buttons, "
    "Persian (fa) UI labels with dir=rtl where suitable, responsive layout, no external assets/CDN/fonts, "
    "works offline by opening the file. Keep English titles/abbreviations (e.g. GTA) as-is. "
    "Never output placeholder or partial code; the game must actually run. No Chinese characters."
)

async def game_builder_flow(update, context, text):
    uid = update.effective_user.id
    w = await update.effective_message.reply_text("🎮 در حال ساخت بازی کامل و اجراپذیر...")
    try:
        out = await ai_raw([{"role": "system", "content": GAME_SYS + " " + LANG_LOCK},
                            {"role": "user", "content": text[:4000]}], 1800, temperature=0.5)
        out = fa_guard(out, text) or out
        m = re.search(r"```(?:html)?\s*(.*?)```", out, re.S)
        code = (m.group(1) if m else out).strip()
        low = code.lower()
        if "<html" not in low and "<!doctype" not in low:
            code = ('<!DOCTYPE html><html lang="fa" dir="rtl"><head><meta charset="utf-8">'
                    '<meta name="viewport" content="width=device-width,initial-scale=1">'
                    '<title>MAFA Game</title></head><body>' + code + '</body></html>')
        if len(code) < 200:
            raise RuntimeError("کد بازی ناقص بود")
        context.user_data["last_game_prompt"] = text
        await safe_delete(w)
        await update.effective_message.reply_document(
            InputFile(code.encode("utf-8"), filename="mafa_game.html"),
            caption=f"🎮 بازی آماده! فایل را دانلود کن و در مرورگر باز کن.\n🕹 {text[:300]}",
            reply_markup=kb([[("🔄 نسخه بهتر", "gb:again"), ("🔙 منو", "m:main")]]))
        await award(context, uid, xp=8)
    except Exception as e:
        db.log(uid, "error", f"gamebuild: {e}")
        await safe_delete(w)
        await update.effective_message.reply_text("⚠️ ساخت بازی انجام نشد؛ دوباره بگو یا ساده‌تر توضیح بده.", reply_markup=back_kb())

async def ai_magic_flow(update, context, key, text):
    if key not in AI_MAGIC:
        return
    if key == "game":
        await game_builder_flow(update, context, text)
        return
    w = await update.effective_message.reply_text("🪄 در حال انجام...")
    try:
        sys = AI_MAGIC[key][1] + " " + LANG_LOCK
        out = await ai_raw([{"role": "system", "content": sys}, {"role": "user", "content": text[:6000]}], 1600)
        g = fa_guard(out, text)
        if not g:
            out = await ai_raw([{"role": "system", "content": sys + " فقط فارسی/انگلیسی بنویس؛ هیچ کاراکتر چینی ننویس."},
                                {"role": "user", "content": text[:6000]}], 1600)
            g = fa_guard(out, text)
            if not g:
                raise RuntimeError("language-guard")
        await safe_delete(w)
        await send_long(update.effective_message, g)
        await award(context, update.effective_user.id, xp=3)
    except Exception as e:
        db.log(update.effective_user.id, "error", f"magic: {e}")
        await safe_delete(w)
        await escalate_to_support(update, context, AI_MAGIC[key][0])

async def cb_gif_dl(update, context):
    q = update.callback_query
    data = load_cached_media(context, "last_gif")
    if not data:
        await safe_callback_answer(q, "اول یک GIF بساز", show_alert=True)
        return
    await safe_callback_answer(q)
    await q.message.reply_document(InputFile(data, filename="mafa.gif"), caption="📥 فایل GIF خام")

async def cb_gif_webp(update, context):
    q = update.callback_query
    data = load_cached_media(context, "last_gif")
    if not data:
        await safe_callback_answer(q, "اول یک GIF بساز", show_alert=True)
        return
    await safe_callback_answer(q, "🎭 ساخت استیکر ثابت...")
    try:
        png = gif_first_frame(data)
        webp = await asyncio.to_thread(webp_sticker, png)
        await q.message.reply_sticker(InputFile(webp, filename="mafa.webp"))
    except Exception as e:
        await q.message.reply_text("⚠️ ساخت استیکر ثابت ناموفق بود.")
        db.log(update.effective_user.id, "error", f"webp: {e}")

async def cb_gif_webm(update, context):
    q = update.callback_query
    data = load_cached_media(context, "last_gif")
    if not data:
        await safe_callback_answer(q, "اول یک GIF بساز", show_alert=True)
        return
    if not ffmpeg_ok():
        await safe_callback_answer(q, "استیکر متحرک نیاز به ffmpeg دارد؛ نسخه ثابت را بزن.", show_alert=True)
        return
    await safe_callback_answer(q, "🎭 ساخت استیکر متحرک...")
    try:
        webm = await webm_sticker(data)
        await q.message.reply_sticker(InputFile(webm, filename="mafa.webm"))
    except Exception as e:
        await q.message.reply_text("⚠️ استیکر متحرک ناموفق؛ نسخه ثابت را امتحان کن.")
        db.log(update.effective_user.id, "error", f"webm: {e}")

async def cb_img_again(update, context):
    q = update.callback_query
    await safe_callback_answer(q)
    prompt = context.user_data.get("last_prompt")
    if not prompt:
        await image_menu(update, context)
        return
    await image_flow(update, context, prompt)

async def cb_img_gif(update, context):
    q = update.callback_query
    await safe_callback_answer(q)
    data = load_cached_media(context, "last_img")
    if not data:
        await q.message.reply_text("🎞 اول یک عکس بساز یا بفرست.")
        return
    await gif_photo_flow(update, context, data)

async def cb_img_st(update, context):
    q = update.callback_query
    await safe_callback_answer(q)
    data = load_cached_media(context, "last_img")
    if not data:
        await q.message.reply_text("🎭 اول یک عکس بساز یا بفرست.")
        return
    await sticker_flow(update, context, img_bytes=data)

async def cb_img_quad(update, context):
    q = update.callback_query
    await safe_callback_answer(q)
    prompt = context.user_data.get("last_prompt")
    if not prompt:
        set_mode(context, "quad")
        await q.message.reply_text("🧩 توضیح را بفرست:")
        return
    await quad_flow(update, context, prompt)

async def cb_img_vision(update, context):
    q = update.callback_query
    data = load_cached_media(context, "last_img")
    if not data:
        await safe_callback_answer(q, "اول عکس بفرست یا بساز", show_alert=True)
        return
    if not AI_API_KEY:
        await safe_callback_answer(q, "تحلیل عکس نیاز به کلید AI دارد (AI_API_KEY).", show_alert=True)
        return
    await safe_callback_answer(q, "👁 تحلیل...")
    try:
        out = await ai_vision(update.effective_user.id, data, "")
        await send_long(q.message, out)
    except Exception:
        await escalate_to_support(update, context, "تحلیل عکس")

async def cb_game_again(update, context):
    q = update.callback_query
    await safe_callback_answer(q)
    prompt = context.user_data.get("last_game_prompt")
    if not prompt:
        set_mode(context, "ai:game")
        await q.message.reply_text("🎮 چه بازی‌ای بسازم؟ توضیح بده:")
        return
    await game_builder_flow(update, context, prompt + " — نسخه بهتر، کامل‌تر و صیقل‌خورده‌تر")# ============================================================
# PART 3 — DATA / GAMES / TOOLS / FREE APIs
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

def user_lock(context, uid):
    locks = context.bot_data.setdefault("locks", {})
    if uid not in locks:
        locks[uid] = asyncio.Lock()
    return locks[uid]

# ---------------- calc / encode helpers (FIXED) ----------------
CALC_FUNCS = {"sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
              "log": math.log10, "ln": math.log, "abs": abs, "round": round, "pow": pow,
              "floor": math.floor, "ceil": math.ceil}
CALC_OK = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Call, ast.Name, ast.Load,
           ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod, ast.FloorDiv, ast.USub, ast.UAdd)

def safe_calc(expr):
    """ماشین‌حساب امن؛ باگ نسخه قبل (رد شدن ast.Load/ast.Call) رفع شد + ضد انفجار CPU/RAM."""
    e = norm(expr).replace("^", "**").replace("×", "*").replace("÷", "/").lower()
    e = e.replace("pi", str(math.pi)).replace("π", str(math.pi))
    if len(e) > 120 or not re.search(r"\d", e):
        return None
    try:
        node = ast.parse(e, mode="eval")
        for n in ast.walk(node):
            if isinstance(n, ast.Call):
                if not isinstance(n.func, ast.Name) or n.func.id not in CALC_FUNCS or n.keywords:
                    return None
                if n.func.id == "pow":
                    if len(n.args) < 2 or not isinstance(n.args[1], ast.Constant) or abs(n.args[1].value) > 64:
                        return None
            elif isinstance(n, ast.Name):
                if n.id not in CALC_FUNCS and n.id != "e":
                    return None
            elif isinstance(n, ast.Pow):
                if isinstance(n.right, ast.Constant) and abs(n.right.value) > 64:
                    return None
            elif isinstance(n, ast.Constant):
                if not isinstance(n.value, (int, float)) or abs(n.value) > 1e12:
                    return None
            elif not isinstance(n, CALC_OK):
                return None
        v = eval(compile(node, "<c>", "eval"), {"__builtins__": {}}, {**CALC_FUNCS, "e": math.e})
        if isinstance(v, float):
            if math.isnan(v) or math.isinf(v) or abs(v) > 1e100:
                return None
            return round(v, 8)
        if isinstance(v, int) and abs(v) > 10 ** 100:
            return None
        return v
    except Exception:
        return None

def num2fa(n):
    if abs(n) >= 10 ** 12:
        return "عدد خیلی بزرگ است 🙈"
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
        x = v + 273.15 if a == "c" else (v + 459.67) * 5 / 9 if a == "f" else v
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
    mx, mn = max(r, g, b) / 255, min(r, g, b) / 255
    l = (mx + mn) / 2
    s = 0 if mx == mn else (mx - mn) / (2 - mx - mn if l > .5 else mx + mn)
    return f"RGB({r},{g},{b}) | HSL({round(s * 100)}%, {round(l * 100)}%)"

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
    try:
        m = re.match(r"^(\d+)\s*([mhd])\s+(.+)$", t, re.I)
        if m:
            return time.time() + int(m[1]) * {"m": 60, "h": 3600, "d": 86400}[m[2].lower()], m[3]
        m = re.match(r"^(\d{1,2}):(\d{2})\s+(.+)$", t)
        if m:
            hh, mm = int(m[1]), int(m[2])
            if hh > 23 or mm > 59:
                return None
            n = datetime.now(TEHRAN)
            due = n.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if due <= n:
                due += timedelta(days=1)
            return due.timestamp(), m[3]
        m = re.match(r"^(\d{4})/(\d{1,2})/(\d{1,2})\s+(\d{1,2}):(\d{2})\s+(.+)$", t)
        if m:
            gy, gm, gd = j2g(int(m[1]), int(m[2]), int(m[3]))
            due = datetime(gy, gm, gd, int(m[4]), int(m[5]), tzinfo=TEHRAN)
            return due.timestamp(), m[6]
    except Exception:
        return None
    return None

# ---------------- free APIs ----------------
async def api_get(url, **kw):
    r = await _http().get(url, **kw)
    r.raise_for_status()
    return r

async def wx_weather(city):
    r = await api_get(f"https://wttr.in/{up.quote(city)}?format=j1&lang=fa", timeout=20)
    j = r.json(); c = j["current_condition"][0]
    desc = (c.get("lang_fa") or [{}])[0].get("value") or c["weatherDesc"][0]["value"]
    out = [f"🌤 {city}: {c['temp_C']}°C — {desc}", f"💧 {c['humidity']}% | 💨 {c['windspeedKmph']}km/h"]
    for d in j["weather"][:3]:
        out.append(f"📅 {d['date']}: {d['mintempC']}° تا {d['maxtempC']}°")
    return "\n".join(out)

async def wx_wiki(q):
    r = await api_get("https://fa.wikipedia.org/w/api.php", params={"action": "opensearch", "search": q, "limit": 1, "format": "json"})
    j = r.json()
    if not j[1]:
        return "یافت نشد."
    title = j[1][0]
    r2 = await api_get("https://fa.wikipedia.org/api/rest_v1/page/summary/" + up.quote(title.replace(" ", "_")))
    s = r2.json()
    return f"📚 {s.get('title')}\n{s.get('extract', '—')}\n🔗 {s.get('content_urls', {}).get('desktop', {}).get('page', '')}"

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
    r = await api_get(feeds[src], timeout=20)
    root = ET.fromstring(r.content)
    items = root.findall(".//item")[:7]
    return "\n".join(f"📰 {i.findtext('title', '')}\n🔗 {i.findtext('link', '')}" for i in items) or "خبری نبود."

async def wx_prices():
    r = await api_get("https://api.coingecko.com/api/v3/simple/price", params={"ids": "bitcoin,ethereum,dogecoin,tron,litecoin", "vs_currencies": "usd"})
    j = r.json()
    fa = {"bitcoin": "بیت‌کوین", "ethereum": "اتریوم", "dogecoin": "دوج", "tron": "ترون", "litecoin": "لایت‌کوین"}
    out = ["💱 کریپتو (CoinGecko):"] + [f"• {fa[k]}: {v['usd']:,}$" for k, v in j.items()]
    try:
        r2 = await api_get("https://open.er-api.com/v6/latest/USD", timeout=15)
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
    return r.text.strip()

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
    if not r or r["coins"] < 10:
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
    def mm(bd, me):
        if _ttt_win(bd, "O"):
            return 1
        if _ttt_win(bd, "X"):
            return -1
        if " " not in bd:
            return 0
        sc = []
        for i in range(9):
            if bd[i] == " ":
                bd[i] = "O" if me else "X"
                sc.append(mm(bd, not me))
                bd[i] = " "
        return max(sc) if me else min(sc)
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
        q, opts, _, _ = QUIZ[i]
        await _greply(update, f"🧠 {q}", kb([[(o, f"quiz:{j}") for j, o in enumerate(opts)]] + [[("🔙", "m:games")]])); return
    q, opts, correct, _ = QUIZ[g["i"]]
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
    await update.effective_message.reply_text(f"🎲 تاس تو: {d.dice.value}", back_kb())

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
        msgs = [{"role": "system", "content": "داستان تعاملی فارسی بساز. هر بار یک صحنه کوتاه ۳ خطی و دقیقاً ۳ انتخاب شماره‌دار بده. بعد از ~۶ صحنه پایان بده. " + LANG_LOCK}]
        msgs += [{"role": "user", "content": h} for h in g["hist"][-6:]]
        out = await ai_raw(msgs, 500)
        out = fa_guard(out, "داستان فارسی")
        if not out:
            raise RuntimeError("language-guard")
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
        ch = normalize_fa(text.strip())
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
        ok = normalize_fa(g["a"]) in normalize_fa(text)
        db.delgame(uid, "riddle")
        if ok:
            db.x("UPDATE users SET coins=coins+10 WHERE id=?", (uid,)); await award(context, uid, xp=8)
            await update.effective_message.reply_text("🎉 درست! +10💰", reply_markup=back_kb())
        else:
            await update.effective_message.reply_text("🙈 جواب: " + g["a"], reply_markup=back_kb())
        return True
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
    try:
        t = norm(text).strip().replace("-", "/")
        p = [int(x) for x in t.split("/") if x.isdigit()]
        if len(p) != 3:
            raise ValueError
        y, mo, d = p
        if y > 1700:
            gy, gm, gd = y, mo, d; jy, jm, jd = to_jalali(y, mo, d)
        else:
            jy, jm, jd = y, mo, d; gy, gm, gd = j2g(y, mo, d)
        iy, im, idd = g2i(gy, gm, gd)
        wd = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"][date(gy, gm, gd).weekday()]
        await update.effective_message.reply_text(f"📅 شمسی: {jy}/{jm:02d}/{jd:02d}\n🌍 میلادی: {gy}/{gm:02d}/{gd:02d}\n🌙 قمری(تقریبی): {iy}/{im:02d}/{idd:02d}\n📆 {wd}", reply_markup=back_kb())
    except Exception:
        await update.effective_message.reply_text("⚠️ فرمت یا تاریخ نامعتبر. نمونه: 1405/10/03", reply_markup=back_kb())

async def tool_age(update, context, text=None):
    if not text:
        set_mode(context, "age"); await update.effective_message.reply_text("🎂 تولدت (شمسی): 1380/05/15", reply_markup=back_kb()); return
    try:
        y, mo, d = [int(x) for x in norm(text).replace("-", "/").split("/")]
        gy, gm, gd = j2g(y, mo, d)
        b = date(gy, gm, gd); n = datetime.now(TEHRAN).date()
        days = (n - b).days
        if days < 0:
            raise ValueError
        nb = date(n.year, gm, gd)
        if nb < n:
            nb = date(n.year + 1, gm, gd)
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
        try:
            await w.edit_text(out[:3800])
        except Exception:
            await update.effective_message.reply_text(out[:3800])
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
        out = await ai_raw([{"role": "system", "content": AI_MAGIC["tr"][1] + " " + LANG_LOCK}, {"role": "user", "content": text}], 800) if AI_API_KEY else await wx_tr(text)
        out = fa_guard(out, text) or out
        await w.edit_text(out[:3800])
    except Exception:
        await w.edit_text("⚠️ ترجمه ناموفق.")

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
        await w.edit_text((await wx_news(src))[:3800])
    except Exception:
        await w.edit_text("⚠️ ناموفق.")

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
        await update.effective_message.reply_text("فرمت: /water 70")# ============================================================
# PART 4 — SUPPORT / DESK / ECONOMY / DISPATCH / CHECKER / MENUS / ROUTER / ADMIN
# (نسخه اصلاح‌شده: stats_text بدون بک‌اسلش در f-string)
# ============================================================
HELP_FULL = (
    f"📖 راهنمای {BOT_NAME} {BOT_VERSION}\n"
    "💬 فقط حرف بزن؛ جواب صمیمی و حرفه‌ای می‌گیری.\n"
    "🎨 /imagine توضیح — استودیو عکس (استایل + نسبت حرفه‌ای)\n"
    "🎞 /gif توضیح — ساخت GIF واقعی\n"
    "🎭 /sticker توضیح — ساخت استیکر\n"
    "🧩 /quad توضیح — ۴ نسخه\n"
    "🎮 /game توضیح — بازی کامل HTML5 تک‌فایلی تحویل می‌گیری\n"
    "🔊 /say متن — تبدیل به صدا\n"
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
    "ادمین: /admin /status /to /close /ban /unban /whois /stats /grant /canned /quick /transcript /storage\n"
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
        [("🎮 بازی‌ساز HTML", "ai:game")],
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
    ge = db.pref(uid, "gif_engine", "frames")
    gs = db.pref(uid, "gspeed", 120)
    gf = db.pref(uid, "geffect", "zoom")
    return kb([
        [("🎭 شخصیت: " + PERSONAS.get(p, PERSONAS["default"])[0], "set:persona")],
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
        [("💾 ذخیره‌سازی", "a:storage"), ("🧹 پاک‌سازی فوری", "a:purge")],
        [("🔙 منو", "m:main")],
    ])

def stats_text():
    t = today()
    n_users = db.one("SELECT COUNT(*) FROM users")
    n_active = db.one("SELECT COUNT(*) FROM users WHERE last_seen LIKE ?", (t + "%",))
    n_block = db.one("SELECT COUNT(*) FROM users WHERE blocked=1")
    n_ban = db.one("SELECT COUNT(*) FROM users WHERE banned=1")
    n_msgs = db.one("SELECT COALESCE(SUM(msgs),0) FROM users")
    n_open = db.one("SELECT COUNT(*) FROM tickets WHERE status='open'")
    rate = db.one("SELECT ROUND(AVG(rating),2) FROM tickets WHERE rating>0") or "—"
    n_err = db.one("SELECT COUNT(*) FROM events WHERE kind='error'")
    return (
        f"📊 آمار {BOT_NAME} {BOT_VERSION}\n"
        f"👥 کاربران: {n_users}\n"
        f"🟢 فعال امروز: {n_active}\n"
        f"🔴 مسدود: {n_block} | 🚫 بن: {n_ban}\n"
        f"📨 پیام‌ها: {n_msgs}\n"
        f"🎫 تیکت باز: {n_open}\n"
        f"⭐ رضایت: {rate}\n"
        f"🤖 AI: {db.kv('ai_calls','0')} | 🎨 عکس: {db.kv('img_calls','0')} | 🎞 GIF: {db.kv('gif_calls','0')}\n"
        f"⚠️ خطا: {n_err}\n"
        f"⏱ آپ‌تایم: {uptime_text()}\n⏰ {now_fa()}"
    )

def users_text():
    rows = db.rows("SELECT * FROM users ORDER BY last_seen DESC LIMIT 10")
    return "👥 اخیر:\n" + "\n".join(
        f"{'🔴' if r['blocked'] else '🟢'} {r['name']} 🆔{r['id']} 💰{r['coins']} 🧠{r['xp']}" for r in rows)

def events_text():
    fa = {"join": "🟢 ورود", "leave": "🔴 خروج", "back": "🔁 برگشت", "support": "🎫 تیکت", "reply": "📨 پاسخ",
          "bc": "📣 همگانی", "error": "⚠️ خطا", "ban": "🚫 بن", "unban": "✅ آزاد", "coin": "💰 سکه",
          "ref": "🤝 رفرال", "clean": "🧹 پاک‌سازی"}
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
    rows = db.rows("SELECT * FROM tmsgs WHERE tid=? ORDER BY id LIMIT 300", (tid,))
    txt = f"رونوشت تیکت #{tid}\n" + "\n".join(f"[{fa_time(r['ts'])}] {'کاربر' if r['role'] == 'user' else 'پشتیبانی'}: {r['text']}" for r in rows)
    await update.effective_message.reply_document(InputFile(txt.encode(), filename=f"ticket_{tid}.txt"))

# ---------------- desk ----------------
async def desk_note(update, context, text=None):
    if not text:
        set_mode(context, "note"); await update.effective_message.reply_text("📝 متن یادداشت را بفرست:", reply_markup=back_kb()); return
    db.x("INSERT INTO notes(uid,text,ts) VALUES(?,?,?)", (update.effective_user.id, text[:2000], now_iso()))
    await update.effective_message.reply_text("📝 ذخیره شد.", reply_markup=back_kb())

async def desk_notes(update, context):
    rows = db.rows("SELECT * FROM notes WHERE uid=? ORDER BY id DESC LIMIT 15", (update.effective_user.id,))
    if not rows:
        await update.effective_message.reply_text("📝 یادداشتی نیست.", reply_markup=back_kb()); return
    await update.effective_message.reply_text("\n".join(f"#{r['id']} {r['text']}" for r in rows), reply_markup=kb([[("🗑 حذف آخرین", "p:delnote")], [("🔙", "m:desk")]]))

async def desk_todo(update, context, text=None):
    if not text:
        set_mode(context, "todo"); await update.effective_message.reply_text("✅ متن کار را بفرست:", reply_markup=back_kb()); return
    db.x("INSERT INTO todos(uid,text,ts) VALUES(?,?,?)", (update.effective_user.id, text[:500], now_iso()))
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
    db.x("INSERT INTO habits(uid,name) VALUES(?,?)", (update.effective_user.id, text[:100]))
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
        set_mode(context, "remind"); await update.effective_message.reply_text("⏰ مثال:\n10m متن\n14:30 متن\n1405-10-05 12:00 متن", reply_markup=back_kb()); return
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
        set_mode(context, "capsule"); await update.effective_message.reply_text("💌 نامه به آینده:\n1405-12-29 12:00 متن", reply_markup=back_kb()); return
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
    cost = {"title": 500, "boost": 300, "quota": 200, "badge": 1000}.get(item)
    if cost is None:
        return
    if r["coins"] < cost:
        await update.effective_message.reply_text("💰 کافی نیست!", reply_markup=back_kb()); return
    if item == "title":
        set_mode(context, "shop_title"); await update.effective_message.reply_text("🏷 لقبت را بفرست (۲۴ کاراکتر):", reply_markup=back_kb()); return
    db.x("UPDATE users SET coins=coins-? WHERE id=?", (cost, uid))
    if item == "boost":
        db.setpref(uid, "boost", time.time() + 86400)
    if item == "quota":
        db.setpref(uid, "extra_quota", int(db.pref(uid, "extra_quota", 0)) + 20)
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
        db.x("UPDATE users SET coins=coins-? WHERE id=?", (amt, me))
        db.x("UPDATE users SET coins=coins+? WHERE id=?", (amt, to))
        db.log(me, "coin", f"حواله {amt} به {to}")
        await update.effective_message.reply_text("✅ حواله شد.")
        await context.bot.send_message(to, f"💰 {amt} سکه هدیه گرفتی!")
    except Exception:
        await update.effective_message.reply_text("⚠️ /give شناسه مقدار (حداقل ۱۰)")

async def eco_top(update, context, kind="xp"):
    col = {"xp": "xp", "coins": "coins", "refs": "refs", "streak": "streak"}[kind]
    fa = {"xp": "🧠 XP", "coins": "💰 سکه", "refs": "🤝 رفرال", "streak": "🔥 استریک"}
    rows = db.rows(f"SELECT name,{col} v FROM users ORDER BY {col} DESC LIMIT 10")
    txt = f"🏆 برترین‌ها — {fa[kind]}\n" + "\n".join(f"{i + 1}. {r['name']} — {r['v']}" for i, r in enumerate(rows))
    await update.effective_message.reply_text(txt, reply_markup=kb([[("🧠", "top:xp"), ("💰", "top:coins"), ("🤝", "top:refs"), ("🔥", "top:streak")], [("🔙", "m:main")]]))

async def eco_ref(update, context):
    me = await context.bot.get_me()
    await update.effective_message.reply_text(f"🔗 لینک رفرال تو:\nhttps://t.me/{me.username}?start=ref_{update.effective_user.id}\nهر دعوت = 50💰+30XP", reply_markup=back_kb())

# ---------------- mode text dispatcher ----------------
async def handle_mode_text(update, context, mode, text):
    clear_mode(context)
    if mode == "calc": await tool_calc(update, context, text); return True
    if mode == "unit": await tool_unit(update, context, text); return True
    if mode == "date": await tool_date(update, context, text); return True
    if mode == "age": await tool_age(update, context, text); return True
    if mode == "n2f": await tool_num2fa(update, context, text); return True
    if mode == "count": await tool_count(update, context, text); return True
    if mode == "color": await tool_color(update, context, text); return True
    if mode == "weather": await tool_weather(update, context, text); return True
    if mode == "wiki": await tool_wiki(update, context, text); return True
    if mode == "search": await tool_search(update, context, text); return True
    if mode == "tr": await tool_tr(update, context, text); return True
    if mode == "dict": await tool_dict(update, context, text); return True
    if mode == "short": await tool_short(update, context, text); return True
    if mode == "qr": await tool_qr(update, context, text); return True
    if mode == "note": await desk_note(update, context, text); return True
    if mode == "todo": await desk_todo(update, context, text); return True
    if mode == "cost": await desk_cost(update, context, text); return True
    if mode == "habit": await desk_habit(update, context, text); return True
    if mode == "remind": await desk_remind(update, context, text); return True
    if mode == "capsule": await desk_capsule(update, context, text); return True
    if mode == "say": await speak_flow(update, context, text); return True
    if mode == "image": await image_flow(update, context, text); return True
    if mode == "gif": await gif_text_flow(update, context, text); return True
    if mode == "quad": await quad_flow(update, context, text); return True
    if mode == "sticker": await sticker_flow(update, context, prompt=text); return True
    if mode == "gifphoto":
        await update.effective_message.reply_text("🎞 یک عکس بفرست تا متحرک کنم.", reply_markup=back_kb()); return True
    if mode == "shop_title":
        uid = update.effective_user.id
        if len(text) > 24:
            await update.effective_message.reply_text("⚠️ حداکثر ۲۴ کاراکتر.", reply_markup=back_kb()); return True
        if db.get(uid)["coins"] < 500:
            await update.effective_message.reply_text("💰 برای لقب ۵۰۰ سکه لازم است.", reply_markup=back_kb()); return True
        db.x("UPDATE users SET coins=coins-500,title=? WHERE id=?", (text, uid))
        await update.effective_message.reply_text("🏷 لقب ثبت شد! -500💰", reply_markup=back_kb())
        return True
    if mode.startswith("enc:"):
        try:
            _, d, k = mode.split(":")
        except ValueError:
            return False
        v = enc_dec(text, k, d)
        await update.effective_message.reply_text(v or "⚠️ ناموفق.", reply_markup=back_kb()); return True
    if mode.startswith("ai:"):
        await ai_magic_flow(update, context, mode[3:], text); return True
    return False

# ---------------- checker loop ----------------
async def checker_loop(app):
    last_purge = 0.0
    while True:
        try:
            now = time.time()
            for r in db.rows("SELECT * FROM reminders WHERE due<=?", (now,)):
                try:
                    icon = "💌 کپسول زمان از گذشته!" if r["kind"] == "capsule" else "⏰ یادآور!"
                    await app.bot.send_message(r["uid"], f"{icon}\n{r['text']}")
                except Forbidden:
                    db.x("UPDATE users SET blocked=1 WHERE id=?", (r["uid"],))
                except Exception:
                    pass
                db.x("DELETE FROM reminders WHERE id=?", (r["id"],))
            n = datetime.now(TEHRAN); t = today()
            if n.hour == 8 and db.kv("last_daily") != t:
                db.setkv("last_daily", t)
                for r in db.rows("SELECT id FROM users WHERE blocked=0 AND banned=0"):
                    if db.pref(r["id"], "daily", 0):
                        try:
                            await app.bot.send_message(r["id"], f"🌅 بسته صبحگاهی\n🔮 {random.choice(HAFEZ)[0]}\n💡 {random.choice(FACTS)}")
                        except Forbidden:
                            db.x("UPDATE users SET blocked=1 WHERE id=?", (r["id"],))
                        except Exception:
                            pass
                    await asyncio.sleep(0.12)
            if now - last_purge > 600:
                last_purge = now
                cleanup_media_cache()
                freed = purge_storage()
                if freed:
                    logging.info("storage purge freed %sKB", freed // 1024)
        except Exception as e:
            logging.warning("checker: %s", e)
        await asyncio.sleep(30)

# ---------------- join / admin mode / broadcast ----------------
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
        db.setkv("limit", t); await m.reply_text("✅ سقف: " + t); return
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
    q = "SELECT id FROM users WHERE blocked=0 AND banned=0"
    if active:
        q += " AND last_seen LIKE ?"
        ids = [r["id"] for r in db.rows(q, (today() + "%",))]
    else:
        ids = [r["id"] for r in db.rows(q)]
    ok = fail = 0
    for uid in ids:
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
    context.user_data["uid"] = uid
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
        if time.time() - context.user_data.get("t", 0) < COOLDOWN_SECONDS:
            await m.reply_text("⏳ آروم‌تر 🙂")
            return
        context.user_data["t"] = time.time()
        limit = int(db.kv("limit", str(DAILY_LIMIT)))
        quota = limit + int(db.pref(uid, "extra_quota", 0))
        used = db.charge(uid)
        if used > quota:
            await escalate_to_support(update, context, "سهمیه روزانه")
            return
        async with user_lock(context, uid):
            w = await m.reply_text("🧠 ...")
            try:
                boost = (db.pref(uid, "boost", 0) or 0) > time.time()
                out = await ai_chat(uid, t)
                await safe_delete(w)
                await send_long(m, out)
                await award(context, uid, xp=4 if boost else 2)
                if db.pref(uid, "voice", 0):
                    await speak_flow(update, context, out[:800])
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
        try:
            data = await tg_bytes(await m.photo[-1].get_file())
        except Exception:
            await m.reply_text("⚠️ دانلود عکس ناموفق یا حجم زیاد.")
            return
        if mode == "gifphoto":
            clear_mode(context)
            await gif_photo_flow(update, context, data)
            return
        cache_media(context, "last_img", data, "jpg", uid=uid)
        context.user_data["last_prompt"] = m.caption or ""
        if AI_API_KEY:
            try:
                out = await ai_vision(uid, data, m.caption or "")
                await send_long(m, out)
                return
            except Exception:
                pass
        await m.reply_text("🖼 عکست را گرفتم؛ چه کار کنم؟", reply_markup=kb([
            [("🎞 GIF کن", "img:gif"), ("🎭 استیکر کن", "img:st")],
            [("👁 تحلیل", "img:vision")],
            [("🆘 پشتیبانی", "ask:sup")],
        ]))
        return
    if m.voice or m.audio:
        if AI_API_KEY:
            try:
                f = await (m.voice or m.audio).get_file()
                data = await tg_bytes(f)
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
                cache_media(context, "last_img", data, "jpg", uid=uid)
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

# ---------------- CALLBACK ROUTER ----------------
async def on_callback(update, context):
    q = update.callback_query
    await safe_callback_answer(q)
    d = q.data or ""
    uid = update.effective_user.id
    db.upsert(update.effective_user)
    context.user_data["uid"] = uid
    if d == "chk:join":
        context.user_data["fj"] = False
        if await force_join_ok(update, context):
            await safe_edit(q, "✅ عضویت تأیید شد!", main_kb(uid))
        else:
            await safe_callback_answer(q, "هنوز عضو نشدی", show_alert=True)
        return
    if d == "m:main":
        clear_mode(context); await safe_edit(q, "📋 منو:", main_kb(uid)); return
    if d == "m:chat":
        clear_mode(context); await safe_edit(q, "💬 بپرس؛ جواب می‌گیری.", back_kb()); return
    if d == "m:magic":
        await safe_edit(q, "🪄 جادوی AI:", magic_kb()); return
    if d == "m:image":
        await image_menu(update, context); return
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
        await q.message.reply_text(HELP_FULL); return
    if d == "m:admin":
        if db.is_admin(uid):
            await safe_edit(q, "🛠 پنل:", admin_kb())
        else:
            await safe_callback_answer(q, "⛔", show_alert=True)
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
    if d.startswith("ist:"): await image_pick(update, context, "style", d[4:]); return
    if d.startswith("irt:"): await image_pick(update, context, "ratio", d[4:]); return
    if d == "img:go": await image_go(update, context); return
    if d == "img:gif": await cb_img_gif(update, context); return
    if d == "img:st": await cb_img_st(update, context); return
    if d == "img:again": await cb_img_again(update, context); return
    if d == "img:quad": await cb_img_quad(update, context); return
    if d == "img:vision": await cb_img_vision(update, context); return
    if d == "gif:dl": await cb_gif_dl(update, context); return
    if d == "gif:webp": await cb_gif_webp(update, context); return
    if d == "gif:webm": await cb_gif_webm(update, context); return
    if d == "gb:again": await cb_game_again(update, context); return
    if d.startswith("a:") and db.is_admin(uid):
        k = d[2:]
        if k == "stats": await safe_edit(q, stats_text(), admin_kb())
        elif k == "users": await safe_edit(q, users_text(), admin_kb())
        elif k == "events": await safe_edit(q, events_text(), admin_kb())
        elif k == "tickets": await safe_edit(q, tickets_text(), admin_kb())
        elif k == "storage": await safe_edit(q, storage_text(), admin_kb())
        elif k == "purge":
            freed = purge_storage(force=True)
            await safe_edit(q, f"🧹 پاک‌سازی انجام شد؛ {freed // 1024}KB آزاد شد.\n" + storage_text(), admin_kb())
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
            hints = {"bc": "📣 متن همگانی:", "ban": "🚫 شناسه:", "unban": "✅ شناسه:", "whois": "🔎 شناسه:", "limit": "⚙️ عدد سقف:",
                     "gcoin": "💰 شناسه:", "gxp": "🧠 شناسه:", "welcome": "✏️ متن خوش‌آمد:", "rules": "📜 متن قوانین:", "channel": "📢 @کانال یا - :"}
            await safe_edit(q, hints[k], back_kb())
        return
    if d.startswith("bc:") and db.is_admin(uid):
        text = context.user_data.pop("bc", None)
        if d == "bc:no" or not text:
            await safe_edit(q, "❌ لغو.", admin_kb()); return
        if context.bot_data.get("bc_busy"):
            await safe_callback_answer(q, "⏳ مشغول", show_alert=True); return
        context.bot_data["bc_busy"] = True
        await safe_edit(q, "📣 شروع...")
        async def run():
            try:
                await do_broadcast(context, text, uid, d == "bc:active")
            finally:
                context.bot_data["bc_busy"] = False
        context.application.create_task(run())
        return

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
            await notify_admin(context, f"🔁 برگشت: 🆔{uid}")# ============================================================
# PART 5 — COMMANDS / ERROR / INIT / MAIN
# ============================================================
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
        await image_menu(update, context)  # استودیو استایل + نسبت

async def cmd_gif(update, context):
    a = _args(context)
    if a: await gif_text_flow(update, context, a)
    else: set_mode(context, "gif"); await update.effective_message.reply_text("🎞 توضیح GIF را بفرست:", reply_markup=back_kb())

async def cmd_sticker(update, context):
    a = _args(context)
    if a: await sticker_flow(update, context, prompt=a)
    else: set_mode(context, "sticker"); await update.effective_message.reply_text("🎭 توضیح استیکر را بفرست:", reply_markup=back_kb())

async def cmd_quad(update, context):
    a = _args(context)
    if a: await quad_flow(update, context, a)
    else: set_mode(context, "quad"); await update.effective_message.reply_text("🧩 توضیح را بفرست:", reply_markup=back_kb())

async def cmd_say(update, context):
    a = _args(context)
    if a: await speak_flow(update, context, a)
    else: set_mode(context, "say"); await update.effective_message.reply_text("🔊 متن را بفرست:", reply_markup=back_kb())

async def cmd_game(update, context):
    """بازی‌ساز حرفه‌ای: بازی کامل HTML5 تک‌فایلی تحویل می‌دهد."""
    a = _args(context)
    if a:
        await game_builder_flow(update, context, a)
    else:
        set_mode(context, "ai:game")
        await update.effective_message.reply_text("🎮 چه بازی‌ای بسازم؟ کامل توضیح بده (مثلاً: بازی مار با کنترل لمسی و امتیاز):", reply_markup=back_kb())

async def cmd_beast(update, context):
    uid = update.effective_user.id
    cur = db.pref(uid, "beast", 0)
    db.setpref(uid, "beast", 0 if cur else 1)
    await update.effective_message.reply_text("🦁 BEAST: " + ("روشن (کیفیت و فریم بالاتر)" if not cur else "خاموش"), reply_markup=back_kb())

async def cmd_ping(update, context):
    t0 = time.time()
    await update.effective_message.reply_text(f"🏓 پونگ! {int((time.time() - t0) * 1000)}ms")

async def cmd_uptime(update, context): await update.effective_message.reply_text("⏱ آپ‌تایم: " + uptime_text())

def _admin(f):
    async def w(update, context):
        if not db.is_admin(update.effective_user.id):
            await update.effective_message.reply_text("⛔ فقط مدیر.")
            return
        await f(update, context)
    return w

@_admin
async def cmd_admin(update, context): await update.effective_message.reply_text("🛠 پنل:", reply_markup=admin_kb())

@_admin
async def cmd_storage(update, context):
    await update.effective_message.reply_text(storage_text(), reply_markup=kb([[("🧹 پاک‌سازی فوری", "a:purge")], [("🔙 منو", "m:main")]]))

@_admin
async def cmd_status(update, context):
    a = context.args
    if not a or a[0] not in ("online", "offline"):
        await update.effective_message.reply_text("/status online|offline [یادداشت]"); return
    db.setkv("sup", a[0]); db.setkv("sup_note", " ".join(a[1:]))
    await update.effective_message.reply_text("✅ " + a[0])

@_admin
async def cmd_to(update, context):
    if len(context.args) < 2: await update.effective_message.reply_text("/to id متن"); return
    try:
        await context.bot.send_message(int(context.args[0]), "📨 پیام پشتیبانی:\n" + " ".join(context.args[1:]))
        await update.effective_message.reply_text("✅")
    except Exception as e:
        await update.effective_message.reply_text(str(e)[:120])

@_admin
async def cmd_close(update, context):
    if not context.args: await update.effective_message.reply_text("/close id"); return
    await support_close(update, context, int(norm(context.args[0])))
    await update.effective_message.reply_text("✅ بسته شد.")

@_admin
async def cmd_ban(update, context):
    if not context.args: await update.effective_message.reply_text("/ban id"); return
    uid = int(norm(context.args[0]))
    if uid != ADMIN_ID:
        db.x("UPDATE users SET banned=1 WHERE id=?", (uid,)); db.log(uid, "ban", "")
    await update.effective_message.reply_text("🚫")

@_admin
async def cmd_unban(update, context):
    if not context.args: await update.effective_message.reply_text("/unban id"); return
    db.x("UPDATE users SET banned=0 WHERE id=?", (int(norm(context.args[0])),))
    await update.effective_message.reply_text("✅")

@_admin
async def cmd_whois(update, context):
    if not context.args: await update.effective_message.reply_text("/whois id"); return
    r = db.get(int(norm(context.args[0])))
    await update.effective_message.reply_text(profile_text(r) if r else "نیست.")

@_admin
async def cmd_stats(update, context): await update.effective_message.reply_text(stats_text())

@_admin
async def cmd_grant(update, context):
    if len(context.args) < 3: await update.effective_message.reply_text("/grant coin|xp id مقدار"); return
    uid, amt = int(norm(context.args[1])), int(norm(context.args[2]))
    col = "coins" if context.args[0] == "coin" else "xp"
    db.x(f"UPDATE users SET {col}={col}+? WHERE id=?", (amt, uid))
    await update.effective_message.reply_text("✅")

@_admin
async def cmd_canned(update, context):
    if not context.args: await update.effective_message.reply_text("/canned add متن | /canned list"); return
    if context.args[0] == "add":
        db.x("INSERT INTO canned(text) VALUES(?)", (" ".join(context.args[1:]),))
        await update.effective_message.reply_text("✅")
    else:
        rows = db.rows("SELECT * FROM canned LIMIT 20")
        await update.effective_message.reply_text("\n".join(f"#{r['id']} {r['text']}" for r in rows) or "خالی")

@_admin
async def cmd_quick(update, context):
    if len(context.args) < 2: await update.effective_message.reply_text("/quick uid canned_id"); return
    txt = db.one("SELECT text FROM canned WHERE id=?", (int(norm(context.args[1])),))
    if txt:
        await context.bot.send_message(int(norm(context.args[0])), "📨 پشتیبانی:\n" + txt)
        await update.effective_message.reply_text("✅")

@_admin
async def cmd_transcript(update, context):
    if not context.args: await update.effective_message.reply_text("/transcript id"); return
    await support_transcript(update, context, int(norm(context.args[0])))

async def cmd_unknown(update, context): await update.effective_message.reply_text("🤔 /help", reply_markup=back_kb())

# ---------------- ERROR / INIT / MAIN ----------------
async def on_error(update, context):
    logging.exception("ERR", exc_info=context.error)
    db.log(update.effective_user.id if update and update.effective_user else 0, "error", str(context.error)[:200])
    if update and update.effective_message:
        try:
            await update.effective_message.reply_text("⚠️ خطای داخلی ثبت شد؛ ادامه بده.")
        except Exception:
            pass

async def notify_admin_simple(app, text):
    try:
        await app.bot.send_message(ADMIN_ID, text)
    except Exception:
        pass

async def post_init(app):
    global HTTP, BOT_USERNAME_CACHE
    # اتصال‌های محدود برای پلن ۱۲۸MB
    HTTP = httpx.AsyncClient(timeout=120, limits=httpx.Limits(max_connections=8, max_keepalive_connections=4))
    me = await app.bot.get_me()
    BOT_USERNAME_CACHE = me.username or ""
    cleanup_media_cache()
    purge_storage()
    await app.bot.set_my_commands([
        BotCommand("start", "منو"), BotCommand("support", "پشتیبانی"), BotCommand("imagine", "استودیو عکس"),
        BotCommand("gif", "ساخت GIF"), BotCommand("game", "بازی‌ساز HTML"), BotCommand("games", "بازی‌ها"),
        BotCommand("tools", "ابزارها"), BotCommand("profile", "پروفایل"), BotCommand("daily", "جایزه"),
        BotCommand("help", "راهنما"), BotCommand("clear", "پاک‌کردن حافظه"), BotCommand("id", "شناسه"),
        BotCommand("admin", "مدیریت"),
    ])
    port = int(os.getenv("PORT", "0"))
    if port:
        async def health(rdr, w):
            await rdr.read(1024)
            w.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK")
            await w.drain()
            w.close()
        app.bot_data["health"] = await asyncio.start_server(health, "0.0.0.0", port)
    app.bot_data["checker"] = app.create_task(checker_loop(app))
    await notify_admin_simple(app, f"🤖 {BOT_NAME} {BOT_VERSION} روشن شد | AI: {'✅کلید' if AI_API_KEY else '🆓رایگان'} | {now_fa()}")

async def post_shutdown(app):
    t = app.bot_data.get("checker")
    if t:
        t.cancel()
    srv = app.bot_data.get("health")
    if srv:
        srv.close()
        await srv.wait_closed()
    if HTTP:
        await HTTP.aclose()
    db.close()

def main():
    if not TOKEN:
        raise SystemExit("⚠️ توکن تنظیم نشده است.")
    app = (Application.builder().token(TOKEN)
           .concurrent_updates(8)          # سبک برای سرور رایگان
           .connection_pool_size(8)
           .post_init(post_init).post_shutdown(post_shutdown).build())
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
        "sticker": cmd_sticker, "quad": cmd_quad, "say": cmd_say, "game": cmd_game, "beast": cmd_beast,
        "ping": cmd_ping, "uptime": cmd_uptime, "admin": cmd_admin, "storage": cmd_storage, "status": cmd_status,
        "to": cmd_to, "close": cmd_close, "ban": cmd_ban, "unban": cmd_unban, "whois": cmd_whois,
        "stats": cmd_stats, "grant": cmd_grant, "canned": cmd_canned, "quick": cmd_quick, "transcript": cmd_transcript,
    }
    for k, f in CMDS.items():
        app.add_handler(CommandHandler(k, f))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(ChatMemberHandler(on_member, ChatMemberHandler.MY_CHAT_MEMBER))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND & ~filters.StatusUpdate.ALL, on_message))
    app.add_handler(MessageHandler(filters.COMMAND, cmd_unknown))
    app.add_error_handler(on_error)
    logging.info("🚀 %s %s starting", BOT_NAME, BOT_VERSION)
    app.run_polling(allowed_updates=[Update.MESSAGE, Update.CALLBACK_QUERY, Update.MY_CHAT_MEMBER], drop_pending_updates=True)

if __name__ == "__main__":
    main()
