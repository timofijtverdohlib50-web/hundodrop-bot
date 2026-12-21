import asyncio
import os

from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo

BOT_TOKEN = os.environ["9117017278:AAFZGkOSx3MxOiXjA_OSNgrpie7bIyZvwWo"]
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


@dp.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(
        "Открой сайт, чтобы играть и забирать бонусы:",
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
