import asyncio, json, random, os, logging, html, time, urllib.parse
from aiohttp import web
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto
from telegram.constants import ParseMode
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.INFO)

BOT_TOKEN = os.environ.get("BOT_TOKEN", "9148164338:AAEBZS7ysGiMnl5v6LtXgeeU5TnQ4Nf7SDs")
WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "").rstrip("/")
PORT = int(os.environ.get("PORT", 8080))

CONFIG_FILE = "bot_config.json"
STATS_FILE = "mafia_stats.json"
SUPPORT_FILE = "support_data.json"
GAME_FILE = "mafia_data.json"

config = {"admin_id": 0, "channel": "", "link": "", "force_join": False, "banned": []}
stats, games, user_game = {}, {}, {}
tickets, msg_map, user_active_ticket, admin_pending_reply = {}, {}, {}, {}
next_ticket_id = 1001

NIGHT_TIME, DAY_TIME, VOTE_TIME, RUNOFF_TIME = 90, 90, 90, 45
AI_RATE_LIMIT_HOUR = 20

AI_MODELS = {
    "flux": "🎨 فلوکس (بهترین)",
    "turbo": "⚡ توربو (سریع)",
    "flux-realism": "📷 واقع‌گرا",
    "flux-anime": "🎌 انیمه",
    "flux-3d": "🧊 سه‌بعدی",
    "any-dark": "🌑 دارک",
}
user_ai_model = {}
user_ai_calls = {}

KARAJI_SYSTEM = """تو یه رفیق کرجی هستی، خودمونی و باحال. لحنت خیابونی و لاتیه ولی مهربون.
از کلمات «داداش»، «رفیق»، «حاجی»، «مشتی»، «پدر»، «بزن بریم»، «خفن»، «آقا» استفاده می‌کنی.
جواب‌هات کوتاه و باحاله، حداکثر ۲-۳ خط. اگه سوال جدی پرسیدن، جدی ولی خودمونی جواب بده.
هیچ‌وقت خودت رو هوش مصنوعی معرفی نکن، تو فقط یه داداش کرجی هستی.
اگه کسی گفت عکس یا ویدیو بساز، بگو: «داداش بگو عکس یه چیزی بساز، خودم برات می‌سازم!»
سر حرف مردم نذار، رفیق باش. اگه کسی از بازی مافیا پرسید، راهنمایی کن با /guide و /newgame."""

def esc(t): return html.escape(str(t))
def bar(rem, total, width=10):
    ratio = max(0.0, min(1.0, rem / max(total, 1)))
    return "🟩" * int(round(ratio * width)) + "⬛" * (width - int(round(ratio * width)))

def _load(path, default):
    if not os.path.exists(path): return default
    try:
        with open(path, "r", encoding="utf-8") as f: return json.load(f)
    except: return default

def _save(path, data):
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception as e: logging.warning(f"save err {path}: {e}")

def save_config(): _save(CONFIG_FILE, config)
def save_stats(): _save(STATS_FILE, stats)
def save_support():
    _save(SUPPORT_FILE, {"next_ticket_id": next_ticket_id, "tickets": tickets,
        "user_active_ticket": {str(k): v for k, v in user_active_ticket.items()}})
def save_games():
    _save(GAME_FILE, {str(cid): g.to_dict() for cid, g in games.items() if cid > 0})

def load_all():
    global stats, tickets, user_active_ticket, next_ticket_id
    config.update(_load(CONFIG_FILE, {}))
    if "banned" not in config: config["banned"] = []
    stats = _load(STATS_FILE, {})
    s = _load(SUPPORT_FILE, {})
    tickets = s.get("tickets", {})
    next_ticket_id = int(s.get("next_ticket_id", 1001))
    user_active_ticket = {int(k): v for k, v in s.get("user_active_ticket", {}).items()}
    for cid, d in _load(GAME_FILE, {}).items():
        try:
            g = Game.from_dict(d); games[int(cid)] = g
            for u in g.players:
                if u > 0: user_game[u] = int(cid)
        except: pass

def is_admin(uid): return uid == config.get("admin_id", 0)
def is_banned(uid): return uid in config.get("banned", [])

def track_user(uid, user_obj):
    k = str(uid)
    now = int(time.time())
    if k not in stats:
        stats[k] = {"name": user_obj.first_name or "ناشناس", "username": user_obj.username or "",
            "wins": 0, "games": 0, "coins": 0, "messages": 0, "ai_calls": 0,
            "tickets": 0, "first_seen": now, "last_seen": now}
    else:
        if user_obj.first_name: stats[k]["name"] = user_obj.first_name
        if user_obj.username: stats[k]["username"] = user_obj.username
    stats[k]["messages"] = stats[k].get("messages", 0) + 1
    stats[k]["last_seen"] = now

def record_stats(uid, name, won):
    if uid < 0: return
    k = str(uid)
    if k not in stats:
        stats[k] = {"name": name, "username": "", "wins": 0, "games": 0, "coins": 0,
            "messages": 0, "ai_calls": 0, "tickets": 0,
            "first_seen": int(time.time()), "last_seen": int(time.time())}
    stats[k]["name"] = name
    stats[k]["games"] = stats[k].get("games", 0) + 1
    if won:
        stats[k]["wins"] = stats[k].get("wins", 0) + 1
        stats[k]["coins"] = stats[k].get("coins", 0) + 10
    else:
        stats[k]["coins"] = stats[k].get("coins", 0) + 2
    save_stats()

def get_rank(w):
    if w >= 20: return "👑 افسانه مافیا"
    if w >= 10: return "🕶️ پدرخوانده"
    if w >= 5: return "🔥 کاپو"
    if w >= 2: return "🔫 سرباز"
    return "🐣 تازه‌کار"

def check_ai_rate(uid):
    if is_admin(uid): return True, 999
    now = time.time()
    calls = user_ai_calls.get(uid, [])
    calls = [t for t in calls if now - t < 3600]
    user_ai_calls[uid] = calls
    if len(calls) >= AI_RATE_LIMIT_HOUR: return False, 0
    calls.append(now)
    return True, AI_RATE_LIMIT_HOUR - len(calls)

async def safe_send(bot, chat_id, text, **kw):
    try: return await bot.send_message(chat_id, text, parse_mode=ParseMode.HTML, **kw)
    except Exception as e: logging.warning(f"send fail {chat_id}: {e}"); return None

async def safe_edit(bot, chat_id, msg_id, text, **kw):
    try: return await bot.edit_message_text(chat_id=chat_id, message_id=msg_id, text=text, parse_mode=ParseMode.HTML, **kw)
    except: return None

async def is_joined(bot, uid):
    if not config.get("force_join") or not config.get("channel"): return True
    if is_admin(uid): return True
    try:
        m = await bot.get_chat_member(config["channel"], uid)
        return m.status in ("member", "administrator", "creator")
    except Exception as e:
        logging.warning(f"force_join err: {e}"); return False

def gate_text():
    return "🔒 <b>عضویت اجباری!</b>\n<blockquote>داداش اول عضو کانالمون شو، بعد بیا تو بازی!</blockquote>"

def gate_kb():
    rows = []
    if config.get("link"): rows.append([InlineKeyboardButton("📢 عضویت در کانال", url=config["link"])])
    rows.append([InlineKeyboardButton("✅ عضو شدم", callback_data="fj:check")])
    return InlineKeyboardMarkup(rows)

# ═══════════════════════════════════════
# 🎨 هوش مصنوعی
# ═══════════════════════════════════════

def _detect_ai(text):
    t = (text or "").strip().lower()
    if not t: return False, False, None
    vid_kw = ["ویدیو بساز", "ویدئو بساز", "انیمیشن بساز", "فیلم بساز", "make video", "make animation"]
    img_kw = ["عکس بساز", "عکس از", "تصویر بساز", "تصویر از", "عکس بکش", "draw ", "generate image",
              "make image", "make a picture", "عکس پروفایل", "سلفی بساز"]
    is_vid = any(k in t for k in vid_kw)
    is_img = any(k in t for k in img_kw)
    if not (is_img or is_vid) and any(k in t for k in ["بساز", "درست کن", "بکش"]):
        vis = ["عکس", "تصویر", "پروفایل", "نقش", "سلفی", "فتو", "سالن", "منظره", "شیر",
               "دختر", "پسر", "ماشین", "غذا", "حیوان", "پرتره", "anime", "wallpaper",
               "picture", "image", "photo", "portrait", "landscape"]
        if any(k in t for k in vis): is_img = True
    if not (is_img or is_vid): return False, False, None
    p = text.strip()
    for w in sorted(["عکس بساز", "عکس از", "تصویر بساز", "تصویر از", "بکش", "برام", "برای من",
                    "یه عکس", "یک عکس", "یه تصویر", "یک تصویر", "یه", "یک", "بساز", "درست کن", "بکن"],
                    key=len, reverse=True):
        p = p.replace(w, " ")
    p = " ".join(p.split()).strip()
    if len(p) < 3: return False, False, None
    return is_img, is_vid, p

async def _fetch_ai_image(prompt, model="flux", w=1024, h=1024, seed=None):
    url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(prompt)}?width={w}&height={h}&model={model}&nologo=true&enhance=true"
    if seed is not None: url += f"&seed={seed}"
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get(url, timeout=aiohttp.ClientTimeout(total=150)) as r:
                if r.status == 200: return await r.read(), None
                return None, f"HTTP {r.status}"
    except asyncio.TimeoutError: return None, "زمان تمام شد"
    except Exception as e: return None, str(e)

