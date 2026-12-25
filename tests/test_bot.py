"""Весь путь целиком: сообщение -> OpenDota -> картинки -> альбом. Нужен Chromium."""
import asyncio
import io
import json
import re
from contextlib import asynccontextmanager
from datetime import date

import aiohttp
import pytest
from aiogram import Bot
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiohttp.test_utils import TestServer
from fake import Fakes, matches, signed
from PIL import Image

from recap import nicks, opendota
from recap.bot import App
from recap.config import Config
from recap.render import Renderer
from recap.service import Service
from recap.store import Store
from recap.story import Promo
from recap.web import Site

YEAR = date.today().year - 1


@asynccontextmanager
async def world(tmp_path, monkeypatch, **cfg):
    fakes = Fakes()
    async with TestServer(fakes.app) as server, aiohttp.ClientSession() as http:
        base = str(server.make_url("")).rstrip("/")
        monkeypatch.setattr(opendota, "API", base + "/api")
        monkeypatch.setattr(nicks, "SITE", base)
        cfg = Config(token="1:x", data_dir=tmp_path, **cfg)
        renderer = Renderer(http, tmp_path, 2, cfg.chromium_path)

        async def image(kind, key):            # вместо картинок Steam рисуем квадраты
            if key == "brand_new":
                return None
            Image.new("RGBA", (90, 90), "red").save(tmp_path / kind / (key + (".webp" if kind == "hero" else ".png")))
            return key

        monkeypatch.setattr(renderer, "_image", image)
        renderer.bot = "recap_bot"
        api = opendota.OpenDota(http, tmp_path, key="k")
        bot = Bot("1:x", session=AiohttpSession(api=TelegramAPIServer.from_base(base)))
        app = App(cfg, bot, Store(tmp_path / "bot.db"), Service(api, renderer, Promo(cfg.channel) if cfg.channel else None,
                                                                     nicks.Nicks(http, cfg.channel) if cfg.channel else None), "recap_bot")
        task = asyncio.create_task(app.dp.start_polling(bot, handle_signals=False))
        try:
            yield fakes, app, renderer
        finally:
            await app.dp.stop_polling()
            await task
            await renderer.close()


async def until(fn, seconds=12):  # опрос вместо пауз
    for _ in range(seconds * 20):
        if fn():
            return
        await asyncio.sleep(.05)
    raise AssertionError("не дождались")


def texts(f):
    return [d["text"] for m, d in f.calls if m in ("sendMessage", "editMessageText")]


def albums(f):
    return [d for m, d in f.calls if m == "sendMediaGroup"]


def cards(f):
    return [d for m, d in f.calls if m == "sendPhoto"]


def token_of(d):
    return re.search(r"a:([\w-]{12}):0", d["reply_markup"])[1]


