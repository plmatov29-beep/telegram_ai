import os
import asyncio
import secrets
from aiohttp import web
import aiosqlite

from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command
from aiogram.types import Message
from aiogram.webhook.aiohttp_server import (
    SimpleRequestHandler,
    setup_application,
)
from openai import AsyncOpenAI

# ---------- НАСТРОЙКИ ----------

BOT_TOKEN = os.getenv("BOT_TOKEN")
SHUGG_KEY = os.getenv("SHUGG_KEY") or os.getenv("SHUGG_API_KEY")

BASE_URL = "https://api.shugg.ru/v1"
MODEL = "shugg"

WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET")
HOSTNAME = os.getenv("RENDER_EXTERNAL_HOSTNAME")
PORT = int(os.getenv("PORT", "10000"))

WEBHOOK_PATH = "/telegram/webhook"
DB_PATH = "memory.db"

if not BOT_TOKEN:
    raise RuntimeError("Не задан BOT_TOKEN")
if not SHUGG_KEY:
    raise RuntimeError("Не задан SHUGG_KEY или SHUGG_API_KEY")
if not WEBHOOK_SECRET:
    raise RuntimeError("Не задан TELEGRAM_WEBHOOK_SECRET")
if not HOSTNAME:
    raise RuntimeError("Не найден RENDER_EXTERNAL_HOSTNAME")

ai = AsyncOpenAI(
    api_key=SHUGG_KEY,
    base_url=BASE_URL,
)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
router = Router()
dp.include_router(router)

# ---------- БАЗА ДАННЫХ ----------

async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                user_id INTEGER PRIMARY KEY,
                style TEXT DEFAULT 'обычный',
                length TEXT DEFAULT 'средний',
                memory_enabled INTEGER DEFAULT 1
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                role TEXT,
                content TEXT
            )
        """)
        await db.commit()

async def get_settings(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO settings (user_id) VALUES (?)",
            (user_id,)
        )
        await db.commit()

        cursor = await db.execute(
            "SELECT style, length, memory_enabled FROM settings WHERE user_id = ?",
            (user_id,)
        )
        row = await cursor.fetchone()

    return row

async def save_message(user_id, role, content):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO messages (user_id, role, content) VALUES (?, ?, ?)",
            (user_id, role, content)
        )
        await db.commit()

async def get_history(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            """
            SELECT role, content FROM messages
            WHERE user_id = ?
            ORDER BY id DESC LIMIT 20
            """,
            (user_id,)
        )
        rows = await cursor.fetchall()

    return [
        {"role": role, "content": content}
        for role, content in reversed(rows)
    ]

# ---------- КОМАНДЫ ----------

@router.message(Command("start"))
async def start(message: Message):
    await get_settings(message.from_user.id)
    await message.answer(
        "Привет! Я AI-бот на GPT Terra 6.1.\n\n"
        "Просто напиши мне сообщение.\n\n"
        "Команды:\n"
        "/settings — настройки\n"
        "/style — стиль общения\n"
        "/length — длина ответа\n"
        "/memory — включить или выключить память\n"
        "/reset — очистить историю"
    )

@router.message(Command("settings"))
async def settings(message: Message):
    style, length, memory = await get_settings(message.from_user.id)
    await message.answer(
        f"⚙️ Настройки:\n"
        f"Стиль: {style}\n"
        f"Длина ответа: {length}\n"
        f"Память: {'включена' if memory else 'выключена'}\n\n"
        "Изменить:\n"
        "/style обычный\n"
        "/style дружеский\n"
        "/style строгий\n"
        "/length короткий\n"
        "/length средний\n"
        "/length подробный\n"
        "/memory"
    )

@router.message(Command("style"))
async def style_command(message: Message):
    await get_settings(message.from_user.id)
    value = message.text.replace("/style", "", 1).strip().lower()

    allowed = ["обычный", "дружеский", "строгий"]

    if value not in allowed:
        await message.answer(
            "Выбери стиль:\n"
            "/style обычный\n"
            "/style дружеский\n"
            "/style строгий"
        )
        return

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE settings SET style = ? WHERE user_id = ?",
            (value, message.from_user.id)
        )
        await db.commit()

    await message.answer(f"Стиль изменён: {value}")
@router.message(Command("length"))
async def length_command(message: Message):
    await get_settings(message.from_user.id)
    value = message.text.replace("/length", "", 1).strip().lower()

    if value not in ["короткий", "средний", "подробный"]:
        await message.answer(
            "Используй: /length короткий, /length средний или /length подробный"
        )
        return

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE settings SET length = ? WHERE user_id = ?",
            (value, message.from_user.id)
        )
        await db.commit()

    await message.answer(f"Длина ответа: {value}")

@router.message(Command("memory"))
async def memory_command(message: Message):
    _, _, memory = await get_settings(message.from_user.id)
    new_value = 0 if memory else 1

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE settings SET memory_enabled = ? WHERE user_id = ?",
            (new_value, message.from_user.id)
        )
        await db.commit()

    await message.answer(
        "Память включена." if new_value else "Память выключена."
    )

@router.message(Command("reset"))
@router.message(Command("forget"))
async def reset_command(message: Message):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "DELETE FROM messages WHERE user_id = ?",
            (message.from_user.id,)
        )
        await db.commit()

    await message.answer("История очищена.")

@router.message()
async def chat(message: Message):
    if not message.text:
        return

    user_id = message.from_user.id
    style, length, memory = await get_settings(user_id)

    history = await get_history(user_id) if memory else []

    instructions = (
        f"Общайся в стиле: {style}. "
        f"Длина ответа: {length}. "
        "Отвечай естественно и понятно."
    )

    messages = [
        {"role": "system", "content": instructions},
        *history,
        {"role": "user", "content": message.text}
    ]

    try:
        response = await ai.chat.completions.create(
            model=MODEL,
            messages=messages
        )

        answer = response.choices[0].message.content or "Нет ответа."

        if memory:
            await save_message(user_id, "user", message.text)
            await save_message(user_id, "assistant", answer)

        await message.answer(answer[:4000])

    except Exception as error:
        print("AI ERROR:", repr(error))
        await message.answer("Ошибка подключения к AI. Попробуй позже.")
        
async def on_startup_app(app):
    await init_db()

    await bot.set_webhook(
        url=f"https://{HOSTNAME}{WEBHOOK_PATH}",
        secret_token=WEBHOOK_SECRET,
        allowed_updates=dp.resolve_used_update_types(),
    )

def main():
    app = web.Application()

    webhook_handler = SimpleRequestHandler(
        dispatcher=dp,
        bot=bot,
        secret_token=WEBHOOK_SECRET,
    )

    webhook_handler.register(app, path=WEBHOOK_PATH)
    setup_application(app, dp, bot=bot)

    app.on_startup.append(on_startup_app)

    web.run_app(app, host="0.0.0.0", port=PORT)

if __name__ == "__main__":
    main()
