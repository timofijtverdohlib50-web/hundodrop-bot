import asyncio
import os
import random
import sqlite3
from datetime import datetime, timedelta

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup

BOT_TOKEN = os.environ["9117017278:AAFZGkOSx3MxOiXjA_OSNgrpie7bIyZvwWo"]
ADMIN_ID = int(os.environ.get("ADMIN_ID", "7013697907"))
DB_PATH = os.environ.get("DB_PATH", "bot.db")

MIN_BET = 1
WIN_CHANCE = 0.20
PAYOUT_MULT = 1.8
BONUS_MIN = 1
BONUS_MAX = 5
WITHDRAW_GIFT_STARS = 91


class AdStates(StatesGroup):
    waiting_text = State()
    waiting_stars = State()


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            balance INTEGER NOT NULL DEFAULT 0,
            games_played INTEGER NOT NULL DEFAULT 0,
            last_bonus TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            stars INTEGER NOT NULL,
            text TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS withdrawals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            stars INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL
        )
        """
    )
    cols = {row[1] for row in conn.execute("PRAGMA table_info(users)")}
    if "games_played" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN games_played INTEGER NOT NULL DEFAULT 0")
    if "last_bonus" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN last_bonus TEXT")
    conn.commit()
    return conn


def ensure_user(user_id: int) -> None:
    conn = get_db()
    conn.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, 0)", (user_id,))
    conn.commit()
    conn.close()


def roll_game(bet: int) -> tuple[bool, int]:
    if bet < MIN_BET:
        bet = MIN_BET
    if random.random() < WIN_CHANCE:
        payout = max(1, int(bet * PAYOUT_MULT))
        return True, payout - bet
    return False, -bet


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎲 Играть (1 ⭐)"), KeyboardButton(text="🎁 Бонус 1-5 ⭐")],
            [KeyboardButton(text="👤 Профиль"), KeyboardButton(text="📣 Заказать рекламу")],
            [KeyboardButton(text=f"💸 Вывод (подарок {WITHDRAW_GIFT_STARS} ⭐)")],
        ],
        resize_keyboard=True,
    )


bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


@dp.message(CommandStart())
async def cmd_start(message: Message) -> None:
    ensure_user(message.from_user.id)
    await message.answer("Бот запущен в облаке. Выбирай действие:", reply_markup=main_menu())


@dp.message(F.text == "👤 Профиль")
async def profile(message: Message) -> None:
    uid = message.from_user.id
    ensure_user(uid)
    conn = get_db()
    balance, games_played, last_bonus = conn.execute(
        "SELECT balance, games_played, last_bonus FROM users WHERE user_id = ?",
        (uid,),
    ).fetchone()
    conn.close()
    await message.answer(
        f"ID: {uid}\nБаланс: {balance} ⭐\nИгр сыграно: {games_played}\nПоследний бонус: {last_bonus or 'ещё не брал'}"
    )


@dp.message(F.text == "🎁 Бонус 1-5 ⭐")
async def bonus(message: Message) -> None:
    uid = message.from_user.id
    ensure_user(uid)
    now = datetime.utcnow()
    conn = get_db()
    row = conn.execute("SELECT last_bonus FROM users WHERE user_id = ?", (uid,)).fetchone()
    if row and row[0] and now - datetime.fromisoformat(row[0]) < timedelta(hours=24):
        conn.close()
        await message.answer("Бонус уже получен. Попробуй через 24 часа.")
        return
    reward = random.randint(BONUS_MIN, BONUS_MAX)
    conn.execute(
        "UPDATE users SET balance = balance + ?, last_bonus = ? WHERE user_id = ?",
        (reward, now.isoformat(), uid),
    )
    conn.commit()
    conn.close()
    await message.answer(f"Ты получил бонус: +{reward} ⭐")


@dp.message(F.text == "🎲 Играть (1 ⭐)")
async def play_game(message: Message) -> None:
    uid = message.from_user.id
    ensure_user(uid)
    conn = get_db()
    balance = conn.execute("SELECT balance FROM users WHERE user_id = ?", (uid,)).fetchone()[0]
    if balance < MIN_BET:
        conn.close()
        await message.answer(f"Недостаточно звёзд. Минимальная ставка: {MIN_BET} ⭐")
        return

    won, delta = roll_game(MIN_BET)
    conn.execute(
        "UPDATE users SET balance = balance + ?, games_played = games_played + 1 WHERE user_id = ?",
        (delta, uid),
    )
    conn.commit()
    new_balance = conn.execute("SELECT balance FROM users WHERE user_id = ?", (uid,)).fetchone()[0]
    conn.close()

    if won:
        await message.answer(f"Победа! +{delta} ⭐ (баланс: {new_balance} ⭐)")
    else:
        await message.answer(f"Мимо. {delta} ⭐ (баланс: {new_balance} ⭐)")


@dp.message(F.text.startswith("💸 Вывод (подарок "))
async def withdraw_gift(message: Message) -> None:
    uid = message.from_user.id
    ensure_user(uid)
    conn = get_db()
    balance = conn.execute("SELECT balance FROM users WHERE user_id = ?", (uid,)).fetchone()[0]
    if balance < WITHDRAW_GIFT_STARS:
        conn.close()
        await message.answer(f"Нужно минимум {WITHDRAW_GIFT_STARS} ⭐. У тебя: {balance} ⭐")
        return

    now_str = datetime.utcnow().isoformat()
    conn.execute(
        "UPDATE users SET balance = balance - ? WHERE user_id = ?",
        (WITHDRAW_GIFT_STARS, uid),
    )
    cur = conn.execute(
        "INSERT INTO withdrawals (user_id, stars, created_at) VALUES (?, ?, ?)",
        (uid, WITHDRAW_GIFT_STARS, now_str),
    )
    req_id = cur.lastrowid
    conn.commit()
    conn.close()

    username = f"@{message.from_user.username}" if message.from_user.username else "без username"
    await bot.send_message(
        ADMIN_ID,
        f"🎁 Заявка на вывод #{req_id}\nОтправить подарок за {WITHDRAW_GIFT_STARS} ⭐\nПользователь: {uid} ({username})",
    )
    await message.answer(f"Заявка #{req_id} создана. Админу отправлен запрос на подарок за {WITHDRAW_GIFT_STARS} ⭐.")


@dp.message(F.text == "📣 Заказать рекламу")
async def ad_start(message: Message, state: FSMContext) -> None:
    await state.set_state(AdStates.waiting_text)
    await message.answer("Отправь текст объявления и ссылку для рекламы:")


@dp.message(AdStates.waiting_text)
async def ad_text(message: Message, state: FSMContext) -> None:
    await state.update_data(ad_text=message.text)
    await state.set_state(AdStates.waiting_stars)
    await message.answer("Сколько ⭐ готов отдать за размещение (числом)?")


@dp.message(AdStates.waiting_stars)
async def ad_stars(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.isdigit() or int(message.text) <= 0:
        await message.answer("Введи положительное число звёзд, например: 25")
        return
    stars = int(message.text)
    data = await state.get_data()
    text = data["ad_text"]
    await state.clear()

    conn = get_db()
    cur = conn.execute(
        "INSERT INTO ads (user_id, stars, text) VALUES (?, ?, ?)",
        (message.from_user.id, stars, text),
    )
    ad_id = cur.lastrowid
    conn.commit()
    conn.close()

    await bot.send_message(
        ADMIN_ID,
        f"📣 Заявка на рекламу #{ad_id}\nОт: {message.from_user.id}\nПредлагает: {stars} ⭐\n\n{text}",
    )
    await message.answer(f"Заявка #{ad_id} отправлена админу. Договоримся в переписке.")


async def main() -> None:
    get_db()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
import asyncio
import os
import random
import sqlite3
from datetime import datetime, timedelta

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup

BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ.get("ADMIN_ID", "7013697907"))
DB_PATH = os.environ.get("DB_PATH", "bot.db")

MIN_BET = 1
WIN_CHANCE = 0.20
PAYOUT_MULT = 1.8
BONUS_MIN = 1
BONUS_MAX = 5
WITHDRAW_GIFT_STARS = 91


class AdStates(StatesGroup):
    waiting_text = State()
    waiting_stars = State()


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            balance INTEGER NOT NULL DEFAULT 0,
            games_played INTEGER NOT NULL DEFAULT 0,
            last_bonus TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            stars INTEGER NOT NULL,
            text TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS withdrawals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            stars INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL
        )
        """
    )
    cols = {row[1] for row in conn.execute("PRAGMA table_info(users)")}
    if "games_played" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN games_played INTEGER NOT NULL DEFAULT 0")
    if "last_bonus" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN last_bonus TEXT")
    conn.commit()
    return conn


