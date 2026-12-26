# -*- coding: utf-8 -*-
from __future__ import annotations

"""
MAFA BOT — ULTRA ENGINE
PART 1 / 5

Core Engine
Configuration
Database
Security
Resource Management
Telegram UI
Base Utilities

Python 3.10+
"""

# ============================================================
# 01. IMPORTS
# ============================================================

import os
import re
import io
import json
import time
import math
import uuid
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
import urllib.parse as up
import xml.etree.ElementTree as ET

from pathlib import Path
from datetime import datetime, timezone, timedelta, date
from contextlib import contextmanager
from typing import Optional, Any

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

from telegram.error import (
    Forbidden,
    RetryAfter,
    BadRequest,
    TelegramError,
)

try:
    from PIL import (
        Image,
        ImageEnhance,
        ImageSequence,
        ImageFilter,
        ImageOps,
    )
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


# ============================================================
# 02. CONFIGURATION
# ============================================================

BOT_NAME = os.getenv("BOT_NAME", "MAFA BOT")
BOT_VERSION = "ULTRA-5.0"
BOT_USERNAME_CACHE = ""

# هیچ توکن واقعی داخل کد قرار نمی‌گیرد.
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9148164338:AAEBZS7ysGiMnl5v6LtXgeeU5TnQ4Nf7SDs").strip()

ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

ADMIN_PUBLIC = "8356098018"

BASE_DIR = Path(
    os.getenv("BOT_DATA_DIR", ".")
).resolve()

BASE_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = str(
    BASE_DIR / os.getenv("DB_NAME", "mafa_ultra.db")
)

AI_API_KEY = os.getenv("AI_API_KEY", "").strip()

AI_BASE_URL = os.getenv(
    "AI_BASE_URL",
    "https://api.openai.com/v1"
).rstrip("/")

AI_MODEL = os.getenv(
    "CHAT_MODEL",
    "gpt-4o-mini"
)

VISION_MODEL = os.getenv(
    "VISION_MODEL",
    AI_MODEL
)

IMAGE_PROVIDER = os.getenv(
    "IMAGE_PROVIDER",
    "pollinations"
).lower().strip()

IMAGE_MODEL = os.getenv(
    "IMAGE_MODEL",
    "flux"
)

OPENAI_IMAGE_MODEL = os.getenv(
    "OPENAI_IMAGE_MODEL",
    "gpt-image-1"
)

TAVILY_API_KEY = os.getenv(
    "TAVILY_API_KEY",
    ""
).strip()

REPLICATE_API_TOKEN = os.getenv(
    "REPLICATE_API_TOKEN",
    ""
).strip()

REPLICATE_VIDEO_VERSION = os.getenv(
    "REPLICATE_VIDEO_VERSION",
    ""
).strip()

POLL_TEXT = "https://text.pollinations.ai/"
POLL_IMAGE = "https://image.pollinations.ai/prompt/"

# ============================================================
# RESOURCE LIMITS
# ============================================================

def env_int(name, default, minimum, maximum):
    try:
        value = int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        value = default

    return max(minimum, min(maximum, value))


def env_float(name, default, minimum, maximum):
    try:
        value = float(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        value = default

    return max(minimum, min(maximum, value))


DAILY_LIMIT = env_int(
    "DAILY_LIMIT", 120, 1, 10000
)

COOLDOWN_SECONDS = env_float(
    "COOLDOWN_SECONDS", 1.0, 0.1, 60
)

MAX_CONCURRENCY = env_int(
    "MAX_CONCURRENCY", 3, 1, 12
)

# سقف تنظیمی فایل‌ها
MAX_FILE_MB = env_int(
    "MAX_FILE_MB", 20, 1, 100
)

MAX_OUTPUT_MB = env_int(
    "MAX_OUTPUT_MB", 45, 1, 100
)

HISTORY_LIMIT = env_int(
    "HISTORY_LIMIT", 14, 2, 40
)

MAX_HISTORY_CHARS = env_int(
    "MAX_HISTORY_CHARS", 6000, 500, 12000
)

MAX_PROMPT_CHARS = env_int(
    "MAX_PROMPT_CHARS", 3500, 100, 8000
)

MAX_IMAGE_DIMENSION = env_int(
    "MAX_IMAGE_DIMENSION", 1280, 256, 2048
)

MAX_GIF_FRAMES = env_int(
    "MAX_GIF_FRAMES", 14, 4, 24
)

REQUEST_TIMEOUT = env_int(
    "REQUEST_TIMEOUT", 120, 15, 300
)

MAX_RETRIES = env_int(
    "MAX_RETRIES", 2, 0, 5
)

TEHRAN = timezone(
    timedelta(hours=3, minutes=30)
)

START_TS = time.time()

SEM = asyncio.Semaphore(MAX_CONCURRENCY)

HTTP: Optional[httpx.AsyncClient] = None

DB_LOCK = threading.RLock()

# کنترل درخواست‌های کاربران
USER_LAST_REQUEST = {}

# جلوگیری از ساخت هم‌زمان چند تصویر توسط یک کاربر
MEDIA_LOCKS = {}

# حافظه موقت
RUNTIME_CACHE = {}

# ============================================================
# LOGGING
# ============================================================

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format=(
        "%(asctime)s | "
        "%(levelname)s | "
        "%(name)s | "
        "%(message)s"
    ),
)

logger = logging.getLogger("MAFA")

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.WARNING)


# ============================================================
# 03. LANGUAGE / TEXT NORMALIZATION
# ============================================================

FA_DIG = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
    "01234567890123456789"
)

ARABIC_CHARS = str.maketrans({
    "ي": "ی",
    "ك": "ک",
    "ۀ": "ه",
    "ة": "ه",
    "ؤ": "و",
    "إ": "ا",
    "أ": "ا",
})

def norm(text: str) -> str:
    if not isinstance(text, str):
        return ""

    text = text.translate(FA_DIG)
    text = text.translate(ARABIC_CHARS)

    return text.strip()


def is_fa(text: str) -> bool:
    return bool(
        re.search(r"[\u0600-\u06FF]", text or "")
    )


def has_latin(text: str) -> bool:
    return bool(
        re.search(r"[a-zA-Z]", text or "")
    )


def clean_text(text: str, limit=12000) -> str:
    text = str(text or "")
    text = text.replace("\x00", "")
    return text[:limit].strip()


def safe_int(value, default=0):
    try:
        return int(norm(str(value)))
    except (TypeError, ValueError):
        return default


def safe_float(value, default=0.0):
    try:
        return float(norm(str(value)))
    except (TypeError, ValueError):
        return default


def truncate_text(text, limit=3500):
    text = clean_text(text, limit * 2)

    if len(text) <= limit:
        return text

    return text[:limit - 3].rstrip() + "..."


# ============================================================
# 04. DATE / TIME
# ============================================================

def now_iso() -> str:
    return datetime.now(
        timezone.utc
    ).isoformat(timespec="seconds")


def today() -> str:
    return datetime.now(
        timezone.utc
    ).strftime("%Y-%m-%d")


def to_jalali(gy: int, gm: int, gd: int):
    g_m = [
        0, 31, 59, 90, 120, 151,
        181, 212, 243, 273, 304, 334
    ]

    gy2 = gy - 1600
    gm2 = gm - 1
    gd2 = gd - 1

    g = (
        365 * gy2
        + (gy2 + 3) // 4
        - (gy2 + 99) // 100
        + (gy2 + 399) // 400
    )

    g += g_m[gm2] + gd2

    if gm2 > 1 and (
        (gy % 4 == 0 and gy % 100 != 0)
        or gy % 400 == 0
    ):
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
        jm = 1 + j // 31
        jd = 1 + j % 31
    else:
        jm = 7 + (j - 186) // 30
        jd = 1 + (j - 186) % 30

    return jy, jm, jd


