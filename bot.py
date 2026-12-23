import asyncio, json, random, os, logging, html
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.INFO)

BOT_TOKEN = "9148164338:AAEBZS7ysGiMnl5v6LtXgeeU5TnQ4Nf7SDs"
CONFIG_FILE = "bot_config.json"
STATS_FILE = "mafia_stats.json"
SUPPORT_FILE = "support_data.json"
GAME_FILE = "mafia_data.json"

config = {"admin_id": 0, "channel": "", "link": "", "force_join": False}
stats, games, user_game = {}, {}, {}
tickets, msg_map, user_active_ticket, admin_pending_reply = {}, {}, {}, {}
next_ticket_id = 1001

NIGHT_TIME, DAY_TIME, VOTE_TIME, RUNOFF_TIME = 90, 90, 90, 45

def esc(t): return html.escape(str(t))

def bar(rem, total, width=10):
    ratio = max(0.0, min(1.0, rem / max(total, 1)))
    f = int(round(ratio * width))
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
    except Exception as e: logging.warning(f"save err {path}: {e}")

def save_config(): _save(CONFIG_FILE, config)
def save_stats(): _save(STATS_FILE, stats)

def save_support():
    _save(SUPPORT_FILE, {
        "next_ticket_id": next_ticket_id,
        "tickets": tickets,
        "user_active_ticket": {str(k): v for k, v in user_active_ticket.items()}
    })

def save_games():
    _save(GAME_FILE, {str(cid): g.to_dict() for cid, g in games.items() if cid > 0})

def load_all():
    global stats, tickets, user_active_ticket, next_ticket_id
    config.update(_load(CONFIG_FILE, {}))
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

async def safe_send(bot, chat_id, text, **kw):
    try: return await bot.send_message(chat_id, text, parse_mode=ParseMode.HTML, **kw)
    except Exception as e: logging.warning(f"send fail {chat_id}: {e}"); return None

async def safe_edit(bot, chat_id, msg_id, text, **kw):
    try: return await bot.edit_message_text(chat_id=chat_id, message_id=msg_id, text=text, parse_mode=ParseMode.HTML, **kw)
    except: return None

async def is_joined(bot, uid):
    if not config.get("force_join") or not config.get("channel"): return True
    if config.get("admin_id") == uid: return True
    try:
        m = await bot.get_chat_member(config["channel"], uid)
        return m.status in ("member", "administrator", "creator")
    except Exception as e:
        logging.warning(f"force_join err: {e}"); return False

def gate_text():
    return ("🔒 <b>عضویت اجباری!</b>\n"
            "<blockquote>برای استفاده از ربات اول عضو کانال ما بشی.\nبعد از عضویت روی دکمه «✅ عضو شدم» بزن.</blockquote>")

def gate_kb():
    rows = []
    if config.get("link"): rows.append([InlineKeyboardButton("📢 عضویت در کانال", url=config["link"])])
    rows.append([InlineKeyboardButton("✅ عضو شدم", callback_data="fj:check")])
    return InlineKeyboardMarkup(rows)

def get_rank(w):
    if w >= 20: return "👑 افسانه مافیا"
    if w >= 10: return "🕶️ پدرخوانده"
    if w >= 5: return "🔥 کاپو"
    if w >= 2: return "🔫 سرباز"
    return "🐣 تازه‌کار"

def record_stats(uid, name, won):
    if uid < 0: return
    k = str(uid)
    if k not in stats: stats[k] = {"name": name, "wins": 0, "games": 0, "coins": 0}
    stats[k]["name"] = name
    stats[k]["games"] = stats[k].get("games", 0) + 1
    if won:
        stats[k]["wins"] = stats[k].get("wins", 0) + 1
        stats[k]["coins"] = stats[k].get("coins", 0) + 10
    else:
        stats[k]["coins"] = stats[k].get("coins", 0) + 2
    save_stats()

