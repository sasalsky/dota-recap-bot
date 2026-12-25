"""SQLite: часовые пояса и дневные лимиты."""
import sqlite3
import time
from pathlib import Path


class Store:
    def __init__(self, path: Path):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.executescript("""
            create table if not exists tz(user integer primary key, hours integer not null);
            create table if not exists used(user integer not null, day integer not null, n integer not null, primary key(user, day));
        """)

    def tz(self, user: int, default: int) -> int:
        row = self.db.execute("select hours from tz where user=?", (user,)).fetchone()
        return row[0] if row else default

    def set_tz(self, user: int, hours: int) -> None:
        self.db.execute("insert or replace into tz values(?,?)", (user, hours))

    def spend(self, user: int, limit: int) -> bool:
        """Списываем одну попытку. False, если на сегодня всё."""
        day = int(time.time() // 86400)
        self.db.execute("delete from used where day<?", (day,))
        n = (self.db.execute("select n from used where user=? and day=?", (user, day)).fetchone() or (0,))[0]
        if n >= limit:
            return False
        self.db.execute("insert or replace into used values(?,?,?)", (user, day, n + 1))
        return True

    def refund(self, user: int) -> None:
        self.db.execute("update used set n=n-1 where user=? and day=? and n>0", (user, int(time.time() // 86400)))