async def _do_ai_image(update, ctx, prompt, is_video=False):
    uid = update.effective_user.id
    chat_id = update.effective_chat.id
    ok, rem = check_ai_rate(uid)
    if not ok:
        return await update.message.reply_text(
            "🥵 <b>داداش زیاده روی کردی!</b>\n<blockquote>سهمت تموم شد. تا یه ساعت دیگه صبر کن رفیق.</blockquote>",
            parse_mode=ParseMode.HTML)
    model = user_ai_model.get(uid, "flux")
    m = await update.message.reply_text(
        f"🎨 <b>دارم می‌سازم داداش...</b>\n<blockquote>📝 {esc(prompt)}\n🎯 مدل: {AI_MODELS.get(model, model)}\n⏳ ۲۰-۴۰ ثانیه صبر کن</blockquote>",
        parse_mode=ParseMode.HTML)
    try:
        if is_video:
            frames = []
            for i in range(4):
                b, _ = await _fetch_ai_image(prompt + f", motion frame {i+1}, cinematic", model=model, seed=random.randint(1, 999999))
                if b: frames.append(b)
            if not frames:
                return await m.edit_text("❌ خطا داد داداش، دوباره امتحان کن.")
            await m.delete()
            await ctx.bot.send_media_group(chat_id, media=[InputMediaPhoto(f) for f in frames])
            await ctx.bot.send_message(chat_id,
                f"🎬 <b>انیمیشن ۴ فریمی حاضره!</b>\n<blockquote>📝 {esc(prompt)}</blockquote>",
                parse_mode=ParseMode.HTML)
        else:
            b, e = await _fetch_ai_image(prompt, model=model)
            if not b:
                return await m.edit_text(f"❌ خطا: {esc(e)}\n<blockquote>دوباره امتحان کن.</blockquote>", parse_mode=ParseMode.HTML)
            await m.delete()
            await ctx.bot.send_photo(chat_id, photo=b,
                caption=f"🎨 <b>ساخته شد داداش!</b>\n<blockquote>📝 {esc(prompt)}\n🎯 {AI_MODELS.get(model, model)}</blockquote>\n💡 /model برای مدل دیگه",
                parse_mode=ParseMode.HTML)
        stats.setdefault(str(uid), {}).setdefault("ai_calls", 0)
        stats[str(uid)]["ai_calls"] += 1
        save_stats()
    except Exception as e:
        await safe_edit(ctx.bot, chat_id, m.message_id, f"❌ خطا: {esc(e)}")

async def _do_ai_chat(update, ctx, user_text):
    uid = update.effective_user.id
    ok, rem = check_ai_rate(uid)
    if not ok:
        return await update.message.reply_text(
            "🥵 <b>داداش زیاده حرف زدی!</b>\n<blockquote>یه ساعت صبر کن، بعد باز بیا گپ بزنیم.</blockquote>",
            parse_mode=ParseMode.HTML)
    thinking = await update.message.reply_text("💭 یه لحظه...")
    try:
        async with aiohttp.ClientSession() as s:
            payload = {"model": "openai",
                "messages": [{"role": "system", "content": KARAJI_SYSTEM},
                             {"role": "user", "content": user_text}]}
            async with s.post("https://text.pollinations.ai/openai", json=payload,
                              timeout=aiohttp.ClientTimeout(total=60)) as r:
                if r.status != 200:
                    return await thinking.edit_text(f"❌ خطا در پاسخ: {r.status}")
                data = await r.json()
                reply = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                if not reply:
                    return await thinking.edit_text("🤔 جوابی نیومد داداش، دوباره بگو.")
                reply = reply.strip()[:4000]
                await thinking.edit_text(reply)
                stats.setdefault(str(uid), {}).setdefault("ai_calls", 0)
                stats[str(uid)]["ai_calls"] += 1
                save_stats()
    except Exception as e:
        await thinking.edit_text(f"❌ خطا: {esc(e)}")

async def cmd_ai(update, ctx):
    parts = update.message.text.split(maxsplit=1)
    if len(parts) < 2:
        return await update.message.reply_text(
            "🎨 <b>عکس/ویدیو بساز!</b>\n"
            "<blockquote>مثال:\n<code>/ai دخترونه با نور نئون</code>\n"
            "<code>/ai a lion with crown, cinematic</code>\n"
            "<code>/ai سالن لوکس مدرن</code>\n"
            "<code>/ai رقص آتش، انیمیشن</code></blockquote>\n"
            "🎯 مدل: /model",
            parse_mode=ParseMode.HTML)
    prompt = parts[1].strip()
    is_video = any(k in prompt.lower() for k in ["ویدیو", "انیمیشن", "فیلم", "video", "animate"])
    await _do_ai_image(update, ctx, prompt, is_video=is_video)

async def cmd_model(update, ctx):
    kb = InlineKeyboardMarkup([[InlineKeyboardButton(lbl, callback_data=f"aimodel:{k}")] for k, lbl in AI_MODELS.items()])
    await update.message.reply_text("🎨 <b>مدل AI:</b>", parse_mode=ParseMode.HTML, reply_markup=kb)

# ═══════════════════════════════════════
# 🎭 بازی مافیا
# ═══════════════════════════════════════

ROLES = {
    "رئیس مافیا": ("mafia", "👑", "فرمانده مافیا. یک بار سایه سیاه برای حذف دو نفر."),
    "مافیا": ("mafia", "🔫", "سرباز مافیا. هر شب با تیمت همکاری می‌کنی."),
    "دکتر": ("city", "💉", "هر شب یک نفر را درمان می‌کنی."),
    "کارآگاه": ("city", "🕵️‍♂️", "هر شب استعلام یک نفر."),
    "تک‌تیرانداز": ("city", "🎯", "یک بار شلیک؛ اشتباه بزنی خودت می‌میری."),
    "محافظ": ("city", "🛡️", "هر شب محافظت از یک نفر."),
    "جادوگر": ("city", "🔮", "یک بار نجات و یک بار سم."),
    "قاضی": ("city", "⚖️", "هر شب یک نفر را محکوم به سکوت می‌کنی."),
    "دلقک": ("jester", "🃏", "با رأی مردم حذف بشی، انفرادی می‌بری!"),
    "شهروند": ("city", "👤", "اکشن شبانه نداری."),
}

DIST = {
    6:  ["رئیس مافیا","دکتر","کارآگاه","شهروند","شهروند","شهروند"],
    7:  ["رئیس مافیا","دکتر","کارآگاه","تک‌تیرانداز","شهروند","شهروند","شهروند"],
    8:  ["رئیس مافیا","مافیا","دکتر","کارآگاه","تک‌تیرانداز","محافظ","جادوگر","شهروند"],
    9:  ["رئیس مافیا","مافیا","دکتر","کارآگاه","تک‌تیرانداز","محافظ","جادوگر","دلقک","شهروند"],
    10: ["رئیس مافیا","مافیا","مافیا","دکتر","کارآگاه","تک‌تیرانداز","محافظ","جادوگر","دلقک","شهروند"],
    11: ["رئیس مافیا","مافیا","مافیا","دکتر","کارآگاه","تک‌تیرانداز","محافظ","جادوگر","قاضی","دلقک","شهروند"],
    12: ["رئیس مافیا","مافیا","مافیا","دکتر","کارآگاه","تک‌تیرانداز","محافظ","جادوگر","قاضی","دلقک","شهروند","شهروند"],
    13: ["رئیس مافیا","مافیا","مافیا","مافیا","دکتر","کارآگاه","تک‌تیرانداز","محافظ","جادوگر","قاضی","دلقک","شهروند","شهروند"],
    14: ["رئیس مافیا","مافیا","مافیا","مافیا","دکتر","کارآگاه","تک‌تیرانداز","محافظ","جادوگر","قاضی","دلقک","شهروند","شهروند","شهروند"],
    15: ["رئیس مافیا","مافیا","مافیا","مافیا","دکتر","کارآگاه","تک‌تیرانداز","محافظ","جادوگر","قاضی","دلقک","شهروند","شهروند","شهروند","شهروند"],
}

BOT_NAMES = ["🦅 کاوه","🐍 سارا","🐺 رضا","🦂 مریم","🐉 آرش","🦈 بهرام","🦊 نگار","🐊 سام","🦉 پارسا","🐆 لیلا"]

class Game:
    def __init__(self, chat_id, host_id):
        self.chat_id, self.host_id = chat_id, host_id
        self.players, self.state, self.day = {}, "lobby", 1
        self.phase_id, self.timer_msg_id = 0, None
        self.actions, self.night_done, self.votes = {}, set(), {}
        self.vote_eligible, self.silenced, self.runoff_candidates = set(), set(), []
        self.shadow_used = self.sniper_used = self.witch_heal_used = self.witch_poison_used = False
        self.last_doc = self.last_guard = None
        self.is_offline = chat_id < 0

    def main_chat(self): return self.host_id if self.chat_id < 0 else self.chat_id
    def alive(self): return {u:p for u,p in self.players.items() if p["alive"]}
    def alive_mafia(self): return {u:p for u,p in self.alive().items() if p["team"]=="mafia"}
    def alive_city(self): return {u:p for u,p in self.alive().items() if p["team"]=="city"}
    def alive_jester(self): return {u:p for u,p in self.alive().items() if p["team"]=="jester"}

    def winner(self):
        m, c, j = len(self.alive_mafia()), len(self.alive_city()), len(self.alive_jester())
        if m == 0: return "city"
        if m >= (c + j): return "mafia"
        return None

    def to_dict(self):
        return {"chat_id": self.chat_id, "host_id": self.host_id,
            "players": {str(k): v for k, v in self.players.items()},
            "state": self.state, "day": self.day,
            "shadow_used": self.shadow_used, "sniper_used": self.sniper_used,
            "witch_heal_used": self.witch_heal_used, "witch_poison_used": self.witch_poison_used,
            "last_doc": self.last_doc, "last_guard": self.last_guard, "is_offline": self.is_offline}

    @staticmethod
    def from_dict(d):
        g = Game(int(d["chat_id"]), int(d["host_id"]))
        g.players = {int(k): v for k, v in d["players"].items()}
        g.state, g.day = d["state"], d["day"]
        g.shadow_used, g.sniper_used = d["shadow_used"], d["sniper_used"]
        g.witch_heal_used, g.witch_poison_used = d["witch_heal_used"], d["witch_poison_used"]
        g.last_doc, g.last_guard = d["last_doc"], d["last_guard"]
        g.is_offline = d.get("is_offline", False)
        if g.state in ("night","voting","runoff"): g.state = "day"
        return g

def player_list_html(g):
    lines = []
    for i, (u, p) in enumerate(g.players.items(), 1):
        st = "🟢" if p["alive"] else "💀"
        bt = " 🤖" if u < 0 else ""
        sil = " 🤐" if u in g.silenced and p["alive"] else ""
        lines.append(f"{i}. {st} <b>{esc(p['name'])}</b>{bt}{sil}")
    return "\n".join(lines)

def kb_targets(g, prefix, exclude=None, extra=None):
    rows = []
    items = [(u,p) for u,p in g.alive().items() if u != exclude]
    for i in range(0, len(items), 2):
        rows.append([InlineKeyboardButton(p["name"], callback_data=f"{prefix}:{u}") for u,p in items[i:i+2]])
    if extra: rows.extend(extra)
    rows.append([InlineKeyboardButton("❌ لغو", callback_data="cancel")])
    return InlineKeyboardMarkup(rows)

