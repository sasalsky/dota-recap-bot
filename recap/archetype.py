"""Типаж игрока: прилагательное из привычек + существительное из любимого героя."""
from markupsafe import Markup

from . import ru
from .stats import Year

# Все слова мужского рода, чтобы сочетались с любым прилагательным.
NOUN = {
    "antimage": "охотник на магов", "axe": "палач", "bane": "кошмар", "bloodseeker": "кровосос",
    "crystal_maiden": "ледокол", "drow_ranger": "лучник", "earthshaker": "тектоник", "juggernaut": "самурай",
    "mirana": "следопыт", "morphling": "водолей", "nevermore": "собиратель душ", "phantom_lancer": "мастер иллюзий",
    "puck": "неуловимый дракончик", "pudge": "мясник", "razor": "электрик", "sand_king": "король песка",
    "storm_spirit": "громоотвод", "sven": "рыцарь", "tiny": "каменщик", "vengefulspirit": "мститель",
    "windrunner": "стрелок", "zuus": "громовержец", "kunkka": "капитан", "lina": "поджигатель",
    "lion": "рыбак", "shadow_shaman": "змеелов", "slardar": "подводник", "tidehunter": "морской волк",
    "witch_doctor": "знахарь", "lich": "морозильник", "riki": "невидимка", "enigma": "чёрный дыродел",
    "tinker": "инженер", "sniper": "снайпер", "necrolyte": "чумной доктор", "warlock": "призыватель",
    "beastmaster": "дрессировщик", "queenofpain": "мучитель", "venomancer": "отравитель",
    "faceless_void": "повелитель времени", "skeleton_king": "бессмертный король", "death_prophet": "экзорцист",
    "phantom_assassin": "мастер критов", "pugna": "разрушитель", "templar_assassin": "тайный агент",
    "viper": "ядовитый змей", "luna": "лунатик", "dragon_knight": "драконоборец", "dazzle": "целитель",
    "rattletrap": "часовщик", "leshrac": "сносчик башен", "furion": "лесник", "life_stealer": "обжора",
    "dark_seer": "стратег", "clinkz": "костлявый стрелок", "omniknight": "паладин", "enchantress": "заклинатель",
    "huskar": "берсерк", "night_stalker": "охотник", "broodmother": "паукообразный", "bounty_hunter": "охотник за головами",
    "weaver": "жук", "jakiro": "двуглавый дракон", "batrider": "похититель", "chen": "проповедник",
    "spectre": "призрак", "ancient_apparition": "ледяной снайпер", "doom_bringer": "демон", "ursa": "медведь",
    "spirit_breaker": "таран", "gyrocopter": "пилот", "alchemist": "алхимик", "invoker": "пианист",
    "silencer": "цензор", "obsidian_destroyer": "властелин разума", "lycan": "вожак стаи", "brewmaster": "пивовар",
    "shadow_demon": "демонолог", "lone_druid": "хозяин медведя", "chaos_knight": "всадник хаоса",
    "meepo": "многостаночник", "treant": "садовник", "ogre_magi": "двуглавый везунчик", "undying": "зомби",
    "rubick": "вор заклинаний", "disruptor": "метеоролог", "nyx_assassin": "жук-убийца", "naga_siren": "гипнотизёр",
    "keeper_of_the_light": "фонарщик", "wisp": "огонёк", "visage": "сторож могил", "slark": "беглец",
    "medusa": "каменный взгляд", "troll_warlord": "тролль", "centaur": "жеребец", "magnataur": "магнит",
    "shredder": "лесоруб", "bristleback": "ёж", "tusk": "боксёр", "skywrath_mage": "пернатый маг",
    "abaddon": "спасатель", "elder_titan": "титан", "legion_commander": "дуэлянт", "techies": "минёр",
    "ember_spirit": "огненный мастер", "earth_spirit": "камнеметатель", "abyssal_underlord": "владыка бездны",
    "terrorblade": "демон зеркал", "phoenix": "феникс", "oracle": "предсказатель", "winter_wyvern": "ледяной дракон",
    "arc_warden": "двойник", "monkey_king": "царь обезьян", "dark_willow": "лесной проказник",
    "pangolier": "фехтовальщик", "grimstroke": "художник", "hoodwink": "партизан", "void_spirit": "странник пустоты",
    "snapfire": "артиллерист", "mars": "гладиатор", "ringmaster": "укротитель", "dawnbreaker": "молотобоец",
    "marci": "телохранитель", "primal_beast": "зверь", "muerta": "ганслингер", "kez": "ниндзя",
}
ROLE = {"Carry": "керри", "Support": "саппорт", "Initiator": "инициатор", "Nuker": "маг", "Durable": "танк"}


