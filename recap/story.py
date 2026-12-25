"""Сценарий рекапа: какие слайды показать и что на них написать.

Род игрока неизвестен, поэтому в текстах нет «ты сыграл» и «ты сыграла».
Всё, что приходит извне (ники, названия), попадает в HTML только через Markup.format, то есть экранируется.
"""
from dataclasses import dataclass, field
from datetime import timedelta

from markupsafe import Markup

from . import archetype, ru
from .stats import Line, Match, Year, ranked

M = Markup
MIN_GAMES = 20
MODES = {1: "All Pick", 2: "Captains Mode", 3: "Random Draft", 4: "Single Draft", 5: "All Random",
         16: "Captains Draft", 18: "Ability Draft", 22: "All Pick", 23: "Turbo"}


@dataclass
class Slide:
    kind: str                 # имя макета в шаблоне
    name: str                 # для имени файла
    ground: str
    ink: str
    title: str | Markup
    text: list = field(default_factory=list)
    fine: str = ""
    art: str = ""             # ключ героя
    bands: tuple = ()         # («lanes» | «rings», цвета)
    data: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Promo:
    """Последний слайд: канал и ники из него."""
    channel: str
    nicks: tuple[str, ...] = ()


def row(name, value, share, note, color, art="", item=""):
    return dict(name=name, value=ru.num(value), width=round(share * 100, 1), note=note, color=color, art=art, item=item)


def nick(name: str) -> Markup:
    """Короткий ник не рвём по дефисам."""
    return M('<span class="nb">{}</span>').format(name) if len(name) <= 14 else M("{}").format(name)


def write(y: Year, heroes: dict[int, dict], items: dict[int, dict], promo: Promo | None = None) -> list[Slide]:
    unknown = {"name": "Новый герой", "key": "", "attr": "all", "roles": []}
    heroes = {h: heroes.get(h, unknown) for h in {m.hero for m in y.ms} | y.prev_heroes.keys() | y.enemy.keys() | heroes.keys()}
    kind, why = archetype.pick(y, heroes)
    makers = [cover, time, clock, top_hero, top_list, trend, curve, fights, best_game, mates, curse, gear]
    slides = [s for f in makers if (s := f(y, heroes, items))]
    slides.append(summary(y, heroes, kind, why))
    if promo:
        slides.append(invite(y, heroes, promo))
    return slides


def cover(y, heroes, items):
    hero = heroes[y.heroes[0][0]]
    ground, colors = {"str": ("red", ("lime", "pink", "ink")), "agi": ("blue", ("lime", "pink", "red")),
                      "int": ("pink", ("blue", "lime", "red"))}.get(hero["attr"], ("lime", ("pink", "blue", "ink")))
    whole = y.until.month == 12 and y.until.day == 31
    when = "за весь год" if whole else f"с 1{ru.NB}января по {ru.day(y.until)}"
    return Slide("art", "обложка", ground, "cream" if ground == "blue" else "ink",
                 M("{}, это был твой {}").format(nick(y.nick), y.year),
                 [M("<b>{} в Dota 2</b> {}.").format(ru.count(y.total.n, "матч", "матча", "матчей"), when)],
                 art=hero["key"], bands=("lanes", colors))