GUIDE_TEXT = (
    "📘 <b>راهنمای کامل مافیای سیاه</b> 🕶️\n\n"
    "🎮 <b>۱. بازی گروهی:</b>\n"
    "<blockquote>• میزبان در گروه: <code>/newgame</code>\n"
    "• بازیکنان: <code>/join</code> (۶ تا ۱۵ نفر)\n"
    "• کمتر از ۶ نفر باشه ربات خودش اضافه می‌کنه\n"
    "• هر بازیکن اول در چت خصوصی ربات <code>/start</code> بزنه\n"
    "• میزبان: <code>/startgame</code></blockquote>\n"
    "🌙 <b>۲. شب:</b>\n"
    "<blockquote>نقش‌ها در چت خصوصی میاد، اکشن‌ها رو با دکمه انجام بده. تایمر زنده ۹۰ ثانیه تو گروهه.</blockquote>\n"
    "☀️ <b>۳. روز:</b>\n"
    "<blockquote>بحث کنید و میزبان <code>/vote</code> می‌زنه. رأی‌ها مخفی تو چت خصوصیه.</blockquote>\n"
    "🤖 <b>۴. آفلاین:</b>\n"
    "<blockquote>در چت خصوصی <code>/offline</code> بزن (۶ یا ۸ نفره با ربات‌ها).</blockquote>\n"
    "📞 <b>۵. پشتیبانی ناشناس:</b>\n"
    "<blockquote>در چت خصوصی <code>/support</code> بزن. پیامت بدون لو رفتن آیدی به مدیر می‌رسه.</blockquote>\n"
    "👑 <b>۶. مدیر:</b>\n"
    "<blockquote>• <code>/admin</code> — تعیین مدیر\n"
    "• <code>/setchannel @کانال</code> — قفل عضویت\n"
    "• <code>/delchannel</code> — حذف قفل\n"
    "• <code>/channels</code> — وضعیت قفل</blockquote>"
)

