import asyncio
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart, Command

# --- تنظیمات پایه (بدون کد چرت) ---
TOKEN = "YOUR_BOT_TOKEN" # توکن خودت رو اینجا بذار
ADMIN_ID = 123456789     # آیدی عددی خودت رو اینجا بذار

# لاگینگ برای اینکه بفهمی در هر لحظه چه اتفاقی می‌افته
logging.basicConfig(level=logging.INFO)
bot = Bot(token=TOKEN)
dp = Dispatcher()

# --- بخش هکری: توابع پیشرفته ---

# ۱. بمب اسمس (Sms Bomber) مخصوص ایرانی‌ها
@dp.message(Command("bomber"))
async def sms_bomber(message: types.Message):
    try:
        phone = message.text.split()[1] 
        messages = [
            "سلام! من بمب شدم 💣", "دوباره پیام اومد! 📩", "کی این پیاما رو می‌فرسته؟ 🤔", 
            "دیگه خسته شدم! 😫", "یک پیام دیگه هم اومد! ✨", "بمبرررر! 🔥"
        ]
        await message.answer(f"🚀 عملیات بمبار شماره {phone} آغاز شد...")
        for msg in messages:
            await message.answer(f"📱 {phone}:\n{msg}")
            await asyncio.sleep(0.5) # تأخیر کوتاه برای اینکه کاربر خفه نشود!
    except IndexError:
        await message.answer("❌ شماره رو فراموش کردی! \nمثال: `/bomber 09123456789`", parse_mode="Markdown")

# ۲. ماشین‌حساب سریع (Quick Calc) برای کسانی که حوصله ندارند
@dp.message(Command("calc"))
async def quick_calc(message: types.Message):
    try:
        # حذف کلمه /calc و محاسبه باقی‌مانده متن (مثلا /calc 2+2)
        expr = message.text[6:] 
        result = eval(expr) # اجرای عبارت ریاضی پایتون
        await message.answer(f"🔢 نتیجه محاسبه: `{result}`", parse_mode="Markdown")
    except Exception as e:
        await message.answer("❌ عبارت ریاضی رو اشتباه نوشتی!\nمثال: `/calc 10+20*5`", parse_mode="Markdown")

# ۳. دستور استارت (ورودی دنیای هکری)
@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    welcome_text = (
        "👋 سلام هکر عزیز!\n\n" 
        "به ربات `mafa bot` خوش آمدی.\n" 
        "این ربات فقط یک پاسخ‌دهنده ساده نیست، بلکه یک ماشین هوشمند است."
    )
    await message.answer(welcome_text, parse_mode="Markdown")

async def main(): # نقطه شروع اجرا
    await dp.start_polling(bot)

if __name__ == "__main__": # اجرای اصلی برنامه
    asyncio.run(main())