def time(y, heroes, items):
    hours = y.total.sec / 3600
    if hours >= 48:
        value, unit = ru.dec(hours / 24), "суток"
        first = M("Это <b>{}</b> за {}.").format(ru.count(round(hours), "час", "часа", "часов"),
                                               ru.count(len(y.days), "игровой день", "игровых дня", "игровых дней"))
    else:
        value, unit = ru.num(hours), ru.plural(round(hours), "час", "часа", "часов")
        first = M("И всё это за <b>{}</b>.").format(ru.count(len(y.days), "игровой день", "игровых дня", "игровых дней"))
    if len(y.prev) >= 10:
        before = round(sum(m.sec for m in y.prev) / 3600)
        first += M(" В {} году было {}.").format(y.year - 1, ru.count(before, "час", "часа", "часов"))
    top = max(y.months, key=lambda k: y.months[k].n)
    second = M("<b>Главный месяц: {}, {}.</b>").format(ru.MONTH[top - 1], ru.games(y.months[top].n))
    gap, start = y.longest_break()
    day, most = max(y.days.items(), key=lambda kv: kv[1])
    if most >= 10:
        second += M(" А {} был марафон: {} за день.").format(ru.day(day), ru.games(most))
    elif gap >= 14:
        second += M(" Самый долгий перерыв: {} с {}.").format(ru.count(gap, "день", "дня", "дней"), ru.day(start))
    modes = {}
    for mode, n in y.modes.items():
        name = MODES.get(mode, "других режимах")
        modes[name] = modes.get(name, 0) + n
    name, n = max(modes.items(), key=lambda kv: kv[1])
    fine = "" if name == "других режимах" else (
        f"Все матчи сыграны в {name}." if n == y.total.n else f"{ru.pct(n / y.total.n)} матчей сыграно в {name}.")
    peak = y.months[top].n
    bars = [dict(n=(l := y.months.get(m, Line())).n, h=round(l.n / peak * 78, 1), hot=m == top, label=ru.MONTH[m - 1][0].upper())
            for m in range(1, 13)]
    return Slide("time", "время", "lime", "ink", "Столько времени ушло на катки", [first, second], fine,
                 data=dict(value=value, unit=unit, bars=bars))


def clock(y, heroes, items):
    n, base = y.total.n, y.total.wr
    night, morning = y.part(0, 1, 2, 3, 4), y.part(6, 7, 8, 9, 10, 11)
    peak = max(y.hours, key=lambda h: y.hours[h].n)
    good = [(h, l) for h, l in y.hours.items() if l.n >= max(12, n * .04) and l.wr >= base + .12 and l.z(base) >= 1.8]
    fmt = lambda h: f"{h % 24}:00"
    busy = M("Самый ходовой час: с {} до {}, {}.").format(fmt(peak), fmt(peak + 1), ru.games(y.hours[peak].n))
    if good:
        h, l = max(good, key=lambda x: x[1].z(base))
        hot, label = [h], fmt(h)
        title = f"Твой золотой час: {fmt(h)}"
        text = [M("В катках, начатых с {} до {}: <b>{} и {}</b>. Это {} побед, а в среднем за год {}.").format(
            fmt(h), fmt(h + 1), ru.wins(l.w), ru.count(l.n - l.w, "поражение", "поражения", "поражений"),
            ru.pct(l.wr), ru.pct(base)), busy]
    else:
        rest = lambda part: M("В это время {} побед, в остальное {}.").format(
            ru.pct(part.wr), ru.pct((y.total.w - part.w) / max(1, n - part.n)))
        if night.n >= n * .35:
            hot, label, title = [0, 1, 2, 3, 4], "ночь", "Твоя смена начинается в полночь"
            text = [M("Между полуночью и 5 утра: <b>{} из {}</b>.").format(ru.games(night.n), ru.num(n)), rest(night), busy]
        elif morning.n >= n * .3:
            hot, label, title = [6, 7, 8, 9, 10, 11], "утро", "Утро начинается с Dota"
            text = [M("С 6 утра до полудня: <b>{} из {}</b>.").format(ru.games(morning.n), ru.num(n)), rest(morning), busy]
        else:
            hot, label, title = [peak], fmt(peak), f"Твой час{ru.NB}пик: {fmt(peak)}"
            text = [M("С {} до {}: <b>{}</b>, {} побед.").format(
                fmt(peak), fmt(peak + 1), ru.games(y.hours[peak].n), ru.pct(y.hours[peak].wr))]
            enough = [(h, l) for h, l in y.hours.items() if l.n >= max(8, n * .03)]
            if len(enough) >= 2:
                h, l = min(enough, key=lambda x: x[1].wr)
                text.append(M("Хуже всего идёт с {} до {}: {} побед.").format(fmt(h), fmt(h + 1), ru.pct(l.wr)))
    zone = y.ms[0].at.utcoffset() // timedelta(hours=1)
    fine = "Время московское (UTC+3)." if zone == 3 else f"Часовой пояс UTC{zone:+d}."
    return Slide("clock", "часы", "ink", "cream", title, text, fine,
                 data=dict(hours=[y.hours.get(h, Line()).n for h in range(24)], hot=hot, label=label))


