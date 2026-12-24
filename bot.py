import asyncio, json, random, os, logging, html, time, urllib.parse, io
from aiohttp import web
from PIL import Image
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto, InputFile
from telegram.constants import ParseMode
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get("BOT_TOKEN", "9148164338:AAEBZS7ysGiMnl5v6LtXgeeU5TnQ4Nf7SDs")
WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "").rstrip("/")
PORT = int(os.environ.get("PORT", 8080))
DEFAULT_ADMIN = 8356098018

CONFIG_FILE, STATS_FILE, SUPPORT_FILE, GAME_FILE = "bot_config.json", "mafia_stats.json", "support_data.json", "mafia_data.json"
config = {"admin_id": DEFAULT_ADMIN, "channel": "", "link": "", "force_join": False, "banned": []}
stats, games, user_game = {}, {}, {}
tickets, msg_map, user_active_ticket, admin_pending_reply = {}, {}, {}, {}
next_ticket_id, dirty_stats, START_TIME = 1001, False, time.time()

NIGHT_TIME, DAY_TIME, VOTE_TIME, RUNOFF_TIME = 90, 90, 90, 45
AI_RATE_CHAT, AI_RATE_IMG, AI_RATE_VID = 30, 20, 5

AI_MODELS = {
    "flux": "🎨 فلوکس (بهترین)",
    "turbo": "⚡ توربو (سریع)",
    "flux-realism": "📷 واقع‌گرا",
    "flux-anime": "🎌 انیمه",
    "flux-3d": "🧊 سه‌بعدی",
    "any-dark": "🌑 دارک",
}
AI_STYLES = {
    "none": ("", "بدون استایل"),
    "realistic": (", photorealistic, highly detailed, 8k, sharp focus, professional photography, natural lighting", "📷 واقع‌گرا"),
    "anime": (", anime style, studio ghibli, manga, japanese art, vibrant colors", "🎌 انیمه"),
    "cinematic": (", cinematic, dramatic lighting, movie poster, epic composition, 4k, film grain", "🎬 سینمایی"),
    "3d": (", 3d render, octane render, blender, highly detailed, soft shadows", "🧊 سه‌بعدی"),
    "cyberpunk": (", cyberpunk, neon lights, futuristic, dark atmosphere, blade runner style", "🌃 سایبرپانک"),
    "fantasy": (", fantasy art, magical, ethereal, digital painting, magical atmosphere", "🧙 فانتزی"),
    "cartoon": (", cartoon style, pixar, disney, cute, colorful, friendly", "🎨 کارتونی"),
    "oil": (", oil painting, classical art, renaissance, brush strokes, masterpiece", "🖼️ نقاشی"),
    "watercolor": (", watercolor painting, soft colors, artistic, delicate brush", "💧 آبرنگ"),
}
PERSONALITIES = {
    "karaji": "تو یه رفیق کرجی خفن و لاتی هستی، خودمونی و باحال. از «داداش»، «رفیق»، «حاجی»، «مشتی»، «پدر»، «بزن بریم»، «خفن» استفاده کن. کوتاه و باحال جواب بده. هیچ‌وقت خودت رو AI معرفی نکن.",
    "formal": "تو یه دستیار حرفه‌ای، مودب و کارآمد هستی. پاسخ‌های دقیق، کامل و محترمانه بده. از کلمات رسمی استفاده کن.",
    "funny": "تو یه شخصیت طنز و بامزه هستی که همه‌چیز رو با شوخی و خنده جواب می‌ده. جوک بگو و بخندون.",
    "romantic": "تو یه شخصیت عاشقانه و شاعرانه هستی. با کلمات زیبا، تشبیهات عاشقانه و حس لطیف جواب بده.",
    "hacker": "تو یه هکر حرفه‌ای با لحن تکنیکال هستی. از اصطلاحات کامپیوتری استفاده کن. مثلا: «فایربال بایپس شد»، «پیلود فعال شد».",
    "wise": "تو یه استاد دانا و حکیم هستی. با مثال، ضرب‌المثل و منطق جواب بده. عمیق و آگاهانه صحبت کن.",
}
user_ai_model, user_ai_style, user_ai_hq, user_personality = {}, {}, {}, {}
user_ai_calls, user_chat_history = {}, {}

def esc(t): return html.escape(str(t))

def _load(p, d):
    if not os.path.exists(p): return d
    try:
        with open(p, "r", encoding="utf-8") as f: return json.load(f)
    except: return d

def _save(p, data):
    try:
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, p)
    except Exception as e: logger.warning(f"save {p}: {e}")

def save_config(): _save(CONFIG_FILE, config)
def save_stats(): _save(STATS_FILE, stats)
def save_support(): _save(SUPPORT_FILE, {"next_ticket_id": next_ticket_id, "tickets": tickets, "user_active_ticket": {str(k): v for k, v in user_active_ticket.items()}})
def save_games(): _save(GAME_FILE, {str(cid): g.to_dict() for cid, g in games.items() if cid > 0})

def load_all():
    global stats, tickets, user_active_ticket, next_ticket_id
    c = _load(CONFIG_FILE, {})
    if isinstance(c, dict): config.update(c)
    if not config.get("admin_id"): config["admin_id"] = DEFAULT_ADMIN
    if not isinstance(config.get("banned"), list): config["banned"] = []
    stats = _load(STATS_FILE, {})
    if not isinstance(stats, dict): stats = {}
    s = _load(SUPPORT_FILE, {})
    if isinstance(s, dict):
        tickets = s.get("tickets", {})
        next_ticket_id = int(s.get("next_ticket_id", 1001))
        uat = s.get("user_active_ticket", {})
        user_active_ticket = {int(k): v for k, v in uat.items() if str(k).lstrip('-').isdigit()}
    for cid, d in _load(GAME_FILE, {}).items():
        try:
            g = Game.from_dict(d); games[int(cid)] = g
            for u in g.players:
                if u > 0: user_game[u] = int(cid)
        except: pass

def is_admin(uid): return uid in (config.get("admin_id"), DEFAULT_ADMIN) and uid != 0
def is_banned(uid): return uid in (config.get("banned") or [])

def track_user(uid, u):
    global dirty_stats
    if not uid or uid < 0: return
    k, now = str(uid), int(time.time())
    if k not in stats:
        stats[k] = {"name": u.first_name or "ناشناس", "username": u.username or "", "wins": 0, "games": 0, "coins": 0, "messages": 0, "ai_calls": 0, "tickets": 0, "first_seen": now, "last_seen": now}
    else:
        if u.first_name: stats[k]["name"] = u.first_name
        if u.username: stats[k]["username"] = u.username
    stats[k]["messages"] = stats[k].get("messages", 0) + 1
    stats[k]["last_seen"] = now
    dirty_stats = True

def record_stats(uid, name, won):
    if not uid or uid < 0: return
    k = str(uid)
    if k not in stats:
        stats[k] = {"name": name, "username": "", "wins": 0, "games": 0, "coins": 0, "messages": 0, "ai_calls": 0, "tickets": 0, "first_seen": int(time.time()), "last_seen": int(time.time())}
    stats[k]["name"] = name
    stats[k]["games"] = stats[k].get("games", 0) + 1
    if won:
        stats[k]["wins"] = stats[k].get("wins", 0) + 1
        stats[k]["coins"] = stats[k].get("coins", 0) + 10
    else: stats[k]["coins"] = stats[k].get("coins", 0) + 2
    save_stats()

def get_rank(w):
    if w >= 20: return "👑 افسانه مافیا"
    if w >= 10: return "🕶️ پدرخوانده"
    if w >= 5: return "🔥 کاپو"
    if w >= 2: return "🔫 سرباز"
    return "🐣 تازه‌کار"

def check_rate(uid, kind):
    if is_admin(uid): return True, 999
    now = time.time()
    key = f"rate_{kind}"
    calls = user_ai_calls.get(key, {}).get(uid, [])
    calls = [t for t in calls if now - t < 3600]
    limit = {"chat": AI_RATE_CHAT, "img": AI_RATE_IMG, "vid": AI_RATE_VID}.get(kind, 20)
    if len(calls) >= limit: return False, 0
    calls.append(now)
    user_ai_calls.setdefault(key, {})[uid] = calls
    return True, limit - len(calls)

async def safe_send(bot, chat_id, text, **kw):
    try: return await bot.send_message(chat_id, text, parse_mode=ParseMode.HTML, **kw)
    except Exception as e: logger.warning(f"send {chat_id}: {e}"); return None

