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

DAILY_LIMIT = int(os.getenv("DAILY_LIMIT", "120"))
COOLDOWN_SECONDS = float(os.getenv("COOLDOWN_SECONDS", "0.8"))
MAX_CONCURRENCY = int(os.getenv("MAX_CONCURRENCY", "8"))
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "25"))
HISTORY_LIMIT = int(os.getenv("HISTORY_LIMIT", "14"))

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
    "🎨 ساخت عکس\n"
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
    "/imagine توضیح — ساخت عکس\n"
    "/gif توضیح — ساخت GIF\n"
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

async def ai_raw(msgs, max_tokens=1400, model=None, temperature=0.7):
    """موتور هوش: اول کلید اختصاصی، بعد موتور رایگان بدون کلید."""
    h = _http()
    async with SEM:
        if AI_API_KEY:
            payload = {
                "model": model or AI_MODEL,
                "messages": msgs,
                "max_tokens": max_tokens,
                "temperature": temperature,
            }
            try:
                for _ in range(2):
                    r = await h.post(
                        AI_BASE_URL + "/chat/completions",
                        headers={"Authorization": "Bearer " + AI_API_KEY},
                        json=payload,
                        timeout=90,
                    )
                    if r.status_code == 400 and "max_tokens" in r.text and "max_completion_tokens" not in payload:
                        payload["max_completion_tokens"] = payload.pop("max_tokens")
                        continue
                    break
                if r.status_code == 200:
                    j = r.json()
                    db.bump("ai_calls")
                    return (j["choices"][0]["message"].get("content") or "").strip()
            except Exception:
                pass

        last_err = None
        for attempt in range(2):
            try:
                r = await h.post(POLL_TEXT, json={"messages": msgs, "model": "openai"}, timeout=120)
                if r.status_code == 200:
                    db.bump("ai_calls")
                    txt = r.text.strip()
                    try:
                        j = r.json()
                        if isinstance(j, dict) and "choices" in j:
                            return (j["choices"][0]["message"].get("content") or "").strip()
                        if isinstance(j, str):
                            return j.strip()
                    except Exception:
                        pass
                    return txt
                last_err = RuntimeError(f"text {r.status_code}")
            except Exception as e:
                last_err = e
            await asyncio.sleep(1.5 + attempt)

        try:
            sys = "\n".join(m["content"] for m in msgs if m.get("role") == "system" and isinstance(m.get("content"), str))
            usr = "\n".join(m["content"] for m in msgs if m.get("role") == "user" and isinstance(m.get("content"), str))
            prompt = (sys + "\n\n" + usr).strip()
            r = await h.get(POLL_TEXT + up.quote(prompt[:1500], safe=""), params={"model": "openai"}, timeout=120)
            r.raise_for_status()
            db.bump("ai_calls")
            return r.text.strip()
        except Exception:
            raise last_err or RuntimeError("موتور هوش پاسخ نداد")


async def ai_chat(uid, text, persona=None):
    persona = persona or db.pref(uid, "persona", "default")
    sys = (
        f"تو {BOT_NAME} هستی. "
        + PERSONAS.get(persona, PERSONAS["default"])[1]
        + " به زبان کاربر جواب بده. دقیق، کامل و روان. کد را در بلوک کد مارک‌داون بگذار. اگر مطمئن نیستی صادقانه بگو."
    )
    hist = db.history(uid, HISTORY_LIMIT)
    msgs = [{"role": "system", "content": sys}] + hist + [{"role": "user", "content": text}]
    out = await ai_raw(msgs, 1600)
    db.add_msg(uid, "user", text)
    db.add_msg(uid, "assistant", out)
    return out