def top_hero(y, heroes, items):
    (h1, a), *rest = y.heroes
    info = lambda l: f"{ru.pct(l.wr)} побед, {ru.dec(l.sec / 3600)}{ru.NB}ч"
    if rest and rest[0][1].n >= a.n * .88 and a.n >= 5:
        h2, b = rest[0]
        one, two = heroes[h1]["name"], heroes[h2]["name"]
        better, l, other = (one, a, two) if a.wr >= b.wr else (two, b, one)
        if a.n == b.n:
            title, note = "Герой года: ничья", M("Каток поровну. Но на {} побед больше: {} против {}.").format(better, l.w, a.w + b.w - l.w)
        else:
            title = M("Герой года: {}, но еле-еле").format(one)
            note = (M("По каткам впереди {}. Но на {} побеждать получается чаще.").format(one, two) if better == two
                    else M("{} впереди и по каткам, и по победам.").format(one))
        if abs(a.wr - b.wr) < .01:
            note = M("Разница: {}. И винрейт почти одинаковый.").format(ru.games(a.n - b.n)) if a.n != b.n else M("И по каткам, и по винрейту.")
        return Slide("duo", "герой-года", "pink", "ink", title, [note],
                     data=dict(pair=[dict(n=x.n, name=heroes[h]["name"], art=heroes[h]["key"], info=info(x)) for h, x in ((h1, a), (h2, b))]))
    hero, before = heroes[h1], y.prev_heroes[h1]
    text = [M("Это <b>{} всех каток</b> и {} в матчах.").format(ru.pct(a.n / y.total.n), ru.count(round(a.sec / 3600), "час", "часа", "часов"))]
    if len(y.prev) >= 10:
        text.append(M("В {} году было {}.").format(y.year - 1, ru.games(before)) if before else M("А в {} году не было ни одной.").format(y.year - 1))
    return Slide("solo", "герой-года", "pink", "ink", M("Герой года: {}").format(hero["name"]), text, art=hero["key"],
                 bands=("rings", ("lime", "pink")),
                 data=dict(value=ru.num(a.n), unit=ru.plural(a.n, "катка", "катки", "каток"),
                           pair=[(ru.pct(a.wr), "побед"), (ru.dec(a.kda), "KDA")]))


def top_list(y, heroes, items):
    top = y.heroes[:5]
    if len(top) < 3:
        return None
    share = sum(l.n for _, l in top) / y.total.n
    once = sum(l.n == 1 for _, l in y.heroes)
    who = {3: "Три героя", 4: "Четыре героя", 5: "Пять героев"}[len(top)]
    title = f"{who}: {'почти весь' if share >= .85 else 'больше половины' if share > .52 else 'половина' if share >= .48 else ru.pct(share)} {'год' if share >= .85 else 'года'}"
    text = [M("Всего за год <b>{}</b>, а на этих пришлось {} из {}.").format(
        ru.count(len(y.heroes), "разный герой", "разных героя", "разных героев"), ru.games(sum(l.n for _, l in top)), ru.num(y.total.n))]
    never = len([h for h in heroes if h not in dict(y.heroes)])
    if once >= 3:
        text.append(M("{} ровно по одной катке. Ещё {} ни одной.").format(ru.count(once, "герой получил", "героя получили", "героев получили"), ru.num(never)))
    colors = ("red", "lime", "blue", "pink", "cream")
    rows = [row(heroes[h]["name"], l.n, l.n / top[0][1].n, f"{ru.pct(l.wr)} побед", c, art=heroes[h]["key"]) for (h, l), c in zip(top, colors)]
    return Slide("rows", "топ-героев", "ink", "cream", title, text, data=dict(rows=rows))


