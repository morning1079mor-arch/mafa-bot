# -*- coding: utf-8 -*-
"""
BLACK MAFIA — V5
Python 3.10+ | python-telegram-bot 21.7
Token is read ONLY from BOT_TOKEN environment variable.
"""
from __future__ import annotations

import os
import json
import html
import time
import uuid
import random
import logging
import asyncio
from pathlib import Path
from collections import Counter
from typing import Any

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
)
from telegram.constants import ParseMode
from telegram.error import TelegramError, Forbidden
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, MessageHandler,
    ContextTypes, filters,
)

# ------------------------------ CONFIG ---------------------------------

BOT_TOKEN = os.getenv("BOT_TOKEN", "9148164338:AAEBZS7ysGiMnl5v6LtXgeeU5TnQ4Nf7SDs").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "8356098018"))
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "@Bnmmor")
REQUIRED_CHANNEL = os.getenv("REQUIRED_CHANNEL", "").strip()  # مثال: @YourChannel
SUPPORT_GROUP_ID = int(os.getenv("SUPPORT_GROUP_ID", "0") or 0)
DATA_FILE = Path(os.getenv("DATA_FILE", "black_mafia_data.json"))

MIN_PLAYERS = 5
MAX_PLAYERS = 15
NIGHT_SECONDS = 75
DAY_SECONDS = 100
LOBBY_SECONDS = 600
NPC_NAMES = ["آرمان", "رها", "سام", "آوا", "پارسا", "نیکا", "ماهان", "باران",
             "کیان", "هلیا", "آریا", "یلدا", "رادین", "دریا", "بردیا"]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("black-mafia-v5")

# ------------------------------ DATA -----------------------------------

DEFAULT_DATA = {
    "users": {}, "games": {}, "tickets": {}, "settings": {
        "required_channel": REQUIRED_CHANNEL,
        "maintenance": False,
        "welcome": "به مافیای سیاه خوش آمدی!"
    },
    "groups": {}, "bans": []
}

def load_data() -> dict:
    if not DATA_FILE.exists():
        return json.loads(json.dumps(DEFAULT_DATA))
    try:
        raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("database root must be an object")
        for key, value in DEFAULT_DATA.items():
            raw.setdefault(key, json.loads(json.dumps(value)))
        return raw
    except Exception:
        # Never overwrite a damaged database silently.
        backup = DATA_FILE.with_suffix(DATA_FILE.suffix + ".broken")
        try:
            DATA_FILE.replace(backup)
            log.error("Broken database moved to %s", backup)
        except OSError:
            log.exception("Could not preserve broken database")
        return json.loads(json.dumps(DEFAULT_DATA))

DATA = load_data()
DB_LOCK = asyncio.Lock()
GAME_LOCKS: dict[str, asyncio.Lock] = {}
GAME_TASKS: dict[str, asyncio.Task] = {}

