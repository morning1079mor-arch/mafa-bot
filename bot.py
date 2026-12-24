# -*- coding: utf-8 -*-
"""
MAFA BOT — ULTRA SINGLE FILE
قسمت ۱: هسته / تنظیمات / دیتابیس / ابزار پایه / رابط پایه
این فایل چندقسمتی است. قسمت‌ها را به ترتیب پایین همین فایل پیست کن.
تا قسمت آخر اجرا نکن.
"""

import os
import re
import io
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

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import httpx
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    BotCommand,
    InputFile,
    InputMediaPhoto,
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
BOT_VERSION = "ULTRA-6"
BOT_USERNAME_CACHE = ""

# Secrets are read only from environment variables. Never commit real tokens.
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9148164338:AAEBZS7ysGiMnl5v6LtXgeeU5TnQ4Nf7SDs").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or "0")
# آیدی/یوزرنیم ادمین به کاربر عادی نمایش داده نمی‌شود.
ADMIN_PUBLIC = ""

DB_PATH = os.getenv("DB_PATH", "mafa_ultra.db")

AI_API_KEY = os.getenv("AI_API_KEY", "").strip()
AI_BASE_URL = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
AI_MODEL = os.getenv("CHAT_MODEL", "gpt-4o-mini")

# Current Pollinations API uses a server-side secret key (sk_...).
POLLINATIONS_API_KEY = os.getenv("POLLINATIONS_API_KEY", "").strip()
POLLINATIONS_BASE_URL = os.getenv("POLLINATIONS_BASE_URL", "https://gen.pollinations.ai").rstrip("/")
POLLINATIONS_CHAT_MODEL = os.getenv("POLLINATIONS_CHAT_MODEL", "openai/gpt-5.4-mini")
POLLINATIONS_VISION_MODEL = os.getenv("POLLINATIONS_VISION_MODEL", "google/gemini-3.7-flash")
POLLINATIONS_IMAGE_MODEL = os.getenv("POLLINATIONS_IMAGE_MODEL", "black-forest-labs/flux.2-pro")

VISION_MODEL = os.getenv("VISION_MODEL", "")
CHAT_MAX_TOKENS = max(800, min(6000, int(os.getenv("CHAT_MAX_TOKENS", "3000"))))

# auto: Pollinations when its key exists; otherwise OpenAI-compatible provider.
IMAGE_PROVIDER = os.getenv("IMAGE_PROVIDER", "auto").lower()
IMAGE_MODEL = os.getenv("IMAGE_MODEL", POLLINATIONS_IMAGE_MODEL)
OPENAI_IMAGE_MODEL = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-2.6-flare")

TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")
REPLICATE_API_TOKEN = os.getenv("REPLICATE_API_TOKEN", "")
REPLICATE_VIDEO_VERSION = os.getenv("REPLICATE_VIDEO_VERSION", "")


DAILY_LIMIT = int(os.getenv("DAILY_LIMIT", "120"))
COOLDOWN_SECONDS = float(os.getenv("COOLDOWN_SECONDS", "0.8"))
MAX_CONCURRENCY = int(os.getenv("MAX_CONCURRENCY", "8"))
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "25"))
HISTORY_LIMIT = max(8, min(40, int(os.getenv("HISTORY_LIMIT", "24"))))

