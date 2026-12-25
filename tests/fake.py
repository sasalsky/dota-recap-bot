"""Выдуманный игрок и поддельные OpenDota и Telegram. Настоящих данных в тестах нет."""
import hashlib
import hmac
import json
import random
import time
from datetime import datetime, timezone
from urllib.parse import urlencode

from aiogram.methods import GetMe
from aiogram.types import ChatMemberAdministrator, ChatMemberBanned, ChatMemberLeft, ChatMemberMember, ChatMemberOwner, ChatMemberRestricted
from aiohttp import web

HEROES = [("Pudge", "pudge", "str", ["Disabler"]), ("Sniper", "sniper", "agi", ["Carry"]), ("Lina", "lina", "int", ["Support"]),
          ("Mirana", "mirana", "all", ["Carry"]), ("Axe", "axe", "str", ["Initiator"]), ("Совсем Новый", "brand_new", "agi", ["Carry"])] + [
          (f"Hero {i}", f"hero_{i}", "int", ["Nuker"]) for i in range(7, 41)]
CONST_HEROES = {str(i): {"localized_name": n, "name": f"npc_dota_hero_{k}", "primary_attr": a, "roles": r,
                         "attack_type": "Ranged" if i % 2 else "Melee"}
                for i, (n, k, a, r) in enumerate(HEROES, 1)}
CONST_ITEMS = {f"item_{i}": {"id": i, "dname": f"Item {i}", "cost": 1000 + i, "qual": "epic"} for i in range(1, 30)}
CONST_ITEMS["ward_observer"] = {"id": 30, "dname": "Observer Ward", "cost": 50, "qual": "consumable"}


def matches(seed: int, n: int, year: int, win=.5, hours=None, heroes=20, focus=.3, mates=3, empty=False) -> list[dict]:
    r = random.Random(seed)
    start = datetime(year, 1, 2, tzinfo=timezone.utc).timestamp()
    out = []
    for i in range(n):
        at = int(start + r.randrange(0, 350) * 86400 + (r.choice(hours) if hours else r.randrange(24)) * 3600 + r.randrange(3000))
        slot = r.choice([0, 3, 128, 131])
        others = r.sample(range(1, 41), 10)
        hero = 1 if r.random() < focus else r.randrange(1, heroes + 1)
        table = {}
        for s, h in zip([0, 1, 2, 3, 4, 128, 129, 130, 131, 132], others):
            table[str(s)] = {"hero_id": h}
            if mates and (s < 128) == (slot < 128) and r.random() < .2:
                table[str(s)]["account_id"] = 1000 + r.randrange(mates)
        table[str(slot)] = {"hero_id": hero, "account_id": 777}
        won = r.random() < win
        f = (lambda a, b: 0) if empty else r.randint
        out.append({"match_id": seed * 10**6 + i, "player_slot": slot, "radiant_win": won == (slot < 128), "start_time": at,
                    "hero_id": hero, "duration": r.randint(900, 4000), "game_mode": r.choice([22, 23, 23]), "kills": f(0, 25),
                    "deaths": f(0, 15), "assists": f(0, 30), "gold_per_min": f(300, 1500), "last_hits": f(10, 400),
                    "hero_damage": f(5000, 90000), "tower_damage": f(0, 9000), "heroes": table,
                    **{f"item_{j}": f(0, 30) for j in range(6)}})
    return out


MEMBER = {"creator": ChatMemberOwner, "administrator": ChatMemberAdministrator, "member": ChatMemberMember,
          "restricted": ChatMemberRestricted, "left": ChatMemberLeft, "kicked": ChatMemberBanned}


