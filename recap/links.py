"""Достаём ID игрока из того, что прислал человек."""
import re

STEAM64 = 76561197960265728
_SITE = re.compile(r"(?:dotabuff\.com|opendota\.com|stratz\.com)/(?:[a-z-]+/)*players?/(\d{1,17})(?!\d)", re.I)
_STEAM = re.compile(r"steamcommunity\.com/profiles/(\d{17})(?!\d)", re.I)
_VANITY = re.compile(r"steamcommunity\.com/id/", re.I)
_YEAR = re.compile(r"(?<!\d)(20\d\d)(?!\d)")


class LinkError(ValueError):
    """Текст ошибки показывается человеку."""


def parse(text: str) -> tuple[int, int | None]:
    """Возвращает (account_id, год или None)."""
    text = text.strip()
    m = _SITE.search(text) or _STEAM.search(text)
    if m:
        raw, rest = m.group(1), text[: m.start()] + " " + text[m.end():]
    else:
        if _VANITY.search(text):
            raise LinkError("По такой ссылке Steam не видно ID. Пришли ссылку на профиль в Dotabuff или OpenDota.")
        words = text.split()
        if not words or not re.fullmatch(r"\d{5,17}", words[0]):
            raise LinkError("Не вижу здесь профиля. Пришли ссылку вида https://www.dotabuff.com/players/123456789")
        raw, rest = words[0], " ".join(words[1:])
    account = int(raw)
    if account >= STEAM64:
        account -= STEAM64
    if not 0 < account < 2**32 - 1:
        raise LinkError("Такого ID игрока не бывает. Проверь ссылку.")
    year = _YEAR.search(rest)
    return account, int(year.group(1)) if year else None