TEHRAN = timezone(timedelta(hours=3, minutes=30))
START_TS = time.time()
SEM = asyncio.Semaphore(MAX_CONCURRENCY)
HTTP: httpx.AsyncClient | None = None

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
                ts TEXT,
                uid INTEGER,
                kind TEXT,
                info TEXT
            );

            CREATE TABLE IF NOT EXISTS kv(
                key TEXT PRIMARY KEY,
                value TEXT
            );

            CREATE TABLE IF NOT EXISTS msgs(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid INTEGER,
                role TEXT,
                content TEXT,
                ts TEXT
            );
            CREATE INDEX IF NOT EXISTS ix_msgs ON msgs(uid, id);

            CREATE TABLE IF NOT EXISTS tickets(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid INTEGER,
                opened TEXT,
                last TEXT,
                status TEXT DEFAULT 'open',
                cat TEXT DEFAULT 'عمومی',
                rating INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS rmap(
                mid INTEGER PRIMARY KEY,
                uid INTEGER,
                tid INTEGER
            );

            CREATE TABLE IF NOT EXISTS tmsgs(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tid INTEGER,
                uid INTEGER,
                role TEXT,
                text TEXT,
                ts TEXT
            );

            CREATE TABLE IF NOT EXISTS notes(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid INTEGER,
                text TEXT,
                ts TEXT
            );

            CREATE TABLE IF NOT EXISTS todos(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid INTEGER,
                text TEXT,
                done INTEGER DEFAULT 0,
                ts TEXT
            );

            CREATE TABLE IF NOT EXISTS costs(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid INTEGER,
                amount REAL,
                cat TEXT,
                ts TEXT
            );

            CREATE TABLE IF NOT EXISTS habits(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid INTEGER,
                name TEXT,
                streak INTEGER DEFAULT 0,
                last TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS reminders(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid INTEGER,
                due REAL,
                text TEXT,
                kind TEXT DEFAULT 'remind'
            );

            CREATE TABLE IF NOT EXISTS games(
                uid INTEGER,
                type TEXT,
                data TEXT,
                ts TEXT,
                PRIMARY KEY(uid, type)
            );

            CREATE TABLE IF NOT EXISTS canned(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT
            );

            CREATE TABLE IF NOT EXISTS media_cache(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid INTEGER,
                kind TEXT,
                prompt TEXT,
                ts TEXT
            );
            """
        )
        self.c.execute("PRAGMA journal_mode=WAL")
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
        self.x(
            "INSERT INTO msgs(uid,role,content,ts) VALUES(?,?,?,?)",
            (uid, role, content[:6000], now_iso()),
        )
        self.x(
            "DELETE FROM msgs WHERE uid=? AND id NOT IN "
            "(SELECT id FROM msgs WHERE uid=? ORDER BY id DESC LIMIT 40)",
            (uid, uid),
        )

    def history(self, uid, n=14):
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
            await message.reply_text(
                p,
                parse_mode="Markdown",
                reply_markup=mk,
                disable_web_page_preview=True,
            )
        except BadRequest:
            await message.reply_text(p, reply_markup=mk, disable_web_page_preview=True)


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
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", src] + args + [dst]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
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
    if file.file_size and file.file_size > max_mb * 1024 * 1024:
        raise RuntimeError(f"فایل بزرگ‌تر از {max_mb}MB است")
    return bytes(await file.download_as_bytearray())


WELCOME_DEFAULT = (
    f"🤖 به {BOT_NAME} خوش آمدی!\n\n"
    "من فقط یک چت‌بات ساده نیستم:\n"
    "💬 جواب هوشمند\n"
    "🎨 ساخت و ویرایش عکس با AI\n"
    "🎞 ساخت GIF واقعی\n"
    "🎭 استیکر\n"
    "🎮 بازی و اقتصاد\n"
    "🧰 ابزارهای کاربردی\n"
    "🆘 پشتیبانی مستقیم\n\n"
    "هر چی می‌خواهی بگو یا از منو انتخاب کن 👇"
)

HELP_SHORT = (
    "📖 راهنما:\n"
    "/start منو\n"
    "/support پشتیبانی\n"
    "/clear پاک‌کردن حافظه\n"
    "/profile پروفایل\n"
    "/daily جایزه روزانه\n"
    "/imagine توضیح — ساخت و ویرایش تصویر\n"
    "/gif توضیح — ساخت GIF\n"
    "/imagine توضیح — استودیو ساخت تصویر (سبک و نسبت قابل انتخاب)\n"
    "/tools ابزارها\n"
    "/games بازی‌ها\n"
    "/id شناسه تو\n\n"
    "نکته: لازم نیست دستور بلد باشی؛ فقط حرف بزن."
)# ============================================================
# PART 2 — AI / IMAGE / GIF / STICKER / VOICE ENGINE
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


# ---------------- AI TEXT ----------------

async def ai_raw(msgs, max_tokens=3000, model=None, temperature=0.7):
    """OpenAI-compatible AI engine with modern Pollinations fallback and clear errors."""
    h = _http()
    errors = []
    providers = []

    if AI_API_KEY:
        providers.append((AI_BASE_URL, AI_API_KEY, model or AI_MODEL, "AI provider"))
    if POLLINATIONS_API_KEY:
        poll_model = model or (POLLINATIONS_VISION_MODEL if any(
            isinstance(m.get("content"), list) for m in msgs if isinstance(m, dict)
        ) else POLLINATIONS_CHAT_MODEL)
        providers.append((POLLINATIONS_BASE_URL + "/v1", POLLINATIONS_API_KEY, poll_model, "Pollinations"))

    if not providers:
        raise RuntimeError(
            "کلید هوش مصنوعی تنظیم نشده است. یکی از AI_API_KEY یا POLLINATIONS_API_KEY را در متغیرهای محیطی قرار بده."
        )

    async with SEM:
        for base_url, api_key, model_name, label in providers:
            last_response_error = None
            for token_field in ("max_completion_tokens", "max_tokens"):
                payload = {
                    "model": model_name,
                    "messages": msgs,
                    token_field: max_tokens,
                    "temperature": temperature,
                }
                try:
                    r = await h.post(
                        base_url + "/chat/completions",
                        headers={"Authorization": "Bearer " + api_key},
                        json=payload,
                        timeout=120,
                    )
                    if r.status_code == 400 and token_field == "max_completion_tokens" and (
                        "max_completion_tokens" in r.text or "unsupported" in r.text.lower()
                    ):
                        last_response_error = r
                        continue
                    if r.status_code >= 400:
                        body = r.text[:500].replace(api_key, "[hidden]")
                        raise RuntimeError(f"{label} HTTP {r.status_code}: {body}")
                    data = r.json()
                    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                    if isinstance(content, list):
                        content = "\n".join(
                            str(part.get("text", "")) for part in content if isinstance(part, dict)
                        )
                    content = str(content or "").strip()
                    if not content:
                        raise RuntimeError(f"{label}: پاسخ خالی دریافت شد")
                    db.bump("ai_calls")
                    return content
                except Exception as e:
                    errors.append(f"{label}: {str(e)[:350]}")
                    # Do not retry the same provider for auth, quota, or other non-token errors.
                    if isinstance(e, RuntimeError) and "HTTP 400" not in str(e):
                        break
                    if token_field == "max_tokens":
                        break
            if last_response_error is not None and not errors:
                errors.append(f"{label}: {last_response_error.text[:300]}")

    raise RuntimeError(" | ".join(errors[-3:]) or "موتور هوش مصنوعی پاسخ نداد")


async def ai_chat(uid, text, persona=None):
    persona = persona or db.pref(uid, "persona", "default")
    detail = db.pref(uid, "detail", "detailed")
    style = PERSONAS.get(persona, PERSONAS["default"])[1]
    if detail == "detailed":
        depth = (
            "برای پرسش‌های واقعی، پاسخ کامل و مفصل بده: ابتدا جواب مستقیم، سپس توضیح مرحله‌ای، "
            "مثال کاربردی و نکته‌های مهم. از پاسخ یک‌خطی و کلیشه‌ای دوری کن؛ اما برای سلام، تشکر، "
            "سؤال ساده یا درخواست کوتاه، طبیعی و کوتاه جواب بده."
        )
    else:
        depth = "پاسخ را روشن و جمع‌وجور بده و فقط نکته‌های ضروری را نگه دار."
    sys = (
        f"تو {BOT_NAME} هستی؛ یک دستیار هوشمند، دقیق، خوش‌صحبت و فارسی‌فهم. "
        + style + " " + depth + " "
        + "به زبان و لحن کاربر پاسخ بده و گفت‌وگو را طبیعی ادامه بده. "
        + "از پیام‌های قبلی همین کاربر برای حفظ پیوستگی استفاده کن و سؤال‌هایی را که قبلاً پاسخ داده، دوباره نپرس. "
        + "وقتی چند بخش دارد، با تیتر و فهرست مرتب کن. برای کد، نسخه کامل و قابل اجرا با توضیح محل تنظیمات بده؛ "
        + "برای عیب‌یابی علت، راه‌حل و کد اصلاح‌شده را جدا کن. "
        + "اطلاعات، لینک، قیمت، نسخه نرم‌افزار یا واقعیت روز را جعل نکن؛ اگر مطمئن نیستی صریح بگو. "
        + "ادعا نکن چیزی را اجرا، آزمایش، جست‌وجو یا ذخیره کرده‌ای مگر واقعاً انجام شده باشد. "
        + "کد را در بلوک Markdown بگذار و از تکرار بی‌دلیل حرف کاربر پرهیز کن."
    )
    hist = db.history(uid, HISTORY_LIMIT)
    msgs = [{"role": "system", "content": sys}] + hist + [{"role": "user", "content": text}]
    out = await ai_raw(msgs, CHAT_MAX_TOKENS, temperature=0.75)
    db.add_msg(uid, "user", text)
    db.add_msg(uid, "assistant", out)
    return out


def ai_user_error(error):
    """Convert API failures to helpful, non-secret user-facing messages."""
    raw = str(error or "").lower()
    if "pollinations_api_key" in raw or "ai_api_key" in raw or "کلید هوش مصنوعی" in raw:
        return "🔑 موتور هوش فعال نیست. کلید API را در تنظیمات سرور وارد کن و ربات را دوباره راه‌اندازی کن."
    if "http 401" in raw or "unauthorized" in raw or "invalid api key" in raw:
        return "🔐 کلید سرویس نامعتبر یا منقضی شده است. کلید را در متغیر محیطی سرور بررسی کن."
    if "http 402" in raw or "insufficient" in raw or "budget" in raw or "balance" in raw:
        return "💳 اعتبار یا بودجهٔ این سرویس کافی نیست؛ وضعیت حساب و محدودیت کلید را بررسی کن."
    if "http 429" in raw or "rate limit" in raw:
        return "⏳ درخواست‌ها زیاد شده‌اند. کمی بعد دوباره امتحان کن."
    if "timeout" in raw or "timed out" in raw or "connecterror" in raw:
        return "🌐 ارتباط با سرویس هوش قطع یا کند شده است. اتصال سرور را بررسی و دوباره تلاش کن."
    return "⚠️ سرویس هوش موقتاً پاسخ نداد. چند لحظه بعد دوباره تلاش کن؛ جزئیات فنی در گزارش سرور ثبت شده است."

async def ai_vision(uid, data, caption=""):
    mime = "image/jpeg"
    if HAS_PIL:
        try:
            with Image.open(io.BytesIO(data)) as im:
                fmt = (im.format or "JPEG").upper()
            mime = {"PNG": "image/png", "WEBP": "image/webp", "GIF": "image/gif"}.get(fmt, "image/jpeg")
        except Exception:
            pass
    b64 = base64.b64encode(data).decode()
    msgs = [{
        "role": "user",
        "content": [
            {"type": "text", "text": caption or "این تصویر را با جزئیات مهم، اشیای قابل مشاهده و متن‌های خوانا تحلیل کن. پاسخ را فارسی و بدون حدس درباره چیزهای نامشخص بنویس."},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
        ],
    }]
    return await ai_raw(msgs, 1800, model=VISION_MODEL or None)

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


async def tts(text):
    text = (text or "").strip()[:1800]
    if not text:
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
    except Exception as e:
        logging.warning("Edge TTS unavailable: %s", str(e)[:180])

    if AI_API_KEY:
        try:
            h = _http()
            r = await h.post(
                AI_BASE_URL + "/audio/speech",
                headers={"Authorization": "Bearer " + AI_API_KEY},
                json={"model": os.getenv("TTS_MODEL", "tts-1"), "voice": os.getenv("TTS_VOICE", "alloy"),
                      "input": text, "response_format": "mp3"},
                timeout=120,
            )
            r.raise_for_status()
            if r.content:
                db.bump("tts_calls")
                return r.content, "mp3"
        except Exception as e:
            logging.warning("API TTS unavailable: %s", str(e)[:180])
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
    """Turn a casual Persian description into a production-ready visual prompt."""
    prompt = (prompt or "").strip()
    if not prompt:
        raise ValueError("توضیح تصویر خالی است")
    if not (AI_API_KEY or POLLINATIONS_API_KEY):
        return prompt
    guide = (
        "You are a senior visual art director and image-prompt engineer. Rewrite the user's description "
        "as one detailed, coherent English image-generation prompt. Preserve the subject, identity, requested "
        "objects, mood and intent. Add composition, camera framing, lighting, materials, color palette, "
        "depth, environment and visual quality only when they help. Avoid contradictory instructions, "
        "unrequested text, logos, extra limbs, duplicate subjects and clutter. Do not change the main idea. "
        "Return ONLY the final prompt, with no preface or quotation marks."
    )
    try:
        return await ai_raw([
            {"role": "system", "content": guide},
            {"role": "user", "content": prompt},
        ], 650, temperature=0.35)
    except Exception as e:
        logging.warning("Prompt enhancement fallback: %s", str(e)[:180])
        return prompt


def _image_backend():
    selected = IMAGE_PROVIDER
    if selected == "auto":
        selected = "pollinations" if POLLINATIONS_API_KEY else "openai"
    if selected == "pollinations":
        if not POLLINATIONS_API_KEY:
            raise RuntimeError("POLLINATIONS_API_KEY تنظیم نشده است")
        return "pollinations", POLLINATIONS_BASE_URL, POLLINATIONS_API_KEY
    if selected == "openai":
        if not AI_API_KEY:
            raise RuntimeError("AI_API_KEY برای موتور تصویر تنظیم نشده است")
        return "openai", AI_BASE_URL, AI_API_KEY
    raise RuntimeError("IMAGE_PROVIDER باید auto، pollinations یا openai باشد")


def _openai_size(w, h):
    # GPT Image 2.5/2.6 Flare and Sunburst support custom dimensions in 16px steps.
    if "gpt-image-2.6" in OPENAI_IMAGE_MODEL or "gpt-image-2.5" in OPENAI_IMAGE_MODEL:
        return f"{int(w)}x{int(h)}"
    if w > h:
        return "1536x1024"
    if h > w:
        return "1024x1536"
    return "1024x1024"


def _api_error(r, provider):
    try:
        body = r.json()
        detail = body.get("error", body)
        if isinstance(detail, dict):
            detail = detail.get("message") or detail.get("detail") or str(detail)
    except Exception:
        detail = r.text
    detail = str(detail or "درخواست ناموفق")[:420]
    for secret in (AI_API_KEY, POLLINATIONS_API_KEY, TOKEN):
        if secret:
            detail = detail.replace(secret, "[hidden]")
    return RuntimeError(f"{provider} HTTP {r.status_code}: {detail}")


async def gen_image(prompt, w=1024, h=1024, seed=None, model=None):
    """Generate an image through the current Pollinations or OpenAI Images API."""
    hclient = _http()
    provider, base, key = _image_backend()
    seed = int(seed if seed is not None else random.randint(1, 999999))
    async with SEM:
        if provider == "openai":
            payload = {
                "model": OPENAI_IMAGE_MODEL,
                "prompt": prompt[:5000],
                "size": _openai_size(w, h),
                "n": 1,
                "quality": os.getenv("OPENAI_IMAGE_QUALITY", "high"),
            }
            r = await hclient.post(
                base + "/images/generations",
                headers={"Authorization": "Bearer " + key},
                json=payload,
                timeout=240,
            )
            if r.status_code >= 400:
                raise _api_error(r, "OpenAI Images")
            items = r.json().get("data") or []
            if not items:
                raise RuntimeError("مدل تصویر هیچ خروجی‌ای برنگرداند")
            item = items[0]
            if item.get("b64_json"):
                data = base64.b64decode(item["b64_json"])
            elif item.get("url"):
                image_response = await hclient.get(item["url"], timeout=120, follow_redirects=True)
                image_response.raise_for_status()
                data = image_response.content
            else:
                raise RuntimeError("پاسخ مدل تصویر فاقد فایل خروجی است")
        else:
            params = {
                "model": model or IMAGE_MODEL or POLLINATIONS_IMAGE_MODEL,
                "width": int(w),
                "height": int(h),
                "seed": seed,
            }
            r = await hclient.get(
                base + "/image/" + up.quote(prompt[:4000], safe=""),
                params=params,
                headers={"Authorization": "Bearer " + key},
                timeout=240,
                follow_redirects=True,
            )
            if r.status_code >= 400:
                raise _api_error(r, "Pollinations Image")
            data = r.content
    if not data or len(data) < 1000:
        raise RuntimeError("فایل تصویر خالی یا ناقص برگشت")
    db.bump("img_calls")
    return data


async def edit_image(img_bytes, prompt, w=1024, h=1024):
    """Edit an uploaded/generated image while preserving its subject where possible."""
    hclient = _http()
    provider, base, key = _image_backend()
    mime = "image/png"
    filename = "reference.png"
    try:
        if HAS_PIL:
            with Image.open(io.BytesIO(img_bytes)) as im:
                fmt = (im.format or "PNG").upper()
            mime, filename = {
                "JPEG": ("image/jpeg", "reference.jpg"),
                "WEBP": ("image/webp", "reference.webp"),
                "PNG": ("image/png", "reference.png"),
            }.get(fmt, ("image/png", "reference.png"))
    except Exception:
        pass
    if provider == "openai":
        data_fields = {
            "model": OPENAI_IMAGE_MODEL,
            "prompt": prompt[:5000],
            "size": _openai_size(w, h),
            "n": "1",
            "quality": os.getenv("OPENAI_IMAGE_QUALITY", "high"),
        }
        endpoint = base + "/images/edits"
    else:
        data_fields = {
            "model": IMAGE_MODEL or POLLINATIONS_IMAGE_MODEL,
            "prompt": prompt[:5000],
            "response_format": "b64_json",
        }
        endpoint = base + "/v1/images/edits"
    async with SEM:
        r = await hclient.post(
            endpoint,
            headers={"Authorization": "Bearer " + key},
            data=data_fields,
            files={"image": (filename, img_bytes, mime)},
            timeout=240,
        )
    if r.status_code >= 400:
        raise _api_error(r, provider + " Image Edit")
    try:
        items = r.json().get("data") or []
        item = items[0]
        if item.get("b64_json"):
            data = base64.b64decode(item["b64_json"])
        elif item.get("url"):
            rr = await hclient.get(item["url"], timeout=120, follow_redirects=True)
            rr.raise_for_status()
            data = rr.content
        else:
            raise RuntimeError("مدل ویرایش تصویر خروجی نداد")
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise RuntimeError("پاسخ نامعتبر از سرویس ویرایش تصویر") from e
    if not data:
        raise RuntimeError("فایل ویرایش‌شده خالی است")
    db.bump("img_edit_calls")
    return data

def media_params(uid):
    beast = int(db.pref(uid, "beast", 0))
    ratio = db.pref(uid, "image_ratio", "1:1")
    base = 1280 if beast else 1024
    long_side = int(round(base * 16 / 9))
    dimensions = {
        "1:1": (base, base),
        "4:5": (base, int(round(base * 5 / 4))),
        "9:16": (base, long_side),
        "16:9": (long_side, base),
    }
    w, h = dimensions.get(ratio, dimensions["1:1"])
    target_ratio = w / h
    if w * h > 2_000_000:
        scale = (2_000_000 / (w * h)) ** 0.5
        w, h = int(w * scale), int(h * scale)
    w = max(768, int(round(w / 16)) * 16)
    h = max(768, int(round(h / 16)) * 16)
    while w * h > 2_000_000:
        candidates = []
        if w - 16 >= 768:
            candidates.append((w - 16, h))
        if h - 16 >= 768:
            candidates.append((w, h - 16))
        if not candidates:
            break
        w, h = min(candidates, key=lambda pair: abs(math.log((pair[0] / pair[1]) / target_ratio)))
    return {
        "img": base,
        "img_w": w,
        "img_h": h,
        "gif": 640 if beast else 512,
        "frames": 8 if beast else 5,
        "gframes": 14 if beast else 10,
        "speed": int(db.pref(uid, "gspeed", 120)),
        "effect": db.pref(uid, "geffect", "zoom"),
        "ratio": ratio,
    }


def image_menu_kb(uid):
    style_key = db.pref(uid, "image_style", "real")
    style_name = IMG_STYLES.get(style_key, IMG_STYLES["real"])[0]
    ratio = db.pref(uid, "image_ratio", "1:1")
    enhance = bool(db.pref(uid, "image_enhance", 1))
    return kb([
        [("🎨 سبک: " + style_name, "img:styles"), ("📐 نسبت: " + ratio, "img:ratio")],
        [("✨ ارتقای هوشمند پرامپت: " + ("روشن" if enhance else "خاموش"), "img:enhance")],
        [("✏️ ویرایش عکس ارسال‌شده", "img:edit")],
        [("🔙 منو", "m:main")],
    ])


def image_styles_kb():
    keys = list(IMG_STYLES)
    rows = [[(IMG_STYLES[k][0], "imgstyle:" + k) for k in keys[i:i + 2]] for i in range(0, len(keys), 2)]
    rows.append([("↩️ برگشت", "img:menu")])
    return kb(rows)




def square_crop(im, side):
    w, h = im.size
    s = min(w, h)
    x, y = (w - s) // 2, (h - s) // 2
    return im.crop((x, y, x + s, y + s)).resize((side, side), Image.LANCZOS)


def make_gif_from_frames(frames_bytes, speed=120, size=512, zoom=True):
    if not HAS_PIL:
        raise RuntimeError("Pillow نصب نیست")
    ims = [Image.open(io.BytesIO(b)).convert("RGB") for b in frames_bytes]
    out = []
    n = len(ims)
    for i, im in enumerate(ims):
        im = square_crop(im, int(size * 1.25))
        if zoom and n > 1:
            f = 1.0 + 0.14 * (i / (n - 1))
            w = int(size * f)
            W = im.width
            c = (W - w) // 2
            im = im.crop((c, c, c + w, c + w))
        out.append(im.resize((size, size), Image.LANCZOS))
    buf = io.BytesIO()
    out[0].save(buf, "GIF", save_all=True, append_images=out[1:], duration=speed, loop=0, optimize=True)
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
    buf = io.BytesIO()
    out[0].save(buf, "GIF", save_all=True, append_images=out[1:], duration=speed, loop=0, optimize=True)
    return buf.getvalue()


def webp_sticker(img_bytes):
    if not HAS_PIL:
        raise RuntimeError("Pillow نصب نیست")
    im = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
    im.thumbnail((512, 512), Image.LANCZOS)
    canvas = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    canvas.paste(im, ((512 - im.width) // 2, (512 - im.height) // 2))
    for q in (92, 85, 78, 70, 60):
        buf = io.BytesIO()
        canvas.save(buf, "WEBP", quality=q)
        if buf.tell() <= 512 * 1024:
            return buf.getvalue()
    return buf.getvalue()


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
    context.user_data["last_img"] = data
    context.user_data["last_prompt"] = prompt
    await message.reply_photo(
        photo=data,
        caption=f"🎨 {prompt[:650]}\n\nبرای تغییر، ویرایش یا تبدیل تصویر از دکمه‌ها استفاده کن.",
        reply_markup=kb([
            [("✏️ ویرایش همین عکس", "img:edit"), ("🎞 GIF کن", "img:gif")],
            [("🎭 استیکر", "img:st"), ("🔄 نسخهٔ تازه", "img:again")],
            [("🧩 ۴ نسخه", "img:quad"), ("⚙️ تنظیمات تصویر", "img:menu")],
            [("🔙 منو", "m:main")],
        ]),
    )

async def send_gif_result(message, context, data, caption):
    context.user_data["last_gif"] = data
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
    prompt = (prompt or "").strip()
    if not prompt:
        await update.effective_message.reply_text("✍️ اول توضیح تصویر را بفرست.", reply_markup=image_menu_kb(uid))
        return
    style = style or db.pref(uid, "image_style", "real")
    ratio = db.pref(uid, "image_ratio", "1:1")
    mp = media_params(uid)
    status = await update.effective_message.reply_text("🎨 دارم صحنه را آماده می‌کنم و تصویر را می‌سازم…")
    try:
        enhanced = await en_prompt(prompt) if db.pref(uid, "image_enhance", 1) else prompt
        if style and style in IMG_STYLES:
            enhanced = f"{enhanced}, {IMG_STYLES[style][1]}"
        enhanced = enhanced + ", coherent composition, carefully rendered details, balanced lighting, high visual quality"
        data = await gen_image(enhanced, mp["img_w"], mp["img_h"])
        context.user_data["last_style"] = style
        context.user_data["last_ratio"] = ratio
        context.user_data["last_prompt_en"] = enhanced
        await safe_delete(status)
        await send_image_result(update.effective_message, context, data, prompt)
        await award(context, uid, xp=3)
    except Exception as e:
        db.log(uid, "error", f"image: {type(e).__name__}: {e}")
        await safe_delete(status)
        await update.effective_message.reply_text(ai_user_error(e), reply_markup=image_menu_kb(uid))


async def image_edit_flow(update, context, prompt):
    uid = update.effective_user.id
    original = context.user_data.get("last_img")
    if not original:
        await update.effective_message.reply_text("📷 اول عکسی بفرست و بعد دکمهٔ ویرایش را انتخاب کن.")
        return
    mp = media_params(uid)
    status = await update.effective_message.reply_text("✏️ دارم تصویر را با حفظ سوژهٔ اصلی ویرایش می‌کنم…")
    try:
        enhanced = await en_prompt(prompt) if db.pref(uid, "image_enhance", 1) else prompt
        style = db.pref(uid, "image_style", "real")
        if style in IMG_STYLES:
            enhanced += ", " + IMG_STYLES[style][1]
        data = await edit_image(original, enhanced, mp["img_w"], mp["img_h"])
        context.user_data["last_prompt"] = prompt
        context.user_data["last_prompt_en"] = enhanced
        await safe_delete(status)
        await send_image_result(update.effective_message, context, data, "ویرایش: " + prompt)
        await award(context, uid, xp=4)
    except Exception as e:
        db.log(uid, "error", f"image_edit: {type(e).__name__}: {e}")
        await safe_delete(status)
        await update.effective_message.reply_text(ai_user_error(e), reply_markup=image_menu_kb(uid))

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
                await w.edit_text(f"🎞 فریم {i+1}/{n} ...")
                fp = f"{p}, animation frame {i+1} of {n}, subtle motion progression, same scene, same characters, cinematic consistency"
                frames.append(await gen_image(fp, 768, 768, seed=seed))
            await w.edit_text("🎞 چسباندن فریم‌ها...")
            data = await asyncio.to_thread(make_gif_from_frames, frames, mp["speed"], mp["gif"], True)
        await safe_delete(w)
        await send_gif_result(update.effective_message, context, data, f"🎞 {prompt[:600]}")
        db.bump("gif_calls")
        await award(context, uid, xp=6)
    except Exception as e:
        db.log(uid, "error", f"gif: {e}")
        await safe_delete(w)
        await escalate_to_support(update, context, "ساخت GIF")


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


async def quad_flow(update, context, prompt):
    uid = update.effective_user.id
    mp = media_params(uid)
    w = await update.effective_message.reply_text("🧩 چهار برداشت متفاوت از ایده‌ات می‌سازم…")
    try:
        p = await en_prompt(prompt) if db.pref(uid, "image_enhance", 1) else prompt
        style = db.pref(uid, "image_style", "real")
        if style in IMG_STYLES:
            p += ", " + IMG_STYLES[style][1]
        media = []
        for i in range(4):
            b = await gen_image(p, min(mp["img_w"], 1024), min(mp["img_h"], 1024), seed=random.randint(1, 999999))
            media.append(InputMediaPhoto(media=b))
        await safe_delete(w)
        await update.effective_message.reply_media_group(media)
        await award(context, uid, xp=5)
    except Exception as e:
        db.log(uid, "error", f"quad: {type(e).__name__}: {e}")
        await safe_delete(w)
        await update.effective_message.reply_text(ai_user_error(e), reply_markup=image_menu_kb(uid))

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
    data = context.user_data.get("last_gif")
    if not data:
        await q.message.reply_text("اول یک GIF بساز")
        return
    await q.message.reply_document(InputFile(data, filename="mafa.gif"), caption="📥 فایل GIF خام")


async def cb_gif_webp(update, context):
    q = update.callback_query
    data = context.user_data.get("last_gif")
    if not data:
        await q.message.reply_text("اول یک GIF بساز")
        return
    await q.message.reply_text("🎭 ساخت استیکر ثابت...")
    try:
        png = gif_first_frame(data)
        webp = await asyncio.to_thread(webp_sticker, png)
        await q.message.reply_sticker(InputFile(webp, filename="mafa.webp"))
    except Exception as e:
        await q.message.reply_text("📨 درخواست استیکر ثبت شد.")
        db.log(update.effective_user.id, "error", f"webp: {e}")


async def cb_gif_webm(update, context):
    q = update.callback_query
    data = context.user_data.get("last_gif")
    if not data:
        await q.message.reply_text("اول یک GIF بساز")
        return
    if not ffmpeg_ok():
        await q.message.reply_text("استیکر متحرک نیاز به ffmpeg دارد؛ نسخه ثابت را بزن.")
        return
    await q.message.reply_text("🎭 ساخت استیکر متحرک...")
    try:
        webm = await webm_sticker(data)
        await q.message.reply_sticker(InputFile(webm, filename="mafa.webm"))
    except Exception as e:
        await q.message.reply_text("📨 درخواست ثبت شد؛ نسخه ثابت را امتحان کن.")
        db.log(update.effective_user.id, "error", f"webm: {e}")


async def cb_img_again(update, context):
    q = update.callback_query
    prompt = context.user_data.get("last_prompt")
    if not prompt:
        await q.message.reply_text("🎨 توضیح را بفرست:", reply_markup=image_menu_kb(update.effective_user.id))
        set_mode(context, "image")
        return
    style = context.user_data.get("last_style") or db.pref(update.effective_user.id, "image_style", "real")
    await image_flow(update, context, prompt, style=style)

async def cb_img_gif(update, context):
    q = update.callback_query
    data = context.user_data.get("last_img")
    if not data:
        await q.message.reply_text("🎞 اول یک عکس بساز یا بفرست.")
        return
    await gif_photo_flow(update, context, data)


async def cb_img_st(update, context):
    q = update.callback_query
    data = context.user_data.get("last_img")
    if not data:
        await q.message.reply_text("🎭 اول یک عکس بساز یا بفرست.")
        return
    await sticker_flow(update, context, img_bytes=data)


async def cb_img_quad(update, context):
    q = update.callback_query
    prompt = context.user_data.get("last_prompt")
    if not prompt:
        await q.message.reply_text("🧩 توضیح را بفرست:")
        set_mode(context, "quad")
        return
    await quad_flow(update, context, prompt)


async def ai_magic_flow(update, context, key, text):
    if key not in AI_MAGIC:
        return
    w = await update.effective_message.reply_text("🪄 در حال انجام...")
    try:
        out = await ai_raw(
            [{"role": "system", "content": AI_MAGIC[key][1]}, {"role": "user", "content": text}],
            1600,
        )
        await safe_delete(w)
        await send_long(update.effective_message, out)
        await award(context, update.effective_user.id, xp=3)
    except Exception as e:
        db.log(update.effective_user.id, "error", f"magic: {e}")
        await safe_delete(w)
        await escalate_to_support(update, context, AI_MAGIC[key][0])# ============================================================
# PART 3 — DATA / GAMES / TOOLS / SUPPORT / DESK / ECONOMY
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
    "به کد گفتم کار کن، 