def noun(hero: dict) -> str:
    return NOUN.get(hero["key"]) or next((ROLE[r] for r in hero["roles"] if r in ROLE), "боец")


# --- привычки ---
# Каждая: слово, показатель игрока, обычное значение, порог, пояснение.
# «Обычное» и «порог» сняты с 85 игровых лет случайных игроков: обычное это медиана, порог проходит примерно каждый десятый.
# Побеждает привычка, которая дальше всех ушла от обычного, лишь бы прошла хотя бы три четверти пути до порога. None вместо показателя: привычка к игроку неприменима.
# Чтобы добавить свою, допиши строку: слово мужского рода, а функции получают Year и (для пояснения) сам показатель.

def share(y: Year, test) -> float:
    return sum(map(test, y.ms)) / y.total.n


# Средние за катку (k, d, a, tower) и за минуту (lh, dmg). В Turbo всё быстрее, поэтому сравниваем с нормой своего режима.
NORM = {True: dict(k=7.1, d=6.3, a=13.0, lh=3.9, dmg=944, tower=3140),
        False: dict(k=8.4, d=8.4, a=15.1, lh=5.7, dmg=639, tower=3300)}


def per(y: Year, field: str) -> float:
    """Показатель как есть: за минуту или за катку."""
    whole = sum(getattr(m, field) for m in y.ms)
    return whole / max(1, y.total.sec) * 60 if field in ("lh", "dmg") else whole / y.total.n


def versus(y: Year, field: str) -> float:
    """Во сколько раз больше обычного для тех же режимов."""
    span = lambda m: m.sec / 60 if field in ("lh", "dmg") else 1
    return sum(getattr(m, field) for m in y.ms) / max(1, sum(NORM[m.mode == 23][field] * span(m) for m in y.ms))


def after_loss(y: Year) -> float | None:
    """Насколько чаще обычного выигрывается катка сразу после слива."""
    after = [b.won for a, b in zip(y.ms, y.ms[1:]) if not a.won and (b.at - a.at).total_seconds() < a.sec + 3600]
    return sum(after) / len(after) - y.total.wr if len(after) >= 40 else None


def comeback(y: Year) -> int | None:
    return -min(y.curve) if y.curve[-1] >= 0 else None


def growth(y: Year, least: int) -> float | None:
    """Каток к прошлому году. Сравниваем, только когда год почти закончился."""
    return y.total.n / len(y.prev) if len(y.prev) >= least and y.until.month == 12 else None


def many(y: Year, value, least: int = 100):
    return value if y.total.n >= least else None