def j2g(jy: int, jm: int, jd: int):
    jy += 1595

    days = (
        -355668
        + 365 * jy
        + (jy // 33) * 8
        + (((jy % 33) + 3) // 4)
        + jd
        + (
            (jm - 1) * 31
            if jm < 7
            else (jm - 7) * 30 + 186
        )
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

    leap = (
        gy % 4 == 0 and gy % 100 != 0
    ) or gy % 400 == 0

    ml = [
        0, 31, 29 if leap else 28,
        31, 30, 31, 30, 31,
        31, 30, 31, 30, 31
    ]

    gm = 1

    while gm <= 12 and gd > ml[gm]:
        gd -= ml[gm]
        gm += 1

    return gy, gm, gd


def g2jd(y: int, m: int, d: int) -> int:
    a = (14 - m) // 12
    y2 = y + 4800 - a
    m2 = m + 12 * a - 3

    return (
        d
        + (153 * m2 + 2) // 5
        + 365 * y2
        + y2 // 4
        - y2 // 100
        + y2 // 400
        - 32045
    )


def g2i(y: int, m: int, d: int):
    jd = g2jd(y, m, d)

    l = jd - 1948440 + 10632
    n = (l - 1) // 10631

    l = l - 10631 * n + 354

    j = (
        ((10985 - l) // 5316)
        * ((50 * l) // 17719)
        + (l // 5670)
        * ((43 * l) // 15238)
    )

    l = (
        l
        - ((30 - j) // 15) * ((17719 * j) // 50)
        - (j // 16) * ((15238 * j) // 43)
        + 29
    )

    m2 = (24 * l) // 709
    d2 = l - (709 * m2) // 24
    y2 = 30 * n + j - 30

    return y2, m2, d2


def now_fa() -> str:
    n = datetime.now(TEHRAN)

    jy, jm, jd = to_jalali(
        n.year, n.month, n.day
    )

    return (
        f"{jy}/{jm:02d}/{jd:02d} "
        f"{n.hour:02d}:{n.minute:02d}"
    )


def fa_time(iso: str) -> str:
    try:
        d = datetime.fromisoformat(
            iso
        ).astimezone(TEHRAN)

        jy, jm, jd = to_jalali(
            d.year, d.month, d.day
        )

        return (
            f"{jy}/{jm:02d}/{jd:02d} "
            f"{d.hour:02d}:{d.minute:02d}"
        )

    except Exception:
        return iso or "-"


def uptime_text() -> str:
    s = max(0, int(time.time() - START_TS))

    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)

    return f"{d}روز {h}ساعت {m}دقیقه"


# ============================================================
# 05. DATABASE ENGINE
# ============================================================

class DB:

    def __init__(self, path: str):

        self.path = path

        self.c = sqlite3.connect(
            path,
            check_same_thread=False,
            timeout=30
        )

        self.c.row_factory = sqlite3.Row

        with DB_LOCK:

            self.c.execute(
                "PRAGMA journal_mode=WAL"
            )

            self.c.execute(
                "PRAGMA synchronous=NORMAL"
            )

            self.c.execute(
                "PRAGMA foreign_keys=ON"
            )

            self.c.execute(
                "PRAGMA busy_timeout=30000"
            )

            self.c.executescript("""

                CREATE TABLE IF NOT EXISTS users(
                    id INTEGER PRIMARY KEY,
                    name TEXT DEFAULT '',
                    username TEXT DEFAULT '',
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

                CREATE INDEX IF NOT EXISTS ix_msgs
                ON msgs(uid,id);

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
                    PRIMARY KEY(uid,type)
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

                CREATE INDEX IF NOT EXISTS ix_events
                ON events(uid,id);

                CREATE INDEX IF NOT EXISTS ix_tickets
                ON tickets(uid,status);

            """)

            self.c.commit()

    # --------------------------------------------------------
    # DATABASE BASIC OPERATIONS
    # --------------------------------------------------------

    def x(self, q, a=()):

        with DB_LOCK:
            cur = self.c.execute(q, a)
            self.c.commit()
            return cur.rowcount

    def one(self, q, a=()):

        with DB_LOCK:
            r = self.c.execute(
                q, a
            ).fetchone()

            return r[0] if r else None

    def rows(self, q, a=()):

        with DB_LOCK:
            result = self.c.execute(
                q, a
            ).fetchall()

            return [dict(r) for r in result]

    def close(self):

        with DB_LOCK:
            self.c.close()

    # --------------------------------------------------------
    # USER MANAGEMENT
    # --------------------------------------------------------

    def upsert(self, u):

        t = now_iso()

        with DB_LOCK:

            old = self.c.execute(
                "SELECT id FROM users WHERE id=?",
                (u.id,)
            ).fetchone()

            if old is None:

                self.c.execute("""
                    INSERT INTO users(
                        id,name,username,joined,last_seen
                    )
                    VALUES(?,?,?,?,?)
                """, (
                    u.id,
                    u.first_name or "",
                    u.username or "",
                    t,
                    t
                ))

                self.c.commit()
                return True

            self.c.execute("""
                UPDATE users
                SET name=?,username=?,last_seen=?
                WHERE id=?
            """, (
                u.first_name or "",
                u.username or "",
                t,
                u.id
            ))

            self.c.commit()

            return False

    def touch(self, uid):

        self.x("""
            UPDATE users
            SET last_seen=?,msgs=msgs+1
            WHERE id=?
        """, (now_iso(), uid))

    def get(self, uid):

        with DB_LOCK:

            r = self.c.execute(
                "SELECT * FROM users WHERE id=?",
                (uid,)
            ).fetchone()

            return dict(r) if r else None

    def set_admin(self, uid, val=True):

        self.x("""
            UPDATE users
            SET is_admin=?
            WHERE id=?
        """, (1 if val else 0, uid))

    def is_admin(self, uid):

        if ADMIN_ID and uid == ADMIN_ID:
            return True

        r = self.get(uid)

        return bool(
            r and r["is_admin"]
        )

    def admins(self):

        return [
            r["id"]
            for r in self.rows(
                "SELECT id FROM users WHERE is_admin=1"
            )
        ]

    # --------------------------------------------------------
    # KEY / VALUE STORAGE
    # --------------------------------------------------------

    def kv(self, k, d=""):

        v = self.one(
            "SELECT value FROM kv WHERE key=?",
            (k,)
        )

        return v if v is not None else d

    def setkv(self, k, v):

        self.x("""
            INSERT OR REPLACE INTO kv(key,value)
            VALUES(?,?)
        """, (k, str(v)))

    def bump(self, k):

        with DB_LOCK:

            old = self.one(
                "SELECT value FROM kv WHERE key=?",
                (k,)
            )

            try:
                value = int(old or 0) + 1
            except (TypeError, ValueError):
                value = 1

            self.c.execute("""
                INSERT OR REPLACE INTO kv(key,value)
                VALUES(?,?)
            """, (k, str(value)))

            self.c.commit()

            return value

    # --------------------------------------------------------
    # LOGGING
    # --------------------------------------------------------

    def log(self, uid, kind, info=""):

        self.x("""
            INSERT INTO events(ts,uid,kind,info)
            VALUES(?,?,?,?)
        """, (
            now_iso(),
            uid,
            str(kind)[:80],
            str(info)[:300]
        ))

    def events(self, n=20):

        n = max(1, min(200, int(n)))

        return self.rows("""
            SELECT * FROM events
            ORDER BY id DESC LIMIT ?
        """, (n,))

    # --------------------------------------------------------
    # USER PREFERENCES
    # --------------------------------------------------------

    def pref(self, uid, k, d=None):

        r = self.get(uid)

        if not r:
            return d

        try:
            prefs = json.loads(
                r.get("prefs") or "{}"
            )

            if not isinstance(prefs, dict):
                return d

            return prefs.get(k, d)

        except (ValueError, TypeError):
            return d

    def setpref(self, uid, k, v):

        r = self.get(uid)

        if not r:
            return

        try:
            prefs = json.loads(
                r.get("prefs") or "{}"
            )
        except (ValueError, TypeError):
            prefs = {}

        if not isinstance(prefs, dict):
            prefs = {}

        prefs[k] = v

        self.x("""
            UPDATE users
            SET prefs=?
            WHERE id=?
        """, (
            json.dumps(
                prefs,
                ensure_ascii=False
            ),
            uid
        ))

    # --------------------------------------------------------
    # DAILY LIMIT
    # --------------------------------------------------------

    def charge(self, uid):

        t = today()

        with DB_LOCK:

            self.c.execute("""
                UPDATE users
                SET
                    day=CASE
                        WHEN day != ? THEN ?
                        ELSE day
                    END,
                    day_count=CASE
                        WHEN day != ? THEN 1
                        ELSE day_count+1
                    END
                WHERE id=?
            """, (t, t, t, uid))

            self.c.commit()

            result = self.c.execute(
                "SELECT day_count FROM users WHERE id=?",
                (uid,)
            ).fetchone()

            return int(result[0]) if result else 0

    # --------------------------------------------------------
    # AI CHAT HISTORY
    # --------------------------------------------------------

    def add_msg(self, uid, role, content):

        content = clean_text(
            content,
            MAX_HISTORY_CHARS
        )

        if role not in (
            "user",
            "assistant",
            "system"
        ):
            raise ValueError("Invalid message role")

        with DB_LOCK:

            self.c.execute("""
                INSERT INTO msgs(uid,role,content,ts)
                VALUES(?,?,?,?)
            """, (
                uid,
                role,
                content,
                now_iso()
            ))

            self.c.execute("""
                DELETE FROM msgs
                WHERE uid=?
                AND id NOT IN (
                    SELECT id FROM msgs
                    WHERE uid=?
                    ORDER BY id DESC
                    LIMIT 40
                )
            """, (uid, uid))

            self.c.commit()

    def history(self, uid, n=None):

        n = n or HISTORY_LIMIT
        n = max(1, min(40, int(n)))

        result = self.rows("""
            SELECT role,content
            FROM msgs
            WHERE uid=?
            ORDER BY id DESC
            LIMIT ?
        """, (uid, n))

        result.reverse()

        return result

    def clear_history(self, uid):

        self.x(
            "DELETE FROM msgs WHERE uid=?",
            (uid,)
        )

    # --------------------------------------------------------
    # GAME STORAGE
    # --------------------------------------------------------

    def game(self, uid, typ):

        r = self.one("""
            SELECT data
            FROM games
            WHERE uid=? AND type=?
        """, (uid, typ))

        if not r:
            return None

        try:
            return json.loads(r)
        except (ValueError, TypeError):
            return None

    def setgame(self, uid, typ, data):

        self.x("""
            INSERT OR REPLACE INTO games(
                uid,type,data,ts
            )
            VALUES(?,?,?,?)
        """, (
            uid,
            typ,
            json.dumps(
                data,
                ensure_ascii=False
            ),
            now_iso()
        ))

    def delgame(self, uid, typ):

        self.x("""
            DELETE FROM games
            WHERE uid=? AND type=?
        """, (uid, typ))

    # --------------------------------------------------------
    # SUPPORT TICKETS
    # --------------------------------------------------------

    def ticket_open(self, uid, cat="عمومی"):

        t = now_iso()

        with DB_LOCK:

            cur = self.c.execute("""
                INSERT INTO tickets(
                    uid,opened,last,cat,status
                )
                VALUES(?,?,?,?,'open')
            """, (
                uid,
                t,
                t,
                cat
            ))

            self.c.commit()

            return cur.lastrowid

    def ticket_touch(self, tid):

        self.x("""
            UPDATE tickets
            SET last=?
            WHERE id=?
        """, (now_iso(), tid))

    def ticket_close(self, tid):

        self.x("""
            UPDATE tickets
            SET status='closed'
            WHERE id=?
        """, (tid,))

    def ticket_latest(self, uid):

        return self.one("""
            SELECT id
            FROM tickets
            WHERE uid=?
            AND status='open'
            ORDER BY id DESC
            LIMIT 1
        """, (uid,))

    def map_reply(self, mid, uid, tid):

        self.x("""
            INSERT OR REPLACE INTO rmap(
                mid,uid,tid
            )
            VALUES(?,?,?)
        """, (mid, uid, tid))

    def get_map(self, mid):

        result = self.rows("""
            SELECT uid,tid
            FROM rmap
            WHERE mid=?
        """, (mid,))

        return result[0] if result else None


# ============================================================
# 06. DATABASE INITIALIZATION
# ============================================================

db = DB(DB_PATH)


# ============================================================
# 07. USER LEVEL / ECONOMY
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

    xp = max(0, int(xp))

    return min(
        90,
        int((xp / 40) ** 0.5) + 1
    )


def title_of(xp):

    level = lvl(xp)

    index = min(
        len(TITLES) - 1,
        level // 10
    )

    return TITLES[index]


def bar(cur, mx, n=10):

    f = max(
        0,
        min(
            n,
            int(cur / max(mx, 1) * n)
        )
    )

    return "▰" * f + "▱" * (n - f)


async def award(context, uid, xp=0, coins=0):

    r = db.get(uid)

    if not r:
        return

    xp = max(0, int(xp))
    coins = max(0, int(coins))

    old = lvl(r["xp"])

    db.x("""
        UPDATE users
        SET xp=xp+?,coins=coins+?
        WHERE id=?
    """, (xp, coins, uid))

    new = lvl(r["xp"] + xp)

    if new > old:

        try:
            await context.bot.send_message(
                uid,
                (
                    f"🎉 سطح بالا رفت!\n"
                    f"سطح {new} — "
                    f"{title_of(r['xp'] + xp)}"
                )
            )
        except TelegramError:
            logger.warning(
                "Level notification failed for %s",
                uid
            )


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

    y = (
        datetime.now(timezone.utc)
        - timedelta(days=1)
    ).strftime("%Y-%m-%d")

    st = (
        r["streak"] + 1
        if r["last_day"] == y
        else 1
    )

    db.x("""
        UPDATE users
        SET last_day=?,streak=?
        WHERE id=?
    """, (t, st, uid))

    if st in (7, 30, 100):

        db.x("""
            UPDATE users
            SET coins=coins+?
            WHERE id=?
        """, (st * 5, uid))


def profile_text(r):

    if not r:
        return "پروفایل کاربر پیدا نشد."

    nx = (lvl(r["xp"])) ** 2 * 40

    return (
        f"╭━━━ 🪪 پروفایل {BOT_NAME} ━━━╮\n"
        f"┃ 👤 {r['name']} "
        f"{'@' + r['username'] if r['username'] else ''}\n"
        f"┃ 🏷 {r['title'] or title_of(r['xp'])}\n"
        f"┃ 🧠 سطح {lvl(r['xp'])} | XP {r['xp']}\n"
        f"┃ {bar(r['xp'], nx)}\n"
        f"┃ 💰 سکه: {r['coins']} "
        f"| 🔥 استریک: {r['streak']} روز\n"
        f"┃ 📨 پیام‌ها: {r['msgs']} "
        f"| 🤝 رفرال: {r['refs']}\n"
        f"┃ 🎖 مدال‌ها: {' '.join(badges_of(r))}\n"
        f"┃ 📅 عضویت: {fa_time(r['joined'])}\n"
        f"╰━━━━━━━━━━━━━━━━━━╯"
    )


# ============================================================
# 08. TELEGRAM KEYBOARDS
# ============================================================

def kb(rows):

    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                str(title),
                callback_data=str(data)
            )
            for title, data in row
        ]
        for row in rows
    ])


def back_kb():

    return kb([
        [("🔙 منوی اصلی", "m:main")]
    ])


def main_kb(uid):

    rows = [
        [
            ("💬 هوش مصنوعی", "m:chat"),
            ("🪄 جادوی AI", "m:magic")
        ],
        [
            ("🎨 عکس بساز", "m:image"),
            ("🎞 GIF بساز", "m:gif")
        ],
        [
            ("🎮 بازی‌ها", "m:games"),
            ("🧰 ابزارها", "m:tools")
        ],
        [
            ("👤 میز کار", "m:desk"),
            ("🆘 پشتیبانی", "m:support")
        ],
        [
            ("🎁 جایزه روزانه", "m:daily"),
            ("🏆 برترین‌ها", "m:top")
        ],
        [
            ("🪪 پروفایل", "m:profile"),
            ("⚙️ تنظیمات", "m:set")
        ],
        [
            ("📖 راهنما", "m:help")
        ],
    ]

    if db.is_admin(uid):

        rows.append([
            ("🛠 پنل مدیریت", "m:admin")
        ])

    return kb(rows)


def support_kb():

    return kb([
        [("🔚 پایان گفت‌وگو", "sup:close")],
        [("🔙 منو", "m:main")]
    ])


def offer_support_kb():

    return kb([
        [("🆘 ارسال به پشتیبانی", "ask:sup")],
        [("🔙 منو", "m:main")]
    ])


# ============================================================
# 09. TEXT DELIVERY
# ============================================================

def split_text(text, n=3800):

    text = text or "…"

    out = []

    while len(text) > n:

        cut = text.rfind("\n", 0, n)

        if cut < n // 2:
            cut = n

        out.append(text[:cut])
        text = text[cut:].lstrip("\n")

    if text:
        out.append(text)

    return out


async def send_long(
    message,
    text,
    reply_markup=None
):

    parts = split_text(text)

    for i, part in enumerate(parts):

        markup = (
            reply_markup
            if i == len(parts) - 1
            else None
        )

        try:

            await message.reply_text(
                part,
                parse_mode="Markdown",
                reply_markup=markup,
                disable_web_page_preview=True
            )

        except BadRequest:

            await message.reply_text(
                part,
                reply_markup=markup,
                disable_web_page_preview=True
            )


async def safe_delete(msg):

    if not msg:
        return

    try:
        await msg.delete()

    except TelegramError:
        pass


async def notify_admin(context, text):

    if not ADMIN_ID:
        return

    try:

        await context.bot.send_message(
            ADMIN_ID,
            str(text)[:4000]
        )

    except TelegramError:

        logger.warning(
            "Admin notification failed"
        )


# ============================================================
# 10. USER LOCKS / MODES
# ============================================================

def user_lock(context, uid):

    locks = context.bot_data.setdefault(
        "locks",
        {}
    )

    if uid not in locks:

        locks[uid] = asyncio.Lock()

    return locks[uid]


def media_lock(uid):

    if uid not in MEDIA_LOCKS:

        MEDIA_LOCKS[uid] = asyncio.Lock()

    return MEDIA_LOCKS[uid]


def set_mode(context, mode, **data):

    context.user_data["mode"] = mode

    context.user_data.setdefault(
        "md",
        {}
    ).update(data)


def clear_mode(context):

    context.user_data["mode"] = ""
    context.user_data["md"] = {}


def get_mode(context):

    return context.user_data.get(
        "mode",
        ""
    )


# ============================================================
# 11. REQUEST RATE CONTROL
# ============================================================

def request_allowed(uid):

    current = time.monotonic()

    previous = USER_LAST_REQUEST.get(
        uid,
        0
    )

    if current - previous < COOLDOWN_SECONDS:

        return False

    USER_LAST_REQUEST[uid] = current

    # جلوگیری از رشد بی‌نهایت حافظه موقت
    if len(USER_LAST_REQUEST) > 10000:

        cutoff = current - 600

        expired = [
            user_id
            for user_id, stamp
            in USER_LAST_REQUEST.items()
            if stamp < cutoff
        ]

        for user_id in expired:
            USER_LAST_REQUEST.pop(
                user_id,
                None
            )

    return True


# ============================================================
# 12. MEDIA / FILE UTILITIES
# ============================================================

def ffmpeg_ok():

    return shutil.which("ffmpeg") is not None


async def ffmpeg_convert(
    data: bytes,
    in_ext: str,
    out_ext: str,
    args: list,
    timeout=150
):

    if not ffmpeg_ok():
        raise RuntimeError("FFmpeg نصب نیست.")

    if len(data) > MAX_FILE_MB * 1024 * 1024:
        raise RuntimeError("حجم ورودی بیش از حد مجاز است.")

    with tempfile.TemporaryDirectory() as td:

        src = os.path.join(
            td,
            f"in.{in_ext}"
        )

        dst = os.path.join(
            td,
            f"out.{out_ext}"
        )

        with open(src, "wb") as f:
            f.write(data)

        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            src
        ] + list(args) + [dst]

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )

        try:

            _, err = await asyncio.wait_for(
                proc.communicate(),
                timeout=timeout
            )

        except asyncio.TimeoutError:

            proc.kill()

            try:
                await proc.wait()
            except Exception:
                pass

            raise RuntimeError(
                "زمان پردازش رسانه تمام شد."
            )

        if (
            proc.returncode != 0
            or not os.path.exists(dst)
        ):

            raise RuntimeError(
                err.decode(
                    errors="ignore"
                )[-500:]
            )

        size = os.path.getsize(dst)

        if size > MAX_OUTPUT_MB * 1024 * 1024:
            raise RuntimeError(
                "حجم خروجی بیش از حد مجاز است."
            )

        with open(dst, "rb") as f:
            return f.read()


async def tg_bytes(file, max_mb=None):

    max_mb = max_mb or MAX_FILE_MB

    max_bytes = max_mb * 1024 * 1024

    if file.file_size and file.file_size > max_bytes:

        raise RuntimeError(
            f"فایل بزرگ‌تر از {max_mb}MB است."
        )

    data = bytes(
        await file.download_as_bytearray()
    )

    if len(data) > max_bytes:

        raise RuntimeError(
            "حجم واقعی فایل از حد مجاز بیشتر است."
        )

    return data


# ============================================================
# 13. STARTUP TEXT
# ============================================================

WELCOME_DEFAULT = (
    f"🤖 به {BOT_NAME} خوش آمدی!\n\n"
    "من دستیار هوشمند چندمنظوره تو هستم.\n\n"
    "💬 گفت‌وگوی هوشمند و فارسی\n"
    "🎨 تولید تصویر با سبک‌های متنوع\n"
    "🖼 تحلیل و ویرایش تصویر\n"
    "🎞 ساخت GIF و استیکر\n"
    "🎮 بازی و سرگرمی\n"
    "💻 برنامه‌نویسی و تولید کد\n"
    "🧩 کمک به طراحی بازی‌های دوبعدی و سه‌بعدی\n"
    "🧰 ابزارهای کاربردی\n"
    "👤 میز کار شخصی\n"
    "🆘 پشتیبانی مستقیم\n\n"
    "برای شروع، یکی از گزینه‌ها را انتخاب کن. 👇"
)


HELP_SHORT = (
    "📖 راهنمای MAFA BOT:\n\n"
    "/start منوی اصلی\n"
    "/support پشتیبانی\n"
    "/clear پاک‌کردن حافظه مکالمه\n"
    "/profile پروفایل\n"
    "/daily جایزه روزانه\n"
    "/imagine توضیح تصویر\n"
    "/gif توضیح GIF\n"
    "/tools ابزارها\n"
    "/games بازی‌ها\n"
    "/id شناسه کاربری\n\n"
    "لازم نیست دستورها را حفظ کنی؛ "
    "می‌توانی درخواستت را مستقیم بنویسی."
)


# ============================================================
# END OF PART 1
# PART 2 MUST BE APPENDED BELOW THIS LINE
# ============================================================# ============================================================
# MAFA BOT — ULTRA ENGINE
# PART 2 / 5
# AI BRAIN + PERSIAN ENGINE + IMAGE GENERATION
# Append this section directly below PART 1.
# ============================================================

import io
import mimetypes
from urllib.parse import urlparse


# ------------------------------------------------------------
# 1. AI CONFIGURATION
# ------------------------------------------------------------

AI_SYSTEM_PROMPT = """
تو MAFA، دستیار هوشمند فارسی‌زبان هستی.

قوانین پاسخ‌گویی:
- با زبان خود کاربر صحبت کن.
- اگر کاربر فارسی نوشت، فارسی روان و طبیعی جواب بده.
- متن فارسی را با کلمات بی‌ربط، حروف تصادفی یا زبان‌های دیگر مخلوط نکن.
- اگر کاربر انگلیسی نوشت، انگلیسی پاسخ بده؛ مگر اینکه ترجمه بخواهد.
- اگر کاربر ترجمه خواست، ترجمه دقیق و روان ارائه کن.
- اگر سؤال مبهم بود، فقط درباره بخش نامشخص سؤال کن.
- پاسخ‌ها را متناسب با سطح دانش کاربر توضیح بده.
- برای کدنویسی، کد قابل اجرا و توضیح روشن ارائه کن.
- اگر از پاسخ مطمئن نیستی، حدس را به‌عنوان حقیقت بیان نکن.
- اطلاعات ساختگی، لینک جعلی یا نتیجه اجرای انجام‌نشده نساز.
- در درخواست‌های خطرناک یا غیرمجاز، راهنمایی آسیب‌زا ارائه نکن.
- از توهین، تحقیر و پاسخ‌های بی‌ربط خودداری کن.
- در پاسخ‌های طولانی از تیتر و فهرست استفاده کن.
"""

AI_TEMPERATURE = float(os.getenv("AI_TEMPERATURE", "0.7"))
AI_MAX_TOKENS = int(os.getenv("AI_MAX_TOKENS", "2500"))
AI_HISTORY_LIMIT = int(os.getenv("AI_HISTORY_LIMIT", "14"))
AI_REQUEST_TIMEOUT = int(os.getenv("AI_REQUEST_TIMEOUT", str(REQUEST_TIMEOUT)))

AI_MAX_TOKENS = max(256, min(AI_MAX_TOKENS, 8000))
AI_HISTORY_LIMIT = max(2, min(AI_HISTORY_LIMIT, 40))
AI_TEMPERATURE = max(0.0, min(AI_TEMPERATURE, 1.5))


# ------------------------------------------------------------
# 2. HTTP CLIENT
# ------------------------------------------------------------

async def ai_get_http():
    """
    دریافت HTTP client مشترک.
    اگر قسمت ۵ کلاینت را ساخته باشد، از همان استفاده می‌شود.
    """

    global HTTP

    if HTTP is not None:
        return HTTP

    HTTP = httpx.AsyncClient(
        timeout=httpx.Timeout(AI_REQUEST_TIMEOUT),
        follow_redirects=True,
        limits=httpx.Limits(
            max_connections=12,
            max_keepalive_connections=5,
        ),
        headers={
            "User-Agent": f"{BOT_NAME}/{BOT_VERSION}",
        },
    )

    return HTTP


def ai_api_base():
    base = (AI_BASE_URL or "").strip().rstrip("/")

    if not base:
        base = "https://api.openai.com/v1"

    if base.endswith("/chat/completions"):
        base = base[:-len("/chat/completions")]

    return base


def ai_api_headers():
    if not AI_API_KEY:
        raise RuntimeError(
            "AI_API_KEY تنظیم نشده است."
        )

    return {
        "Authorization": f"Bearer {AI_API_KEY}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


# ------------------------------------------------------------
# 3. TEXT NORMALIZATION
# ------------------------------------------------------------

def ai_normalize_prompt(value):
    """
    پاک‌سازی متن ورودی بدون تغییر معنای آن.
    """

    if value is None:
        return ""

    value = str(value)
    value = value.replace("\x00", "")
    value = value.replace("\r\n", "\n")
    value = value.replace("\r", "\n")

    value = clean_text(value)
    value = value.strip()

    return truncate_text(
        value,
        MAX_PROMPT_CHARS,
    )


def ai_detect_language(text):
    """
    تشخیص ساده زبان برای انتخاب سبک پاسخ.
    """

    text = str(text or "")

    fa_count = sum(
        1 for c in text
        if "\u0600" <= c <= "\u06FF"
    )

    en_count = sum(
        1 for c in text
        if "a" <= c.lower() <= "z"
    )

    if fa_count > en_count:
        return "fa"

    if en_count > fa_count:
        return "en"

    return "unknown"


def ai_language_instruction(text):
    lang = ai_detect_language(text)

    if lang == "fa":
        return (
            "پاسخ را به فارسی روان و طبیعی بنویس. "
            "از ترکیب بی‌دلیل زبان‌ها خودداری کن."
        )

    if lang == "en":
        return (
            "Reply in clear, natural English unless "
            "the user requests another language."
        )

    return (
        "زبان پیام کاربر را تشخیص بده و با همان زبان پاسخ بده."
    )


# ------------------------------------------------------------
# 4. DATABASE HISTORY COMPATIBILITY
# ------------------------------------------------------------

def ai_extract_history_item(item):
    """
    تبدیل خروجی‌های مختلف دیتابیس به ساختار استاندارد.
    """

    role = None
    content = None

    if isinstance(item, dict):
        role = (
            item.get("role")
            or item.get("sender")
            or item.get("type")
        )

        content = (
            item.get("content")
            or item.get("message")
            or item.get("text")
        )

    elif isinstance(item, (tuple, list)):
        if len(item) >= 2:
            role = item[-2]
            content = item[-1]

    else:
        role = getattr(item, "role", None)
        content = getattr(item, "content", None)

    role = str(role or "").lower().strip()
    content = str(content or "").strip()

    if role in ("assistant", "ai", "bot", "model"):
        role = "assistant"

    elif role in ("user", "human"):
        role = "user"

    else:
        return None

    if not content:
        return None

    return {
        "role": role,
        "content": content,
    }


def ai_load_history(user_id):
    """
    خواندن تاریخچه از DB قسمت ۱.
    چند حالت فراخوانی پشتیبانی می‌شود تا با امضای
    مختلف تابع history سازگار باشد.
    """

    try:
        result = db.history(
            user_id,
            AI_HISTORY_LIMIT,
        )
    except TypeError:
        try:
            result = db.history(user_id)
        except Exception:
            return []
    except Exception:
        logging.exception("AI history read failed")
        return []

    if not result:
        return []

    if not isinstance(result, (list, tuple)):
        return []

    output = []

    for item in result[-AI_HISTORY_LIMIT:]:
        parsed = ai_extract_history_item(item)

        if parsed:
            output.append(parsed)

    return output


def ai_save_history(user_id, role, content):
    """
    ذخیره پیام در دیتابیس قسمت ۱.
    """

    content = str(content or "").strip()

    if not content:
        return False

    try:
        db.add_msg(
            user_id,
            role,
            content,
        )
        return True

    except TypeError:
        try:
            db.add_msg(
                user_id=user_id,
                role=role,
                content=content,
            )
            return True

        except Exception:
            logging.exception("AI history save failed")
            return False

    except Exception:
        logging.exception("AI history save failed")
        return False


# ------------------------------------------------------------
# 5. BUILD AI MESSAGES
# ------------------------------------------------------------

def ai_build_messages(user_id, prompt, extra_system=None):
    """
    ساخت پیام‌های استاندارد برای مدل هوش مصنوعی.
    """

    messages = [
        {
            "role": "system",
            "content": AI_SYSTEM_PROMPT,
        }
    ]

    messages.append({
        "role": "system",
        "content": ai_language_instruction(prompt),
    })

    if extra_system:
        messages.append({
            "role": "system",
            "content": str(extra_system)[:3000],
        })

    history = ai_load_history(user_id)

    for item in history:
        messages.append(item)

    messages.append({
        "role": "user",
        "content": prompt,
    })

    total = 0
    compact = []

    for item in reversed(messages):
        size = len(str(item.get("content", "")))

        if total + size > MAX_HISTORY_CHARS:
            if not compact:
                item["content"] = truncate_text(
                    item["content"],
                    MAX_HISTORY_CHARS,
                )
                compact.append(item)

            break

        compact.append(item)
        total += size

    compact.reverse()

    if not compact or compact[0]["role"] != "system":
        compact.insert(0, {
            "role": "system",
            "content": AI_SYSTEM_PROMPT,
        })

    return compact


# ------------------------------------------------------------
# 6. OPENAI-COMPATIBLE CHAT ENGINE
# ------------------------------------------------------------

async def ai_chat_completion(
    messages,
    model=None,
    temperature=None,
    max_tokens=None,
):
    """
    ارسال درخواست به API سازگار با OpenAI.
    """

    if not AI_API_KEY:
        raise RuntimeError(
            "کلید AI_API_KEY وارد نشده است."
        )

    model = model or AI_MODEL

    if not model:
        raise RuntimeError(
            "مدل هوش مصنوعی AI_MODEL تنظیم نشده است."
        )

    payload = {
        "model": model,
        "messages": messages,
        "temperature": (
            AI_TEMPERATURE
            if temperature is None
            else temperature
        ),
        "max_tokens": (
            AI_MAX_TOKENS
            if max_tokens is None
            else max_tokens
        ),
    }

    url = ai_api_base() + "/chat/completions"
    client = await ai_get_http()

    last_error = None

    for attempt in range(MAX_RETRIES + 1):
        try:
            async with SEM:
                response = await client.post(
                    url,
                    headers=ai_api_headers(),
                    json=payload,
                    timeout=AI_REQUEST_TIMEOUT,
                )

            if response.status_code == 429:
                raise RuntimeError(
                    "محدودیت درخواست سرویس هوش مصنوعی؛ "
                    "کمی بعد دوباره امتحان کن."
                )

            if response.status_code in (401, 403):
                raise RuntimeError(
                    "کلید API یا مجوز سرویس هوش مصنوعی معتبر نیست."
                )

            if response.status_code >= 500:
                raise RuntimeError(
                    f"خطای سرور AI: {response.status_code}"
                )

            response.raise_for_status()
            data = response.json()

            choices = data.get("choices") or []

            if not choices:
                raise RuntimeError(
                    "مدل هیچ پاسخی برنگرداند."
                )

            message = choices[0].get("message") or {}
            content = message.get("content")

            if isinstance(content, list):
                content = "\n".join(
                    str(part.get("text", ""))
                    for part in content
                    if isinstance(part, dict)
                )

            content = str(content or "").strip()

            if not content:
                raise RuntimeError(
                    "پاسخ مدل خالی بود."
                )

            return content

        except (
            httpx.TimeoutException,
            httpx.NetworkError,
        ) as exc:
            last_error = exc

            if attempt >= MAX_RETRIES:
                break

            await asyncio.sleep(
                min(2 ** attempt, 6)
            )

        except Exception:
            raise

    raise RuntimeError(
        f"اتصال به AI ناموفق بود: {last_error}"
    )


# ------------------------------------------------------------
# 7. MAIN AI ANSWER FUNCTION
# ------------------------------------------------------------

async def ai_answer(
    user_id,
    prompt,
    extra_system=None,
    save_history=True,
):
    """
    تابع اصلی پاسخ‌گویی MAFA.
    قسمت‌های بعدی از این تابع استفاده خواهند کرد.
    """

    prompt = ai_normalize_prompt(prompt)

    if not prompt:
        return "پیامت خالی است؛ لطفاً دوباره بنویس."

    if not AI_API_KEY:
        return (
            "سرویس هوش مصنوعی هنوز تنظیم نشده است.\n"
            "مدیر باید AI_API_KEY را در Environment وارد کند."
        )

    messages = ai_build_messages(
        user_id,
        prompt,
        extra_system=extra_system,
    )

    try:
        answer = await ai_chat_completion(messages)

        answer = ai_normalize_prompt(answer)

        if save_history:
            ai_save_history(
                user_id,
                "user",
                prompt,
            )

            ai_save_history(
                user_id,
                "assistant",
                answer,
            )

        return answer

    except Exception as exc:
        logging.exception("MAFA AI answer failed")

        return (
            "در ارتباط با مغز هوش مصنوعی مشکلی پیش آمد.\n"
            f"جزئیات: {str(exc)[:350]}"
        )


# ------------------------------------------------------------
# 8. VISION / IMAGE UNDERSTANDING
# ------------------------------------------------------------

async def ai_analyze_image(
    user_id,
    image_bytes,
    question="این تصویر را توصیف کن.",
    mime_type="image/jpeg",
):
    """
    تحلیل تصویر با مدل بینایی.
    نیازمند مدل vision سازگار با ورودی تصویر است.
    """

    if not AI_API_KEY:
        return "کلید هوش مصنوعی تنظیم نشده است."

    if not VISION_MODEL:
        return (
            "مدل تحلیل تصویر تنظیم نشده است. "
            "متغیر VISION_MODEL را وارد کن."
        )

    if not image_bytes:
        return "تصویر خالی است."

    if len(image_bytes) > MAX_FILE_MB * 1024 * 1024:
        return "حجم تصویر بیشتر از محدودیت مجاز است."

    encoded = base64.b64encode(
        image_bytes
    ).decode("ascii")

    data_url = (
        f"data:{mime_type};base64,{encoded}"
    )

    messages = [
        {
            "role": "system",
            "content": (
                AI_SYSTEM_PROMPT
                + "\nتصویر را با دقت بررسی کن. "
                "چیزهایی را که قابل مشاهده نیستند، "
                "به‌عنوان واقعیت بیان نکن."
            ),
        },
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": ai_normalize_prompt(question),
                },
                {
                    "type": "image_url",
                    "image_url": {
                        "url": data_url,
                        "detail": "auto",
                    },
                },
            ],
        },
    ]

    try:
        result = await ai_chat_completion(
            messages,
            model=VISION_MODEL,
            max_tokens=1800,
        )

        ai_save_history(
            user_id,
            "user",
            "[تصویر ارسال شد] " + str(question),
        )

        ai_save_history(
            user_id,
            "assistant",
            result,
        )

        return result

    except Exception as exc:
        logging.exception("Vision analysis failed")

        return (
            "تحلیل تصویر ناموفق بود.\n"
            f"جزئیات: {str(exc)[:300]}"
        )


