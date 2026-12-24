# -*- coding: utf-8 -*-
"""
MAFA BOT — تک‌فایل، سبک، کامل
پشتیبانی تیکتی + ثبت ورود/خروج + وضعیت + پاسخ به همه پیام‌ها
فقط نیاز به: python-telegram-bot==21.6
"""
import os
import re
import ast
import asyncio
import logging
import sqlite3
from datetime import datetime, timezone, timedelta

import httpx
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, BotCommand
from telegram.ext import (Application, CommandHandler, MessageHandler,
                          CallbackQueryHandler, ChatMemberHandler,
                          ContextTypes, filters)
from telegram.error import Forbidden, RetryAfter, BadRequest

# ---------------- تنظیمات ----------------
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9148164338:AAEBZS7ysGiMnl5v6LtXgeeU5TnQ4Nf7SDs")
ADMIN = int(os.getenv("ADMIN_ID", "8356098018"))
ADMIN_USER = "@Bnmmor"
BOT_NAME = "MAFA BOT"
DB_PATH = os.getenv("DB_PATH", "mafa.db")
AI_KEY = os.getenv("AI_API_KEY", "")            # اختیاری: کلید OpenAI/OpenRouter/Groq
AI_BASE = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
AI_MODEL = os.getenv("CHAT_MODEL", "gpt-4o-mini")
DAILY_LIMIT = int(os.getenv("DAILY_LIMIT", "60"))
COOLDOWN = 1.2
TEHRAN = timezone(timedelta(hours=3, minutes=30))
SEM = asyncio.Semaphore(2)                       # فشار کم روی سرور
HTTP: httpx.AsyncClient | None = None

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)

# ---------------- زمان و تاریخ شمسی ----------------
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

def now_fa():
    n = datetime.now(TEHRAN)
    jy, jm, jd = to_jalali(n.year, n.month, n.day)
    return f"{jy}/{jm:02d}/{jd:02d} - {n.hour:02d}:{n.minute:02d}"

def fa_time(iso):
    try:
        d = datetime.fromisoformat(iso).astimezone(TEHRAN)
        jy, jm, jd = to_jalali(d.year, d.month, d.day)
        return f"{jy}/{jm:02d}/{jd:02d} {d.hour:02d}:{d.minute:02d}"
    except Exception:
        return iso or "-"

def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def today():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")

FA_DIG = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