def traits(heroes: dict[int, dict]) -> list[tuple]:
    M, P = Markup, ru.pct
    attr = lambda a: lambda y: share(y, lambda m: heroes[m.hero]["attr"] == a)
    ranged = lambda y: share(y, lambda m: heroes[m.hero].get("ranged", False))
    games = lambda tail: lambda y, v: M("<b>{} каток</b> {}.").format(P(v), tail)
    limit = lambda m, turbo, other: (turbo if m.mode == 23 else other) * 60
    return [
        # когда
        ("ночной", lambda y: share(y, lambda m: m.at.hour < 6), .16, .42, games("начались между полуночью и 6 утра")),
        ("утренний", lambda y: share(y, lambda m: 6 <= m.at.hour < 12), .05, .18, games("начались с 6 утра до полудня")),
        ("дневной", lambda y: share(y, lambda m: 12 <= m.at.hour < 17), .17, .38, games("начались с полудня до 17:00")),
        ("вечерний", lambda y: share(y, lambda m: m.at.hour >= 18), .47, .70, games("начались с 18:00 до полуночи")),
        ("воскресный", lambda y: share(y, lambda m: m.at.weekday() > 4), .32, .47, games("пришлись на выходные")),
        ("будничный", lambda y: many(y, share(y, lambda m: m.at.weekday() < 5)), .68, .80, games("сыграны в будни")),
        # сколько
        ("ненасытный", lambda y: max(y.days.values()), 12, 19, lambda y, v: M("Рекорд года: <b>{} за один день</b>.").format(ru.games(v))),
        ("азартный", lambda y: y.total.n / len(y.days), 3.7, 5.9, lambda y, v: M("<b>{} катки</b> за игровой день в среднем.").format(ru.dec(v))),
        ("неутомимый", lambda y: len(y.days), 154, 245, lambda y, v: M("<b>{}</b> за год.").format(ru.count(v, "игровой день", "игровых дня", "игровых дней"))),
        ("сезонный", lambda y: many(y, max(l.n for l in y.months.values()) / y.total.n, 50) if y.until.month >= 6 else None, .19, .36, games("пришлись на один месяц")),
        ("блудный", lambda y: y.longest_break()[0], 27, 115, lambda y, v: M("Перерыв в <b>{}</b>, но возвращение состоялось.").format(ru.count(v, "день", "дня", "дней"))),
        ("разогнавшийся", lambda y: growth(y, 40), 1, 3, lambda y, v: M("Каток в <b>{} раза больше</b>, чем в прошлом году.").format(ru.dec(v))),
        ("остывший", lambda y: -g if (g := growth(y, 100)) else None, -1, -.3, lambda y, v: M("<b>{}</b> против {} в прошлом году.").format(ru.games(y.total.n), ru.num(len(y.prev)))),
        # как долго и во что
        ("турбированный", lambda y: share(y, lambda m: m.mode == 23), .5, .93, games("сыграны в Turbo")),
        ("рейтинговый", lambda y: share(y, lambda m: m.ranked), .5, .98, games("сыграны в рейтинге")),
        ("долгоиграющий", lambda y: many(y, share(y, lambda m: m.sec >= limit(m, 35, 50)), 50), .16, .23, games("затянулись: дольше 50 минут, а в Turbo дольше 35")),
        ("молниеносный", lambda y: many(y, share(y, lambda m: m.sec < limit(m, 18, 28)), 50), .06, .11, games("закончились быстрее 28 минут, а в Turbo быстрее 18")),
        # с кем
        ("командный", lambda y: y.mates[0][1].n / y.total.n if y.mates else None, .24, .60, lambda y, v: M("<b>{} каток</b> вместе с {}.").format(P(v), y.names[y.mates[0][0]])),
        ("компанейский", lambda y: len(y.mates), 5, 15, lambda y, v: M("<b>{}</b> за год.").format(ru.count(v, "постоянный тиммейт", "постоянных тиммейта", "постоянных тиммейтов"))),
        ("одинокий", lambda y: many(y, 1 - bool(y.mates)), 0, .8, lambda y, v: M("<b>{}</b> и ни одного постоянного тиммейта.").format(ru.games(y.total.n))),
        # на ком
        ("верный", lambda y: y.heroes[0][1].n / y.total.n, .14, .26, games("на одном герое")),
        ("всеядный", lambda y: len(y.heroes), 66, 102, lambda y, v: M("<b>{}</b> за год.").format(ru.count(v, "разный герой", "разных героя", "разных героев"))),
        ("избирательный", lambda y: many(y, -len(y.heroes)), -66, -32, lambda y, v: M("<b>{}</b>, а героев всего {}.").format(ru.games(y.total.n), -v)),
        ("дальнобойный", ranged, .52, .70, games("на героях дальнего боя")),
        ("рукопашный", lambda y: 1 - ranged(y), .48, .65, games("на героях ближнего боя")),
        ("силовой", attr("str"), .28, .46, games("на героях силы")),
        ("ловкий", attr("agi"), .27, .53, games("на героях ловкости")),
        ("умный", attr("int"), .28, .42, games("на героях интеллекта")),
        ("универсальный", attr("all"), .12, .24, games("на универсальных героях")),
        # как именно
        ("кровожадный", lambda y: versus(y, "k"), 1, 1.34, lambda y, v: M("<b>{} убийства</b> за катку в среднем.").format(ru.dec(per(y, "k")))),
        ("щедрый", lambda y: versus(y, "a"), 1, 1.22, lambda y, v: M("<b>{} ассиста</b> за катку в среднем.").format(ru.dec(per(y, "a")))),
        ("бесстрашный", lambda y: versus(y, "d"), 1, 1.22, lambda y, v: M("<b>{} смерти</b> за катку в среднем.").format(ru.dec(per(y, "d")))),
        ("осторожный", lambda y: -versus(y, "d") if y.total.d else None, -1, -.82, lambda y, v: M("Всего <b>{} смерти</b> за катку в среднем.").format(ru.dec(per(y, "d")))),
        ("безупречный", lambda y: many(y, share(y, lambda m: m.d == 0)), .01, .024, lambda y, v: M("Каток без единой смерти: <b>{}</b>.").format(sum(m.d == 0 for m in y.ms))),
        ("трудолюбивый", lambda y: versus(y, "lh"), .95, 1.43, lambda y, v: M("<b>{} ластхита</b> в минуту в среднем.").format(ru.dec(per(y, "lh")))),
        ("убойный", lambda y: versus(y, "dmg"), 1, 1.3, lambda y, v: M("<b>{} урона</b> по героям в минуту.").format(ru.num(per(y, "dmg")))),
        ("осадный", lambda y: versus(y, "tower"), 1, 1.58, lambda y, v: M("<b>{} урона</b> по строениям за катку.").format(ru.num(per(y, "tower")))),
        # чем кончилось
        ("победный", lambda y: many(y, y.total.wr, 50), .50, .54, lambda y, v: M("Винрейт за год: <b>{}</b>.").format(P(v))),
        ("упрямый", lambda y: many(y, -y.total.wr, 50), -.50, -.465, lambda y, v: M("Винрейт <b>{}</b>, но катки не кончаются.").format(P(-v))),
        ("уравновешенный", lambda y: many(y, -abs(y.curve[-1]), 200), -12, -2, lambda y, v: M("<b>{}–{}</b>: победы и поражения почти поровну.").format(y.total.w, y.total.n - y.total.w)),
        ("везучий", lambda y: y.wins.n, 8, 13, lambda y, v: M("<b>{} подряд</b> в лучшем стрике.").format(ru.wins(v))),
        ("несгибаемый", lambda y: y.losses.n, 8, 12, lambda y, v: M("<b>{} подряд</b>, и всё равно в строю.").format(ru.count(v, "слив", "слива", "сливов"))),
        ("восставший", comeback, 0, 12, lambda y, v: M("Из минуса {} обратно <b>{}</b>.").format(v, "в плюс" if y.curve[-1] else "в ноль")),
        ("мстительный", after_loss, 0, .06, lambda y, v: M("Сразу после слива винрейт <b>{}</b>, а в среднем {}.").format(P(v + y.total.wr), P(y.total.wr))),
    ]


def pick(y: Year, heroes: dict[int, dict]) -> tuple[str, Markup]:
    """Возвращает типаж и пояснение к нему."""
    top = heroes[y.heroes[0][0]]
    who, best = noun(top), None
    for word, measure, usual, limit, tell in traits(heroes):
        value = measure(y)
        if value is None or word[:5] in who:            # без «мстительный мститель»
            continue
        score = (value - usual) / (limit - usual)
        if score >= .75 and (not best or score > best[0]):
            best = (score, word, tell, value)
    word, why = (best[1], best[2](y, best[3])) if best else (
        "матёрый", Markup("<b>{}</b> за год, и рука не дрогнула.").format(ru.games(y.total.n)))
    return f"{word} {who}", Markup("Любимый герой: {}. ").format(top["name"]) + why
