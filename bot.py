import os
import json
import random
import logging
import asyncio
import html
from datetime import datetime, timezone

from telegram import (
Update,
InlineKeyboardButton,
InlineKeyboardMarkup,
)
from telegram.ext import (
Application,
CommandHandler,
CallbackQueryHandler,
ContextTypes,
)

==========================================

BLACK MAFIA BOT

Python 3.10+

python-telegram-bot 21.7

==========================================

BOT_TOKEN = os.getenv("9148164338:AAEBZS7ysGiMnl5v6LtXgeeU5TnQ4Nf7SDs", "").strip()
ADMIN_ID = 9148164338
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
"mafia_boss": "رئیس مافیا",
"mafia": "مافیا",
"doctor": "دکتر",
"detective": "کارآگاه",
"sniper": "تک‌تیرانداز",
"guard": "محافظ",
"wizard": "جادوگر",
"judge": "قاضی",
"jester": "دلقک",
"citizen": "شهروند",
}

ROLE_INFO = {
"mafia_boss": "عضو تیم مافیا؛ در انتخاب هدف شب شرکت می‌کند.",
"mafia": "با تیم مافیا همکاری می‌کند.",
"doctor": "هر شب می‌تواند یک نفر را نجات دهد.",
"detective": "هر شب می‌تواند تیم یک بازیکن را بررسی کند.",
"sniper": "یک بار در بازی می‌تواند یک نفر را حذف کند.",
"guard": "هر شب از یک بازیکن محافظت می‌کند.",
"wizard": "یک بار در بازی می‌تواند هدف مافیا را نجات دهد.",
"judge": "رأی او در روز دو برابر است.",
"jester": "اگر با رأی شهر حذف شود، برنده می‌شود.",
"citizen": "با بحث و رأی‌گیری به شهر کمک می‌کند.",
}

DATA_LOCK = asyncio.Lock()
GAME_TASKS = {}

==========================================

DATABASE

==========================================

def load_data():
if not os.path.exists(DATA_FILE):
return {"games": {}, "users": {}}

try:  
    with open(DATA_FILE, "r", encoding="utf-8") as file:  
        data = json.load(file)  

    data.setdefault("games", {})  
    data.setdefault("users", {})  

    return data  

except Exception:  
    log.exception("Database read error")  
    return {"games": {}, "users": {}}

DATA = load_data()

def save_data():
temporary = DATA_FILE + ".tmp"

with open(temporary, "w", encoding="utf-8") as file:  
    json.dump(  
        DATA,  
        file,  
        ensure_ascii=False,  
        indent=2,  
    )  

os.replace(temporary, DATA_FILE)

def get_game(chat_id):
return DATA["games"].get(str(chat_id))

def alive_players(game):
return [
player
for player in game["players"].values()
if player.get("alive")
]

def safe_name(name):
return html.escape(str(name))

def is_admin(user_id):
return user_id == ADMIN_ID

def cancel_timer(chat_id):
task = GAME_TASKS.pop(str(chat_id), None)

if task and not task.done():  
    task.cancel()

==========================================

ROLES

==========================================

