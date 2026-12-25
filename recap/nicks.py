"""Случайные ники для последнего слайда. Берём их с открытой страницы канала t.me/s/<канал>."""
import asyncio
import html
import logging
import random
import re

import aiohttp

log = logging.getLogger(__name__)
SITE = "https://t.me"
PAGES = 5                 # на странице около 20 постов
REFRESH = 6 * 3600        # как часто перечитываем канал
RETRY = 15 * 60           # если не открылся

SHORT, WIDE = 9, 16       # ширина двух верхних и двух нижних плашек, в размерах шрифта

# Показываем, пока канал не прочитан или не открывается.
SPARE = ("HuKo.B.Gelik", "LADA-BRABUS", r"K/\UEHT_6AHKA_TTPUKO/\OB", "6Pl0C-BCEX-MOGGYW,UU")

# Ники с этими корнями на картинку не попадают. Список можно менять: пиши обычными буквами, маленькими.
STOP = ("хуй", "хули", "хуе", "хуё", "хуя", "хую", "хер", "пизд", "ебат", "ебан", "ебал", "ебаш", "ебл", "ебу", "ебош", "еби", "ёб", "бляд", "блят",
        "муда", "манда", "пидор", "пидар", "педик", "гандон", "сперм", "залуп", "дроч", "насил", "изнас", "шлюх", "минет", "секс", "анал", "нигер",
        "гитлер", "наци", "суицид", "трах", "сосн", "соси", "кровосмеш", "хохл", "хохол",
        "fuck", "penis", "dick", "cock", "cunt", "pussy", "porn", "sex", "cum", "ejacul", "rape", "anal", "nigg", "fag", "hitler", "nazi", "whore", "yeb", "yrsold", "fakyou")
HARMLESS = ("команда", "хулиган", "transluty")      # в этих словах корни из списка случайны

# Чем в никах заменяют русские буквы. Длинные сочетания идут первыми.
_LOOKS = [("}|{", "ж"), ("}l{", "ж"), (")l(", "ж"), (")|(", "ж"), ("><", "х"), ("lll", "ш"), ("iii", "ш"), ("/\\", "л"), ("(\\", "л"), ("ji", "л"), ("jl", "л"),
          ("9l", "я"), ("9i", "я"), ("bl", "ы"), ("bi", "ы"), ("/7", "п"), ("l<", "к"), ("i<", "к"), ("i0", "ю"), ("io", "ю"), ("w,", "щ"),
          *zip("aeёopcyxkmtnuhbg3460rdwvij@$∆δűúùūŭũǔųēé€", "аееорсухкмтпинвдзчбогдшвий" "асддйййййййцеее")]
_SHOWN = re.compile(r"[ -~ -ɏЀ-ӿ–—•…€™∆Δ√π]+")      # остальное шрифт слайда не рисует


def russian(nick: str) -> str:
    """Приблизительно читаем ник по-русски: xyJIuraH -> хулиган."""
    text = nick.lower()
    for look, letter in _LOOKS:
        text = text.replace(look, letter)
    return text


def rude(nick: str) -> bool:
    letters = lambda t: re.sub(r"[\W_]+", "", t)
    forms = [letters(nick.lower()), letters(russian(nick))]
    for word in HARMLESS:
        forms = [f.replace(word, "") for f in forms]
    return any(root in f for f in forms for root in STOP)


def width(nick: str) -> float:
    """Примерная ширина в размерах шрифта."""
    return sum(1 if c in "MWЖМШЩЮФ@%—mwшщжюм™…" else .36 if c in " .,:;'`|!ijlI[](){}-•/\\" else .7 if c.isupper() else .6 for c in nick)


def fits(nick: str) -> bool:
    """Это ник, а не разговор в канале, и он влезет на плашку."""
    if not 3 <= len(nick) <= 28 or width(nick) > WIDE or not _SHOWN.fullmatch(nick):
        return False
    if nick.count(" ") > 2 or re.match(r"\d+\. ", nick) or not re.search(r"[^\W\d_]{2}", nick):
        return False
    if re.search(r"[а-яё]{3}", nick, re.I) and not re.search(r"[A-Za-z\d_]", nick):       # обычные русские слова
        return False
    if re.search(r"\d{7}", re.sub(r"[\s()-]", "", nick)):       # похоже на номер телефона
        return False
    return not rude(nick)


def parse(page: str) -> tuple[list[str], int | None]:
    """Ники со страницы и номер самого старого поста на ней."""
    ids = [int(i) for i in re.findall(r'data-post="[^"/]+/(\d+)"', page)]
    found = []
    for post in re.findall(r'<div class="tgme_widget_message_text[^>]*>(.*?)</div>', page, re.S):
        if re.search(r'href="https?://(?:www\.)?(?:t\.me|telegram\.me)/|href="https:', post):       # реклама и ссылки на друзей
            continue
        for line in re.split(r"<br\s*/?>", post):
            if '<i class="emoji"' in line or "<tg-emoji" in line:
                continue
            nick = " ".join(html.unescape(re.sub(r"<[^>]+>", "", line)).split())
            if fits(nick):
                found.append(nick)
    return found, min(ids, default=None)


class Nicks:
    def __init__(self, http: aiohttp.ClientSession, channel: str):
        self.http, self.name = http, channel.lstrip("@")
        self.pool: list[str] = []

    async def load(self) -> bool:
        found, before = [], None
        try:
            for _ in range(PAGES):
                async with self.http.get(f"{SITE}/s/{self.name}", params={"before": before} if before else None,
                                         timeout=aiohttp.ClientTimeout(total=20)) as r:
                    r.raise_for_status()
                    nicks, oldest = parse(await r.text())
                found += nicks
                if not oldest or oldest == before:
                    break
                before = oldest
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as e:
            log.warning("не прочитал ники из @%s: %s", self.name, type(e).__name__)
        found = list(dict.fromkeys(found))
        if len(found) < 4:
            return False                      # оставляем прежние
        self.pool = found
        log.info("ников из @%s: %s", self.name, len(found))
        return True

    async def watch(self):
        """Работает рядом с ботом и подхватывает новые посты."""
        while True:
            try:
                ok = await self.load()
            except Exception:
                log.exception("ники не обновились")
                ok = False
            await asyncio.sleep(REFRESH if ok else RETRY)

    def pick(self, seed: str) -> tuple[str, ...]:
        """Четыре ника. С одним seed ники те же: картинки и файлы без сжатия не должны отличаться."""
        rnd = random.Random(seed)
        short = [n for n in self.pool if width(n) <= SHORT]          # длинный ник сверху закрыл бы лицо героя
        if len(short) < 2 or len(self.pool) < 4:
            return SPARE
        top = sorted(rnd.sample(short, 2), key=width)
        return (*top, *rnd.sample([n for n in self.pool if n not in top], 2))