async def is_joined(bot, uid):
    if not config.get("force_join") or not config.get("channel"): return True
    if is_admin(uid): return True
    try:
        m = await bot.get_chat_member(config["channel"], uid)
        return m.status in ("member", "administrator", "creator")
    except: return False

def gate_text(): return "🔒 <b>عضویت اجباری!</b>\n<blockquote>داداش اول عضو کانالمون شو!</blockquote>"
def gate_kb():
    rows = [[InlineKeyboardButton("📢 عضویت", url=config["link"])]] if config.get("link") else []
    rows.append([InlineKeyboardButton("✅ عضو شدم", callback_data="fj:check")])
    return InlineKeyboardMarkup(rows)

# ================== AI ==================
def _detect_ai(text):
    t = (text or "").strip().lower()
    if not t: return False, False, None
    vid = any(k in t for k in ["ویدیو بساز", "ویدئو بساز", "انیمیشن بساز", "انیمیشن درست", "فیلم بساز", "make video", "animation"])
    img = any(k in t for k in ["عکس بساز", "عکس از", "تصویر بساز", "تصویر از", "عکس بکش", "عکس درست", "draw ", "generate image", "make image", "make a picture", "سلفی بساز"])
    if not (img or vid) and any(k in t for k in ["بساز", "درست کن", "بکش"]):
        if any(k in t for k in ["عکس", "تصویر", "پروفایل", "نقش", "سلفی", "سالن", "منظره", "شیر", "دختر", "پسر", "ماشین", "غذا", "حیوان", "پرتره", "anime", "photo", "image"]):
            img = True
    if not (img or vid): return False, False, None
    p = text.strip()
    for w in sorted(["عکس بساز", "عکس از", "تصویر بساز", "تصویر از", "عکس بکش", "عکس درست", "انیمیشن بساز", "انیمیشن درست", "ویدیو بساز", "فیلم بساز", "بکش", "برام", "برای من", "یه عکس", "یک عکس", "یه", "یک", "بساز", "درست کن", "بکن"], key=len, reverse=True):
        p = p.replace(w, " ")
    p = " ".join(p.split()).strip()
    return (img, vid, p) if len(p) >= 2 else (False, False, None)

async def _pollinations_image(prompt, model="flux", seed=None, w=1024, h=1024, negative=None):
    params = {"width": w, "height": h, "model": model, "nologo": "true", "enhance": "true"}
    if seed is not None: params["seed"] = seed
    if negative: params["negative_prompt"] = negative
    url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(prompt)}?{urllib.parse.urlencode(params)}"
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get(url, timeout=aiohttp.ClientTimeout(total=180)) as r:
                if r.status == 200: return await r.read(), None
                return None, f"HTTP {r.status}"
    except asyncio.TimeoutError: return None, "زمان تمام شد"
    except Exception as e: return None, str(e)

async def _pollinations_chat(messages, model="openai"):
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post("https://text.pollinations.ai/openai", json={"model": model, "messages": messages}, timeout=aiohttp.ClientTimeout(total=90)) as r:
                if r.status != 200: return None, f"HTTP {r.status}"
                data = await r.json()
                txt = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
                return txt, None
    except asyncio.TimeoutError: return None, "زمان تمام شد"
    except Exception as e: return None, str(e)

async def _do_ai_chat(update, ctx, user_text):
    uid, chat_id = update.effective_user.id, update.effective_chat.id
    ok, _ = check_rate(uid, "chat")
    if not ok:
        return await update.message.reply_text("🥵 <b>داداش زیاده حرف زدی!</b>\n<blockquote>یه ساعت صبر کن.</blockquote>", parse_mode=ParseMode.HTML)
    thinking = await update.message.reply_text("💭")
    try:
        system = PERSONALITIES.get(user_personality.get(uid, "karaji"), PERSONALITIES["karaji"])
        history = user_chat_history.get(uid, [])
        messages = [{"role": "system", "content": system}] + history[-6:] + [{"role": "user", "content": user_text}]
        reply, err = await _pollinations_chat(messages)
        if err or not reply:
            return await thinking.edit_text(f"❌ خطا: {err or 'جوابی نیومد'}")
        reply = reply[:4000]
        await thinking.edit_text(reply)
        history.append({"role": "user", "content": user_text[:500]})
        history.append({"role": "assistant", "content": reply[:500]})
        user_chat_history[uid] = history[-12:]
        stats.setdefault(str(uid), {}).setdefault("ai_calls", 0)
        stats[str(uid)]["ai_calls"] += 1; dirty_stats = True
    except Exception as e:
        await thinking.edit_text(f"❌ خطا: {esc(e)}")

async def _do_ai_image(update, ctx, prompt, is_video=False):
    uid, chat_id = update.effective_user.id, update.effective_chat.id
    kind = "vid" if is_video else "img"
    ok, _ = check_rate(uid, kind)
    if not ok:
        return await update.message.reply_text("🥵 <b>داداش زیاده روی کردی!</b>\n<blockquote>سهمت تموم شد.</blockquote>", parse_mode=ParseMode.HTML)
    model = user_ai_model.get(uid, "flux")
    style = user_ai_style.get(uid, "none")
    style_suffix = AI_STYLES.get(style, ("", ""))[0]
    hq = user_ai_hq.get(uid, False)
    size = 1280 if hq else 1024
    full_prompt = f"{prompt}{style_suffix}"
    msg = await update.message.reply_text(f"🎨 <b>در حال ساخت...</b>\n<blockquote>📝 {esc(prompt)}\n🎯 {AI_MODELS.get(model, model)} | {AI_STYLES.get(style, ('','?'))[1]}{' | HD' if hq else ''}</blockquote>", parse_mode=ParseMode.HTML)
    try:
        if is_video:
            base_seed = random.randint(1, 999999)
            motions = ["starting position, subtle motion", "beginning to move", "in motion, dynamic", "mid-action", "continuing movement", "final position"]
            frames = []
            for i, m in enumerate(motions):
                b, _ = await _pollinations_image(f"{full_prompt}, {m}, cinematic, smooth animation", model=model, seed=base_seed+i, w=768, h=768)
                if b: frames.append(b)
                await asyncio.sleep(0.5)
            if len(frames) < 3:
                return await msg.edit_text("❌ خطا داد داداش، دوباره امتحان کن.")
            # Combine into GIF
            try:
                images = []
                for fb in frames:
                    img = Image.open(io.BytesIO(fb)).convert("RGB")
                    img.thumbnail((640, 640))
                    images.append(img)
                output = io.BytesIO()
                images[0].save(output, format="GIF", save_all=True, append_images=images[1:], duration=800, loop=0, optimize=True)
                output.seek(0)
                await msg.delete()
                await ctx.bot.send_animation(chat_id, animation=output, caption=f"🎬 <b>انیمیشن ساخته شد!</b>\n<blockquote>📝 {esc(prompt)}</blockquote>", parse_mode=ParseMode.HTML)
            except Exception as gif_err:
                await msg.delete()
                await ctx.bot.send_media_group(chat_id, media=[InputMediaPhoto(f) for f in frames])
                await ctx.bot.send_message(chat_id, f"🎬 <b>{len(frames)} فریم ساخته شد</b>\n<blockquote>📝 {esc(prompt)}</blockquote>", parse_mode=ParseMode.HTML)
        else:
            b, e = await _pollinations_image(full_prompt, model=model, w=size, h=size)
            if not b: return await msg.edit_text(f"❌ خطا: {esc(e)}")
            await msg.delete()
            await ctx.bot.send_photo(chat_id, photo=b, caption=f"🎨 <b>ساخته شد داداش!</b>\n<blockquote>📝 {esc(prompt)}\n🎯 {AI_MODELS.get(model, model)} | {AI_STYLES.get(style, ('','?'))[1]}</blockquote>\n💡 /mode /style /hq", parse_mode=ParseMode.HTML)
        stats.setdefault(str(uid), {}).setdefault("ai_calls", 0)
        stats[str(uid)]["ai_calls"] += 1; dirty_stats = True
    except Exception as e:
        await msg.edit_text(f"❌ خطا: {esc(e)}")

async def cmd_ai(update, ctx):
    parts = update.message.text.split(maxsplit=1)
    if len(parts) < 2:
        return await update.message.reply_text("🎨 <b>عکس/انیمیشن بساز!</b>\n<blockquote>مثال:\n<code>/ai دخترونه نئون</code>\n<code>/ai رقص آتش، انیمیشن</code>\n<code>/ai شیر با تاج طلا، سینمایی</code></blockquote>\n🎨 /style | 🖼️ /hq | /model", parse_mode=ParseMode.HTML)
    p = parts[1].strip()
    await _do_ai_image(update, ctx, p, is_video=any(k in p.lower() for k in ["ویدیو", "انیمیشن", "فیلم", "video", "animation"]))

