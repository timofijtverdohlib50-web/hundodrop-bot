import asyncio
import os

from aiogram import Bot, Dispatcher
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
    WebAppInfo,
)

BOT_TOKEN = os.environ["BOT_TOKEN"]
WEBAPP_URL = os.environ.get(
    "WEBAPP_URL",
    "https://timofijtverdohlib50-web.github.io/hundodrop-bot/",
)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


def web_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎮 Открыть HUNDO DROP", web_app=WebAppInfo(url=WEBAPP_URL))]
        ]
    )


async def send_stars_invoice(message: Message, stars: int) -> None:
    amount = max(1, min(stars, 2500))
    await message.answer_invoice(
        title="Пополнение баланса HUNDO DROP",
        description=f"Взнос {amount} ⭐ на бота",
        payload=f"deposit:{amount}",
        currency="XTR",
        prices=[LabeledPrice(label=f"{amount} ⭐", amount=amount)],
    )


@dp.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject) -> None:
    args = (command.args or "").strip()
    if args.startswith("dep_"):
        try:
            stars = int(args.split("_", 1)[1])
            await send_stars_invoice(message, stars)
            return
        except ValueError:
            pass

    await message.answer(
        "Открой сайт, чтобы играть и забирать бонусы:",
        reply_markup=web_keyboard(),
    )


@dp.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery) -> None:
    await query.answer(ok=True)


@dp.message(lambda m: m.successful_payment is not None)
async def on_paid(message: Message) -> None:
    payment = message.successful_payment
    await message.answer(
        f"Оплата {payment.total_amount} ⭐ получена ботом.",
        reply_markup=web_keyboard(),
    )


@dp.message()
async def fallback(message: Message) -> None:
    await message.answer(
        "Вся игра на сайте. Нажми кнопку ниже:",
        reply_markup=web_keyboard(),
    )


async def main() -> None:
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
