import asyncio, json, random, os, logging, html, time, urllib.parse
from aiohttp import web
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto, InputFile
from telegram.constants import ParseMode
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get("BOT_TOKEN", "9148164338:AAEBZS7ysGiMnl5v6LtXgeeU5TnQ4Nf7SDs")
WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "").rstrip("/")
PORT = int(os.environ.get("PORT", 8080))
DEFAULT_ADMIN = 8356098018

CONFIG_FILE = "bot_config.json"
STATS_FILE = "mafia_stats.json"
SUPPORT_FILE = "support_data.json"
GAME_FILE = "mafia_data.json"

config = {"admin_id": DEFAULT_ADMIN, "channel": "", "link": "", "force_join": False, "banned": []}
stats, games, user_game = {}, {}, {}
tickets, msg_map, user_active_ticket, admin_pending_reply = {}, {}, {}, {}
next_ticket_id = 1001
dirty_stats = False
START_TIME = time.time()

NIGHT_TIME, DAY_TIME, VOTE_TIME, RUNOFF_TIME = 90, 90, 90, 45
AI_RATE_LIMIT_HOUR = 25

AI_MODELS = {
    "flux": "🎨 فلوکس (بهترین)",
    "turbo": "⚡ توربو (سریع)",
    "flux-realism": "📷 واقع‌گرا",
    "flux-anime": "🎌 انیمه",
    "flux-3d": "🧊 سه‌بعدی",
    "any-dark": "🌑 دارک",
}
user_ai_model, user_ai_calls = {}, {}

KARAJI_SYSTEM = (
    "تو یه رفیق کرجی خفن و لاتی هستی، خودمونی و باحال. از کلمات «داداش»، «رفیق»، «حاجی»، «مشتی»، «پدر»، "
    "«بزن بریم»، «خفن» استفاده می‌کنی. جواب‌هات کوتاه و باحال (۲ تا ۳ خط). هیچ‌وقت نگو هوش مصنوعی‌ام. "
    "اگه گفتن عکس یا ویدیو بساز بگو: «داداش بگو عکس چی بسازم، خودم برات می‌سازم!»"
)

def esc(t): return html.escape(str(t))
def bar(rem, total, width=10):
    f = int(round(max(0.0, min(1.0, rem / max(total, 1))) * width))
    return "🟩" * f + "⬛" * (width - f)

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
    except Exception as e: logger.warning(f"save err {path}: {e}")

def save_config(): _save(CONFIG_FILE, config)
def save_stats(): _save(STATS_FILE, stats)
def save_support():
    _save(SUPPORT_FILE, {"next_ticket_id": next_ticket_id, "tickets": tickets,
        "user_active_ticket": {str(k): v for k, v in user_active_ticket.items()}})
def save_games():
    _save(GAME_FILE, {str(cid): g.to_dict() for cid, g in games.items() if cid > 0})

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
        user_active_ticket = {int(k): v for k, v in s.get("user_active_ticket", {}).items() if str(k).lstrip('-').isdigit()}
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
        stats[k] = {"name": u.first_name or "ناشناس", "username": u.username or "",
            "wins": 0, "games": 0, "coins": 0, "messages": 0, "ai_calls": 0,
            "tickets": 0, "first_seen": now, "last_seen": now}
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
        stats[k] = {"name": name, "username": "", "wins": 0, "games": 0, "coins": 0,
            "messages": 0, "ai_calls": 0, "tickets": 0, "first_seen": int(time.time()), "last_seen": int(time.time())}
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
    calls = [t for t in user_ai_calls.get(uid, []) if now - t < 3600]
    user_ai_calls[uid] = calls
    if len(calls) >= AI_RATE_LIMIT_HOUR: return False, 0
    calls.append(now)
    return True, AI_RATE_LIMIT_HOUR - len(calls)

async def safe_send(bot, chat_id, text, **kw):
    try: return await bot.send_message(chat_id, text, parse_mode=ParseMode.HTML, **kw)
    except Exception as e: logger.warning(f"send fail {chat_id}: {e}"); return None

async def safe_edit(bot, chat_id, msg_id, text, **kw):
    try: return await bot.edit_message_text(chat_id=chat_id, message_id=msg_id, text=text, parse_mode=ParseMode.HTML, **kw)
    except: return None

async def is_joined(bot, uid):
    if not config.get("force_join") or not config.get("channel"): return True
    if is_admin(uid): return True
    try:
        m = await bot.get_chat_member(config["channel"], uid)
        return m.status in ("member", "administrator", "creator")
    except: return False

def gate_text(): return "🔒 <b>عضویت اجباری!</b>\n<blockquote>داداش اول عضو کانالمون شو، بعد بیا تو بازی!</blockquote>"
def gate_kb():
    rows = [[InlineKeyboardButton("📢 عضویت در کانال", url=config["link"])]] if config.get("link") else []
    rows.append([InlineKeyboardButton("✅ عضو شدم", callback_data="fj:check")])
    return InlineKeyboardMarkup(rows)