# ---------------- پایگاه داده (سبک، داخلی پایتون) ----------------
class DB:
    def __init__(self, path):
        self.c = sqlite3.connect(path, check_same_thread=False)
        self.c.row_factory = sqlite3.Row
        self.c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY, name TEXT, username TEXT,
            joined TEXT, last_seen TEXT, blocked INTEGER DEFAULT 0,
            banned INTEGER DEFAULT 0, day TEXT DEFAULT '', day_count INTEGER DEFAULT 0,
            total INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT, uid INTEGER, kind TEXT, info TEXT);
        CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS msgs(id INTEGER PRIMARY KEY AUTOINCREMENT,
            uid INTEGER, role TEXT, content TEXT, ts TEXT);
        CREATE INDEX IF NOT EXISTS ix_msgs ON msgs(uid, id);
        CREATE TABLE IF NOT EXISTS tickets(uid INTEGER PRIMARY KEY,
            opened TEXT, last TEXT, status TEXT DEFAULT 'open');
        CREATE TABLE IF NOT EXISTS rmap(mid INTEGER PRIMARY KEY, uid INTEGER);
        """)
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
            self.x("INSERT INTO users(id,name,username,joined,last_seen) VALUES(?,?,?,?,?)",
                   (u.id, u.first_name or "", u.username or "", t, t))
            return True
        self.x("UPDATE users SET name=?, username=?, last_seen=? WHERE id=?",
               (u.first_name or "", u.username or "", t, u.id))
        return False

    def touch(self, uid):
        self.x("UPDATE users SET last_seen=?, total=total+1 WHERE id=?", (now_iso(), uid))

    def get(self, uid):
        r = self.c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        return dict(r) if r else None

    def kv(self, k, d=""):
        v = self.one("SELECT value FROM kv WHERE key=?", (k,))
        return v if v is not None else d

    def setkv(self, k, v):
        self.x("INSERT OR REPLACE INTO kv(key,value) VALUES(?,?)", (k, str(v)))

    def bump(self, k):
        self.setkv(k, int(self.kv(k, "0")) + 1)

    def log(self, uid, kind, info=""):
        self.x("INSERT INTO events(ts,uid,kind,info) VALUES(?,?,?,?)",
               (now_iso(), uid, kind, info[:200]))

    def events(self, n=12):
        return self.rows("SELECT * FROM events ORDER BY id DESC LIMIT ?", (n,))

    def charge(self, uid):
        r = self.get(uid)
        t = today()
        if r["day"] != t:
            self.x("UPDATE users SET day=?, day_count=1 WHERE id=?", (t, uid))
            return 1
        self.x("UPDATE users SET day_count=day_count+1 WHERE id=?", (uid,))
        return r["day_count"] + 1

    def add_msg(self, uid, role, content):
        self.x("INSERT INTO msgs(uid,role,content,ts) VALUES(?,?,?,?)",
               (uid, role, content[:4000], now_iso()))
        self.x("DELETE FROM msgs WHERE uid=? AND id NOT IN "
               "(SELECT id FROM msgs WHERE uid=? ORDER BY id DESC LIMIT 16)", (uid, uid))

    def history(self, uid, n=8):
        r = self.rows("SELECT role,content FROM msgs WHERE uid=? ORDER BY id DESC LIMIT ?", (uid, n))
        r.reverse()
        return r

    def clear(self, uid):
        self.x("DELETE FROM msgs WHERE uid=?", (uid,))

    def map_set(self, mid, uid):
        self.x("INSERT OR REPLACE INTO rmap(mid,uid) VALUES(?,?)", (mid, uid))

    def map_get(self, mid):
        return self.one("SELECT uid FROM rmap WHERE mid=?", (mid,))

    def ticket_open(self, uid):
        t = now_iso()
        self.x("INSERT INTO tickets(uid,opened,last,status) VALUES(?,?,?,'open') "
               "ON CONFLICT(uid) DO UPDATE SET last=excluded.last, status='open'", (uid, t, t))

    def ticket_touch(self, uid):
        self.x("UPDATE tickets SET last=? WHERE uid=?", (now_iso(), uid))

    def ticket_close(self, uid):
        self.x("UPDATE tickets SET status='closed' WHERE uid=?", (uid,))

    def tickets_open(self):
        return self.rows("SELECT * FROM tickets WHERE status='open' ORDER BY last DESC LIMIT 15")

db = DB(DB_PATH)

# ---------------- کیبوردها ----------------
def kb(rows):
    return InlineKeyboardMarkup([[InlineKeyboardButton(t, callback_data=d) for t, d in r] for r in rows])

def main_kb(uid):
    rows = [
        [("💬 گفت‌وگوی هوشمند", "m:chat"), ("🆘 پشتیبانی", "m:support")],
        [("🧠 حافظه من", "m:mem"), ("📖 راهنما", "m:help")],
    ]
    if uid == ADMIN:
        rows.append([("🛠 پنل مدیریت", "m:admin")])
    return kb(rows)

def back_kb():
    return kb([[("🔙 منوی اصلی", "m:main")]])

def support_kb():
    return kb([[("🔚 پایان گفت‌وگو با پشتیبانی", "sup:close")], [("🔙 منو", "m:main")]])

def offer_kb():
    return kb([[("🆘 ارسال به پشتیبانی", "ask:sup")], [("🔙 منو", "m:main")]])

def admin_kb():
    st = "🟢 آنلاین" if db.kv("sup", "online") == "online" else "🔴 آفلاین"
    nj = "🔔 اعلان ورود: روشن" if db.kv("nj", "1") == "1" else "🔕 اعلان ورود: خاموش"
    return kb([
        [("📊 آمار", "a:stats"), ("👥 کاربران", "a:users")],
        [("📋 ورود/خروج", "a:events"), ("🎫 تیکت‌های باز", "a:tickets")],
        [("📣 پیام همگانی", "a:bc"), ("⚙️ سقف روزانه", "a:limit")],
        [("🚫 مسدودسازی", "a:ban"), ("✅ آزادسازی", "a:unban")],
        [("🔎 پرونده کاربر", "a:whois"), (st, "a:status")],
        [(nj, "a:nj")],
        [("🔙 منو", "m:main")],
    ])

def bc_kb():
    return kb([[("✅ ارسال به همه", "bc:yes"), ("❌ لغو", "bc:no")]])

# ---------------- ابزار ----------------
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

async def send_long(m, text, markup=None):
    parts = split_text(text)
    for i, p in enumerate(parts):
        mk = markup if i == len(parts) - 1 else None
        try:
            await m.reply_text(p, parse_mode="Markdown", reply_markup=mk, disable_web_page_preview=True)
        except BadRequest:
            await m.reply_text(p, reply_markup=mk, disable_web_page_preview=True)

async def notify_admin(context, text):
    try:
        await context.bot.send_message(ADMIN, text)
    except Exception:
        pass

def safe_calc(expr):
    expr = expr.translate(FA_DIG).replace("^", "**").replace("×", "*").replace("÷", "/")
    if not re.fullmatch(r"[0-9+\-*/(). %*]+", expr) or len(expr) > 100:
        return None
    if not re.search(r"[+\-*/%]", expr) or not re.search(r"\d", expr):
        return None
    try:
        node = ast.parse(expr, mode="eval")
        for n in ast.walk(node):
            if isinstance(n, ast.Pow) and isinstance(n.right, ast.Constant) and abs(n.right.value) > 64:
                return None
            if not isinstance(n, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant,
                                  ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod,
                                  ast.FloorDiv, ast.USub, ast.UAdd)):
                return None
        val = eval(compile(node, "<calc>", "eval"), {"__builtins__": {}}, {})
        return round(val, 8) if isinstance(val, float) else val
    except Exception:
        return None

def offline_answer(t):
    s = t.lower().strip()
    if re.search(r"سلام|درود|هی|hi|hello|hey", s):
        return "سلام! 🌹 خوش اومدی. سؤالت رو بپرس یا از منو استفاده کن."
    if re.search(r"چطوری|خوبی|چطوری؟|how are you", s):
        return "من عالی‌ام! 😄 تو چطوری؟ چه کمکی ازم برمیاد؟"
    if re.search(r"اسمت|نامت|your name|کی هستی", s):
        return f"من {BOT_NAME} هستم 🤖 — دستیار هوشمند + پشتیبانی."
    if re.search(r"ساعت|time", s):
        return f"🕐 الان: {now_fa()} (به وقت تهران)"
    if re.search(r"تاریخ|امروز|چندمه|date", s):
        return f"📅 امروز: {now_fa()}"
    if re.search(r"ممنون|مرسی|thanks|thank", s):
        return "خواهش می‌کنم! 🙏 کاری داشتی در خدمتم."
    if re.search(r"خداحافظ|بای|bye", s):
        return "خداحافظ! 👋 هر وقت خواستی برگرد."
    if re.search(r"سازنده|کی ساخته|developer|سازندت", s):
        return f"سازنده و پشتیبان من: {ADMIN_USER} 👨‍💻"
    if re.search(r"چی کار|چیکار|چه کار|بلدی|abilities", s):
        return ("کارهایی که بلدم:\n💬 پاسخ به سؤالات (با کلید AI: هر موضوعی)\n"
                "🧮 ماشین‌حساب (مثلاً 12*(3+4))\n🕐 ساعت و تاریخ شمسی\n"
                "🆘 اتصال مستقیم به پشتیبانی\n👁 تحلیل عکس و 🎙 ویس (با کلید AI)")
    return None

# ---------------- هوش مصنوعی (اختیاری) ----------------
SYS = ("تو دستیار فارسی‌زبان MAFA BOT هستی. دقیق، کامل و روان به زبان کاربر جواب بده. "
       "کد را در بلوک کد مارک‌داون بگذار. اگر مطمئن نیستی صادقانه بگو.")

async def ai_chat(uid, text):
    msgs = [{"role": "system", "content": SYS}] + db.history(uid) + [{"role": "user", "content": text}]
    async with SEM:
        r = await HTTP.post(f"{AI_BASE}/chat/completions",
                            headers={"Authorization": f"Bearer {AI_KEY}"},
                            json={"model": AI_MODEL, "messages": msgs, "max_tokens": 1200})
    r.raise_for_status()
    db.bump("ai_calls")
    out = (r.json()["choices"][0]["message"].get("content") or "").strip()
    db.add_msg(uid, "user", text)
    db.add_msg(uid, "assistant", out)
    return out

async def ai_vision(uid, data, caption):
    import base64
    b64 = base64.b64encode(data).decode()
    msgs = [{"role": "user", "content": [
        {"type": "text", "text": caption or "این تصویر را کامل به فارسی توصیف و تحلیل کن."},
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]}]
    async with SEM:
        r = await HTTP.post(f"{AI_BASE}/chat/completions",
                            headers={"Authorization": f"Bearer {AI_KEY}"},
                            json={"model": AI_MODEL, "messages": msgs, "max_tokens": 1000})
    r.raise_for_status()
    db.bump("ai_calls")
    return r.json()["choices"][0]["message"]["content"].strip()

async def ai_stt(data, fname, mime):
    async with SEM:
        r = await HTTP.post(f"{AI_BASE}/audio/transcriptions",
                            headers={"Authorization": f"Bearer {AI_KEY}"},
                            files={"file": (fname, data, mime)},
                            data={"model": "whisper-1"})
    r.raise_for_status()
    return r.json().get("text", "").strip()

# ---------------- پشتیبانی ----------------
async def open_support(update, context):
    uid = update.effective_user.id
    db.ticket_open(uid)
    db.log(uid, "support", "بازکردن تیکت")
    context.user_data["mode"] = "support"
    st = db.kv("sup", "online")
    note = db.kv("sup_note", "")
    line = "🟢 پشتیبانی الان آنلاین است." if st == "online" else "🔴 پشتیبانی الان آفلاین است؛ پیامت ثبت می‌شود و به‌محض آنلاین‌شدن جواب می‌گیری."
    await update.effective_message.reply_text(
        f"🆘 گفت‌وگو با پشتیبانی\n{line}\n{note}\n\nپیامت را بنویس (متن/عکس/ویس/فایل). "
        f"پاسخ را همین‌جا می‌گیری.\nپشتیبان: {ADMIN_USER}", reply_markup=support_kb())

async def to_support(update, context, m):
    uid = update.effective_user.id
    u = update.effective_user
    db.ticket_open(uid)
    db.ticket_touch(uid)
    db.log(uid, "support", "پیام به پشتیبانی")
    head = (f"🎫 پیام پشتیبانی\n👤 {u.first_name or ''} "
            f"{'@' + u.username if u.username else ''}\n🆔 {uid}\n⏰ {now_fa()}\n"
            f"↩️ برای پاسخ، روی پیام کپی‌شده ریپلای کن.")
    try:
        await context.bot.send_message(ADMIN, head)
        cp = await context.bot.copy_message(ADMIN, m.chat_id, m.message_id)
        db.map_set(cp.message_id, uid)
        await m.reply_text("📨 به پشتیبانی رسید؛ منتظر پاسخ باش. 🙏", reply_markup=support_kb())
    except Exception as e:
        await m.reply_text(f"⚠️ ارسال به پشتیبانی ناموفق: {str(e)[:150]}")

async def relay_reply(update, context, target, m):
    try:
        await context.bot.send_message(target, "📨 پاسخ پشتیبانی:")
        await context.bot.copy_message(target, ADMIN, m.message_id)
        db.ticket_touch(target)
        db.log(target, "reply", "پاسخ پشتیبانی")
        await m.reply_text("✅ پاسخ ارسال شد.")
    except Forbidden:
        db.x("UPDATE users SET blocked=1 WHERE id=?", (target,))
        db.log(target, "leave", "مسدودکردن ربات")
        await m.reply_text("⚠️ کاربر ربات را مسدود کرده؛ ارسال نشد.")

async def fallback(update, context, m, note):
    context.user_data["last_mid"] = m.message_id
    await m.reply_text(note + "\nمی‌خواهی بفرستم به پشتیبانی تا انسان جواب بدهد؟", reply_markup=offer_kb())

# ---------------- هندلر پیام‌ها (همه‌چیز جواب دارد) ----------------
async def on_message(update, context):
    m = update.effective_message
    if not m or update.edited_message or m.chat.type != "private":
        return
    u = m.from_user
    db.upsert(u)
    db.touch(u.id)
    row = db.get(u.id)
    if row["banned"] and u.id != ADMIN:
        await m.reply_text("🚫 دسترسی شما مسدود است. اعتراض: " + ADMIN_USER)
        return

    # پاسخ ادمین به تیکت (ریپلای روی پیام کپی‌شده)
    if u.id == ADMIN and m.reply_to_message:
        target = db.map_get(m.reply_to_message.message_id)
        if target:
            await relay_reply(update, context, target, m)
            return

    mode = context.user_data.get("mode", "")

    # حالت‌های ادمین
    if u.id == ADMIN and mode.startswith("a_"):
        await admin_mode(update, context, m, mode)
        return

    # حالت پشتیبانی کاربر
    if mode == "support":
        await to_support(update, context, m)
        return

    # متن
    if m.text:
        t = m.text.strip()
        if re.search(r"پشتیبانی|support|ادمین", t, re.I):
            await open_support(update, context)
            return
        calc = safe_calc(t)
        if calc is not None:
            await m.reply_text(f"🧮 نتیجه: {calc}")
            return
        off = offline_answer(t)
        if off:
            await m.reply_text(off, reply_markup=back_kb())
            return
        if AI_KEY:
            last = context.user_data.get("t", 0)
            if asyncio.get_event_loop().time() - last < COOLDOWN:
                await m.reply_text("⏳ یکی‌یکی بفرست لطفاً.")
                return
            context.user_data["t"] = asyncio.get_event_loop().time()
            if db.charge(u.id) > DAILY_LIMIT:
                await fallback(update, context, m, "⛔ سهمیه امروزت تمام شد.")
                return
            wait = await m.reply_text("🧠 در حال فکر کردن...")
            try:
                out = await ai_chat(u.id, t)
                await wait.delete()
                await send_long(m, out)
                return
            except Exception as e:
                await wait.delete()
                await fallback(update, context, m, f"⚠️ سرویس AI جواب نداد ({str(e)[:100]}).")
                return
        await fallback(update, context, m, "🤖 برای پاسخ دقیق به این سؤال، کلید AI فعال نیست.")
        return

    # عکس
    if m.photo:
        if AI_KEY:
            wait = await m.reply_text("👁 در حال تحلیل عکس...")
            try:
                f = await m.photo[-1].get_file()
                data = bytes(await f.download_as_bytearray())
                out = await ai_vision(u.id, data, m.caption)
                await wait.delete()
                await send_long(m, out)
                return
            except Exception:
                await wait.delete()
        await fallback(update, context, m, "🖼 عکست را گرفتم.")
        return

    # ویس / صدا
    if m.voice or m.audio:
        if AI_KEY:
            wait = await m.reply_text("🎧 در حال تبدیل صدا به متن...")
            try:
                f = await (m.voice or m.audio).get_file()
                data = bytes(await f.download_as_bytearray())
                mime = "audio/ogg" if m.voice else (m.audio.mime_type or "audio/mpeg")
                fname = "voice.ogg" if m.voice else "audio.mp3"
                txt = await ai_stt(data, fname, mime)
                await wait.edit_text("📝 متن صوت:\n" + txt[:3500])
                out = await ai_chat(u.id, txt)
                await send_long(m, out)
                return
            except Exception:
                await wait.delete()
        await fallback(update, context, m, "🎙 پیامت صوتی را گرفتم.")
        return

    # فایل
    if m.document:
        await fallback(update, context, m, f"📁 فایل «{m.document.file_name or ''}» را گرفتم.")
        return

    # استیکر / دایس / لوکیشن / مخاطب / ویدیو / نظرسنجی
    if m.sticker:
        await m.reply_sticker(m.sticker.file_id)
        return
    if m.dice:
        await m.reply_dice(emoji=m.dice.emoji)
        return
    if m.location:
        await m.reply_text(f"📍 لوکیشنت را گرفتم: {m.location.latitude:.4f}, {m.location.longitude:.4f}",
                           reply_markup=offer_kb())
        context.user_data["last_mid"] = m.message_id
        return
    if m.contact:
        await m.reply_text(f"👤 مخاطب «{m.contact.first_name}» را گرفتم. ✅", reply_markup=offer_kb())
        context.user_data["last_mid"] = m.message_id
        return
    await fallback(update, context, m, "✅ پیامت را گرفتم.")

# ---------------- ورود / خروج ----------------
async def on_member(update, context):
    cm = update.my_chat_member
    if not cm or cm.chat.type != "private":
        return
    uid = cm.from_user.id
    new = cm.new_chat_member.status
    if new == "kicked":
        db.x("UPDATE users SET blocked=1 WHERE id=?", (uid,))
        db.log(uid, "leave", "مسدودکردن ربات (خروج)")
        if db.kv("nj", "1") == "1":
            await notify_admin(context, f"🔴 خروج: {cm.from_user.first_name} (🆔 {uid}) ربات را مسدود کرد.")
    elif new == "member":
        was = db.get(uid)
        db.x("UPDATE users SET blocked=0 WHERE id=?", (uid,))
        if was and was["blocked"]:
            db.log(uid, "back", "برگشت به ربات")
            if db.kv("nj", "1") == "1":
                await notify_admin(context, f"🔁 برگشت: {cm.from_user.first_name} (🆔 {uid})")

# ---------------- دستورها ----------------
async def cmd_start(update, context):
    u = update.effective_user
    if update.effective_chat.type != "private":
        return
    new = db.upsert(u)
    row = db.get(u.id)
    if new:
        db.log(u.id, "join", "کاربر جدید")
        if db.kv("nj", "1") == "1":
            n = db.one("SELECT COUNT(*) FROM users")
            await notify_admin(context, f"🟢 ورود کاربر جدید: {u.first_name} "
                               f"{'@' + u.username if u.username else ''} (🆔 {u.id})\n👥 کل: {n}")
    elif row["blocked"]:
        db.x("UPDATE users SET blocked=0 WHERE id=?", (u.id,))
        db.log(u.id, "back", "برگشت با /start")
    context.user_data["mode"] = ""
    args = context.args
    if args and args[0] == "support":
        await open_support(update, context)
        return
    await update.effective_message.reply_text(
        f"🤖 به {BOT_NAME} خوش آمدی!\n\n💬 سؤالت را بنویس\n🆘 پشتیبانی مستقیم\n"
        f"🧮 ماشین‌حساب و 🕐 تاریخ شمسی\n\nاز منو انتخاب کن 👇",
        reply_markup=main_kb(u.id))

async def cmd_help(update, context):
    await update.effective_message.reply_text(
        "📖 راهنما:\n/start منو\n/support پشتیبانی\n/clear پاک‌کردن حافظه\n/stop خروج\n/id شناسه تو\n"
        "هر متنی بفرستی جواب می‌گیری؛ اگر جواب دقیق نبود، به پشتیبانی وصل می‌شوی.\n"
        "ادمین: /admin /status /to /close /ban /unban /whois /stats", reply_markup=back_kb())

async def cmd_menu(update, context):
    context.user_data["mode"] = ""
    await update.effective_message.reply_text("📋 منوی اصلی:", reply_markup=main_kb(update.effective_user.id))

async def cmd_cancel(update, context):
    context.user_data["mode"] = ""
    await update.effective_message.reply_text("✅ از حالت فعلی خارج شدی.", reply_markup=main_kb(update.effective_user.id))

async def cmd_clear(update, context):
    db.clear(update.effective_user.id)
    await update.effective_message.reply_text("🗑 حافظه مکالمه پاک شد.", reply_markup=back_kb())

async def cmd_id(update, context):
    await update.effective_message.reply_text(f"🆔 شناسه تو: {update.effective_user.id}")

async def cmd_stop(update, context):
    uid = update.effective_user.id
    db.x("UPDATE users SET blocked=1 WHERE id=?", (uid,))
    db.log(uid, "leave", "خروج دستی با /stop")
    await update.effective_message.reply_text("👋 خارج شدی. هر وقت برگشتی /start بزن.")

async def cmd_support(update, context):
    await open_support(update, context)

def admin_only(f):
    async def w(update, context):
        if update.effective_user.id != ADMIN:
            await update.effective_message.reply_text("⛔ فقط ادمین.")
            return
        await f(update, context)
    return w

@admin_only
async def cmd_admin(update, context):
    await update.effective_message.reply_text("🛠 پنل مدیریت:", reply_markup=admin_kb())

@admin_only
async def cmd_status(update, context):
    a = context.args
    if not a or a[0] not in ("online", "offline"):
        await update.effective_message.reply_text("فرمت: /status online|offline [یادداشت]")
        return
    db.setkv("sup", a[0])
    db.setkv("sup_note", " ".join(a[1:]))
    await update.effective_message.reply_text("✅ وضعیت پشتیبانی: " + a[0])

@admin_only
async def cmd_to(update, context):
    if len(context.args) < 2:
        await update.effective_message.reply_text("فرمت: /to شناسه متن")
        return
    try:
        target = int(context.args[0])
        await context.bot.send_message(target, "📨 پیام از پشتیبانی:\n" + " ".join(context.args[1:]))
        await update.effective_message.reply_text("✅ ارسال شد.")
    except Exception as e:
        await update.effective_message.reply_text(f"⚠️ {str(e)[:150]}")

@admin_only
async def cmd_close(update, context):
    if not context.args:
        await update.effective_message.reply_text("فرمت: /close شناسه")
        return
    uid = int(context.args[0])
    db.ticket_close(uid)
    await update.effective_message.reply_text("✅ تیکت بسته شد.")
    try:
        await context.bot.send_message(uid, "🔚 تیکت پشتیبانی بسته شد. برای پیام جدید /support بزن.")
    except Exception:
        pass

@admin_only
async def cmd_ban(update, context):
    if not context.args:
        await update.effective_message.reply_text("فرمت: /ban شناسه")
        return
    uid = int(context.args[0])
    if uid == ADMIN:
        await update.effective_message.reply_text("نمی‌شود خودت را مسدود کنی!")
        return
    db.x("UPDATE users SET banned=1 WHERE id=?", (uid,))
    db.log(uid, "ban", "مسدودسازی")
    await update.effective_message.reply_text("🚫 مسدود شد.")

@admin_only
async def cmd_unban(update, context):
    if not context.args:
        await update.effective_message.reply_text("فرمت: /unban شناسه")
        return
    db.x("UPDATE users SET banned=0 WHERE id=?", (int(context.args[0]),))
    db.log(int(context.args[0]), "unban", "آزادسازی")
    await update.effective_message.reply_text("✅ آزاد شد.")

@admin_only
async def cmd_whois(update, context):
    if not context.args:
        await update.effective_message.reply_text("فرمت: /whois شناسه")
        return
    r = db.get(int(context.args[0]))
    if not r:
        await update.effective_message.reply_text("کاربر یافت نشد.")
        return
    await update.effective_message.reply_text(
        f"👤 {r['name']} {'@' + r['username'] if r['username'] else ''}\n🆔 {r['id']}\n"
        f"🟢 عضویت: {fa_time(r['joined'])}\n👁 آخرین بازدید: {fa_time(r['last_seen'])}\n"
        f"📨 پیام‌ها: {r['total']}\n🚫 مسدود ربات: {'بله' if r['blocked'] else 'خیر'} | بن: {'بله' if r['banned'] else 'خیر'}")

@admin_only
async def cmd_stats(update, context):
    await update.effective_message.reply_text(stats_text())

def stats_text():
    t = today()
    return (f"📊 آمار {BOT_NAME}\n\n"
            f"👥 کل کاربران: {db.one('SELECT COUNT(*) FROM users')}\n"
            f"🟢 فعال امروز: {db.one('SELECT COUNT(*) FROM users WHERE last_seen LIKE ?', (t + '%',))}\n"
            f"🔴 مسدودکننده‌ها: {db.one('SELECT COUNT(*) FROM users WHERE blocked=1')}\n"
            f"🚫 بن‌شده‌ها: {db.one('SELECT COUNT(*) FROM users WHERE banned=1')}\n"
            f"📨 کل پیام‌ها: {db.one('SELECT COALESCE(SUM(total),0) FROM users')}\n"
            f"🎫 تیکت باز: {db.one('SELECT COUNT(*) FROM tickets WHERE status=\"open\"')}\n"
            f"🤖 درخواست AI: {db.kv('ai_calls', '0')}\n"
            f"⚠️ خطاها: {db.one('SELECT COUNT(*) FROM events WHERE kind=\"error\"')}\n"
            f"⏰ {now_fa()}")

def events_text():
    fa = {"join": "🟢 ورود", "leave": "🔴 خروج", "back": "🔁 برگشت", "support": "🎫 تیکت",
          "reply": "📨 پاسخ", "bc": "📣 همگانی", "error": "⚠️ خطا", "ban": "🚫 بن", "unban": "✅ آزاد"}
    lines = ["📋 گزارش ورود/خروج و رویدادها:\n"]
    for e in db.events(14):
        lines.append(f"{fa.get(e['kind'], e['kind'])} | 🆔 {e['uid']} | {fa_time(e['ts'])} | {e['info']}")
    return "\n".join(lines)

# ---------------- حالت‌های متنی ادمین ----------------
async def admin_mode(update, context, m, mode):
    t = (m.text or "").strip()
    context.user_data["mode"] = ""
    if mode == "a_bc":
        if not t:
            await m.reply_text("متن خالی بود. لغو شد.")
            return
        context.user_data["bc"] = t
        await m.reply_text("📣 پیش‌نمایش پیام همگانی:\n\n" + t[:1000], reply_markup=bc_kb())
        return
    if not t.isdigit():
        await m.reply_text("⚠️ باید شناسه عددی یا عدد بفرستی.")
        return
    uid = int(t)
    if mode == "a_ban":
        if uid == ADMIN:
            await m.reply_text("نمی‌شود خودت را مسدود کنی!")
            return
        db.x("UPDATE users SET banned=1 WHERE id=?", (uid,))
        db.log(uid, "ban", "مسدودسازی")
        await m.reply_text(f"🚫 {uid} مسدود شد.")
    elif mode == "a_unban":
        db.x("UPDATE users SET banned=0 WHERE id=?", (uid,))
        db.log(uid, "unban", "آزادسازی")
        await m.reply_text(f"✅ {uid} آزاد شد.")
    elif mode == "a_whois":
        context.args = [t]
        await cmd_whois(update, context)
    elif mode == "a_limit":
        db.setkv("limit", t)
        await m.reply_text(f"✅ سقف روزانه: {t}")

async def do_broadcast(context, text, chat_id):
    ids = [r["id"] for r in db.rows("SELECT id FROM users WHERE blocked=0 AND banned=0")]
    ok = fail = 0
    for uid in ids:
        try:
            await context.bot.send_message(uid, "📣 پیام همگانی:\n\n" + text)
            ok += 1
        except RetryAfter as e:
            await asyncio.sleep(e.retry_after + 1)
            try:
                await context.bot.send_message(uid, text)
                ok += 1
            except Exception:
                fail += 1
        except Forbidden:
            db.x("UPDATE users SET blocked=1 WHERE id=?", (uid,))
            db.log(uid, "leave", "مسدود هنگام همگانی")
            fail += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.12)   # سبک برای سرور ضعیف
    db.log(ADMIN, "bc", f"موفق {ok} ناموفق {fail}")
    await context.bot.send_message(chat_id, f"📣 پایان همگانی:\n✅ موفق: {ok}\n❌ ناموفق: {fail}")

# ---------------- دکمه‌ها ----------------
async def on_callback(update, context):
    q = update.callback_query
    try:
        await q.answer()
    except Exception:
        pass
    d = q.data
    uid = update.effective_user.id
    db.upsert(update.effective_user)

    if d == "m:main":
        context.user_data["mode"] = ""
        await q.edit_message_text("📋 منوی اصلی:", reply_markup=main_kb(uid))
    elif d == "m:chat":
        context.user_data["mode"] = ""
        await q.edit_message_text("💬 سؤالت را بنویس؛ همین‌طوری پیام بده جواب می‌گیری.", reply_markup=back_kb())
    elif d == "m:support":
        await q.edit_message_text("🆘 در حال اتصال به پشتیبانی...")
        await open_support(update, context)
    elif d == "sup:close":
        context.user_data["mode"] = ""
        db.ticket_close(uid)
        await q.edit_message_text("🔚 گفت‌وگو با پشتیبانی پایان یافت.", reply_markup=main_kb(uid))
    elif d == "m:mem":
        n = db.one("SELECT COUNT(*) FROM msgs WHERE uid=?", (uid,))
        await q.edit_message_text(f"🧠 حافظه مکالمه: {n} پیام",
                                  reply_markup=kb([[("🗑 پاک‌کردن", "mem:clear")], [("🔙 منو", "m:main")]]))
    elif d == "mem:clear":
        db.clear(uid)
        await q.edit_message_text("🗑 حافظه پاک شد.", reply_markup=back_kb())
    elif d == "m:help":
        await q.edit_message_text("📖 هر متنی بفرستی جواب می‌گیری؛ عکس/ویس هم بفرستی تحلیل یا به پشتیبانی می‌رود.\n/support پشتیبانی | /clear حافظه | /stop خروج", reply_markup=back_kb())
    elif d == "ask:sup":
        mid = context.user_data.get("last_mid")
        if not mid:
            await q.edit_message_text("پیامی برای ارسال نیست.", reply_markup=back_kb())
            return
        db.ticket_open(uid)
        await context.bot.send_message(ADMIN, f"🎫 ارجاع به پشتیبانی از 🆔 {uid} ({update.effective_user.first_name}) — ریپلای کن:")
        cp = await context.bot.copy_message(ADMIN, uid, mid)
        db.map_set(cp.message_id, uid)
        db.log(uid, "support", "ارجاع پیام")
        await q.edit_message_text("📨 به پشتیبانی ارسال شد؛ جواب را همین‌جا می‌گیری.", reply_markup=support_kb())
        context.user_data["mode"] = "support"
    elif d == "m:admin" and uid == ADMIN:
        await q.edit_message_text("🛠 پنل مدیریت:", reply_markup=admin_kb())
    elif d.startswith("a:") and uid == ADMIN:
        k = d[2:]
        if k == "stats":
            await q.edit_message_text(stats_text(), reply_markup=admin_kb())
        elif k == "users":
            lines = ["👥 کاربران اخیر:\n"]
            for r in db.rows("SELECT * FROM users ORDER BY last_seen DESC LIMIT 10"):
                lines.append(f"{'🔴' if r['blocked'] else '🟢'} {r['name']} | 🆔 {r['id']} | {fa_time(r['last_seen'])}")
            await q.edit_message_text("\n".join(lines), reply_markup=admin_kb())
        elif k == "events":
            await q.edit_message_text(events_text(), reply_markup=admin_kb())
        elif k == "tickets":
            ts = db.tickets_open()
            lines = ["🎫 تیکت‌های باز:\n"] + [f"🆔 {t['uid']} | آخرین: {fa_time(t['last'])} | بستن: /close {t['uid']}" for t in ts]
            await q.edit_message_text("\n".join(lines) if ts else "تیکت بازی نیست.", reply_markup=admin_kb())
        elif k == "status":
            db.setkv("sup", "offline" if db.kv("sup", "online") == "online" else "online")
            await q.edit_message_text("🛠 پنل مدیریت:", reply_markup=admin_kb())
        elif k == "nj":
            db.setkv("nj", "0" if db.kv("nj", "1") == "1" else "1")
            await q.edit_message_text("🛠 پنل مدیریت:", reply_markup=admin_kb())
        elif k in ("bc", "ban", "unban", "whois", "limit"):
            context.user_data["mode"] = "a_" + k
            txt = {"bc": "📣 متن پیام همگانی را بفرست:", "ban": "🚫 شناسه کاربر برای مسدودسازی:",
                   "unban": "✅ شناسه کاربر برای آزادسازی:", "whois": "🔎 شناسه کاربر:",
                   "limit": "⚙️ عدد سقف روزانه را بفرست:"}[k]
            await q.edit_message_text(txt, reply_markup=back_kb())
    elif d == "bc:yes" and uid == ADMIN:
        text = context.user_data.pop("bc", None)
        if not text:
            await q.edit_message_text("متنی نبود.")
            return
        if context.bot_data.get("bc_busy"):
            await q.edit_message_text("⏳ همگانی قبلی در حال اجراست.")
            return
        context.bot_data["bc_busy"] = True
        await q.edit_message_text("📣 ارسال شروع شد...")
        async def run():
            try:
                await do_broadcast(context, text, uid)
            finally:
                context.bot_data["bc_busy"] = False
        context.application.create_task(run())
    elif d == "bc:no" and uid == ADMIN:
        context.user_data.pop("bc", None)
        await q.edit_message_text("❌ لغو شد.", reply_markup=admin_kb())

async def cmd_unknown(update, context):
    await update.effective_message.reply_text("🤔 این دستور را نمی‌شناسم. /help را ببین.", reply_markup=back_kb())

# ---------------- خطا / راه‌اندازی ----------------
async def on_error(update, context):
    logging.exception("خطا", exc_info=context.error)
    db.log(update.effective_user.id if update and update.effective_user else 0,
           "error", str(context.error)[:200])
    if update and update.effective_message:
        try:
            await update.effective_message.reply_text("⚠️ یک خطای داخلی رخ داد؛ ثبت شد.")
        except Exception:
            pass

async def post_init(app):
    global HTTP
    HTTP = httpx.AsyncClient(timeout=60)
    await app.bot.set_my_commands([
        BotCommand("start", "منوی اصلی"), BotCommand("support", "پشتیبانی"),
        BotCommand("help", "راهنما"), BotCommand("clear", "پاک‌کردن حافظه"),
        BotCommand("id", "شناسه من"), BotCommand("stop", "خروج"), BotCommand("admin", "پنل مدیریت")])
    port = int(os.getenv("PORT", "0"))
    if port:
        async def health(r, w):
            await r.read(1024)
            w.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK")
            await w.drain()
            w.close()
        app.bot_data["health"] = await asyncio.start_server(health, "0.0.0.0", port)
    await notify_admin(app, f"🤖 {BOT_NAME} روشن شد.\n🧠 AI: {'فعال' if AI_KEY else 'آفلاین (ارجاع به پشتیبانی)'}\n⏰ {now_fa()}")

async def post_shutdown(app):
    if HTTP:
        await HTTP.aclose()

def main():
    app = (Application.builder().token(TOKEN).concurrent_updates(8)
           .post_init(post_init).post_shutdown(post_shutdown).build())
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("menu", cmd_menu))
    app.add_handler(CommandHandler("cancel", cmd_cancel))
    app.add_handler(CommandHandler("clear", cmd_clear))
    app.add_handler(CommandHandler("id", cmd_id))
    app.add_handler(CommandHandler("stop", cmd_stop))
    app.add_handler(CommandHandler("support", cmd_support))
    app.add_handler(CommandHandler("admin", cmd_admin))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("to", cmd_to))
    app.add_handler(CommandHandler("close", cmd_close))
    app.add_handler(CommandHandler("ban", cmd_ban))
    app.add_handler(CommandHandler("unban", cmd_unban))
    app.add_handler(CommandHandler("whois", cmd_whois))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(ChatMemberHandler(on_member, ChatMemberHandler.MY_CHAT_MEMBER))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND & ~filters.StatusUpdate.ALL, on_message))
    app.add_handler(MessageHandler(filters.COMMAND, cmd_unknown))
    app.add_error_handler(on_error)
    logging.info("🤖 %s در حال اجراست...", BOT_NAME)
    app.run_polling(allowed_updates=[Update.MESSAGE, Update.CALLBACK_QUERY, Update.MY_CHAT_MEMBER],
                    drop_pending_updates=True)

if __name__ == "__main__":
    main()
