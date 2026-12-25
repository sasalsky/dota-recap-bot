"""Мини-приложение: ссылка -> рекап, а под каждым экраном кнопки «В историю» и «Отправить другу». Работает, если задан DOMAIN."""
import asyncio
import html
import json
import logging
import time
from datetime import date
from pathlib import Path

from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import FSInputFile
from aiogram.utils.web_app import safe_parse_webapp_init_data
from aiohttp import web
from PIL import Image

from . import links, share
from .cards import Card
from .service import FIRST_YEAR, RecapError, default_year

log = logging.getLogger(__name__)
FILES = Path(__file__).parent / "templates"
CSP = ("default-src 'none'; img-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; script-src 'self' https://telegram.org; connect-src 'self'; "
       "frame-ancestors https://web.telegram.org https://*.telegram.org")


def _shrink(full: Path, small: Path) -> None:
    tmp = small.with_suffix(f".{time.monotonic_ns()}.tmp")
    Image.open(full).resize((864, 1536), Image.Resampling.LANCZOS).save(tmp, "WEBP", quality=82, method=3)
    tmp.replace(small)


class Site:
    def __init__(self, core):
        """core — это App из bot.py: лимиты, подписка и сборка общие с чатом."""
        self.core, self.bot, self.username, self.cards, self.url = core, core.bot, core.name, core.cards, core.site
        self.app = web.Application(client_max_size=64 * 1024)
        self.app.add_routes([web.get("/", self.home), web.get("/app", self.page), web.get("/app.js", self.script),
                             web.get("/i/{token}/{n}.jpg", self.image), web.get("/i/{token}/{n}.webp", self.light), web.post("/make", self.make), web.post("/share", self.share),
                             web.static("/fonts", FILES.parent / "assets" / "fonts")])

    async def _body(self, req) -> tuple[dict, int]:
        """Кто просит, узнаём из подписи Telegram: подделать её без токена бота нельзя."""
        try:
            body = await req.json()
            who = safe_parse_webapp_init_data(self.bot.token, str(body["init"]))
        except (ValueError, KeyError, TypeError):
            raise web.HTTPForbidden()
        if not who.user or who.auth_date.timestamp() < time.time() - 86400:
            raise web.HTTPForbidden()
        return body, who.user.id

    async def make(self, req):
        """Ссылка из приложения -> рекап."""
        body, user = await self._body(req)
        try:
            account, year = links.parse(str(body.get("text", ""))[:300])
            if str(body.get("year", "")).isdecimal():
                year = int(body["year"])
            card = await self.core.make(user, account, year or default_year(date.today()))
        except links.LinkError as e:
            return web.json_response({"error": str(e)})
        except RecapError as e:
            return web.json_response({"error": str(e), "join": type(e).__name__ == "NotJoined"})
        except TelegramAPIError as e:
            log.warning("не собрал рекап для приложения: %s", e)
            return web.json_response({"error": "Telegram не отвечает. Попробуй ещё раз."})
        return web.json_response({"token": card.token, "count": len(card)})

    def _screen(self, token: str, n: str) -> tuple[Card, int] | None:
        card = self.cards.get(token)
        return (card, int(n) - 1) if card and n.isdecimal() and len(n) < 4 and 1 <= int(n) <= len(card) else None

    async def home(self, _):
        raise web.HTTPFound(f"https://t.me/{self.username}")

    async def script(self, _):
        return web.FileResponse(FILES / "app.js", headers={"Cache-Control": "no-cache"})

    async def page(self, req):
        card = self.cards.get(req.query.get("c", ""))
        alive = bool(card and card.path(0).exists())
        today = date.today()
        data = dict(bot=self.username, call=share.call(self.username), link=share.link(self.username), channel=self.core.cfg.channel,
                    asked="c" in req.query, token=card.token if alive else "", count=len(card) if alive else 0,
                    year=default_year(today), years=[y for y in range(today.year, max(FIRST_YEAR, today.year - 7), -1)])
        text = (FILES / "app.html").read_text("utf-8").replace("{{data}}", html.escape(json.dumps(data, ensure_ascii=False)))
        return web.Response(text=text, content_type="text/html", headers={
            "Content-Security-Policy": CSP, "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff"})

    async def image(self, req):
        """Отсюда Telegram забирает картинку для истории."""
        found = self._screen(req.match_info["token"], req.match_info["n"])
        if not found or not found[0].path(found[1]).exists():
            raise web.HTTPNotFound()
        return web.FileResponse(found[0].path(found[1]), headers={"Content-Type": "image/jpeg", "Cache-Control": "public, max-age=86400"})

    async def light(self, req):
        """Копия полегче для просмотра в приложении, чтобы экраны не догружались на ходу."""
        found = self._screen(req.match_info["token"], req.match_info["n"])
        if not found or not found[0].path(found[1]).exists():
            raise web.HTTPNotFound()
        full = found[0].path(found[1])
        small = full.with_suffix(".webp")
        if not small.exists():
            await asyncio.to_thread(_shrink, full, small)
        return web.FileResponse(small, headers={"Content-Type": "image/webp", "Cache-Control": "public, max-age=86400"})

    async def share(self, req):
        """Готовим сообщение для окна «Отправить»."""
        body, user = await self._body(req)
        found = self._screen(str(body.get("token")), str(body.get("n")))
        if not found:
            raise web.HTTPNotFound()
        if body.get("error"):                 # Telegram не отправил, причину знает только телефон
            log.warning("«Отправить другу» не сработало на телефоне: %.60r, %.20r", body["error"], body.get("platform"))
            return web.json_response({})
        try:
            try:
                ready = await self._prepare(user, *found)
            except TelegramBadRequest:
                if not found[0].photos[found[1]]:
                    raise
                self.cards.forget(found[0], "photos")        # Telegram забыл файл, загружаем заново
                ready = await self._prepare(user, *found)
        except TelegramAPIError as e:
            log.warning("не подготовил сообщение: %s", e)
            raise web.HTTPBadGateway()
        return web.json_response({"id": ready.id})

    async def _prepare(self, user: int, card: Card, i: int):
        """Android сам качает картинку по ссылке ещё до окна «Отправить» и не отправит ничего, если наш адрес с телефона не открылся.
        Поэтому сначала кладём её в Telegram: тихо шлём человеку в чат с ботом и сразу удаляем, дальше хватает file_id."""
        if not card.photos[i]:
            try:
                sent = await self.bot.send_photo(user, FSInputFile(card.path(i)), disable_notification=True)
                self.cards.remember(card, "photos", {i: sent.photo[-1].file_id})
                await self.bot.delete_message(user, sent.message_id)
            except (TelegramAPIError, OSError) as e:      # например, человек ещё не нажимал /start: тогда останется ссылка
                log.info("не положил картинку в Telegram: %s", e)
        result = share.result(card, i, self.username, self.url)
        if not result:
            raise web.HTTPNotFound()
        return await self.bot.save_prepared_inline_message(user, result, allow_user_chats=True, allow_group_chats=True, allow_channel_chats=True)
