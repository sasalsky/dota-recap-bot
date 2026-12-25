"""Превращаем сценарий в картинки 1080×1920."""
import asyncio
import io
import logging
import re
from pathlib import Path

import aiohttp
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from PIL import Image
from playwright.async_api import Browser, async_playwright

from . import svg
from .story import Slide

log = logging.getLogger(__name__)
HERE = Path(__file__).parent
CDN = "https://cdn.cloudflare.steamstatic.com/apps/dota2"
ORIGIN = "http://recap.local"
W, H, SCALE = 432, 768, 2.5
KEY = re.compile(r"[a-z0-9_]+")
MIME = {".webp": "image/webp", ".png": "image/png", ".woff2": "font/woff2", ".css": "text/css"}


def _cutout(raw: bytes, dest: Path) -> None:
    """Убираем полупрозрачное свечение по краям и пустые поля."""
    img = Image.open(io.BytesIO(raw)).convert("RGBA")
    alpha = img.getchannel("A").point(lambda v: 0 if v < 150 else min(255, int((v - 150) * 2.43)))
    img.putalpha(alpha)
    img = img.crop(alpha.point(lambda v: 255 if v > 90 else 0).getbbox())
    img.thumbnail((900, 900))
    _save(dest, lambda f: img.save(f, "WEBP", quality=84))


def _save(dest: Path, write) -> None:
    tmp = dest.with_suffix(".tmp")
    with tmp.open("wb") as f:
        write(f)
    tmp.replace(dest)


class Renderer:
    def __init__(self, session: aiohttp.ClientSession, cache: Path, workers: int, chromium: str = ""):
        self.http, self.cache, self.chromium = session, cache, chromium
        for d in ("hero", "item"):
            (cache / d).mkdir(parents=True, exist_ok=True)
        self.bot = ""                 # имя бота внизу каждого экрана
        self.slots = asyncio.Semaphore(workers)
        self._start = asyncio.Lock()
        self._pw, self._browser = None, None
        self.template = Environment(loader=FileSystemLoader(HERE / "templates"), autoescape=True,
                                    undefined=StrictUndefined).get_template("recap.html.j2")

    async def _ready(self) -> Browser:
        async with self._start:
            if not self._browser or not self._browser.is_connected():
                self._pw = self._pw or await async_playwright().start()
                self._browser = await self._pw.chromium.launch(executable_path=self.chromium or None, args=["--disable-dev-shm-usage"])    # /dev/shm на хостингах бывает всего 64 МБ
            return self._browser

    async def close(self):
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()

    async def _image(self, kind: str, key: str) -> str | None:
        """Качаем картинку один раз и кладём на диск. Если её нет, слайд выйдет без неё."""
        if not KEY.fullmatch(key):
            return None
        file = self.cache / kind / (key + (".webp" if kind == "hero" else ".png"))
        if file.exists():
            return key
        url = f"{CDN}/videos/dota_react/heroes/renders/{key}.png" if kind == "hero" else f"{CDN}/images/dota_react/items/{key}.png"
        try:
            async with self.http.get(url, timeout=aiohttp.ClientTimeout(total=30)) as r:
                r.raise_for_status()
                raw = await r.read()
            if kind == "hero":
                await asyncio.to_thread(_cutout, raw, file)
            else:
                _save(file, lambda f: f.write(raw))
            return key
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, TypeError) as e:
            log.warning("нет картинки %s/%s: %s", kind, key, type(e).__name__)
            return None

    async def html(self, slides: list[Slide]) -> str:
        heroes, items = set(), set()
        for s in slides:
            heroes |= {s.art, *s.data.get("art", [])}
            heroes |= {p["art"] for p in s.data["pair"]} if s.kind == "duo" else set()
            for r in s.data.get("rows", []):
                heroes.add(r["art"]); items.add(r["item"])
        # недостающие поля data в шаблоне считаем пустыми
        for s in slides:
            s.data.setdefault("pair", []); s.data.setdefault("pair_first", False)
        have = await asyncio.gather(*(self._image("hero", k) for k in heroes if k))
        got = await asyncio.gather(*(self._image("item", k) for k in items if k))
        return self.template.render(slides=slides, svg=svg, bot=self.bot, images=set(have) - {None}, item_images=set(got) - {None})

    async def _serve(self, route, page_html: str):
        """Страница видит только наши файлы. В интернет ей нельзя."""
        url = route.request.url
        path = url.removeprefix(ORIGIN)
        if url == ORIGIN + "/":
            return await route.fulfill(body=page_html, content_type="text/html; charset=utf-8")
        if m := re.fullmatch(r"/(hero|item|fonts)/([a-z0-9_-]+\.(?:webp|png|woff2|css))", path):
            file = (HERE / "assets" if m[1] == "fonts" else self.cache) / m[1] / m[2]
            if file.exists():
                return await route.fulfill(body=file.read_bytes(), content_type=MIME[file.suffix])
        await route.abort()

    async def render(self, slides: list[Slide]) -> list[bytes]:
        page_html = await self.html(slides)
        async with self.slots:
            browser = await self._ready()
            context = await browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=SCALE,
                                                java_script_enabled=False)
            try:
                page = await context.new_page()
                page.set_default_timeout(30_000)
                await page.route("**/*", lambda r: self._serve(r, page_html))
                await page.goto(ORIGIN + "/", wait_until="load")
                await page.evaluate("document.fonts.ready.then(() => 0)")
                # если текста вышло больше обычного, слегка ужимаем слайд
                shrunk = await page.evaluate("""h => [...document.querySelectorAll('section')].map(s => {
                    const e = s.querySelector('.in'), k = Math.min(1, (h - parseFloat(getComputedStyle(s).paddingBottom)) / e.scrollHeight);
                    if (k < 1) e.style.transform = `scale(${k})`;
                    return k})""", H)
                if min(shrunk) < .85:
                    log.warning("слайд сильно ужат: %s", [round(k, 2) for k in shrunk])
                self.last_scale = shrunk
                sections = page.locator("section")
                return [await sections.nth(i).screenshot(type="jpeg", quality=93) for i in range(len(slides))]
            finally:
                await context.close()