# ================= AI =================
def _detect_ai(text):
    t = (text or "").strip().lower()
    if not t: return False, False, None
    is_vid = any(k in t for k in ["ویدیو بساز", "ویدئو بساز", "انیمیشن بساز", "فیلم بساز", "make video", "make animation"])
    is_img = any(k in t for k in ["عکس بساز", "عکس از", "تصویر بساز", "تصویر از", "عکس بکش", "draw ", "generate image", "make image", "عکس پروفایل", "سلفی بساز"])
    if not (is_img or is_vid) and any(k in t for k in ["بساز", "درست کن", "بکش"]):
        if any(k in t for k in ["عکس", "تصویر", "پروفایل", "نقش", "سلفی", "سالن", "منظره", "شیر", "دختر", "پسر", "ماشین", "غذا", "حیوان", "پرتره", "anime", "wallpaper", "photo", "image"]):
            is_img = True
    if not (is_img or is_vid): return False, False, None
    p = text.strip()
    for w in sorted(["عکس بساز", "عکس از", "تصویر بساز", "تصویر از", "بکش", "برام", "برای من", "یه عکس", "یک عکس", "یه", "یک", "بساز", "درست کن", "بکن"], key=len, reverse=True):
        p = p.replace(w, " ")
    p = " ".join(p.split()).strip()
    return (is_img, is_vid, p) if len(p) >= 3 else (False, False, None)

async def _fetch_ai_image(prompt, model="flux", seed=None):
    url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(prompt)}?width=1024&height=1024&model={model}&nologo=true&enhance=true"
    if seed is not None: url += f"&seed={seed}"
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get(url, timeout=aiohttp.ClientTimeout(total=150)) as r:
                return (await r.read(), None) if r.status == 200 else (None, f"HTTP {r.status}")
    except Exception as e: return None, str(e)

async def _do_ai_image(update, ctx, prompt, is_video=False):
    uid, chat_id = update.effective_user.id, update.effective_chat.id
    ok, _ = check_ai_rate(uid)
    if not ok: return await update.message.reply_text("🥵 <b>داداش زیاده روی کردی!</b>\n<blockquote>تا یه ساعت دیگه صبر کن.</blockquote>", parse_mode=ParseMode.HTML)
    model = user_ai_model.get(uid, "flux")
    m = await update.message.reply_text(f"🎨 <b>دارم می‌سازم داداش...</b>\n<blockquote>📝 {esc(prompt)}\n⏳ ۲۰-۴۰ ثانیه</blockquote>", parse_mode=ParseMode.HTML)
    try:
        if is_video:
            frames = [b for i in range(4) if (b := (await _fetch_ai_image(prompt + f", motion frame {i+1}, cinematic", model, random.randint(1, 999999)))[0])]
            if not frames: return await m.edit_text("❌ خطا داد داداش.")
            await m.delete()
            await ctx.bot.send_media_group(chat_id, media=[InputMediaPhoto(f) for f in frames])
            await ctx.bot.send_message(chat_id, f"🎬 <b>انیمیشن ۴ فریمی حاضره!</b>\n<blockquote>📝 {esc(prompt)}</blockquote>", parse_mode=ParseMode.HTML)
        else:
            b, e = await _fetch_ai_image(prompt, model=model)
            if not b: return await m.edit_text(f"❌ خطا: {esc(e)}")
            await m.delete()
            await ctx.bot.send_photo(chat_id, photo=b, caption=f"🎨 <b>ساخته شد داداش!</b>\n<blockquote>📝 {esc(prompt)}\n🎯 {AI_MODELS.get(model, model)}</blockquote>", parse_mode=ParseMode.HTML)
        stats.setdefault(str(uid), {}).setdefault("ai_calls", 0)
        stats[str(uid)]["ai_calls"] += 1; save_stats()
    except Exception as e: await safe_edit(ctx.bot, chat_id, m.message_id, f"❌ خطا: {esc(e)}")

async def _do_ai_chat(update, ctx, user_text):
    uid = update.effective_user.id
    ok, _ = check_ai_rate(uid)
    if not ok: return await update.message.reply_text("🥵 <b>داداش زیاده حرف زدی!</b>\n<blockquote>یه ساعت صبر کن.</blockquote>", parse_mode=ParseMode.HTML)
    thinking = await update.message.reply_text("💭 یه لحظه...")
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post("https://text.pollinations.ai/openai", json={"model": "openai", "messages": [{"role": "system", "content": KARAJI_SYSTEM}, {"role": "user", "content": user_text}]}, timeout=aiohttp.ClientTimeout(total=60)) as r:
                if r.status != 200: return await thinking.edit_text(f"❌ خطا: {r.status}")
                data = await r.json()
                reply = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()[:4000]
                await thinking.edit_text(reply or "🤔 جوابی نیومد داداش، دوباره بگو.")
                stats.setdefault(str(uid), {}).setdefault("ai_calls", 0)
                stats[str(uid)]["ai_calls"] += 1; save_stats()
    except Exception as e: await thinking.edit_text(f"❌ خطا: {esc(e)}")

async def cmd_ai(update, ctx):
    parts = update.message.text.split(maxsplit=1)
    if len(parts) < 2:
        return await update.message.reply_text("🎨 <b>عکس/ویدیو بساز!</b>\n<blockquote>مثال:\n<code>/ai دخترونه با نور نئون</code>\n<code>/ai رقص آتش، انیمیشن</code></blockquote>\n🎯 /model", parse_mode=ParseMode.HTML)
    p = parts[1].strip()
    await _do_ai_image(update, ctx, p, is_video=any(k in p.lower() for k in ["ویدیو", "انیمیشن", "فیلم", "video"]))

async def cmd_model(update, ctx):
    kb = InlineKeyboardMarkup([[InlineKeyboardButton(lbl, callback_data=f"aimodel:{k}")] for k, lbl in AI_MODELS.items()])
    await update.message.reply_text("🎨 <b>مدل AI:</b>", parse_mode=ParseMode.HTML, reply_markup=kb)