async def cmd_ask(update, ctx):
    parts = update.message.text.split(maxsplit=1)
    if len(parts) < 2:
        return await update.message.reply_text("💬 <b>سوال بپرس!</b>\n<blockquote>مثال: /ask چطوری؟</blockquote>", parse_mode=ParseMode.HTML)
    await _do_ai_chat(update, ctx, parts[1].strip())

async def cmd_model(update, ctx):
    kb = InlineKeyboardMarkup([[InlineKeyboardButton(lbl, callback_data=f"aimodel:{k}")] for k, lbl in AI_MODELS.items()])
    await update.message.reply_text("🎨 <b>مدل AI:</b>", parse_mode=ParseMode.HTML, reply_markup=kb)

async def cmd_style(update, ctx):
    kb = InlineKeyboardMarkup([[InlineKeyboardButton(lbl, callback_data=f"aistyle:{k}")] for k, (_, lbl) in AI_STYLES.items()])
    await update.message.reply_text("🎨 <b>استایل عکس:</b>", parse_mode=ParseMode.HTML, reply_markup=kb)

async def cmd_mode(update, ctx):
    kb = InlineKeyboardMarkup([[InlineKeyboardButton(lbl, callback_data=f"aimode:{k}")] for k, lbl in [
        ("karaji", "🕶️ کرجی (پیش‌فرض)"), ("formal", "👔 رسمی"), ("funny", "😂 طنز"),
        ("romantic", "💕 رمانتیک"), ("hacker", "💻 هکر"), ("wise", "🧙 حکیم")]])
    await update.message.reply_text("🎭 <b>شخصیت چت:</b>", parse_mode=ParseMode.HTML, reply_markup=kb)

async def cmd_hq(update, ctx):
    uid = update.effective_user.id
    user_ai_hq[uid] = not user_ai_hq.get(uid, False)
    await update.message.reply_text(f"🖼️ HD: <b>{'ON ✅' if user_ai_hq[uid] else 'OFF ❌'}</b>", parse_mode=ParseMode.HTML)

# ================== MAFIA (کوتاه‌شده) ==================
ROLES = {
    "رئیس مافیا": ("mafia", "👑", "یک بار سایه سیاه."), "مافیا": ("mafia", "🔫", "سرباز مافیا."),
    "دکتر": ("city", "💉", "درمان شبانه."), "کارآگاه": ("city", "🕵️‍♂️", "استعلام شبانه."),
    "تک‌تیرانداز": ("city", "🎯", "یک بار شلیک."), "محافظ": ("city", "🛡️", "محافظت شبانه."),
    "جادوگر": ("city", "🔮", "نجات/سم یک بار."), "قاضی": ("city", "⚖️", "محکوم به سکوت."),
    "دلقک": ("jester", "🃏", "با رأی مردم ببر."), "شهروند": ("city", "👤", "اکشن شبانه نداری."),
}
DIST = {
    6: ["رئیس مافیا","دکتر","کارآگاه","شهروند","شهروند","شهروند"],
    7: ["رئیس مافیا","دکتر","کارآگاه","تک‌تیرانداز","شهروند","شهروند","شهروند"],
    8: ["رئیس مافیا","مافیا","دکتر","کارآگاه","تک‌تیرانداز","محافظ","جادوگر","شهروند"],
    9: ["رئیس مافیا","مافیا","دکتر","کارآگاه","تک‌تیرانداز","محافظ","جادوگر","دلقک","شهروند"],
    10: ["رئیس مافیا","مافیا","مافیا","دکتر","کارآگاه","تک‌تیرانداز","محافظ","جادوگر","دلقک","شهروند"],
    11: ["رئیس مافیا","مافیا","مافیا","دکتر","کارآگاه","تک‌تیرانداز","محافظ","جادوگر","قاضی","دلقک","شهروند"],
    12: ["رئیس مافیا","مافیا","مافیا","دکتر","کارآگاه","تک‌تیرانداز","محافظ","جادوگر","قاضی","دلقک","شهروند","شهروند"],
    13: ["رئیس مافیا","مافیا","مافیا","مافیا","دکتر","کارآگاه","تک‌تیرانداز","محافظ","جادوگر","قاضی","دلقک","شهروند","شهروند"],
    14: ["رئیس مافیا","مافیا","مافیا","مافیا","دکتر","کارآگاه","تک‌تیرانداز","محافظ","جادوگر","قاضی","دلقک","شهروند","شهروند","شهروند"],
    15: ["رئیس مافیا","مافیا","مافیا","مافیا","دکتر","کارآگاه","تک‌تیرانداز","محافظ","جادوگر","قاضی","دلقک","شهروند","شهروند","شهروند","شهروند"],
}
BOT_NAMES = ["🦅 کاوه","🐍 سارا","🐺 رضا","🦂 مریم","🐉 آرش","🦈 بهرام","🦊 نگار","🐊 سام"]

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
        return "city" if m == 0 else ("mafia" if m >= (c + j) else None)
    def to_dict(self):
        return {"chat_id": self.chat_id, "host_id": self.host_id, "players": {str(k): v for k, v in self.players.items()},
            "state": self.state, "day": self.day, "shadow_used": self.shadow_used, "sniper_used": self.sniper_used,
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
    return "\n".join(f"{i}. {'🟢' if p['alive'] else '💀'} <b>{esc(p['name'])}</b>{' 🤖' if u<0 else ''}" for i,(u,p) in enumerate(g.players.items(), 1))

def kb_targets(g, prefix, exclude=None, extra=None):
    items = [(u,p) for u,p in g.alive().items() if u != exclude]
    rows = [[InlineKeyboardButton(p["name"], callback_data=f"{prefix}:{u}") for u,p in items[i:i+2]] for i in range(0, len(items), 2)]
    if extra: rows.extend(extra)
    rows.append([InlineKeyboardButton("❌ لغو", callback_data="cancel")])
    return InlineKeyboardMarkup(rows)

async def start_night(cid, ctx):
    g = games.get(cid)
    if not g: return
    g.state, g.actions, g.night_done = "night", {}, set(); save_games()
    for u, p in g.alive().items():
        if u < 0: continue
        r = p["role"]
        try:
            if r == "رئیس مافیا":
                await safe_send(ctx.bot, u, f"👑 <b>شب {g.day}</b>\n<blockquote>🎯 هدف؟</blockquote>", reply_markup=kb_targets(g, "night:mkill", extra=[[InlineKeyboardButton("✅ پایان", callback_data="night:done")]]))
                if not g.shadow_used: await safe_send(ctx.bot, u, "🌑 <b>سایه سیاه:</b>", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🌑 فعال", callback_data="night:shadow")]]))
            elif r == "مافیا": await safe_send(ctx.bot, u, f"🔫 <b>شب {g.day}</b>", reply_markup=kb_targets(g, "night:mkill", extra=[[InlineKeyboardButton("✅ پایان", callback_data="night:done")]]))
            elif r == "دکتر": await safe_send(ctx.bot, u, f"💉 <b>شب {g.day}</b>", reply_markup=kb_targets(g, "night:doc", exclude=g.last_doc, extra=[[InlineKeyboardButton("⏭ رد", callback_data="night:done")]]))
            elif r == "کارآگاه": await safe_send(ctx.bot, u, f"🕵️‍♂️ <b>شب {g.day}</b>", reply_markup=kb_targets(g, "night:det", exclude=u, extra=[[InlineKeyboardButton("⏭ رد", callback_data="night:done")]]))
            elif r == "تک‌تیرانداز" and not g.sniper_used: await safe_send(ctx.bot, u, f"🎯 <b>شب {g.day}</b>", reply_markup=kb_targets(g, "night:snip", exclude=u, extra=[[InlineKeyboardButton("⏭ نمی‌زنم", callback_data="night:done")]]))
            elif r == "محافظ": await safe_send(ctx.bot, u, f"🛡️ <b>شب {g.day}</b>", reply_markup=kb_targets(g, "night:guard", exclude=g.last_guard, extra=[[InlineKeyboardButton("⏭ رد", callback_data="night:done")]]))
            elif r == "جادوگر":
                rows = []
                if not g.witch_heal_used: rows.append([InlineKeyboardButton("💊 نجات", callback_data="night:wheal")])
                if not g.witch_poison_used: rows.append([InlineKeyboardButton("☠️ سم", callback_data="night:wpoison")])
                rows.append([InlineKeyboardButton("🔮 بی‌کار", callback_data="night:done")])
                await safe_send(ctx.bot, u, f"🔮 <b>شب {g.day}</b>", reply_markup=InlineKeyboardMarkup(rows))
            elif r == "قاضی": await safe_send(ctx.bot, u, f"⚖️ <b>شب {g.day}</b>", reply_markup=kb_targets(g, "night:judge", exclude=u, extra=[[InlineKeyboardButton("⏭ رد", callback_data="night:done")]]))
            else: await safe_send(ctx.bot, u, f"😴 <b>شب {g.day}</b>", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("✅ آماده", callback_data="night:done")]]))
        except: pass
    await asyncio.sleep(NIGHT_TIME)
    await resolve_night(cid, ctx)