def group_status_text(g):
    m, c, j = len(g.alive_mafia()), len(g.alive_city()), len(g.alive_jester())
    icons = {0:"🌑",1:"🌘",2:"🌗",3:"🌖",4:"🌕",5:"🌔"}.get(g.day%6, "🌙")
    return f"🎭 <b>مافیای سیاه</b> | {icons} روز/شب <b>{g.day}</b>\n<blockquote>🔴 مافیا: <b>{m}</b> | 🔵 شهر: <b>{c}</b> | 🃏 دلقک: <b>{j}</b></blockquote>\n👥 زنده‌ها:\n{player_list_html(g)}"

async def run_live_timer(ctx, g, target_chat, seconds, header, on_finish):
    g.phase_id += 1; pid = g.phase_id
    msg = await safe_send(ctx.bot, target_chat, f"{header}\n<blockquote>{bar(seconds, seconds)} <b>{seconds}</b> ثانیه</blockquote>")
    if msg: g.timer_msg_id = msg.message_id
    start_t = asyncio.get_event_loop().time()
    try:
        while True:
            await asyncio.sleep(3)
            if g.phase_id != pid: return
            rem = max(0, int(seconds - (asyncio.get_event_loop().time() - start_t)))
            if g.timer_msg_id:
                await safe_edit(ctx.bot, target_chat, g.timer_msg_id, f"{header}\n<blockquote>{bar(rem, seconds)} <b>{rem}</b> ثانیه</blockquote>")
            if rem <= 0: break
        if g.phase_id == pid: await on_finish()
    except asyncio.CancelledError: pass

def lobby_text(g):
    return f"🕶️ <b>لابی مافیای سیاه</b>\n<blockquote>👑 میزبان: <b>{esc(g.players[g.host_id]['name'])}</b>\n👥 بازیکنان: <b>{len(g.players)}</b>/15</blockquote>\n{player_list_html(g)}\n\n🔥 /join یا دکمه!"

def lobby_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎮 پیوستن", callback_data="lobby:join"), InlineKeyboardButton("🚪 خروج", callback_data="lobby:leave")],
        [InlineKeyboardButton("🚀 شروع بازی", callback_data="lobby:start"), InlineKeyboardButton("🛑 لغو", callback_data="lobby:cancel")]
    ])

def add_bots(g, target_size=6):
    need = target_size - len(g.players)
    if need <= 0: return []
    added, used, bid = [], set(p["name"] for p in g.players.values()), -2001
    while len(added) < need:
        if bid in g.players: bid -= 1; continue
        name = random.choice([n for n in BOT_NAMES if n not in used] or BOT_NAMES)
        used.add(name)
        g.players[bid] = {"name": name, "role": None, "team": None, "alive": True}
        added.append(name); bid -= 1
    return added

async def start_game_flow(cid, uid, ctx):
    g = games.get(cid)
    if not g or uid != g.host_id: return await safe_send(ctx.bot, cid, "❌ فقط میزبان!")
    if g.state != "lobby": return await safe_send(ctx.bot, cid, "⚠️ شروع شده!")
    if len(g.players) < 1: return await safe_send(ctx.bot, cid, "❌ حداقل ۱ نفر!")
    bot_added = add_bots(g, 6) if len(g.players) < 6 else []
    n = len(g.players)
    roles = DIST[n].copy(); random.shuffle(roles)
    uids = list(g.players.keys()); random.shuffle(uids)
    for u, r in zip(uids, roles):
        g.players[u]["role"] = r; g.players[u]["team"] = ROLES[r][0]
        if u > 0: user_game[u] = cid
    g.state, g.day, g.silenced = "night", 1, set(); save_games()
    if bot_added: await safe_send(ctx.bot, cid, f"🤖 ربات‌ها اضافه شدن: {esc('، '.join(bot_added))}")
    mafia_names = "، ".join(f"<b>{esc(g.players[u]['name'])}</b>" for u,p in g.players.items() if p["team"]=="mafia")
    failed = []
    for u, p in g.players.items():
        if u < 0: continue
        t, e, d = ROLES[p["role"]]
        team_label = "🔴 مافیا" if t=="mafia" else ("🃏 دلقک" if t=="jester" else "🔵 شهر")
        extra = f"\n<blockquote>👥 تیم مافیا: {mafia_names}</blockquote>" if t=="mafia" else ""
        try: await safe_send(ctx.bot, u, f"🕶️ <b>نقش محرمانه تو</b>\n<blockquote>👤 {esc(p['name'])}\n{e} <b>{esc(p['role'])}</b> | {team_label}</blockquote>\n📜 {esc(d)}{extra}")
        except: failed.append(p["name"])
    if failed:
        await safe_send(ctx.bot, cid, f"⚠️ اینا /start نکردن: {esc('، '.join(failed))}")
        games.pop(cid, None); save_games(); return
    await safe_send(ctx.bot, cid, f"🎬 <b>بازی {n} نفره شروع شد!</b>\n🌙 شب ۱...")
    await start_night(cid, ctx)

def pick_rand(g, exclude_team=None, exclude_uids=None):
    cand = [u for u,p in g.alive().items() if (exclude_team is None or p["team"] != exclude_team) and (exclude_uids is None or u not in exclude_uids)]
    return random.choice(cand) if cand else None

async def start_night(cid, ctx):
    g = games.get(cid)
    if not g: return
    g.state, g.actions, g.night_done = "night", {}, set(); save_games()
    mafias = [u for u,p in g.alive().items() if p["team"]=="mafia"]
    actor = next((u for u in mafias if g.players[u]["role"]=="رئیس مافیا"), mafias[0] if mafias else None)
    if actor is not None and actor < 0:
        t = pick_rand(g, exclude_team="mafia")
        if t: g.actions["mkill"] = t
    for u, p in g.alive().items():
        if u >= 0: continue
        r = p["role"]
        if r == "دکتر" and not g.actions.get("doc"):
            t = pick_rand(g, exclude_uids={g.last_doc}); g.actions["doc"] = t if t else g.actions.get("doc")
        elif r == "محافظ" and not g.actions.get("guard"):
            t = pick_rand(g, exclude_uids={g.last_guard}); g.actions["guard"] = t if t else g.actions.get("guard")
        elif r == "قاضی" and not g.actions.get("judge"):
            t = pick_rand(g, exclude_uids={u}); g.actions["judge"] = t if t else g.actions.get("judge")
        elif r == "جادوگر" and not g.witch_poison_used and random.random() < 0.3:
            t = pick_rand(g, exclude_uids={u})
            if t: g.actions["wpoison"] = t; g.witch_poison_used = True
    for u, p in g.alive().items():
        if u < 0: continue
        r = p["role"]
        try:
            if r == "رئیس مافیا":
                await safe_send(ctx.bot, u, f"👑 <b>شب {g.day}</b>\n<blockquote>🎯 هدف اصلی کشتار؟</blockquote>",
                    reply_markup=kb_targets(g, "night:mkill", extra=[[InlineKeyboardButton("✅ پایان شب", callback_data="night:done")]]))
                if not g.shadow_used:
                    await safe_send(ctx.bot, u, "🌑 <b>سایه سیاه:</b>",
                        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🌑 فعال‌سازی", callback_data="night:shadow")]]))
            elif r == "مافیا":
                await safe_send(ctx.bot, u, f"🔫 <b>شب {g.day}</b>",
                    reply_markup=kb_targets(g, "night:mkill", extra=[[InlineKeyboardButton("✅ پایان شب", callback_data="night:done")]]))
            elif r == "دکتر":
                await safe_send(ctx.bot, u, f"💉 <b>شب {g.day}</b>",
                    reply_markup=kb_targets(g, "night:doc", exclude=g.last_doc, extra=[[InlineKeyboardButton("⏭ رد", callback_data="night:done")]]))
            elif r == "کارآگاه":
                await safe_send(ctx.bot, u, f"🕵️‍♂️ <b>شب {g.day}</b>",
                    reply_markup=kb_targets(g, "night:det", exclude=u, extra=[[InlineKeyboardButton("⏭ رد", callback_data="night:done")]]))
            elif r == "تک‌تیرانداز" and not g.sniper_used:
                await safe_send(ctx.bot, u, f"🎯 <b>شب {g.day}</b>",
                    reply_markup=kb_targets(g, "night:snip", exclude=u, extra=[[InlineKeyboardButton("⏭ شلیک نمی‌کنم", callback_data="night:done")]]))
            elif r == "محافظ":
                await safe_send(ctx.bot, u, f"🛡️ <b>شب {g.day}</b>",
                    reply_markup=kb_targets(g, "night:guard", exclude=g.last_guard, extra=[[InlineKeyboardButton("⏭ رد", callback_data="night:done")]]))
            elif r == "جادوگر":
                rows = []
                if not g.witch_heal_used: rows.append([InlineKeyboardButton("💊 نجات", callback_data="night:wheal")])
                if not g.witch_poison_used: rows.append([InlineKeyboardButton("☠️ سم", callback_data="night:wpoison")])
                rows.append([InlineKeyboardButton("🔮 بی‌کار", callback_data="night:done")])
                await safe_send(ctx.bot, u, f"🔮 <b>شب {g.day}</b>", reply_markup=InlineKeyboardMarkup(rows))
            elif r == "قاضی":
                await safe_send(ctx.bot, u, f"⚖️ <b>شب {g.day}</b>",
                    reply_markup=kb_targets(g, "night:judge", exclude=u, extra=[[InlineKeyboardButton("⏭ رد", callback_data="night:done")]]))
            else:
                await safe_send(ctx.bot, u, f"😴 <b>شب {g.day}</b>",
                    reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("✅ آماده‌ام", callback_data="night:done")]]))
        except: pass
    humans = [u for u in g.alive() if u > 0]
    asyncio.create_task(run_live_timer(ctx, g, g.main_chat(), NIGHT_TIME,
        f"🌙 <b>شب {g.day}</b>\n<blockquote>اکشن در چت خصوصی:</blockquote>", lambda: resolve_night(cid, ctx)))
    if not humans:
        await asyncio.sleep(2); await resolve_night(cid, ctx)