ROLES = {
    "رئیس مافیا": ("mafia", "👑", "هر شب یک نفر حذف می‌کنی. یک بار سایه سیاه برای حذف دو نفر."),
    "مافیا": ("mafia", "🔫", "هر شب با تیمت همکاری می‌کنی."),
    "دکتر": ("city", "💉", "هر شب یک نفر را درمان می‌کنی."),
    "کارآگاه": ("city", "🕵️‍♂️", "هر شب یک نفر را استعلام می‌گیری."),
    "تک‌تیرانداز": ("city", "🎯", "یک بار شلیک؛ اشتباه بزنی خودت می‌میری."),
    "محافظ": ("city", "🛡️", "هر شب از یک نفر محافظت می‌کنی."),
    "جادوگر": ("city", "🔮", "یک بار نجات و یک بار سم."),
    "قاضی": ("city", "⚖️", "هر شب یک نفر را محکوم به سکوت می‌کنی."),
    "دلقک": ("jester", "🃏", "با رأی مردم حذف بشی، انفرادی می‌بری!"),
    "شهروند": ("city", "👤", "اکشن شبانه نداری؛ با رأی درست کمک کن."),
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
        return {
            "chat_id": self.chat_id, "host_id": self.host_id,
            "players": {str(k): v for k, v in self.players.items()},
            "state": self.state, "day": self.day,
            "shadow_used": self.shadow_used, "sniper_used": self.sniper_used,
            "witch_heal_used": self.witch_heal_used, "witch_poison_used": self.witch_poison_used,
            "last_doc": self.last_doc, "last_guard": self.last_guard, "is_offline": self.is_offline
        }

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
        bot_tag = " 🤖" if u < 0 else ""
        sil = " 🤐" if u in g.silenced and p["alive"] else ""
        lines.append(f"{i}. {st} <b>{esc(p['name'])}</b>{bot_tag}{sil}")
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

def add_bots_to_game(g, target_size=6):
    need = target_size - len(g.players)
    if need <= 0: return []
    added, used_names, bot_id = [], set(p["name"] for p in g.players.values()), -2001
    while len(added) < need:
        if bot_id in g.players: bot_id -= 1; continue
        name = random.choice([n for n in BOT_NAMES if n not in used_names] or BOT_NAMES)
        used_names.add(name)
        g.players[bot_id] = {"name": name, "role": None, "team": None, "alive": True}
        added.append(name); bot_id -= 1
    return added

async def start_game_flow(cid, uid, ctx):
    g = games.get(cid)
    if not g or uid != g.host_id: return await safe_send(ctx.bot, cid, "❌ فقط میزبان!")
    if g.state != "lobby": return await safe_send(ctx.bot, cid, "⚠️ شروع شده!")
    if len(g.players) < 1: return await safe_send(ctx.bot, cid, "❌ حداقل ۱ نفر!")
    bot_added = add_bots_to_game(g, 6) if len(g.players) < 6 else []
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

def pick_random_alive(g, exclude_team=None, exclude_uids=None):
    cand = [u for u,p in g.alive().items() if (exclude_team is None or p["team"] != exclude_team) and (exclude_uids is None or u not in exclude_uids)]
    return random.choice(cand) if cand else None

async def start_night(cid, ctx):
    g = games.get(cid)
    if not g: return
    g.state, g.actions, g.night_done = "night", {}, set(); save_games()
    mafias = [u for u,p in g.alive().items() if p["team"]=="mafia"]
    actor = next((u for u in mafias if g.players[u]["role"]=="رئیس مافیا"), mafias[0] if mafias else None)
    if actor is not None and actor < 0:
        t = pick_random_alive(g, exclude_team="mafia")
        if t: g.actions["mkill"] = t
    for u, p in g.alive().items():
        if u >= 0: continue
        r = p["role"]
        if r == "دکتر" and not g.actions.get("doc"):
            t = pick_random_alive(g, exclude_uids={g.last_doc}); g.actions["doc"] = t if t else g.actions.get("doc")
        elif r == "محافظ" and not g.actions.get("guard"):
            t = pick_random_alive(g, exclude_uids={g.last_guard}); g.actions["guard"] = t if t else g.actions.get("guard")
        elif r == "قاضی" and not g.actions.get("judge"):
            t = pick_random_alive(g, exclude_uids={u}); g.actions["judge"] = t if t else g.actions.get("judge")
        elif r == "جادوگر" and not g.witch_poison_used and random.random() < 0.3:
            t = pick_random_alive(g, exclude_uids={u})
            if t: g.actions["wpoison"] = t; g.witch_poison_used = True
    for u, p in g.alive().items():
        if u < 0: continue
        r = p["role"]
        try:
            if r == "رئیس مافیا":
                await safe_send(ctx.bot, u, f"👑 <b>شب {g.day}</b>\n<blockquote>🎯 هدف اصلی کشتار؟</blockquote>", reply_markup=kb_targets(g, "night:mkill", extra=[[InlineKeyboardButton("✅ پایان شب", callback_data="night:done")]]))
                if not g.shadow_used:
                    await safe_send(ctx.bot, u, "🌑 <b>سایه سیاه:</b>", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🌑 فعال‌سازی", callback_data="night:shadow")]]))
            elif r == "مافیا":
                await safe_send(ctx.bot, u, f"🔫 <b>شب {g.day}</b>", reply_markup=kb_targets(g, "night:mkill", extra=[[InlineKeyboardButton("✅ پایان شب", callback_data="night:done")]]))
            elif r == "دکتر":
                await safe_send(ctx.bot, u, f"💉 <b>شب {g.day}</b>", reply_markup=kb_targets(g, "night:doc", exclude=g.last_doc, extra=[[InlineKeyboardButton("⏭ رد", callback_data="night:done")]]))
            elif r == "کارآگاه":
                await safe_send(ctx.bot, u, f"🕵️‍♂️ <b>شب {g.day}</b>", reply_markup=kb_targets(g, "night:det", exclude=u, extra=[[InlineKeyboardButton("⏭ رد", callback_data="night:done")]]))
            elif r == "تک‌تیرانداز" and not g.sniper_used:
                await safe_send(ctx.bot, u, f"🎯 <b>شب {g.day}</b>", reply_markup=kb_targets(g, "night:snip", exclude=u, extra=[[InlineKeyboardButton("⏭ شلیک نمی‌کنم", callback_data="night:done")]]))
            elif r == "محافظ":
                await safe_send(ctx.bot, u, f"🛡️ <b>شب {g.day}</b>", reply_markup=kb_targets(g, "night:guard", exclude=g.last_guard, extra=[[InlineKeyboardButton("⏭ رد", callback_data="night:done")]]))
            elif r == "جادوگر":
                rows = []
                if not g.witch_heal_used: rows.append([InlineKeyboardButton("💊 نجات", callback_data="night:wheal")])
                if not g.witch_poison_used: rows.append([InlineKeyboardButton("☠️ سم", callback_data="night:wpoison")])
                rows.append([InlineKeyboardButton("🔮 بی‌کار", callback_data="night:done")])
                await safe_send(ctx.bot, u, f"🔮 <b>شب {g.day}</b>", reply_markup=InlineKeyboardMarkup(rows))
            elif r == "قاضی":
                await safe_send(ctx.bot, u, f"⚖️ <b>شب {g.day}</b>", reply_markup=kb_targets(g, "night:judge", exclude=u, extra=[[InlineKeyboardButton("⏭ رد", callback_data="night:done")]]))
            else:
                await safe_send(ctx.bot, u, f"😴 <b>شب {g.day}</b>", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("✅ آماده‌ام", callback_data="night:done")]]))
        except: pass
    humans = [u for u in g.alive() if u > 0]
    asyncio.create_task(run_live_timer(ctx, g, g.main_chat(), NIGHT_TIME, f"🌙 <b>شب {g.day}</b>\n<blockquote>اکشن در چت خصوصی:</blockquote>", lambda: resolve_night(cid, ctx)))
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
        if g.players[snip]["team"] == "mafia": deaths.add(snip); notes.append(f"🎯 تک‌تیرانداز <b>{esc(g.players[snip]['name'])}</b> را شکار کرد!")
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
            p = g.players[d]; dead_names.append(f"🩸 <b>{esc(p['name'])}</b> — {ROLES[p['role']][1]} <b>{esc(p['role'])}</b>")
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
        await safe_send(ctx.bot, g.main_chat(), "🗣️ بحث کنید! میزبان /vote:", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🗳 شروع رأی‌گیری", callback_data="host:vote")]]))
        asyncio.create_task(run_live_timer(ctx, g, g.main_chat(), DAY_TIME, "⏳ <b>زمان بحث روز</b>", lambda: start_vote_flow(cid, ctx)))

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
        if g.state == "runoff" and g.runoff_candidates: cands = [u for u in g.runoff_candidates if u in g.vote_eligible]
        if cands:
            if g.players[b]["team"] == "mafia":
                city_cands = [u for u in cands if g.players[u]["team"] != "mafia"]
                g.votes[b] = random.choice(city_cands or cands)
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
    max_v = max(tally.values()); top = [t for t,c in tally.items() if c == max_v]
    tally_txt = "\n".join(f"• <b>{esc(g.players[t]['name'])}</b>: {c} رأی" for t,c in sorted(tally.items(), key=lambda x:-x[1]))
    if len(top) > 1 and not g.runoff_candidates:
        g.runoff_candidates, g.state = top, "runoff"
        await safe_send(ctx.bot, g.main_chat(), f"⚖️ <b>تساوی!</b>\n<blockquote>{tally_txt}</blockquote>")
        await asyncio.sleep(2); return await start_vote_flow(cid, ctx)
    elim = random.choice(top) if len(top) > 1 else top[0]
    p = g.players[elim]; p["alive"] = False; g.silenced.discard(elim); save_games()
    await safe_send(ctx.bot, g.main_chat(), f"⚖️ <b>نتیجه</b>\n<blockquote>{tally_txt}</blockquote>\n🩸 <b>{esc(p['name'])}</b> اعدام شد! نقش: {ROLES[p['role']][1]} <b>{esc(p['role'])}</b>")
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

async def start_offline_game(update, ctx, size=6):
    uid = update.effective_user.id; cid = -uid
    if cid in games: return await safe_send(ctx.bot, uid, "⚠️ بازی آفلاین فعال داری! /endgame")
    g = Game(cid, uid); g.is_offline = True; g.host_id = uid
    g.players[uid] = {"name": f"😎 {update.effective_user.first_name}", "role": None, "team": None, "alive": True}
    add_bots_to_game(g, size)
    roles = DIST[size].copy(); random.shuffle(roles)
    ids = list(g.players.keys()); random.shuffle(ids)
    for i, r in zip(ids, roles): g.players[i]["role"] = r; g.players[i]["team"] = ROLES[r][0]
    g.state, g.day = "night", 1; games[cid] = g; user_game[uid] = cid
    r = g.players[uid]["role"]
    await safe_send(ctx.bot, uid, f"🤖 <b>بازی آفلاین {size} نفره</b>\n<blockquote>🎭 نقش: {ROLES[r][1]} <b>{esc(r)}</b>\n{esc(ROLES[r][2])}</blockquote>\n⏱️ تایمر فعال!")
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
    if uid != g.host_id: return await update.message.reply_text("❌ فقط میزبان!")
    g.phase_id += 1; games.pop(cid, None)
    for u in g.players:
        if u > 0: user_game.pop(u, None)
    save_games(); await update.message.reply_text("🛑 بسته شد.")

async def cmd_offline(update, ctx):
    if update.effective_chat.type != "private": return await update.message.reply_text("آفلاین در چت خصوصی /offline")
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("۶ نفره ⚡", callback_data="off:start:6")],[InlineKeyboardButton("۸ نفره 🔥", callback_data="off:start:8")]])
    await update.message.reply_text("🎮 <b>آفلاین مافیای سیاه</b>", parse_mode=ParseMode.HTML, reply_markup=kb)

