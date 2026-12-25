"""Клиент OpenDota: профиль, матчи, тиммейты, справочники героев и предметов."""
import asyncio
import json
import logging
import time
from datetime import date
from pathlib import Path

import aiohttp

log = logging.getLogger(__name__)
API = "https://api.opendota.com/api"
FIELDS = ("hero_id start_time duration game_mode lobby_type kills deaths assists gold_per_min last_hits "
          "hero_damage tower_damage radiant_win player_slot item_0 item_1 item_2 item_3 item_4 item_5 heroes").split()


class OpenDotaError(Exception):
    pass


class OpenDota:
    def __init__(self, session: aiohttp.ClientSession, cache: Path, key: str = ""):
        self.http, self.cache, self.key = session, cache, key
        self.gap = 0.1 if key else 1.05  # без ключа 60 запросов в минуту
        self._lock, self._next = asyncio.Lock(), 0.0
        self._const: tuple[float, dict, dict] | None = None

    async def _call(self, path: str, params: list[tuple[str, str]] = (), method: str = "GET"):
        params = [*params, *([("api_key", self.key)] if self.key else [])]
        error = ""
        for attempt in range(4):
            async with self._lock:
                wait = self._next - time.monotonic()
                if wait > 0:
                    await asyncio.sleep(wait)
                self._next = time.monotonic() + self.gap
            try:
                async with self.http.request(method, API + path, params=params,
                                             timeout=aiohttp.ClientTimeout(total=60)) as r:
                    if r.status == 404:
                        return None
                    if r.status == 200:
                        return await r.json()
                    error = f"HTTP {r.status}"
                    if r.status == 429 and r.headers.get("x-rate-limit-remaining-day") == "0":
                        raise OpenDotaError("дневной лимит OpenDota исчерпан")
            except (aiohttp.ClientError, asyncio.TimeoutError, json.JSONDecodeError) as e:
                error = type(e).__name__  # без текста: в нём может быть адрес с ключом
            log.warning("OpenDota %s: %s, попытка %d", path, error, attempt + 1)
            await asyncio.sleep(15 if error == "HTTP 429" else 2 ** attempt)
        raise OpenDotaError(error)

    async def profile(self, account: int) -> dict | None:
        data = await self._call(f"/players/{account}")
        return (data or {}).get("profile")

    async def matches(self, account: int, since: date) -> list[dict]:
        days = (date.today() - since).days + 2
        params = [("date", str(days)), ("significant", "0"), *(("project", f) for f in FIELDS)]
        return await self._call(f"/players/{account}/matches", params) or []

    async def names(self, account: int, since: date) -> dict[int, str]:
        """Ники тех, с кем игрок часто пересекался."""
        days = (date.today() - since).days + 2
        data = await self._call(f"/players/{account}/peers", [("date", str(days)), ("significant", "0")])
        return {p["account_id"]: p["personaname"] for p in data or [] if p.get("personaname")}

    async def refresh(self, account: int) -> None:
        """Просим OpenDota перечитать историю матчей игрока."""
        await self._call(f"/players/{account}/refresh", method="POST")

    async def constants(self) -> tuple[dict[int, dict], dict[int, dict]]:
        """Герои и предметы. Обновляем раз в сутки, при сбое берём прошлую копию с диска."""
        if self._const and time.time() - self._const[0] < 86400:
            return self._const[1:]
        file = self.cache / "constants.json"
        try:
            raw = {"heroes": await self._call("/constants/heroes"), "items": await self._call("/constants/items")}
            if not raw["heroes"] or not raw["items"]:
                raise OpenDotaError("пустой справочник")
            file.write_text(json.dumps(raw))
        except OpenDotaError:
            if not file.exists():
                raise
            raw = json.loads(file.read_text())
        heroes = {int(k): {"name": v["localized_name"], "key": v["name"].removeprefix("npc_dota_hero_"),
                           "attr": v["primary_attr"], "roles": v["roles"],
                           "ranged": v.get("attack_type") == "Ranged"} for k, v in raw["heroes"].items()}
        items = {v["id"]: {"name": v["dname"], "key": k} for k, v in raw["items"].items()
                 if v.get("dname") and v.get("cost") and not k.startswith("recipe")
                 and "consumable" not in (v.get("qual") or "")}
        self._const = (time.time(), heroes, items)
        return heroes, items