async def resolve_night(cid, ctx):
    g = games.get(cid)
    if not g or g.state != "night": return
    g.state, g.phase_id = "resolving", g.phase_id + 1
    a = g.actions
    deaths = set()
    notes = []
    for x in [a.get("mkill"), a.get("mkill2")]:
        if x and x not in (a.get("doc"), a.get("guard"), a.get("wheal")): deaths.add(x)
    if a.get("wpoison"): deaths.add(a.get("wpoison"))
    if a.get("snip"):
        if g.players[a["snip"]]["team"] == "mafia": deaths.add(a["snip"])
        else:
            for u,p in g.alive().items():
                if p["role"] == "تک‌تیرانداز": deaths.add(u)
    dead_names = []
    for d in deaths:
        if d in g.players and g.players[d]["alive"]:
            g.players[d]["alive"] = False
            p = g.players[d]
            dead_names.append(f"🩸 <b>{esc(p['name'])}</b> — {ROLES[p['role']][1]} <b>{esc(p['role'])}</b>")
    g.last_doc, g.last_guard = a.get("doc"), a.get("guard")
    save_games()
    lines = [f"☀️ <b>صبح روز {g.day}</b>"]
    if dead_names: lines.append("💀 <b>کشته‌ها:</b>"); lines.extend(f"<blockquote>{x}</blockquote>" for x in dead_names)
    else: lines.append("🕊️ <b>کسی نمرد!</b>")
    await safe_send(ctx.bot, g.main_chat(), "\n".join(lines))
    w = g.winner()
    if w: return await end_game(cid, ctx, w)
    g.state = "day"; save_games()
    await safe_send(ctx.bot, g.main_chat(), f"🗣️ روز {g.day} — بحث و /vote", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🗳 رأی‌گیری", callback_data="host:vote")]]))
    await asyncio.sleep(DAY_TIME)
    await start_vote_flow(cid, ctx)

async def start_vote_flow(cid, ctx):
    g = games.get(cid)
    if not g or g.state not in ("day", "runoff"): return
    g.state, g.votes = "voting", {}
    g.vote_eligible = set(g.alive().keys()) - g.silenced if g.state == "day" else set(g.alive().keys())
    for b in [u for u in g.vote_eligible if u < 0]:
        cands = [u for u in g.vote_eligible if u != b]
        if cands: g.votes[b] = random.choice(cands)
    await safe_send(ctx.bot, g.main_chat(), f"🗳️ <b>رأی‌گیری روز {g.day}</b>")
    for u in g.vote_eligible:
        if u < 0: continue
        try:
            kb = InlineKeyboardMarkup([[InlineKeyboardButton(g.players[x]["name"], callback_data=f"vote:{x}")] for x in g.runoff_candidates]) if g.state=="runoff" and g.runoff_candidates else kb_targets(g, "vote", exclude=u)
            await safe_send(ctx.bot, u, f"🗳️ <b>رأی روز {g.day}</b>", reply_markup=kb)
        except: pass
    await asyncio.sleep(RUNOFF_TIME if g.state == "runoff" else VOTE_TIME)
    await resolve_vote(cid, ctx)

async def resolve_vote(cid, ctx):
    g = games.get(cid)
    if not g or g.state != "voting": return
    if not g.votes: await safe_send(ctx.bot, g.main_chat(), "🤷 رأی نیومد!"); return await next_night(cid, ctx)
    tally = {}
    for t in g.votes.values(): tally[t] = tally.get(t, 0) + 1
    mx = max(tally.values()); top = [t for t,c in tally.items() if c == mx]
    if len(top) > 1 and not g.runoff_candidates:
        g.runoff_candidates, g.state = top, "runoff"
        await safe_send(ctx.bot, g.main_chat(), "⚖️ <b>تساوی! رأی مجدد</b>")
        return await start_vote_flow(cid, ctx)
    elim = random.choice(top) if len(top) > 1 else top[0]
    p = g.players[elim]; p["alive"] = False; save_games()
    await safe_send(ctx.bot, g.main_chat(), f"🩸 <b>{esc(p['name'])}</b> اعدام! نقش: {ROLES[p['role']][1]} <b>{esc(p['role'])}</b>")
    if p["team"] == "jester": return await end_game(cid, ctx, "jester", special_uid=elim)
    w = g.winner()
    if w: return await end_game(cid, ctx, w)
    await next_night(cid, ctx)

async def next_night(cid, ctx):
    g = games.get(cid)
    if not g: return
    g.day += 1; g.runoff_candidates, g.state = [], "night"; save_games()
    await safe_send(ctx.bot, g.main_chat(), f"🌙 <b>شب {g.day}...</b>")
    await start_night(cid, ctx)

async def end_game(cid, ctx, winner, special_uid=None):
    g = games.pop(cid, None)
    if not g: return
    banner = "🔴 <b>مافیا برد!</b>" if winner == "mafia" else ("🔵 <b>شهر برد!</b>" if winner == "city" else "🃏 <b>دلقک برد!</b>")
    lines = [banner, "", "🎭 <b>نقش‌ها:</b>"]
    for u, p in g.players.items():
        lines.append(f"<blockquote>{ROLES[p['role']][1]} <b>{esc(p['name'])}</b> — {esc(p['role'])}</blockquote>")
        won = (winner=="mafia" and p["team"]=="mafia") or (winner=="city" and p["team"]=="city") or (winner=="jester" and u==special_uid)
        record_stats(u, p["name"], won)
        if u > 0: user_game.pop(u, None)
    save_games()
    await safe_send(ctx.bot, g.main_chat(), "\n".join(lines), reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔁 مجدد", callback_data=f"rematch:{'off' if g.is_offline else 'grp'}")]]))

async def start_offline(update, ctx, size=6):
    uid, cid = update.effective_user.id, -update.effective_user.id
    if cid in games: return await safe_send(ctx.bot, uid, "⚠️ بازی فعال داری! /endgame")
    g = Game(cid, uid); g.is_offline = True; g.host_id = uid
    g.players[uid] = {"name": f"😎 {update.effective_user.first_name}", "role": None, "team": None, "alive": True}
    used, bid = {g.players[uid]["name"]}, -2001
    while len(g.players) < size:
        g.players[bid] = {"name": random.choice(BOT_NAMES), "role": None, "team": None, "alive": True}
        bid -= 1
    roles = DIST[size].copy(); random.shuffle(roles)
    ids = list(g.players.keys()); random.shuffle(ids)
    for i, r in zip(ids, roles): g.players[i]["role"], g.players[i]["team"] = r, ROLES[r][0]
    g.state, g.day = "night", 1; games[cid] = g; user_game[uid] = cid
    r = g.players[uid]["role"]
    await safe_send(ctx.bot, uid, f"🤖 <b>آفلاین {size} نفره</b>\n<blockquote>🎭 {ROLES[r][1]} <b>{esc(r)}</b>\n{esc(ROLES[r][2])}</blockquote>")
    await start_night(cid, ctx)

async def cmd_newgame(update, ctx):
    if update.effective_chat.type == "private": return await update.message.reply_text("توی گروه! /offline برای تمرین")
    cid, uid = update.effective_chat.id, update.effective_user.id
    if cid in games: return await update.message.reply_text("⚠️ بازی فعال! /endgame")
    g = Game(cid, uid); g.players[uid] = {"name": update.effective_user.first_name, "role": None, "team": None, "alive": True}
    games[cid] = g; user_game[uid] = cid; save_games()
    await update.message.reply_text(f"🕶️ <b>لابی مافیا</b>\n<blockquote>👑 {esc(update.effective_user.first_name)}\n👥 {len(g.players)}/15</blockquote>\n🔥 /join", parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🎮 پیوستن", callback_data="lobby:join"), InlineKeyboardButton("🚀 شروع", callback_data="lobby:start")]]))

async def cmd_join(update, ctx):
    cid, uid = update.effective_chat.id, update.effective_user.id
    if cid not in games or games[cid].state != "lobby": return await update.message.reply_text("❌ لابی فعال نیست.")
    g = games[cid]
    if uid in g.players or len(g.players) >= 15: return await update.message.reply_text("❌")
    g.players[uid] = {"name": update.effective_user.first_name, "role": None, "team": None, "alive": True}
    user_game[uid] = cid; save_games()
    await update.message.reply_text(f"✅ <b>{esc(update.effective_user.first_name)}</b> اومد ({len(g.players)}/15)", parse_mode=ParseMode.HTML)

async def cmd_leave(update, ctx):
    cid, uid = update.effective_chat.id, update.effective_user.id
    if cid not in games or games[cid].state != "lobby" or uid == games[cid].host_id: return
    if uid in games[cid].players: del games[cid].players[uid]; save_games(); await update.message.reply_text("🚪 خارج شدی.")

async def cmd_startgame(update, ctx):
    cid, uid = update.effective_chat.id, update.effective_user.id
    g = games.get(cid)
    if not g or uid != g.host_id: return await update.message.reply_text("❌ فقط میزبان!")
    if len(g.players) < 1: return await update.message.reply_text("❌")
    if len(g.players) < 6:
        bid = -2001
        while len(g.players) < 6:
            g.players[bid] = {"name": random.choice(BOT_NAMES), "role": None, "team": None, "alive": True}; bid -= 1
    n = len(g.players)
    roles = DIST.get(n, DIST[6]).copy(); random.shuffle(roles)
    uids = list(g.players.keys()); random.shuffle(uids)
    for u, r in zip(uids, roles):
        g.players[u]["role"], g.players[u]["team"] = r, ROLES[r][0]
        if u > 0: user_game[u] = cid
    g.state, g.day = "night", 1; save_games()
    for u, p in g.players.items():
        if u < 0: continue
        t, e, d = ROLES[p["role"]]
        try: await safe_send(ctx.bot, u, f"🕶️ <b>نقش محرمانه</b>\n<blockquote>{e} <b>{esc(p['role'])}</b></blockquote>\n{esc(d)}")
        except: pass
    await safe_send(ctx.bot, cid, f"🎬 <b>{n} نفره شد!</b>\n🌙 شب ۱...")
    await start_night(cid, ctx)

async def cmd_vote(update, ctx):
    cid, uid = update.effective_chat.id, update.effective_user.id
    if cid not in games or games[cid].host_id != uid: return
    await start_vote_flow(cid, ctx)

async def cmd_endgame(update, ctx):
    cid, uid = update.effective_chat.id, update.effective_user.id
    if cid not in games: return await update.message.reply_text("❌ بازی فعال نیست.")
    if uid != games[cid].host_id and not is_admin(uid): return
    g = games.pop(cid, None)
    if g:
        for u in g.players:
            if u > 0: user_game.pop(u, None)
    save_games(); await update.message.reply_text("🛑 بسته شد.")

async def cmd_offline(update, ctx):
    if update.effective_chat.type != "private": return await update.message.reply_text("آفلاین در چت خصوصی /offline")
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("۶ نفره ⚡", callback_data="off:start:6")],[InlineKeyboardButton("۸ نفره 🔥", callback_data="off:start:8")]])
    await update.message.reply_text("🎮 <b>آفلاین مافیای سیاه</b>", parse_mode=ParseMode.HTML, reply_markup=kb)