async def sup_open(uid, ctx, reply_fn):
    global next_ticket_id
    if config.get("admin_id", 0) == 0:
        return await reply_fn("⚠️ <b>مدیر پشتیبانی هنوز تنظیم نشده!</b>\n<blockquote>مالک ربات اول تو چت خصوصی /admin بزنه.</blockquote>")
    if uid == config["admin_id"]:
        return await reply_fn("👑 <b>تو خودت ادمینی!</b>\n<blockquote>پیام کاربرا ناشناس برات میاد؛ روی پیام ریپلای کن.</blockquote>")
    tid = user_active_ticket.get(uid)
    if not tid or tid not in tickets or not tickets[tid].get("open", True):
        tid = str(next_ticket_id); next_ticket_id += 1
        tickets[tid] = {"uid": uid, "open": True}; user_active_ticket[uid] = tid; save_support()
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("🔒 بستن تیکت", callback_data=f"sup:close:{tid}")]])
    await reply_fn(f"📞 <b>پشتیبانی ناشناس — تیکت #{tid}</b>\n<blockquote>🕶️ هویتت کاملاً مخفیه!\nهر پیامی بفرستی ناشناس می‌رسه به مدیر.</blockquote>", reply_markup=kb)

async def send_to_admin(ctx, tid, uid, msg):
    aid = config.get("admin_id", 0)
    if aid == 0: return await safe_send(ctx.bot, uid, "⚠️ مدیر پشتیبانی هنوز /admin نزده.")
    hdr = await safe_send(ctx.bot, aid, f"🎫 <b>پیام ناشناس — تیکت #{tid}</b>\n<blockquote>👤 فرستنده: <b>کاربر ناشناس</b>\n↩️ برای پاسخ روی پیام ریپلای کن!</blockquote>",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(f"↩️ پاسخ به تیکت #{tid}", callback_data=f"sup:reply:{tid}")]]))
    if hdr: msg_map[("admin", hdr.message_id)] = tid
    try:
        c = await ctx.bot.copy_message(chat_id=aid, from_chat_id=uid, message_id=msg.message_id)
        msg_map[("admin", c.message_id)] = tid
    except Exception as e: await safe_send(ctx.bot, aid, f"⚠️ خطا تیکت #{tid}: {e}")
    await safe_send(ctx.bot, uid, f"✅ <b>پیامت ناشناس رفت (تیکت #{tid})</b>",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔒 بستن تیکت", callback_data=f"sup:close:{tid}")]]))

async def send_to_user(ctx, tid, aid, msg):
    if tid not in tickets: return await safe_send(ctx.bot, aid, f"❌ تیکت #{tid} پیدا نشد.")
    t = tickets[tid]["uid"]
    hdr = await safe_send(ctx.bot, t, f"📩 <b>پاسخ پشتیبانی — تیکت #{tid}</b>\n<blockquote>💬 <b>مدیریت:</b>\n↩️ برای ادامه ریپلای کن.</blockquote>",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔒 بستن تیکت", callback_data=f"sup:close:{tid}")]]))
    if hdr: msg_map[("user", hdr.message_id)] = tid
    try:
        c = await ctx.bot.copy_message(chat_id=t, from_chat_id=aid, message_id=msg.message_id)
        msg_map[("user", c.message_id)] = tid
    except Exception as e: return await safe_send(ctx.bot, aid, f"⚠️ خطا پاسخ: {e}")
    await safe_send(ctx.bot, aid, f"✅ <b>پاسخ ناشناس به تیکت #{tid} رسید.</b>")

async def cmd_support(update, ctx):
    if update.effective_chat.type != "private": return await update.message.reply_text("پشتیبانی ناشناس در چت خصوصی /support")
    await sup_open(update.effective_user.id, ctx, lambda text, **kw: update.message.reply_text(text, parse_mode=ParseMode.HTML, **kw))

async def cmd_reply(update, ctx):
    if update.effective_chat.type != "private": return
    uid = update.effective_user.id
    if uid != config.get("admin_id", 0): return await update.message.reply_text("❌ فقط مدیر.")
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
        await update.message.reply_text(f"✍️ حالا پاسخ به تیکت #{tid} را بفرست:")

def main_menu_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📞 پشتیبانی ناشناس", callback_data="sup:open")],
        [InlineKeyboardButton("🎮 بازی آفلاین با ربات", callback_data="off:start:6")],
        [InlineKeyboardButton("📘 راهنما", callback_data="info:guide"), InlineKeyboardButton("📜 نقش‌ها", callback_data="info:rules")],
        [InlineKeyboardButton("👤 پروفایل", callback_data="info:profile"), InlineKeyboardButton("🏆 برترین‌ها", callback_data="info:top")]
    ])