def trend(y, heroes, items):
    """Кто появился и кто пропал по сравнению с прошлым годом. Сравниваем доли, а не штуки."""
    n, p = y.total.n, len(y.prev)
    if p < 40 or n < 40:
        return None
    now = {h: l for h, l in y.heroes}
    cur = lambda h: now[h].n if h in now else 0
    shift = {h: cur(h) / n - y.prev_heroes[h] / p for h in now.keys() | y.prev_heroes.keys()}
    up = [h for h in sorted(shift, key=lambda h: -shift[h]) if cur(h) >= max(6, n * .03) and cur(h) / n >= 3 * y.prev_heroes[h] / p
          and cur(h) >= 1.5 * y.prev_heroes[h]]
    down = [h for h in sorted(shift, key=lambda h: shift[h]) if y.prev_heroes[h] >= max(6, p * .03) and y.prev_heroes[h] / p >= 3 * cur(h) / n
            and y.prev_heroes[h] >= 1.5 * cur(h)]
    arrow = lambda h: (f"{y.prev_heroes[h]}→{cur(h)}", M("катки на {}").format(heroes[h]["name"]))
    if up and (not down or shift[up[0]] >= -shift[down[0]] * .7):
        h, before = up[0], y.prev_heroes[up[0]]
        title = M("Открытие года: {}").format(heroes[h]["name"])
        text = [M("В {} году {}. <b>В {} уже {}</b>, и {} из них выиграно.").format(
            y.year - 1, "ни одной катки" if not before else ru.games(before), y.year, cur(h), ru.pct(now[h].wr))]
        rest = [*up[1:3], *down[:4 - len(up[1:3]) - 1]]
    elif down:
        h, before = down[0], y.prev_heroes[down[0]]
        title = M("{} на пенсии").format(heroes[h]["name"])
        text = [M("В {} году {}. <b>В {} {}.</b>").format(
            y.year - 1, ru.games(before), y.year, "ни одной" if not cur(h) else f"только {cur(h)}")]
        rest = [*down[1:3], *up[:1]]
    else:
        return None
    return Slide("art", "перемены", "pink", "ink", title, text, art=heroes[h]["key"], bands=("rings", ("red", "pink")),
                 data=dict(pair=[arrow(x) for x in rest[:3]]))


def curve(y, heroes, items):
    c, n = y.curve, y.total.n
    hi, lo, end = max(c), min(c), c[-1]
    if lo <= -10 and end >= 4:
        title = f"Камбэк года: из минус {-lo} в плюс {end}"
    elif hi >= 10 and end <= 3:
        title = "Взлёт был. Но всё вернулось"
    elif end >= 4:
        title = f"Год закончен в плюс {end}"
    elif end <= -4:
        title = f"Год закончен в минус {-end}"
    else:
        title = "Год закончен ровно в ноль" if not end else f"Год почти в ноль: {'плюс' if end > 0 else 'минус'} {abs(end)}"
    pair = [(f"{y.total.w}–{n - y.total.w}", f"победы и поражения, винрейт {ru.dec(y.total.wr * 100)}%")]
    for s, words in ((y.wins, ("победа", "победы", "побед", "лучший")), (y.losses, ("слив", "слива", "сливов", "худший"))):
        if s.n >= 3:
            pair.append((ru.count(s.n, *words[:3]), f"{words[3]} стрик, {ru.span(s.first, s.last)}"))
    marks, seen = [], set()
    for i, m in enumerate(y.ms):
        if m.at.month not in seen:
            seen.add(m.at.month)
            marks.append((i, ru.MONTH_ABBR[m.at.month - 1]))
    date_at = lambda i: ru.day(y.ms[i - 1].at.date()) if i else ""
    points = [(i, f"{v:+d}, {date_at(i)}".replace("-", "−")) for v, i in ((hi, c.index(hi)), (lo, c.index(lo))) if i and abs(v) >= 3]
    return Slide("curve", "график-побед", "cream", "ink", title, data=dict(curve=c, marks=marks, points=points, pair=pair))