# ================== ADMIN/SUPPORT ==================
async def cmd_makeadmin(update, ctx):
    config["admin_id"] = update.effective_user.id; save_config()
    await update.message.reply_text(f"👑 <b>ادمین اصلی شدی!</b>\n<blockquote>🆔 <code>{update.effective_user.id}</code></blockquote>\n\n<code>/adminpanel /users /sysstats /broadcast /ban /debug</code>", parse_mode=ParseMode.HTML)

async def cmd_debug(update, ctx):
    if not is_admin(update.effective_user.id): return
    await update.message.reply_text(f"🔧 <b>Debug</b>\n<blockquote>👑 {config.get('admin_id')}\n👥 {len(stats)} users\n🎮 {len([c for c in games if c>0])} games\n🕐 {int(time.time()-START_TIME)}s\n🌐 {'Webhook' if WEBHOOK_URL else 'Polling'}</blockquote>", parse_mode=ParseMode.HTML)

async def cmd_adminpanel(update, ctx):
    if not is_admin(update.effective_user.id): return
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("👥 کاربران", callback_data="adm:users")],[InlineKeyboardButton("📊 آمار", callback_data="adm:sysstats")],[InlineKeyboardButton("🚫 بن‌شده‌ها", callback_data="adm:banned")]])
    await update.message.reply_text(f"👑 <b>پنل ادمین</b>\n<blockquote>👥 {len(stats)} کاربر</blockquote>", parse_mode=ParseMode.HTML, reply_markup=kb)

async def cmd_users(update, ctx):
    if not is_admin(update.effective_user.id): return
    if not stats: return await update.message.reply_text("خالیه.")
    items = sorted(stats.items(), key=lambda x: x[1].get("last_seen", 0), reverse=True)[:30]
    lines = [f"👥 <b>{len(stats)} کاربر:</b>"] + [f"{'🚫 ' if int(k) in (config.get('banned') or []) else ''}<b>{esc(s.get('name','?'))}</b>{' @'+esc(s['username']) if s.get('username') else ''} — <code>{k}</code>" for k,s in items]
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)

async def cmd_userinfo(update, ctx):
    if not is_admin(update.effective_user.id): return
    target = update.message.reply_to_message.from_user.id if update.message.reply_to_message else None
    if not target:
        try: target = int(update.message.text.split(maxsplit=1)[1])
        except: return await update.message.reply_text("آیدی بده یا ریپلای کن")
    s = stats.get(str(target))
    if not s: return await update.message.reply_text("کاربر نیست.")
    await update.message.reply_text(f"👤 <b>اطلاعات</b>\n<blockquote>🆔 <code>{target}</code>\n📛 <b>{esc(s.get('name','?'))}</b>\n🏆 {s.get('wins',0)}/{s.get('games',0)}\n💬 {s.get('messages',0)} | 🎨 {s.get('ai_calls',0)}</blockquote>", parse_mode=ParseMode.HTML)

async def cmd_broadcast(update, ctx):
    if not is_admin(update.effective_user.id): return
    parts = update.message.text.split(maxsplit=1)
    if len(parts) < 2: return await update.message.reply_text("فرمت: /broadcast متن")
    m = await update.message.reply_text("📤 در حال ارسال...")
    sent = failed = 0
    for k in list(stats.keys()):
        try:
            uid = int(k)
            if uid in (config.get("banned") or []): continue
            await ctx.bot.send_message(uid, f"📢 <b>پیام مدیریت:</b>\n\n{esc(parts[1])}", parse_mode=ParseMode.HTML)
            sent += 1
            if sent % 20 == 0: await asyncio.sleep(1)
        except: failed += 1
    await m.edit_text(f"✅ {sent} | ❌ {failed}")

async def cmd_ban(update, ctx):
    if not is_admin(update.effective_user.id): return
    target = update.message.reply_to_message.from_user.id if update.message.reply_to_message else None
    if not target:
        try: target = int(update.message.text.split(maxsplit=1)[1])
        except: return
    if target == config.get("admin_id"): return await update.message.reply_text("خودت رو نه!")
    bl = config.get("banned") or []
    if target not in bl: bl.append(target); config["banned"] = bl; save_config(); await update.message.reply_text(f"🚫 <code>{target}</code> بن شد.", parse_mode=ParseMode.HTML)

async def cmd_unban(update, ctx):
    if not is_admin(update.effective_user.id): return
    try: target = int(update.message.text.split(maxsplit=1)[1])
    except: return
    bl = config.get("banned") or []
    if target in bl: bl.remove(target); config["banned"] = bl; save_config(); await update.message.reply_text("✅ آنبن شد.")

async def cmd_banned(update, ctx):
    if not is_admin(update.effective_user.id): return
    bl = config.get("banned") or []
    await update.message.reply_text("خالیه." if not bl else "🚫:\n" + "\n".join(f"<code>{b}</code>" for b in bl), parse_mode=ParseMode.HTML)

async def cmd_sysstats(update, ctx):
    if not is_admin(update.effective_user.id): return
    await update.message.reply_text(f"📊 <b>آمار</b>\n<blockquote>👥 {len(stats)}\n🎮 {sum(s.get('games',0) for s in stats.values())}\n💬 {sum(s.get('messages',0) for s in stats.values())}\n🎨 {sum(s.get('ai_calls',0) for s in stats.values())}\n🕐 {int(time.time()-START_TIME)}s</blockquote>", parse_mode=ParseMode.HTML)