async def cmd_start(update, ctx):
    if not await is_joined(ctx.bot, update.effective_user.id):
        return await update.message.reply_text(gate_text(), parse_mode=ParseMode.HTML, reply_markup=gate_kb())
    await update.message.reply_text(
        "🕶️ <b>به دنیای مافیای سیاه خوش اومدی</b> 🕶️\n"
        "<blockquote>🔴 مافیا vs 🔵 شهر vs 🃏 دلقک\nگروهی، آفلاین با ربات، پشتیبانی ناشناس!</blockquote>\n"
        "⚔️ /newgame | /join | /startgame | /vote | /offline\n"
        "📘 /guide | 📜 /rules | 👤 /profile | /top",
        parse_mode=ParseMode.HTML, reply_markup=main_menu_kb())

async def cmd_guide(update, ctx): await update.message.reply_text(GUIDE_TEXT, parse_mode=ParseMode.HTML)

async def cmd_rules(update, ctx):
    parts = ["📜 <b>نقش‌ها</b>"] + [f"<blockquote>{e} <b>{esc(r)}</b>: {esc(d)}</blockquote>" for r,(t,e,d) in ROLES.items()]
    await update.message.reply_text("\n".join(parts), parse_mode=ParseMode.HTML)

async def cmd_id(update, ctx):
    await update.message.reply_text(f"🆔 آیدی تو:\n<code>{update.effective_user.id}</code>", parse_mode=ParseMode.HTML)