async def test_whole_path(tmp_path, monkeypatch):
    async with world(tmp_path, monkeypatch) as (f, app, renderer):
        f.players[777] = ("<script>alert(1)</script>", matches(1, 150, YEAR) + matches(2, 100, YEAR - 1))
        f.say("/start")
        await until(lambda: texts(f))
        f.say(f"https://www.dotabuff.com/players/777 {YEAR}")
        await until(lambda: cards(f))
        first = cards(f)[0]
        assert "<script>" in first["caption"] and "Сделай свой рекап в @recap_bot" in first["caption"]    # уходит обычным текстом
        assert min(renderer.last_scale) > .85
        token, n = token_of(first), int(re.search(r"1 из (\d+)", first["reply_markup"])[1])
        assert 10 < n <= 13 and f'"query":"{token}-0"' in first["reply_markup"].replace(" ", "")
        assert "web_app" not in first["reply_markup"]                         # без домена приложения нет

        edits = lambda: [d for m, d in f.calls if m == "editMessageMedia"]
        f.press(f"p:{token}:1")                                               # листаем вперёд и назад по кругу
        await until(edits)
        f.press(f"p:{token}:{n - 1}")
        await until(lambda: len(edits()) == 2)
        assert f"2 из {n}" in edits()[0]["reply_markup"] and f"{n} из {n}" in edits()[1]["reply_markup"]
        assert all("@recap_bot" in json.loads(d["media"])["caption"] for d in edits())

        answers = lambda: [json.loads(d["results"]) for m, d in f.calls if m == "answerInlineQuery"]
        await until(lambda: app.cards.get(token).photos[1])
        for text in (f"{token}-1", "", "abc-1", f"{token}-99", f"{token}-x"):
            f.ask(text)
            k = len(answers())
            await until(lambda: len(answers()) > k)
        good, *bad = answers()
        assert good[0]["photo_file_id"] == app.cards.get(token).photos[1] and "@recap_bot" in good[0]["caption"]
        assert "https://t.me/recap_bot" in json.dumps(good[0]) and bad == [[]] * 4

        f.press(f"a:{token}:0")                                               # все картинки
        await until(lambda: len(albums(f)) == 2)
        await until(lambda: not app.busy)
        f.press(f"a:{token}:1")                                               # файлами
        await until(lambda: len(albums(f)) == 4)
        docs = albums(f)[2:]
        files = [v for a in docs for v in a.values() if isinstance(v, bytes)]
        assert json.loads(docs[0]["media"])[0]["type"] == "document" and len(files) == n
        assert all(Image.open(io.BytesIO(x)).size == (1080, 1920) for x in files)

        f.say(f"777777 {YEAR}")                                               # такого игрока нет
        await until(lambda: any("Не нахожу" in t for t in texts(f)))
        await until(lambda: not app.busy)
        hits = len(f.api_hits)
        f.say(f"https://www.opendota.com/players/777 {YEAR}")                 # повтор: берём готовое
        await until(lambda: len(cards(f)) == 2)
        assert len(f.api_hits) == hits and not cards(f)[1]["photo"].startswith("attach://")

        await until(lambda: not app.busy)
        f.forget_files = True                                                 # Telegram забыл файлы
        f.say(f"https://www.opendota.com/players/777 {YEAR}")
        await until(lambda: len(cards(f)) == 4)
        assert len(f.api_hits) == hits and cards(f)[3]["photo"].startswith("attach://")
        f.forget_files = False

        for path in (tmp_path / "img" / token).iterdir():                     # картинки уже удалены с диска
            path.unlink()
        app.cards.forget(app.cards.get(token), "photos")
        for junk in (f"p:{token}:3", "p:zzz:1", "p:", f"p:{token}:-1"):
            k = sum("уже удалён" in d.get("text", "") for m, d in f.calls if m == "answerCallbackQuery")
            f.press(junk)
            await until(lambda: sum("уже удалён" in d.get("text", "") for m, d in f.calls if m == "answerCallbackQuery") > k)


STUB = """window.felt = []; window.Telegram = {WebApp: {initData: %s, initDataUnsafe: {user: {is_premium: %s}}, platform: '%s', calls: [],
  isVersionAtLeast: () => true, BackButton: {show() {}, hide() {}, onClick(f) { window.back = f; }},
  shareToStory(...a) { this.calls.push(['story', ...a]); }, shareMessage(...a) { this.calls.push(['message', ...a]); },
  openTelegramLink(...a) { this.calls.push(['link', ...a]); },
  onEvent(name, f) { (window.on = window.on || {})[name] = f; },
  HapticFeedback: {selectionChanged() { felt.push('tick'); }, impactOccurred(k) { felt.push(k); }, notificationOccurred(k) { felt.push(k); }},
  ready() {}, expand() {}, disableVerticalSwipes() {}, setHeaderColor() {}, setBackgroundColor() {}}};"""