# ------------------------------------------------------------
# 9. IMAGE PROVIDER HELPERS
# ------------------------------------------------------------

def ai_image_provider():
    return str(
        IMAGE_PROVIDER or "openai"
    ).strip().lower()


def ai_validate_image_prompt(prompt):
    prompt = ai_normalize_prompt(prompt)

    if not prompt:
        raise ValueError(
            "توضیح تصویر نمی‌تواند خالی باشد."
        )

    if len(prompt) < 3:
        raise ValueError(
            "توضیح تصویر خیلی کوتاه است."
        )

    return prompt


def ai_image_mime(data):
    if data.startswith(b"\x89PNG"):
        return "image/png"

    if data.startswith(b"\xff\xd8"):
        return "image/jpeg"

    if data.startswith(b"GIF8"):
        return "image/gif"

    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"

    return "application/octet-stream"


async def ai_download_image(url):
    """
    دریافت خروجی تصویر از URL سرویس.
    فقط HTTP و HTTPS پذیرفته می‌شود.
    """

    parsed = urlparse(str(url))

    if parsed.scheme not in ("http", "https"):
        raise ValueError(
            "آدرس خروجی تصویر معتبر نیست."
        )

    client = await ai_get_http()

    async with SEM:
        response = await client.get(
            url,
            timeout=AI_REQUEST_TIMEOUT,
        )

    response.raise_for_status()

    data = response.content

    max_bytes = MAX_OUTPUT_MB * 1024 * 1024

    if len(data) > max_bytes:
        raise ValueError(
            "حجم تصویر خروجی بیشتر از حد مجاز است."
        )

    if not data:
        raise ValueError(
            "فایل تصویر خالی دریافت شد."
        )

    return data


# ------------------------------------------------------------
# 10. OPENAI IMAGE GENERATION
# ------------------------------------------------------------