def fights(y, heroes, items):
    t = y.total
    if not t.k or not t.d:
        return None
    death, kill = t.sec / t.d, t.sec / t.k
    if t.d >= t.k * .9:
        title = f"Смерть раз в {ru.every(death)}"
        text = [f"Убийства {'чуть чаще' if kill < death else 'чуть реже' if kill < death * 1.15 else 'реже'}: раз в {ru.every(kill)}."]
    else:
        title = f"Убийство раз в {ru.every(kill)}"
        text = [f"А смерть только раз в {ru.every(death)}."]
    lh, dmg, tower = (sum(getattr(m, f) for m in y.ms) for f in ("lh", "dmg", "tower"))
    parts = [M("<b>{}</b> урона по героям").format(ru.big(dmg))] * bool(dmg) + [
        M("<b>{}</b>").format(ru.count(lh, "ластхит", "ластхита", "ластхитов"))] * bool(lh) + [
        M("<b>{}</b> урона по строениям").format(ru.big(tower))] * bool(tower)
    if parts:
        text.append(M("А ещё ") + (M(", ").join(parts[:-1]) + M(" и ") + parts[-1] if len(parts) > 1 else parts[0]) + M("."))
    clean = sum(m.d == 0 for m in y.ms)
    text.append(M("Каток без единой смерти: <b>{}</b>.").format(clean) if clean else "Каток без единой смерти за год не было.")
    big = [(ru.num(v), ru.plural(v, *w), c) for v, w, c in (
        (t.k, ("убийство", "убийства", "убийств"), "lime"), (t.d, ("смерть", "смерти", "смертей"), "red"),
        (t.a, ("ассист", "ассиста", "ассистов"), "pink"))]
    return Slide("fights", "убийства-и-смерти", "ink", "cream", title, text, data=dict(big=big))


def best_game(y, heroes, items):
    won = [m for m in y.ms if m.won and m.sec >= 600]
    if not won:
        return None
    score = lambda m: m.k + m.a * .5 - m.d * 1.5 + m.dmg / 6000
    best: Match = max(won, key=score)
    kills, deaths = ru.count(best.k, "убийство", "убийства", "убийств"), ru.count(best.d, "смерть", "смерти", "смертей")
    helps = ru.count(best.a, "ассист", "ассиста", "ассистов")
    title = f"Катка года: {kills}, {deaths if best.d <= 3 and best.d else 'ни одной смерти' if not best.d else helps}"
    detail = [x for x in (kills if best.k else "", deaths, helps) if x and x not in title]
    text = [M("<b>{}, {}.</b> Победа за {}{}{}.").format(
        heroes[best.hero]["name"], ru.day(best.at.date()), ru.count(round(best.sec / 60), "минуту", "минуты", "минут"),
        ", " + ", ".join(detail) if detail else "", f", {ru.big(best.dmg)} урона" if best.dmg else "")]
    res = lambda m: "Победа." if m.won else "Поражение."
    name = lambda m: heroes[m.hero]["name"]
    records, used = [], {best.id}
    for label, key, line in (
            ("Больше всего убийств", lambda m: m.k, lambda m: f"{name(m)}, {ru.count(m.k, 'убийство', 'убийства', 'убийств')}. {res(m)}"),
            ("Больше всего ассистов", lambda m: m.a, lambda m: f"{name(m)}, {ru.count(m.a, 'ассист', 'ассиста', 'ассистов')}. {res(m)}"),
            ("Самая долгая", lambda m: m.sec, lambda m: f"{name(m)}, {ru.clock(m.sec)}. {res(m)}"),
            ("Больше всего золота в минуту", lambda m: m.gpm, lambda m: f"{name(m)}, {ru.num(m.gpm)}. {res(m)}")):
        m = max(y.ms, key=key)
        if key(m) and m.id not in used and len(records) < 3:
            used.add(m.id)
            records.append((label, ru.day_short(m.at.date()), line(m)))
    return Slide("best", "катка-года", "blue", "cream", title, text, art=heroes[best.hero]["key"],
                 bands=("lanes", ("ink", "blue", "ink")), data=dict(records=records))


def mates(y, heroes, items):
    if not y.mates:
        return None
    (who, l), n = y.mates[0], y.total.n
    solo = Line(n - l.n, y.total.w - l.w)
    text = [M("Это {} всех каток за год. Из них {}.").format(ru.pct(l.n / n), ru.count(l.w, "выиграна", "выиграны", "выиграно"))]
    if l.n >= 10 and solo.n >= 10:
        a, b = ru.pct(l.wr), ru.pct(solo.wr)
        text.append(M("Винрейт что вместе, что порознь один и тот же: <b>{}</b>.").format(a) if a == b
                    else M("Вместе винрейт <b>{}</b>, порознь <b>{}</b>.").format(a, b))
    rows = [row(y.names[a], x.n, x.n / l.n, ru.wins(x.w), "ink" if i else "red") for i, (a, x) in enumerate(y.mates[:5])]
    return Slide("mates", "тиммейты", "lime", "ink", M("{}: тиммейт года").format(nick(y.names[who])), text,
                 data=dict(value=ru.num(l.n), unit=ru.plural(l.n, "катка", "катки", "каток"), rows=rows))