@asynccontextmanager
async def phone(app, renderer, platform="android", premium=False):
    """Приложение на экране телефона. Вместо Telegram заглушка, которая записывает вызовы."""
    async with TestServer(Site(app).app) as server:
        browser = await renderer._ready()
        page = await browser.new_page(viewport={"width": 390, "height": 760}, has_touch=True)
        page.set_default_timeout(15_000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        await page.route("https://telegram.org/**", lambda r: r.fulfill(content_type="text/javascript", body=STUB % (
            json.dumps(signed(premium=premium)), str(premium).lower(), platform)))
        yield page, str(server.make_url("")).rstrip("/")
        await page.close()
        assert not errors


async def test_web_app(tmp_path, monkeypatch):
    async with world(tmp_path, monkeypatch, channel="@nicks", domain="recap.test") as (f, app, renderer):
        f.players[10003] = ("ok", matches(1, 200, YEAR) + matches(2, 100, YEAR - 1))
        async with phone(app, renderer) as (page, base):
            calls = lambda: page.evaluate("Telegram.WebApp.calls")
            await page.goto(base + "/app")
            await page.fill("#text", "привет")
            await page.click("form button")
            await page.wait_for_selector("text=Не вижу здесь профиля")
            await page.fill("#text", "dotabuff.com/players/10003")
            await page.select_option("#year", str(YEAR))
            await page.click("form button")
            await page.wait_for_selector("text=подпишись на @nicks")          # сначала подписка
            assert not f.api_hits
            await page.click("#sub")
            assert (await calls())[-1] == ["link", "https://t.me/nicks"]
            f.members[5] = "member"
            await page.click("#done")
            await page.wait_for_selector("#screen[alt='Экран 1 из 14']")

            await page.click("#next")
            await page.click("#next")
            await page.click("#story")
            kind, url, more = (await calls())[-1]
            assert kind == "story" and url.endswith("/3.jpg") and more == {"text": "Сделай свой рекап в @recap_bot"}
            async with aiohttp.ClientSession() as http, http.get(url) as r:   # эту картинку заберёт Telegram
                assert r.content_type == "image/jpeg" and Image.open(io.BytesIO(await r.read())).size == (1080, 1920)
            await page.click("#friend")
            await page.wait_for_selector("#friend:enabled")
            assert (await calls())[-1] == ["message", "prepared-1"]
            sent = next(d for m, d in f.calls if m == "savePreparedInlineMessage")
            assert sent["user_id"] == "5" and "https://" not in json.loads(sent["result"])["photo_file_id"] and "photo_url" not in sent["result"]
            assert "@recap_bot" in json.loads(sent["result"])["caption"]
            assert [m for m, _ in f.calls if m in ("sendPhoto", "deleteMessage")] == ["sendPhoto", "deleteMessage"]    # в чате следа не осталось
            await page.evaluate("unsent({ error: 'USER_DECLINED' })")         # закрыл окно сам: молчим
            assert not await page.evaluate("plain")
            await page.evaluate("unsent({ error: 'MESSAGE_SEND_FAILED' })")
            await page.wait_for_selector("text=не отправил картинку")
            await page.click("#friend")
            assert (await calls())[-1][0] == "link"                           # запасной путь: ссылка на бота
            for _ in range(12):
                await page.click("#next")
            await page.wait_for_selector("#screen[alt='Экран 1 из 14']")
            await page.goto(base + "/app?c=AAAAAAAAAAAA")
            await page.wait_for_selector("text=уже удалён")

        f.say(f"10003 {YEAR}")                                                # в чате тот же рекап, с кнопкой приложения
        await until(lambda: len(cards(f)) == 2)                               # первая картинка: тихая загрузка для «Отправить другу»
        assert f"https://recap.test/app?c={token_of(cards(f)[1])}" in cards(f)[1]["reply_markup"]


async def test_web_app_gestures(tmp_path, monkeypatch):
    async with world(tmp_path, monkeypatch, domain="recap.test") as (f, app, renderer):
        f.players[10003] = ("ok", matches(1, 60, YEAR))
        card = await app.make(5, 10003, YEAR)
        async with phone(app, renderer) as (page, base):
            await page.goto(f"{base}/app?c={card.token}")
            at = lambda n: page.wait_for_selector(f"#screen[alt='Экран {n} из {len(card)}']")
            still = lambda: until_async(lambda: page.evaluate("!move && document.querySelector('#play').hidden"))
            buzz = lambda: page.evaluate("felt.splice(0)")
            await at(1)
            await page.wait_for_timeout(1000)                                 # карточка вылетела на место
            await buzz()

            async def drag(*xs, pause=0):
                await page.mouse.move(xs[0], 400)
                await page.mouse.down()
                for x in xs[1:]:
                    await page.mouse.move(x, 400, steps=6)
                await page.wait_for_timeout(pause)
                await page.mouse.up()
                await still()

            await drag(330, 60)                                               # потянули влево: следующий
            await at(2)
            assert await buzz() == ["tick"]
            await drag(60, 330)                                               # вправо: предыдущий
            await at(1)
            await drag(200, 160, pause=150)                                   # чуть сдвинули и отпустили: на месте
            await at(1)
            await drag(200, 100, 200, pause=150)                              # передумали
            await at(1)
            assert await buzz() == ["tick"]
            await page.click("#next")
            assert await page.evaluate("getComputedStyle(document.activeElement).outlineStyle") == "none"   # без синей рамки
            for _ in range(4):                                                # быстрые нажатия не теряются
                await page.click("#next")
            await at(6)
            await still()
            assert await buzz() == ["tick"] * 5
            await page.keyboard.press("Tab")                                  # с клавиатуры рамка есть
            assert await page.evaluate("getComputedStyle(document.activeElement).outlineStyle") == "solid"
            await page.emulate_media(reduced_motion="reduce")
            await page.keyboard.press("ArrowLeft")
            await at(5)
            assert await page.evaluate("!move && document.querySelector('#play').hidden")


async def test_web_app_survives_minimize(tmp_path, monkeypatch):
    """Свернули, подписались, вернулись. Telegram при этом ужимает окно и может сообщить старую высоту."""
    async with world(tmp_path, monkeypatch, channel="@nicks", domain="recap.test") as (f, app, renderer):
        f.players[10003] = ("ok", matches(1, 60, YEAR))
        async with phone(app, renderer) as (page, base):
            async def minimize(seconds=0):
                await page.evaluate("document.documentElement.style.setProperty('--tg-viewport-stable-height', '56px')")
                await page.set_viewport_size({"width": 390, "height": 56})
                await page.wait_for_timeout(200 + seconds * 1000)
                await page.set_viewport_size({"width": 390, "height": 760})
                await page.wait_for_timeout(200)

            await page.goto(base + "/app")
            await page.fill("#text", "10003")
            await page.select_option("#year", str(YEAR))
            await page.click("form button")
            await page.click("#sub")
            await minimize(1.6)                                               # вернулись без подписки: просим снова
            await page.wait_for_selector("text=подпишись на @nicks")
            assert not f.api_hits
            await until_async(lambda: page.evaluate("!making"))
            await page.click("#sub")
            f.members[5] = "member"
            await minimize(1.6)                                               # подписались: рекап открылся сам
            await page.wait_for_selector("#screen[alt^='Экран 1 ']")
            await page.wait_for_timeout(1200)

            await page.click("#next")
            await minimize()
            assert await page.evaluate("document.querySelector('#show').offsetHeight") == 760
            await page.click("#next")
            await page.wait_for_selector("#screen[alt^='Экран 3 ']")
            for _ in range(2):                                                # с третьего назад на последний
                await page.click("#prev")
            assert not await page.is_visible("#channel")
            await page.click("#prev")
            await page.wait_for_selector("#channel")
            place = await page.locator("#channel").bounding_box()             # кнопка пульсирует, поэтому жмём по координатам
            await page.mouse.click(place["x"] + place["width"] / 2, place["y"] + place["height"] / 2)
            assert (await page.evaluate("Telegram.WebApp.calls"))[-1] == ["link", "https://t.me/nicks"]
            assert await page.evaluate("now === recap.count")                 # кнопка не листает
            for _ in range(3):
                await page.click("#next")
            await page.wait_for_selector("#screen[alt^='Экран 3 ']")
            await until_async(lambda: page.evaluate("!move && document.querySelector('#play').hidden"))
            await page.reload()                                               # телефон выгрузил приложение
            await page.wait_for_selector("#screen[alt^='Экран 3 ']")


async def until_async(fn, seconds=6):
    for _ in range(seconds * 20):
        if await fn():
            return
        await asyncio.sleep(.05)
    raise AssertionError("не дождались")


async def test_web_app_outside_phone(tmp_path, monkeypatch):
    async with world(tmp_path, monkeypatch, domain="recap.test") as (f, app, renderer):
        f.players[10003] = ("ok", matches(1, 60, YEAR))
        card = await app.make(5, 10003, YEAR)
        async with phone(app, renderer, "tdesktop") as (page, base):
            await page.goto(f"{base}/app?c={card.token}")
            await page.click("#story")
            await page.wait_for_selector("text=выкладываются с телефона")
        async with phone(app, renderer, "ios", premium=True) as (page, base):
            await page.goto(f"{base}/app?c={card.token}")
            await page.click("#story")
            assert (await page.evaluate("Telegram.WebApp.calls"))[0][2]["widget_link"]["url"] == "https://t.me/recap_bot"


async def test_web_app_refuses_strangers(tmp_path, monkeypatch):
    async with world(tmp_path, monkeypatch, domain="recap.test") as (f, app, _), TestServer(Site(app).app) as server, aiohttp.ClientSession() as http:
        f.players[10003] = ("ok", matches(1, 60, YEAR))
        card = await app.make(5, 10003, YEAR)
        good = signed()
        async with http.get(server.make_url(f"/i/{card.token}/1.webp")) as r:
            small = await r.read()
            assert r.content_type == "image/webp" and Image.open(io.BytesIO(small)).size == (864, 1536)
        for init in ("", "user=1", signed(token="2:y"), signed(age=2 * 86400), good.replace("%3A+5", "%3A+6")):
            for path in ("/share", "/make"):
                async with http.post(server.make_url(path), json={"init": init, "token": card.token, "n": 1, "text": "10003"}) as r:
                    assert r.status == 403
        for body in (b"", b"[]", b"null"):
            async with http.post(server.make_url("/share"), data=body) as r:
                assert r.status == 403
        for token, n in ((card.token, 99), (card.token, 0), (card.token, "x"), ("nope", 1), (None, None)):
            async with http.post(server.make_url("/share"), json={"init": good, "token": token, "n": n}) as r:
                assert r.status == 404
        f.fail_send = True                                                    # человек не нажимал /start: отправляем по ссылке
        async with http.post(server.make_url("/share"), json={"init": good, "token": card.token, "n": 1}) as r:
            assert r.status == 200 and "https://recap.test/i/" in f.calls[-1][1]["result"]
        f.fail_send = False
        app.cards.remember(card, "photos", {1: "stale"})
        f.forget_files = True                                                 # Telegram забыл файл: загружаем заново
        async with http.post(server.make_url("/share"), json={"init": good, "token": card.token, "n": 2}) as r:
            assert r.status == 200 and app.cards.get(card.token).photos[1] not in (None, "stale")
        for path in (f"/i/{card.token}/99.jpg", f"/i/{card.token}/0.jpg", "/i/AAAAAAAAAAAA/1.jpg", f"/i/{card.token}/99.webp", "/i/AAAAAAAAAAAA/1.webp", "/i/..%2f..%2fbot.db/1.jpg", "/fonts/../../config.py"):
            async with http.get(server.make_url("").with_path("/", encoded=True).join(__import__("yarl").URL(path, encoded=True))) as r:
                assert r.status in (403, 404)


async def test_errors_and_limits(tmp_path, monkeypatch):
    async with world(tmp_path, monkeypatch, daily_limit=1) as (f, app, _):
        f.players[1001] = ("Закрытый", [])
        f.players[10002] = ("a & <b>", matches(1, 5, YEAR))
        f.players[10003] = ("ok", matches(1, 30, YEAR))
        for text, want in (("привет", "Не вижу"), ("dotabuff.com/players/1001", "закрыта история"), (f"10002 {YEAR}", "хотя бы 20"),
                           ("10003 2011", "Могу собрать"), ("10003 2099", "Могу собрать"), ("/tz", "часовой пояс")):
            n = len(texts(f))
            f.say(text)
            await until(lambda: any(want in t for t in texts(f)[n:]))
            await until(lambda: not app.busy)
        f.press("tz:7")
        await until(lambda: any("UTC+7" in t for t in texts(f)))
        assert app.store.tz(5, 3) == 7
        for junk in ("tz:zzz", "tz:999", "r:1", "r:a:b"):
            f.press(junk)
        assert app.store.tz(5, 3) == 7
        f.say(f"10003 {YEAR}")                                                # ошибки выше лимит не потратили
        await until(lambda: cards(f))
        await until(lambda: not app.busy)
        f.say(f"10003 {YEAR - 1}")
        await until(lambda: any("лимит" in t for t in texts(f)), 3)


async def test_new_bot_makes_its_own_pictures(tmp_path, monkeypatch):
    """Сменили токен на той же папке: на картинках не должно остаться имени прошлого бота."""
    async with world(tmp_path, monkeypatch) as (f, app, _):
        f.players[10003] = ("ok", matches(1, 60, YEAR))
        old = await app.make(5, 10003, YEAR)
        assert (await app.make(5, 10003, YEAR)).token == old.token
        app.name = "other_bot"
        assert (await app.make(5, 10003, YEAR)).token != old.token


async def test_nicks_reach_the_slide(tmp_path, monkeypatch):
    async with world(tmp_path, monkeypatch, channel="@nicks") as (f, app, renderer):
        n = app.service.nicks
        assert await n.load() is False and n.pick("x") == nicks.SPARE        # канал не открылся
        f.posts = [f"Nick_{i}" for i in range(1, 51)]
        assert await n.load() is True
        assert f.pages_seen == ["", "", "31", "11", "1"] and len(n.pool) == 50
        f.posts = []
        assert await n.load() is False and len(n.pool) == 50                 # прежние ники остаются
        seen, html = [], renderer.html

        async def spy(slides):
            seen.append(slides[-1].data["nicks"])
            return await html(slides)

        monkeypatch.setattr(renderer, "html", spy)
        for who in (10001, 10002):
            f.players[who] = ("ok", matches(who, 60, YEAR))
            await app.service.recap(who, YEAR, 3)
        assert seen[0] != seen[1] and all(x in n.pool for four in seen for x in four)


async def test_channel_gate(tmp_path, monkeypatch):
    async with world(tmp_path, monkeypatch, channel="@nicks") as (f, app, _):
        f.players[10003] = ("ok", matches(1, 200, YEAR) + matches(2, 100, YEAR - 1))
        f.say("/start")
        await until(lambda: any("@nicks" in t for t in texts(f)))
        f.say(f"10003 {YEAR}")
        await until(lambda: any("подпишись на @nicks" in t for t in texts(f)))
        ask = next(d["reply_markup"] for m, d in f.calls if m == "sendMessage" and "подпишись" in d["text"])
        assert "https://t.me/nicks" in ask and f"s:10003:{YEAR}" in ask
        await until(lambda: not app.busy)
        alerts = lambda: [d for m, d in f.calls if m == "answerCallbackQuery" and "Пока не вижу" in d.get("text", "")]
        f.press(f"s:10003:{YEAR}")                          # нажал «Готово», но не подписался
        await until(alerts)
        assert not cards(f) and not f.api_hits                # до подписки OpenDota не трогаем
        f.members[5] = "member"
        f.press(f"s:10003:{YEAR}")
        await until(lambda: cards(f))
        assert "1 из 14" in cards(f)[0]["reply_markup"] and "https://t.me/nicks" in cards(f)[0]["reply_markup"]

        await until(lambda: not app.busy)
        f.members[5] = "left"                                 # отписался: готовый рекап тоже закрыт
        f.say(f"10003 {YEAR}")
        await until(lambda: sum("подпишись" in t for t in texts(f)) == 2)
        assert len(cards(f)) == 1


@pytest.mark.parametrize("status, ok", [("creator", True), ("administrator", True), ("member", True), ("restricted-in", True),
                                        ("restricted-out", False), ("left", False), ("kicked", False)])
async def test_member_statuses(tmp_path, monkeypatch, status, ok):
    async with world(tmp_path, monkeypatch, channel="@nicks") as (f, app, _):
        f.members[5] = status
        assert await app.is_member(5) is ok


async def test_no_check_no_recap(tmp_path, monkeypatch):
    """Бота нет в администраторах: подписку не проверить, значит, рекапа нет ни в чате, ни в приложении."""
    async with world(tmp_path, monkeypatch, channel="@nicks", domain="recap.test") as (f, app, renderer):
        f.players[10003] = ("ok", matches(1, 60, YEAR))
        f.members[5], f.can_see_members = "member", False
        f.say(f"10003 {YEAR}")
        await until(lambda: any("проверить подписку" in t for t in texts(f)))
        f.press(f"s:10003:{YEAR}")
        await until(lambda: any(m == "answerCallbackQuery" and "проверить подписку" in d.get("text", "") for m, d in f.calls))
        async with phone(app, renderer) as (page, base):
            await page.goto(base + "/app")
            await page.fill("#text", "10003")
            await page.click("form button")
            await page.wait_for_selector("text=проверить подписку")
        assert not cards(f) and not f.api_hits
        f.can_see_members = True                              # добавили в администраторы: перезапуск не нужен
        f.say(f"10003 {YEAR}")
        await until(lambda: cards(f))


@pytest.mark.parametrize("nick", ["Ж" * 32, "W" * 32, "очень длинный ник из слов дота", "天鸽 🐸 ひらがな", "A-B-C-D-E-F-G-H"])
async def test_layout_survives_nicks(tmp_path, monkeypatch, nick):
    async with world(tmp_path, monkeypatch) as (f, app, renderer):
        f.players[777] = (nick, matches(3, 400, YEAR, heroes=40) + matches(4, 300, YEAR - 1, focus=0))
        recap = await app.service.recap(777, YEAR, 3)
        assert len(recap.images) >= 11 and min(renderer.last_scale) > .8
        (tmp_path / "cover.jpg").write_bytes(recap.images[0][1])