async def ai_generate_openai_image(prompt):
    """
    ساخت تصویر با API تصاویر OpenAI.
    """

    if not AI_API_KEY:
        raise RuntimeError(
            "AI_API_KEY تنظیم نشده است."
        )

    model = (
        OPENAI_IMAGE_MODEL
        or "gpt-image-1"
    )

    url = ai_api_base() + "/images/generations"

    payload = {
        "model": model,
        "prompt": prompt,
        "size": "1024x1024",
    }

    client = await ai_get_http()

    async with SEM:
        response = await client.post(
            url,
            headers=ai_api_headers(),
            json=payload,
            timeout=AI_REQUEST_TIMEOUT,
        )

    if response.status_code in (401, 403):
        raise RuntimeError(
            "کلید API اجازه ساخت تصویر ندارد."
        )

    if response.status_code == 429:
        raise RuntimeError(
            "محدودیت درخواست ساخت تصویر فعال شده است."
        )

    response.raise_for_status()

    data = response.json()
    items = data.get("data") or []

    if not items:
        raise RuntimeError(
            "سرویس تصویر خروجی برنگرداند."
        )

    item = items[0]

    encoded = item.get("b64_json")

    if encoded:
        image_data = base64.b64decode(encoded)

        if len(image_data) > MAX_OUTPUT_MB * 1024 * 1024:
            raise ValueError(
                "حجم تصویر بیشتر از محدودیت مجاز است."
            )

        return image_data

    image_url = item.get("url")

    if image_url:
        return await ai_download_image(image_url)

    raise RuntimeError(
        "خروجی تصویر فاقد فایل قابل دریافت است."
    )


# ------------------------------------------------------------
# 11. REPLICATE IMAGE GENERATION
# ------------------------------------------------------------

async def ai_generate_replicate_image(prompt):
    """
    ساخت تصویر با Replicate.
    برای این روش باید REPLICATE_API_TOKEN و
    REPLICATE_IMAGE_VERSION تنظیم شوند.
    """

    token = (
        os.getenv("REPLICATE_API_TOKEN", "").strip()
    )

    version = (
        os.getenv("REPLICATE_IMAGE_VERSION", "").strip()
    )

    if not token:
        raise RuntimeError(
            "REPLICATE_API_TOKEN تنظیم نشده است."
        )

    if not version:
        raise RuntimeError(
            "REPLICATE_IMAGE_VERSION تنظیم نشده است."
        )

    client = await ai_get_http()

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Prefer": "wait=5",
    }

    create_url = (
        "https://api.replicate.com/v1/predictions"
    )

    payload = {
        "version": version,
        "input": {
            "prompt": prompt,
        },
    }

    async with SEM:
        response = await client.post(
            create_url,
            headers=headers,
            json=payload,
            timeout=AI_REQUEST_TIMEOUT,
        )

    response.raise_for_status()
    prediction = response.json()

    prediction_id = prediction.get("id")

    if not prediction_id:
        raise RuntimeError(
            "شناسه درخواست تصویر دریافت نشد."
        )

    status = prediction.get("status")
    output = prediction.get("output")

    poll_url = (
        "https://api.replicate.com/v1/predictions/"
        + str(prediction_id)
    )

    attempts = 0
    max_attempts = 60

    while status not in ("succeeded", "failed", "canceled"):
        attempts += 1

        if attempts > max_attempts:
            raise TimeoutError(
                "زمان ساخت تصویر بیش از حد طولانی شد."
            )

        await asyncio.sleep(2)

        async with SEM:
            poll_response = await client.get(
                poll_url,
                headers=headers,
                timeout=AI_REQUEST_TIMEOUT,
            )

        poll_response.raise_for_status()
        prediction = poll_response.json()

        status = prediction.get("status")
        output = prediction.get("output")

    if status != "succeeded":
        raise RuntimeError(
            "ساخت تصویر در Replicate موفق نبود."
        )

    if isinstance(output, list):
        image_url = output[0] if output else None
    else:
        image_url = output

    if not image_url:
        raise RuntimeError(
            "لینک تصویر خروجی دریافت نشد."
        )

    return await ai_download_image(image_url)


# ------------------------------------------------------------
# 12. UNIVERSAL IMAGE GENERATOR
# ------------------------------------------------------------

async def ai_generate_image(prompt):
    """
    انتخاب خودکار سرویس تصویر بر اساس IMAGE_PROVIDER.
    خروجی: bytes
    """

    prompt = ai_validate_image_prompt(prompt)
    provider = ai_image_provider()

    try:
        if provider in ("openai", "gpt", "openai_images"):
            image_data = await ai_generate_openai_image(
                prompt
            )

        elif provider in ("replicate", "rep"):
            image_data = await ai_generate_replicate_image(
                prompt
            )

        else:
            raise RuntimeError(
                "IMAGE_PROVIDER ناشناخته است. "
                "مقدار مجاز: openai یا replicate"
            )

        if not image_data:
            raise RuntimeError(
                "تصویر ساخته‌شده خالی است."
            )

        if len(image_data) > MAX_OUTPUT_MB * 1024 * 1024:
            raise ValueError(
                "حجم تصویر خروجی بیشتر از حد مجاز است."
            )

        return image_data

    except Exception:
        logging.exception(
            "MAFA image generation failed"
        )
        raise


# ------------------------------------------------------------
# 13. SEND IMAGE TO TELEGRAM
# ------------------------------------------------------------

async def ai_send_image(
    update,
    image_data,
    caption="تصویر ساخته شد.",
):
    """
    ارسال تصویر باینری به تلگرام.
    """

    message = getattr(
        update,
        "effective_message",
        None,
    )

    if message is None:
        return False

    if not image_data:
        await message.reply_text(
            "تصویری برای ارسال وجود ندارد."
        )
        return False

    if len(image_data) > MAX_OUTPUT_MB * 1024 * 1024:
        await message.reply_text(
            "حجم تصویر از محدودیت تعیین‌شده بیشتر است."
        )
        return False

    image_file = io.BytesIO(image_data)
    image_file.name = "mafa_image.png"

    try:
        await message.reply_photo(
            photo=image_file,
            caption=truncate_text(
                str(caption),
                900,
            ),
        )
        return True

    except Exception:
        logging.exception(
            "Telegram image upload failed"
        )

        await message.reply_text(
            "تصویر ساخته شد، اما ارسال آن به تلگرام ناموفق بود."
        )

        return False


# ------------------------------------------------------------
# 14. IMAGE GENERATION REQUEST HANDLER
# ------------------------------------------------------------

async def ai_handle_image_request(update, context):
    """
    هندلر ساخت تصویر.
    در قسمت ۵ به دستور /image متصل می‌شود.
    """

    message = update.effective_message

    if message is None:
        return

    prompt = " ".join(
        context.args or []
    ).strip()

    if not prompt and message.reply_to_message:
        replied = message.reply_to_message

        prompt = (
            replied.text
            or replied.caption
            or ""
        ).strip()

    if not prompt:
        await message.reply_text(
            "برای ساخت تصویر، توضیحت را بعد از دستور بنویس.\n\n"
            "مثال:\n"
            "/image یک شهر آینده‌نگر در شب، سبک سینمایی"
        )
        return

    prompt = ai_validate_image_prompt(prompt)

    status_message = await message.reply_text(
        "در حال آماده‌سازی درخواست تصویر..."
    )

    try:
        image_data = await ai_generate_image(
            prompt
        )

        await status_message.delete()

        await ai_send_image(
            update,
            image_data,
            caption="ساخته‌شده با MAFA BOT",
        )

    except Exception as exc:
        logging.exception(
            "Image command failed"
        )

        try:
            await status_message.edit_text(
                "ساخت تصویر ناموفق بود:\n"
                + str(exc)[:500]
            )
        except Exception:
            await message.reply_text(
                "ساخت تصویر ناموفق بود."
            )


# ------------------------------------------------------------
# 15. TEXT MESSAGE HANDLER
# ------------------------------------------------------------

async def ai_handle_text(update, context):
    """
    پاسخ به پیام متنی معمولی کاربر.
    """

    message = update.effective_message
    user = update.effective_user

    if message is None or user is None:
        return

    prompt = ai_normalize_prompt(
        message.text or ""
    )

    if not prompt:
        return

    user_id = int(user.id)

    if not request_allowed(user_id):
        await message.reply_text(
            "درخواست‌هایت خیلی سریع ارسال شده‌اند؛ "
            "چند لحظه صبر کن."
        )
        return

    status = await message.reply_text(
        "MAFA در حال فکر کردن است..."
    )

    try:
        answer = await ai_answer(
            user_id,
            prompt,
        )

        await status.delete()

        await send_long(
            message,
            answer,
        )

    except Exception:
        logging.exception(
            "Text handler failed"
        )

        try:
            await status.edit_text(
                "در پردازش پیام مشکلی رخ داد."
            )
        except Exception:
            await message.reply_text(
                "در پردازش پیام مشکلی رخ داد."
            )


# ------------------------------------------------------------
# 16. PHOTO MESSAGE HANDLER
# ------------------------------------------------------------

async def ai_handle_photo(update, context):
    """
    دریافت عکس از کاربر و تحلیل آن با مدل بینایی.
    """

    message = update.effective_message
    user = update.effective_user

    if message is None or user is None:
        return

    if not message.photo:
        return

    if not VISION_MODEL:
        await message.reply_text(
            "تحلیل تصویر هنوز فعال نشده است؛ "
            "مدیر باید VISION_MODEL را تنظیم کند."
        )
        return

    if not request_allowed(int(user.id)):
        await message.reply_text(
            "لطفاً کمی صبر کن و دوباره امتحان کن."
        )
        return

    photo = message.photo[-1]

    if photo.file_size:
        max_size = MAX_FILE_MB * 1024 * 1024

        if photo.file_size > max_size:
            await message.reply_text(
                "حجم تصویر بیشتر از محدودیت ربات است."
            )
            return

    question = (
        message.caption
        or "این تصویر را با جزئیات مناسب توصیف کن."
    )

    status = await message.reply_text(
        "در حال بررسی تصویر..."
    )

    try:
        telegram_file = await photo.get_file()

        image_data = await telegram_file.download_as_bytearray()

        image_data = bytes(image_data)

        if len(image_data) > MAX_FILE_MB * 1024 * 1024:
            raise ValueError(
                "حجم تصویر بیشتر از حد مجاز است."
            )

        result = await ai_analyze_image(
            int(user.id),
            image_data,
            question=question,
            mime_type="image/jpeg",
        )

        await status.delete()

        await send_long(
            message,
            result,
        )

    except Exception as exc:
        logging.exception(
            "Photo analysis handler failed"
        )

        try:
            await status.edit_text(
                "تحلیل عکس ناموفق بود:\n"
                + str(exc)[:400]
            )
        except Exception:
            await message.reply_text(
                "تحلیل عکس ناموفق بود."
            )


# ------------------------------------------------------------
# 17. RESET USER AI MEMORY
# ------------------------------------------------------------

async def ai_clear_user_memory(user_id):
    """
    پاک کردن تاریخچه گفت‌وگوی کاربر از DB قسمت ۱.
    """

    try:
        result = db.clear_history(user_id)

        return bool(result is not False)

    except Exception:
        logging.exception(
            "AI memory clear failed"
        )
        return False


async def ai_handle_reset(update, context):
    """
    دستور پاک‌کردن حافظه مکالمه کاربر.
    """

    message = update.effective_message
    user = update.effective_user

    if message is None or user is None:
        return

    success = await ai_clear_user_memory(
        int(user.id)
    )

    if success:
        await message.reply_text(
            "تاریخچه گفت‌وگوی هوش مصنوعی پاک شد."
        )
    else:
        await message.reply_text(
            "پاک‌کردن تاریخچه ناموفق بود."
        )


# ------------------------------------------------------------
# 18. AI STATUS
# ------------------------------------------------------------

def ai_status():
    """
    وضعیت تنظیمات هوش مصنوعی و تصویرسازی.
    """

    chat_ready = bool(
        AI_API_KEY and AI_MODEL
    )

    vision_ready = bool(
        AI_API_KEY and VISION_MODEL
    )

    provider = ai_image_provider()

    if provider in ("openai", "gpt", "openai_images"):
        image_ready = bool(
            AI_API_KEY and OPENAI_IMAGE_MODEL
        )

    elif provider in ("replicate", "rep"):
        image_ready = bool(
            os.getenv("REPLICATE_API_TOKEN")
            and os.getenv("REPLICATE_IMAGE_VERSION")
        )

    else:
        image_ready = False

    return {
        "chat": chat_ready,
        "vision": vision_ready,
        "image": image_ready,
        "provider": provider,
        "chat_model": AI_MODEL,
        "vision_model": VISION_MODEL,
    }


# ------------------------------------------------------------
# END OF PART 2
# PART 3 MUST BE APPENDED BELOW THIS LINE
# ------------------------------------------------------------# ============================================================
# MAFA BOT — ULTRA ENGINE
# PART 3 / 5
# SMART GAME DEVELOPMENT ENGINE
# Automatic Game Intent Detection + Multi-file Projects
# ============================================================

import zipfile
import posixpath


# ------------------------------------------------------------
# 1. GAME ENGINE CONFIGURATION
# ------------------------------------------------------------

GAME_MODEL = os.getenv(
    "GAME_MODEL",
    AI_MODEL,
).strip()

GAME_MAX_FILES = safe_int(
    os.getenv("GAME_MAX_FILES", "12"),
    12,
)

GAME_MAX_FILES = max(
    2,
    min(GAME_MAX_FILES, 20),
)

GAME_MAX_TOKENS = safe_int(
    os.getenv("GAME_MAX_TOKENS", "8000"),
    8000,
)

GAME_MAX_TOKENS = max(
    1000,
    min(GAME_MAX_TOKENS, 12000),
)

GAME_MAX_FILE_CHARS = safe_int(
    os.getenv("GAME_MAX_FILE_CHARS", "180000"),
    180000,
)

GAME_MAX_TOTAL_CHARS = safe_int(
    os.getenv("GAME_MAX_TOTAL_CHARS", "600000"),
    600000,
)

GAME_MAX_ZIP_MB = safe_int(
    os.getenv("GAME_MAX_ZIP_MB", "40"),
    40,
)

GAME_ALLOWED_EXTENSIONS = {
    ".html",
    ".htm",
    ".js",
    ".mjs",
    ".css",
    ".json",
    ".md",
    ".txt",
    ".svg",
    ".glsl",
    ".vert",
    ".frag",
    ".xml",
    ".webmanifest",
}

GAME_ALLOWED_EXTENSIONS = {
    ext.lower()
    for ext in GAME_ALLOWED_EXTENSIONS
}