async def cmd_admin(update, ctx):
    if update.effective_chat.type != "private": return await update.message.reply_text("فقط چت خصوصی.")
    uid = update.effective_user.id
    cur = config.get("admin_id", 0)
    if cur == 0 or cur == uid:
        config["admin_id"] = uid; save_config()
        await update.message.reply_text(f"👑 <b>تو الان مدیر اصلی و پشتیبانی هستی!</b>\n<blockquote>🆔 آیدی: <code>{uid}</code></blockquote>", parse_mode=ParseMode.HTML)
    else: await update.message.reply_text("❌ مدیر قبلاً تنظیم شده.")

async def cmd_setchannel(update, ctx):
    uid = update.effective_user.id
    if uid != config.get("admin_id", 0): return await update.message.reply_text("❌ فقط مدیر اصلی!")
    parts = update.message.text.split(maxsplit=2)
    if len(parts) < 2:
        return await update.message.reply_text("فرمت:\n<code>/setchannel @channel</code>\nیا:\n<code>/setchannel -100123456789 https://t.me/link</code>", parse_mode=ParseMode.HTML)
    ch = parts[1]
    link = parts[2] if len(parts) == 3 else (f"https://t.me/{ch.lstrip('@')}" if ch.startswith("@") else "")
    try:
        chat = await ctx.bot.get_chat(ch)
        config["channel"] = ch
        config["link"] = link or (f"https://t.me/{chat.username}" if chat.username else link)
        config["force_join"] = True; save_config()
        await update.message.reply_text(f"✅ <b>قفل عضویت فعال شد!</b>\n<blockquote>📢 کانال: <b>{esc(chat.title or ch)}</b>\n🔗 {esc(config['link'])}\n⚠️ ربات رو ادمین کانال کن!</blockquote>", parse_mode=ParseMode.HTML)
    except Exception as e:
        await update.message.reply_text(f"❌ خطا: {e}\nربات اول باید ادمین کانال باشه.")