class Fakes:
    """Один веб-сервер изображает и OpenDota, и Telegram."""

    def __init__(self):
        self.players: dict[int, tuple[str | None, list]] = {}
        self.updates: list[dict] = []
        self.calls: list[tuple[str, dict]] = []
        self.api_hits: list[str] = []
        self.forget_files = False
        self.fail_send = False
        self.webhook = ""                         # чужой сервис, куда Telegram шлёт сообщения
        self.members: dict[int, str] = {}          # пользователь -> статус в канале
        self.can_see_members = True
        self.posts: list[str] = []                 # посты канала, новые в конце
        self.pages_seen: list[str] = []
        self.app = web.Application(client_max_size=2**27)
        self.app.router.add_route("*", "/api/{path:.*}", self.opendota)
        self.app.router.add_get("/s/{channel}", self.channel)
        self.app.router.add_route("*", "/bot{token}/{method}", self.telegram)

    async def opendota(self, req):
        path = req.match_info["path"]
        self.api_hits.append(path)
        if path.startswith("constants/"):
            return web.json_response(CONST_HEROES if path.endswith("heroes") else CONST_ITEMS)
        _, account, *what = path.split("/")
        nick, ms = self.players.get(int(account), (None, []))
        if not what:
            return web.json_response({"profile": {"account_id": int(account), "personaname": nick}})
        if what[0] == "matches":
            return web.json_response(ms)
        if what[0] == "peers":
            return web.json_response([{"account_id": 1000 + i, "personaname": n} for i, n in enumerate(["<img src=x>", "Вася", "🐸 kek"])])
        return web.json_response({})

    async def channel(self, req):
        """Страница t.me/s/<канал>: по 20 постов, старые через ?before=."""
        self.pages_seen.append(req.query.get("before", ""))
        if not self.posts:
            return web.Response(status=502)
        end = int(req.query.get("before") or len(self.posts) + 1)
        return web.Response(content_type="text/html", text="".join(
            f'<div data-post="nicks/{i}"><div class="tgme_widget_message_text js-message_text" dir="auto">{self.posts[i - 1]}</div></div>'
            for i in range(max(1, end - 20), end)))

    async def telegram(self, req):
        method = req.match_info["method"]
        data = {k: v.file.read() if hasattr(v, "file") else v for k, v in (await req.post()).items()}
        chat = {"id": int(data["chat_id"]) if str(data.get("chat_id", "")).lstrip("-").isdigit() else 1, "type": "private"}
        msg = lambda i, **kw: {"message_id": i, "date": 0, "chat": chat, **kw}
        if method == "getUpdates":
            if self.webhook:
                return web.json_response({"ok": False, "error_code": 409, "description": "Conflict: can't use getUpdates method while webhook is active"}, status=409)
            out, self.updates = self.updates, []
            if not out:
                import asyncio
                await asyncio.sleep(.05)
            return web.json_response({"ok": True, "result": out})
        if "reply_markup" in data:                # кириллицу в кнопках приводим к обычному виду
            data["reply_markup"] = json.dumps(json.loads(data["reply_markup"]), ensure_ascii=False)
        self.calls.append((method, data))
        if method == "getMe":
            return web.json_response({"ok": True, "result": {
                **{k: False for k, v in GetMe.__returning__.model_fields.items() if v.is_required()},
                "id": 1, "is_bot": True, "first_name": "b", "username": "recap_bot", "supports_inline_queries": True}})
        if method == "getWebhookInfo":
            return web.json_response({"ok": True, "result": {"url": self.webhook, "has_custom_certificate": False, "pending_update_count": 0}})
        if method == "deleteWebhook":
            self.webhook = ""
        if method == "getChatMember":
            if not self.can_see_members:
                return web.json_response({"ok": False, "error_code": 400, "description": "Bad Request: member list is inaccessible"}, status=400)
            who = int(data["user_id"])
            status, _, inside = self.members.get(who, "left").partition("-")
            extra = {k: False for k, v in MEMBER[status].model_fields.items() if v.is_required() and k not in ("user", "status")}
            if "until_date" in extra:
                extra["until_date"] = 0
            if status == "restricted":
                extra["is_member"] = inside == "in"
            return web.json_response({"ok": True, "result": {**extra, "status": status, "user": {"id": who, "is_bot": False, "first_name": "U"}}})
        if method == "sendMediaGroup":
            media = json.loads(data["media"])
            if self.forget_files and not media[0]["media"].startswith("attach://"):
                return web.json_response({"ok": False, "error_code": 400, "description": "Bad Request: wrong file identifier"}, status=400)
            kind = media[0]["type"]
            file = lambda i: {"file_id": f"{kind}-{len(self.calls)}-{i}", "file_unique_id": "u", "width": 1, "height": 1}
            return web.json_response({"ok": True, "result": [
                msg(i, **({"photo": [file(i)]} if kind == "photo" else {"document": file(i)})) for i in range(len(media))]})
        if method == "sendPhoto" and self.fail_send:
            return web.json_response({"ok": False, "error_code": 403, "description": "Forbidden: bot can't initiate conversation with a user"}, status=403)
        if method in ("sendPhoto", "editMessageMedia"):
            raw = data.get("photo") or json.loads(data["media"])["media"]
            if self.forget_files and isinstance(raw, str) and not raw.startswith("attach://"):
                return web.json_response({"ok": False, "error_code": 400, "description": "Bad Request: wrong file identifier"}, status=400)
            return web.json_response({"ok": True, "result": msg(500, photo=[{"file_id": f"photo-{len(self.calls)}", "file_unique_id": "u", "width": 1, "height": 1}])})
        if method == "savePreparedInlineMessage":
            if self.forget_files and json.loads(data["result"]).get("photo_file_id") == "stale":
                return web.json_response({"ok": False, "error_code": 400, "description": "Bad Request: wrong file identifier"}, status=400)
            return web.json_response({"ok": True, "result": {"id": "prepared-1", "expiration_date": 0}})
        if method in ("sendMessage", "editMessageText"):
            return web.json_response({"ok": True, "result": msg(500, text=data.get("text", ""))})
        return web.json_response({"ok": True, "result": True})

    def say(self, text: str, user=5):
        who = {"id": user, "is_bot": False, "first_name": "U"}
        ent = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}] if text.startswith("/") else []
        self.updates.append({"update_id": len(self.calls) + 10**6 + len(self.updates), "message": {
            "message_id": 7, "date": 0, "chat": {"id": user, "type": "private"}, "from": who, "text": text, "entities": ent}})

    def press(self, data: str, user=5):
        self.updates.append({"update_id": len(self.calls) + 2 * 10**6, "callback_query": {
            "id": "1", "from": {"id": user, "is_bot": False, "first_name": "U"}, "chat_instance": "1", "data": data,
            "message": {"message_id": 500, "date": 1, "chat": {"id": user, "type": "private"}, "text": "x"}}})

    def ask(self, text: str, user=5):
        """Человек выбрал чат после «Отправить другу»."""
        self.updates.append({"update_id": len(self.calls) + 3 * 10**6, "inline_query": {
            "id": "1", "from": {"id": user, "is_bot": False, "first_name": "U"}, "query": text, "offset": ""}})


def signed(user=5, token="1:x", age=0, premium=False) -> str:
    """Подпись, с которой Telegram открывает приложение."""
    data = {"auth_date": str(int(time.time()) - age), "query_id": "q",
            "user": json.dumps({"id": user, "first_name": "U", "is_premium": premium})}
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    data["hash"] = hmac.new(secret, "\n".join(f"{k}={v}" for k, v in sorted(data.items())).encode(), hashlib.sha256).hexdigest()
    return urlencode(data)
