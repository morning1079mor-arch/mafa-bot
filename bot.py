import os
import json
import random
import logging
import asyncio
import html
from collections import Counter

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, ContextTypes, filters,
)

# ============================================================
# BLACK MAFIA BOT | Python 3.10+ | python-telegram-bot 21.7
# توکن را در متغیر محیطی BOT_TOKEN قرار بده؛ داخل کد ننویس.
# ============================================================

BOT_TOKEN = os.getenv("BOT_TOKEN", "9148164338:AAEBZS7ysGiMnl5v6LtXgeeU5TnQ4Nf7SDs").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "9148164338"))
ADMIN_USERNAME = "@Bnmmor"
DATA_FILE = "mafia_data.json"
MIN_PLAYERS = 5
MAX_PLAYERS = 15
NIGHT_SECONDS = 90
DAY_SECONDS = 120

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
log = logging.getLogger("black-mafia")

ROLE_NAMES = {
    "mafia_boss": "رئیس مافیا", "mafia": "مافیا", "doctor": "دکتر",
    "detective": "کارآگاه", "sniper": "تک‌تیرانداز", "guard": "محافظ",
    "wizard": "جادوگر", "judge": "قاضی", "jester": "دلقک",
    "citizen": "شهروند",
}
ROLE_INFO = {
    "mafia_boss": "عضو تیم مافیا؛ در انتخاب هدف شب شرکت می‌کند.",
    "mafia": "با دیگر اعضای مافیا برای انتخاب هدف همکاری می‌کنی.",
    "doctor": "هر شب می‌توانی یک بازیکن را از حمله مافیا نجات بدهی.",
    "detective": "هر شب می‌توانی تیم یک بازیکن را بررسی کنی.",
    "sniper": "یک بار در بازی می‌توانی یک بازیکن را هدف بگیری.",
    "guard": "هر شب می‌توانی از یک بازیکن محافظت کنی.",
    "wizard": "یک بار در بازی می‌توانی هدف مافیا را نجات بدهی.",
    "judge": "رأی تو در رأی‌گیری روز دو برابر حساب می‌شود.",
    "jester": "اگر با رأی روز حذف شوی، به‌تنهایی برنده می‌شوی.",
    "citizen": "با بحث و رأی‌گیری به شهر کمک کن.",
}
NIGHT_ROLES = {"mafia", "mafia_boss", "doctor", "detective", "guard", "sniper", "wizard"}
MAFIA_ROLES = {"mafia", "mafia_boss"}

LOCK = asyncio.Lock()
GAME_TASKS = {}


def load_data():
    if not os.path.exists(DATA_FILE):
        return {"games": {}, "users": {}}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("Database root must be an object")
        data.setdefault("games", {})
        data.setdefault("users", {})
        return data
    except Exception:
        log.exception("Could not read database; preserving the existing file")
        return {"games": {}, "users": {}}


DATA = load_data()


def save_data():
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(DATA, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, DATA_FILE)


def get_game(chat_id):
    return DATA["games"].get(str(chat_id))


def alive_players(game):
    return [p for p in game["players"].values() if p.get("alive")]


def safe(value):
    return html.escape(str(value))


def is_admin(user_id):
    return int(user_id) == ADMIN_ID


def cancel_timer(chat_id):
    task = GAME_TASKS.pop(str(chat_id), None)
    if task and not task.done():
        task.cancel()