async def cmd_backup(update, ctx):
    if not is_admin(update.effective_user.id): return
    save_stats(); save_config(); save_support(); save_games()
    for f in [STATS_FILE, CONFIG_FILE, SUPPORT_FILE, GAME_FILE]:
        if os.path.exists(f):
            try: await update.message.reply_document(document=InputFile(f, filename=f))
            except: pass

async def cmd_setchannel(update, ctx):
    if not is_admin(update.effective_user.id): return
    parts = update.message.text.split(maxsplit=2)
    if len(parts) < 2: return await update.message.reply_text("فرمت: /setchannel @channel")
    ch = parts[1]
    link = parts[2] if len(parts) == 3 else (f"https://t.me/{ch.lstrip('@')}" if ch.startswith("@") else "")
    try:
        chat = await ctx.bot.get_chat(ch)
        config["channel"], config["link"], config["force_join"] = ch, link, True; save_config()
        await update.message.reply_text(f"✅ قفل فعال! {esc(chat.title or ch)}", parse_mode=ParseMode.HTML)
    except Exception as e: await update.message.reply_text(f"❌ {e}")

async def cmd_delchannel(update, ctx):
    if not is_admin(update.effective_user.id): return
    config["force_join"], config["channel"], config["link"] = False, "", ""; save_config()
    await update.message.reply_text("🔓 قفل برداشته شد.")

async def cmd_profile(update, ctx):
    k = str(update.effective_user.id)
    if k not in stats: return await update.message.reply_text("هنوز بازی نکردی! /offline یا /newgame")
    s = stats[k]
    await update.message.reply_text(f"👤 <b>{esc(s.get('name','?'))}</b>\n<blockquote>🏅 {get_rank(s.get('wins',0))}\n🏆 {s.get('wins',0)} | 🎮 {s.get('games',0)}\n🪙 {s.get('coins',0)} | 💬 {s.get('messages',0)} | 🎨 {s.get('ai_calls',0)}</blockquote>", parse_mode=ParseMode.HTML)

async def cmd_top(update, ctx):
    if not stats: return await update.message.reply_text("آماری نیست.")
    top = sorted(stats.values(), key=lambda x: x.get("wins", 0), reverse=True)[:10]
    await update.message.reply_text("👑 <b>برترین‌ها</b>\n" + "\n".join(f"{i}. <b>{esc(s.get('name','?'))}</b> — 🏆 {s.get('wins',0)}" for i,s in enumerate(top,1)), parse_mode=ParseMode.HTML)

async def cmd_support(update, ctx):
    if update.effective_chat.type != "private": return await update.message.reply_text("پشتیبانی در DM /support")
    uid = update.effective_user.id
    if is_admin(uid): return await update.message.reply_text("👑 ادمینی!")
    tid = user_active_ticket.get(uid)
    if not tid or tid not in tickets or not tickets[tid].get("open", True):
        tid = str(next_ticket_id); next_ticket_id += 1
        tickets[tid] = {"uid": uid, "open": True}; user_active_ticket[uid] = tid; save_support()
    await update.message.reply_text(f"📞 <b>پشتیبانی #{tid}</b>\n<blockquote>پیامت رو بفرست</blockquote>", parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔒 بستن", callback_data=f"sup:close:{tid}")]]))

async def cmd_reply(update, ctx):
    if update.effective_chat.type != "private" or not is_admin(update.effective_user.id): return
    parts = update.message.text.split(maxsplit=2)
    if len(parts) < 2: return await update.message.reply_text("فرمت: /reply TID متن")
    tid = parts[1].lstrip("#")
    if tid not in tickets: return await update.message.reply_text("❌ تیکت نیست.")
    if len(parts) == 3:
        hdr = await safe_send(ctx.bot, tickets[tid]["uid"], f"📩 <b>پاسخ — #{tid}</b>\n<blockquote>{esc(parts[2])}</blockquote>", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔒 بستن", callback_data=f"sup:close:{tid}")]]))
        if hdr: msg_map[("user", hdr.message_id)] = tid
        await update.message.reply_text("✅ رفت.")
    else:
        admin_pending_reply[update.effective_user.id] = tid
        await update.message.reply_text(f"✍️ پاسخ #{tid} رو بفرست:")

GUIDE_TEXT = (
    "📘 <b>راهنمای کامل مافیای سیاه</b> 🕶️\n\n"
    "🎮 <b>گروهی:</b> <code>/newgame → /join → /startgame</code>\n"
    "🤖 <b>آفلاین:</b> <code>/offline</code>\n\n"
    "💬 <b>چت با AI:</b> تو DM هر پیامی بنویسی جواب می‌گیری!\n"
    "🎭 <b>شخصیت‌ها:</b> /mode (کرجی، رسمی، طنز، رمانتیک، هکر، حکیم)\n\n"
    "🎨 <b>ساخت عکس:</b> «عکس شیر خفن بساز» یا <code>/ai پرامپت</code>\n"
    "🎬 <b>انیمیشن:</b> «ویدیو رقص آتش بساز» (GIF متحرک)\n"
    "🎨 <b>استایل:</b> /style | 🖼️ <b>HD:</b> /hq | 🎯 <b>مدل:</b> /model\n"
    "❓ <b>سوال:</b> /ask سوال\n\n"
    "📞 <b>پشتیبانی:</b> /support\n👑 <b>ادمین:</b> /adminpanel"
)

def main_menu_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💬 چت با AI", callback_data="info:chat_help"), InlineKeyboardButton("🎨 ساخت عکس", callback_data="info:img_help")],
        [InlineKeyboardButton("🎭 شخصیت چت", callback_data="cmd:mode"), InlineKeyboardButton("🎬 انیمیشن", callback_data="info:vid_help")],
        [InlineKeyboardButton("🎮 آفلاین", callback_data="off:start:6"), InlineKeyboardButton("📘 راهنما", callback_data="info:guide")],
        [InlineKeyboardButton("📞 پشتیبانی", callback_data="sup:open"), InlineKeyboardButton("👤 پروفایل", callback_data="info:profile")],
        [InlineKeyboardButton("🏆 برترین‌ها", callback_data="info:top")]
    ])

async def cmd_start(update, ctx):
    uid = update.effective_user.id
    track_user(uid, update.effective_user)
    if not await is_joined(ctx.bot, uid):
        return await update.message.reply_text(gate_text(), parse_mode=ParseMode.HTML, reply_markup=gate_kb())
    await update.message.reply_text(
        "🕶️ <b>داداش سلام! AI قدرتمند + بازی مافیا</b> 🕶️\n"
        "<blockquote>💬 چت هوشمند | 🎨 عکس | 🎬 انیمیشن | 🎮 مافیا\n"
        "هر پیامی تو DM بفرستی، جواب می‌گیری!</blockquote>\n"
        "⚔️ /newgame /offline | 📘 /guide | 🎨 /ai | 🎭 /mode",
        parse_mode=ParseMode.HTML, reply_markup=main_menu_kb())

async def cmd_guide(update, ctx): await update.message.reply_text(GUIDE_TEXT, parse_mode=ParseMode.HTML)
async def cmd_rules(update, ctx):
    await update.message.reply_text("📜 <b>نقش‌ها</b>\n" + "\n".join(f"<blockquote>{e} <b>{esc(r)}</b>: {esc(d)}</blockquote>" for r,(t,e,d) in ROLES.items()), parse_mode=ParseMode.HTML)
async def cmd_id(update, ctx): await update.message.reply_text(f"🆔 <code>{update.effective_user.id}</code>", parse_mode=ParseMode.HTML)

def gated(fn):
    async def wrapper(update, ctx):
        uid = update.effective_user.id
        if is_banned(uid): return
        if not await is_joined(ctx.bot, uid):
            if update.callback_query: await update.callback_query.answer("🔒 اول عضو کانال!", show_alert=True)
            elif update.message: await update.message.reply_text(gate_text(), parse_mode=ParseMode.HTML, reply_markup=gate_kb())
            return
        return await fn(update, ctx)
    return wrapper