# ================= MAFIA =================
ROLES = {
    "رئیس مافیا": ("mafia", "👑", "فرمانده مافیا. یک بار سایه سیاه."),
    "مافیا": ("mafia", "🔫", "سرباز مافیا."),
    "دکتر": ("city", "💉", "هر شب یک نفر درمان."),
    "کارآگاه": ("city", "🕵️‍♂️", "هر شب استعلام."),
    "تک‌تیرانداز": ("city", "🎯", "یک بار شلیک."),
    "محافظ": ("city", "🛡️", "هر شب محافظت."),
    "جادوگر": ("city", "🔮", "یک بار نجات، یک بار سم."),
    "قاضی": ("city", "⚖️", "محکوم به سکوت."),
    "دلقک": ("jester", "🃏", "با رأی مردم حذف بشی، می‌بری!"),
    "شهروند": ("city", "👤", "اکشن شبانه نداری."),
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
    return "\n".join(f"{i}. {'🟢' if p['alive'] else '💀'} <b>{esc(p['name'])}</b>{' 🤖' if u<0 else ''}{' 🤐' if u in g.silenced and p['alive'] else ''}" for i,(u,p) in enumerate(g.players.items(), 1))

def kb_targets(g, prefix, exclude=None, extra=None):
    items = [(u,p) for u,p in g.alive().items() if u != exclude]
    rows = [[InlineKeyboardButton(p["name"], callback_data=f"{prefix}:{u}") for u,p in items[i:i+2]] for i in range(0, len(items), 2)]
    if extra: rows.extend(extra)
    rows.append([InlineKeyboardButton("❌ لغو", callback_data="cancel")])
    return InlineKeyboardMarkup(rows)

def group_status_text(g):
    icons = {0:"🌑",1:"🌘",2:"🌗",3:"🌖",4:"🌕",5:"🌔"}.get(g.day%6, "🌙")
    return f"🎭 <b>مافیای سیاه</b> | {icons} روز/شب <b>{g.day}</b>\n<blockquote>🔴 مافیا: <b>{len(g.alive_mafia())}</b> | 🔵 شهر: <b>{len(g.alive_city())}</b> | 🃏 دلقک: <b>{len(g.alive_jester())}</b></blockquote>\n👥 زنده‌ها:\n{player_list_html(g)}"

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
            if g.timer_msg_id: await safe_edit(ctx.bot, target_chat, g.timer_msg_id, f"{header}\n<blockquote>{bar(rem, seconds)} <b>{rem}</b> ثانیه</blockquote>")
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
        used.add(name); g.players[bid] = {"name": name, "role": None, "team": None, "alive": True}
        added.append(name); bid -= 1
    return added

async def start_game_flow(cid, uid, ctx):
    g = games.get(cid)
    if not g or uid != g.host_id: return await safe_send(ctx.bot, cid, "❌ فقط میزبان!")
    if g.state != "lobby": return await safe_send(ctx.bot, cid, "⚠️ شروع شده!")
    bot_added = add_bots(g, 6) if len(g.players) < 6 else []
    n = len(g.players)
    roles = DIST.get(n, DIST[6]).copy(); random.shuffle(roles)
    uids = list(g.players.keys()); random.shuffle(uids)
    for u, r in zip(uids, roles):
        g.players[u]["role"], g.players[u]["team"] = r, ROLES[r][0]
        if u > 0: user_game[u] = cid
    g.state, g.day, g.silenced = "night", 1, set(); save_games()
    if bot_added: await safe_send(ctx.bot, cid, f"🤖 ربات‌ها: {esc('، '.join(bot_added))}")
    mafia_names = "، ".join(f"<b>{esc(g.players[u]['name'])}</b>" for u,p in g.players.items() if p["team"]=="mafia")
    failed = []
    for u, p in g.players.items():
        if u < 0: continue
        t, e, d = ROLES[p["role"]]
        tl = "🔴 مافیا" if t=="mafia" else ("🃏 دلقک" if t=="jester" else "🔵 شهر")
        extra = f"\n<blockquote>👥 تیم: {mafia_names}</blockquote>" if t=="mafia" else ""
        try: await safe_send(ctx.bot, u, f"🕶️ <b>نقش محرمانه</b>\n<blockquote>👤 {esc(p['name'])}\n{e} <b>{esc(p['role'])}</b> | {tl}</blockquote>\n📜 {esc(d)}{extra}")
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
        if r == "دکتر" and not g.actions.get("doc"): g.actions["doc"] = pick_rand(g, exclude_uids={g.last_doc}) or g.actions.get("doc")
        elif r == "محافظ" and not g.actions.get("guard"): g.actions["guard"] = pick_rand(g, exclude_uids={g.last_guard}) or g.actions.get("guard")
        elif r == "قاضی" and not g.actions.get("judge"): g.actions["judge"] = pick_rand(g, exclude_uids={u}) or g.actions.get("judge")
        elif r == "جادوگر" and not g.witch_poison_used and random.random() < 0.3:
            t = pick_rand(g, exclude_uids={u})
            if t: g.actions["wpoison"] = t; g.witch_poison_used = True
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
    if not [u for u in g.alive() if u > 0]: await asyncio.sleep(2); return await resolve_night(cid, ctx)
    asyncio.create_task(run_live_timer(ctx, g, g.main_chat(), NIGHT_TIME, f"🌙 <b>شب {g.day}</b>\n<blockquote>اکشن در چت خصوصی:</blockquote>", lambda: resolve_night(cid, ctx)))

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
    if wpoison: deaths.add(wpoison); notes.append("☠️ سم کارساز شد.")
    if snip:
        if g.players[snip]["team"] == "mafia": deaths.add(snip); notes.append(f"🎯 تک‌تیرانداز <b>{esc(g.players[snip]['name'])}</b> رو شکار کرد!")
        else:
            for u,p in g.alive().items():
                if p["role"] == "تک‌تیرانداز": deaths.add(u)
            notes.append("🎯 تک‌تیرانداز اشتباه زد!")
    g.silenced = {judge} if judge and judge in g.players and g.players[judge]["alive"] else set()
    if g.silenced: notes.append(f"⚖️ <b>{esc(g.players[judge]['name'])}</b> ساکت شد.")
    dead_names = []
    for d in deaths:
        if d in g.players and g.players[d]["alive"]:
            g.players[d]["alive"] = False; p = g.players[d]
            dead_names.append(f"🩸 <b>{esc(p['name'])}</b> — {ROLES[p['role']][1]} <b>{esc(p['role'])}</b>")
    g.last_doc, g.last_guard = doc, guard; save_games()
    lines = [f"☀️ <b>صبح روز {g.day}</b>"]
    if dead_names: lines.append("💀 <b>کشته‌های دیشب:</b>"); lines.extend(f"<blockquote>{x}</blockquote>" for x in dead_names)
    else: lines.append("🕊️ <b>کسی نمرد!</b>")
    if notes: lines.append("📌 " + "\n".join(notes))
    await safe_send(ctx.bot, g.main_chat(), "\n".join(lines))
    w = g.winner()
    if w: return await end_game(cid, ctx, w)
    g.state = "day"; save_games()
    await safe_send(ctx.bot, g.main_chat(), group_status_text(g))
    if g.is_offline: await asyncio.sleep(2); return await start_vote_flow(cid, ctx)
    await safe_send(ctx.bot, g.main_chat(), "🗣️ بحث کنید! /vote:", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🗳 رأی‌گیری", callback_data="host:vote")]]))
    asyncio.create_task(run_live_timer(ctx, g, g.main_chat(), DAY_TIME, "⏳ <b>زمان بحث</b>", lambda: start_vote_flow(cid, ctx)))

async def start_vote_flow(cid, ctx):
    g = games.get(cid)
    if not g or g.state not in ("day", "runoff"): return
    g.phase_id += 1
    if g.state == "day": g.state, g.votes, g.vote_eligible, g.runoff_candidates = "voting", {}, set(g.alive().keys()) - g.silenced, []
    else: g.state, g.votes, g.vote_eligible = "voting", {}, set(g.alive().keys())
    for b in [u for u in g.vote_eligible if u < 0]:
        cands = [u for u in (g.runoff_candidates if g.state == "runoff" and g.runoff_candidates else g.vote_eligible) if u != b and u in g.vote_eligible]
        if cands:
            if g.players[b]["team"] == "mafia":
                cc = [u for u in cands if g.players[u]["team"] != "mafia"]; g.votes[b] = random.choice(cc or cands)
            else: g.votes[b] = random.choice(cands)
    save_games()
    await safe_send(ctx.bot, g.main_chat(), f"🗳️ <b>رأی‌گیری روز {g.day}</b>\n<blockquote>در چت خصوصی رأی بده:</blockquote>")
    for u in g.vote_eligible:
        if u < 0: continue
        try:
            kb = InlineKeyboardMarkup([[InlineKeyboardButton(g.players[x]["name"], callback_data=f"vote:{x}")] for x in g.runoff_candidates]) if g.state=="runoff" and g.runoff_candidates else kb_targets(g, "vote", exclude=u)
            await safe_send(ctx.bot, u, f"🗳️ <b>رأی روز {g.day}</b>", reply_markup=kb)
        except: pass
    if not [u for u in g.vote_eligible if u > 0]: await asyncio.sleep(2); return await resolve_vote(cid, ctx)
    asyncio.create_task(run_live_timer(ctx, g, g.main_chat(), RUNOFF_TIME if g.state=="runoff" else VOTE_TIME, "🗳️ <b>رأی‌گیری</b>", lambda: resolve_vote(cid, ctx)))

async def resolve_vote(cid, ctx):
    g = games.get(cid)
    if not g or g.state != "voting": return
    g.phase_id += 1
    if not g.votes: await safe_send(ctx.bot, g.main_chat(), "🤷 رأیی نیومد!"); return await next_night(cid, ctx)
    tally = {}
    for t in g.votes.values(): tally[t] = tally.get(t, 0) + 1
    mx = max(tally.values()); top = [t for t,c in tally.items() if c == mx]
    tt = "\n".join(f"• <b>{esc(g.players[t]['name'])}</b>: {c}" for t,c in sorted(tally.items(), key=lambda x:-x[1]))
    if len(top) > 1 and not g.runoff_candidates:
        g.runoff_candidates, g.state = top, "runoff"
        await safe_send(ctx.bot, g.main_chat(), f"⚖️ <b>تساوی!</b>\n<blockquote>{tt}</blockquote>")
        await asyncio.sleep(2); return await start_vote_flow(cid, ctx)
    elim = random.choice(top) if len(top) > 1 else top[0]
    p = g.players[elim]; p["alive"] = False; g.silenced.discard(elim); save_games()
    await safe_send(ctx.bot, g.main_chat(), f"⚖️ <b>نتیجه</b>\n<blockquote>{tt}</blockquote>\n🩸 <b>{esc(p['name'])}</b> اعدام! نقش: {ROLES[p['role']][1]} <b>{esc(p['role'])}</b>")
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
    banner = "🔴 <b>مافیا برد!</b>" if winner=="mafia" else ("🔵 <b>شهر برد!</b>" if winner=="city" else "🃏 <b>دلقک برد!</b>")
    lines = [banner, "", "🎭 <b>نقش‌ها:</b>"]
    for u, p in g.players.items():
        lines.append(f"<blockquote>{ROLES[p['role']][1]} <b>{esc(p['name'])}</b> — {esc(p['role'])} ({'🟢' if p['alive'] else '💀'})</blockquote>")
        won = (winner=="mafia" and p["team"]=="mafia") or (winner=="city" and p["team"]=="city") or (winner=="jester" and u==special_uid)
        record_stats(u, p["name"], won)
        if u > 0: user_game.pop(u, None)
    save_games()
    await safe_send(ctx.bot, g.main_chat(), "\n".join(lines), reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔁 بازی مجدد", callback_data=f"rematch:{'off' if g.is_offline else 'grp'}")]]))

async def start_offline(update, ctx, size=6):
    uid, cid = update.effective_user.id, -update.effective_user.id
    if cid in games: return await safe_send(ctx.bot, uid, "⚠️ بازی آفلاین فعال داری! /endgame")
    g = Game(cid, uid); g.is_offline = True; g.host_id = uid
    g.players[uid] = {"name": f"😎 {update.effective_user.first_name}", "role": None, "team": None, "alive": True}
    add_bots(g, size)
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
    if cid in games: return await update.message.reply_text("⚠️ بازی فعاله! /endgame")
    g = Game(cid, uid); g.players[uid] = {"name": update.effective_user.first_name, "role": None, "team": None, "alive": True}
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

async def cmd_startgame(update, ctx): await start_game_flow(update.effective_chat.id, update.effective_user.id, ctx)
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

# ================= SUPPORT =================
async def sup_open(uid, ctx, reply_fn):
    global next_ticket_id
    if not config.get("admin_id"): return await reply_fn("⚠️ مدیر تنظیم نشده!")
    if is_admin(uid): return await reply_fn("👑 <b>تو خودت ادمینی!</b>")
    tid = user_active_ticket.get(uid)
    if not tid or tid not in tickets or not tickets[tid].get("open", True):
        tid = str(next_ticket_id); next_ticket_id += 1
        tickets[tid] = {"uid": uid, "open": True}; user_active_ticket[uid] = tid; save_support()
    await reply_fn(f"📞 <b>پشتیبانی — تیکت #{tid}</b>\n<blockquote>🕶️ هویتت مخفیه! پیامت رو بفرست.</blockquote>", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔒 بستن تیکت", callback_data=f"sup:close:{tid}")]]))

async def send_to_admin(ctx, tid, uid, msg):
    aid = config.get("admin_id", 0)
    if not aid: return await safe_send(ctx.bot, uid, "⚠️ مدیر تنظیم نشده.")
    hdr = await safe_send(ctx.bot, aid, f"🎫 <b>پیام ناشناس — تیکت #{tid}</b>\n<blockquote>↩️ ریپلای کن!</blockquote>", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(f"↩️ پاسخ #{tid}", callback_data=f"sup:reply:{tid}")]]))
    if hdr: msg_map[("admin", hdr.message_id)] = tid
    try: msg_map[("admin", (await ctx.bot.copy_message(aid, uid, msg.message_id)).message_id)] = tid
    except Exception as e: await safe_send(ctx.bot, aid, f"⚠️ خطا: {e}")
    await safe_send(ctx.bot, uid, f"✅ <b>پیامت ناشناس رفت (تیکت #{tid})</b>", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔒 بستن", callback_data=f"sup:close:{tid}")]]))

async def send_to_user(ctx, tid, aid, msg):
    if tid not in tickets: return await safe_send(ctx.bot, aid, "❌ تیکت نیست.")
    t = tickets[tid]["uid"]
    hdr = await safe_send(ctx.bot, t, f"📩 <b>پاسخ — تیکت #{tid}</b>\n<blockquote>↩️ برای ادامه ریپلای کن.</blockquote>", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔒 بستن", callback_data=f"sup:close:{tid}")]]))
    if hdr: msg_map[("user", hdr.message_id)] = tid
    try: msg_map[("user", (await ctx.bot.copy_message(t, aid, msg.message_id)).message_id)] = tid
    except Exception as e: return await safe_send(ctx.bot, aid, f"⚠️ خطا: {e}")
    await safe_send(ctx.bot, aid, f"✅ <b>پاسخ به #{tid} رفت.</b>")

async def cmd_support(update, ctx):
    if update.effective_chat.type != "private": return await update.message.reply_text("پشتیبانی در چت خصوصی /support")
    await sup_open(update.effective_user.id, ctx, lambda text, **kw: update.message.reply_text(text, parse_mode=ParseMode.HTML, **kw))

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
        await update.message.reply_text(f"✍️ پاسخ #{tid} را بفرست:")

# ================= ADMIN =================
async def cmd_makeadmin(update, ctx):
    uid = update.effective_user.id
    config["admin_id"] = uid; save_config()
    await update.message.reply_text(f"👑 <b>تو الان ادمین اصلی هستی!</b>\n<blockquote>🆔 <code>{uid}</code></blockquote>\n\n<code>/adminpanel</code> <code>/users</code> <code>/sysstats</code> <code>/broadcast</code> <code>/ban</code> <code>/debug</code>", parse_mode=ParseMode.HTML)

async def cmd_debug(update, ctx):
    if not is_admin(update.effective_user.id): return
    await update.message.reply_text(f"🔧 <b>Debug</b>\n<blockquote>👑 admin: <code>{config.get('admin_id')}</code>\n👥 users: <b>{len(stats)}</b>\n🎮 games: <b>{len([c for c in games if c>0])}</b>\n🚫 banned: <b>{len(config.get('banned') or [])}</b>\n🕐 uptime: <b>{int(time.time()-START_TIME)}s</b>\n🌐 webhook: <b>{'YES' if WEBHOOK_URL else 'POLLING'}</b></blockquote>", parse_mode=ParseMode.HTML)

async def cmd_adminpanel(update, ctx):
    if not is_admin(update.effective_user.id): return
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("👥 کاربران", callback_data="adm:users")],[InlineKeyboardButton("📊 آمار", callback_data="adm:sysstats")],[InlineKeyboardButton("🚫 بن‌شده‌ها", callback_data="adm:banned")]])
    await update.message.reply_text(f"👑 <b>پنل ادمین</b>\n<blockquote>👥 {len(stats)} کاربر</blockquote>", parse_mode=ParseMode.HTML, reply_markup=kb)