def make_roles(count):
    mafia_count = max(1, count // 4)
    roles = ["mafia_boss"] + ["mafia"] * (mafia_count - 1)
    specials = ["doctor", "detective"]
    if count >= 7:
        specials.append("guard")
    if count >= 8:
        specials.append("sniper")
    if count >= 9:
        specials.append("wizard")
    if count >= 10:
        specials.append("judge")
    if count >= 11:
        specials.append("jester")
    roles.extend(specials)
    roles.extend(["citizen"] * max(0, count - len(roles)))
    random.shuffle(roles)
    return roles[:count]


async def send(context, chat_id, text, **kwargs):
    try:
        return await context.bot.send_message(
            chat_id=chat_id, text=text, parse_mode=ParseMode.HTML, **kwargs
        )
    except Exception:
        log.exception("Could not send message to %s", chat_id)
        return None


async def check_winner(context, game):
    alive = alive_players(game)
    mafia = sum(p["role"] in MAFIA_ROLES for p in alive)
    town = len(alive) - mafia
    if mafia == 0:
        game["phase"] = "ended"
        save_data()
        await send(context, game["chat_id"], "🏆 <b>شهر برنده شد!</b> تمام اعضای مافیا حذف شدند.")
        cancel_timer(game["chat_id"])
        return True
    if mafia >= town:
        game["phase"] = "ended"
        save_data()
        await send(context, game["chat_id"], "🏆 <b>مافیا برنده شد!</b> تعداد مافیا به شهروندان زنده رسید.")
        cancel_timer(game["chat_id"])
        return True
    if not alive:
        game["phase"] = "ended"
        save_data()
        await send(context, game["chat_id"], "بازی تمام شد؛ بازیکن زنده‌ای باقی نمانده است.")
        cancel_timer(game["chat_id"])
        return True
    return False


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    DATA["users"][str(user.id)] = {
        "id": user.id, "name": user.full_name, "username": user.username or ""
    }
    save_data()
    await update.effective_message.reply_text(
        "🕶 <b>به مافیای سیاه خوش آمدی!</b>\n\n"
        "دستورات گروه:\n/newgame ساخت لابی\n/join ورود به لابی\n/leave خروج از لابی\n"
        "/startgame شروع بازی\n/status وضعیت بازی\n/vote رأی روز\n/rules قوانین\n\n"
        "برای دریافت نقش، هر بازیکن باید یک‌بار در خصوصی ربات /start را بزند.",
        parse_mode=ParseMode.HTML,
    )


async def rules(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lines = ["<b>📜 قوانین مافیای سیاه</b>", "حداقل ۵ و حداکثر ۱۵ بازیکن.", ""]
    for key, name in ROLE_NAMES.items():
        lines.append(f"▪️ <b>{name}:</b> {ROLE_INFO[key]}")
    lines += ["", "🌙 شب: نقش‌های دارای توانایی اقدام می‌کنند.", "☀️ روز: بازیکنان زنده رأی می‌دهند."]
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def newgame(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if chat.type == "private":
        await update.effective_message.reply_text("این دستور را داخل گروه اجرا کن.")
        return
    old = get_game(chat.id)
    if old and old.get("phase") not in ("ended", "cancelled"):
        await update.effective_message.reply_text("یک بازی یا لابی فعال وجود دارد. ابتدا با /endgame آن را تمام کن.")
        return
    DATA["games"][str(chat.id)] = {
        "chat_id": chat.id, "chat_title": chat.title or "گروه",
        "creator": update.effective_user.id, "phase": "lobby", "players": {},
        "votes": {}, "night_actions": {}, "night": 0, "day": 0,
        "used": {}, "deadline": None,
    }
    save_data()
    await update.effective_message.reply_text("🎭 لابی مافیای سیاه ساخته شد!\nبرای ورود /join را بزنید.\nحداقل ۵ و حداکثر ۱۵ نفر.")


async def join(update: Update, context: ContextTypes.DEFAULT_TYPE):
    game = get_game(update.effective_chat.id)
    user = update.effective_user
    if not game or game["phase"] != "lobby":
        await update.effective_message.reply_text("لابی فعالی وجود ندارد.")
        return
    uid = str(user.id)
    if uid in game["players"]:
        await update.effective_message.reply_text("قبلاً وارد لابی شده‌ای.")
        return
    if len(game["players"]) >= MAX_PLAYERS:
        await update.effective_message.reply_text("ظرفیت بازی تکمیل است.")
        return
    game["players"][uid] = {"id": user.id, "name": user.full_name, "alive": True, "role": None}
    save_data()
    await update.effective_message.reply_text(
        f"✅ {safe(user.full_name)} وارد بازی شد. 👥 {len(game['players'])}/{MAX_PLAYERS}",
        parse_mode=ParseMode.HTML,
    )


async def leave(update: Update, context: ContextTypes.DEFAULT_TYPE):
    game = get_game(update.effective_chat.id)
    uid = str(update.effective_user.id)
    if not game or game["phase"] != "lobby" or uid not in game["players"]:
        await update.effective_message.reply_text("در لابی فعالی نیستی.")
        return
    del game["players"][uid]
    save_data()
    await update.effective_message.reply_text("از لابی خارج شدی.")


async def startgame(update: Update, context: ContextTypes.DEFAULT_TYPE):
    game = get_game(update.effective_chat.id)
    if not game or game["phase"] != "lobby":
        await update.effective_message.reply_text("لابی فعالی برای شروع وجود ندارد.")
        return
    if update.effective_user.id != game["creator"] and not is_admin(update.effective_user.id):
        await update.effective_message.reply_text("فقط سازنده لابی یا مدیر می‌تواند بازی را شروع کند.")
        return
    players = game["players"]
    count = len(players)
    if not MIN_PLAYERS <= count <= MAX_PLAYERS:
        await update.effective_message.reply_text(f"برای شروع بین {MIN_PLAYERS} تا {MAX_PLAYERS} بازیکن لازم است.")
        return
    # ابتدا دسترسی خصوصی تمام بازیکنان را بررسی کن.
    for uid in players:
        probe = await send(context, int(uid), "🎭 بازی در حال شروع است؛ نقش تو به‌زودی ارسال می‌شود.")
        if probe is None:
            await update.effective_message.reply_text("❌ همه بازیکنان باید ابتدا در خصوصی ربات /start را بزنند. بازی شروع نشد.")
            return
    roles = make_roles(count)
    ids = list(players.keys())
    random.shuffle(ids)
    for uid, role in zip(ids, roles):
        players[uid]["role"] = role
    game["phase"] = "night"
    game["night"] = 1
    game["night_actions"] = {}
    game["votes"] = {}
    game["used"] = {}
    save_data()
    for uid in ids:
        p = players[uid]
        role = p["role"]
        extra = ""
        if role in MAFIA_ROLES:
            teammates = [x["name"] for x in players.values() if x["role"] in MAFIA_ROLES and x["id"] != p["id"]]
            if teammates:
                extra = "\nهم‌تیمی‌ها: " + "، ".join(safe(x) for x in teammates)
        await send(context, int(uid), f"🎭 <b>نقش تو: {ROLE_NAMES[role]}</b>\n{ROLE_INFO[role]}\nگروه: {safe(game['chat_title'])}{extra}")
    await update.effective_message.reply_text("🌙 <b>شب اول آغاز شد!</b>", parse_mode=ParseMode.HTML)
    await send_night_instructions(context, game)
    schedule_phase(context, game, NIGHT_SECONDS)


async def send_night_instructions(context, game):
    for uid, player in game["players"].items():
        role = player.get("role")
        if not player["alive"] or role not in NIGHT_ROLES:
            continue
        if role in ("sniper", "wizard") and game["used"].get(uid, {}).get(role):
            await send(context, int(uid), "توانایی یک‌بارمصرفت قبلاً استفاده شده؛ این شب اقدامی نداری.")
            game["night_actions"][uid] = {"role": role, "target": None}
            continue
        if uid in game["night_actions"]:
            continue
        targets = [p for p in alive_players(game) if p["id"] != int(uid)]
        buttons = [[InlineKeyboardButton(p["name"][:30], callback_data=f"act:{game['chat_id']}:{p['id']}")] for p in targets]
        buttons.append([InlineKeyboardButton("صرف‌نظر", callback_data=f"skip:{game['chat_id']}")])
        await send(context, int(uid), f"🌙 شب {game['night']} — نقش تو: {ROLE_NAMES[role]}\nهدف را انتخاب کن:", reply_markup=InlineKeyboardMarkup(buttons))
    save_data()
    await maybe_resolve_night(context, game)


async def night_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    parts = q.data.split(":")
    action, chat_id = parts[0], int(parts[1])
    game = get_game(chat_id)
    if not game or game["phase"] != "night":
        await q.edit_message_text("این مرحله تمام شده است.")
        return
    uid = str(q.from_user.id)
    player = game["players"].get(uid)
    if not player or not player["alive"] or player["role"] not in NIGHT_ROLES:
        await q.edit_message_text("تو بازیکن زنده و دارای نقش شبانه این بازی نیستی.")
        return
    if uid in game["night_actions"]:
        await q.edit_message_text("اقدام شبانه تو قبلاً ثبت شده است.")
        return
    role = player["role"]
    if action == "skip":
        if role not in ("sniper", "wizard"):
            await q.edit_message_text("فقط تک‌تیرانداز و جادوگر می‌توانند صرف‌نظر کنند.")
            return
        game["night_actions"][uid] = {"role": role, "target": None}
        save_data()
        await q.edit_message_text("اقدامت ثبت شد.")
        await maybe_resolve_night(context, game)
        return
    if len(parts) != 3:
        return
    try:
        target_id = int(parts[2])
    except ValueError:
        return
    target = game["players"].get(str(target_id))
    if not target or not target["alive"] or target_id == q.from_user.id:
        await q.edit_message_text("هدف انتخاب‌شده معتبر نیست.")
        return
    if role in ("sniper", "wizard") and game["used"].get(uid, {}).get(role):
        await q.edit_message_text("توانایی یک‌بارمصرف قبلاً استفاده شده است.")
        return
    game["night_actions"][uid] = {"role": role, "target": target_id}
    if role in ("sniper", "wizard"):
        game["used"].setdefault(uid, {})[role] = True
    save_data()
    await q.edit_message_text(f"انتخاب ثبت شد: {safe(target['name'])}", parse_mode=ParseMode.HTML)
    await maybe_resolve_night(context, game)


async def maybe_resolve_night(context, game):
    required = [uid for uid, p in game["players"].items() if p["alive"] and p.get("role") in NIGHT_ROLES]
    if all(uid in game["night_actions"] for uid in required):
        await resolve_night(context, game)


async def resolve_night(context, game):
    async with LOCK:
        if game["phase"] != "night":
            return
        cancel_timer(game["chat_id"])
        game["phase"] = "resolving"
        actions = list(game["night_actions"].items())
        mafia_votes = [a["target"] for _, a in actions if a["role"] in MAFIA_ROLES and a.get("target")]
        doctor_targets = {a["target"] for _, a in actions if a["role"] == "doctor" and a.get("target")}
        guard_targets = {a["target"] for _, a in actions if a["role"] == "guard" and a.get("target")}
        wizard_targets = {a["target"] for _, a in actions if a["role"] == "wizard" and a.get("target")}
        detective_actions = [(int(uid), a["target"]) for uid, a in actions if a["role"] == "detective" and a.get("target")]
        for detective_id, target_id in detective_actions:
            target = game["players"].get(str(target_id))
            if target:
                team = "عضو مافیاست" if target["role"] in MAFIA_ROLES else "عضو شهر است"
                await send(context, detective_id, f"🔎 نتیجه بررسی {safe(target['name'])}: {team}")
        # ابتدا حمله تک‌تیرانداز ثبت می‌شود.
        deaths = set()
        for _, a in actions:
            if a["role"] == "sniper" and a.get("target"):
                target = game["players"].get(str(a["target"]))
                if target and target["alive"]:
                    deaths.add(a["target"])
        victim_id = None
        if mafia_votes:
            counts = Counter(mafia_votes)
            highest = max(counts.values())
            top = [target for target, n in counts.items() if n == highest]
            # در تساوی رأی مافیا، حمله‌ای انجام نمی‌شود.
            if len(top) == 1:
                victim_id = top[0]
        if victim_id and victim_id not in doctor_targets and victim_id not in guard_targets and victim_id not in wizard_targets:
            victim = game["players"].get(str(victim_id))
            if victim and victim["alive"]:
                deaths.add(victim_id)
        result = "🌅 شب به پایان رسید."
        if deaths:
            for dead_id in deaths:
                dead = game["players"].get(str(dead_id))
                if dead and dead["alive"]:
                    dead["alive"] = False
                    result += f"\n💀 {safe(dead['name'])} از بازی خارج شد. نقش: {ROLE_NAMES[dead['role']]}"
        elif victim_id:
            result += "\n🛡 هدف مافیا نجات پیدا کرد."
        else:
            result += "\nامشب کسی حذف نشد."
        game["phase"] = "day"
        game["day"] += 1
        game["votes"] = {}
        game["night_actions"] = {}
        save_data()
    await send(context, game["chat_id"], result + "\n\n☀️ روز آغاز شد. برای رأی دادن /vote را بزنید.")
    if await check_winner(context, game):
        return
    schedule_phase(context, game, DAY_SECONDS)


async def vote(update: Update, context: ContextTypes.DEFAULT_TYPE):
    game = get_game(update.effective_chat.id)
    uid = str(update.effective_user.id)
    if not game or game["phase"] != "day":
        await update.effective_message.reply_text("الان زمان رأی‌گیری نیست.")
        return
    voter = game["players"].get(uid)
    if not voter or not voter["alive"]:
        await update.effective_message.reply_text("فقط بازیکنان زنده می‌توانند رأی بدهند.")
        return
    candidates = [p for p in alive_players(game) if p["id"] != int(uid)]
    buttons = [[InlineKeyboardButton(p["name"][:30], callback_data=f"vote:{game['chat_id']}:{p['id']}")] for p in candidates]
    if not buttons:
        await update.effective_message.reply_text("هدف معتبری برای رأی وجود ندارد.")
        return
    await update.effective_message.reply_text("🗳 به چه کسی رأی می‌دهی؟", reply_markup=InlineKeyboardMarkup(buttons))


async def vote_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    _, chat_id, target_id = q.data.split(":")
    game = get_game(int(chat_id))
    if not game or game["phase"] != "day":
        await q.edit_message_text("زمان رأی‌گیری تمام شده است.")
        return
    voter = game["players"].get(str(q.from_user.id))
    target = game["players"].get(str(int(target_id)))
    if not voter or not voter["alive"] or not target or not target["alive"] or voter["id"] == target["id"]:
        await q.edit_message_text("این رأی معتبر نیست.")
        return
    game["votes"][str(voter["id"])] = target["id"]
    save_data()
    await q.edit_message_text(f"رأی تو برای {safe(target['name'])} ثبت شد.", parse_mode=ParseMode.HTML)


async def tally_votes(context, game):
    async with LOCK:
        if game["phase"] != "day":
            return
        cancel_timer(game["chat_id"])
        tally = {}
        for voter_id, target_id in game["votes"].items():
            voter = game["players"].get(str(voter_id))
            target = game["players"].get(str(target_id))
            if voter and voter["alive"] and target and target["alive"]:
                tally[target_id] = tally.get(target_id, 0) + (2 if voter["role"] == "judge" else 1)
        eliminated = None
        if tally:
            high = max(tally.values())
            winners = [pid for pid, amount in tally.items() if amount == high]
            if len(winners) == 1:
                eliminated = game["players"].get(str(winners[0]))
                if eliminated:
                    eliminated["alive"] = False
        game["votes"] = {}
        save_data()
    if eliminated:
        if eliminated["role"] == "jester":
            game["phase"] = "ended"
            save_data()
            await send(context, game["chat_id"], f"🤡 {safe(eliminated['name'])} دلقک بود و با حذف‌شدن برنده شد!")
            return
        await send(context, game["chat_id"], f"🗳 {safe(eliminated['name'])} حذف شد. نقش: {ROLE_NAMES[eliminated['role']]}",)
    else:
        await send(context, game["chat_id"], "⚖️ رأی ثبت نشد یا رأی‌ها مساوی شد؛ کسی حذف نشد.")
    if await check_winner(context, game):
        return
    game["phase"] = "night"
    game["night"] += 1
    game["night_actions"] = {}
    save_data()
    await send(context, game["chat_id"], f"🌙 شب {game['night']} آغاز شد.")
    await send_night_instructions(context, game)
    schedule_phase(context, game, NIGHT_SECONDS)


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    game = get_game(update.effective_chat.id)
    if not game:
        await update.effective_message.reply_text("بازی‌ای برای این گروه ثبت نشده است.")
        return
    phase_names = {"lobby": "لابی", "night": "شب", "day": "روز", "resolving": "در حال پردازش", "ended": "تمام‌شده", "cancelled": "لغوشده"}
    lines = [f"🎭 <b>وضعیت مافیای سیاه</b>", f"مرحله: {phase_names.get(game['phase'], game['phase'])}", f"بازیکنان: {len(alive_players(game))}/{len(game['players'])}"]
    for p in game["players"].values():
        state = "🟢" if p["alive"] else "🔴"
        lines.append(f"{state} {safe(p['name'])}")
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def endgame(update: Update, context: ContextTypes.DEFAULT_TYPE):
    game = get_game(update.effective_chat.id)
    if not game:
        await update.effective_message.reply_text("بازی فعالی وجود ندارد.")
        return
    if update.effective_user.id != game["creator"] and not is_admin(update.effective_user.id):
        await update.effective_message.reply_text("فقط سازنده بازی یا مدیر می‌تواند بازی را تمام کند.")
        return
    game["phase"] = "ended"
    save_data()
    cancel_timer(game["chat_id"])
    await update.effective_message.reply_text("بازی توسط مدیر یا سازنده تمام شد.")


async def adminpanel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.effective_message.reply_text("دسترسی نداری.")
        return
    active = sum(g.get("phase") not in ("ended", "cancelled") for g in DATA["games"].values())
    await update.effective_message.reply_text(
        f"🛠 پنل مدیر\nشناسه مدیر: {ADMIN_ID}\nنام مدیر: {ADMIN_USERNAME}\nکاربران ثبت‌شده: {len(DATA['users'])}\nبازی‌های فعال: {active}"
    )


def schedule_phase(context, game, seconds):
    chat_id = str(game["chat_id"])
    cancel_timer(chat_id)
    async def timer_job():
        try:
            await asyncio.sleep(seconds)
            current = get_game(int(chat_id))
            if not current:
                return
            if current["phase"] == "night":
                await resolve_night(context, current)
            elif current["phase"] == "day":
                await tally_votes(context, current)
        except asyncio.CancelledError:
            pass
        except Exception:
            log.exception("Phase timer failed for chat %s", chat_id)
    GAME_TASKS[chat_id] = asyncio.create_task(timer_job())


async def unknown_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text("این دستور شناخته‌شده نیست. /start را بزن تا فهرست دستورات را ببینی.")


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    log.exception("Unhandled bot error", exc_info=context.error)


def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN تنظیم نشده است. در تنظیمات هاست متغیر BOT_TOKEN را بساز.")
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("rules", rules))
    app.add_handler(CommandHandler("newgame", newgame))
    app.add_handler(CommandHandler("join", join))
    app.add_handler(CommandHandler("leave", leave))
    app.add_handler(CommandHandler("startgame", startgame))
    app.add_handler(CommandHandler("vote", vote))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("endgame", endgame))
    app.add_handler(CommandHandler("adminpanel", adminpanel))
    app.add_handler(CallbackQueryHandler(night_callback, pattern=r"^(act|skip):"))
    app.add_handler(CallbackQueryHandler(vote_callback, pattern=r"^vote:"))
    app.add_handler(MessageHandler(filters.COMMAND, unknown_command))
    app.add_error_handler(error_handler)
    log.info("Black Mafia bot is starting")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