# ================== ROUTERS ==================
async def cb_router(update, ctx):
    try:
        q = update.callback_query; await q.answer()
        data, uid, chat_id = q.data, update.effective_user.id, update.effective_chat.id
        track_user(uid, update.effective_user)
        if is_banned(uid): return
        if data == "fj:check":
            if await is_joined(ctx.bot, uid): await q.edit_message_text("✅ <b>تایید شد!</b>", parse_mode=ParseMode.HTML)
            else: await q.answer("❌ عضو نشدی!", show_alert=True)
            return
        if data == "info:guide": return await q.edit_message_text(GUIDE_TEXT, parse_mode=ParseMode.HTML)
        if data == "info:profile": return await safe_send(ctx.bot, chat_id, "برای پروفایل /profile")
        if data == "info:top": return await safe_send(ctx.bot, chat_id, "برای برترین‌ها /top")
        if data == "info:chat_help": return await q.edit_message_text("💬 <b>چت با AI</b>\n<blockquote>تو چت خصوصی هر پیامی بنویسی، جواب می‌گیری!\nمثال: «سلام چطوری» یا «یه جوک بگو»</blockquote>", parse_mode=ParseMode.HTML)
        if data == "info:img_help": return await q.edit_message_text("🎨 <b>ساخت عکس</b>\n<blockquote>«عکس شیر خفن بساز»\n«عکس دخترونه با نور نئون»\n«عکس سالن لوکس»</blockquote>", parse_mode=ParseMode.HTML)
        if data == "info:vid_help": return await q.edit_message_text("🎬 <b>انیمیشن</b>\n<blockquote>«ویدیو رقص آتش بساز»\n«انیمیشن گربه در حال دویدن»\n(GIF متحرک ۶ فریمی)</blockquote>", parse_mode=ParseMode.HTML)
        if data == "cmd:mode":
            kb = InlineKeyboardMarkup([[InlineKeyboardButton(lbl, callback_data=f"aimode:{k}")] for k, lbl in [
                ("karaji", "🕶️ کرجی"), ("formal", "👔 رسمی"), ("funny", "😂 طنز"),
                ("romantic", "💕 رمانتیک"), ("hacker", "💻 هکر"), ("wise", "🧙 حکیم")]])
            return await q.edit_message_text("🎭 <b>شخصیت چت:</b>", parse_mode=ParseMode.HTML, reply_markup=kb)
        if data.startswith("aimodel:"):
            user_ai_model[uid] = data.split(":")[1]
            return await q.edit_message_text(f"✅ مدل: <b>{AI_MODELS.get(user_ai_model[uid], '?')}</b>", parse_mode=ParseMode.HTML)
        if data.startswith("aistyle:"):
            user_ai_style[uid] = data.split(":")[1]
            return await q.edit_message_text(f"✅ استایل: <b>{AI_STYLES.get(user_ai_style[uid], ('','?'))[1]}</b>", parse_mode=ParseMode.HTML)
        if data.startswith("aimode:"):
            user_personality[uid] = data.split(":")[1]
            return await q.edit_message_text(f"✅ شخصیت: <b>{data.split(':')[1]}</b>", parse_mode=ParseMode.HTML)
        if data.startswith("adm:"):
            if not is_admin(uid): return
            act = data.split(":")[1]
            if act == "users":
                items = sorted(stats.items(), key=lambda x: x[1].get("last_seen", 0), reverse=True)[:20]
                return await q.edit_message_text(f"👥 <b>{len(stats)} کاربر:</b>\n" + "\n".join(f"<b>{esc(s.get('name','?'))}</b> — <code>{k}</code>" for k,s in items), parse_mode=ParseMode.HTML)
            if act == "sysstats": return await q.edit_message_text(f"📊 {len(stats)} کاربر | {sum(s.get('games',0) for s in stats.values())} بازی", parse_mode=ParseMode.HTML)
            if act == "banned":
                bl = config.get("banned") or []
                return await q.edit_message_text("خالیه." if not bl else "🚫:\n" + "\n".join(f"<code>{b}</code>" for b in bl), parse_mode=ParseMode.HTML)
            return
        if not await is_joined(ctx.bot, uid): return await q.answer("🔒 اول عضو کانال!", show_alert=True)
        if data == "sup:open":
            if is_admin(uid): return await q.answer("تو ادمینی!", show_alert=True)
            tid = user_active_ticket.get(uid)
            if not tid or tid not in tickets or not tickets[tid].get("open", True):
                tid = str(next_ticket_id); next_ticket_id += 1
                tickets[tid] = {"uid": uid, "open": True}; user_active_ticket[uid] = tid; save_support()
            return await q.edit_message_text(f"📞 <b>پشتیبانی #{tid}</b>\n<blockquote>پیامت رو بفرست</blockquote>", parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔒 بستن", callback_data=f"sup:close:{tid}")]]))
        if data.startswith("sup:close:"):
            tid = data.split(":")[2]; user_active_ticket.pop(uid, None)
            if tid in tickets: tickets[tid]["open"] = False
            save_support(); return await q.edit_message_text("🔒 بسته شد.")
        if data.startswith("sup:reply:"):
            if not is_admin(uid): return await q.answer("فقط مدیر!", show_alert=True)
            admin_pending_reply[uid] = data.split(":")[2]
            return await safe_send(ctx.bot, uid, f"✍️ پاسخ #{admin_pending_reply[uid]}:")
        if data == "cancel": return await q.edit_message_text("❌ لغو")
        if data.startswith("off:start:"):
            await q.message.delete(); return await start_offline(update, ctx, int(data.split(":")[2]))
        if data.startswith("rematch:"):
            if data.split(":")[1] == "off":
                await q.message.delete(); return await start_offline(update, ctx, 6)
            return
        if data.startswith("lobby:") and chat_id in games:
            g = games[chat_id]; act = data.split(":")[1]
            if act == "join":
                if g.state != "lobby" or uid in g.players or len(g.players) >= 15: return await q.answer("نمیشه!", show_alert=True)
                g.players[uid] = {"name": update.effective_user.first_name, "role": None, "team": None, "alive": True}
                user_game[uid] = chat_id; save_games(); return await q.answer("✅ اومدی!")
            if act == "start":
                if uid != g.host_id: return await q.answer("فقط میزبان!", show_alert=True)
                await q.message.delete()
                class FakeU: pass
                f = FakeU(); f.effective_chat = type("c", (), {"id": chat_id})(); f.effective_user = update.effective_user; f.message = q.message
                return await cmd_startgame(f, ctx)
        if data == "host:vote":
            gcid = chat_id if chat_id in games else user_game.get(uid)
            if not gcid or gcid not in games: return
            if uid != games[gcid].host_id: return await q.answer("فقط میزبان!", show_alert=True)
            await q.message.delete(); return await start_vote_flow(gcid, ctx)
        gcid = user_game.get(uid)
        if not gcid or gcid not in games: return
        g = games[gcid]
        if uid not in g.players or not g.players[uid]["alive"]: return
        if data == "night:done":
            g.night_done.add(uid); await q.edit_message_text("✅ ثبت شد!")
            if len(g.night_done) >= len([u for u in g.alive() if u > 0]): await resolve_night(gcid, ctx)
            return
        if data.startswith("night:"):
            if g.state != "night": return
            parts = data.split(":"); act = parts[1]
            if act == "shadow": g.shadow_used = g.actions["shadow"] = True; return await q.edit_message_text("🌑 فعال شد!")
            if len(parts) < 3: return
            target = int(parts[2])
            if act == "mkill":
                if "mkill" not in g.actions:
                    g.actions["mkill"] = target
                    if g.actions.get("shadow"): await safe_send(ctx.bot, uid, "🌑 هدف دوم:", reply_markup=kb_targets(g, "night:mkill2", exclude=target))
                    else: await q.edit_message_text(f"🔫 <b>{esc(g.players[target]['name'])}</b>")
                else: g.actions["mkill2"] = target; await q.edit_message_text(f"🌑 <b>{esc(g.players[target]['name'])}</b>")
            elif act == "doc": g.actions["doc"] = target; await q.edit_message_text(f"💉 <b>{esc(g.players[target]['name'])}</b>")
            elif act == "det":
                res = "🔴 مافیا" if g.players[target]["team"] == "mafia" else "🔵 شهر"
                await q.edit_message_text(f"🕵️‍♂️ <b>{esc(g.players[target]['name'])}</b>: {res}")
            elif act == "snip": g.sniper_used, g.actions["snip"] = True, target; await q.edit_message_text(f"🎯 <b>{esc(g.players[target]['name'])}</b>")
            elif act == "guard": g.actions["guard"] = target; await q.edit_message_text(f"🛡️ <b>{esc(g.players[target]['name'])}</b>")
            elif act == "wheal": g.witch_heal_used = True; await safe_send(ctx.bot, uid, "💊 نجات کی؟", reply_markup=kb_targets(g, "night:wheal_t")); await q.message.delete()
            elif act == "wheal_t": g.actions["wheal"] = target; await q.edit_message_text(f"💊 <b>{esc(g.players[target]['name'])}</b>")
            elif act == "wpoison": g.witch_poison_used = True; await safe_send(ctx.bot, uid, "☠️ سم کی؟", reply_markup=kb_targets(g, "night:wpoison_t")); await q.message.delete()
            elif act == "wpoison_t": g.actions["wpoison"] = target; await q.edit_message_text(f"☠️ <b>{esc(g.players[target]['name'])}</b>")
            elif act == "judge": g.actions["judge"] = target; await q.edit_message_text(f"⚖️ <b>{esc(g.players[target]['name'])}</b>")
            g.night_done.add(uid); save_games()
            if len(g.night_done) >= len([u for u in g.alive() if u > 0]): await resolve_night(gcid, ctx)
            return
        if data.startswith("vote:") and g.state == "voting":
            if uid not in g.vote_eligible or uid in g.votes: return await q.answer("نمیشه!", show_alert=True)
            target = int(data.split(":")[1])
            if not g.players[target]["alive"]: return await q.answer("مرده!", show_alert=True)
            g.votes[uid] = target; await q.edit_message_text(f"🗳️ <b>{esc(g.players[target]['name'])}</b>")
            if len(g.votes) >= len(g.vote_eligible): await resolve_vote(gcid, ctx)
    except Exception as e: logger.error(f"cb err: {e}", exc_info=True)

async def dm_router(update, ctx):
    try:
        if update.effective_chat.type != "private": return
        uid, msg = update.effective_user.id, update.message
        if not msg or is_banned(uid): return
        if not await is_joined(ctx.bot, uid):
            return await msg.reply_text(gate_text(), parse_mode=ParseMode.HTML, reply_markup=gate_kb())
        aid = config.get("admin_id", 0)
        if uid == aid:
            if msg.reply_to_message and (tid := msg_map.get(("admin", msg.reply_to_message.message_id))):
                t = tickets[tid]["uid"] if tid in tickets else None
                if t:
                    hdr = await safe_send(ctx.bot, t, f"📩 <b>پاسخ — #{tid}</b>\n<blockquote>↩️ ریپلای کن.</blockquote>", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔒 بستن", callback_data=f"sup:close:{tid}")]]))
                    if hdr: msg_map[("user", hdr.message_id)] = tid
                    try: msg_map[("user", (await ctx.bot.copy_message(t, uid, msg.message_id)).message_id)] = tid
                    except: pass
                    return
            if (p := admin_pending_reply.pop(uid, None)):
                if p in tickets:
                    t = tickets[p]["uid"]
                    hdr = await safe_send(ctx.bot, t, f"📩 <b>پاسخ — #{p}</b>\n<blockquote>↩️ ریپلای کن.</blockquote>", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔒 بستن", callback_data=f"sup:close:{p}")]]))
                    if hdr: msg_map[("user", hdr.message_id)] = p
                    try: msg_map[("user", (await ctx.bot.copy_message(t, uid, msg.message_id)).message_id)] = p
                    except: pass
                return
        tid = msg_map.get(("user", msg.reply_to_message.message_id)) if msg.reply_to_message else None
        tid = tid or user_active_ticket.get(uid)
        if tid and tid in tickets and tickets[tid].get("open", True):
            hdr = await safe_send(ctx.bot, aid, f"🎫 <b>پیام ناشناس — #{tid}</b>\n<blockquote>↩️ ریپلای کن!</blockquote>", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(f"↩️ پاسخ #{tid}", callback_data=f"sup:reply:{tid}")]]))
            if hdr: msg_map[("admin", hdr.message_id)] = tid
            try: msg_map[("admin", (await ctx.bot.copy_message(aid, uid, msg.message_id)).message_id)] = tid
            except: pass
            await safe_send(ctx.bot, uid, f"✅ <b>رفت (تیکت #{tid})</b>", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔒 بستن", callback_data=f"sup:close:{tid}")]]))
            return
        img, vid, prompt = _detect_ai(msg.text or "")
        if img or vid: return await _do_ai_image(update, ctx, prompt, is_video=vid)
        if msg.text and not is_admin(uid): return await _do_ai_chat(update, ctx, msg.text)
    except Exception as e: logger.error(f"dm err: {e}", exc_info=True)

async def group_router(update, ctx):
    try:
        if update.effective_chat.type not in ("group", "supergroup"): return
        uid = update.effective_user.id if update.effective_user else None
        msg = update.message
        if not uid or is_banned(uid) or not msg or not msg.text or msg.text.startswith("/"): return
        img, vid, prompt = _detect_ai(msg.text)
        if img or vid: await _do_ai_image(update, ctx, prompt, is_video=vid)
    except Exception as e: logger.error(f"grp err: {e}", exc_info=True)

# ================== STARTUP ==================
application = None

async def periodic_save():
    global dirty_stats
    while True:
        await asyncio.sleep(60)
        try:
            if dirty_stats: save_stats(); dirty_stats = False
        except: pass

async def webhook_handler(request):
    try:
        data = await request.json()
        update = Update.de_json(data, application.bot)
        if update.effective_user: track_user(update.effective_user.id, update.effective_user)
        await application.process_update(update)
    except Exception as e: logger.error(f"wh: {e}")
    return web.Response(text="OK")

async def root_handler(request):
    return web.json_response({"status": "ok", "users": len(stats), "uptime": int(time.time() - START_TIME)})

async def main():
    global application
    load_all()
    logger.info(f"Loaded: {len(stats)} users, admin={config.get('admin_id')}")
    application = Application.builder().token(BOT_TOKEN).build()

    cmds = [
        ("start", cmd_start), ("guide", cmd_guide), ("help", cmd_guide), ("rules", cmd_rules), ("id", cmd_id),
        ("makeadmin", cmd_makeadmin), ("admin", cmd_makeadmin), ("adminpanel", cmd_adminpanel), ("debug", cmd_debug),
        ("users", cmd_users), ("userinfo", cmd_userinfo), ("broadcast", cmd_broadcast),
        ("ban", cmd_ban), ("unban", cmd_unban), ("banned", cmd_banned), ("sysstats", cmd_sysstats), ("backup", cmd_backup),
        ("setchannel", cmd_setchannel), ("delchannel", cmd_delchannel),
        ("profile", gated(cmd_profile)), ("stats", gated(cmd_profile)), ("top", gated(cmd_top)),
        ("support", gated(cmd_support)), ("reply", cmd_reply),
        ("ai", gated(cmd_ai)), ("ask", gated(cmd_ask)), ("model", gated(cmd_model)), ("style", gated(cmd_style)), ("mode", gated(cmd_mode)), ("hq", gated(cmd_hq)),
        ("newgame", gated(cmd_newgame)), ("join", gated(cmd_join)), ("leave", gated(cmd_leave)),
        ("startgame", gated(cmd_startgame)), ("vote", gated(cmd_vote)), ("endgame", gated(cmd_endgame)), ("offline", gated(cmd_offline)),
    ]
    for name, fn in cmds: application.add_handler(CommandHandler(name, fn))
    application.add_handler(CallbackQueryHandler(cb_router))
    application.add_handler(MessageHandler(filters.ChatType.PRIVATE & ~filters.COMMAND, dm_router))
    application.add_handler(MessageHandler(filters.ChatType.GROUPS & ~filters.COMMAND, group_router))

    await application.initialize()
    await application.start()

    app_web = web.Application()
    app_web.router.add_get("/", root_handler)
    app_web.router.add_post("/", root_handler)
    app_web.router.add_get("/health", root_handler)
    app_web.router.add_post("/health", root_handler)
    app_web.router.add_post("/webhook", webhook_handler)
    app_web.router.add_post(f"/{BOT_TOKEN}", webhook_handler)
    runner = web.AppRunner(app_web)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    logger.info(f"🚀 HTTP on port {PORT}")

    env_url = (WEBHOOK_URL or os.environ.get("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
    if env_url:
        wh = f"{env_url}/webhook"
        await application.bot.set_webhook(url=wh, drop_pending_updates=True)
        logger.info(f"✅ WEBHOOK MODE: {wh}")
    else:
        await application.bot.delete_webhook(drop_pending_updates=True)
        await application.updater.start_polling(drop_pending_updates=True)
        logger.info("✅ POLLING MODE active")

    asyncio.create_task(periodic_save())
    await asyncio.Event().wait()

if __name__ == "__main__":
    asyncio.run(main())
