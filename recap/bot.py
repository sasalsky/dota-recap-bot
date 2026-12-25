"""Telegram-бот: ссылка на игрока -> карточка с рекапом года."""
import asyncio
import logging
from datetime import date
from urllib.parse import urlsplit

import aiohttp
import aiohttp.web
from aiogram import Bot, Dispatcher, F
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ChatAction, ChatType
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramRetryAfter
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (BotCommand, BufferedInputFile, CallbackQuery, InlineKeyboardButton as Button,
                           InlineKeyboardMarkup as Keyboard, InlineQuery, InlineQueryResultsButton, InputMediaDocument, InputMediaPhoto,
                           MenuButtonDefault, MenuButtonWebApp, Message, SwitchInlineQueryChosenChat, WebAppInfo)

from . import links, share
from .cards import Card, Cards
from .config import Config
from .nicks import Nicks
from .opendota import OpenDota, OpenDotaError
from .render import Renderer
from .service import FIRST_YEAR, RecapError, Service, default_year
from .store import Store
from .story import Promo
from .web import Site

log = logging.getLogger("recap")
VERSION = 5  # увеличь, если поменялся вид картинок: старые готовые рекапы перестанут использоваться
GONE = "Этот рекап уже удалён. Пришли ссылку на профиль ещё раз, и я соберу новый."
HELLO = ("Привет! Пришли ссылку на профиль в Dotabuff или OpenDota.\n\n"
         "Например: https://www.dotabuff.com/players/123456789\n"
         "Другой год: добавь его через пробел после ссылки.\n\n"
         "Время матчей считаю по Москве, поменять: /tz\nВ группе: /recap и ссылка")


class NotJoined(RecapError):
    """Сначала нужна подписка на канал."""


