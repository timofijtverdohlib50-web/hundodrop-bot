import asyncio
import os
import random
import sqlite3
import time

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)

TOKEN = os.getenv("BOT_TOKEN", "9117017278:AAFZGkOSx3MxOiXjA_OSNgrpie7bIyZvwWo")
ADMIN_ID = int(os.getenv("ADMIN_ID", "7013697907"))

bot = Bot(TOKEN)
dp = Dispatcher()

conn = sqlite3.connect("bot.db", check_same_thread=False)
cur = conn.cursor()
cur.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    balance INTEGER DEFAULT 0,
    last_bonus INTEGER DEFAULT 0,
    games_played INTEGER DEFAULT 0
)
""")
cur.execute("""
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    amount INTEGER,
    charge_id TEXT
)
""")
cur.execute("""
CREATE TABLE IF NOT EXISTS withdrawals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    amount INTEGER,
    status TEXT DEFAULT 'pending'
)
""")
conn.commit()


def ensure_user(user_id: int):
    cur.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    conn.commit()


def get_balance(user_id: int) -> int:
    ensure_user(user_id)
    cur.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    return cur.fetchone()[0]


def add_balance(user_id: int, delta: int) -> int:
    bal = max(0, get_balance(user_id) + delta)
    cur.execute("UPDATE users SET balance = ? WHERE user_id = ?", (bal, user_id))
    conn.commit()
    return bal


def inc_games(user_id: int):
    ensure_user(user_id)
    cur.execute("UPDATE users SET games_played = games_played + 1 WHERE user_id = ?", (user_id,))
    conn.commit()


class Form(StatesGroup):
    waiting_deposit = State()
    waiting_withdraw = State()
    waiting_rps = State()
    waiting_guess = State()


def menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎮 Ігри", callback_data="games_menu")],
            [
                InlineKeyboardButton(text="➕ Внести", callback_data="dep"),
                InlineKeyboardButton(text="➖ Вивести (10–100)", callback_data="wd"),
            ],
            [
                InlineKeyboardButton(text="🎁 Бонус", callback_data="bonus"),
                InlineKeyboardButton(text="📊 Профіль", callback_data="profile"),
            ],
            [InlineKeyboardButton(text="🏆 Топ", callback_data="top")],
        ]
    )


def games_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎲 Кубик (10 → 18)", callback_data="g_dice")],
            [InlineKeyboardButton(text="🎰 Слоти (15 → 35)", callback_data="g_slots")],
            [InlineKeyboardButton(text="🪙 Монетка (10 → 19)", callback_data="g_coin")],
            [InlineKeyboardButton(text="✊ КНБ (10 → 20)", callback_data="g_rps")],
            [InlineKeyboardButton(text="🔢 Вгадай 1–5 (10 → 40)", callback_data="g_guess")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_menu")],
        ]
    )


@dp.message(CommandStart())
async def start(m: Message):
    bal = get_balance(m.from_user.id)
    await m.answer(f"Баланс: {bal} ⭐", reply_markup=menu_kb())


@dp.callback_query(F.data == "back_menu")
async def back_menu(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.edit_text(f"Баланс: {get_balance(c.from_user.id)} ⭐", reply_markup=menu_kb())


@dp.callback_query(F.data == "games_menu")
async def games_menu(c: CallbackQuery):
    await c.message.edit_text("Обери гру:", reply_markup=games_kb())


@dp.callback_query(F.data == "profile")
async def profile(c: CallbackQuery):
    uid = c.from_user.id
    bal = get_balance(uid)
    cur.execute("SELECT games_played FROM users WHERE user_id = ?", (uid,))
    games = cur.fetchone()[0]
    await c.message.edit_text(f"ID: {uid}\nБаланс: {bal} ⭐\nІгор зіграно: {games}", reply_markup=menu_kb())


@dp.callback_query(F.data == "top")
async def top_cmd(c: CallbackQuery):
    cur.execute("SELECT user_id, balance FROM users ORDER BY balance DESC LIMIT 5")
    rows = cur.fetchall()
    lines = [f"{i+1}. {uid} — {bal} ⭐" for i, (uid, bal) in enumerate(rows)]
    await c.message.edit_text("🏆 Топ гравців:\n" + ("\n".join(lines) or "Порожньо"), reply_markup=menu_kb())


@dp.callback_query(F.data == "bonus")
async def bonus(c: CallbackQuery):
    uid = c.from_user.id
    ensure_user(uid)
    now = int(time.time())
    cur.execute("SELECT last_bonus FROM users WHERE user_id = ?", (uid,))
    last = cur.fetchone()[0]
    if now - last < 86400:
        left = (86400 - (now - last)) // 3600
        await c.answer(f"Бонус буде через ~{left} год", show_alert=True)
        return
    cur.execute("UPDATE users SET last_bonus = ? WHERE user_id = ?", (now, uid))
    conn.commit()
    bal = add_balance(uid, 15)
    await c.message.edit_text(f"🎁 Отримано +15 ⭐! Баланс: {bal} ⭐", reply_markup=menu_kb())


@dp.callback_query(F.data == "g_dice")
async def g_dice(c: CallbackQuery):
    uid = c.from_user.id
    if get_balance(uid) < 10:
        await c.answer("Треба 10 ⭐", show_alert=True)
        return
    add_balance(uid, -10)
    inc_games(uid)
    roll = random.randint(1, 6)
    if roll >= 5:
        bal = add_balance(uid, 18)
        msg = f"🎲 Випало {roll}! Виграш +18 ⭐"
    else:
        bal = get_balance(uid)
        msg = f"🎲 Випало {roll}. Програш -10 ⭐"
    await c.message.edit_text(f"{msg}\nБаланс: {bal} ⭐", reply_markup=games_kb())


@dp.callback_query(F.data == "g_slots")
async def g_slots(c: CallbackQuery):
    uid = c.from_user.id
    if get_balance(uid) < 15:
        await c.answer("Треба 15 ⭐", show_alert=True)
        return
    add_balance(uid, -15)
    inc_games(uid)
    syms = ["🍒", "🍋", "💎", "7️⃣"]
    res = [random.choice(syms) for _ in range(3)]
    if len(set(res)) == 1:
        bal = add_balance(uid, 35)
        msg = f"🎰 {' '.join(res)} — Джекпот +35 ⭐!"
    elif res.count("💎") >= 2:
        bal = add_balance(uid, 20)
        msg = f"🎰 {' '.join(res)} — +20 ⭐!"
    else:
        bal = get_balance(uid)
        msg = f"🎰 {' '.join(res)} — мимо (-15 ⭐)"
    await c.message.edit_text(f"{msg}\nБаланс: {bal} ⭐", reply_markup=games_kb())


@dp.callback_query(F.data == "g_coin")
async def g_coin(c: CallbackQuery):
    uid = c.from_user.id
    if get_balance(uid) < 10:
        await c.answer("Треба 10 ⭐", show_alert=True)
        return
    add_balance(uid, -10)
    inc_games(uid)
    if random.choice([True, False]):
        bal = add_balance(uid, 19)
        msg = "🪙 Орел! +19 ⭐"
    else:
        bal = get_balance(uid)
        msg = "🪙 Решка! -10 ⭐"
    await c.message.edit_text(f"{msg}\nБаланс: {bal} ⭐", reply_markup=games_kb())


@dp.callback_query(F.data == "g_rps")
async def g_rps(c: CallbackQuery, state: FSMContext):
    if get_balance(c.from_user.id) < 10:
        await c.answer("Треба 10 ⭐", show_alert=True)
        return
    await state.set_state(Form.waiting_rps)
    await c.message.answer("Напиши: камінь, ножиці або папір (ставка 10 ⭐):")


@dp.message(Form.waiting_rps)
async def rps_ans(m: Message, state: FSMContext):
    choice = (m.text or "").strip().lower()
    if choice not in {"камінь", "ножиці", "папір"}:
        await m.answer("Напиши: камінь, ножиці або папір.")
        return
    uid = m.from_user.id
    if get_balance(uid) < 10:
        await state.clear()
        await m.answer("Недостатньо зірок.", reply_markup=menu_kb())
        return
    await state.clear()
    add_balance(uid, -10)
    inc_games(uid)
    bot_c = random.choice(["камінь", "ножиці", "папір"])
    beats = {"камінь": "ножиці", "ножиці": "папір", "папір": "камінь"}
    if beats[choice] == bot_c:
        bal = add_balance(uid, 20)
        res = f"Ти: {choice}, бот: {bot_c}. Перемога +20 ⭐!"
    elif choice == bot_c:
        bal = add_balance(uid, 10)
        res = f"Ти: {choice}, бот: {bot_c}. Нічия, повернено 10 ⭐."
    else:
        bal = get_balance(uid)
        res = f"Ти: {choice}, бот: {bot_c}. Програш -10 ⭐."
    await m.answer(f"{res}\nБаланс: {bal} ⭐", reply_markup=menu_kb())


@dp.callback_query(F.data == "g_guess")
async def g_guess(c: CallbackQuery, state: FSMContext):
    if get_balance(c.from_user.id) < 10:
        await c.answer("Треба 10 ⭐", show_alert=True)
        return
    await state.set_state(Form.waiting_guess)
    await c.message.answer("Вгадай число від 1 до 5 (ставка 10 ⭐):")


@dp.message(Form.waiting_guess)
async def guess_ans(m: Message, state: FSMContext):
    if not m.text or not m.text.isdigit() or not (1 <= int(m.text) <= 5):
        await m.answer("Введи число від 1 до 5.")
        return
    uid = m.from_user.id
    if get_balance(uid) < 10:
        await state.clear()
        await m.answer("Недостатньо зірок.", reply_markup=menu_kb())
        return
    await state.clear()
    add_balance(uid, -10)
    inc_games(uid)
    target = random.randint(1, 5)
    if int(m.text) == target:
        bal = add_balance(uid, 40)
        res = f"Вгадав ({target})! +40 ⭐!"
    else:
        bal = get_balance(uid)
        res = f"Було {target}. Мимо (-10 ⭐)."
    await m.answer(f"{res}\nБаланс: {bal} ⭐", reply_markup=menu_kb())


@dp.callback_query(F.data == "dep")
async def dep_start(c: CallbackQuery, state: FSMContext):
    await state.set_state(Form.waiting_deposit)
    await c.message.answer("Введи суму внесення (10–1000 ⭐):")


@dp.message(Form.waiting_deposit)
async def dep_amount(m: Message, state: FSMContext):
    if not m.text or not m.text.isdigit():
        await m.answer("Введи число.")
        return
    amt = int(m.text)
    if not (10 <= amt <= 1000):
        await m.answer("Допустимо 10–1000 ⭐.")
        return
    await state.clear()
    await m.answer_invoice(
        title="Поповнення балансу",
        description=f"+{amt} ⭐ у грі",
        payload=f"dep:{amt}",
        currency="XTR",
        prices=[LabeledPrice(label="Stars", amount=amt)],
    )


@dp.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    await q.answer(ok=True)


@dp.message(F.successful_payment)
async def paid(m: Message):
    amt = m.successful_payment.total_amount
    charge_id = m.successful_payment.telegram_payment_charge_id
    uid = m.from_user.id
    bal = add_balance(uid, amt)
    cur.execute(
        "INSERT INTO payments (user_id, amount, charge_id) VALUES (?, ?, ?)",
        (uid, amt, charge_id),
    )
    conn.commit()
    if ADMIN_ID:
        await bot.send_message(
            ADMIN_ID,
            f"⭐ Поповнення: user={uid}, +{amt} ⭐ (на балансі бота)\nID: {charge_id}",
        )
    await m.answer(f"Зараховано +{amt} ⭐. Баланс: {bal} ⭐", reply_markup=menu_kb())


@dp.message(Command("refund"))
async def refund_cmd(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = m.text.split(maxsplit=1)
    if len(parts) < 2:
        await m.answer("Формат: /refund <charge_id>")
        return
    charge_id = parts[1].strip()
    cur.execute("SELECT user_id, amount FROM payments WHERE charge_id = ?", (charge_id,))
    row = cur.fetchone()
    if not row:
        await m.answer("Платіж не знайдено в базі.")
        return
    uid, amt = row
    ok = await bot.refund_star_payment(user_id=uid, telegram_payment_charge_id=charge_id)
    if ok:
        add_balance(uid, -amt)
    await m.answer("Повернуто" if ok else "Не вдалося")


@dp.callback_query(F.data == "wd")
async def wd_start(c: CallbackQuery, state: FSMContext):
    await state.set_state(Form.waiting_withdraw)
    await c.message.answer("Введи суму виводу (10–100 ⭐):")


@dp.message(Form.waiting_withdraw)
async def wd_amount(m: Message, state: FSMContext):
    if not m.text or not m.text.isdigit():
        await m.answer("Введи число.")
        return
    amt = int(m.text)
    uid = m.from_user.id
    if not (10 <= amt <= 100):
        await m.answer("Допустимо 10–100 ⭐.")
        return
    if get_balance(uid) < amt:
        await m.answer("Недостатньо зірок.")
        return
    await state.clear()
    bal = add_balance(uid, -amt)
    cur.execute(
        "INSERT INTO withdrawals (user_id, amount, status) VALUES (?, ?, 'pending')",
        (uid, amt),
    )
    wid = cur.lastrowid
    conn.commit()
    if ADMIN_ID:
        await bot.send_message(
            ADMIN_ID,
            f"Заявка #{wid} на вивід: user={uid}, {amt} ⭐\nПідтвердити: /approve {wid}\nВідхилити: /reject {wid}",
        )
    await m.answer(f"Заявку #{wid} на {amt} ⭐ створено. Баланс: {bal} ⭐", reply_markup=menu_kb())


@dp.message(Command("approve"))
async def approve_wd(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = m.text.split()
    if len(parts) < 2 or not parts[1].isdigit():
        await m.answer("Формат: /approve <id>")
        return
    wid = int(parts[1])
    cur.execute("SELECT user_id, amount, status FROM withdrawals WHERE id = ?", (wid,))
    row = cur.fetchone()
    if not row or row[2] != "pending":
        await m.answer("Заявку не знайдено або вже оброблено.")
        return
    cur.execute("UPDATE withdrawals SET status = 'approved' WHERE id = ?", (wid,))
    conn.commit()
    await bot.send_message(row[0], f"✅ Заявку #{wid} на {row[1]} ⭐ схвалено.")
    await m.answer(f"Схвалено #{wid}")


@dp.message(Command("reject"))
async def reject_wd(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = m.text.split()
    if len(parts) < 2 or not parts[1].isdigit():
        await m.answer("Формат: /reject <id>")
        return
    wid = int(parts[1])
    cur.execute("SELECT user_id, amount, status FROM withdrawals WHERE id = ?", (wid,))
    row = cur.fetchone()
    if not row or row[2] != "pending":
        await m.answer("Заявку не знайдено або вже оброблено.")
        return
    cur.execute("UPDATE withdrawals SET status = 'rejected' WHERE id = ?", (wid,))
    conn.commit()
    bal = add_balance(row[0], row[1])
    await bot.send_message(row[0], f"❌ Заявку #{wid} відхилено, повернуто {row[1]} ⭐. Баланс: {bal} ⭐")
    await m.answer(f"Відхилено #{wid}")


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