async def cmd_users(update, ctx):
    if not is_admin(update.effective_user.id): return
    if not stats: return await update.message.reply_text("هیچ کاربری نیست.")
    items = sorted(stats.items(), key=lambda x: x[1].get("last_seen", 0), reverse=True)[:30]
    lines = [f"👥 <b>{len(stats)} کاربر:</b>"] + [f"{'🚫 ' if int(k) in (config.get('banned') or []) else ''}<b>{esc(s.get('name','?'))}</b>{' @'+esc(s['username']) if s.get('username') else ''} — <code>{k}</code>" for k,s in items]
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)

async def cmd_userinfo(update, ctx):
    if not is_admin(update.effective_user.id): return
    target = update.message.reply_to_message.from_user.id if update.message.reply_to_message else None
    if not target:
        parts = update.message.text.split(maxsplit=1)
        if len(parts) < 2: return await update.message.reply_text("ریپلای کن یا آیدی بده")
        try: target = int(parts[1].strip())
        except: return await update.message.reply_text("آیدی نامعتبر.")
    s = stats.get(str(target))
    if not s: return await update.message.reply_text("این کاربر نیست.")
    await update.message.reply_text(f"👤 <b>اطلاعات</b>\n<blockquote>🆔 <code>{target}</code>\n📛 <b>{esc(s.get('name','?'))}</b>\n🔗 {'@'+esc(s['username']) if s.get('username') else 'ندارد'}\nوضعیت: {'🚫 بن' if target in (config.get('banned') or []) else '🟢 فعال'}\n🏆 {s.get('wins',0)}/{s.get('games',0)} | 🪙 {s.get('coins',0)}\n💬 {s.get('messages',0)} | 🎨 {s.get('ai_calls',0)}</blockquote>", parse_mode=ParseMode.HTML)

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
        except: return await update.message.reply_text("آیدی بده")
    if target == config.get("admin_id"): return await update.message.reply_text("خودت رو نه!")
    bl = config.get("banned") or []
    if target not in bl: bl.append(target); config["banned"] = bl; save_config()
    await update.message.reply_text(f"🚫 <code>{target}</code> بن شد.", parse_mode=ParseMode.HTML)