def ensure_user(user_id: int) -> None:
    conn = get_db()
    conn.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, 0)", (user_id,))
    conn.commit()
    conn.close()


def roll_game(bet: int) -> tuple[bool, int]:
    if bet < MIN_BET:
        bet = MIN_BET
    if random.random() < WIN_CHANCE:
        payout = max(1, int(bet * PAYOUT_MULT))
        return True, payout - bet
    return False, -bet


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎲 Играть (1 ⭐)"), KeyboardButton(text="🎁 Бонус 1-5 ⭐")],
            [KeyboardButton(text="👤 Профиль"), KeyboardButton(text="📣 Заказать рекламу")],
            [KeyboardButton(text=f"💸 Вывод (подарок {WITHDRAW_GIFT_STARS} ⭐)")],
        ],
        resize_keyboard=True,
    )


bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


@dp.message(CommandStart())
async def cmd_start(message: Message) -> None:
    ensure_user(message.from_user.id)
    await message.answer("Бот запущен в облаке. Выбирай действие:", reply_markup=main_menu())


@dp.message(F.text == "👤 Профиль")
async def profile(message: Message) -> None:
    uid = message.from_user.id
    ensure_user(uid)
    conn = get_db()
    balance, games_played, last_bonus = conn.execute(
        "SELECT balance, games_played, last_bonus FROM users WHERE user_id = ?",
        (uid,),
    ).fetchone()
    conn.close()
    await message.answer(
        f"ID: {uid}\nБаланс: {balance} ⭐\nИгр сыграно: {games_played}\nПоследний бонус: {last_bonus or 'ещё не брал'}"
    )