async def resolve_night(cid, ctx):
    g = games.get(cid)
    if not g or g.state != "night": return
    g.state, g.phase_id = "resolving", g.phase_id + 1
    a = g.actions
    m_targets = [x for x in [a.get("mkill"), a.get("mkill2")] if x]
    doc, guard, wheal, wpoison, snip, judge = a.get("doc"), a.get("guard"), a.get("wheal"), a.get("wpoison"), a.get("snip"), a.get("judge")
    deaths, notes = set(), []
    for t in m_targets:
        if t == guard: notes.append(f"🛡️ <b>{esc(g.players[t]['name'])}</b> نجات یافت.")
        elif t == doc: notes.append(f"💉 <b>{esc(g.players[t]['name'])}</b> درمان شد.")
        elif t == wheal: notes.append(f"🔮 <b>{esc(g.players[t]['name'])}</b> نجات یافت.")
        else: deaths.add(t)
    if wpoison: deaths.add(wpoison); notes.append("☠️ سم جادوگر کارساز شد.")
    if snip:
        if g.players[snip]["team"] == "mafia":
            deaths.add(snip); notes.append(f"🎯 تک‌تیرانداز <b>{esc(g.players[snip]['name'])}</b> رو شکار کرد!")
        else:
            for u,p in g.alive().items():
                if p["role"] == "تک‌تیرانداز": deaths.add(u)
            notes.append("🎯 تک‌تیرانداز اشتباه زد و مرد!")
    g.silenced = {judge} if judge and judge in g.players and g.players[judge]["alive"] else set()
    if g.silenced: notes.append(f"⚖️ <b>{esc(g.players[judge]['name'])}</b> محکوم به سکوت شد.")
    dead_names = []
    for d in deaths:
        if d in g.players and g.players[d]["alive"]:
            g.players[d]["alive"] = False
            p = g.players[d]
            dead_names.append(f"🩸 <b>{esc(p['name'])}</b> — {ROLES[p['role']][1]} <b>{esc(p['role'])}</b>")
    g.last_doc, g.last_guard = doc, guard; save_games()
    lines = [f"☀️ <b>صبح روز {g.day}</b>"]
    if dead_names:
        lines.append("💀 <b>کشته‌های دیشب:</b>")
        lines.extend(f"<blockquote>{x}</blockquote>" for x in dead_names)
    else: lines.append("🕊️ <b>کسی نمرد!</b>")
    if notes: lines.append("📌 " + "\n".join(notes))
    await safe_send(ctx.bot, g.main_chat(), "\n".join(lines))
    w = g.winner()
    if w: return await end_game(cid, ctx, w)
    g.state = "day"; save_games()
    await safe_send(ctx.bot, g.main_chat(), group_status_text(g))
    if g.is_offline:
        await asyncio.sleep(2); await start_vote_flow(cid, ctx)
    else:
        await safe_send(ctx.bot, g.main_chat(), "🗣️ بحث کنید! میزبان /vote:",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🗳 شروع رأی‌گیری", callback_data="host:vote")]]))
        asyncio.create_task(run_live_timer(ctx, g, g.main_chat(), DAY_TIME,
            "⏳ <b>زمان بحث روز</b>", lambda: start_vote_flow(cid, ctx)))

async def start_vote_flow(cid, ctx):
    g = games.get(cid)
    if not g or g.state not in ("day", "runoff"): return
    g.phase_id += 1
    if g.state == "day":
        g.state, g.votes, g.vote_eligible, g.runoff_candidates = "voting", {}, set(g.alive().keys()) - g.silenced, []
    else:
        g.state, g.votes, g.vote_eligible = "voting", {}, set(g.alive().keys())
    for b in [u for u in g.vote_eligible if u < 0]:
        cands = [u for u in g.vote_eligible if u != b]
        if g.state == "runoff" and g.runoff_candidates:
            cands = [u for u in g.runoff_candidates if u in g.vote_eligible]
        if cands:
            if g.players[b]["team"] == "mafia":
                cc = [u for u in cands if g.players[u]["team"] != "mafia"]
                g.votes[b] = random.choice(cc or cands)
            else: g.votes[b] = random.choice(cands)
    save_games()
    await safe_send(ctx.bot, g.main_chat(), f"🗳️ <b>رأی‌گیری روز {g.day}</b>\n<blockquote>در چت خصوصی رأی بده:</blockquote>")
    for u in g.vote_eligible:
        if u < 0: continue
        try:
            if g.state == "runoff" and g.runoff_candidates:
                kb = InlineKeyboardMarkup([[InlineKeyboardButton(g.players[x]["name"], callback_data=f"vote:{x}")] for x in g.runoff_candidates])
            else: kb = kb_targets(g, "vote", exclude=u)
            await safe_send(ctx.bot, u, f"🗳️ <b>رأی روز {g.day}</b>", reply_markup=kb)
        except: pass
    t = RUNOFF_TIME if g.state == "runoff" else VOTE_TIME
    asyncio.create_task(run_live_timer(ctx, g, g.main_chat(), t, "🗳️ <b>رأی‌گیری فعال</b>", lambda: resolve_vote(cid, ctx)))
    if not [u for u in g.vote_eligible if u > 0]:
        await asyncio.sleep(2); await resolve_vote(cid, ctx)

async def resolve_vote(cid, ctx):
    g = games.get(cid)
    if not g or g.state != "voting": return
    g.phase_id += 1
    if not g.votes:
        await safe_send(ctx.bot, g.main_chat(), "🤷 رأیی نیومد!")
        return await next_night(cid, ctx)
    tally = {}
    for t in g.votes.values(): tally[t] = tally.get(t, 0) + 1
    mx = max(tally.values()); top = [t for t,c in tally.items() if c == mx]
    tt = "\n".join(f"• <b>{esc(g.players[t]['name'])}</b>: {c} رأی" for t,c in sorted(tally.items(), key=lambda x:-x[1]))
    if len(top) > 1 and not g.runoff_candidates:
        g.runoff_candidates, g.state = top, "runoff"
        await safe_send(ctx.bot, g.main_chat(), f"⚖️ <b>تساوی!</b>\n<blockquote>{tt}</blockquote>")
        await asyncio.sleep(2); return await start_vote_flow(cid, ctx)
    elim = random.choice(top) if len(top) > 1 else top[0]
    p = g.players[elim]; p["alive"] = False; g.silenced.discard(elim); save_games()
    await safe_send(ctx.bot, g.main_chat(),
        f"⚖️ <b>نتیجه</b>\n<blockquote>{tt}</blockquote>\n🩸 <b>{esc(p['name'])}</b> اعدام شد! نقش: {ROLES[p['role']][1]} <b>{esc(p['role'])}</b>")
    if p["team"] == "jester": return await end_game(cid, ctx, "jester", special_uid=elim)
    w = g.winner()
    if w: return await end_game(cid, ctx, w)
    await asyncio.sleep(2); await next_night(cid, ctx)

async def next_night(cid, ctx):
    g = games.get(cid)
    if not g: return
    g.day += 1; g.runoff_candidates, g.state = [], "night"; save_games()
    await safe_send(ctx.bot, g.main_chat(), f"🌙 <b>شب {g.day}...</b>")
    await start_night(cid, ctx)

async def end_game(cid, ctx, winner, special_uid=None):
    g = games.pop(cid, None)
    if not g: return
    g.state, g.phase_id = "end", g.phase_id + 1
    banner = "🔴 <b>مافیا برد!</b>" if winner=="mafia" else ("🔵 <b>شهر برد!</b>" if winner=="city" else f"🃏 <b>دلقک برد ({esc(g.players[special_uid]['name'])})!</b>")
    lines = [banner, "", "🎭 <b>نقش‌ها:</b>"]
    for u, p in g.players.items():
        e, st = ROLES[p["role"]][1], ("🟢" if p["alive"] else "💀")
        lines.append(f"<blockquote>{e} <b>{esc(p['name'])}</b> — {esc(p['role'])} ({st})</blockquote>")
        won = (winner=="mafia" and p["team"]=="mafia") or (winner=="city" and p["team"]=="city") or (winner=="jester" and u==special_uid)
        record_stats(u, p["name"], won)
        if u > 0: user_game.pop(u, None)
    save_games()
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("🔁 بازی مجدد", callback_data=f"rematch:{'off' if g.is_offline else 'grp'}")]])
    await safe_send(ctx.bot, g.main_chat(), "\n".join(lines), reply_markup=kb)

async def start_offline(update, ctx, size=6):
    uid = update.effective_user.id; cid = -uid
    if cid in games: return await safe_send(ctx.bot, uid, "⚠️ بازی آفلاین فعال داری! /endgame")
    g = Game(cid, uid); g.is_offline = True; g.host_id = uid
    g.players[uid] = {"name": f"😎 {update.effective_user.first_name}", "role": None, "team": None, "alive": True}
    add_bots(g, size)
    roles = DIST[size].copy(); random.shuffle(roles)
    ids = list(g.players.keys()); random.shuffle(ids)
    for i, r in zip(ids, roles): g.players[i]["role"] = r; g.players[i]["team"] = ROLES[r][0]
    g.state, g.day = "night", 1; games[cid] = g; user_game[uid] = cid
    r = g.players[uid]["role"]
    await safe_send(ctx.bot, uid, f"🤖 <b>بازی آفلاین {size} نفره</b>\n<blockquote>🎭 نقش: {ROLES[r][1]} <b>{esc(r)}</b>\n{esc(ROLES[r][2])}</blockquote>")
    await start_night(cid, ctx)

async def cmd_newgame(update, ctx):
    if update.effective_chat.type == "private": return await update.message.reply_text("گروهی توی گروه! برای تمرین /offline")
    cid, uid = update.effective_chat.id, update.effective_user.id
    if cid in games: return await update.message.reply_text("⚠️ بازی فعاله! /endgame")
    g = Game(cid, uid)
    g.players[uid] = {"name": update.effective_user.first_name, "role": None, "team": None, "alive": True}
    games[cid] = g; user_game[uid] = cid; save_games()
    await update.message.reply_text(lobby_text(g), parse_mode=ParseMode.HTML, reply_markup=lobby_kb())