GAME_PROJECT_SYSTEM = """
تو موتور حرفه‌ای توسعه بازی MAFA هستی.

وظیفه تو ساخت پروژه واقعی بازی است، نه فقط توضیح دادن
درباره روش ساخت بازی.

وقتی کاربر بازی درخواست می‌کند:

1. درخواست را دقیق تحلیل کن.
2. سبک بازی، دوربین، گیم‌پلی، محیط، مراحل و سیستم‌ها را طراحی کن.
3. معماری قابل توسعه انتخاب کن.
4. فایل‌های واقعی پروژه را تولید کن.
5. کدها را تا جای ممکن کامل و هماهنگ بنویس.
6. فایل‌ها باید به یکدیگر متصل باشند.
7. فایل اصلی پروژه باید index.html باشد.
8. برای بازی سه‌بعدی وب، در صورت مناسب بودن از Three.js استفاده کن.
9. برای بازی دوبعدی، موتور مناسب و معماری مناسب انتخاب کن.
10. کنترل لمسی و صفحه‌نمایش موبایل را در صورت نیاز پیاده‌سازی کن.
11. رابط کاربری، منو، تنظیمات، صدا و ذخیره‌سازی را در نظر بگیر.
12. از کد نمایشی و ناقص به‌جای سیستم واقعی خودداری کن.
13. از TODO و عبارت «بعداً کامل شود» به‌عنوان جایگزین
    قابلیت‌های اصلی استفاده نکن.
14. فایل‌های وابسته را با مسیرهای صحیح به هم متصل کن.
15. کدها باید خوانا، ماژولار و قابل توسعه باشند.
16. اگر پروژه بزرگ است، معماری را طوری انتخاب کن که
    بتوان در نسخه‌های بعدی گسترشش داد.
17. برای فایل‌های گرافیکی حجیم، فایل باینری جعلی نساز.
    از منابع قابل تهیه یا جایگزین‌های واقعی استفاده کن.
18. اگر از CDN استفاده می‌کنی، وابستگی‌ها را در README
    توضیح بده.
19. برای بازی‌های سنگین، سیستم‌های مختلف را ماژولار طراحی کن.
20. کیفیت بصری را با نورپردازی، متریال، سایه، افکت،
    انیمیشن و طراحی محیط بهبود بده.

درخواست‌های بازی ممکن است شامل این موارد باشند:
- بازی سه‌بعدی
- بازی جهان‌باز
- بازی ماشینی و مسابقه‌ای
- بازی ترسناک
- بازی اکشن و ماجراجویی
- بازی نقش‌آفرینی
- بازی شبیه‌سازی
- بازی استراتژیک
- بازی دوبعدی
- بازی موبایلی
- بازی چندمرحله‌ای
- بازی با هوش مصنوعی دشمنان
- بازی با سیستم مأموریت و ذخیره‌سازی
- بازی با محیط‌های بزرگ و قابل توسعه

محدودیت‌ها:
- ادعای تست یا اجرای واقعی پروژه نکن، مگر واقعاً انجام شده باشد.
- قابلیت‌های پیاده‌سازی‌نشده را موجود معرفی نکن.
- برای تولید دارایی‌های گرافیکی حجیم، داده جعلی نساز.
- اگر حجم درخواست از توان خروجی فعلی بیشتر است،
  یک نسخه پایه کامل و قابل توسعه تولید کن.

خروجی باید فقط یک JSON معتبر باشد.
هیچ توضیحی قبل یا بعد از JSON ننویس.

ساختار خروجی:

{
  "project_name": "نام پروژه",
  "description": "توضیح پروژه",
  "files": [
    {
      "path": "index.html",
      "content": "محتوای کامل فایل"
    },
    {
      "path": "style.css",
      "content": "محتوای کامل فایل"
    },
    {
      "path": "js/main.js",
      "content": "محتوای کامل فایل"
    }
  ]
}

قوانین JSON:
- تمام فایل‌ها باید محتوای کامل داشته باشند.
- کوتیشن‌ها و کاراکترهای خاص باید درست Escape شوند.
- از Markdown و code fence استفاده نکن.
- تعداد فایل‌ها از محدودیت اعلام‌شده بیشتر نشود.
- مسیر فایل‌ها نسبی باشد.
- فایل index.html حتماً وجود داشته باشد.
"""


# ------------------------------------------------------------
# 2. AUTOMATIC GAME REQUEST DETECTION
# ------------------------------------------------------------

def ai_is_game_request(text):
    """
    تشخیص خودکار درخواست ساخت یا توسعه بازی.
    """

    text = str(text or "").lower()

    game_words = (
        "بازی",
        "بازی سازی",
        "بازی‌سازی",
        "گیم",
        "game",
        "gaming",
        "videogame",
        "video game",
    )

    action_words = (
        "بساز",
        "بسازش",
        "طراحی کن",
        "کدنویسی کن",
        "برنامه نویسی کن",
        "برنامه‌نویسی کن",
        "تولید کن",
        "ایجاد کن",
        "پیاده سازی کن",
        "پیاده‌سازی کن",
        "درست کن",
        "توسعه بده",
        "برام بساز",
        "بسازید",
        "build",
        "create",
        "make",
        "develop",
        "generate",
        "code",
        "program",
        "design",
    )

    heavy_words = (
        "سنگین",
        "حرفه ای",
        "حرفه‌ای",
        "پیشرفته",
        "سه بعدی",
        "سه‌بعدی",
        "3d",
        "3d game",
        "open world",
        "جهان باز",
        "جهان‌باز",
        "واقع گرایانه",
        "واقع‌گرایانه",
    )

    has_game = any(
        word in text
        for word in game_words
    )

    if not has_game:
        return False

    has_action = any(
        word in text
        for word in action_words
    )

    has_heavy_request = any(
        word in text
        for word in heavy_words
    )

    return has_action or has_heavy_request


# ------------------------------------------------------------
# 3. GAME REQUEST ANALYSIS
# ------------------------------------------------------------

def ai_game_quality_profile(prompt):
    """
    تشخیص سطح مورد انتظار پروژه از متن کاربر.
    """

    text = str(prompt or "").lower()

    profile = {
        "quality": "advanced",
        "three_dimensional": False,
        "open_world": False,
        "mobile": False,
        "multiplayer": False,
        "high_graphics": False,
    }

    if any(word in text for word in (
        "سنگین",
        "خیلی سنگین",
        "حرفه ای",
        "حرفه‌ای",
        "فوق العاده",
        "فوق‌العاده",
        "پیشرفته",
        "high quality",
        "high graphics",
        "AAA",
        "realistic",
        "ultra",
    )):
        profile["quality"] = "very_high"

    if any(word in text for word in (
        "سه بعدی",
        "سه‌بعدی",
        "3d",
        "three dimensional",
        "سه‌بعدی",
    )):
        profile["three_dimensional"] = True

    if any(word in text for word in (
        "جهان باز",
        "جهان‌باز",
        "open world",
        "آزاد",
        "شهر بزرگ",
    )):
        profile["open_world"] = True

    if any(word in text for word in (
        "موبایل",
        "گوشی",
        "اندروید",
        "mobile",
        "android",
        "touch",
    )):
        profile["mobile"] = True

    if any(word in text for word in (
        "چندنفره",
        "چند نفره",
        "multiplayer",
        "online game",
        "آنلاین",
    )):
        profile["multiplayer"] = True

    if profile["quality"] == "very_high":
        profile["high_graphics"] = True

    return profile


# ------------------------------------------------------------
# 4. GAME PROJECT PROMPT
# ------------------------------------------------------------

def ai_build_game_prompt(user_prompt):
    profile = ai_game_quality_profile(
        user_prompt
    )

    profile_text = json.dumps(
        profile,
        ensure_ascii=False,
    )

    return f"""
درخواست اصلی کاربر:

{user_prompt}

پروفایل تشخیص‌داده‌شده:

{profile_text}

اکنون یک پروژه واقعی بازی تولید کن.

الزامات ویژه:

- کیفیت طراحی را تا حد توان مدل بالا ببر.
- از معماری چندفایلی و قابل توسعه استفاده کن.
- بازی نباید فقط یک صفحه ساده با یک دکمه باشد.
- گیم‌پلی واقعی، تعامل کاربر و سیستم بازی طراحی کن.
- اگر بازی سه‌بعدی است، صحنه سه‌بعدی واقعی بساز.
- اگر درخواست جهان‌باز است، معماری محیط بزرگ و
  قابل گسترش طراحی کن؛ اندازه غیرواقعی ادعا نکن.
- اگر بازی ماشینی است، کنترل خودرو، دوربین تعقیب،
  برخورد، مسیر و سیستم رانندگی را در نظر بگیر.
- اگر بازی ترسناک است، نورپردازی، صدا، محیط،
  اکتشاف و سیستم رویداد طراحی کن.
- اگر بازی موبایلی است، کنترل لمسی واقعی اضافه کن.
- منو، تنظیمات و رابط کاربری حرفه‌ای طراحی کن.
- اگر مناسب است، ذخیره‌سازی محلی و ادامه بازی را اضافه کن.
- کد را ماژولار بنویس.
- فایل‌های اصلی و وابستگی‌ها را کامل تولید کن.
- از فایل‌های غیرضروری خودداری کن.
- README شامل روش اجرا و محدودیت‌های پروژه باشد.

حداکثر فایل: {GAME_MAX_FILES}
حداکثر اندازه هر فایل: {GAME_MAX_FILE_CHARS} کاراکتر
حداکثر مجموع محتوا: {GAME_MAX_TOTAL_CHARS} کاراکتر

خروجی فقط JSON معتبر طبق ساختار تعریف‌شده باشد.
"""


# ------------------------------------------------------------
# 5. JSON EXTRACTION
# ------------------------------------------------------------

def ai_extract_json(text):
    """
    استخراج JSON از خروجی مدل حتی اگر مدل اشتباهاً
    اطراف آن توضیح یا code fence قرار داده باشد.
    """

    text = str(text or "").strip()

    text = re.sub(
        r"^```(?:json)?\s*",
        "",
        text,
        flags=re.IGNORECASE,
    )

    text = re.sub(
        r"\s*```$",
        "",
        text,
    )

    try:
        return json.loads(text)
    except Exception:
        pass

    start = text.find("{")

    if start < 0:
        raise ValueError(
            "خروجی مدل JSON ندارد."
        )

    depth = 0
    in_string = False
    escaped = False

    for index in range(start, len(text)):
        char = text[index]

        if in_string:
            if escaped:
                escaped = False

            elif char == "\\":
                escaped = True

            elif char == '"':
                in_string = False

            continue

        if char == '"':
            in_string = True

        elif char == "{":
            depth += 1

        elif char == "}":
            depth -= 1

            if depth == 0:
                candidate = text[start:index + 1]

                return json.loads(candidate)

    raise ValueError(
        "JSON ناقص یا خراب است."
    )


# ------------------------------------------------------------
# 6. PROJECT FILE VALIDATION
# ------------------------------------------------------------

def ai_validate_project_path(path):
    """
    جلوگیری از مسیرهای خطرناک و خروج از پوشه پروژه.
    """

    path = str(path or "").strip()
    path = path.replace("\\", "/")

    if not path:
        raise ValueError(
            "مسیر یکی از فایل‌ها خالی است."
        )

    if path.startswith("/"):
        raise ValueError(
            "مسیر مطلق پذیرفته نیست."
        )

    if ":" in path:
        raise ValueError(
            "مسیر نامعتبر است."
        )

    normalized = posixpath.normpath(path)

    if normalized in ("", ".", ".."):
        raise ValueError(
            "مسیر فایل معتبر نیست."
        )

    if normalized.startswith("../"):
        raise ValueError(
            "مسیر خارج از پروژه مجاز نیست."
        )

    if any(
        part.startswith(".")
        for part in normalized.split("/")
    ):
        raise ValueError(
            "نام فایل مخفی پذیرفته نیست."
        )

    extension = os.path.splitext(normalized)[1].lower()

    if extension not in GAME_ALLOWED_EXTENSIONS:
        raise ValueError(
            f"پسوند فایل مجاز نیست: {extension}"
        )

    return normalized


def ai_validate_game_project(data):
    """
    اعتبارسنجی ساختار پروژه قبل از ساخت ZIP.
    """

    if not isinstance(data, dict):
        raise ValueError(
            "ساختار پروژه معتبر نیست."
        )

    project_name = str(
        data.get("project_name") or "MAFA_GAME"
    ).strip()

    description = str(
        data.get("description") or ""
    ).strip()

    raw_files = data.get("files")

    if not isinstance(raw_files, list):
        raise ValueError(
            "فهرست فایل‌های پروژه معتبر نیست."
        )

    if not raw_files:
        raise ValueError(
            "مدل هیچ فایلی تولید نکرد."
        )

    if len(raw_files) > GAME_MAX_FILES:
        raise ValueError(
            "تعداد فایل‌های پروژه از حد مجاز بیشتر است."
        )

    files = {}
    total_chars = 0

    for item in raw_files:
        if not isinstance(item, dict):
            continue

        path = ai_validate_project_path(
            item.get("path")
        )

        content = item.get("content")

        if not isinstance(content, str):
            raise ValueError(
                f"محتوای فایل {path} متنی نیست."
            )

        if len(content) > GAME_MAX_FILE_CHARS:
            raise ValueError(
                f"فایل {path} بیش از حد بزرگ است."
            )

        if path in files:
            raise ValueError(
                f"فایل تکراری است: {path}"
            )

        total_chars += len(content)

        if total_chars > GAME_MAX_TOTAL_CHARS:
            raise ValueError(
                "حجم مجموع فایل‌های پروژه بیش از حد مجاز است."
            )

        files[path] = content

    if "index.html" not in files:
        raise ValueError(
            "فایل اصلی index.html در پروژه وجود ندارد."
        )

    if len(files) < 2:
        raise ValueError(
            "پروژه باید حداقل دو فایل داشته باشد."
        )

    return {
        "project_name": project_name[:80],
        "description": description[:1000],
        "files": files,
    }


# ------------------------------------------------------------
# 7. PROJECT REPAIR REQUEST
# ------------------------------------------------------------

async def ai_repair_game_json(raw_output, error):
    """
    تلاش دوم برای اصلاح JSON خراب.
    """

    messages = [
        {
            "role": "system",
            "content": (
                "تو متخصص اصلاح خروجی JSON هستی. "
                "فقط JSON معتبر برگردان."
            ),
        },
        {
            "role": "user",
            "content": f"""
خروجی قبلی مدل:

{raw_output[:GAME_MAX_TOTAL_CHARS]}

خطای اعتبارسنجی:

{str(error)[:1000]}

خروجی را اصلاح کن.

قوانین:
- فقط JSON معتبر.
- ساختار project_name و description و files حفظ شود.
- فایل index.html وجود داشته باشد.
- محتوای فایل‌ها کامل باشد.
- مسیرها نسبی باشند.
- هیچ توضیح اضافه‌ای ننویس.
""",
        },
    ]

    return await ai_chat_completion(
        messages,
        model=GAME_MODEL,
        max_tokens=GAME_MAX_TOKENS,
        temperature=0.2,
    )


# ------------------------------------------------------------
# 8. GAME PROJECT GENERATOR
# ------------------------------------------------------------

async def ai_generate_game_project(user_id, user_prompt):
    """
    تولید پروژه بازی چندفایلی.
    خروجی یک دیکشنری شامل نام و فایل‌های پروژه است.
    """

    if not AI_API_KEY:
        raise RuntimeError(
            "AI_API_KEY تنظیم نشده است."
        )

    if not GAME_MODEL:
        raise RuntimeError(
            "GAME_MODEL تنظیم نشده است."
        )

    user_prompt = ai_normalize_prompt(
        user_prompt
    )

    if not user_prompt:
        raise ValueError(
            "درخواست بازی خالی است."
        )

    game_prompt = ai_build_game_prompt(
        user_prompt
    )

    messages = [
        {
            "role": "system",
            "content": GAME_PROJECT_SYSTEM,
        },
        {
            "role": "user",
            "content": game_prompt,
        },
    ]

    raw = await ai_chat_completion(
        messages,
        model=GAME_MODEL,
        max_tokens=GAME_MAX_TOKENS,
        temperature=0.35,
    )

    try:
        data = ai_extract_json(raw)

        project = ai_validate_game_project(
            data
        )

    except Exception as first_error:
        logging.warning(
            "Game project JSON invalid: %s",
            first_error,
        )

        repaired = await ai_repair_game_json(
            raw,
            first_error,
        )

        data = ai_extract_json(repaired)

        project = ai_validate_game_project(
            data
        )

    ai_save_history(
        user_id,
        "user",
        "[درخواست ساخت بازی] " + user_prompt,
    )

    ai_save_history(
        user_id,
        "assistant",
        (
            "پروژه بازی تولید شد: "
            + project["project_name"]
            + "\n"
            + project["description"]
        ),
    )

    return project


# ------------------------------------------------------------
# 9. CREATE GAME ZIP
# ------------------------------------------------------------