async def ai_vision(uid, data, caption=""):
    b64 = base64.b64encode(data).decode()
    msgs = [{
        "role": "user",
        "content": [
            {"type": "text", "text": caption or "این تصویر را کامل و دقیق به فارسی تحلیل کن."},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
        ],
    }]
    return await ai_raw(msgs, 1200, model=VISION_MODEL)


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
        r = await h.get(
            POLL_TEXT + up.quote(text[:600], safe=""),
            params={"model": "openai-audio", "voice": "alloy"},
            timeout=90,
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
            r = await h.post(
                AI_BASE_URL + "/audio/speech",
                headers={"Authorization": "Bearer " + AI_API_KEY},
                json={"model": "tts-1", "voice": "alloy", "input": text[:2000], "response_format": "mp3"},
                timeout=90,
            )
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
    hclient = _http()
    if IMAGE_PROVIDER == "openai" and AI_API_KEY:
        size = _openai_size(w, h)
        payload = {"model": OPENAI_IMAGE_MODEL, "prompt": prompt[:4000], "size": size, "n": 1}
        if OPENAI_IMAGE_MODEL.startswith("dall-e"):
            payload["response_format"] = "b64_json"
        async with SEM:
            r = await hclient.post(
                AI_BASE_URL + "/images/generations",
                headers={"Authorization": "Bearer " + AI_API_KEY},
                json=payload,
                timeout=180,
            )
        r.raise_for_status()
        it = r.json()["data"][0]
        data = base64.b64decode(it["b64_json"]) if it.get("b64_json") else (await hclient.get(it["url"])).content
        db.bump("img_calls")
        return data

    seed = seed if seed is not None else random.randint(1, 999999)
    url = (
        POLL_IMAGE
        + up.quote(prompt[:900], safe="")
        + f"?width={w}&height={h}&seed={seed}&nologo=true&model={model or IMAGE_MODEL}&enhance=true"
    )
    async with SEM:
        r = await hclient.get(url, timeout=180, follow_redirects=True)
    r.raise_for_status()
    if len(r.content) < 1000:
        raise RuntimeError("تصویر خالی برگشت")
    db.bump("img_calls")
    return r.content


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
        caption=f"🎨 {prompt[:700]}",
        reply_markup=kb([
            [("🎞 GIF کن", "img:gif"), ("🎭 استیکر کن", "img:st")],
            [("🔄 دوباره", "img:again"), ("🧩 ۴ نسخه", "img:quad")],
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
        await q.answer("اول یک GIF بساز", show_alert=True)
        return
    await q.answer()
    await q.message.reply_document(InputFile(data, filename="mafa.gif"), caption="📥 فایل GIF خام")


async def cb_gif_webp(update, context):
    q = update.callback_query
    data = context.user_data.get("last_gif")
    if not data:
        await q.answer("اول یک GIF بساز", show_alert=True)
        return
    await q.answer("🎭 ساخت استیکر ثابت...")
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
    data = context.user_data.get("last_img")
    if not data:
        await q.message.reply_text("🎞 اول یک عکس بساز یا بفرست.")
        return
    await gif_photo_flow(update, context, data)


async def cb_img_st(update, context):
    q = update.callback_query
    await q.answer()
    data = context.user_data.get("last_img")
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
                if isinstance(n.right, ast.Constant) and abs(n.right.value) > 64:
                    return None
            elif not isinstance(n, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Add, ast.Sub,
                                    ast.Mult, ast.Div, ast.Pow, ast.Mod, ast.FloorDiv, ast.USub, ast.UAdd)):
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
        if c.isalpha():
            base = 65 if c.isupper() else 97
            out.append(chr((ord(c) - base + sh) % 26 + base))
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
    return f"📚 {s.get('title')}\n\n{s.get('extract', '—')}\n🔗 {s.get('content_urls', {}).get('desktop', {}).get('page', '')}"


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
    return "\n\n".join(f"📰 {i.findtext('title', '')}\n🔗 {i.findtext('link', '')}" for i in items) or "خبری نبود."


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
    r = await api_get("https://api.mymemory.translated.net/get", params={"q": t[:450]
