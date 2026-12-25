"""Что уходит друзьям: картинка, приписка с именем бота и кнопка."""
from urllib.parse import quote

from aiogram.types import InlineKeyboardButton as Button, InlineKeyboardMarkup as Keyboard, InlineQueryResultCachedPhoto, InlineQueryResultPhoto

from .cards import Card


def call(bot: str) -> str:
    return f"Сделай свой рекап в @{bot}"


def caption(card: Card, bot: str) -> str:
    return f"{card.caption}\n\n{call(bot)}"


def link(bot: str) -> str:
    """Запасной способ, если у бота выключен inline-режим: уходит ссылка без картинки."""
    return f"https://t.me/share/url?url={quote(f'https://t.me/{bot}', safe='')}&text={quote('Рекап года в Dota 2. ' + call(bot))}"


def result(card: Card, i: int, bot: str, site: str) -> InlineQueryResultCachedPhoto | InlineQueryResultPhoto | None:
    common = dict(id=f"{card.token}-{i}", caption=caption(card, bot),
                  reply_markup=Keyboard(inline_keyboard=[[Button(text="Сделать свой рекап", url=f"https://t.me/{bot}")]]))
    if card.photos[i]:
        return InlineQueryResultCachedPhoto(photo_file_id=card.photos[i], **common)
    if site and card.path(i).exists():
        url = f"{site}/i/{card.token}/{i + 1}.jpg"
        return InlineQueryResultPhoto(photo_url=url, thumbnail_url=url, photo_width=1080, photo_height=1920, **common)
    return None