async def cmd_unban(update, ctx):
    if not is_admin(update.effective_user.id): return
    try: target = int(update.message.text.split(maxsplit=1)[1])
    except: return await update.message.reply_text("آیدی بده")
    bl = config.get("banned") or []
    if target in bl: bl.remove(target); config["banned"] = bl; save_config(); await update.message.reply_text(f"✅ آنبن شد.")
    else: await update.message.reply_text("بن نبود.")

async def cmd_banned(update, ctx):
    if not is_admin(update.effective_user.id): return
    bl = config.get("banned") or []
    await update.message.reply_text("هیچ‌کس بن نیست." if not bl else "🚫:\n" + "\n".join(f"• <code>{b}</code>" for b in bl), parse_mode=ParseMode.HTML)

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
    if not is_admin(update.effective_user.id): return await update.message.reply_text("❌ فقط مدیر!")
    parts = update.message.text.split(maxsplit=2)
    if len(parts) < 2: return await update.message.reply_text("فرمت: /setchannel @channel")
    ch = parts[1]
    link = parts[2] if len(parts) == 3 else (f"https://t.me/{ch.lstrip('@')}" if ch.startswith("@") else "")
    try:
        chat = await ctx.bot.get_chat(ch)
        config["channel"], config["link"], config["force_join"] = ch, link or (f"https://t.me/{chat.username}" if chat.username else link), True
        save_config()
        await update.message.reply_text(f"✅ قفل فعال!\n<blockquote>📢 {esc(chat.title or ch)}\n🔗 {esc(config['link'])}</blockquote>", parse_mode=ParseMode.HTML)
    except Exception as e: await update.message.reply_text(f"❌ {e}")