class App:
    def __init__(self, cfg: Config, bot: Bot, store: Store, service: Service, name: str, inline: bool = True):
        self.cfg, self.bot, self.store, self.service = cfg, bot, store, service
        self.name, self.has_inline = name, inline
        self.site = f"https://{cfg.domain}" if cfg.domain else ""
        self.cards = Cards(store, cfg.data_dir / "img", cfg.images_gb)
        self.busy: set[int] = set()
        self.dp = dp = Dispatcher()
        dp.message(CommandStart())(self.start)
        dp.message(Command("help"))(self.start)
        dp.message(Command("tz"))(self.tz)
        dp.message(Command("recap"))(self.command)
        dp.message(F.text, F.chat.type == ChatType.PRIVATE)(self.link)
        dp.callback_query(F.data.startswith("tz:"))(self.tz_pick)
        dp.callback_query(F.data.startswith("r:"))(self.again)
        dp.callback_query(F.data.startswith("s:"))(self.subscribed)
        dp.callback_query(F.data.startswith("p:"))(self.turn)
        dp.callback_query(F.data.startswith("a:"))(self.everything)
        dp.inline_query()(self.inline)

    # --- сообщения ---
    async def start(self, msg: Message):
        text = HELLO + (f"\n\nРекап выдаю подписчикам {self.cfg.channel}, там крутые никнеймы." if self.cfg.channel else "")
        app = [[Button(text="Открыть приложение", web_app=WebAppInfo(url=f"{self.site}/app"))]] if self.site and msg.chat.type == ChatType.PRIVATE else []
        await msg.answer(text, disable_web_page_preview=True, reply_markup=Keyboard(inline_keyboard=app) if app else None)

    async def command(self, msg: Message, command: CommandObject):
        text = command.args or (msg.reply_to_message.text if msg.reply_to_message else "") or ""
        await self.handle(msg, text)

    async def link(self, msg: Message):
        await self.handle(msg, msg.text)

    async def handle(self, msg: Message, text: str):
        try:
            account, year = links.parse(text)
        except links.LinkError as e:
            await msg.reply(str(e), disable_web_page_preview=True)
            return
        if msg.from_user:
            await self.send(msg, msg.from_user.id, account, year or default_year(date.today()))

    # --- кнопки ---
    async def tz(self, msg: Message):
        if not msg.from_user:
            return
        now = self.store.tz(msg.from_user.id, self.cfg.default_tz)
        hours = [*range(-8, -2), *range(0, 13)]
        keys = [Button(text=("✓ " if h == now else "") + f"UTC{h:+d}", callback_data=f"tz:{h}") for h in hours]
        await msg.answer("Выбери часовой пояс. Москва UTC+3, Екатеринбург UTC+5, Алматы UTC+5, Владивосток UTC+10.",
                         reply_markup=Keyboard(inline_keyboard=[keys[i:i + 4] for i in range(0, len(keys), 4)]))

    async def tz_pick(self, call: CallbackQuery):
        try:
            hours = int(call.data.split(":")[1])
        except ValueError:
            hours = 99
        if -12 <= hours <= 14:
            self.store.set_tz(call.from_user.id, hours)
            if isinstance(call.message, Message):
                await call.message.edit_text(f"Готово, считаю время по UTC{hours:+d}. Пришли ссылку на профиль.")
        await call.answer()

    async def again(self, call: CallbackQuery):
        """Кнопка с прошлым годом."""
        await call.answer()
        try:
            _, account, year = call.data.split(":")
            account, year = int(account), int(year)
        except ValueError:
            return
        if isinstance(call.message, Message):
            await self.send(call.message, call.from_user.id, account, year)

    async def turn(self, call: CallbackQuery):
        """Листаем экраны в том же сообщении."""
        card, i = self._pressed(call.data)
        if not card or not isinstance(call.message, Message):
            return await call.answer(GONE, show_alert=True)
        try:
            out = await call.message.edit_media(InputMediaPhoto(media=self._file(card, "photos", i), caption=share.caption(card, self.name)),
                                                reply_markup=self.keys(card, i, call.message.chat.type == ChatType.PRIVATE))
            if isinstance(out, Message) and out.photo:
                self.cards.remember(card, "photos", {i: out.photo[-1].file_id})
        except TelegramRetryAfter as e:
            return await call.answer(f"Слишком быстро. Подожди {e.retry_after} с.")
        except TelegramBadRequest as e:
            if "not modified" not in str(e):
                self.cards.forget(card, "photos")        # Telegram забыл файл, в следующий раз загрузим заново
                log.warning("экран не открылся: %s", e)
                return await call.answer("Не получилось. Нажми ещё раз.")
        except FileNotFoundError:
            return await call.answer(GONE, show_alert=True)
        await call.answer()

    async def everything(self, call: CallbackQuery):
        """Все экраны альбомом или файлами без сжатия."""
        card, what = self._pressed(call.data)
        if not card or not isinstance(call.message, Message):
            return await call.answer(GONE, show_alert=True)
        if call.from_user.id in self.busy:
            return await call.answer("Уже отправляю, секунду.")
        self.busy.add(call.from_user.id)
        try:
            await call.answer("Отправляю")
            kind = "docs" if what else "photos"
            try:
                await self._album(call.message, card, kind)
            except TelegramBadRequest:                   # Telegram забыл файлы
                self.cards.forget(card, kind)
                await self._album(call.message, card, kind)
        except FileNotFoundError:
            await call.message.answer(GONE)
        except TelegramAPIError as e:
            log.warning("альбом не ушёл: %s", e)
            await call.message.answer("Telegram не принял картинки. Попробуй чуть позже.")
        finally:
            self.busy.discard(call.from_user.id)

    def _pressed(self, data: str) -> tuple[Card | None, int]:
        _, token, i = (data.split(":") + ["", ""])[:3]
        card = self.cards.get(token)
        return (card, int(i)) if card and i.isdecimal() and len(i) < 4 and int(i) < len(card) else (None, 0)

    async def inline(self, query: InlineQuery):
        """«Отправить другу»: Telegram спрашивает, что показать в выбранном чате."""
        token, _, i = query.query.strip().rpartition("-")
        card, i = self._pressed(f"i:{token}:{i}")
        found = share.result(card, i, self.name, self.site) if card else None
        await query.answer([found] if found else [], cache_time=60 if found else 0, is_personal=False,
                           button=None if found else InlineQueryResultsButton(text="Собрать рекап года", start_parameter="new"))

    # --- подписка на канал ---
    async def is_member(self, user: int) -> bool:
        if not self.cfg.channel:
            return True
        try:
            m = await self.bot.get_chat_member(self.cfg.channel, user)
        except TelegramAPIError as e:
            # Чаще всего бота нет в администраторах. Без проверки рекап не отдаём.
            log.error("не могу проверить подписку на %s, рекап не выдан: %s. Добавь бота в администраторы канала.", self.cfg.channel, e)
            raise RecapError(f"Не получается проверить подписку на {self.cfg.channel}. Попробуй ещё раз чуть позже.")
        return m.status in ("creator", "administrator", "member") or (m.status == "restricted" and m.is_member)

    def channel_button(self, text: str) -> Button:
        return Button(text=text, url=f"https://t.me/{self.cfg.channel.lstrip('@')}")

    async def ask_to_join(self, msg: Message, account: int, year: int):
        await msg.answer(f"Остался один шаг: подпишись на {self.cfg.channel}, там крутые никнеймы. Потом нажми «Готово», и я соберу рекап.",
                         reply_markup=Keyboard(inline_keyboard=[
                             [self.channel_button("Подписаться")],
                             [Button(text="Готово", callback_data=f"s:{account}:{year}")]]))

    async def subscribed(self, call: CallbackQuery):
        """Кнопка «Готово»: ссылку второй раз присылать не нужно."""
        try:
            _, account, year = call.data.split(":")
            account, year = int(account), int(year)
        except ValueError:
            return await call.answer()
        try:
            joined = await self.is_member(call.from_user.id)
        except RecapError as e:
            return await call.answer(str(e), show_alert=True)
        if not joined:
            return await call.answer(f"Пока не вижу подписки на {self.cfg.channel}. Подпишись и нажми ещё раз.", show_alert=True)
        await call.answer()
        if isinstance(call.message, Message):
            try:
                await call.message.delete()
            except TelegramAPIError:
                pass
            await self.send(call.message, call.from_user.id, account, year)

    # --- главное ---
    async def make(self, user: int, account: int, year: int, started=None) -> Card:
        """Готовый рекап для чата и для приложения. Все отказы приходят как RecapError с текстом для человека."""
        if not FIRST_YEAR <= year <= date.today().year:
            raise RecapError(f"Могу собрать рекап за годы с {FIRST_YEAR} по {date.today().year}.")
        if user in self.busy:
            raise RecapError("Ещё собираю прошлый рекап, секунду.")
        self.busy.add(user)
        try:
            if not await self.is_member(user):
                raise NotJoined("Сначала подпишись на канал.")
            tz = self.store.tz(user, self.cfg.default_tz)
            key = f"{VERSION}:{self.name}:{account}:{year}:{tz}"
            if card := self.cards.fresh(key):
                return card
            if not self.store.spend(user, self.cfg.daily_limit):
                raise RecapError("На сегодня хватит: лимит рекапов исчерпан. Приходи завтра.")
            try:
                if started:
                    await started()
                recap = await self.service.recap(account, year, tz)
                # этот год ещё идёт, поэтому через 6 часов собираем заново
                ttl = 6 * 3600 if year == date.today().year else 30 * 86400
                return self.cards.fresh(key) or self.cards.add(key, account, year, recap.caption, recap.images, ttl)
            except BaseException:
                self.store.refund(user)
                raise
        except (RecapError, TelegramAPIError):
            raise
        except OpenDotaError as e:
            log.warning("OpenDota: %s", e)
            raise RecapError("Матчи сейчас не загружаются. Попробуй через пару минут.")
        except Exception:
            log.exception("рекап %s за %s не собрался", account, year)
            raise RecapError("Что-то сломалось, рекап не собрался. Попробуй ещё раз чуть позже.")
        finally:
            self.busy.discard(user)

    async def send(self, msg: Message, user: int, account: int, year: int):
        wait = None

        async def started():
            nonlocal wait
            wait = await msg.answer("Собираю рекап, это займёт несколько секунд…")
            await self.bot.send_chat_action(msg.chat.id, ChatAction.UPLOAD_PHOTO)

        try:
            await self._show(msg, await self.make(user, account, year, started))
        except NotJoined:
            await self.ask_to_join(msg, account, year)
        except RecapError as e:
            await msg.answer(str(e))
        except (TelegramAPIError, FileNotFoundError) as e:
            log.warning("рекап не ушёл: %s", e)
        finally:
            if wait:
                try:
                    await wait.delete()
                except TelegramAPIError:
                    pass

    async def _show(self, msg: Message, card: Card):
        """Карточка с первым экраном. Под альбомом Telegram кнопок не разрешает, поэтому экраны листаются."""
        for attempt in range(2):
            try:
                out = await msg.answer_photo(self._file(card, "photos", 0), caption=share.caption(card, self.name),
                                             reply_markup=self.keys(card, 0, msg.chat.type == ChatType.PRIVATE))
                return self.cards.remember(card, "photos", {0: out.photo[-1].file_id})
            except TelegramBadRequest:               # Telegram забыл файл, загружаем заново
                if attempt or not card.photos[0]:
                    raise
                self.cards.forget(card, "photos")

    def keys(self, card: Card, i: int, private: bool) -> Keyboard:
        n = len(card)
        send = (Button(text="Отправить другу", switch_inline_query_chosen_chat=SwitchInlineQueryChosenChat(
                    query=f"{card.token}-{i}", allow_user_chats=True, allow_group_chats=True, allow_channel_chats=True))
                if self.has_inline else Button(text="Отправить другу", url=share.link(self.name)))
        if self.site and private:       # из кнопок приложение открывается только в личке; листать и делиться удобнее в нём
            rows = [[Button(text="Смотреть и поделиться", web_app=WebAppInfo(url=f"{self.site}/app?c={card.token}"))]]
        else:
            rows = [[Button(text="‹", callback_data=f"p:{card.token}:{(i - 1) % n}"),
                     Button(text=f"{i + 1} из {n}", callback_data=f"p:{card.token}:{i}"),
                     Button(text="›", callback_data=f"p:{card.token}:{(i + 1) % n}")], [send]]
        rows.append([Button(text="Все картинки", callback_data=f"a:{card.token}:0"), Button(text="Файлами", callback_data=f"a:{card.token}:1")])
        last = [Button(text=f"Рекап за {card.year - 1}", callback_data=f"r:{card.account}:{card.year - 1}")] if card.year > FIRST_YEAR else []
        if self.cfg.channel:
            last.append(self.channel_button(f"Ники в {self.cfg.channel}"))
        return Keyboard(inline_keyboard=[*rows, last] if last else rows)

    def _file(self, card: Card, kind: str, i: int) -> str | BufferedInputFile:
        return getattr(card, kind)[i] or BufferedInputFile(card.path(i).read_bytes(), card.names[i])

    async def _album(self, msg: Message, card: Card, kind: str) -> None:
        """В альбом влезает до 10 штук, поэтому 14 картинок уходят как 7 + 7."""
        media, note = InputMediaDocument if kind == "docs" else InputMediaPhoto, share.caption(card, self.name)
        size = len(card) if len(card) <= 10 else -(-len(card) // 2)
        for start in range(0, len(card), size):
            part = range(start, min(start + size, len(card)))
            group = [media(media=self._file(card, kind, i), caption=note if i == 0 else None) for i in part]
            for attempt in range(3):
                try:
                    out = await self.bot.send_media_group(msg.chat.id, group, message_thread_id=msg.message_thread_id if msg.is_topic_message else None)
                    break
                except TelegramRetryAfter as e:
                    if attempt == 2:
                        raise
                    await asyncio.sleep(e.retry_after + 1)
            self.cards.remember(card, kind, {i: m.document.file_id if kind == "docs" else m.photo[-1].file_id for i, m in zip(part, out)})


async def check_channel(bot: Bot, channel: str):
    """При запуске сразу говорим в логах, если проверка подписки не заработает."""
    try:
        status = (await bot.get_chat_member(channel, bot.id)).status
    except TelegramAPIError as e:
        status = str(e)
    if status == "administrator":
        log.info("подписка на %s проверяется", channel)
    else:
        log.error("бот не администратор в %s (%s): рекапы никому не выдаются, пока он не увидит подписчиков. Добавь его в администраторы канала, перезапускать не нужно.", channel, status)


async def unhook(bot: Bot) -> None:
    """Если токен подключали к другому сервису, Telegram шлёт сообщения туда, а чат у нас молчит. Забираем их себе."""
    url = (await bot.get_webhook_info()).url
    if url:
        await bot.delete_webhook()
        log.warning("бот был подключён к другому сервису (%s), отключил. Если чат снова замолчит, смени токен в @BotFather командой /revoke.", urlsplit(url).hostname)


async def run(cfg: Config):
    if not cfg.token:
        raise SystemExit("Не задан BOT_TOKEN. Возьми токен у @BotFather и впиши в файл .env")
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    server = {"api": TelegramAPIServer.from_base(cfg.telegram_api)} if cfg.telegram_api else {}
    bot = Bot(cfg.token, session=AiohttpSession(**server))
    async with aiohttp.ClientSession(trust_env=True, headers={"User-Agent": "dota-recap-bot"}) as http:
        me = await bot.me()
        if cfg.channel:
            await check_channel(bot, cfg.channel)
        promo = Promo(cfg.channel) if cfg.channel else None
        nicks = Nicks(http, cfg.channel) if cfg.channel else None
        renderer = Renderer(http, cfg.data_dir, cfg.render_workers, cfg.chromium_path)
        renderer.bot = me.username
        app = App(cfg, bot, Store(cfg.data_dir / "bot.db"), Service(OpenDota(http, cfg.data_dir, cfg.opendota_key), renderer, promo, nicks), me.username, bool(me.supports_inline_queries))
        if not me.supports_inline_queries:
            log.error("inline-режим выключен: «Отправить другу» отправит ссылку без картинки. Включи его в @BotFather командой /setinline и перезапусти бота.")
        server = None
        if app.site:
            server = aiohttp.web.AppRunner(Site(app).app, access_log=None)
            await server.setup()
            await aiohttp.web.TCPSite(server, port=cfg.port).start()
            log.info("мини-приложение: %s", app.site)
        else:
            log.warning("DOMAIN не задан: приложения и кнопки «В историю» не будет")
        watch = asyncio.create_task(nicks.watch()) if nicks else None
        try:
            menu = MenuButtonWebApp(text="Рекап", web_app=WebAppInfo(url=f"{app.site}/app")) if app.site else MenuButtonDefault()
            await bot.set_chat_menu_button(menu_button=menu)
            await bot.set_my_commands([BotCommand(command="recap", description="Итоги года по ссылке на профиль"),
                                       BotCommand(command="tz", description="Часовой пояс"),
                                       BotCommand(command="help", description="Как пользоваться")])
            await unhook(bot)
            log.info("бот запущен")
            await app.dp.start_polling(bot)
        finally:
            if watch:
                watch.cancel()
            if server:
                await server.cleanup()
            await renderer.close()