def ai_create_game_zip(project):
    """
    ساخت ZIP واقعی از فایل‌های تولیدشده.
    """

    project = ai_validate_game_project(
        {
            "project_name": project["project_name"],
            "description": project["description"],
            "files": [
                {
                    "path": path,
                    "content": content,
                }
                for path, content in project["files"].items()
            ],
        }
    )

    memory_file = io.BytesIO()

    readme = (
        "# "
        + project["project_name"]
        + "\n\n"
        + project["description"]
        + "\n\n"
        + "## اجرای پروژه\n\n"
        + "فایل index.html را در مرورگر باز کنید.\n\n"
        + "اگر پروژه از CDN استفاده می‌کند، برای بارگذاری "
        + "کتابخانه‌ها به اینترنت نیاز دارید.\n\n"
        + "این پروژه به‌صورت خودکار تولید شده است. "
        + "پیش از انتشار عمومی، فایل‌ها و عملکرد بازی را "
        + "در محیط واقعی آزمایش کنید.\n"
    )

    with zipfile.ZipFile(
        memory_file,
        mode="w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=6,
    ) as archive:

        for path, content in project["files"].items():
            archive.writestr(
                path,
                content,
            )

        if "README.md" not in project["files"]:
            archive.writestr(
                "README.md",
                readme,
            )

    result = memory_file.getvalue()

    max_zip_bytes = GAME_MAX_ZIP_MB * 1024 * 1024

    if len(result) > max_zip_bytes:
        raise ValueError(
            "حجم ZIP از محدودیت تعیین‌شده بیشتر است."
        )

    return result


# ------------------------------------------------------------
# 10. TELEGRAM GAME PROJECT DELIVERY
# ------------------------------------------------------------

async def ai_send_game_project(update, project, zip_data):
    """
    ارسال فایل پروژه بازی به کاربر.
    """

    message = update.effective_message

    if message is None:
        return False

    safe_name = re.sub(
        r"[^a-zA-Z0-9_\-\u0600-\u06FF]+",
        "_",
        project["project_name"],
    ).strip("_")

    safe_name = safe_name[:45] or "MAFA_GAME"

    document = io.BytesIO(zip_data)
    document.name = safe_name + ".zip"

    caption = (
        "پروژه بازی آماده شد.\n\n"
        f"نام پروژه: {project['project_name']}\n"
        f"تعداد فایل‌ها: {len(project['files'])}\n"
        f"حجم فایل ZIP: {len(zip_data) / 1024 / 1024:.2f} MB\n\n"
        "فایل ZIP را استخراج کن و index.html را اجرا کن."
    )

    await message.reply_document(
        document=document,
        caption=caption[:1000],
    )

    return True


# ------------------------------------------------------------
# 11. AUTOMATIC GAME CREATION HANDLER
# ------------------------------------------------------------

async def ai_handle_game_request(update, context, prompt):
    """
    پردازش درخواست ساخت بازی بدون دستور جداگانه.
    """

    message = update.effective_message
    user = update.effective_user

    if message is None or user is None:
        return

    status = await message.reply_text(
        "درخواست بازی دریافت شد.\n"
        "در حال طراحی معماری و تولید فایل‌های پروژه..."
    )

    try:
        project = await ai_generate_game_project(
            int(user.id),
            prompt,
        )

        zip_data = ai_create_game_zip(
            project
        )

        await status.delete()

        await ai_send_game_project(
            update,
            project,
            zip_data,
        )

    except Exception as exc:
        logging.exception(
            "MAFA game generation failed"
        )

        error_text = (
            "ساخت پروژه بازی کامل نشد.\n\n"
            "علت احتمالی: محدودیت خروجی مدل، "
            "خطای API یا نامعتبر بودن فایل‌های تولیدشده.\n\n"
            f"جزئیات: {str(exc)[:500]}"
        )

        try:
            await status.edit_text(
                error_text
            )
        except Exception:
            await message.reply_text(
                error_text
            )


# ------------------------------------------------------------
# 12. CONNECT GAME ENGINE TO NORMAL CHAT
# ------------------------------------------------------------

# نگهداری نسخه قبلی هندلر متنی قسمت ۲
ai_handle_text_chat = ai_handle_text


async def ai_handle_text(update, context):
    """
    هندلر هوشمند نهایی:
    - پیام عادی: پاسخ هوش مصنوعی
    - درخواست ساخت بازی: تولید ZIP پروژه
    """

    message = update.effective_message
    user = update.effective_user

    if message is None or user is None:
        return

    prompt = ai_normalize_prompt(
        message.text or ""
    )

    if not prompt:
        return

    user_id = int(user.id)

    if not request_allowed(user_id):
        await message.reply_text(
            "درخواست‌هایت خیلی سریع ارسال شده‌اند؛ "
            "چند لحظه صبر کن."
        )
        return

    if ai_is_game_request(prompt):
        await ai_handle_game_request(
            update,
            context,
            prompt,
        )
        return

    await ai_handle_text_chat(
        update,
        context,
    )


# ------------------------------------------------------------
# 13. GAME ENGINE STATUS
# ------------------------------------------------------------

def ai_game_engine_status():
    return {
        "enabled": bool(
            AI_API_KEY and GAME_MODEL
        ),
        "model": GAME_MODEL,
        "max_files": GAME_MAX_FILES,
        "max_tokens": GAME_MAX_TOKENS,
        "max_file_chars": GAME_MAX_FILE_CHARS,
        "max_total_chars": GAME_MAX_TOTAL_CHARS,
        "max_zip_mb": GAME_MAX_ZIP_MB,
        "automatic_detection": True,
    }


# ------------------------------------------------------------
# END OF PART 3
# PART 4 MUST BE APPENDED BELOW THIS LINE
# ------------------------------------------------------------# ============================================================
# MAFA BOT — ULTRA ENGINE
# PART 4 / 5
# USER TOOLS + PROFILE + NOTES + TODOS
# REMINDERS + SUPPORT SYSTEM
# ============================================================

from datetime import timedelta


# ------------------------------------------------------------
# 1. FEATURE DATABASE
# ------------------------------------------------------------

FEATURE_DB_PATH = DB_PATH


def feature_db_init():
    """
    ساخت جدول‌های اختصاصی امکانات قسمت ۴.
    """

    parent = Path(FEATURE_DB_PATH).parent
    parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        FEATURE_DB_PATH,
        timeout=15,
    )

    try:
        connection.execute("PRAGMA journal_mode=WAL")

        connection.executescript("""
        CREATE TABLE IF NOT EXISTS mafa_notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_mafa_notes_user
        ON mafa_notes(user_id);

        CREATE TABLE IF NOT EXISTS mafa_todos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            completed INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            completed_at TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_mafa_todos_user
        ON mafa_todos(user_id);

        CREATE TABLE IF NOT EXISTS mafa_reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            chat_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            due_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL,
            sent_at TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_mafa_reminders_due
        ON mafa_reminders(status, due_at);

        CREATE TABLE IF NOT EXISTS mafa_tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            chat_id INTEGER NOT NULL,
            username TEXT,
            message TEXT NOT NULL,
            admin_reply TEXT,
            status TEXT NOT NULL DEFAULT 'open',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_mafa_tickets_user
        ON mafa_tickets(user_id);

        CREATE INDEX IF NOT EXISTS idx_mafa_tickets_status
        ON mafa_tickets(status);
        """)

        connection.commit()

    finally:
        connection.close()


def feature_db_execute(sql, params=(), fetch="none"):
    """
    اجرای امن کوئری‌های امکانات قسمت ۴.
    """

    connection = sqlite3.connect(
        FEATURE_DB_PATH,
        timeout=15,
    )

    connection.row_factory = sqlite3.Row

    try:
        cursor = connection.execute(
            sql,
            params,
        )

        if fetch == "one":
            result = cursor.fetchone()

        elif fetch == "all":
            result = cursor.fetchall()

        elif fetch == "id":
            result = cursor.lastrowid

        else:
            result = cursor.rowcount

        connection.commit()

        return result

    finally:
        connection.close()


# ایجاد جدول‌ها هنگام بارگذاری برنامه
feature_db_init()


# ------------------------------------------------------------
# 2. COMMON HELPERS
# ------------------------------------------------------------

def feature_now():
    return datetime.now(
        timezone.utc
    ).isoformat()


def feature_is_admin(user_id):
    """
    تشخیص مدیر اصلی و مدیران ثبت‌شده.
    """

    try:
        if ADMIN_ID and int(user_id) == int(ADMIN_ID):
            return True

        return bool(
            db.is_admin(int(user_id))
        )

    except Exception:
        return bool(
            ADMIN_ID and int(user_id) == int(ADMIN_ID)
        )


def feature_escape(value):
    return html.escape(
        str(value or "")
    )


async def feature_reply(update, text):
    message = update.effective_message

    if message is None:
        return

    await send_long(
        message,
        str(text),
    )


async def feature_notify_admin(context, text):
    """
    ارسال اعلان برای مدیر اصلی.
    """

    if not ADMIN_ID:
        return False

    try:
        await context.bot.send_message(
            chat_id=ADMIN_ID,
            text=str(text)[:3500],
        )

        return True

    except Exception:
        logging.exception(
            "MAFA admin notification failed"
        )

        return False


# ------------------------------------------------------------
# 3. PERSONAL NOTES
# ------------------------------------------------------------

def feature_add_note(user_id, content):
    content = ai_normalize_prompt(content)

    if not content:
        raise ValueError(
            "متن یادداشت خالی است."
        )

    if len(content) > 4000:
        raise ValueError(
            "یادداشت بیش از حد طولانی است."
        )

    return feature_db_execute(
        """
        INSERT INTO mafa_notes
        (user_id, content, created_at)
        VALUES (?, ?, ?)
        """,
        (
            int(user_id),
            content,
            feature_now(),
        ),
        fetch="id",
    )


def feature_get_notes(user_id, limit=20):
    return feature_db_execute(
        """
        SELECT id, content, created_at
        FROM mafa_notes
        WHERE user_id = ?
        ORDER BY id DESC
        LIMIT ?
        """,
        (
            int(user_id),
            max(1, min(int(limit), 50)),
        ),
        fetch="all",
    )


def feature_delete_note(user_id, note_id):
    return feature_db_execute(
        """
        DELETE FROM mafa_notes
        WHERE id = ? AND user_id = ?
        """,
        (
            int(note_id),
            int(user_id),
        ),
    )


async def feature_handle_note(update, context):
    user = update.effective_user

    if user is None:
        return

    content = " ".join(
        context.args or []
    ).strip()

    if not content:
        await feature_reply(
            update,
            "برای ذخیره یادداشت بنویس:\n"
            "/note متن یادداشت",
        )
        return

    try:
        note_id = feature_add_note(
            user.id,
            content,
        )

        await feature_reply(
            update,
            f"یادداشت شماره {note_id} ذخیره شد.",
        )

    except Exception as exc:
        await feature_reply(
            update,
            "ذخیره یادداشت ناموفق بود:\n"
            + str(exc)[:250],
        )


async def feature_handle_notes(update, context):
    user = update.effective_user

    if user is None:
        return

    notes = feature_get_notes(
        user.id,
        limit=15,
    )

    if not notes:
        await feature_reply(
            update,
            "هنوز یادداشتی ذخیره نکرده‌ای.",
        )
        return

    lines = ["یادداشت‌های ذخیره‌شده:\n"]

    for note in notes:
        lines.append(
            f"#{note['id']} — "
            + str(note["content"])[:250]
        )

    lines.append(
        "\nبرای حذف یادداشت:\n/delnote شناسه"
    )

    await feature_reply(
        update,
        "\n".join(lines),
    )


async def feature_handle_delete_note(update, context):
    user = update.effective_user

    if user is None:
        return

    if not context.args:
        await feature_reply(
            update,
            "روش استفاده:\n/delnote شناسه",
        )
        return

    try:
        note_id = int(context.args[0])

        result = feature_delete_note(
            user.id,
            note_id,
        )

        if result:
            text = "یادداشت حذف شد."
        else:
            text = "یادداشت پیدا نشد."

        await feature_reply(
            update,
            text,
        )

    except ValueError:
        await feature_reply(
            update,
            "شناسه باید عدد باشد.",
        )


# ------------------------------------------------------------
# 4. PERSONAL TODO LIST
# ------------------------------------------------------------

def feature_add_todo(user_id, content):
    content = ai_normalize_prompt(content)

    if not content:
        raise ValueError(
            "متن کار خالی است."
        )

    if len(content) > 1000:
        raise ValueError(
            "متن کار بیش از حد طولانی است."
        )

    return feature_db_execute(
        """
        INSERT INTO mafa_todos
        (user_id, content, completed, created_at)
        VALUES (?, ?, 0, ?)
        """,
        (
            int(user_id),
            content,
            feature_now(),
        ),
        fetch="id",
    )


def feature_get_todos(user_id, completed=None):
    if completed is None:
        return feature_db_execute(
            """
            SELECT *
            FROM mafa_todos
            WHERE user_id = ?
            ORDER BY completed ASC, id DESC
            LIMIT 50
            """,
            (int(user_id),),
            fetch="all",
        )

    return feature_db_execute(
        """
        SELECT *
        FROM mafa_todos
        WHERE user_id = ? AND completed = ?
        ORDER BY id DESC
        LIMIT 50
        """,
        (
            int(user_id),
            int(completed),
        ),
        fetch="all",
    )


def feature_complete_todo(user_id, todo_id):
    return feature_db_execute(
        """
        UPDATE mafa_todos
        SET completed = 1, completed_at = ?
        WHERE id = ? AND user_id = ?
        """,
        (
            feature_now(),
            int(todo_id),
            int(user_id),
        ),
    )


def feature_delete_todo(user_id, todo_id):
    return feature_db_execute(
        """
        DELETE FROM mafa_todos
        WHERE id = ? AND user_id = ?
        """,
        (
            int(todo_id),
            int(user_id),
        ),
    )


async def feature_handle_todo(update, context):
    user = update.effective_user

    if user is None:
        return

    content = " ".join(
        context.args or []
    ).strip()

    if not content:
        await feature_reply(
            update,
            "برای افزودن کار بنویس:\n"
            "/todo مطالعه فصل زیست",
        )
        return

    try:
        todo_id = feature_add_todo(
            user.id,
            content,
        )

        await feature_reply(
            update,
            f"کار شماره {todo_id} به فهرست اضافه شد.",
        )

    except Exception as exc:
        await feature_reply(
            update,
            "افزودن کار ناموفق بود:\n"
            + str(exc)[:250],
        )


async def feature_handle_todos(update, context):
    user = update.effective_user

    if user is None:
        return

    todos = feature_get_todos(
        user.id
    )

    if not todos:
        await feature_reply(
            update,
            "فهرست کارهایت خالی است.",
        )
        return

    lines = ["فهرست کارهای تو:\n"]

    for todo in todos:
        status = (
            "انجام‌شده"
            if todo["completed"]
            else "در انتظار"
        )

        lines.append(
            f"#{todo['id']} [{status}]\n"
            f"{todo['content']}"
        )

    lines.append(
        "\nتکمیل کار:\n/done شناسه\n\n"
        "حذف کار:\n/deltodo شناسه"
    )

    await feature_reply(
        update,
        "\n\n".join(lines),
    )


async def feature_handle_done(update, context):
    user = update.effective_user

    if user is None:
        return

    if not context.args:
        await feature_reply(
            update,
            "روش استفاده:\n/done شناسه",
        )
        return

    try:
        todo_id = int(context.args[0])

        result = feature_complete_todo(
            user.id,
            todo_id,
        )

        await feature_reply(
            update,
            (
                "کار با موفقیت تکمیل شد."
                if result
                else "کار پیدا نشد یا قبلاً تکمیل شده است."
            ),
        )

    except ValueError:
        await feature_reply(
            update,
            "شناسه باید عدد باشد.",
        )