async def cmd_delchannel(update, ctx):
    if not is_admin(update.effective_user.id): return
    config["force_join"], config["channel"], config["link"] = False, "", ""; save_config()
    await update.message.reply_text("🔓 قفل برداشته شد.")

async def cmd_profile(update, ctx):
    k = str(update.effective_user.id)
    if k not in stats: return await update.message.reply_text("هنوز بازی نکردی! /offline یا /newgame")
    s = stats[k]; wr = round(s.get("wins",0)*100/max(s.get("games",1),1))
    await update.message.reply_text(f"👤 <b>{esc(s.get('name','?'))}</b>\n<blockquote>🏅 {get_rank(s.get('wins',0))}\n🏆 {s.get('wins',0)} | 🎮 {s.get('games',0)} | 📈 {wr}%\n🪙 {s.get('coins',0)} | 💬 {s.get('messages',0)} | 🎨 {s.get('ai_calls',0)}</blockquote>", parse_mode=ParseMode.HTML)

async def cmd_top(update, ctx):
    if not stats: return await update.message.reply_text("آماری نیست.")
    top = sorted(stats.values(), key=lambda x: (x.get("wins",0), x.get("coins",0)), reverse=True)[:10]
    await update.message.reply_text("👑 <b>برترین‌ها</b>\n" + "\n".join(f"{i}. <b>{esc(s.get('name','?'))}</b> — 🏆 {s.get('wins',0)}" for i,s in enumerate(top,1)), parse_mode=ParseMode.HTML)

