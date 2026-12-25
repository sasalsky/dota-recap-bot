"""Готовые рекапы: картинки лежат на диске, остальное в SQLite."""
import json
import logging
import re
import secrets
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from .store import Store

log = logging.getLogger(__name__)
KEEP = 3 * 86400          # сколько храним картинки: столько работают листание и «В историю»
TOKEN = re.compile(r"[A-Za-z0-9_-]{12}")


@dataclass
class Card:
    token: str
    account: int
    year: int
    caption: str
    names: list[str]            # имена файлов по порядку экранов
    photos: list[str | None]    # file_id в Telegram, когда экран уже отправляли
    docs: list[str | None]
    dir: Path

    def __len__(self):
        return len(self.names)

    def path(self, i: int) -> Path:
        return self.dir / f"{i + 1:02}.jpg"


class Cards:
    def __init__(self, store: Store, folder: Path, limit_gb: float = 5):
        self.db, self.folder, self.limit = store.db, folder, limit_gb * 2**30
        folder.mkdir(parents=True, exist_ok=True)
        self.db.execute("""create table if not exists cards(token text primary key, key text not null, account integer not null, year integer not null,
                           caption text not null, names text not null, photos text not null, docs text not null, made real not null, until real not null)""")

    def add(self, key: str, account: int, year: int, caption: str, images: list[tuple[str, bytes]], ttl: float) -> Card:
        self.clean()
        token = secrets.token_urlsafe(9)
        names, empty, now = [n for n, _ in images], [None] * len(images), time.time()
        card = Card(token, account, year, caption, names, empty, list(empty), self.folder / token)
        card.dir.mkdir()
        for i, (_, raw) in enumerate(images):
            card.path(i).write_bytes(raw)
        self.db.execute("insert into cards values(?,?,?,?,?,?,?,?,?,?)", (token, key, account, year, caption, json.dumps(names),
                                                                        json.dumps(empty), json.dumps(empty), now, now + min(ttl, KEEP - 86400)))
        return card

    def _one(self, where: str, *args) -> Card | None:
        row = self.db.execute(f"select token, account, year, caption, names, photos, docs from cards where {where} order by made desc limit 1", args).fetchone()
        return Card(*row[:4], *map(json.loads, row[4:]), self.folder / row[0]) if row else None

    def get(self, token: str) -> Card | None:
        return self._one("token=?", token) if TOKEN.fullmatch(token) else None

    def fresh(self, key: str) -> Card | None:
        card = self._one("key=? and until>?", key, time.time())
        return card if card and card.path(0).exists() else None

    def remember(self, card: Card, kind: str, ids: dict[int, str]) -> None:
        """Запоминаем file_id, чтобы второй раз файл не загружать."""
        row = self.db.execute(f"select {kind} from cards where token=?", (card.token,)).fetchone()
        have = json.loads(row[0]) if row else getattr(card, kind)
        for i, file_id in ids.items():
            have[i] = file_id
        setattr(card, kind, have)
        self.db.execute(f"update cards set {kind}=? where token=?", (json.dumps(have), card.token))

    def forget(self, card: Card, kind: str) -> None:
        self.remember(card, kind, {i: None for i in range(len(card))})

    def clean(self) -> None:
        """Старое удаляем, а если место всё равно кончается, то самое давнее."""
        dirs = sorted((d.stat().st_mtime, d) for d in self.folder.iterdir() if d.is_dir())
        size = {d: sum(f.stat().st_size for f in d.iterdir()) for _, d in dirs}
        total = sum(size.values())
        for made, d in dirs:
            if made < time.time() - KEEP or total > self.limit:
                shutil.rmtree(d, ignore_errors=True)
                total -= size[d]
        self.db.execute("delete from cards where made<?", (time.time() - 30 * 86400,))