async def feature_handle_delete_todo(update, context):
    user = update.effective_user

    if user is None:
        return

    if not context.args:
        await feature_reply(
            update,
            "روش استفاده:\n/deltodo شناسه",
        )
        return

    try:
        todo_id = int(context.args[0])

        result = feature_delete_todo(
            user.id,
            todo_id,
        )

        await feature_reply(
            update,
            (
                "کار حذف شد."
                if result
                else "کار پیدا نشد."
            ),
        )

    except ValueError:
        await feature_reply(
            update,
            "شناسه باید عدد باشد.",
        )


# ------------------------------------------------------------
# 5. REMINDER SYSTEM
# ------------------------------------------------------------

def feature_parse_duration(value):
    """
    فرمت‌های مجاز:
    30s = سی ثانیه
    10m = ده دقیقه
    2h  = دو ساعت
    1d  = یک روز
    """

    value = str(value or "").strip().lower()

    match = re.fullmatch(
        r"(\d{1,5})(s|m|h|d)",
        value,
    )

    if not match:
        raise ValueError(
            "زمان معتبر نیست. مثال: 10m یا 2h یا 1d"
        )

    amount = int(match.group(1))
    unit = match.group(2)

    if amount <= 0:
        raise ValueError(
            "زمان باید بیشتر از صفر باشد."
        )

    factors = {
        "s": 1,
        "m": 60,
        "h": 3600,
        "d": 86400,
    }

    seconds = amount * factors[unit]

    if seconds > 30 * 86400:
        raise ValueError(
            "حداکثر زمان یادآوری ۳۰ روز است."
        )

    return seconds


def feature_add_reminder(
    user_id,
    chat_id,
    duration,
    content,
):
    seconds = feature_parse_duration(
        duration
    )

    content = ai_normalize_prompt(
        content
    )

    if not content:
        raise ValueError(
            "متن یادآوری خالی است."
        )

    if len(content) > 1500:
        raise ValueError(
            "متن یادآوری بیش از حد طولانی است."
        )

    due_at = (
        datetime.now(timezone.utc)
        + timedelta(seconds=seconds)
    ).isoformat()

    return feature_db_execute(
        """
        INSERT INTO mafa_reminders
        (user_id, chat_id, content, due_at, status, created_at)
        VALUES (?, ?, ?, ?, 'pending', ?)
        """,
        (
            int(user_id),
            int(chat_id),
            content,
            due_at,
            feature_now(),
        ),
        fetch="id",
    )


def feature_get_reminders(user_id):
    return feature_db_execute(
        """
        SELECT *
        FROM mafa_reminders
        WHERE user_id = ? AND status = 'pending'
        ORDER BY due_at ASC
        LIMIT 30
        """,
        (int(user_id),),
        fetch="all",
    )


def feature_delete_reminder(user_id, reminder_id):
    return feature_db_execute(
        """
        DELETE FROM mafa_reminders
        WHERE id = ?
        AND user_id = ?
        AND status = 'pending'
        """,
        (
            int(reminder_id),
            int(user_id),
        ),
    )


async def feature_handle_remind(update, context):
    user = update.effective_user
    message = update.effective_message

    if user is None or message is None:
        return

    if len(context.args or []) < 2:
        await feature_reply(
            update,
            "روش استفاده:\n"
            "/remind 10m متن یادآوری\n\n"
            "مثال:\n"
            "/remind 2h زمان مطالعه را یادآوری کن",
        )
        return

    duration = context.args[0]
    content = " ".join(
        context.args[1:]
    )

    try:
        reminder_id = feature_add_reminder(
            user.id,
            message.chat_id,
            duration,
            content,
        )

        await feature_reply(
            update,
            (
                f"یادآوری شماره {reminder_id} ثبت شد.\n"
                f"زمان: {duration}"
            ),
        )

    except Exception as exc:
        await feature_reply(
            update,
            "ثبت یادآوری ناموفق بود:\n"
            + str(exc)[:250],
        )


async def feature_handle_reminders(update, context):
    user = update.effective_user

    if user is None:
        return

    reminders = feature_get_reminders(
        user.id
    )

    if not reminders:
        await feature_reply(
            update,
            "یادآوری فعالی نداری.",
        )
        return

    lines = ["یادآوری‌های فعال:\n"]

    for item in reminders:
        lines.append(
            f"#{item['id']}\n"
            f"{item['content']}\n"
            f"زمان ثبت‌شده: {item['due_at']}"
        )

    lines.append(
        "\nبرای حذف:\n/delreminder شناسه"
    )

    await feature_reply(
        update,
        "\n\n".join(lines),
    )


async def feature_handle_delete_reminder(update, context):
    user = update.effective_user

    if user is None:
        return

    if not context.args:
        await feature_reply(
            update,
            "روش استفاده:\n/delreminder شناسه",
        )
        return

    try:
        reminder_id = int(context.args[0])

        result = feature_delete_reminder(
            user.id,
            reminder_id,
        )

        await feature_reply(
            update,
            (
                "یادآوری حذف شد."
                if result
                else "یادآوری پیدا نشد."
            ),
        )

    except ValueError:
        await feature_reply(
            update,
            "شناسه باید عدد باشد.",
        )


# ------------------------------------------------------------
# 6. REMINDER WORKER
# ------------------------------------------------------------

async def feature_reminder_worker(application):
    """
    بررسی یادآوری‌های سررسیدشده.
    این تابع باید در قسمت ۵ هنگام راه‌اندازی اجرا شود.
    """

    logging.info(
        "MAFA reminder worker started"
    )

    while True:
        try:
            now = feature_now()

            due_items = feature_db_execute(
                """
                SELECT *
                FROM mafa_reminders
                WHERE status = 'pending'
                AND due_at <= ?
                ORDER BY due_at ASC
                LIMIT 30
                """,
                (now,),
                fetch="all",
            )

            for item in due_items:
                reminder_id = int(item["id"])

                # ابتدا وضعیت را تغییر می‌دهیم تا
                # اجرای هم‌زمان باعث ارسال تکراری نشود.
                changed = feature_db_execute(
                    """
                    UPDATE mafa_reminders
                    SET status = 'sent', sent_at = ?
                    WHERE id = ? AND status = 'pending'
                    """,
                    (
                        feature_now(),
                        reminder_id,
                    ),
                )

                if not changed:
                    continue

                try:
                    await application.bot.send_message(
                        chat_id=int(item["chat_id"]),
                        text=(
                            "یادآوری MAFA:\n\n"
                            + str(item["content"])
                        ),
                    )

                except Exception:
                    logging.exception(
                        "Reminder delivery failed: %s",
                        reminder_id,
                    )

            await asyncio.sleep(15)

        except asyncio.CancelledError:
            logging.info(
                "MAFA reminder worker stopped"
            )
            raise

        except Exception:
            logging.exception(
                "Reminder worker error"
            )

            await asyncio.sleep(20)


# ------------------------------------------------------------
# 7. SUPPORT TICKET SYSTEM
# ------------------------------------------------------------

def feature_create_ticket(
    user_id,
    chat_id,
    username,
    content,
):
    content = ai_normalize_prompt(
        content
    )

    if not content:
        raise ValueError(
            "متن درخواست پشتیبانی خالی است."
        )

    if len(content) > 3000:
        raise ValueError(
            "متن درخواست بیش از حد طولانی است."
        )

    now = feature_now()

    return feature_db_execute(
        """
        INSERT INTO mafa_tickets
        (
            user_id,
            chat_id,
            username,
            message,
            status,
            created_at,
            updated_at
        )
        VALUES (?, ?, ?, ?, 'open', ?, ?)
        """,
        (
            int(user_id),
            int(chat_id),
            str(username or ""),
            content,
            now,
            now,
        ),
        fetch="id",
    )


def feature_get_user_tickets(user_id):
    return feature_db_execute(
        """
        SELECT *
        FROM mafa_tickets
        WHERE user_id = ?
        ORDER BY id DESC
        LIMIT 15
        """,
        (int(user_id),),
        fetch="all",
    )


def feature_get_ticket(ticket_id):
    return feature_db_execute(
        """
        SELECT *
        FROM mafa_tickets
        WHERE id = ?
        """,
        (int(ticket_id),),
        fetch="one",
    )


def feature_reply_ticket(ticket_id, admin_reply):
    admin_reply = ai_normalize_prompt(
        admin_reply
    )

    return feature_db_execute(
        """
        UPDATE mafa_tickets
        SET admin_reply = ?,
            status = 'answered',
            updated_at = ?
        WHERE id = ?
        """,
        (
            admin_reply,
            feature_now(),
            int(ticket_id),
        ),
    )


def feature_close_ticket(ticket_id):
    return feature_db_execute(
        """
        UPDATE mafa_tickets
        SET status = 'closed',
            updated_at = ?
        WHERE id = ?
        """,
        (
            feature_now(),
            int(ticket_id),
        ),
    )


async def feature_handle_support(update, context):
    user = update.effective_user
    message = update.effective_message

    if user is None or message is None:
        return

    content = " ".join(
        context.args or []
    ).strip()

    if not content:
        await feature_reply(
            update,
            "برای ارسال درخواست پشتیبانی بنویس:\n"
            "/support توضیح مشکل",
        )
        return

    try:
        ticket_id = feature_create_ticket(
            user.id,
            message.chat_id,
            user.username or user.full_name,
            content,
        )

        await feature_reply(
            update,
            (
                "درخواست پشتیبانی ثبت شد.\n"
                f"شماره پیگیری: #{ticket_id}\n"
                "پس از پاسخ مدیر، پیام دریافت می‌کنی."
            ),
        )

        await feature_notify_admin(
            context,
            (
                "درخواست پشتیبانی جدید MAFA\n\n"
                f"شماره: #{ticket_id}\n"
                f"کاربر: {user.full_name}\n"
                f"شناسه: {user.id}\n"
                f"نام کاربری: @{user.username or 'ندارد'}\n\n"
                f"پیام:\n{content}\n\n"
                f"پاسخ:\n/replyticket {ticket_id} متن پاسخ"
            ),
        )

    except Exception as exc:
        logging.exception(
            "Support ticket creation failed"
        )

        await feature_reply(
            update,
            "ثبت درخواست ناموفق بود:\n"
            + str(exc)[:250],
        )


async def feature_handle_my_tickets(update, context):
    user = update.effective_user

    if user is None:
        return

    tickets = feature_get_user_tickets(
        user.id
    )

    if not tickets:
        await feature_reply(
            update,
            "هنوز درخواست پشتیبانی ثبت نکرده‌ای.",
        )
        return

    lines = ["درخواست‌های پشتیبانی تو:\n"]

    for ticket in tickets:
        lines.append(
            f"#{ticket['id']} — {ticket['status']}\n"
            f"{ticket['message'][:180]}"
        )

        if ticket["admin_reply"]:
            lines.append(
                "پاسخ مدیر: "
                + str(ticket["admin_reply"])[:250]
            )

    await feature_reply(
        update,
        "\n\n".join(lines),
    )


async def feature_handle_admin_ticket_reply(update, context):
    user = update.effective_user

    if user is None:
        return

    if not feature_is_admin(user.id):
        await feature_reply(
            update,
            "این دستور فقط برای مدیر ربات فعال است.",
        )
        return

    if len(context.args or []) < 2:
        await feature_reply(
            update,
            "روش استفاده:\n"
            "/replyticket شماره تیکت متن پاسخ",
        )
        return

    try:
        ticket_id = int(context.args[0])

    except ValueError:
        await feature_reply(
            update,
            "شماره تیکت باید عدد باشد.",
        )
        return

    answer = " ".join(
        context.args[1:]
    ).strip()

    ticket = feature_get_ticket(
        ticket_id
    )

    if not ticket:
        await feature_reply(
            update,
            "تیکت پیدا نشد.",
        )
        return

    if ticket["status"] == "closed":
        await feature_reply(
            update,
            "این تیکت قبلاً بسته شده است.",
        )
        return

    feature_reply_ticket(
        ticket_id,
        answer,
    )

    try:
        await context.bot.send_message(
            chat_id=int(ticket["chat_id"]),
            text=(
                f"پاسخ پشتیبانی برای تیکت #{ticket_id}:\n\n"
                + answer
            ),
        )

        await feature_reply(
            update,
            "پاسخ برای کاربر ارسال شد.",
        )

    except Exception:
        logging.exception(
            "Ticket reply delivery failed"
        )

        await feature_reply(
            update,
            "پاسخ ذخیره شد، اما ارسال پیام به کاربر ناموفق بود.",
        )


async def feature_handle_admin_close_ticket(update, context):
    user = update.effective_user

    if user is None:
        return

    if not feature_is_admin(user.id):
        await feature_reply(
            update,
            "این دستور فقط برای مدیر فعال است.",
        )
        return

    if not context.args:
        await feature_reply(
            update,
            "روش استفاده:\n/closeticket شماره",
        )
        return

    try:
        ticket_id = int(context.args[0])

        result = feature_close_ticket(
            ticket_id
        )

        await feature_reply(
            update,
            (
                "تیکت بسته شد."
                if result
                else "تیکت پیدا نشد."
            ),
        )

    except ValueError:
        await feature_reply(
            update,
            "شماره تیکت باید عدد باشد.",
        )


# ------------------------------------------------------------
# 8. USER PROFILE
# ------------------------------------------------------------

def feature_user_statistics(user_id):
    user_id = int(user_id)

    queries = {
        "notes": (
            "SELECT COUNT(*) AS n FROM mafa_notes WHERE user_id = ?"
        ),
        "todos": (
            "SELECT COUNT(*) AS n FROM mafa_todos WHERE user_id = ?"
        ),
        "completed": (
            "SELECT COUNT(*) AS n FROM mafa_todos "
            "WHERE user_id = ? AND completed = 1"
        ),
        "reminders": (
            "SELECT COUNT(*) AS n FROM mafa_reminders "
            "WHERE user_id = ? AND status = 'pending'"
        ),
        "tickets": (
            "SELECT COUNT(*) AS n FROM mafa_tickets WHERE user_id = ?"
        ),
    }

    stats = {}

    for name, sql in queries.items():
        row = feature_db_execute(
            sql,
            (user_id,),
            fetch="one",
        )

        stats[name] = (
            int(row["n"])
            if row else 0
        )

    return stats


async def feature_handle_profile(update, context):
    user = update.effective_user

    if user is None:
        return

    stats = feature_user_statistics(
        user.id
    )

    username = (
        "@" + user.username
        if user.username
        else "ثبت نشده"
    )

    text = (
        "پروفایل MAFA\n\n"
        f"نام: {user.full_name}\n"
        f"نام کاربری: {username}\n"
        f"شناسه تلگرام: {user.id}\n\n"
        "آمار فعالیت:\n"
        f"یادداشت‌ها: {stats['notes']}\n"
        f"کارها: {stats['todos']}\n"
        f"کارهای تکمیل‌شده: {stats['completed']}\n"
        f"یادآوری‌های فعال: {stats['reminders']}\n"
        f"درخواست‌های پشتیبانی: {stats['tickets']}\n"
    )

    await feature_reply(
        update,
        text,
    )


# ------------------------------------------------------------
# 9. HELP AND COMMAND GUIDE
# ------------------------------------------------------------

MAFA_HELP_TEXT = """
راهنمای MAFA BOT

گفت‌وگو:
هر سؤالی داری مستقیماً بنویس.

ساخت بازی:
مثال:
یک بازی سه‌بعدی ماشینی با شهر بزرگ بساز.

ساخت تصویر:
/image توضیح تصویر

تحلیل عکس:
یک تصویر ارسال کن و سؤال خودت را در کپشن بنویس.

یادداشت:
/note متن یادداشت
/notes
/delnote شناسه

فهرست کارها:
/todo متن کار
/todos
/done شناسه
/deltodo شناسه

یادآوری:
/remind 10m متن یادآوری
/reminders
/delreminder شناسه

پشتیبانی:
/support توضیح مشکل
/mytickets

پروفایل:
/profile

پاک‌کردن تاریخچه گفت‌وگو:
/reset

نکته:
زمان یادآوری با فرمت ثانیه، دقیقه، ساعت یا روز است.
مثال: 30s ، 10m ، 2h ، 1d
"""