async def cmd_join(update, ctx):
    cid, uid = update.effective_chat.id, update.effective_user.id
    if cid not in games or games[cid].state != "lobby": return await update.message.reply_text("❌ لابی فعال نیست.")
    g = games[cid]
    if uid in g.players: return await update.message.reply_text("✅ هستی!")
    if len(g.players) >= 15: return await update.message.reply_text("❌ پره!")
    g.players[uid] = {"name": update.effective_user.first_name, "role": None, "team": None, "alive": True}
    user_game[uid] = cid; save_games()
    await update.message.reply_text(f"✅ <b>{esc(update.effective_user.first_name)}</b> اومد ({len(g.players)}/15)", parse_mode=ParseMode.HTML)

async def cmd_leave(update, ctx):
    cid, uid = update.effective_chat.id, update.effective_user.id
    if cid not in games or games[cid].state != "lobby": return
    g = games[cid]
    if uid == g.host_id: return await update.message.reply_text("میزبان نمی‌تونه بره.")
    if uid in g.players: del g.players[uid]; save_games(); await update.message.reply_text("🚪 خارج شدی.")

async def cmd_startgame(update, ctx):
    await start_game_flow(update.effective_chat.id, update.effective_user.id, ctx)

async def cmd_vote(update, ctx):
    cid, uid = update.effective_chat.id, update.effective_user.id
    if cid not in games or games[cid].host_id != uid: return await update.message.reply_text("❌ فقط میزبان!")
    if games[cid].state != "day": return await update.message.reply_text("❌ الان رأی نیست!")
    await start_vote_flow(cid, ctx)

async def cmd_endgame(update, ctx):
    cid, uid = update.effective_chat.id, update.effective_user.id
    if cid not in games: return await update.message.reply_text("❌ بازی فعالی نیست.")
    g = games[cid]
    if uid != g.host_id and not is_admin(uid): return await update.message.reply_text("❌ فقط میزبان!")
    g.phase_id += 1; games.pop(cid, None)
    for u in g.players:
        if u > 0: user_game.pop(u, None)
    save_games(); await update.message.reply_text("🛑 بسته شد.")

async def cmd_offline(update, ctx):
    if update.effective_chat.type != "private": return await update.message.reply_text("آفلاین در چت خصوصی /offline")
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("۶ نفره ⚡", callback_data="off:start:6")],[InlineKeyboardButton("۸ نفره 🔥", callback_data="off:start:8")]])
    await update.message.reply_text("🎮 <b>آفلاین مافیای سیاه</b>", parse_mode=ParseMode.HTML, reply_markup=kb)

# ═══════════════════════════════════════
# 📞 پشتیبانی ناشناس
# ═══════════════════════════════════════

async def sup_open(uid, ctx, reply_fn):
    global next_ticket_id
    if config.get("admin_id", 0) == 0:
        return await reply_fn("⚠️ <b>مدیر پشتیبانی تنظیم نشده!</b>")
    if is_admin(uid):
        return await reply_fn("👑 <b>تو خودت ادمینی!</b>\n<blockquote>پیام کاربرا ناشناس میاد، ریپلای کن.</blockquote>")
    tid = user_active_ticket.get(uid)
    if not tid or tid not in tickets or not tickets[tid].get("open", True):
        tid = str(next_ticket_id); next_ticket_id += 1
        tickets[tid] = {"uid": uid, "open": True}; user_active_ticket[uid] = tid
        stats.setdefault(str(uid), {}).setdefault("tickets", 0)
        stats[str(uid)]["tickets"] += 1
        save_stats(); save_support()
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("🔒 بستن تیکت", callback_data=f"sup:close:{tid}")]])
    await reply_fn(f"📞 <b>پشتیبانی ناشناس — تیکت #{tid}</b>\n<blockquote>🕶️ هویتت مخفیه!</blockquote>", reply_markup=kb)

async def send_to_admin(ctx, tid, uid, msg):
    aid = config.get("admin_id", 0)
    if aid == 0: return await safe_send(ctx.bot, uid, "⚠️ مدیر پشتیبانی تنظیم نشده.")
    hdr = await safe_send(ctx.bot, aid, f"🎫 <b>پیام ناشناس — تیکت #{tid}</b>\n<blockquote>👤 <b>کاربر ناشناس</b>\n↩️ ریپلای کن!</blockquote>",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(f"↩️ پاسخ به تیکت #{tid}", callback_data=f"sup:reply:{tid}")]]))
    if hdr: msg_map[("admin", hdr.message_id)] = tid
    try:
        c = await ctx.bot.copy_message(chat_id=aid, from_chat_id=uid, message_id=msg.message_id)
        msg_map[("admin", c.message_id)] = tid
    except Exception as e: await safe_send(ctx.bot, aid, f"⚠️ خطا تیکت #{tid}: {e}")
    await safe_send(ctx.bot, uid, f"✅ <b>پیامت ناشناس رفت (تیکت #{tid})</b>",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔒 بستن تیکت", callback_data=f"sup:close:{tid}")]]))

async def send_to_user(ctx, tid, aid, msg):
    if tid not in tickets: return await safe_send(ctx.bot, aid, f"❌ تیکت #{tid} نیست.")
    t = tickets[tid]["uid"]
    hdr = await safe_send(ctx.bot, t, f"📩 <b>پاسخ پشتیبانی — تیکت #{tid}</b>\n<blockquote>💬 <b>مدیریت:</b>\n↩️ ریپلای کن.</blockquote>",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔒 بستن تیکت", callback_data=f"sup:close:{tid}")]]))
    if hdr: msg_map[("user", hdr.message_id)] = tid
    try:
        c = await ctx.bot.copy_message(chat_id=t, from_chat_id=aid, message_id=msg.message_id)
        msg_map[("user", c.message_id)] = tid
    except Exception as e: return await safe_send(ctx.bot, aid, f"⚠️ خطا پاسخ: {e}")
    await safe_send(ctx.bot, aid, f"✅ <b>پاسخ به تیکت #{tid} رسید.</b>")

async def cmd_support(update, ctx):
    if update.effective_chat.type != "private": return await update.message.reply_text("پشتیبانی ناشناس در چت خصوصی /support")
    await sup_open(update.effective_user.id, ctx, lambda text, **kw: update.message.reply_text(text, parse_mode=ParseMode.HTML, **kw))

async def cmd_reply(update, ctx):
    if update.effective_chat.type != "private": return
    uid = update.effective_user.id
    if not is_admin(uid): return await update.message.reply_text("❌ فقط مدیر.")
    parts = update.message.text.split(maxsplit=2)
    if len(parts) < 2: return await update.message.reply_text("فرمت: <code>/reply TID متن</code>", parse_mode=ParseMode.HTML)
    tid = parts[1].lstrip("#")
    if tid not in tickets: return await update.message.reply_text("❌ تیکت نیست.")
    if len(parts) == 3:
        t = tickets[tid]["uid"]
        hdr = await safe_send(ctx.bot, t, f"📩 <b>پاسخ — تیکت #{tid}</b>\n<blockquote>{esc(parts[2])}</blockquote>",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔒 بستن", callback_data=f"sup:close:{tid}")]]))
        if hdr: msg_map[("user", hdr.message_id)] = tid
        await update.message.reply_text(f"✅ پاسخ به تیکت #{tid} رفت.")
    else:
        admin_pending_reply[uid] = tid
        await update.message.reply_text(f"✍️ پاسخ به تیکت #{tid} را بفرست:")

# ═══════════════════════════════════════
# 👑 پنل ادمین کامل
# ═══════════════════════════════════════

async def cmd_admin(update, ctx):
    if update.effective_chat.type != "private": return await update.message.reply_text("فقط چت خصوصی.")
    uid = update.effective_user.id
    cur = config.get("admin_id", 0)
    if cur == 0 or cur == uid:
        config["admin_id"] = uid; save_config()
        await update.message.reply_text(
            f"👑 <b>تو الان مدیر اصلی هستی!</b>\n<blockquote>🆔 <code>{uid}</code></blockquote>\n\n"
            "🔧 <b>دستورات ادمین:</b>\n"
            "<code>/adminpanel</code> — پنل کامل\n"
            "<code>/users</code> — لیست همه کاربرا\n"
            "<code>/userinfo</code> (ریپلای) — اطلاعات کامل کاربر\n"
            "<code>/broadcast متن</code> — پیام همگانی\n"
            "<code>/ban آیدی</code> — بن کاربر\n"
            "<code>/unban آیدی</code> — آنبن\n"
            "<code>/banned</code> — لیست بن‌شده‌ها\n"
            "<code>/sysstats</code> — آمار سیستم\n"
            "<code>/backup</code> — بکاپ JSON\n"
            "<code>/setchannel @کانال</code> — قفل کانال",
            parse_mode=ParseMode.HTML)
    else: await update.message.reply_text("❌ مدیر قبلاً تنظیم شده.")

async def cmd_adminpanel(update, ctx):
    if not is_admin(update.effective_user.id): return
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("👥 لیست کاربران", callback_data="adm:users")],
        [InlineKeyboardButton("📊 آمار سیستم", callback_data="adm:sysstats")],
        [InlineKeyboardButton("🚫 لیست بن‌شده‌ها", callback_data="adm:banned")],
        [InlineKeyboardButton("💾 بکاپ کامل", callback_data="adm:backup")]
    ])
    total_users = len(stats)
    total_games = sum(s.get("games", 0) for s in stats.values())
    total_msgs = sum(s.get("messages", 0) for s in stats.values())
    total_ai = sum(s.get("ai_calls", 0) for s in stats.values())
    await update.message.reply_text(
        f"👑 <b>پنل ادمین</b>\n"
        f"<blockquote>👥 کاربران: <b>{total_users}</b>\n"
        f"🎮 بازی‌های انجام‌شده: <b>{total_games}</b>\n"
        f"💬 پیام‌ها: <b>{total_msgs}</b>\n"
        f"🎨 AI: <b>{total_ai}</b>\n"
        f"🚫 بن‌شده‌ها: <b>{len(config.get('banned', []))}</b></blockquote>",
        parse_mode=ParseMode.HTML, reply_markup=kb)

async def cmd_users(update, ctx):
    if not is_admin(update.effective_user.id): return
    if not stats: return await update.message.reply_text("هیچ کاربری نیست.")
    items = sorted(stats.items(), key=lambda x: x[1].get("last_seen", 0), reverse=True)[:30]
    lines = [f"👥 <b>{len(stats)} کاربر</b> (۳۰ تای آخر):"]
    for k, s in items:
        ban = "🚫 " if int(k) in config.get("banned", []) else ""
        uname = f" @{s['username']}" if s.get("username") else ""
        lines.append(f"{ban}<b>{esc(s.get('name', '?'))}</b>{uname} — <code>{k}</code>\n   🏆 {s.get('wins',0)} | 🎮 {s.get('games',0)} | 💬 {s.get('messages',0)}")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)