GUIDE_TEXT = (
    "📘 <b>راهنمای کامل مافیای سیاه</b> 🕶️\n\n"
    "🎮 <b>گروهی:</b>\n<blockquote>/newgame → /join → /startgame\n"
    "• کمتر از ۶ نفر: ربات اضافه می‌شه\n• هر بازیکن اول /start بزنه\n• شب‌ها اکشن تو DM</blockquote>\n"
    "🤖 <b>آفلاین:</b> /offline\n\n"
    "🎨 <b>AI:</b>\n<blockquote>«عکس شیر خفن بساز» | «ویدیو رقص آتش»\n/ai | /model</blockquote>\n"
    "💬 <b>چت:</b> هر پیامی تو DM جواب می‌گیری!\n📞 <b>پشتیبانی ناشناس:</b> /support\n👑 <b>ادمین:</b> /adminpanel"
)

def main_menu_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📞 پشتیبانی", callback_data="sup:open"), InlineKeyboardButton("🎨 AI", callback_data="info:ai_help")],
        [InlineKeyboardButton("🎮 آفلاین", callback_data="off:start:6"), InlineKeyboardButton("📘 راهنما", callback_data="info:guide")],
        [InlineKeyboardButton("📜 نقش‌ها", callback_data="info:rules"), InlineKeyboardButton("👤 پروفایل", callback_data="info:profile")],
        [InlineKeyboardButton("🏆 برترین", callback_data="info:top")]
    ])

