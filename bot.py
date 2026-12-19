mport asyncio
import logging
import os

import aiosqlite
from dotenv import load_dotenv
from openai import AsyncOpenAI

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message

# Загрузка настроек
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
MODEL = os.getenv("OPENAI_MODEL", "gpt-6-luna")

if not BOT_TOKEN or not OPENAI_API_KEY:
    raise RuntimeError("Не заполнены ключи в файле .env")

# Подключения
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
ai = AsyncOpenAI(api_key=OPENAI_API_KEY)

DB = "memory.db"

# Создание базы данных
async def init_db():
    async with aiosqlite.connect(DB) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                user_id INTEGER PRIMARY KEY,
                style TEXT DEFAULT 'дружелюбный',
                length TEXT DEFAULT 'средний',
                memory INTEGER DEFAULT 1
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                role TEXT,
                content TEXT
            )
        """)
        await db.commit()

async def get_settings(user_id):
    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "INSERT OR IGNORE INTO settings(user_id) VALUES(?)",
            (user_id,)
        )
        await db.commit()

        async with db.execute(
            "SELECT style, length, memory FROM settings WHERE user_id=?",
            (user_id,)
        ) as cursor:
            return await cursor.fetchone()

async def get_history(user_id):
    async with aiosqlite.connect(DB) as db:
        async with db.execute("""
            SELECT role, content FROM (
                SELECT id, role, content
                FROM history
                WHERE user_id=?
                ORDER BY id DESC
                LIMIT 20
            )
            ORDER BY id ASC
        """, (user_id,)) as cursor:
            return await cursor.fetchall()

async def save_message(user_id, role, content):
    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "INSERT INTO history(user_id, role, content) VALUES(?,?,?)",
            (user_id, role, content)
        )
        await db.commit()

# Старт
@dp.message(Command("start"))
async def start(message: Message):
    await get_settings(message.from_user.id)
    await message.answer(
        "Привет! Я твой ИИ-помощник 🤖\n\n"
        "Можешь задавать мне любые вопросы.\n\n"
        "Команды:\n"
        "/settings — настройки\n"
        "/style — изменить характер\n"
        "/length — длина ответов\n"
        "/memory — управление памятью\n"
        "/reset — очистить историю\n"
        "/help — помощь"
    )

# Помощь
@dp.message(Command("help"))
async def help_command(message: Message):
    await message.answer(
        "Как пользоваться ботом:\n\n"
        "/settings — посмотреть настройки\n"
        "/style friendly — дружелюбный стиль\n"
        "/style formal — официальный стиль\n"
        "/style funny — с юмором\n"
        "/length short — короткие ответы\n"
        "/length medium — средние ответы\n"
        "/length long — подробные ответы\n"
        "/memory on — включить память\n"
        "/memory off — отключить память\n"
        "/reset — очистить историю"
    )

# Просмотр настроек
@dp.message(Command("settings"))
async def settings(message: Message):
    style, length, memory = await get_settings(
        message.from_user.id
    )

    await message.answer(
        f"⚙️ Твои настройки:\n\n"
        f"Стиль: {style}\n"
        f"Длина ответов: {length}\n"
        f"Память: {'включена' if memory else 'выключена'}"
    )

# Изменение характера
@dp.message(Command("style"))
async def change_style(message: Message):
    parts = (message.text or "").split(maxsplit=1)

    styles = {
        "friendly": "дружелюбный",
        "formal": "официальный",
        "funny": "с юмором"
    }

    if len(parts) < 2 or


ts[1].lower() not in styles:
        await message.answer(
            "Выбери стиль:\n"
            "/style friendly\n"
            "/style formal\n"
            "/style funny"
        )
        return

    style = styles[parts[1].lower()]

    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "INSERT OR IGNORE INTO settings(user_id) VALUES(?)",
            (message.from_user.id,)
        )
        await db.execute(
            "UPDATE settings SET style=? WHERE user_id=?",
            (style, message.from_user.id)
        )
        await db.commit()

    await message.answer(f"Стиль изменён: {style}!")

# Изменение длины ответов
@dp.message(Command("length"))
async def change_length(message: Message):
    parts = (message.text or "").split(maxsplit=1)

    lengths = {
        "short": "короткий",
        "medium": "средний",
        "long": "подробный"
    }

    if len(parts) < 2 or parts[1].lower() not in lengths:
        await message.answer(
            "Выбери длину:\n"
            "/length short\n"
            "/length medium\n"
            "/length long"
        )
        return

    length = lengths[parts[1].lower()]

    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "INSERT OR IGNORE INTO settings(user_id) VALUES(?)",
            (message.from_user.id,)
        )
        await db.execute(
            "UPDATE settings SET length=? WHERE user_id=?",
            (length, message.from_user.id)
        )
        await db.commit()

    await message.answer(f"Длина ответов изменена: {length}!")

# Включение и выключение памяти
@dp.message(Command("memory"))
async def memory_command(message: Message):
    parts = (message.text or "").split(maxsplit=1)

    if len(parts) < 2 or parts[1].lower() not in ("on", "off"):
        await message.answer(
            "/memory on — включить память\n"
            "/memory off — отключить память"
        )
        return

    enabled = 1 if parts[1].lower() == "on" else 0

    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "INSERT OR IGNORE INTO settings(user_id) VALUES(?)",
            (message.from_user.id,)
        )
        await db.execute(
            "UPDATE settings SET memory=? WHERE user_id=?",
            (enabled, message.from_user.id)
        )
        await db.commit()

    await message.answer(
        "Память включена 🧠" if enabled
        else "Память выключена. Старую историю можно удалить командой /reset."
    )

# Очистка истории
@dp.message(Command("reset"))
async def reset(message: Message):
    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "DELETE FROM history WHERE user_id=?",
            (message.from_user.id,)
        )
        await db.commit()

    await message.answer("История диалога очищена!")

# Удаление истории и настроек
@dp.message(Command("forget"))
async def forget(message: Message):
    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "DELETE FROM history WHERE user_id=?",
            (message.from_user.id,)
        )
        await db.execute(
            "DELETE FROM settings WHERE user_id=?",
            (message.from_user.id,)
        )
        await db.commit()

    await message.answer(
        "История и настройки удалены. "
        "Настройки будут созданы заново при следующем сообщении."
    )

# Основной ИИ-чат
@dp.message(F.text)
async def chat(message: Message):
    user_id = message.from_user.id
    text = message.text.strip()

    if not text:
        return

    style, length, memory = await get_settings(user_id)

    instructions = (
        "Ты полезный ИИ-помощник в Telegram. "
        f"Стиль общения: {style}. "
        f"Длина ответов: {length}. "
        "Отвечай на языке пользователя. "
        "Не выдумывай факты. "
        "Используй понятное форматирование."
    )

    # Получаем историю, если память включена
    history = await get_history(user_id) if memory else []

    inputs = [
        {"role": role, "content": content}
        for role, content in history
    ]


inputs.append({
        "role": "user",
        "content": text
    })

    try:
        async with message.bot.session:
            pass

        await bot.send_chat_action(
            chat_id=message.chat.id,
            action="typing"
        )

        response = await ai.responses.create(
            model=MODEL,
            instructions=instructions,
            input=inputs,
            max_output_tokens=1500
        )

        answer = response.output_text

        if not answer:
            await message.answer("ИИ не вернул текстовый ответ.")
            return

        # Сохраняем переписку
        if memory:
            await save_message(user_id, "user", text)
            await save_message(user_id, "assistant", answer)

        # Telegram ограничивает длину одного сообщения
        for i in range(0, len(answer), 4000):
            await message.answer(answer[i:i + 4000])

    except Exception:
        logging.exception("Ошибка ИИ")
        await message.answer(
            "Не удалось получить ответ от ИИ. "
            "Проверь API-ключ и настройки модели."
        )

# Запуск
async def main():
    logging.basicConfig(level=logging.INFO)

    await init_db()

    print("Telegram AI запущен!")

    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main()) par