def curse(y, heroes, items):
    base, need = y.total.wr, max(8, y.total.n * .03)
    seen = {h: l for h, l in y.enemy.items() if l.n >= need}
    if not seen:
        return None
    score = lambda l: f"{l.w}–{l.n - l.w}"
    bad = min(seen, key=lambda h: seen[h].z(base))
    good = max(seen, key=lambda h: seen[h].z(base))
    l = seen[bad]
    if l.z(base) > -1.2 or l.wr >= .5:
        return None
    pair, both = [(score(l), "когда против тебя")], False
    if (own := y.ally.get(bad)) and own.n >= 8:
        pair.append((score(own), "когда в твоей команде"))
        both = own.wr <= base - .07
    if (mine := dict(y.heroes).get(bad)) and mine.n >= 3:
        pair.append((score(mine), "когда это твой герой"))
    text = [M("На чьей стороне этот герой, неважно: побед всё равно мало.")] if both else [
        M("Это {} побед, а в среднем за год {}.").format(ru.pct(l.wr), ru.pct(base))]
    g = seen[good]
    if g.z(base) > .8:
        text.append(M("А приятнее всего играть против <b>{}</b>: {} из {}.").format(heroes[good]["name"], ru.wins(g.w), g.n))
    return Slide("art", "проклятие", "red", "ink", M("{}: твоё проклятие").format(heroes[bad]["name"]), text,
                 art=heroes[bad]["key"], bands=("rings", ("pink", "red")), data=dict(pair=pair, pair_first=True))


def gear(y, heroes, items):
    lines = {i: l for i, l in y.items.items() if i in items}
    top = ranked(lines)[:4]
    if len(top) < 3 or top[0][1].n < 5:
        return None
    (first, l), n = top[0], y.total.n
    text = [M("С ним в инвентаре в конце матча: <b>{}</b>, это {} за год. Выиграно {}.").format(ru.games(l.n), ru.pct(l.n / n), ru.pct(l.wr))]
    lucky = [(i, x) for i, x in lines.items() if x.n >= max(8, n * .04) and x.z(y.total.wr) >= 1.5]
    fine, rows, luck = "Считались шесть основных слотов в конце матча.", list(top), None
    if lucky:
        luck, x = max(lucky, key=lambda kv: kv[1].wr)
        text.append(M("Лучшая примета: <b>{}</b>, {} из {}. Правда, дорогое чаще покупают, когда всё и так хорошо.").format(
            items[luck]["name"], ru.wins(x.w), x.n))
        if luck not in dict(top):
            rows.append((luck, x))
            fine = f"Четыре самых частых предмета и {items[luck]['name']}. " + fine
    data = [row(items[i]["name"], x.n, x.n / l.n, f"{ru.pct(x.wr)} побед", "red" if i == luck else "ink", item=items[i]["key"]) for i, x in rows]
    return Slide("rows", "предметы", "cream", "ink", M("{}: предмет года").format(items[first]["name"]), text, fine, data=dict(rows=data))


def summary(y, heroes, kind, why):
    top = y.heroes[:4]
    cells = [("Матчи", ru.num(y.total.n), True), ("Часы", ru.num(y.total.sec / 3600), True),
             ("Топ героев", ", ".join(heroes[h]["name"] for h, _ in top), False),
             ("Топ тиммейтов", ", ".join(y.names[a] for a, _ in y.mates[:3]), False) if y.mates
             else ("Героев за год", str(len(y.heroes)), False),
             ("Победы и поражения", f"{y.total.w}–{y.total.n - y.total.w}", False), ("Типаж", kind.capitalize(), False)]
    return Slide("summary", "итог", "ink", "cream", M("Твой типаж: {}").format(kind), [why],
                 data=dict(nick=y.nick, year=y.year, cells=cells, art=[heroes[h]["key"] for h, _ in top[:2]]))


def invite(y, heroes, promo):
    return Slide("invite", "канал", "lime", "ink", "Забегай к нам за крутыми никнеймами", art=heroes[y.heroes[0][0]]["key"],
                 bands=("rings", ("pink", "lime")), data=dict(channel=promo.channel, nicks=promo.nicks))
