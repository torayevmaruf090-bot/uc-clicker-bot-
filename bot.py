import asyncio
import json
import os
import sqlite3
from aiohttp import web
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    WebAppInfo,
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

# ================= SOZLAMALAR =================
TOKEN = "8916200866:AAFjQJZ1CV9IFVF5KrCVEM5DoJqPVFU8ktw"
ADMIN_ID = 8254698260 # <-- O'ZINGIZNING ID RAQAMINGIZNI YOZING
WEB_APP_URL = "• torayevmaruf090-bot.github.io/uc-clicker-bot-/"
# ==============================================

bot = Bot(token=TOKEN)
dp = Dispatcher()

conn = sqlite3.connect("users.db")
cursor = conn.cursor()
cursor.execute(
    "CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 0)"
)
conn.commit()

class ExchangeState(StatesGroup):
    waiting_pubg_id = State()

def get_main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🪙 O'yinni ochish (Token yig'ish)", web_app=WebAppInfo(url=WEB_APP_URL))],
            [KeyboardButton(text="💰 Balans / UC ga almashtirish")],
        ],
        resize_keyboard=True,
    )

@dp.message(Command("start"))
async def start_cmd(message: types.Message):
    user_id = message.from_user.id
    cursor.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, 0)", (user_id,))
    conn.commit()

    await message.answer(
        "👋 **Xush kelibsiz!**\n\n"
        "🪙 *O'yinni ochish* tugmasini bosib tanga yig'ing.\n"
        "💾 O'yin ichida **Balansni botga saqlash** tugmasini bossangiz, tokenlaringiz shu yerga tushadi!",
        reply_markup=get_main_keyboard(),
        parse_mode="Markdown",
    )

@dp.message(F.web_app_data)
async def handle_webapp_data(message: types.Message):
    user_id = message.from_user.id
    try:
        data = json.loads(message.web_app_data.data)
        if data.get("action") == "save_score":
            new_score = int(data.get("score", 0))
            cursor.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, 0)", (user_id,))
            cursor.execute("UPDATE users SET balance = ? WHERE user_id = ?", (new_score, user_id))
            conn.commit()

            await message.answer(
                f"✅ **Balans yangilandi!**\nSizning joriy balansingiz: **{new_score:,} Token**",
                parse_mode="Markdown",
            )
    except Exception as e:
        await message.answer(f"❌ Xatolik yuz berdi: {e}")

@dp.message(F.text == "💰 Balans / UC ga almashtirish")
async def balance_menu(message: types.Message):
    user_id = message.from_user.id
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    balance = row[0] if row else 0

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💎 60 UC — 10 000 Token", callback_data="uc_60_10000")],
            [InlineKeyboardButton(text="💎 325 UC — 50 000 Token", callback_data="uc_325_50000")],
            [InlineKeyboardButton(text="💎 660 UC — 95 000 Token", callback_data="uc_660_95000")],
        ]
    )

    await message.answer(
        f"💳 **Sizning balansingiz:** `{balance:,}` Token\n\n"
        "Almashtirmoqchi bo'lgan UC paketini tanlang:",
        reply_markup=kb,
        parse_mode="Markdown",
    )

@dp.callback_query(F.data.startswith("uc_"))
async def select_uc_pack(callback: types.CallbackQuery, state: FSMContext):
    _, uc_amount, cost = callback.data.split("_")
    uc_amount = int(uc_amount)
    cost = int(cost)

    user_id = callback.from_user.id
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    balance = row[0] if row else 0

    if balance < cost:
        await callback.answer(f"❌ Token yetarli emas! Sizga {cost:,} token kerak.", show_alert=True)
        return

    await state.update_data(uc_amount=uc_amount, cost=cost)
    await state.set_state(ExchangeState.waiting_pubg_id)
    await callback.message.answer(
        f"🎮 **{uc_amount} UC** olish uchun **PUBG Mobile ID** raqamingizni yuboring:",
        parse_mode="Markdown",
    )
    await callback.answer()

@dp.message(ExchangeState.waiting_pubg_id)
async def process_pubg_id(message: types.Message, state: FSMContext):
    pubg_id = message.text.strip()
    if not pubg_id.isdigit():
        await message.answer("⚠️ Iltimos, faqat raqamlardan iborat PUBG ID kiriting:")
        return

    data = await state.get_data()
    uc_amount = data["uc_amount"]
    cost = data["cost"]
    user_id = message.from_user.id

    cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (cost, user_id))
    conn.commit()

    await state.clear()
    await message.answer(
        f"✅ **So'rovingiz qabul qilindi!**\n\n"
        f"📦 Paket: **{uc_amount} UC**\n"
        f"🆔 PUBG ID: `{pubg_id}`\n"
        f"⏳ Admin tekshirib tez orada UC tashlab beradi.",
        parse_mode="Markdown",
    )

    username = f"@{message.from_user.username}" if message.from_user.username else "Yo'q"
    await bot.send_message(
        ADMIN_ID,
        f"🔔 **YANGI UC ALMASHTIRISH SO'ROVI!**\n\n"
        f"👤 Foydalanuvchi: {message.from_user.full_name} ({username})\n"
        f"🆔 Telegram ID: `{user_id}`\n"
        f"🎮 PUBG ID: `{pubg_id}`\n"
        f"💎 Paket: **{uc_amount} UC** ({cost:,} token yechildi)",
        parse_mode="Markdown",
    )

@dp.message(Command("add"))
async def admin_add_self(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    try:
        if len(parts) == 2:
            target_id = message.from_user.id
            amount = int(parts[1])
        elif len(parts) == 3:
            target_id = int(parts[1])
            amount = int(parts[2])
        else:
            raise ValueError

        cursor.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, 0)", (target_id,))
        cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, target_id))
        conn.commit()
        await message.answer(f"✅ `{target_id}` hisobiga **{amount:,} token** qo'shildi!", parse_mode="Markdown")
    except Exception:
        await message.answer(
            "ℹ️ **Admin buyruqlari:**\n"
            "`/add 99999999` — o'zingizga token qo'shish\n"
            "`/add ID MIQDOR` — boshqa userga token qo'shish",
            parse_mode="Markdown",
        )

async def handle_ping(request):
    return web.Response(text="Bot ishlamoqda!")

async def start_web_server():
    app = web.Application()
    app.router.add_get("/", handle_ping)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

async def main():
    await start_web_server()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
    