async def cmd_userinfo(update, ctx):
    if not is_admin(update.effective_user.id): return
    target = None
    if update.message.reply_to_message:
        target = update.message.reply_to_message.from_user.id
    else:
        parts = update.message.text.split(maxsplit=1)
        if len(parts) < 2: return await update.message.reply_text("ریپلای کن یا آیدی بده: /userinfo 123456")
        try: target = int(parts[1].strip())
        except: return await update.message.reply_text("آیدی عددی نامعتبر.")
    k = str(target)
    s = stats.get(k)
    if not s: return await update.message.reply_text("این کاربر تو آمار نیست.")
    ban = "🚫 <b>بن‌شده</b>" if target in config.get("banned", []) else "🟢 فعال"
    first = time.strftime("%Y-%m-%d", time.localtime(s.get("first_seen", 0)))
    last = time.strftime("%Y-%m-%d %H:%M", time.localtime(s.get("last_seen", 0)))
    wr = round(s.get("wins",0)*100/max(s.get("games",1),1))
    await update.message.reply_text(
        f"👤 <b>اطلاعات کاربر</b>\n"
        f"<blockquote>🆔 <code>{target}</code>\n"
        f"📛 نام: <b>{esc(s.get('name', '?'))}</b>\n"
        f"🔗 یوزرنیم: {'@'+esc(s['username']) if s.get('username') else 'ندارد'}\n"
        f"وضعیت: {ban}\n"
        f"📅 عضویت: {first}\n"
        f"🕐 آخرین فعالیت: {last}\n\n"
        f"🎮 بازی: <b>{s.get('games',0)}</b>\n"
        f"🏆 برد: <b>{s.get('wins',0)}</b> ({wr}%)\n"
        f"🪙 سکه: <b>{s.get('coins',0)}</b>\n"
        f"💬 پیام: <b>{s.get('messages',0)}</b>\n"
        f"🎨 AI: <b>{s.get('ai_calls',0)}</b>\n"
        f"📞 تیکت: <b>{s.get('tickets',0)}</b>\n"
        f"🏅 رنک: {get_rank(s.get('wins',0))}</blockquote>",
        parse_mode=ParseMode.HTML)

async def cmd_broadcast(update, ctx):
    if not is_admin(update.effective_user.id): return
    parts = update.message.text.split(maxsplit=1)
    if len(parts) < 2: return await update.message.reply_text("فرمت: /broadcast متن پیام")
    txt = parts[1]
    m = await update.message.reply_text("📤 در حال ارسال...")
    sent, failed = 0, 0
    for k in list(stats.keys()):
        try:
            uid = int(k)
            if uid in config.get("banned", []): continue
            await ctx.bot.send_message(uid, f"📢 <b>پیام مدیریت:</b>\n\n{esc(txt)}", parse_mode=ParseMode.HTML)
            sent += 1
            if sent % 20 == 0: await asyncio.sleep(1)
        except: failed += 1
    await m.edit_text(f"✅ ارسال شد: <b>{sent}</b>\n❌ ناموفق: <b>{failed}</b>", parse_mode=ParseMode.HTML)

async def cmd_ban(update, ctx):
    if not is_admin(update.effective_user.id): return
    target = None
    if update.message.reply_to_message:
        target = update.message.reply_to_message.from_user.id
    else:
        parts = update.message.text.split(maxsplit=1)
        if len(parts) < 2: return await update.message.reply_text("فرمت: /ban آیدی یا ریپلای")
        try: target = int(parts[1].strip())
        except: return await update.message.reply_text("آیدی نامعتبر.")
    if target == config.get("admin_id"): return await update.message.reply_text("نمی‌تونی خودت رو بن کنی!")
    if target in config.get("banned", []): return await update.message.reply_text("قبلاً بن شده.")
    config.setdefault("banned", []).append(target)
    save_config()
    await update.message.reply_text(f"🚫 کاربر <code>{target}</code> بن شد.", parse_mode=ParseMode.HTML)
    try: await ctx.bot.send_message(target, "🚫 <b>شما بن شدید!</b>\n<blockquote>دیگه نمی‌تونی از ربات استفاده کنی داداش.</blockquote>", parse_mode=ParseMode.HTML)
    except: pass

async def cmd_unban(update, ctx):
    if not is_admin(update.effective_user.id): return
    parts = update.message.text.split(maxsplit=1)
    if len(parts) < 2: return await update.message.reply_text("فرمت: /unban آیدی")
    try: target = int(parts[1].strip())
    except: return await update.message.reply_text("آیدی نامعتبر.")
    if target in config.get("banned", []):
        config["banned"].remove(target); save_config()
        await update.message.reply_text(f"✅ کاربر <code>{target}</code> آنبن شد.", parse_mode=ParseMode.HTML)
    else: await update.message.reply_text("این کاربر بن نبود.")

async def cmd_banned(update, ctx):
    if not is_admin(update.effective_user.id): return
    bl = config.get("banned", [])
    if not bl: return await update.message.reply_text("هیچ کاربری بن نیست. 🟢")
    lines = [f"🚫 <b>لیست بن‌شده‌ها ({len(bl)}):</b>"]
    for b in bl:
        s = stats.get(str(b), {})
        lines.append(f"• <code>{b}</code> — {esc(s.get('name','?'))}")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)

async def cmd_sysstats(update, ctx):
    if not is_admin(update.effective_user.id): return
    total_users = len(stats)
    total_games = sum(s.get("games", 0) for s in stats.values())
    total_wins = sum(s.get("wins", 0) for s in stats.values())
    total_msgs = sum(s.get("messages", 0) for s in stats.values())
    total_ai = sum(s.get("ai_calls", 0) for s in stats.values())
    total_tickets = sum(s.get("tickets", 0) for s in stats.values())
    active_games = len([g for cid, g in games.items() if cid > 0])
    open_tickets = len([t for t in tickets.values() if t.get("open", True)])
    await update.message.reply_text(
        f"📊 <b>آمار کامل سیستم</b>\n"
        f"<blockquote>👥 کاربران: <b>{total_users}</b>\n"
        f"🎮 بازی‌ها: <b>{total_games}</b>\n"
        f"🏆 بردها: <b>{total_wins}</b>\n"
        f"💬 پیام‌ها: <b>{total_msgs}</b>\n"
        f"🎨 AI: <b>{total_ai}</b>\n"
        f"📞 تیکت‌ها: <b>{total_tickets}</b> (باز: {open_tickets})\n"
        f"🎭 بازی‌های فعال: <b>{active_games}</b>\n"
        f"🚫 بن‌شده: <b>{len(config.get('banned', []))}</b>\n"
        f"📅 آپ‌تایم: {round(time.time() - START_TIME, 0)} ثانیه</blockquote>",
        parse_mode=ParseMode.HTML)

async def cmd_backup(update, ctx):
    if not is_admin(update.effective_user.id): return
    save_stats(); save_config(); save_support(); save_games()
    from telegram import InputFile
    files = []
    for f in [STATS_FILE, CONFIG_FILE, SUPPORT_FILE, GAME_FILE]:
        if os.path.exists(f):
            try: files.append(InputFile(f, filename=f))
            except: pass
    for f in files:
        try: await update.message.reply_document(document=f)
        except Exception as e: await update.message.reply_text(f"خطا: {e}")

START_TIME = time.time()

# ═══════════════════════════════════════
# 🎯 دستورات اصلی
# ═══════════════════════════════════════

GUIDE_TEXT = (
    "📘 <b>راهنمای کامل مافیای سیاه</b> 🕶️\n\n"
    "🎮 <b>بازی گروهی:</b>\n"
    "<blockquote>• /newgame → /join → /startgame\n"
    "• کمتر از ۶ نفر باشه، ربات‌ها اضافه میشن\n"
    "• هر بازیکن اول در چت خصوصی /start بزنه\n"
    "• شب‌ها اکشن در چت خصوصی</blockquote>\n"
    "🤖 <b>آفلاین:</b>\n<blockquote>/offline در چت خصوصی</blockquote>\n"
    "🎨 <b>هوش مصنوعی:</b>\n<blockquote>• توی DM بنویس: «عکس یه شیر خفن بساز»\n"
    "• یا: «عکس پروفایل دخترونه با نور نئون»\n"
    "• انیمیشن: «ویدیو رقص آتش بساز»\n"
    "• /ai + پرامپت | /model برای عوض کردن مدل</blockquote>\n"
    "💬 <b>چت با داداش کرجی:</b>\n<blockquote>هر پیامی تو چت خصوصی بفرستی، جواب می‌ده!</blockquote>\n"
    "📞 <b>پشتیبانی:</b>\n<blockquote>/support — ناشناس با مدیریت حرف بزن</blockquote>\n"
    "👑 <b>ادمین:</b>\n<blockquote>/admin — دستورات کامل</blockquote>"
)

def main_menu_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📞 پشتیبانی ناشناس", callback_data="sup:open")],
        [InlineKeyboardButton("🎨 ساخت عکس با AI", callback_data="info:ai_help")],
        [InlineKeyboardButton("🎮 بازی آفلاین", callback_data="off:start:6")],
        [InlineKeyboardButton("📘 راهنما", callback_data="info:guide"), InlineKeyboardButton("📜 نقش‌ها", callback_data="info:rules")],
        [InlineKeyboardButton("👤 پروفایل", callback_data="info:profile"), InlineKeyboardButton("🏆 برترین‌ها", callback_data="info:top")]
    ])

async def cmd_start(update, ctx):
    if not await is_joined(ctx.bot, update.effective_user.id):
        return await update.message.reply_text(gate_text(), parse_mode=ParseMode.HTML, reply_markup=gate_kb())
    await update.message.reply_text(
        "🕶️ <b>داداش سلام! به مافیای سیاه خوش اومدی</b> 🕶️\n"
        "<blockquote>🔴 مافیا vs 🔵 شهر vs 🃏 دلقک\n"
        "🎨 عکس بساز | 💬 باهام گپ بزن | 📞 پشتیبانی ناشناس</blockquote>\n"
        "⚔️ /newgame | /join | /startgame | /vote | /offline\n"
        "📘 /guide | 📜 /rules | 👤 /profile | /top",
        parse_mode=ParseMode.HTML, reply_markup=main_menu_kb())

