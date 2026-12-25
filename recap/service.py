"""Ссылка на игрока -> готовые картинки."""
import asyncio
import re
import unicodedata
from dataclasses import dataclass, replace
from datetime import date

from . import ru, stats, story
from .nicks import Nicks
from .opendota import OpenDota
from .render import Renderer

FIRST_YEAR = 2012


class RecapError(Exception):
    """Текст ошибки показывается человеку."""


@dataclass
class Recap:
    images: list[tuple[str, bytes]]
    caption: str


def default_year(today: date) -> int:
    """В январе и феврале подводим итоги прошлого года."""
    return today.year - (today.month <= 2)


def clean_nick(name: str | None, account: int) -> str:
    """Убираем управляющие символы, развороты текста и горы диакритики."""
    out, marks = [], 0
    for ch in unicodedata.normalize("NFC", name or ""):
        cat = unicodedata.category(ch)
        marks = marks + 1 if cat[0] == "M" else 0
        if cat in ("Cc", "Cf", "Cs", "Co", "Cn") or marks > 1:
            continue
        out.append(ch)
    text = re.sub(r"\s+", " ", "".join(out)).strip()
    return text[:32] or f"Игрок {account}"


class Service:
    def __init__(self, api: OpenDota, renderer: Renderer, promo: story.Promo | None = None, nicks: Nicks | None = None):
        self.api, self.renderer, self.promo, self.nicks = api, renderer, promo, nicks
        self._running: dict[tuple, asyncio.Task] = {}

    async def recap(self, account: int, year: int, tz: int) -> Recap:
        """Одинаковые одновременные запросы считаем один раз."""
        key = (account, year, tz)
        task = self._running.get(key)
        if not task:
            task = self._running[key] = asyncio.create_task(self._make(*key))
            task.add_done_callback(lambda _: self._running.pop(key, None))
        return await asyncio.shield(task)

    async def _make(self, account: int, year: int, tz: int) -> Recap:
        since = date(year - 1, 1, 1)
        profile = await self.api.profile(account)
        raw = await self.api.matches(account, since)
        if not raw:
            if not profile or not profile.get("personaname"):
                raise RecapError("Не нахожу такого игрока. Проверь ссылку.")
            await self.api.refresh(account)
            raise RecapError(
                "У этого профиля не видно матчей. Скорее всего, закрыта история.\n\n"
                "Как открыть: Dota 2 → Настройки → Сообщество → «Общедоступная история матчей» (Expose Public Match Data). "
                "Обновление профиля я уже запустил, попробуй ещё раз через несколько минут.")
        heroes, items = await self.api.constants()
        names = {a: clean_nick(n, a) for a, n in (await self.api.names(account, since)).items()}
        nick = clean_nick((profile or {}).get("personaname"), account)
        y = stats.build(account, nick, year, raw, names, tz, date.today())
        if len(y.ms) < story.MIN_GAMES:
            raise RecapError(f"За {year} год у {nick} видно только {ru.games(len(y.ms))}, а для рекапа нужно хотя бы {story.MIN_GAMES}."
                             if y.ms else f"За {year} год у {nick} не видно ни одной катки.")
        promo = self.promo
        if promo and self.nicks:
            promo = replace(promo, nicks=self.nicks.pick(f"{account}:{year}:{date.today()}"))
        slides = story.write(y, heroes, items, promo)
        images = await self.renderer.render(slides)
        return Recap([(f"{i:02}-{s.name}.jpg", img) for i, (s, img) in enumerate(zip(slides, images), 1)],
                     f"{nick}, {year}: {ru.games(y.total.n)}, винрейт {ru.pct(y.total.wr)}")