@dp.message(F.text == "🎁 Бонус 1-5 ⭐")
async def bonus(message: Message) -> None:
    uid = message.from_user.id
    ensure_user(uid)
    now = datetime.utcnow()
    conn = get_db()
    row = conn.execute("SELECT last_bonus FROM users WHERE user_id = ?", (uid,)).fetchone()
    if row and row[0] and now - datetime.fromisoformat(row[0]) < timedelta(hours=24):
        conn.close()
        await message.answer("Бонус уже получен. Попробуй через 24 часа.")
        return
    reward = random.randint(BONUS_MIN, BONUS_MAX)
    conn.execute(
        "UPDATE users SET balance = balance + ?, last_bonus = ? WHERE user_id = ?",
        (reward, now.isoformat(), uid),
    )
    conn.commit()
    conn.close()
    await message.answer(f"Ты получил бонус: +{reward} ⭐")


@dp.message(F.text == "🎲 Играть (1 ⭐)")
async def play_game(message: Message) -> None:
    uid = message.from_user.id
    ensure_user(uid)
    conn = get_db()
    balance = conn.execute("SELECT balance FROM users WHERE user_id = ?", (uid,)).fetchone()[0]
    if balance < MIN_BET:
        conn.close()
        await message.answer(f"Недостаточно звёзд. Минимальная ставка: {MIN_BET} ⭐")
        return

    won, delta = roll_game(MIN_BET)
    conn.execute(
        "UPDATE users SET balance = balance + ?, games_played = games_played + 1 WHERE user_id = ?",
        (delta, uid),
    )
    conn.commit()
    new_balance = conn.execute("SELECT balance FROM users WHERE user_id = ?", (uid,)).fetchone()[0]
    conn.close()

    if won:
        await message.answer(f"Победа! +{delta} ⭐ (баланс: {new_balance} ⭐)")
    else:
        await message.answer(f"Мимо. {delta} ⭐ (баланс: {new_balance} ⭐)")


@dp.message(F.text.startswith("💸 Вывод (подарок "))
async def withdraw_gift(message: Message) -> None:
    uid = message.from_user.id
    ensure_user(uid)
    conn = get_db()
    balance = conn.execute("SELECT balance FROM users WHERE user_id = ?", (uid,)).fetchone()[0]
    if balance < WITHDRAW_GIFT_STARS:
        conn.close()
        await message.answer(f"Нужно минимум {WITHDRAW_GIFT_STARS} ⭐. У тебя: {balance} ⭐")
        return

    now_str = datetime.utcnow().isoformat()
    conn.execute(
        "UPDATE users SET balance = balance - ? WHERE user_id = ?",
        (WITHDRAW_GIFT_STARS, uid),
    )
    cur = conn.execute(
        "INSERT INTO withdrawals (user_id, stars, created_at) VALUES (?, ?, ?)",
        (uid, WITHDRAW_GIFT_STARS, now_str),
    )
    req_id = cur.lastrowid
    conn.commit()
    conn.close()

    username = f"@{message.from_user.username}" if message.from_user.username else "без username"
    await bot.send_message(
        ADMIN_ID,
        f"🎁 Заявка на вывод #{req_id}\nОтправить подарок за {WITHDRAW_GIFT_STARS} ⭐\nПользователь: {uid} ({username})",
    )
    await message.answer(f"Заявка #{req_id} создана. Админу отправлен запрос на подарок за {WITHDRAW_GIFT_STARS} ⭐.")


@dp.message(F.text == "📣 Заказать рекламу")
async def ad_start(message: Message, state: FSMContext) -> None:
    await state.set_state(AdStates.waiting_text)
    await message.answer("Отправь текст объявления и ссылку для рекламы:")


@dp.message(AdStates.waiting_text)
async def ad_text(message: Message, state: FSMContext) -> None:
    await state.update_data(ad_text=message.text)
    await state.set_state(AdStates.waiting_stars)
    await message.answer("Сколько ⭐ готов отдать за размещение (числом)?")


@dp.message(AdStates.waiting_stars)
async def ad_stars(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.isdigit() or int(message.text) <= 0:
        await message.answer("Введи положительное число звёзд, например: 25")
        return
    stars = int(message.text)
    data = await state.get_data()
    text = data["ad_text"]
    await state.clear()

    conn = get_db()
    cur = conn.execute(
        "INSERT INTO ads (user_id, stars, text) VALUES (?, ?, ?)",
        (message.from_user.id, stars, text),
    )
    ad_id = cur.lastrowid
    conn.commit()
    conn.close()

    await bot.send_message(
        ADMIN_ID,
        f"📣 Заявка на рекламу #{ad_id}\nОт: {message.from_user.id}\nПредлагает: {stars} ⭐\n\n{text}",
    )
    await message.answer(f"Заявка #{ad_id} отправлена админу. Договоримся в переписке.")


async def main() -> None:
    get_db()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