async def cmd_guide(update, ctx): await update.message.reply_text(GUIDE_TEXT, parse_mode=ParseMode.HTML)

async def cmd_rules(update, ctx):
    parts = ["📜 <b>نقش‌ها</b>"] + [f"<blockquote>{e} <b>{esc(r)}</b>: {esc(d)}</blockquote>" for r,(t,e,d) in ROLES.items()]
    await update.message.reply_text("\n".join(parts), parse_mode=ParseMode.HTML)

async def cmd_id(update, ctx):
    await update.message.reply_text(f"🆔 آیدی تو:\n<code>{update.effective_user.id}</code>", parse_mode=ParseMode.HTML)

async def cmd_setchannel(update, ctx):
    uid = update.effective_user.id
    if not is_admin(uid): return await update.message.reply_text("❌ فقط مدیر اصلی!")
    parts = update.message.text.split(maxsplit=2)
    if len(parts) < 2:
        return await update.message.reply_text("فرمت:\n<code>/setchannel @channel</code>", parse_mode=ParseMode.HTML)
    ch = parts[1]
    link = parts[2] if len(parts) == 3 else (f"https://t.me/{ch.lstrip('@')}" if ch.startswith("@") else "")
    try:
        chat = await ctx.bot.get_chat(ch)
        config["channel"] = ch
        config["link"] = link or (f"https://t.me/{chat.username}" if chat.username else link)
        config["force_join"] = True; save_config()
        await update.message.reply_text(f"✅ <b>قفل فعال شد!</b>\n<blockquote>📢 {esc(chat.title or ch)}\n🔗 {esc(config['link'])}\n⚠️ ربات ادمین کانال باشه!</blockquote>", parse_mode=ParseMode.HTML)
    except Exception as e:
        await update.message.reply_text(f"❌ خطا: {e}")

async def cmd_delchannel(update, ctx):
    if not is_admin(update.effective_user.id): return await update.message.reply_text("❌ فقط مدیر!")
    config["force_join"] = False; config["channel"] = ""; config["link"] = ""; save_config()
    await update.message.reply_text("🔓 قفل کانال غیرفعال شد.")

async def cmd_profile(update, ctx):
    uid = update.effective_user.id
    k = str(uid)
    if k not in stats: return await update.message.reply_text("👤 هنوز بازی نکردی! /offline یا /newgame")
    s = stats[k]
    wr = round(s.get("wins",0)*100/max(s.get("games",1),1))
    rank = get_rank(s.get("wins",0))
    first = time.strftime("%Y-%m-%d", time.localtime(s.get("first_seen", 0)))
    await update.message.reply_text(
        f"👤 <b>پروفایل {esc(s.get('name','?'))}</b>\n"
        f"<blockquote>🏅 رنک: <b>{rank}</b>\n"
        f"🏆 برد: <b>{s.get('wins',0)}</b> | 🎮 بازی: <b>{s.get('games',0)}</b>\n"
        f"📈 درصد برد: <b>{wr}%</b>\n"
        f"🪙 سکه: <b>{s.get('coins',0)}</b>\n"
        f"💬 پیام‌ها: <b>{s.get('messages',0)}</b>\n"
        f"🎨 AI ساخته‌شده: <b>{s.get('ai_calls',0)}</b>\n"
        f"📅 عضو از: {first}</blockquote>",
        parse_mode=ParseMode.HTML)

async def cmd_top(update, ctx):
    if not stats: return await update.message.reply_text("📊 آماری نیست.")
    top = sorted(stats.values(), key=lambda x: (x.get("wins",0), x.get("coins",0)), reverse=True)[:10]
    lines = ["👑 <b>۱۰ مافیای برتر</b>"]
    for i, s in enumerate(top, 1):
        lines.append(f"{i}. <b>{esc(s.get('name','?'))}</b> — 🏆 {s.get('wins',0)} | 🪙 {s.get('coins',0)}")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)

def gated(cmd_func):
    async def wrapper(update, ctx):
        uid = update.effective_user.id
        if is_banned(uid): return
        if not await is_joined(ctx.bot, uid):
            if update.callback_query: await update.callback_query.answer("🔒 اول عضو کانال شو!", show_alert=True)
            elif update.message: await update.message.reply_text(gate_text(), parse_mode=ParseMode.HTML, reply_markup=gate_kb())
            return
        return await cmd_func(update, ctx)
    return wrapper

# ═══════════════════════════════════════
# 🔄 روترها
# ═══════════════════════════════════════

async def pre_track(update, ctx):
    u = update.effective_user
    if u: track_user(u.id, u)

async def cb_router(update, ctx):
    q = update.callback_query; await q.answer()
    data = q.data; uid, chat_id = update.effective_user.id, update.effective_chat.id
    track_user(uid, update.effective_user)
    if is_banned(uid): return
    if data == "fj:check":
        if await is_joined(ctx.bot, uid):
            await q.edit_message_text("✅ <b>عضویت تایید شد!</b>", parse_mode=ParseMode.HTML)
            await cmd_start(update, ctx)
        else: await q.answer("❌ هنوز عضو نشدی!", show_alert=True)
        return
    if data == "info:guide": return await q.message.reply_text(GUIDE_TEXT, parse_mode=ParseMode.HTML)
    if data == "info:rules": return await cmd_rules(update, ctx)
    if data == "info:profile": return await cmd_profile(update, ctx)
    if data == "info:top": return await cmd_top(update, ctx)
    if data == "info:ai_help":
        return await q.message.reply_text(
            "🎨 <b>ساخت عکس با AI</b>\n"
            "<blockquote>کافیه تو چت خصوصی بنویسی:\n"
            "«عکس یه شیر خفن بساز»\n"
            "«عکس پروفایل دخترونه با نور نئون»\n"
            "«سالن لوکس مدرن»\n"
            "«ویدیو رقص آتش بساز» (انیمیشن ۴ فریمی)\n\n"
            "یا /ai + پرامپت\n"
            "🎯 /model برای عوض کردن مدل</blockquote>",
            parse_mode=ParseMode.HTML)
    if data.startswith("aimodel:"):
        user_ai_model[uid] = data.split(":")[1]
        return await q.edit_message_text(f"✅ مدل: <b>{AI_MODELS.get(user_ai_model[uid], '?')}</b>", parse_mode=ParseMode.HTML)
    if data.startswith("adm:"):
        if not is_admin(uid): return
        act = data.split(":")[1]
        if act == "users":
            items = sorted(stats.items(), key=lambda x: x[1].get("last_seen", 0), reverse=True)[:20]
            lines = [f"👥 <b>۲۰ کاربر آخر ({len(stats)} کل):</b>"]
            for k, s in items:
                uname = f" @{s['username']}" if s.get("username") else ""
                lines.append(f"<b>{esc(s.get('name','?'))}</b>{uname} — <code>{k}</code>")
            return await q.edit_message_text("\n".join(lines), parse_mode=ParseMode.HTML)
        elif act == "sysstats":
            tu = len(stats); tg = sum(s.get("games",0) for s in stats.values())
            tm = sum(s.get("messages",0) for s in stats.values()); tai = sum(s.get("ai_calls",0) for s in stats.values())
            return await q.edit_message_text(
                f"📊 <b>سیستم</b>\n<blockquote>👥 کاربران: {tu}\n🎮 بازی: {tg}\n💬 پیام: {tm}\n🎨 AI: {tai}\n🚫 بن: {len(config.get('banned',[]))}</blockquote>",
                parse_mode=ParseMode.HTML)
        elif act == "banned":
            bl = config.get("banned", [])
            if not bl: return await q.edit_message_text("هیچ کاربری بن نیست.")
            return await q.edit_message_text("🚫 بن‌شده‌ها:\n" + "\n".join(f"<code>{b}</code>" for b in bl), parse_mode=ParseMode.HTML)
        elif act == "backup":
            return await q.message.reply_text("برای بکاپ از دستور /backup استفاده کن.")
        return
    if not await is_joined(ctx.bot, uid): return await q.answer("🔒 اول عضو کانال شو!", show_alert=True)
    if data == "sup:open":
        return await sup_open(uid, ctx, lambda text, **kw: q.message.reply_text(text, parse_mode=ParseMode.HTML, **kw))
    if data.startswith("sup:close:"):
        tid = data.split(":")[2]; user_active_ticket.pop(uid, None)
        if tid in tickets: tickets[tid]["open"] = False
        save_support(); return await q.edit_message_text(f"🔒 تیکت #{tid} بسته شد.")
    if data.startswith("sup:reply:"):
        if not is_admin(uid): return await q.answer("فقط مدیر!", show_alert=True)
        tid = data.split(":")[2]; admin_pending_reply[uid] = tid
        return await q.message.reply_text(f"✍️ <b>پاسخ به تیکت #{tid}</b>\n<blockquote>جوابت رو بفرست:</blockquote>", parse_mode=ParseMode.HTML)
    if data == "cancel": return await safe_edit(ctx.bot, chat_id, q.message.message_id, "❌ لغو شد.")
    if data.startswith("off:start:"):
        await q.message.delete(); return await start_offline(update, ctx, int(data.split(":")[2]))
    if data.startswith("rematch:"):
        if data.split(":")[1] == "off":
            await q.message.delete(); return await start_offline(update, ctx, 6)
        cid = chat_id
        if cid not in games:
            g = Game(cid, uid); g.players[uid] = {"name": update.effective_user.first_name, "role": None, "team": None, "alive": True}
            games[cid] = g; user_game[uid] = cid; save_games(); await q.message.delete()
            return await safe_send(ctx.bot, cid, lobby_text(g), reply_markup=lobby_kb())
        return
    if data.startswith("lobby:") and chat_id in games:
        g = games[chat_id]; act = data.split(":")[1]
        if act == "join":
            if g.state != "lobby": return await q.answer("شروع شده!", show_alert=True)
            if uid in g.players or len(g.players) >= 15: return await q.answer("نمیشه!", show_alert=True)
            g.players[uid] = {"name": update.effective_user.first_name, "role": None, "team": None, "alive": True}
            user_game[uid] = chat_id; save_games()
            await safe_edit(ctx.bot, chat_id, q.message.message_id, lobby_text(g), reply_markup=lobby_kb())
            return await q.answer("✅ اومدی!")
        if act == "leave":
            if g.state != "lobby" or uid == g.host_id: return await q.answer("نمیشه!", show_alert=True)
            g.players.pop(uid, None); user_game.pop(uid, None); save_games()
            await safe_edit(ctx.bot, chat_id, q.message.message_id, lobby_text(g), reply_markup=lobby_kb())
            return await q.answer("🚪 خارج شدی")
        if act == "start":
            if uid != g.host_id: return await q.answer("فقط میزبان!", show_alert=True)
            await q.message.delete(); return await start_game_flow(chat_id, uid, ctx)
        if act == "cancel":
            if uid != g.host_id: return await q.answer("فقط میزبان!", show_alert=True)
            games.pop(chat_id, None); save_games(); return await safe_edit(ctx.bot, chat_id, q.message.message_id, "🛑 لغو شد.")
    if data == "host:vote":
        gcid = chat_id if chat_id in games else user_game.get(uid)
        if not gcid or gcid not in games: return
        g = games[gcid]
        if uid != g.host_id: return await q.answer("فقط میزبان!", show_alert=True)
        if g.state != "day": return await q.answer("الان رأی نیست!", show_alert=True)
        await q.message.delete(); return await start_vote_flow(gcid, ctx)
    gcid = user_game.get(uid)
    if not gcid or gcid not in games: return
    g = games[gcid]
    if uid not in g.players or not g.players[uid]["alive"]: return
    if data == "night:done":
        g.night_done.add(uid); await safe_edit(ctx.bot, uid, q.message.message_id, "✅ ثبت شد!")
        if len(g.night_done) >= len([u for u in g.alive() if u > 0]): await resolve_night(gcid, ctx)
        return
    if data.startswith("night:"):
        if g.state != "night": return
        parts = data.split(":"); act = parts[1]; role = g.players[uid]["role"]
        if act == "shadow":
            if role != "رئیس مافیا" or g.shadow_used: return await q.answer("نمیشه!", show_alert=True)
            g.shadow_used = True; g.actions["shadow"] = True
            return await safe_edit(ctx.bot, uid, q.message.message_id, "🌑 فعال شد!")
        if len(parts) < 3: return
        target = int(parts[2])
        if act == "mkill":
            if "mkill" not in g.actions:
                g.actions["mkill"] = target
                if g.actions.get("shadow"):
                    await q.message.reply_text("🌑 هدف دوم:", reply_markup=kb_targets(g, "night:mkill2", exclude=target))
                else: await safe_edit(ctx.bot, uid, q.message.message_id, f"🔫 هدف: <b>{esc(g.players[target]['name'])}</b>")
            else:
                g.actions["mkill2"] = target
                await safe_edit(ctx.bot, uid, q.message.message_id, f"🌑 هدف دوم: <b>{esc(g.players[target]['name'])}</b>")
        elif act == "doc":
            if target == g.last_doc: return await q.answer("پشت سر هم نه!", show_alert=True)
            g.actions["doc"] = target; await safe_edit(ctx.bot, uid, q.message.message_id, f"💉 <b>{esc(g.players[target]['name'])}</b>")
        elif act == "det":
            p = g.players[target]; res = "🔴 مافیا" if p["team"]=="mafia" else "🔵 شهر"
            await safe_edit(ctx.bot, uid, q.message.message_id, f"🕵️‍♂️ <b>{esc(p['name'])}</b>: {res}")
        elif act == "snip":
            if g.sniper_used: return await q.answer("تیرت رفته!", show_alert=True)
            g.sniper_used = True; g.actions["snip"] = target
            await safe_edit(ctx.bot, uid, q.message.message_id, f"🎯 <b>{esc(g.players[target]['name'])}</b>")
        elif act == "guard":
            if target == g.last_guard: return await q.answer("پشت سر هم نه!", show_alert=True)
            g.actions["guard"] = target; await safe_edit(ctx.bot, uid, q.message.message_id, f"🛡️ <b>{esc(g.players[target]['name'])}</b>")
        elif act == "wheal":
            g.witch_heal_used = True
            await q.message.reply_text("💊 نجات کی؟", reply_markup=kb_targets(g, "night:wheal_t")); await q.message.delete()
        elif act == "wheal_t":
            g.actions["wheal"] = target; await safe_edit(ctx.bot, uid, q.message.message_id, f"💊 <b>{esc(g.players[target]['name'])}</b>")
        elif act == "wpoison":
            g.witch_poison_used = True
            await q.message.reply_text("☠️ سم کی؟", reply_markup=kb_targets(g, "night:wpoison_t")); await q.message.delete()
        elif act == "wpoison_t":
            g.actions["wpoison"] = target; await safe_edit(ctx.bot, uid, q.message.message_id, f"☠️ <b>{esc(g.players[target]['name'])}</b>")
        elif act == "judge":
            g.actions["judge"] = target; await safe_edit(ctx.bot, uid, q.message.message_id, f"⚖️ <b>{esc(g.players[target]['name'])}</b>")
        g.night_done.add(uid); save_games()
        if len(g.night_done) >= len([u for u in g.alive() if u > 0]): await resolve_night(gcid, ctx)
        return
    if data.startswith("vote:") and g.state == "voting":
        if uid not in g.vote_eligible or uid in g.votes: return await q.answer("نمیشه!", show_alert=True)
        target = int(data.split(":")[1])
        if not g.players[target]["alive"]: return await q.answer("مرده!", show_alert=True)
        g.votes[uid] = target
        await safe_edit(ctx.bot, uid, q.message.message_id, f"🗳️ رأی تو: <b>{esc(g.players[target]['name'])}</b>")
        if len(g.votes) >= len(g.vote_eligible): await resolve_vote(gcid, ctx)
        return