async def cmd_start(update, ctx):
    uid = update.effective_user.id
    track_user(uid, update.effective_user)
    if not await is_joined(ctx.bot, uid):
        return await update.message.reply_text(gate_text(), parse_mode=ParseMode.HTML, reply_markup=gate_kb())
    await update.message.reply_text(
        "🕶️ <b>داداش سلام! به مافیای سیاه خوش اومدی</b> 🕶️\n"
        "<blockquote>🔴 مافیا vs 🔵 شهر vs 🃏 دلقک\n🎨 عکس | 💬 چت | 📞 پشتیبانی</blockquote>\n"
        "⚔️ /newgame /join /startgame /vote /offline\n📘 /guide | 👤 /profile | /top",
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

# ================= ROUTERS =================
async def cb_router(update, ctx):
    try:
        q = update.callback_query; await q.answer()
        data, uid, chat_id = q.data, update.effective_user.id, update.effective_chat.id
        track_user(uid, update.effective_user)
        if is_banned(uid): return
        if data == "fj:check":
            if await is_joined(ctx.bot, uid): await q.edit_message_text("✅ <b>عضویت تایید شد!</b>", parse_mode=ParseMode.HTML)
            else: await q.answer("❌ هنوز عضو نشدی!", show_alert=True)
            return
        if data == "info:guide": return await safe_send(ctx.bot, chat_id, GUIDE_TEXT)
        if data == "info:rules": return await cmd_rules(update, ctx)
        if data == "info:profile": return await cmd_profile(update, ctx)
        if data == "info:top": return await cmd_top(update, ctx)
        if data == "info:ai_help": return await safe_send(ctx.bot, chat_id, "🎨 <b>AI</b>\n<blockquote>«عکس شیر خفن بساز»\n«ویدیو رقص آتش»\n/ai /model</blockquote>")
        if data.startswith("aimodel:"):
            user_ai_model[uid] = data.split(":")[1]
            return await q.edit_message_text(f"✅ {AI_MODELS.get(user_ai_model[uid], '?')}", parse_mode=ParseMode.HTML)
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
        if data == "sup:open": return await sup_open(uid, ctx, lambda text, **kw: safe_send(ctx.bot, chat_id, text, **kw))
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
                user_game[uid] = chat_id; save_games()
                await safe_edit(ctx.bot, chat_id, q.message.message_id, lobby_text(g), reply_markup=lobby_kb()); return await q.answer("✅ اومدی!")
            if act == "leave":
                if g.state != "lobby" or uid == g.host_id: return await q.answer("نمیشه!", show_alert=True)
                g.players.pop(uid, None); user_game.pop(uid, None); save_games()
                await safe_edit(ctx.bot, chat_id, q.message.message_id, lobby_text(g), reply_markup=lobby_kb()); return await q.answer("🚪 خارج شدی")
            if act == "start":
                if uid != g.host_id: return await q.answer("فقط میزبان!", show_alert=True)
                await q.message.delete(); return await start_game_flow(chat_id, uid, ctx)
            if act == "cancel":
                if uid != g.host_id: return await q.answer("فقط میزبان!", show_alert=True)
                games.pop(chat_id, None); save_games(); return await q.edit_message_text("🛑 لغو")
        if data == "host:vote":
            gcid = chat_id if chat_id in games else user_game.get(uid)
            if not gcid or gcid not in games: return
            g = games[gcid]
            if uid != g.host_id or g.state != "day": return await q.answer("نمیشه!", show_alert=True)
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
            parts = data.split(":"); act, role = parts[1], g.players[uid]["role"]
            if act == "shadow":
                if role != "رئیس مافیا" or g.shadow_used: return await q.answer("نمیشه!", show_alert=True)
                g.shadow_used = g.actions["shadow"] = True; return await q.edit_message_text("🌑 فعال شد!")
            if len(parts) < 3: return
            target = int(parts[2])
            if act == "mkill":
                if "mkill" not in g.actions:
                    g.actions["mkill"] = target
                    if g.actions.get("shadow"): await safe_send(ctx.bot, uid, "🌑 هدف دوم:", reply_markup=kb_targets(g, "night:mkill2", exclude=target))
                    else: await q.edit_message_text(f"🔫 <b>{esc(g.players[target]['name'])}</b>")
                else: g.actions["mkill2"] = target; await q.edit_message_text(f"🌑 <b>{esc(g.players[target]['name'])}</b>")
            elif act == "doc":
                if target == g.last_doc: return await q.answer("پشت سر هم نه!", show_alert=True)
                g.actions["doc"] = target; await q.edit_message_text(f"💉 <b>{esc(g.players[target]['name'])}</b>")
            elif act == "det":
                res = "🔴 مافیا" if g.players[target]["team"] == "mafia" else "🔵 شهر"
                await q.edit_message_text(f"🕵️‍♂️ <b>{esc(g.players[target]['name'])}</b>: {res}")
            elif act == "snip":
                if g.sniper_used: return await q.answer("تیرت رفته!", show_alert=True)
                g.sniper_used, g.actions["snip"] = True, target; await q.edit_message_text(f"🎯 <b>{esc(g.players[target]['name'])}</b>")
            elif act == "guard":
                if target == g.last_guard: return await q.answer("پشت سر هم نه!", show_alert=True)
                g.actions["guard"] = target; await q.edit_message_text(f"🛡️ <b>{esc(g.players[target]['name'])}</b>")
            elif act == "wheal":
                g.witch_heal_used = True; await safe_send(ctx.bot, uid, "💊 نجات کی؟", reply_markup=kb_targets(g, "night:wheal_t")); await q.message.delete()
            elif act == "wheal_t": g.actions["wheal"] = target; await q.edit_message_text(f"💊 <b>{esc(g.players[target]['name'])}</b>")
            elif act == "wpoison":
                g.witch_poison_used = True; await safe_send(ctx.bot, uid, "☠️ سم کی؟", reply_markup=kb_targets(g, "night:wpoison_t")); await q.message.delete()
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
                return await send_to_user(ctx, tid, uid, msg)
            if (p := admin_pending_reply.pop(uid, None)): return await send_to_user(ctx, p, uid, msg)
        tid = msg_map.get(("user", msg.reply_to_message.message_id)) if msg.reply_to_message else None
        tid = tid or user_active_ticket.get(uid)
        if tid and tid in tickets and tickets[tid].get("open", True): return await send_to_admin(ctx, tid, uid, msg)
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

# ================= WEB SERVER + POLLING/WEBHOOK =================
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
    except Exception as e: logger.error(f"wh err: {e}")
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
        ("support", gated(cmd_support)), ("reply", cmd_reply), ("ai", gated(cmd_ai)), ("model", gated(cmd_model)),
        ("newgame", gated(cmd_newgame)), ("join", gated(cmd_join)), ("leave", gated(cmd_leave)),
        ("startgame", gated(cmd_startgame)), ("vote", gated(cmd_vote)), ("endgame", gated(cmd_endgame)), ("offline", gated(cmd_offline)),
    ]
    for name, fn in cmds: application.add_handler(CommandHandler(name, fn))

    application.add_handler(CallbackQueryHandler(cb_router))
    application.add_handler(MessageHandler(filters.ChatType.PRIVATE & ~filters.COMMAND, dm_router))
    application.add_handler(MessageHandler(filters.ChatType.GROUPS & ~filters.COMMAND, group_router))

    await application.initialize()
    await application.start()

    # HTTP Server for Health Checks (POST and GET both return 200!)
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
    logger.info(f"🚀 HTTP Server on port {PORT}")

    env_url = (WEBHOOK_URL or os.environ.get("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
    if env_url:
        wh = f"{env_url}/webhook"
        await application.bot.set_webhook(url=wh, drop_pending_updates=True)
        logger.info(f"✅ WEBHOOK MODE: {wh}")
    else:
        await application.bot.delete_webhook(drop_pending_updates=True)
        await application.updater.start_polling(drop_pending_updates=True)
        logger.info("✅ POLLING MODE active — bot is receiving messages now!")

    asyncio.create_task(periodic_save())
    await asyncio.Event().wait()

if __name__ == "__main__":
    asyncio.run(main())
