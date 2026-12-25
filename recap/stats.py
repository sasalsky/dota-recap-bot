"""Считаем статистику года. Никаких текстов и картинок, только числа."""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from math import sqrt


@dataclass
class Match:
    id: int
    at: datetime
    won: bool
    hero: int
    sec: int
    mode: int
    ranked: bool
    k: int
    d: int
    a: int
    gpm: int
    lh: int
    dmg: int
    tower: int
    items: frozenset[int]
    allies: dict[int, int | None]   # герой -> игрок (None, если профиль закрыт)
    enemies: set[int]


def load(raw: list[dict], tz: int) -> list[Match]:
    zone, out = timezone(timedelta(hours=tz)), []
    for m in raw:
        if m.get("radiant_win") is None or not m.get("hero_id"):
            continue
        slot = m["player_slot"]
        allies, enemies = {}, set()
        for s, p in (m.get("heroes") or {}).items():
            if int(s) == slot or not p.get("hero_id"):
                continue
            if (int(s) < 128) == (slot < 128):
                allies[p["hero_id"]] = p.get("account_id")
            else:
                enemies.add(p["hero_id"])
        n = lambda key: m.get(key) or 0
        out.append(Match(
            m["match_id"], datetime.fromtimestamp(m["start_time"], zone), m["radiant_win"] == (slot < 128),
            m["hero_id"], n("duration"), n("game_mode"), n("lobby_type") == 7, n("kills"), n("deaths"), n("assists"), n("gold_per_min"),
            n("last_hits"), n("hero_damage"), n("tower_damage"),
            frozenset(n(f"item_{i}") for i in range(6)) - {0}, allies, enemies))
    return sorted(out, key=lambda m: m.at)


@dataclass
class Line:
    """Набор матчей с общей чертой: герой, предмет, час, тиммейт."""
    n: int = 0
    w: int = 0
    sec: int = 0
    k: int = 0
    d: int = 0
    a: int = 0

    def add(self, m: Match):
        self.n += 1; self.w += m.won; self.sec += m.sec
        self.k += m.k; self.d += m.d; self.a += m.a

    @property
    def wr(self) -> float:
        return self.w / self.n if self.n else 0.0

    @property
    def kda(self) -> float:
        return (self.k + self.a) / max(1, self.d)

    def z(self, base: float) -> float:
        """Насколько винрейт отличается от обычного, в сигмах."""
        base = min(max(base, .05), .95)
        return (self.w - self.n * base) / sqrt(self.n * base * (1 - base)) if self.n else 0.0


def split(ms: list[Match], keys) -> dict:
    out = defaultdict(Line)
    for m in ms:
        for key in keys(m):
            out[key].add(m)
    return dict(out)


def ranked(lines: dict) -> list[tuple]:
    return sorted(lines.items(), key=lambda kv: (-kv[1].n, -kv[1].sec, kv[0]))


@dataclass
class Streak:
    n: int = 0
    first: date | None = None
    last: date | None = None


def streak(ms: list[Match], won: bool) -> Streak:
    best, cur = Streak(), Streak()
    for m in ms:
        if m.won != won:
            cur = Streak()
            continue
        cur = Streak(cur.n + 1, cur.first or m.at.date(), m.at.date())
        if cur.n > best.n:
            best = cur
    return best


@dataclass
class Year:
    account: int
    nick: str
    year: int
    ms: list[Match]
    prev: list[Match]
    until: date
    names: dict[int, str] = field(default_factory=dict)

    def __post_init__(self):
        ms = self.ms
        self.total = split(ms, lambda m: [0]).get(0, Line())
        self.days = Counter(m.at.date() for m in ms)
        self.months = split(ms, lambda m: [m.at.month])
        self.hours = split(ms, lambda m: [m.at.hour])
        self.modes = Counter(m.mode for m in ms)
        self.heroes = ranked(split(ms, lambda m: [m.hero]))
        self.prev_heroes = Counter(m.hero for m in self.prev)
        self.items = split(ms, lambda m: m.items)
        self.enemy = split(ms, lambda m: m.enemies)
        self.ally = split(ms, lambda m: m.allies)
        self.mates = [(a, l) for a, l in ranked(split(ms, lambda m: {a for a in m.allies.values() if a}))
                      if l.n >= 5 and a in self.names and a != self.account]
        self.wins, self.losses = streak(ms, True), streak(ms, False)
        self.curve = [0]
        for m in ms:
            self.curve.append(self.curve[-1] + (1 if m.won else -1))

    def part(self, *hours) -> Line:
        out = Line()
        for h in hours:
            if l := self.hours.get(h):
                for f in ("n", "w", "sec", "k", "d", "a"):
                    setattr(out, f, getattr(out, f) + getattr(l, f))
        return out

    def longest_break(self) -> tuple[int, date | None]:
        """Самый долгий перерыв: дней без игр и первый день без игр."""
        ds = sorted(self.days)
        gaps = [((b - a).days - 1, a + timedelta(days=1)) for a, b in zip(ds, ds[1:])]
        return max(gaps, key=lambda g: g[0], default=(0, None))


def build(account: int, nick: str, year: int, raw: list[dict], names: dict[int, str], tz: int, today: date) -> Year:
    ms = load(raw, tz)
    return Year(account, nick, year, [m for m in ms if m.at.year == year], [m for m in ms if m.at.year == year - 1],
                min(date(year, 12, 31), today), names)