async def cmd_delchannel(update, ctx):
    if update.effective_user.id != config.get("admin_id", 0): return await update.message.reply_text("❌ فقط مدیر!")
    config["force_join"] = False; config["channel"] = ""; config["link"] = ""; save_config()
    await update.message.reply_text("🔓 قفل کانال غیرفعال شد.")

async def cmd_channels(update, ctx):
    if update.effective_user.id != config.get("admin_id", 0): return await update.message.reply_text("❌ فقط مدیر!")
    if not config.get("force_join"): return await update.message.reply_text("🔓 قفل غیرفعاله.")
    await update.message.reply_text(f"🔒 <b>قفل فعال:</b>\n<blockquote>📢 {esc(config.get('channel'))}\n🔗 {esc(config.get('link'))}</blockquote>", parse_mode=ParseMode.HTML)

async def cmd_profile(update, ctx):
    k = str(update.effective_user.id)
    if k not in stats: return await update.message.reply_text("👤 هنوز بازی نکردی! /offline یا /newgame")
    s = stats[k]; wr = round(s["wins"]*100/max(s["games"],1)); rank = get_rank(s["wins"])
    await update.message.reply_text(
        f"👤 <b>پروفایل {esc(s['name'])}</b>\n<blockquote>🏅 رنک: <b>{rank}</b>\n🏆 برد: <b>{s['wins']}</b> | 🎮 بازی: <b>{s['games']}</b>\n📈 درصد برد: <b>{wr}%</b>\n🪙 سکه: <b>{s.get('coins',0)}</b></blockquote>",
        parse_mode=ParseMode.HTML)