def make_roles(count):
mafia_count = max(1, count // 4)

roles = ["mafia"] * mafia_count  
roles[0] = "mafia_boss"  

special = ["doctor", "detective"]  

if count >= 7:  
    special.append("guard")  

if count >= 8:  
    special.append("sniper")  

if count >= 9:  
    special.append("wizard")  

if count >= 10:  
    special.append("judge")  

if count >= 11:  
    special.append("jester")  

roles.extend(special)  

while len(roles) < count:  
    roles.append("citizen")  

random.shuffle(roles)  

return roles

==========================================

MESSAGES

==========================================

async def send_message(context, chat_id, text, **kwargs):
try:
return await context.bot.send_message(
chat_id=chat_id,
text=text,
parse_mode="HTML",
**kwargs,
)

except Exception:  
    log.exception("Message sending failed")  
    return None

async def start_command(update, context):
user = update.effective_user

DATA["users"][str(user.id)] = {  
    "id": user.id,  
    "name": user.full_name,  
    "username": user.username or "",  
}  

save_data()  

await update.message.reply_text(  
    "🕶 <b>به مافیای سیاه خوش آمدی!</b>\n\n"  
    "دستورات بازی:\n"  
    "/newgame - ساخت لابی\n"  
    "/join - ورود به بازی\n"  
    "/leave - خروج از لابی\n"  
    "/startgame - شروع بازی\n"  
    "/vote - رأی دادن\n"  
    "/status - وضعیت بازی\n"  
    "/rules - قوانین بازی\n\n"  
    "برای دریافت نقش باید قبلاً به ربات پیام خصوصی /start بدهی.",  
    parse_mode="HTML",  
)

async def rules_command(update, context):
lines = [
"<b>📜 قوانین مافیای سیاه</b>",
"",
"حداقل ۵ و حداکثر ۱۵ بازیکن.",
"",
]

for role, name in ROLE_NAMES.items():  
    lines.append(  
        f"▪️ <b>{name}:</b> {ROLE_INFO[role]}"  
    )  

lines.extend([  
    "",  
    "🌙 شب: نقش‌های ویژه اقدام می‌کنند.",  
    "☀️ روز: بازیکنان رأی می‌دهند.",  
    "🏆 شهر با حذف تمام مافیا برنده می‌شود.",  
    "🏆 مافیا با رسیدن به تعداد برابر شهروندان برنده می‌شود.",  
])  

await update.message.reply_text(  
    "\n".join(lines),  
    parse_mode="HTML",  
)

==========================================

LOBBY

==========================================

async def newgame_command(update, context):
chat = update.effective_chat

if chat.type == "private":  
    await update.message.reply_text(  
        "این دستور را داخل گروه اجرا کن."  
    )  
    return  

DATA["games"][str(chat.id)] = {  
    "chat_id": chat.id,  
    "chat_title": chat.title or "گروه",  
    "creator": update.effective_user.id,  
    "phase": "lobby",  
    "players": {},  
    "votes": {},  
    "night_actions": {},  
    "night": 0,  
    "day": 0,  
    "used": {},  
    "deadline": None,  
}  

save_data()  

await update.message.reply_text(  
    "🎭 لابی مافیای سیاه ساخته شد!\n\n"  
    "برای ورود /join را بزنید.\n"  
    "حداقل ۵ و حداکثر ۱۵ نفر."  
)

async def join_command(update, context):
game = get_game(update.effective_chat.id)
user = update.effective_user

if not game or game["phase"] != "lobby":  
    await update.message.reply_text(  
        "لابی فعالی وجود ندارد."  
    )  
    return  

uid = str(user.id)  

if uid in game["players"]:  
    await update.message.reply_text(  
        "قبلاً وارد لابی شده‌ای."  
    )  
    return  

if len(game["players"]) >= MAX_PLAYERS:  
    await update.message.reply_text(  
        "ظرفیت بازی تکمیل است."  
    )  
    return  

game["players"][uid] = {  
    "id": user.id,  
    "name": user.full_name,  
    "alive": True,  
    "role": None,  
}  

save_data()  

await update.message.reply_text(  
    f"✅ {safe_name(user.full_name)} وارد بازی شد.\n"  
    f"👥 بازیکنان: {len(game['players'])}/{MAX_PLAYERS}",  
    parse_mode="HTML",  
)

async def leave_command(update, context):
game = get_game(update.effective_chat.id)
uid = str(update.effective_user.id)

if (  
    not game  
    or game["phase"] != "lobby"  
    or uid not in game["players"]  
):  
    await update.message.reply_text(  
        "در لابی فعالی نیستی."  
    )  
    return  

del game["players"][uid]  
save_data()  

await update.message.reply_text(  
    "از لابی خارج شدی."  
)

==========================================

START GAME

==========================================

async def startgame_command(update, context):
chat = update.effective_chat
game = get_game(chat.id)

if not game or game["phase"] != "lobby":  
    await update.message.reply_text(  
        "لابی فعالی برای شروع وجود ندارد."  
    )  
    return  

if (  
    update.effective_user.id != game["creator"]  
    and not is_admin(update.effective_user.id)  
):  
    await update.message.reply_text(  
        "فقط سازنده لابی یا مدیر می‌تواند بازی را شروع کند."  
    )  
    return  

count = len(game["players"])  

if count < MIN_PLAYERS:  
    await update.message.reply_text(  
        f"حداقل {MIN_PLAYERS} نفر لازم است."  
    )  
    return  

if count > MAX_PLAYERS:  
    await update.message.reply_text(  
        "حداکثر ۱۵ نفر مجاز هستند."  
    )  
    return  

roles = make_roles(count)  
ids = list(game["players"].keys())  

random.shuffle(ids)  

# ابتدا پیام خصوصی همه بازیکنان را بررسی می‌کنیم.  
for uid in ids:  
    sent = await send_message(  
        context,  
        int(uid),  
        "🎭 برای دریافت نقش آماده باش!",  
    )  

    if sent is None:  
        await update.message.reply_text(  
            "❌ همه بازیکنان باید ابتدا به ربات پیام خصوصی /start بدهند."  
        )  
        return  

for uid, role in zip(ids, roles):  
    player = game["players"][uid]  
    player["role"] = role  

    role_text = (  
        f"🎭 <b>نقش تو: {ROLE_NAMES[role]}</b>\n\n"  
        f"{ROLE_INFO[role]}\n\n"  
        f"گروه: {safe_name(game['chat_title'])}"  
    )  

    await send_message(  
        context,  
        int(uid),  
        role_text,  
    )  

game["phase"] = "night"  
game["night"] = 1  
game["votes"] = {}  
game["night_actions"] = {}  

save_data()  

await update.message.reply_text(  
    "🌙 <b>شب اول آغاز شد!</b>",  
    parse_mode="HTML",  
)  

await send_night_instructions(context, game)  
schedule_phase(context, game, NIGHT_SECONDS)

==========================================

NIGHT

==========================================

def night_roles():
return {
"mafia",
"mafia_boss",
"doctor",
"detective",
"guard",
"sniper",
"wizard",
}

async def send_night_instructions(context, game):
for uid, player in game["players"].items():

if not player["alive"]:  
        continue  

    role = player["role"]  

    if role not in night_roles():  
        continue  

    candidates = [  
        p for p in alive_players(game)  
        if p["id"] != int(uid)  
    ]  

    buttons = []  

    for target in candidates:  
        buttons.append([  
            InlineKeyboardButton(  
                target["name"][:30],  
                callback_data=(  
                    f"act:{game['chat_id']}:{target['id']}"  
                ),  
            )  
        ])  

    buttons.append([  
        InlineKeyboardButton(  
            "صرف‌نظر",  
            callback_data=f"skip:{game['chat_id']}",  
        )  
    ])  

    await send_message(  
        context,  
        int(uid),  
        f"🌙 شب {game['night']} — نقش تو: {ROLE_NAMES[role]}\n"  
        "یک بازیکن را انتخاب کن:",  
        reply_markup=InlineKeyboardMarkup(buttons),  
    )

async def night_callback(update, context):
query = update.callback_query
await query.answer()

parts = query.data.split(":")  
action = parts[0]  
chat_id = int(parts[1])  

game = get_game(chat_id)  

if not game or game["phase"] != "night":  
    await query.edit_message_text(  
        "این مرحله تمام شده است."  
    )  
    return  

uid = str(query.from_user.id)  
player = game["players"].get(uid)  

if not player or not player["alive"]:  
    await query.edit_message_text(  
        "تو بازیکن زنده این بازی نیستی."  
    )  
    return  

role = player["role"]  

if uid in game["night_actions"]:  
    await query.edit_message_text(  
        "اقدام شبانه تو قبلاً ثبت شده است."  
    )  
    return  

if action == "skip":  
    if role not in ("sniper", "wizard"):  
        await query.edit_message_text(  
            "این انتخاب برای نقش تو نیست."  
        )  
        return  

    game["night_actions"][uid] = {  
        "role": role,  
        "target": None,  
    }  

    save_data()  

    await query.edit_message_text(  
        "اقدام شبانه رد شد."  
    )  

    await maybe_resolve_night(context, game)  
    return  

if len(parts) != 3:  
    return  

target_id = int(parts[2])  
target = game["players"].get(str(target_id))  

if (  
    role not in night_roles()  
    or not target  
    or not target["alive"]  
    or target_id == query.from_user.id  
):  
    await query.edit_message_text(  
        "هدف انتخاب‌شده معتبر نیست."  
    )  
    return  

if role in ("sniper", "wizard"):  
    if game["used"].get(uid, {}).get(role):  
        await query.edit_message_text(  
            "توانایی یک‌بارمصرف قبلاً استفاده شده است."  
        )  
        return  

    game["used"].setdefault(uid, {})[role] = True  

game["night_actions"][uid] = {  
    "role": role,  
    "target": target_id,  
}  

save_data()  

await query.edit_message_text(  
    f"انتخاب ثبت شد: {safe_name(target['name'])}",  
    parse_mode="HTML",  
)  

await maybe_resolve_night(context, game)

async def maybe_resolve_night(context, game):
required = [
uid
for uid, player in game["players"].items()
if player["alive"]
and player["role"] in night_roles()
]

if all(uid in game["night_actions"] for uid in required):  
    await resolve_night(context, game)

async def resolve_night(context, game):
if game["phase"] != "night":
return

cancel_timer(game["chat_id"])  

game["phase"] = "resolving"  

actions = list(game["night_actions"].items())  

mafia_targets = [  
    action["target"]  
    for _, action in actions  
    if action["role"] in ("mafia", "mafia_boss")  
    and action.get("target")  
]  

doctor_targets = [  
    action["target"]  
    for _, action in actions  
    if action["role"] == "doctor"  
    and action.get("target")  
]  

guard_targets = [  
    action["target"]  
    for _, action in actions  
    if action["role"] == "guard"  
    and action.get("target")  
]  

detective_results = []  

for uid, action in actions:  
    if action["role"] == "detective" and action.get("target"):  
        target = game["players"].get(str(action["target"]))  

        if target:  
            team = (  
                "مافیاست"  
                if target["role"] in ("mafia", "mafia_boss")  
                else "شهروند است"  
            )  

            detective_results.append(  
                (int(uid), target["name"], team)  
            )  

# نتیجه بررسی کارآگاه  
for uid, name, team in detective_results:  
    await send_message(  
        context,  
        uid,  
        f"🔎 نتیجه بررسی {safe_name(name)}: {team}",  
    )  

# حذف تک‌تیرانداز  
for uid, action in actions:  
    if action["role"] == "sniper" and action.get("target"):  
        target = game["players"].get(str(action["target"]))  

        if target and target["alive"]:  
            target["alive"] = False  

victim_id = None  

if mafia_targets:  
    counts = {}  

    for target in mafia_targets:  
        counts[target] = counts.get(target, 0) + 1  

    highest = max(counts.values())  

    choices = [  
        target  
        for target, count in counts.items()  
        if count == highest  
    ]  

    victim_id = random.choice(choices)  

protected = set(doctor_targets + guard_targets)  

wizard_saved = False  

if victim_id:  
    for _, action in actions:  
        if (  
            action["role"] == "wizard"  
            and action.get("target") == victim_id  
        ):  
            wizard_saved = True  
            break  

result = "🌅 شب به پایان رسید."  

if victim_id:  
    victim = game["players"].get(str(victim_id))  

    if victim and victim["alive"]:  
        if victim_id in protected or wizard_saved:  
            result += "\n🛡 هدف مافیا نجات پیدا کرد."  
        else:  
            victim["alive"] = False  
            result += (  
                f"\nبازیکن {safe_name(victim['name'])} "  
                "از بازی خارج شد."  
            )  

game["phase"] = "day"  
game["day"] += 1  
game["votes"] = {}  
game["night_actions"] = {}  

save_data()  

await send_message(  
    context,  
    game["chat_id"],  
    result + "\n\n☀️ روز آغاز شد. برای رأی دادن /vote را بزنید.",  
)  

if await check_winner(context, game):  
    return  

schedule_phase(context, game, DAY_SECONDS)

==========================================

VOTING

==========================================

async def vote_command(update, context):
game = get_game(update.effective_chat.id)
uid = str(update.effective_user.id)

if not game or game["phase"] != "day":  
    await update.message.reply_text(  
        "الان زمان رأی‌گیری نیست."  
    )  
    return  

voter = game["players"].get(uid)  

if not voter or not voter["alive"]:  
    await update.message.reply_text(  
        "فقط بازیکنان زنده می‌توانند رأی بدهند."  
    )  
    return  

candidates = [  
    player  
    for player in alive_players(game)  
    if player["id"] != int(uid)  
]  

buttons = [  
    [  
        InlineKeyboardButton(  
            player["name"][:30],  
            callback_data=f"vote:{game['chat_id']}:{player['id']}",  
        )  
    ]  
    for player in candidates  
]  

await update.message.reply_text(  
    "🗳 به چه کسی رأی می‌دهی؟",  
    reply_markup=InlineKeyboardMarkup(buttons),  
)

async def vote_callback(update, context):
query = update.callback_query
await query.answer()

_, chat_id, target_id = query.data.split(":")  

game = get_game(int(chat_id))  

if not game or game["phase"] != "day":  
    await query.edit_message_text(  
        "زمان رأی‌گیری تمام شده است."  
    )  
    return  

voter = game["players"].get(str(query.from_user.id))  
target = game["players"].get(str(int(target_id)))  

if (  
    not voter  
    or not voter["alive"]  
    or not target  
    or not target["alive"]  
    or voter["id"] == target["id"]  
):  
    await query.edit_message_text(  
        "این رأی معتبر نیست."  
    )  
    return  

game["votes"][str(voter["id"])] = target["id"]  

save_data()  

await query.edit_message_text(  
    f"رأی تو برای {safe_name(target['name'])} ثبت شد.",  
    parse_mode="HTML",  
)

async def tally_votes(context, game):
if game["phase"] != "day":
return

cancel_timer(game["chat_id"])  

tally = {}  

for voter_id, target_id in game["votes"].items():  
    voter = game["players"].get(voter_id)  
    target = game["players"].get(str(target_id))  

    if (  
        not voter  
        or not voter["alive"]  
        or not target  
        or not target["alive"]  
    ):  
        continue  

    weight = 2 if voter["role"] == "judge" else 1  

    tally[target_id] = tally.get(target_id, 0) + weight  

if not tally:  
    await send_message(  
        context,  
        game["chat_id"],  
        "🗳 رأی کافی ثبت نشد. کسی حذف نشد.",  
    )  

    game["votes"] = {}  
    save_data()  

else:  
    highest = max(tally.values())  

    winners = [  
        target_id  
        for target_id, votes in tally.items()  
        if votes == highest  
    ]  

    if len(winners) == 1:  
        target = game["players"].get(str(winners[0]))  

        if target and target["alive"]:  
            target["alive"] = False  

            if target["role"] == "jester":  
                game["phase"] = "ended"  
                save_data()  

                await send_message(  
                    context,  
                    game["chat_id"],  
                    f"🤡 {safe_name(target['name'])} دلقک بود و برنده شد!",  
                )  
                return  

            await send_message(  
                context,  
                game["chat_id"],  
                f"🗳 {safe_name(target['name'])} حذف شد.\n"  
                f"نقش: {ROLE_NAMES[target['role']]}",  
            )  

    else:  
        await send_message(  
            context,  
            game["chat_id"],  
            "⚖️ رأی‌ها مساوی شد؛ کسی حذف نشد.",  
        )  

    game["votes"] = {}  
    save_data()  

if await check_winner(context, game):  
    return  

game["phase"] = "night"  
game["night"] += 1  
game["night_actions"] = {}  

save_data()  

await send_message(  
    context,  
    game["chat_id"],  
    f"🌙 شب {game['night']} آغاز شد.",  
)  

await send_night_instructions(context, game)  
schedule_phase(context, game, NIGHT_SECONDS)

==========================================

TIMERS

==========================================

def schedule_phase(context, game, seconds):
chat_id = str(game["chat_id"])

cancel_timer(chat_id)  

async def timer():  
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
        log.exception("Timer error")  

GAME_TASKS[chat_id] = asyncio.create_task(timer())

==========================================

WINNER

==========================================

async def check_winner(context, game):
alive = alive_players(game)

mafia = [  
    player  
    for player in alive  
    if player["role"] in ("mafia", "mafia_boss")  
]  

town = [  
    player  
    for player in alive  
    if player["role"] not in ("mafia", "mafia_boss")  
]  

if not mafia:  
    game["phase"] = "ended"  
    cancel_timer(game["chat_id"])  
    save_data()  

    await send_message(  
        context,  
        game["chat_id"],  
        "🏆 <b>شهروندان برنده شدند!</b>",  
    )  

    return True  

if len(mafia) >= len(town):  
    game["phase"] = "ended"  
    cancel_timer(game["chat_id"])  
    save_data()  

    await send_message(  
        context,  
        game["chat_id"],  
        "🏆 <b>مافیا برنده شد!</b>",  
    )  

    return True  

return False

==========================================

STATUS

==========================================

async def status_command(update, context):
game = get_game(update.effective_chat.id)

if not game:  
    await update.message.reply_text(  
        "بازی‌ای در این گروه وجود ندارد."  
    )  
    return  

phases = {  
    "lobby": "لابی",  
    "night": "شب",  
    "day": "روز",  
    "resolving": "در حال محاسبه",  
    "ended": "پایان‌یافته",  
}  

names = "\n".join(  
    f"• {safe_name(p['name'])}"  
    for p in alive_players(game)  
)  

await update.message.reply_text(  
    f"🎭 <b>وضعیت بازی</b>\n"  
    f"مرحله: {phases.get(game['phase'], game['phase'])}\n"  
    f"بازیکنان زنده: {len(alive_players(game))}/"  
    f"{len(game['players'])}\n"  
    f"شب: {game['night']} | روز: {game['day']}\n\n"  
    f"<b>بازیکنان زنده:</b>\n{names or 'هیچ‌کس'}",  
    parse_mode="HTML",  
)

==========================================

ADMIN

==========================================

async def adminpanel_command(update, context):
if not is_admin(update.effective_user.id):
await update.message.reply_text(
"⛔ دسترسی مجاز نیست."
)
return

active = sum(  
    1 for game in DATA["games"].values()  
    if game["phase"] in ("night", "day", "resolving")  
)  

lobbies = sum(  
    1 for game in DATA["games"].values()  
    if game["phase"] == "lobby"  
)  

await update.message.reply_text(  
    "🛠 <b>پنل مدیریت مافیای سیاه</b>\n\n"  
    f"مدیر: {ADMIN_USERNAME}\n"  
    f"شناسه: {ADMIN_ID}\n"  
    f"کاربران ثبت‌شده: {len(DATA['users'])}\n"  
    f"بازی‌های فعال: {active}\n"  
    f"لابی‌های باز: {lobbies}\n"  
    f"کل بازی‌ها: {len(DATA['games'])}",  
    parse_mode="HTML",  
)

==========================================

END GAME / CANCEL

==========================================

async def endgame_command(update, context):
chat_id = update.effective_chat.id
game = get_game(chat_id)

if not game:  
    await update.message.reply_text(  
        "بازی‌ای برای پایان دادن وجود ندارد."  
    )  
    return  

if (  
    update.effective_user.id != game["creator"]  
    and not is_admin(update.effective_user.id)  
):  
    await update.message.reply_text(  
        "فقط سازنده یا مدیر می‌تواند بازی را پایان دهد."  
    )  
    return  

cancel_timer(chat_id)  

del DATA["games"][str(chat_id)]  
save_data()  

await update.message.reply_text(  
    "🛑 بازی پایان یافت."  
)

async def cancel_command(update, context):
game = get_game(update.effective_chat.id)
uid = str(update.effective_user.id)

if not game or uid not in game["players"]:  
    await update.message.reply_text(  
        "تو بازیکن این بازی نیستی."  
    )  
    return  

player = game["players"][uid]  

if not player["alive"]:  
    await update.message.reply_text(  
        "تو قبلاً از بازی خارج شده‌ای."  
    )  
    return  

player["alive"] = False  
save_data()  

await update.message.reply_text(  
    "از بازی خارج شدی."  
)  

if game["phase"] in ("day", "night"):  
    if await check_winner(context, game):  
        return

==========================================

UNKNOWN COMMAND

==========================================

async def unknown_command(update, context):
if update.message:
await update.message.reply_text(
"دستور ناشناخته است. برای راهنما /start را بزن."
)

==========================================

MAIN

==========================================

def main():
if not BOT_TOKEN:
raise RuntimeError(
"BOT_TOKEN is missing. Set it in hosting Secrets."
)

app = Application.builder().token(BOT_TOKEN).build()  

handlers = [  
    CommandHandler("start", start_command),  
    CommandHandler("help", start_command),  
    CommandHandler("rules", rules_command),  
    CommandHandler("newgame", newgame_command),  
    CommandHandler("join", join_command),  
    CommandHandler("leave", leave_command),  
    CommandHandler("startgame", startgame_command),  
    CommandHandler("vote", vote_command),  
    CommandHandler("status", status_command),  
    CommandHandler("adminpanel", adminpanel_command),  
    CommandHandler("endgame", endgame_command),  
    CommandHandler("cancel", cancel_command),  

    CallbackQueryHandler(  
        night_callback,  
        pattern=r"^(act|skip):",  
    ),  

    CallbackQueryHandler(  
        vote_callback,  
        pattern=r"^vote:",  
    ),  
]  

for handler in handlers:  
    app.add_handler(handler)  

app.add_handler(  
    CommandHandler("unknown", unknown_command)  
)  

log.info("BLACK MAFIA BOT STARTING")  

app.run_polling(  
    allowed_updates=Update.ALL_TYPES,  
)

if name == "main":
main()