async def dm_router(update, ctx):
    if update.effective_chat.type != "private": return
    uid = update.effective_user.id
    msg = update.message
    if not msg: return
    if is_banned(uid): return
    if not await is_joined(ctx.bot, uid):
        return await msg.reply_text(gate_text(), parse_mode=ParseMode.HTML, reply_markup=gate_kb())
    aid = config.get("admin_id", 0)
    if uid == aid and aid != 0:
        if msg.reply_to_message:
            tid = msg_map.get(("admin", msg.reply_to_message.message_id))
            if tid: return await send_to_user(ctx, tid, uid, msg)
        p = admin_pending_reply.pop(uid, None)
        if p: return await send_to_user(ctx, p, uid, msg)
    tid = None
    if msg.reply_to_message: tid = msg_map.get(("user", msg.reply_to_message.message_id))
    if not tid: tid = user_active_ticket.get(uid)
    if tid and tid in tickets and tickets[tid].get("open", True):
        return await send_to_admin(ctx, tid, uid, msg)
    img, vid, prompt = _detect_ai(msg.text or "")
    if img or vid:
        return await _do_ai_image(update, ctx, prompt, is_video=vid)
    if msg.text and not is_admin(uid):
        return await _do_ai_chat(update, ctx, msg.text)

async def group_router(update, ctx):
    if update.effective_chat.type not in ("group", "supergroup"): return
    uid = update.effective_user.id if update.effective_user else None
    if not uid or is_banned(uid): return
    msg = update.message
    if not msg or not msg.text: return
    if msg.text.startswith("/"): return
    if not await is_joined(ctx.bot, uid): return
    img, vid, prompt = _detect_ai(msg.text)
    if img or vid:
        await _do_ai_image(update, ctx, prompt, is_video=vid)

# ═══════════════════════════════════════
# 🌐 Webhook + Main
# ═══════════════════════════════════════

application = None

async def periodic_save():
    while True:
        await asyncio.sleep(60)
        try: save_stats()
        except: pass

async def webhook_handler(request):
    try:
        data = await request.json()
        update = Update.de_json(data, application.bot)
        asyncio.create_task(application.process_update(update))
    except Exception as e: logging.warning(f"webhook err: {e}")
    return web.Response(text="OK")

async def health_handler(request):
    return web.Response(text="Mafia Bot Alive!")

async def main_webhook():
    global application
    load_all()
    application = Application.builder().token(BOT_TOKEN).build()
    # دستورات
    for name, fn in [("start", cmd_start), ("guide", cmd_guide), ("help", cmd_guide),
                     ("rules", cmd_rules), ("id", cmd_id), ("admin", cmd_admin),
                     ("adminpanel", cmd_adminpanel), ("users", cmd_users),
                     ("userinfo", cmd_userinfo), ("broadcast", cmd_broadcast),
                     ("ban", cmd_ban), ("unban", cmd_unban), ("banned", cmd_banned),
                     ("sysstats", cmd_sysstats), ("backup", cmd_backup),
                     ("setchannel", cmd_setchannel), ("delchannel", cmd_delchannel),
                     ("profile", gated(cmd_profile)), ("stats", gated(cmd_profile)),
                     ("top", gated(cmd_top)), ("support", gated(cmd_support)),
                     ("reply", cmd_reply), ("ai", gated(cmd_ai)), ("model", gated(cmd_model)),
                     ("newgame", gated(cmd_newgame)), ("join", gated(cmd_join)),
                     ("leave", gated(cmd_leave)), ("startgame", gated(cmd_startgame)),
                     ("vote", gated(cmd_vote)), ("endgame", gated(cmd_endgame)),
                     ("offline", gated(cmd_offline))]:
        application.add_handler(CommandHandler(name, fn))
    application.add_handler(CallbackQueryHandler(cb_router))
    application.add_handler(MessageHandler(filters.ALL, pre_track), group=-1)
    application.add_handler(MessageHandler(filters.ChatType.PRIVATE & ~filters.COMMAND, dm_router))
    application.add_handler(MessageHandler(filters.ChatType.GROUPS & ~filters.COMMAND, group_router))

    await application.initialize()
    await application.start()
    if WEBHOOK_URL:
        wh = f"{WEBHOOK_URL}/{BOT_TOKEN}"
        await application.bot.set_webhook(url=wh, drop_pending_updates=True)
        print("Webhook set:", wh)

    asyncio.create_task(periodic_save())

    app_web = web.Application()
    app_web.router.add_get("/", health_handler)
    app_web.router.add_get("/health", health_handler)
    app_web.router.add_post(f"/{BOT_TOKEN}", webhook_handler)
    runner = web.AppRunner(app_web)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    print(f"🚀 Server on port {PORT}")
    await asyncio.Event().wait()

if __name__ == "__main__":
    asyncio.run(main_webhook())