async def cmd_top(update, ctx):
    if not stats: return await update.message.reply_text("📊 آماری نیست.")
    top = sorted(stats.values(), key=lambda x: (x.get("wins",0), x.get("coins",0)), reverse=True)[:10]
    lines = ["👑 <b>۱۰ مافیای برتر</b>"]
    for i, s in enumerate(top, 1): lines.append(f"{i}. <b>{esc(s['name'])}</b> — 🏆 {s.get('wins',0)} | 🪙 {s.get('coins',0)}")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)

def gated(cmd_func):
    async def wrapper(update, ctx):
        if not await is_joined(ctx.bot, update.effective_user.id):
            if update.callback_query: await update.callback_query.answer("🔒 اول عضو کانال شو!", show_alert=True)
            elif update.message: await update.message.reply_text(gate_text(), parse_mode=ParseMode.HTML, reply_markup=gate_kb())
            return
        return await cmd_func(update, ctx)
    return wrapper

async def cb_router(update, ctx):
    q = update.callback_query; await q.answer(); data = q.data; uid, chat_id = update.effective_user.id, update.effective_chat.id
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
    if not await is_joined(ctx.bot, uid): return await q.answer("🔒 اول عضو کانال شو!", show_alert=True)
    if data == "sup:open": return await sup_open(uid, ctx, lambda text, **kw: q.message.reply_text(text, parse_mode=ParseMode.HTML, **kw))
    if data.startswith("sup:close:"):
        tid = data.split(":")[2]; user_active_ticket.pop(uid, None)
        if tid in tickets: tickets[tid]["open"] = False
        save_support(); return await q.edit_message_text(f"🔒 تیکت #{tid} بسته شد.")
    if data.startswith("sup:reply:"):
        if uid != config.get("admin_id", 0): return await q.answer("فقط مدیر!", show_alert=True)
        tid = data.split(":")[2]; admin_pending_reply[uid] = tid
        return await q.message.reply_text(f"✍️ <b>پاسخ به تیکت #{tid}</b>\n<blockquote>جوابت رو بفرست:</blockquote>", parse_mode=ParseMode.HTML)
    if data == "cancel": return await safe_edit(ctx.bot, chat_id, q.message.message_id, "❌ لغو شد.")
    if data.startswith("off:start:"):
        await q.message.delete(); return await start_offline_game(update, ctx, int(data.split(":")[2]))
    if data.startswith("rematch:"):
        if data.split(":")[1] == "off":
            await q.message.delete(); return await start_offline_game(update, ctx, 6)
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
    if uid != aid:
        await msg.reply_text("🕶️ /start یا /offline | 📞 پشتیبانی: /support")

def main():
    load_all()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("guide", cmd_guide))
    app.add_handler(CommandHandler("help", cmd_guide))
    app.add_handler(CommandHandler("rules", cmd_rules))
    app.add_handler(CommandHandler("id", cmd_id))
    app.add_handler(CommandHandler("admin", cmd_admin))
    app.add_handler(CommandHandler("setchannel", cmd_setchannel))
    app.add_handler(CommandHandler("delchannel", cmd_delchannel))
    app.add_handler(CommandHandler("channels", cmd_channels))
    app.add_handler(CommandHandler("profile", gated(cmd_profile)))
    app.add_handler(CommandHandler("stats", gated(cmd_profile)))
    app.add_handler(CommandHandler("top", cmd_top))
    app.add_handler(CommandHandler("support", gated(cmd_support)))
    app.add_handler(CommandHandler("reply", cmd_reply))
    app.add_handler(CommandHandler("newgame", gated(cmd_newgame)))
    app.add_handler(CommandHandler("join", gated(cmd_join)))
    app.add_handler(CommandHandler("leave", gated(cmd_leave)))
    app.add_handler(CommandHandler("startgame", gated(cmd_startgame)))
    app.add_handler(CommandHandler("vote", gated(cmd_vote)))
    app.add_handler(CommandHandler("endgame", gated(cmd_endgame)))
    app.add_handler(CommandHandler("offline", gated(cmd_offline)))
    app.add_handler(CallbackQueryHandler(cb_router))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, dm_router))
    print("🕶️ ربات مافیای سیاه 4.0 (Termux) فعال شد...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