def save_data() -> None:
    tmp = DATA_FILE.with_suffix(DATA_FILE.suffix + ".tmp")
    tmp.write_text(json.dumps(DATA, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, DATA_FILE)

def esc(value: Any) -> str:
    return html.escape(str(value or ""))

def user_record(user) -> dict:
    uid = str(user.id)
    rec = DATA["users"].setdefault(uid, {
        "id": user.id, "name": user.full_name, "username": user.username or "",
        "coins": 100, "wins": 0, "losses": 0, "games": 0,
        "language": "fa", "joined": int(time.time())
    })
    rec["name"] = user.full_name
    rec["username"] = user.username or ""
    return rec

def is_admin(uid: int) -> bool:
    return int(uid) == ADMIN_ID

def get_game(chat_id: int):
    return DATA["games"].get(str(chat_id))

def alive_players(game: dict) -> list[dict]:
    return [p for p in game["players"].values() if p.get("alive")]

def game_lock(chat_id: int) -> asyncio.Lock:
    return GAME_LOCKS.setdefault(str(chat_id), asyncio.Lock())

def cancel_timer(chat_id: int) -> None:
    task = GAME_TASKS.pop(str(chat_id), None)
    if task and not task.done():
        task.cancel()

def schedule_timer(context, game: dict, seconds: int) -> None:
    chat_id = int(game["chat_id"])
    cancel_timer(chat_id)
    game["deadline"] = int(time.time()) + seconds
    save_data()

    async def runner():
        try:
            await asyncio.sleep(seconds)
            current = get_game(chat_id)
            if not current:
                return
            if current.get("phase") == "night":
                await resolve_night(context, current)
            elif current.get("phase") == "day":
                await tally_votes(context, current)
            elif current.get("phase") == "lobby":
                current["phase"] = "cancelled"
                save_data()
                await send(context, chat_id, "⌛ زمان لابی تمام شد؛ لابی بسته شد.")
        except asyncio.CancelledError:
            return
        except Exception:
            log.exception("Timer failed for chat %s", chat_id)

    GAME_TASKS[str(chat_id)] = asyncio.create_task(runner())

async def send(context, chat_id: int, text: str, **kwargs):
    try:
        return await context.bot.send_message(
            chat_id=chat_id, text=text, parse_mode=ParseMode.HTML, **kwargs
        )
    except TelegramError:
        log.exception("Could not send message to %s", chat_id)
        return None

# ------------------------------ LANGUAGE --------------------------------

TEXT = {
 "fa": {
  "welcome":"🕶 <b>مافیای سیاه</b>\nیک بازی گروهیِ نقش مخفی و استنتاج.",
  "play":"🎮 بازی", "profile":"👤 پروفایل", "rank":"🏆 رتبه‌بندی",
  "rules":"📜 قوانین", "support":"🆘 پشتیبانی", "language":"🌐 زبان",
  "admin":"🛠 مدیریت", "back":"↩️ بازگشت", "join":"➕ ورود",
  "leave":"🚪 خروج", "startgame":"🚀 شروع بازی", "refresh":"🔄 بروزرسانی",
  "new":"🎭 ساخت لابی", "offline":"🤖 بازی آفلاین", "online":"👥 بازی گروهی",
  "no_game":"بازی فعالی پیدا نشد.", "locked":"برای استفاده، ابتدا عضو کانال اعلام‌شده شو.",
  "check":"🔎 بررسی عضویت", "ticket":"پیامت را در همین گفت‌وگوی خصوصی بفرست تا تیکت ساخته شود.",
  "ticket_created":"✅ تیکت پشتیبانی ثبت شد. پاسخ از همین‌جا برایت ارسال می‌شود.",
  "not_member":"عضویت کانال تأیید نشد. پس از عضویت دوباره بررسی کن.",
  "phase_lobby":"لابی", "phase_night":"شب", "phase_day":"روز",
 },
 "en": {
  "welcome":"🕶 <b>BLACK MAFIA</b>\nA social deduction game.",
  "play":"🎮 Play", "profile":"👤 Profile", "rank":"🏆 Rankings",
  "rules":"📜 Rules", "support":"🆘 Support", "language":"🌐 Language",
  "admin":"🛠 Admin", "back":"↩️ Back", "join":"➕ Join",
  "leave":"🚪 Leave", "startgame":"🚀 Start game", "refresh":"🔄 Refresh",
  "new":"🎭 Create lobby", "offline":"🤖 Offline game", "online":"👥 Group game",
  "no_game":"No active game.", "locked":"Join the required channel first.",
  "check":"🔎 Check membership", "ticket":"Send your message here to open a support ticket.",
  "ticket_created":"✅ Support ticket created. Replies will arrive here.",
  "not_member":"Membership not verified. Join and check again.",
  "phase_lobby":"Lobby", "phase_night":"Night", "phase_day":"Day",
 },
 "ar": {
  "welcome":"🕶 <b>المافيا السوداء</b>\nلعبة استنتاج جماعية.",
  "play":"🎮 لعب", "profile":"👤 الملف الشخصي", "rank":"🏆 الترتيب",
  "rules":"📜 القواعد", "support":"🆘 الدعم", "language":"🌐 اللغة",
  "admin":"🛠 الإدارة", "back":"↩️ رجوع", "join":"➕ انضمام",
  "leave":"🚪 خروج", "startgame":"🚀 ابدأ اللعبة", "refresh":"🔄 تحديث",
  "new":"🎭 إنشاء غرفة", "offline":"🤖 لعب دون اتصال", "online":"👥 لعب جماعي",
  "no_game":"لا توجد لعبة نشطة.", "locked":"انضم إلى القناة المطلوبة أولاً.",
  "check":"🔎 تحقق من العضوية", "ticket":"أرسل رسالتك هنا لفتح تذكرة دعم.",
  "ticket_created":"✅ تم إنشاء تذكرة الدعم.",
  "not_member":"لم يتم التحقق من العضوية.",
  "phase_lobby":"الردهة", "phase_night":"الليل", "phase_day":"النهار",
 },
 "tr": {
  "welcome":"🕶 <b>KARA MAFYA</b>\nSosyal çıkarım oyunu.",
  "play":"🎮 Oyna", "profile":"👤 Profil", "rank":"🏆 Sıralama",
  "rules":"📜 Kurallar", "support":"🆘 Destek", "language":"🌐 Dil",
  "admin":"🛠 Yönetim", "back":"↩️ Geri", "join":"➕ Katıl",
  "leave":"🚪 Ayrıl", "startgame":"🚀 Oyunu başlat", "refresh":"🔄 Yenile",
  "new":"🎭 Lobi oluştur", "offline":"🤖 Çevrimdışı oyun", "online":"👥 Grup oyunu",
  "no_game":"Aktif oyun yok.", "locked":"Önce gerekli kanala katıl.",
  "check":"🔎 Üyeliği kontrol et", "ticket":"Destek bileti açmak için mesajını gönder.",
  "ticket_created":"✅ Destek talebin oluşturuldu.",
  "not_member":"Üyelik doğrulanmadı.",
  "phase_lobby":"Lobi", "phase_night":"Gece", "phase_day":"Gündüz",
 }
}
def tr(uid: int, key: str) -> str:
    lang = DATA["users"].get(str(uid), {}).get("language", "fa")
    return TEXT.get(lang, TEXT["fa"]).get(key, TEXT["fa"].get(key, key))

# ------------------------------ UI -------------------------------------

def main_menu(uid: int) -> InlineKeyboardMarkup:
    rows = [
      [InlineKeyboardButton(tr(uid,"play"), callback_data="menu:play"),
       InlineKeyboardButton(tr(uid,"profile"), callback_data="menu:profile")],
      [InlineKeyboardButton(tr(uid,"rank"), callback_data="menu:rank"),
       InlineKeyboardButton(tr(uid,"rules"), callback_data="menu:rules")],
      [InlineKeyboardButton(tr(uid,"support"), callback_data="menu:support"),
       InlineKeyboardButton(tr(uid,"language"), callback_data="menu:language")],
    ]
    if is_admin(uid):
        rows.append([InlineKeyboardButton(tr(uid,"admin"), callback_data="menu:admin")])
    return InlineKeyboardMarkup(rows)

def back_kb(uid: int):
    return InlineKeyboardMarkup([[InlineKeyboardButton(tr(uid,"back"), callback_data="menu:home")]])

def play_menu(uid: int):
    return InlineKeyboardMarkup([
      [InlineKeyboardButton(tr(uid,"online"), callback_data="play:online")],
      [InlineKeyboardButton(tr(uid,"offline"), callback_data="play:offline")],
      [InlineKeyboardButton(tr(uid,"back"), callback_data="menu:home")]
    ])

def channel_keyboard(channel: str):
    url = "https://t.me/" + channel.lstrip("@")
    return InlineKeyboardMarkup([
      [InlineKeyboardButton("📢 عضویت در کانال", url=url)],
      [InlineKeyboardButton("🔎 بررسی عضویت", callback_data="gate:check")]
    ])

async def membership_ok(context, user_id: int) -> bool:
    channel = DATA.get("settings", {}).get("required_channel", "")
    if not channel:
        return True
    try:
        member = await context.bot.get_chat_member(channel, user_id)
        return member.status in ("member", "administrator", "creator")
    except TelegramError:
        log.warning("Membership check failed; check bot admin rights and channel username")
        return False

# ------------------------------ ROLES ----------------------------------

ROLE_NAMES = {
 "mafia_boss":"رئیس مافیا", "mafia":"مافیا", "doctor":"پزشک",
 "detective":"کارآگاه", "guard":"محافظ", "sniper":"تک‌تیرانداز",
 "wizard":"جادوگر", "judge":"قاضی", "jester":"دلقک", "citizen":"شهروند"
}
ROLE_INFO = {
 "mafia_boss":"با تیم مافیا برای انتخاب هدف شب هماهنگ شو.",
 "mafia":"با دیگر اعضای مافیا همکاری کن.",
 "doctor":"هر شب می‌توانی یک بازیکن را نجات بدهی.",
 "detective":"هر شب هویت تیم یک بازیکن را بررسی کن.",
 "guard":"هر شب از یک بازیکن محافظت کن.",
 "sniper":"یک بار در بازی می‌توانی یک هدف را حذف کنی.",
 "wizard":"یک بار در بازی می‌توانی هدف مافیا را نجات بدهی.",
 "judge":"رأی تو در روز دو برابر محاسبه می‌شود.",
 "jester":"اگر با رأی شهر حذف شوی، برنده ویژه می‌شوی.",
 "citizen":"با گفت‌وگو و رأی‌گیری به شهر کمک کن."
}
MAFIA = {"mafia", "mafia_boss"}
NIGHT_ROLES = {"mafia", "mafia_boss", "doctor", "detective", "guard", "sniper", "wizard"}

def make_roles(n: int) -> list[str]:
    mafia_count = max(1, n // 4)
    roles = ["mafia_boss"] + ["mafia"] * (mafia_count - 1)
    specials = ["doctor", "detective"]
    if n >= 7: specials.append("guard")
    if n >= 8: specials.append("sniper")
    if n >= 9: specials.append("wizard")
    if n >= 10: specials.append("judge")
    if n >= 11: specials.append("jester")
    roles.extend(specials)
    roles.extend(["citizen"] * max(0, n - len(roles)))
    random.shuffle(roles)
    return roles[:n]

def create_game(chat_id: int, title: str, creator: int, offline=False) -> dict:
    return {
      "chat_id": chat_id, "chat_title": title, "creator": creator,
      "phase": "lobby", "players": {}, "votes": {}, "night_actions": {},
      "night": 0, "day": 0, "used": {}, "deadline": None,
      "offline": offline, "created": int(time.time()), "round_id": uuid.uuid4().hex[:8]
    }

# ------------------------------ PROFILES --------------------------------

def add_reward(game: dict, winner_team: str):
    for p in game["players"].values():
        if p.get("npc"):
            continue
        rec = DATA["users"].setdefault(str(p["id"]), {
            "id": p["id"], "name": p["name"], "username": "",
            "coins": 100, "wins": 0, "losses": 0, "games": 0, "language": "fa"
        })
        rec["games"] = rec.get("games", 0) + 1
        won = (winner_team == "town" and p["role"] not in MAFIA) or (winner_team == "mafia" and p["role"] in MAFIA)
        if won:
            rec["wins"] = rec.get("wins", 0) + 1
            rec["coins"] = rec.get("coins", 0) + 35
        else:
            rec["losses"] = rec.get("losses", 0) + 1
            rec["coins"] = rec.get("coins", 0) + 10
    save_data()

async def check_winner(context, game: dict) -> bool:
    alive = alive_players(game)
    mafia = sum(p["role"] in MAFIA for p in alive)
    town = len(alive) - mafia
    winner = None
    if mafia == 0: winner = "town"
    elif mafia >= town: winner = "mafia"
    elif not alive: winner = "town"
    if not winner:
        return False
    game["phase"] = "ended"
    game["deadline"] = None
    cancel_timer(game["chat_id"])
    add_reward(game, winner)
    label = "🏆 شهروندان" if winner == "town" else "🏆 مافیا"
    await send(context, game["chat_id"], f"<b>{label} برنده شدند!</b>\nبازی به پایان رسید.")
    return True

# ------------------------------ NIGHT / DAY -----------------------------

async def begin_night(context, game: dict):
    game["phase"] = "night"
    game["night"] += 1
    game["night_actions"] = {}
    game["votes"] = {}
    save_data()
    await send(context, game["chat_id"], f"🌙 <b>شب {game['night']} آغاز شد.</b>")
    await send_night_actions(context, game)
    schedule_timer(context, game, NIGHT_SECONDS)

async def send_night_actions(context, game: dict):
    for uid, p in list(game["players"].items()):
        if not p.get("alive") or p.get("role") not in NIGHT_ROLES:
            continue
        if p.get("npc"):
            continue
        if p["role"] in ("sniper", "wizard") and game["used"].get(uid, {}).get(p["role"]):
            game["night_actions"][uid] = {"role": p["role"], "target": None}
            continue
        candidates = [x for x in alive_players(game) if x["id"] != p["id"]]
        buttons = [[InlineKeyboardButton(
            f"👤 {x['name'][:24]}",
            callback_data=f"act:{game['chat_id']}:{x['id']}"
        )] for x in candidates]
        buttons.append([InlineKeyboardButton("⏭️ رد کردن", callback_data=f"skip:{game['chat_id']}")])
        await send(context, p["id"],
            f"🌙 شب {game['night']} | نقش: <b>{ROLE_NAMES[p['role']]}</b>\n{ROLE_INFO[p['role']]}\n\nهدف را انتخاب کن:",
            reply_markup=InlineKeyboardMarkup(buttons))
    # NPCs choose a simple action.
    for uid, p in list(game["players"].items()):
        if not p.get("alive") or not p.get("npc") or p.get("role") not in NIGHT_ROLES:
            continue
        candidates = [x for x in alive_players(game) if x["id"] != p["id"]]
        if not candidates:
            game["night_actions"][uid] = {"role": p["role"], "target": None}
            continue
        if p["role"] in MAFIA:
            town = [x for x in candidates if x["role"] not in MAFIA]
            target = random.choice(town or candidates)
        elif p["role"] == "doctor":
            target = random.choice(alive_players(game))
        elif p["role"] == "detective":
            target = random.choice(candidates)
        elif p["role"] in ("sniper", "wizard") and game["used"].get(uid, {}).get(p["role"]):
            target = None
        else:
            target = random.choice(candidates)
        game["night_actions"][uid] = {"role": p["role"], "target": target["id"] if target else None}
    save_data()
    await maybe_resolve_night(context, game)

async def maybe_resolve_night(context, game: dict):
    required = [uid for uid, p in game["players"].items()
                if p.get("alive") and p.get("role") in NIGHT_ROLES]
    if all(uid in game["night_actions"] for uid in required):
        await resolve_night(context, game)

async def resolve_night(context, game: dict):
    async with game_lock(game["chat_id"]):
        if game.get("phase") != "night":
            return
        cancel_timer(game["chat_id"])
        game["phase"] = "resolving"
        actions = list(game["night_actions"].items())
        mafia_targets = [a["target"] for _, a in actions if a["role"] in MAFIA and a.get("target")]
        doctor_targets = {a["target"] for _, a in actions if a["role"] == "doctor" and a.get("target")}
        guard_targets = {a["target"] for _, a in actions if a["role"] == "guard" and a.get("target")}
        wizard_targets = {a["target"] for _, a in actions if a["role"] == "wizard" and a.get("target")}
        deaths = set()
        # One-time sniper action.
        for _, a in actions:
            if a["role"] == "sniper" and a.get("target"):
                target = game["players"].get(str(a["target"]))
                if target and target.get("alive"):
                    deaths.add(a["target"])
        victim = None
        if mafia_targets:
            tally = Counter(mafia_targets)
            top = max(tally.values())
            winners = [pid for pid, count in tally.items() if count == top]
            if len(winners) == 1:
                victim = winners[0]
        if victim:
            if victim not in doctor_targets and victim not in guard_targets and victim not in wizard_targets:
                target = game["players"].get(str(victim))
                if target and target.get("alive"):
                    deaths.add(victim)
        detective_actions = [(int(uid), a["target"]) for uid, a in actions
                             if a["role"] == "detective" and a.get("target")]
        save_data()
    for detective_id, target_id in detective_actions:
        target = game["players"].get(str(target_id))
        if target:
            team = "مافیاست" if target["role"] in MAFIA else "شهروند است"
            await send(context, detective_id, f"🔎 نتیجه بررسی: {esc(target['name'])} {team}.")
    result = ["🌅 <b>صبح شد.</b>"]
    for dead_id in deaths:
        dead = game["players"].get(str(dead_id))
        if dead and dead.get("alive"):
            dead["alive"] = False
            result.append(f"▫️ {esc(dead['name'])} از بازی خارج شد. نقش: {ROLE_NAMES[dead['role']]}")
    if not deaths:
        result.append("🛡️ کسی از بازی خارج نشد.")
    game["phase"] = "day"
    game["day"] += 1
    game["votes"] = {}
    game["night_actions"] = {}
    save_data()
    await send(context, game["chat_id"], "\n".join(result) + "\n\n☀️ روز آغاز شد؛ برای رأی از دکمه زیر استفاده کن.",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🗳️ رأی‌گیری", callback_data=f"voteopen:{game['chat_id']}")]]))
    if await check_winner(context, game):
        return
    # NPC votes are added after a brief pause.
    schedule_timer(context, game, DAY_SECONDS)

async def tally_votes(context, game: dict):
    async with game_lock(game["chat_id"]):
        if game.get("phase") != "day":
            return
        cancel_timer(game["chat_id"])
        tally = {}
        for voter_id, target_id in game["votes"].items():
            voter = game["players"].get(str(voter_id))
            target = game["players"].get(str(target_id))
            if voter and voter.get("alive") and target and target.get("alive"):
                tally[target_id] = tally.get(target_id, 0) + (2 if voter["role"] == "judge" else 1)
        eliminated = None
        if tally:
            high = max(tally.values())
            winners = [pid for pid, count in tally.items() if count == high]
            if len(winners) == 1:
                eliminated = game["players"].get(str(winners[0]))
                if eliminated:
                    eliminated["alive"] = False
        game["votes"] = {}
        save_data()
    if eliminated:
        if eliminated["role"] == "jester":
            game["phase"] = "ended"
            cancel_timer(game["chat_id"])
            save_data()
            await send(context, game["chat_id"], f"🤡 {esc(eliminated['name'])} دلقک بود و برنده ویژه شد!")
            return
        await send(context, game["chat_id"], f"🗳️ {esc(eliminated['name'])} حذف شد. نقش: {ROLE_NAMES[eliminated['role']]}")
    else:
        await send(context, game["chat_id"], "⚖️ رأی‌ها مساوی یا خالی بود؛ کسی حذف نشد.")
    if await check_winner(context, game):
        return
    await begin_night(context, game)

# ------------------------------ COMMANDS --------------------------------

async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    rec = user_record(user)
    save_data()
    if DATA["settings"].get("maintenance") and not is_admin(user.id):
        await update.effective_message.reply_text("🛠 ربات موقتاً در حالت تعمیر است.")
        return
    if not await membership_ok(context, user.id):
        channel = DATA["settings"].get("required_channel", "")
        await update.effective_message.reply_text(
            "🔒 برای ورود ابتدا عضو کانال شو و بعد عضویتت را بررسی کن.",
            reply_markup=channel_keyboard(channel))
        return
    await update.effective_message.reply_text(tr(user.id, "welcome"),
        parse_mode=ParseMode.HTML, reply_markup=main_menu(user.id))

async def rules_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
      "📜 <b>قوانین مافیای سیاه</b>\n"
      "• حداقل ۵ و حداکثر ۱۵ بازیکن در بازی گروهی.\n"
      "• نقش‌ها به‌صورت خصوصی ارسال می‌شوند.\n"
      "• شب، نقش‌های ویژه اقدام می‌کنند؛ روز، گفت‌وگو و رأی‌گیری است.\n"
      "• رأی قاضی دو برابر است؛ دلقک در صورت حذف با رأی شهر برنده ویژه می‌شود.\n"
      "• شهر با حذف همه مافیا و مافیا با رسیدن به برابری عددی برنده می‌شود.\n"
      "• از مزاحمت، اسپم و افشای اطلاعات خصوصی خودداری کن."
    )
    await update.effective_message.reply_text(text, parse_mode=ParseMode.HTML)

async def newgame_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if chat.type == "private":
        await update.effective_message.reply_text("این دستور را داخل گروه اجرا کن.")
        return
    old = get_game(chat.id)
    if old and old.get("phase") not in ("ended", "cancelled"):
        await update.effective_message.reply_text("یک لابی یا بازی فعال وجود دارد.")
        return
    game = create_game(chat.id, chat.title or "گروه", update.effective_user.id)
    DATA["games"][str(chat.id)] = game
    DATA["groups"][str(chat.id)] = {"title": chat.title or "گروه", "id": chat.id}
    save_data()
    keyboard = InlineKeyboardMarkup([
      [InlineKeyboardButton("➕ ورود به بازی", callback_data=f"lobby:join:{chat.id}"),
       InlineKeyboardButton("🚪 خروج", callback_data=f"lobby:leave:{chat.id}")],
      [InlineKeyboardButton("🔄 بروزرسانی لابی", callback_data=f"lobby:refresh:{chat.id}")],
      [InlineKeyboardButton("🚀 شروع بازی", callback_data=f"lobby:start:{chat.id}")]
    ])
    await update.effective_message.reply_text(
      f"🎭 <b>لابی مافیای سیاه ساخته شد</b>\n👥 بازیکنان: 0/{MAX_PLAYERS}\n⏳ مهلت لابی: ۱۰ دقیقه",
      parse_mode=ParseMode.HTML, reply_markup=keyboard)
    schedule_timer(context, game, LOBBY_SECONDS)

async def join_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await lobby_join(update.effective_chat.id, update.effective_user, update, context)

async def lobby_join(chat_id: int, user, update, context):
    game = get_game(chat_id)
    if not game or game.get("phase") != "lobby":
        await update.effective_message.reply_text("لابی فعالی وجود ندارد.")
        return
    if len(game["players"]) >= MAX_PLAYERS:
        await update.effective_message.reply_text("ظرفیت لابی تکمیل است.")
        return
    uid = str(user.id)
    if uid in game["players"]:
        await update.effective_message.reply_text("قبلاً وارد لابی شده‌ای.")
        return
    user_record(user)
    game["players"][uid] = {"id": user.id, "name": user.full_name, "alive": True, "role": None, "npc": False}
    save_data()
    await update.effective_message.reply_text(f"✅ {esc(user.full_name)} وارد لابی شد. ({len(game['players'])}/{MAX_PLAYERS})", parse_mode=ParseMode.HTML)

async def leave_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    game = get_game(update.effective_chat.id)
    uid = str(update.effective_user.id)
    if not game or game.get("phase") != "lobby" or uid not in game["players"]:
        await update.effective_message.reply_text("در لابی فعالی نیستی.")
        return
    del game["players"][uid]
    save_data()
    await update.effective_message.reply_text("🚪 از لابی خارج شدی.")

async def startgame_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    game = get_game(update.effective_chat.id)
    if not game or game.get("phase") != "lobby":
        await update.effective_message.reply_text("لابی فعالی برای شروع وجود ندارد.")
        return
    if update.effective_user.id != game["creator"] and not is_admin(update.effective_user.id):
        await update.effective_message.reply_text("فقط سازنده لابی یا مدیر می‌تواند شروع کند.")
        return
    await start_group_game(update, context, game)

async def start_group_game(update, context, game):
    players = game["players"]
    if not MIN_PLAYERS <= len(players) <= MAX_PLAYERS:
        await update.effective_message.reply_text(f"برای شروع {MIN_PLAYERS} تا {MAX_PLAYERS} بازیکن لازم است.")
        return
    # Preflight private delivery before assigning roles.
    failed = []
    for uid, p in players.items():
        probe = await send(context, int(uid), "🎭 بازی در حال شروع است؛ پیام نقش به‌زودی می‌رسد.")
        if probe is None:
            failed.append(p["name"])
    if failed:
        await update.effective_message.reply_text(
            "❌ بازی شروع نشد؛ این بازیکنان باید ابتدا در خصوصی ربات /start را بزنند:\n" +
            "\n".join("• " + esc(n) for n in failed), parse_mode=ParseMode.HTML)
        return
    roles = make_roles(len(players))
    ids = list(players.keys())
    random.shuffle(ids)
    for uid, role in zip(ids, roles):
        players[uid]["role"] = role
        players[uid]["alive"] = True
    game["phase"] = "night"
    game["night"] = 0
    game["used"] = {}
    game["night_actions"] = {}
    game["votes"] = {}
    cancel_timer(game["chat_id"])
    save_data()
    for uid in ids:
        p = players[uid]
        extra = ""
        if p["role"] in MAFIA:
            mates = [x["name"] for x in players.values() if x["role"] in MAFIA and x["id"] != p["id"]]
            if mates:
                extra = "\nهم‌تیمی‌ها: " + "، ".join(esc(x) for x in mates)
        await send(context, int(uid),
            f"🎭 <b>نقش تو: {ROLE_NAMES[p['role']]}</b>\n{ROLE_INFO[p['role']]}{extra}")
    await begin_night(context, game)

async def offline_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if update.effective_chat.type != "private":
        await update.effective_message.reply_text("بازی آفلاین را در گفت‌وگوی خصوصی با ربات اجرا کن.")
        return
    existing = get_game(user.id)
    if existing and existing.get("phase") not in ("ended", "cancelled"):
        await update.effective_message.reply_text("یک بازی فعال داری. ابتدا آن را تمام کن.")
        return
    game = create_game(user.id, "بازی آفلاین", user.id, offline=True)
    game["players"][str(user.id)] = {
        "id": user.id, "name": user.full_name, "alive": True, "role": None, "npc": False
    }
    for i in range(4):
        npc_id = -(i + 1)
        game["players"][str(npc_id)] = {
            "id": npc_id, "name": random.choice(NPC_NAMES) + f" #{i+1}",
            "alive": True, "role": None, "npc": True
        }
    roles = make_roles(5)
    keys = list(game["players"].keys())
    random.shuffle(roles)
    for key, role in zip(keys, roles):
        game["players"][key]["role"] = role
    DATA["games"][str(user.id)] = game
    save_data()
    role = game["players"][str(user.id)]["role"]
    mafia_mates = [p["name"] for p in game["players"].values() if p["role"] in MAFIA and p["id"] != user.id]
    extra = "\nهم‌تیمی‌ها: " + "، ".join(mafia_mates) if role in MAFIA and mafia_mates else ""
    await update.effective_message.reply_text(
        f"🤖 <b>بازی آفلاین شروع شد!</b>\nنقش تو: <b>{ROLE_NAMES[role]}</b>\n{ROLE_INFO[role]}{extra}",
        parse_mode=ParseMode.HTML)
    await begin_night(context, game)

# ------------------------------ VOTING / CALLBACKS ---------------------

async def vote_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    game = get_game(update.effective_chat.id)
    if not game or game.get("phase") != "day":
        await update.effective_message.reply_text("الان زمان رأی‌گیری نیست.")
        return
    voter = game["players"].get(str(update.effective_user.id))
    if not voter or not voter.get("alive"):
        await update.effective_message.reply_text("فقط بازیکنان زنده رأی می‌دهند.")
        return
    buttons = [[InlineKeyboardButton("🗳️ " + p["name"][:25],
                callback_data=f"vote:{game['chat_id']}:{p['id']}")]
               for p in alive_players(game) if p["id"] != voter["id"]]
    if buttons:
        await update.effective_message.reply_text("به چه کسی رأی می‌دهی؟", reply_markup=InlineKeyboardMarkup(buttons))
    else:
        await update.effective_message.reply_text("هدف معتبری وجود ندارد.")

async def action_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    try:
        action, chat_id, *rest = q.data.split(":")
        chat_id = int(chat_id)
    except Exception:
        return
    game = get_game(chat_id)
    if not game or game.get("phase") != "night":
        await q.edit_message_text("این مرحله تمام شده است.")
        return
    uid = str(q.from_user.id)
    p = game["players"].get(uid)
    if not p or not p.get("alive") or p.get("role") not in NIGHT_ROLES:
        await q.edit_message_text("این اقدام برای حساب تو معتبر نیست.")
        return
    if uid in game["night_actions"]:
        await q.edit_message_text("اقدام تو قبلاً ثبت شده است.")
        return
    role = p["role"]
    target_id = None
    if action == "act":
        if not rest:
            return
        target_id = int(rest[0])
        target = game["players"].get(str(target_id))
        if not target or not target.get("alive") or target_id == p["id"]:
            await q.edit_message_text("هدف معتبر نیست.")
            return
        if role in ("sniper", "wizard") and game["used"].get(uid, {}).get(role):
            await q.edit_message_text("توانایی یک‌بارمصرفت قبلاً استفاده شده.")
            return
        if role in ("sniper", "wizard"):
            game["used"].setdefault(uid, {})[role] = True
        await q.edit_message_text("✅ انتخابت ثبت شد.")
    elif action == "skip":
        if role not in ("sniper", "wizard"):
            await q.edit_message_text("این نقش امکان رد کردن ندارد.")
            return
        await q.edit_message_text("⏭️ این شب از توانایی استفاده نکردی.")
    game["night_actions"][uid] = {"role": role, "target": target_id}
    save_data()
    await maybe_resolve_night(context, game)

async def vote_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    try:
        _, chat_id, target_id = q.data.split(":")
        game = get_game(int(chat_id))
        target_id = int(target_id)
    except Exception:
        return
    if not game or game.get("phase") != "day":
        await q.edit_message_text("زمان رأی‌گیری تمام شده.")
        return
    voter = game["players"].get(str(q.from_user.id))
    target = game["players"].get(str(target_id))
    if not voter or not voter.get("alive") or not target or not target.get("alive") or voter["id"] == target_id:
        await q.edit_message_text("رأی معتبر نیست.")
        return
    game["votes"][str(voter["id"])] = target_id
    save_data()
    await q.edit_message_text(f"✅ رأی تو برای {esc(target['name'])} ثبت شد.", parse_mode=ParseMode.HTML)

async def lobby_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    try:
        _, action, chat_id = q.data.split(":")
        chat_id = int(chat_id)
    except Exception:
        return
    game = get_game(chat_id)
    if not game:
        await q.edit_message_text("لابی پیدا نشد.")
        return
    if action == "join":
        uid = str(q.from_user.id)
        if game["phase"] != "lobby":
            await q.answer("لابی بسته شده.", show_alert=True); return
        if uid not in game["players"] and len(game["players"]) < MAX_PLAYERS:
            user_record(q.from_user)
            game["players"][uid] = {"id": q.from_user.id, "name": q.from_user.full_name, "alive": True, "role": None, "npc": False}
            save_data()
        await q.answer("وارد لابی شدی.", show_alert=True)
    elif action == "leave":
        if game["phase"] == "lobby":
            game["players"].pop(str(q.from_user.id), None)
            save_data()
            await q.answer("از لابی خارج شدی.", show_alert=True)
    elif action == "start":
        if q.from_user.id != game["creator"] and not is_admin(q.from_user.id):
            await q.answer("فقط سازنده لابی یا مدیر.", show_alert=True); return
        class FakeUpdate:
            effective_message = q.message
        await start_group_game(FakeUpdate(), context, game)
        return
    count = len(game["players"])
    names = "\n".join("• " + esc(p["name"]) for p in game["players"].values()) or "هنوز کسی وارد نشده."
    keyboard = InlineKeyboardMarkup([
      [InlineKeyboardButton("➕ ورود", callback_data=f"lobby:join:{chat_id}"),
       InlineKeyboardButton("🚪 خروج", callback_data=f"lobby:leave:{chat_id}")],
      [InlineKeyboardButton("🔄 بروزرسانی", callback_data=f"lobby:refresh:{chat_id}"),
       InlineKeyboardButton("🚀 شروع", callback_data=f"lobby:start:{chat_id}")]
    ])
    try:
        await q.edit_message_text(
            f"🎭 <b>لابی مافیای سیاه</b>\n👥 {count}/{MAX_PLAYERS}\n\n{names}",
            parse_mode=ParseMode.HTML, reply_markup=keyboard)
    except TelegramError:
        pass

async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    uid = q.from_user.id
    user_record(q.from_user)
    action = q.data.split(":", 1)[1]
    if action == "home":
        await q.edit_message_text(tr(uid, "welcome"), parse_mode=ParseMode.HTML, reply_markup=main_menu(uid))
    elif action == "play":
        await q.edit_message_text("🎮 <b>انتخاب حالت بازی</b>", parse_mode=ParseMode.HTML, reply_markup=play_menu(uid))
    elif action == "profile":
        rec = DATA["users"][str(uid)]
        await q.edit_message_text(
          f"👤 <b>پروفایل {esc(rec['name'])}</b>\n\n"
          f"🪙 سکه: {rec.get('coins',0)}\n🎮 بازی‌ها: {rec.get('games',0)}\n"
          f"🏆 برد: {rec.get('wins',0)}\n📉 باخت: {rec.get('losses',0)}",
          parse_mode=ParseMode.HTML, reply_markup=back_kb(uid))
    elif action == "rank":
        top = sorted(DATA["users"].values(), key=lambda x: x.get("wins",0), reverse=True)[:10]
        lines = ["🏆 <b>۱۰ بازیکن برتر</b>"]
        for i, rec in enumerate(top, 1):
            lines.append(f"{i}. {esc(rec.get('name','بازیکن'))} — {rec.get('wins',0)} برد")
        await q.edit_message_text("\n".join(lines), parse_mode=ParseMode.HTML, reply_markup=back_kb(uid))
    elif action == "rules":
        await q.edit_message_text(
          "📜 <b>قوانین</b>\n۵ تا ۱۵ بازیکن در بازی گروهی. نقش‌ها خصوصی‌اند. شب زمان اقدام نقش‌ها و روز زمان گفت‌وگو و رأی‌گیری است. شهر با حذف مافیا و مافیا با برابری تعداد برنده می‌شود.",
          parse_mode=ParseMode.HTML, reply_markup=back_kb(uid))
    elif action == "support":
        DATA.setdefault("support_waiting", {})[str(uid)] = True
        save_data()
        await q.edit_message_text(tr(uid,"ticket"), reply_markup=back_kb(uid))
    elif action == "language":
        kb = InlineKeyboardMarkup([
          [InlineKeyboardButton("🇮🇷 فارسی", callback_data="lang:fa"),
           InlineKeyboardButton("🇬🇧 English", callback_data="lang:en")],
          [InlineKeyboardButton("🇸🇦 العربية", callback_data="lang:ar"),
           InlineKeyboardButton("🇹🇷 Türkçe", callback_data="lang:tr")],
          [InlineKeyboardButton(tr(uid,"back"), callback_data="menu:home")]
        ])
        await q.edit_message_text("🌐 زبان را انتخاب کن:", reply_markup=kb)
    elif action == "admin" and is_admin(uid):
        await show_admin(q, uid)
    else:
        await q.answer("این بخش در دسترس نیست.", show_alert=True)

async def play_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    mode = q.data.split(":")[1]
    if mode == "offline":
        class Fake:
            effective_user = q.from_user
            effective_chat = type("Chat", (), {"type":"private"})()
            effective_message = q.message
        await offline_cmd(Fake(), context)
    else:
        await q.edit_message_text("👥 برای بازی گروهی، ربات را به گروه اضافه کن و دستور /newgame را بزن.", reply_markup=back_kb(q.from_user.id))

async def language_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer("زبان ذخیره شد.")
    lang = q.data.split(":")[1]
    user_record(q.from_user)["language"] = lang
    save_data()
    await q.edit_message_text(tr(q.from_user.id,"welcome"), parse_mode=ParseMode.HTML, reply_markup=main_menu(q.from_user.id))

async def gate_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if await membership_ok(context, q.from_user.id):
        await q.edit_message_text(tr(q.from_user.id,"welcome"), parse_mode=ParseMode.HTML, reply_markup=main_menu(q.from_user.id))
    else:
        await q.answer(tr(q.from_user.id,"not_member"), show_alert=True)

async def vote_open_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    try:
        chat_id = int(q.data.split(":")[1])
    except Exception:
        return
    game = get_game(chat_id)
    if not game or game.get("phase") != "day":
        await q.answer("رأی‌گیری فعال نیست.", show_alert=True); return
    voter = game["players"].get(str(q.from_user.id))
    if not voter or not voter.get("alive"):
        await q.answer("فقط بازیکنان زنده.", show_alert=True); return
    buttons = [[InlineKeyboardButton("🗳️ " + p["name"][:24],
                callback_data=f"vote:{chat_id}:{p['id']}")]
               for p in alive_players(game) if p["id"] != voter["id"]]
    await q.message.reply_text("به چه کسی رأی می‌دهی؟", reply_markup=InlineKeyboardMarkup(buttons))

# ------------------------------ SUPPORT ---------------------------------

async def support_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    uid = str(user.id)
    if not DATA.get("support_waiting", {}).get(uid):
        return False
    if update.effective_chat.type != "private":
        return False
    ticket_id = uuid.uuid4().hex[:8].upper()
    ticket = {
      "id": ticket_id, "user_id": user.id, "name": user.full_name,
      "message": update.effective_message.text or "[پیام غیرمتنی]",
      "status": "open", "created": int(time.time()), "admin_reply": ""
    }
    DATA["tickets"][ticket_id] = ticket
    DATA["support_waiting"].pop(uid, None)
    save_data()
    await update.effective_message.reply_text(tr(user.id,"ticket_created"))
    if is_admin(ADMIN_ID):
        await send(context, ADMIN_ID,
          f"🆘 <b>تیکت جدید #{ticket_id}</b>\nاز: {esc(user.full_name)} | <code>{user.id}</code>\n\n{esc(ticket['message'])}\n\nپاسخ: <code>/reply {ticket_id} متن پاسخ</code>",
          parse_mode=ParseMode.HTML)
    return True

async def reply_ticket(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.effective_message.reply_text("دسترسی نداری.")
        return
    if len(context.args) < 2:
        await update.effective_message.reply_text("روش استفاده: /reply TICKETID متن پاسخ")
        return
    ticket_id = context.args[0].upper()
    ticket = DATA["tickets"].get(ticket_id)
    if not ticket:
        await update.effective_message.reply_text("تیکت پیدا نشد.")
        return
    answer = " ".join(context.args[1:])
    sent = await send(context, ticket["user_id"], f"💬 <b>پاسخ پشتیبانی #{ticket_id}</b>\n\n{esc(answer)}")
    if sent:
        ticket["admin_reply"] = answer
        ticket["status"] = "answered"
        save_data()
        await update.effective_message.reply_text("✅ پاسخ ارسال شد.")
    else:
        await update.effective_message.reply_text("ارسال پاسخ ناموفق بود.")

async def close_ticket(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.effective_message.reply_text("روش استفاده: /closeticket TICKETID")
        return
    tid = context.args[0].upper()
    if tid not in DATA["tickets"]:
        await update.effective_message.reply_text("تیکت پیدا نشد.")
        return
    DATA["tickets"][tid]["status"] = "closed"
    save_data()
    await update.effective_message.reply_text("تیکت بسته شد.")

# ------------------------------ ADMIN -----------------------------------

async def show_admin(q, uid: int):
    active = sum(g.get("phase") not in ("ended","cancelled") for g in DATA["games"].values())
    open_tickets = sum(t.get("status") == "open" for t in DATA["tickets"].values())
    text = (
      "🛠 <b>پنل مدیریت مافیای سیاه</b>\n\n"
      f"👥 کاربران: {len(DATA['users'])}\n🎮 بازی‌های فعال: {active}\n"
      f"🧩 گروه‌های ثبت‌شده: {len(DATA['groups'])}\n🆘 تیکت‌های باز: {open_tickets}\n"
      f"🔒 قفل عضویت: {esc(DATA['settings'].get('required_channel') or 'خاموش')}\n"
      f"⚙️ تعمیرات: {'روشن' if DATA['settings'].get('maintenance') else 'خاموش'}"
    )
    kb = InlineKeyboardMarkup([
      [InlineKeyboardButton("🔒 تنظیم کانال عضویت", callback_data="admin:channel"),
       InlineKeyboardButton("🛠 تعمیرات", callback_data="admin:maintenance")],
      [InlineKeyboardButton("📊 آمار", callback_data="admin:stats")],
      [InlineKeyboardButton("↩️ بازگشت", callback_data="menu:home")]
    ])
    await q.edit_message_text(text, parse_mode=ParseMode.HTML, reply_markup=kb)

async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if not is_admin(q.from_user.id):
        await q.answer("دسترسی نداری.", show_alert=True); return
    action = q.data.split(":")[1]
    if action == "maintenance":
        DATA["settings"]["maintenance"] = not DATA["settings"].get("maintenance", False)
        save_data()
        await show_admin(q, q.from_user.id)
    elif action == "stats":
        await q.edit_message_text(
          f"📊 آمار کامل\nکاربران: {len(DATA['users'])}\nگروه‌ها: {len(DATA['groups'])}\nبازی‌ها: {len(DATA['games'])}\nتیکت‌ها: {len(DATA['tickets'])}",
          reply_markup=back_kb(q.from_user.id))
    elif action == "channel":
        DATA.setdefault("admin_waiting", {})[str(q.from_user.id)] = "channel"
        save_data()
        await q.edit_message_text("نام کانال را با @ بفرست. برای خاموش‌کردن قفل بنویس: off", reply_markup=back_kb(q.from_user.id))

async def admin_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = str(update.effective_user.id)
    mode = DATA.get("admin_waiting", {}).get(uid)
    if mode == "channel" and is_admin(update.effective_user.id):
        value = (update.effective_message.text or "").strip()
        DATA["settings"]["required_channel"] = "" if value.lower() == "off" else value
        DATA["admin_waiting"].pop(uid, None)
        save_data()
        await update.effective_message.reply_text("✅ تنظیم قفل عضویت ذخیره شد. ربات باید در کانال دسترسی بررسی عضویت داشته باشد.")
        return True
    return False

async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    game = get_game(update.effective_chat.id)
    if not game:
        await update.effective_message.reply_text("بازی‌ای برای این گروه ثبت نشده.")
        return
    phases = {"lobby":"لابی", "night":"شب", "day":"روز", "ended":"پایان", "cancelled":"لغو"}
    lines = [f"🎭 <b>وضعیت بازی</b>", f"مرحله: {phases.get(game['phase'], game['phase'])}",
             f"زنده‌ها: {len(alive_players(game))}/{len(game['players'])}"]
    if game.get("deadline"):
        lines.append(f"⏳ زمان باقی‌مانده: {max(0, game['deadline']-int(time.time()))} ثانیه")
    if game["phase"] == "lobby":
        lines += ["", *["• " + esc(p["name"]) for p in game["players"].values()]]
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)

async def endgame_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    game = get_game(update.effective_chat.id)
    if not game:
        await update.effective_message.reply_text("بازی فعالی نیست.")
        return
    if update.effective_user.id != game["creator"] and not is_admin(update.effective_user.id):
        await update.effective_message.reply_text("فقط سازنده یا مدیر.")
        return
    game["phase"] = "ended"
    game["deadline"] = None
    cancel_timer(game["chat_id"])
    save_data()
    await update.effective_message.reply_text("⛔ بازی پایان یافت.")

async def adminpanel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.effective_message.reply_text("دسترسی نداری.")
        return
    class FakeQ:
        async def edit_message_text(self, *a, **kw):
            await update.effective_message.reply_text(*a, **kw)
    await show_admin(FakeQ(), update.effective_user.id)

# ------------------------------ FALLBACK / ERRORS -----------------------

async def unknown_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_message:
        await update.effective_message.reply_text("این دستور شناخته‌شده نیست. از منوی اصلی استفاده کن.")

async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await support_message(update, context):
        return
    if await admin_text(update, context):
        return

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    log.error("Unhandled error: %s", context.error, exc_info=context.error)

# ------------------------------ RESUME ----------------------------------

async def post_init(app: Application):
    # Resume persisted game timers after process restarts.
    now = int(time.time())
    for game in DATA["games"].values():
        phase = game.get("phase")
        if phase not in ("lobby", "night", "day"):
            continue
        deadline = game.get("deadline")
        if not deadline:
            continue
        remaining = max(1, int(deadline) - now)
        schedule_timer(app, game, remaining)
    log.info("Black Mafia V5 initialized; games=%d users=%d",
             len(DATA["games"]), len(DATA["users"]))

def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN تنظیم نشده؛ آن را در Secrets هاست وارد کن.")
    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()

    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("rules", rules_cmd))
    app.add_handler(CommandHandler("newgame", newgame_cmd))
    app.add_handler(CommandHandler("join", join_cmd))
    app.add_handler(CommandHandler("leave", leave_cmd))
    app.add_handler(CommandHandler("startgame", startgame_cmd))
    app.add_handler(CommandHandler("vote", vote_cmd))
    app.add_handler(CommandHandler("status", status_cmd))
    app.add_handler(CommandHandler("endgame", endgame_cmd))
    app.add_handler(CommandHandler("adminpanel", adminpanel_cmd))
    app.add_handler(CommandHandler("reply", reply_ticket))
    app.add_handler(CommandHandler("closeticket", close_ticket))

    app.add_handler(CallbackQueryHandler(menu_callback, pattern=r"^menu:"))
    app.add_handler(CallbackQueryHandler(play_callback, pattern=r"^play:"))
    app.add_handler(CallbackQueryHandler(language_callback, pattern=r"^lang:"))
    app.add_handler(CallbackQueryHandler(gate_callback, pattern=r"^gate:"))
    app.add_handler(CallbackQueryHandler(lobby_callback, pattern=r"^lobby:"))
    app.add_handler(CallbackQueryHandler(action_callback, pattern=r"^(act|skip):"))
    app.add_handler(CallbackQueryHandler(vote_callback, pattern=r"^vote:"))
    app.add_handler(CallbackQueryHandler(vote_open_callback, pattern=r"^voteopen:"))
    app.add_handler(CallbackQueryHandler(admin_callback, pattern=r"^admin:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))
    app.add_handler(MessageHandler(filters.COMMAND, unknown_cmd))
    app.add_error_handler(error_handler)

    log.info("Starting Black Mafia V5")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