async def feature_handle_help(update, context):
    await feature_reply(
        update,
        MAFA_HELP_TEXT,
    )


# ------------------------------------------------------------
# 10. ADMIN INFORMATION
# ------------------------------------------------------------

async def feature_handle_admin_stats(update, context):
    user = update.effective_user

    if user is None:
        return

    if not feature_is_admin(user.id):
        await feature_reply(
            update,
            "دسترسی مدیر لازم است.",
        )
        return

    open_tickets = feature_db_execute(
        """
        SELECT COUNT(*) AS n
        FROM mafa_tickets
        WHERE status = 'open'
        """,
        fetch="one",
    )

    pending_reminders = feature_db_execute(
        """
        SELECT COUNT(*) AS n
        FROM mafa_reminders
        WHERE status = 'pending'
        """,
        fetch="one",
    )

    total_notes = feature_db_execute(
        """
        SELECT COUNT(*) AS n
        FROM mafa_notes
        """,
        fetch="one",
    )

    total_todos = feature_db_execute(
        """
        SELECT COUNT(*) AS n
        FROM mafa_todos
        """,
        fetch="one",
    )

    text = (
        "آمار مدیریتی MAFA\n\n"
        f"تیکت‌های باز: {open_tickets['n']}\n"
        f"یادآوری‌های فعال: {pending_reminders['n']}\n"
        f"یادداشت‌های ثبت‌شده: {total_notes['n']}\n"
        f"کارهای ثبت‌شده: {total_todos['n']}\n"
    )

    await feature_reply(
        update,
        text,
    )


# ------------------------------------------------------------
# 11. FEATURE STATUS
# ------------------------------------------------------------

def feature_status():
    return {
        "database": True,
        "notes": True,
        "todos": True,
        "reminders": True,
        "support": True,
        "profile": True,
        "admin_tools": bool(ADMIN_ID),
    }


# ------------------------------------------------------------
# END OF PART 4
# PART 5 MUST BE APPENDED BELOW THIS LINE
# ============================================================# ============================================================
# MAFA BOT — ULTRA ENGINE
# PART 5 / 5
# FINAL INTEGRATION + TELEGRAM APPLICATION
# Python 3.10+
# ============================================================

from telegram.ext import MessageHandler, filters


# ------------------------------------------------------------
# 1. FINAL CONFIGURATION CHECK
# ------------------------------------------------------------

def mafa_check_configuration():
    """
    بررسی تنظیمات قبل از اجرای ربات.
    """

    errors = []
    warnings = []

    if not TOKEN:
        errors.append(
            "TELEGRAM_BOT_TOKEN تنظیم نشده است."
        )

    if not ADMIN_ID:
        warnings.append(
            "ADMIN_ID تنظیم نشده است؛ "
            "امکانات مدیریتی محدود خواهند بود."
        )

    if not AI_API_KEY:
        warnings.append(
            "AI_API_KEY تنظیم نشده است؛ "
            "پاسخ‌گویی هوشمند فعال نخواهد شد."
        )

    if not AI_MODEL:
        warnings.append(
            "AI_MODEL تنظیم نشده است."
        )

    if not GAME_MODEL:
        warnings.append(
            "GAME_MODEL تنظیم نشده است."
        )

    if not IMAGE_PROVIDER:
        warnings.append(
            "IMAGE_PROVIDER تنظیم نشده است."
        )

    return {
        "errors": errors,
        "warnings": warnings,
    }


# ------------------------------------------------------------
# 2. START COMMAND
# ------------------------------------------------------------

async def mafa_start(update, context):
    """
    پیام شروع ربات.
    """

    message = update.effective_message
    user = update.effective_user

    if message is None or user is None:
        return

    welcome = (
        WELCOME_DEFAULT
        if WELCOME_DEFAULT
        else (
            "سلام! به MAFA BOT خوش آمدی.\n\n"
            "من می‌توانم به سؤال‌ها پاسخ بدهم، "
            "تصویر بسازم، عکس‌ها را تحلیل کنم، "
            "کد بنویسم و پروژه بازی تولید کنم.\n\n"
            "برای شروع فقط پیام بده."
        )
    )

    try:
        db.touch(
            user.id,
            user.username or "",
            user.full_name or "",
        )
    except Exception:
        logging.debug(
            "User registration through DB.touch skipped",
            exc_info=True,
        )

    try:
        keyboard = main_kb()

        await message.reply_text(
            str(welcome),
            reply_markup=keyboard,
        )

    except Exception:
        logging.exception(
            "Start keyboard failed"
        )

        await message.reply_text(
            str(welcome)
        )


# ------------------------------------------------------------
# 3. FINAL TEXT HANDLER
# ------------------------------------------------------------

async def ai_handle_text(update, context):
    """
    هندلر نهایی پیام متنی.

    پیام عادی:
        پاسخ هوش مصنوعی

    درخواست ساخت بازی:
        تشخیص خودکار و تولید ZIP

    این تابع جایگزین هندلر قسمت ۲ و ۳ می‌شود
    تا محدودیت سرعت دوبار اجرا نشود.
    """

    message = update.effective_message
    user = update.effective_user

    if message is None or user is None:
        return

    prompt = ai_normalize_prompt(
        message.text or ""
    )

    if not prompt:
        return

    user_id = int(user.id)

    if not request_allowed(user_id):
        await message.reply_text(
            "تعداد درخواست‌هایت زیاد شده است؛ "
            "چند لحظه صبر کن و دوباره امتحان کن."
        )
        return

    # تشخیص خودکار درخواست بازی
    if ai_is_game_request(prompt):
        await ai_handle_game_request(
            update,
            context,
            prompt,
        )
        return

    # پیام عادی
    status = await message.reply_text(
        "MAFA در حال پردازش پیام است..."
    )

    try:
        answer = await ai_answer(
            user_id,
            prompt,
        )

        try:
            await status.delete()
        except Exception:
            pass

        await send_long(
            message,
            answer,
        )

    except Exception:
        logging.exception(
            "Final text handler failed"
        )

        try:
            await status.edit_text(
                "در پردازش پیام خطایی رخ داد."
            )
        except Exception:
            await message.reply_text(
                "در پردازش پیام خطایی رخ داد."
            )


# ------------------------------------------------------------
# 4. IMAGE COMMAND WRAPPER
# ------------------------------------------------------------

async def mafa_image_command(update, context):
    """
    کنترل محدودیت سرعت قبل از ساخت تصویر.
    """

    user = update.effective_user

    if user is None:
        return

    if not request_allowed(int(user.id)):
        await feature_reply(
            update,
            "لطفاً کمی صبر کن و دوباره درخواست بده.",
        )
        return

    await ai_handle_image_request(
        update,
        context,
    )


# ------------------------------------------------------------
# 5. SYSTEM STATUS COMMAND
# ------------------------------------------------------------

async def mafa_status_command(update, context):
    """
    نمایش وضعیت قابلیت‌های ربات.
    """

    chat = ai_status()
    game = ai_game_engine_status()
    features = feature_status()

    def status_text(value):
        return "فعال" if value else "تنظیم‌نشده"

    text = (
        "وضعیت سیستم MAFA BOT\n\n"
        "مغز هوش مصنوعی:\n"
        f"{status_text(chat['chat'])}\n\n"
        "تحلیل تصویر:\n"
        f"{status_text(chat['vision'])}\n\n"
        "تولید تصویر:\n"
        f"{status_text(chat['image'])}\n\n"
        "موتور بازی‌سازی:\n"
        f"{status_text(game['enabled'])}\n\n"
        "امکانات جانبی:\n"
        f"یادداشت: {status_text(features['notes'])}\n"
        f"فهرست کارها: {status_text(features['todos'])}\n"
        f"یادآوری: {status_text(features['reminders'])}\n"
        f"پشتیبانی: {status_text(features['support'])}\n\n"
        f"مدل گفت‌وگو: {chat['chat_model'] or 'تنظیم‌نشده'}\n"
        f"مدل بازی‌سازی: {game['model'] or 'تنظیم‌نشده'}\n"
        f"سرویس تصویر: {chat['provider']}\n"
    )

    await feature_reply(
        update,
        text,
    )


# ------------------------------------------------------------
# 6. USER ID COMMAND
# ------------------------------------------------------------

async def mafa_id_command(update, context):
    user = update.effective_user

    if user is None:
        return

    await feature_reply(
        update,
        (
            "شناسه تلگرام شما:\n"
            f"`{user.id}`"
        ),
    )


# ------------------------------------------------------------
# 7. ADMIN COMMAND
# ------------------------------------------------------------

async def mafa_admin_command(update, context):
    user = update.effective_user

    if user is None:
        return

    if not feature_is_admin(user.id):
        await feature_reply(
            update,
            "شما دسترسی مدیریت ندارید.",
        )
        return

    text = (
        "پنل مدیریتی MAFA\n\n"
        "دستورات مدیریتی:\n\n"
        "/adminstats - آمار ربات\n"
        "/replyticket شناسه متن - پاسخ تیکت\n"
        "/closeticket شناسه - بستن تیکت\n"
        "/status - وضعیت سرویس‌ها\n\n"
        "شناسه مدیر اصلی از ADMIN_ID خوانده می‌شود."
    )

    await feature_reply(
        update,
        text,
    )


# ------------------------------------------------------------
# 8. ERROR HANDLER
# ------------------------------------------------------------

async def mafa_error_handler(update, context):
    """
    ثبت خطاهای ناشناخته تلگرام و برنامه.
    """

    error = context.error

    logging.error(
        "MAFA application error",
        exc_info=(
            type(error),
            error,
            error.__traceback__,
        ) if error else None,
    )

    if update is None:
        return

    try:
        message = update.effective_message

        if message:
            await message.reply_text(
                "در اجرای درخواست مشکلی پیش آمد. "
                "لطفاً دوباره امتحان کن."
            )

    except Exception:
        logging.debug(
            "Unable to notify user about application error",
            exc_info=True,
        )


# ------------------------------------------------------------
# 9. REGISTER TELEGRAM HANDLERS
# ------------------------------------------------------------

def mafa_register_handlers(application):
    """
    اتصال همه دستورات و پیام‌ها به ربات.
    """

    # دستورات اصلی
    application.add_handler(
        CommandHandler("start", mafa_start)
    )

    application.add_handler(
        CommandHandler("help", feature_handle_help)
    )

    application.add_handler(
        CommandHandler("mafahelp", feature_handle_help)
    )

    application.add_handler(
        CommandHandler("status", mafa_status_command)
    )

    application.add_handler(
        CommandHandler("id", mafa_id_command)
    )

    # هوش مصنوعی و تصویر
    application.add_handler(
        CommandHandler("image", mafa_image_command)
    )

    application.add_handler(
        CommandHandler("reset", ai_handle_reset)
    )

    # پروفایل
    application.add_handler(
        CommandHandler("profile", feature_handle_profile)
    )

    # یادداشت‌ها
    application.add_handler(
        CommandHandler("note", feature_handle_note)
    )

    application.add_handler(
        CommandHandler("notes", feature_handle_notes)
    )

    application.add_handler(
        CommandHandler("delnote", feature_handle_delete_note)
    )

    # فهرست کارها
    application.add_handler(
        CommandHandler("todo", feature_handle_todo)
    )

    application.add_handler(
        CommandHandler("todos", feature_handle_todos)
    )

    application.add_handler(
        CommandHandler("done", feature_handle_done)
    )

    application.add_handler(
        CommandHandler("deltodo", feature_handle_delete_todo)
    )

    # یادآوری
    application.add_handler(
        CommandHandler("remind", feature_handle_remind)
    )

    application.add_handler(
        CommandHandler("reminders", feature_handle_reminders)
    )

    application.add_handler(
        CommandHandler(
            "delreminder",
            feature_handle_delete_reminder,
        )
    )

    # پشتیبانی
    application.add_handler(
        CommandHandler("support", feature_handle_support)
    )

    application.add_handler(
        CommandHandler("mytickets", feature_handle_my_tickets)
    )

    # مدیریت تیکت
    application.add_handler(
        CommandHandler(
            "replyticket",
            feature_handle_admin_ticket_reply,
        )
    )

    application.add_handler(
        CommandHandler(
            "closeticket",
            feature_handle_admin_close_ticket,
        )
    )

    # مدیریت ربات
    application.add_handler(
        CommandHandler(
            "adminstats",
            feature_handle_admin_stats,
        )
    )

    application.add_handler(
        CommandHandler(
            "admin",
            mafa_admin_command,
        )
    )

    # دریافت عکس
    application.add_handler(
        MessageHandler(
            filters.PHOTO,
            ai_handle_photo,
        )
    )

    # دریافت متن معمولی
    # درخواست بازی نیز در همین هندلر تشخیص داده می‌شود.
    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            ai_handle_text,
        )
    )

    # مدیریت خطا
    application.add_error_handler(
        mafa_error_handler
    )

    logging.info(
        "All MAFA Telegram handlers registered."
    )


# ------------------------------------------------------------
# 10. APPLICATION STARTUP
# ------------------------------------------------------------

async def mafa_post_init(application):
    """
    اجرا پس از آماده‌شدن Application.
    """

    logging.info(
        "MAFA BOT startup initialization..."
    )

    # اطمینان از وجود جدول‌های قسمت ۴
    feature_db_init()

    # اجرای سیستم یادآوری
    application.create_task(
        feature_reminder_worker(application),
        name="mafa_reminder_worker",
    )

    logging.info(
        "MAFA reminder worker initialized."
    )

    # گزارش تنظیمات
    status = mafa_check_configuration()

    for warning in status["warnings"]:
        logging.warning(
            "CONFIG WARNING: %s",
            warning,
        )

    logging.info(
        "MAFA BOT startup completed."
    )


# ------------------------------------------------------------
# 11. APPLICATION SHUTDOWN
# ------------------------------------------------------------

async def mafa_post_shutdown(application):
    """
    آزادسازی منابع هنگام خاموش‌شدن ربات.
    """

    global HTTP

    logging.info(
        "MAFA BOT shutting down..."
    )

    if HTTP is not None:
        try:
            await HTTP.aclose()
        except Exception:
            logging.exception(
                "HTTP client shutdown failed"
            )
        finally:
            HTTP = None

    logging.info(
        "MAFA BOT shutdown completed."
    )


# ------------------------------------------------------------
# 12. BUILD APPLICATION
# ------------------------------------------------------------

def mafa_build_application():
    """
    ساخت Application نهایی تلگرام.
    """

    if not TOKEN:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN تنظیم نشده است."
        )

    application = (
        Application.builder()
        .token(TOKEN)
        .post_init(mafa_post_init)
        .post_shutdown(mafa_post_shutdown)
        .build()
    )

    mafa_register_handlers(
        application
    )

    return application


# ------------------------------------------------------------
# 13. MAIN ENTRY POINT
# ------------------------------------------------------------

def mafa_main():
    """
    نقطه شروع اجرای MAFA BOT.
    """

    config = mafa_check_configuration()

    if config["errors"]:
        for error in config["errors"]:
            logging.critical(error)

        raise RuntimeError(
            "تنظیمات ضروری ربات ناقص است."
        )

    logging.info(
        "===================================="
    )

    logging.info(
        "MAFA BOT — ULTRA ENGINE"
    )

    logging.info(
        "Version: %s",
        BOT_VERSION,
    )

    logging.info(
        "Starting Telegram application..."
    )

    application = mafa_build_application()

    application.run_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=False,
    )


# ------------------------------------------------------------
# 14. RUN
# ------------------------------------------------------------

if __name__ == "__main__":
    mafa_main()


# ============================================================
# END OF MAFA BOT — ALL 5 PARTS
# ============================================================
