from datetime import date

import pytest
from fake import CONST_HEROES, CONST_ITEMS, matches

from recap import archetype, links, ru, stats, story
from recap.service import clean_nick, default_year
from recap.store import Store


@pytest.mark.parametrize("text, want", [
    ("https://www.dotabuff.com/players/123456789", (123456789, None)),
    ("https://ru.dotabuff.com/players/123456789/matches?date=year", (123456789, None)),
    ("www.dotabuff.com/esports/players/123456789-nick", (123456789, None)),
    ("смотри https://www.opendota.com/players/123456789/heroes 2025", (123456789, 2025)),
    ("https://stratz.com/players/2024202420", (2024202420, None)),
    ("https://steamcommunity.com/profiles/76561198083722517/", (123456789, None)),
    ("76561198083722517", (123456789, None)),
    ("123456789 2024", (123456789, 2024)),
])
def test_links(text, want):
    assert links.parse(text) == want


@pytest.mark.parametrize("text", ["", "привет", "https://steamcommunity.com/id/someone", "https://www.dotabuff.com/heroes/axe",
                                  "https://www.dotabuff.com/players/99999999999", "0", "https://www.dotabuff.com/players/0"])
def test_bad_links(text):
    with pytest.raises(links.LinkError):
        links.parse(text)


def test_russian():
    assert [ru.games(n) for n in (1, 2, 5, 11, 12, 21, 22, 111, 1101)] == [
        s.replace(" ", ru.NB) for s in ("1 катка", "2 катки", "5 каток", "11 каток", "12 каток", "21 катка", "22 катки", "111 каток", "1 101 катка")]
    assert ru.every(195).replace(ru.NB, " ") == "3 минуты 15 секунд"
    assert ru.every(181).replace(ru.NB, " ") == "3 минуты 1 секунду"
    assert ru.every(60).replace(ru.NB, " ") == "1 минуту"
    assert ru.every(59.9).replace(ru.NB, " ") == "1 минуту"
    assert ru.day_short(date(2026, 5, 8)) == f"8{ru.NB}мая"
    assert (ru.big(15316785), ru.big(424673), ru.big(4e6), ru.big(999_700)) == tuple(
        s.replace(" ", ru.NB) for s in ("15,3 млн", "425 тыс.", "4 млн", "1 млн"))


def test_nick_and_year():
    assert clean_nick("a\u202eb\u200b\n c", 1) == "ab c"
    assert clean_nick("Z" + "\u0335\u0336\u0337" * 9, 1) == "Z\u0335"
    assert clean_nick("  \u200b ", 42) == "Игрок 42" == clean_nick(None, 42)
    assert default_year(date(2027, 1, 5)) == 2026 and default_year(date(2027, 3, 1)) == 2027


def one(i, won, hero=1, at=1767268800, **kw):
    return {"match_id": i, "player_slot": 0, "radiant_win": won, "start_time": at + i * 3600, "hero_id": hero, "duration": 1200, **kw}


def test_stats():
    raw = [one(i, w) for i, w in enumerate([1, 1, 0, 1, 1, 1, 0, 0])] + [one(99, None)]
    raw[0]["heroes"] = {"0": {"hero_id": 1, "account_id": 777}, "1": {"hero_id": 2, "account_id": 5}, "128": {"hero_id": 3}}
    y = stats.build(777, "x", 2026, raw, {}, 3, date(2026, 12, 25))
    assert (y.total.n, y.total.w) == (8, 5)                      # матч без результата не считаем
    assert (y.wins.n, y.losses.n) == (3, 2)
    assert y.curve == [0, 1, 2, 1, 2, 3, 4, 3, 2]
    assert set(y.ally) == {2} and set(y.enemy) == {3}
    assert y.ms[0].at.hour == 15                                 # 12:00 UTC это 15:00 по Москве


def test_year_border_follows_timezone():
    raw = [one(0, True, at=1767214800)]                          # 31 декабря 2025, 21:00 UTC
    assert len(stats.build(1, "x", 2026, raw, {}, 3, date(2026, 5, 1)).ms) == 1
    assert len(stats.build(1, "x", 2026, raw, {}, 0, date(2026, 5, 1)).ms) == 0


def consts():
    heroes = {int(k): {"name": v["localized_name"], "key": v["name"].removeprefix("npc_dota_hero_"), "attr": v["primary_attr"], "roles": v["roles"]}
              for k, v in CONST_HEROES.items()}
    return heroes, {v["id"]: {"name": v["dname"], "key": k} for k, v in CONST_ITEMS.items() if v["qual"] != "consumable"}


SHAPES = [dict(n=20), dict(n=20, heroes=1), dict(n=25, heroes=2, focus=.5), dict(n=60, win=1), dict(n=60, win=0), dict(n=300, win=.6),
          dict(n=300, win=.4), dict(n=90, hours=[21, 22, 23]), dict(n=90, hours=[4, 5, 6]), dict(n=90, hours=[12]), dict(n=40, empty=True),
          dict(n=1500, heroes=40, focus=0), dict(n=80, mates=0), dict(n=3000, focus=.9)]


@pytest.mark.parametrize("shape", SHAPES, ids=str)
@pytest.mark.parametrize("before", [0, 200])
def test_story_never_breaks(shape, before):
    """Сценарий собирается для игроков любой формы, и цифры в нём сходятся."""
    heroes, items = consts()
    for seed in range(1, 5):
        raw = matches(seed, year=2026, **shape) + matches(seed + 50, before, 2025, focus=0, heroes=40)
        y = stats.build(777, "<b>x</b>", 2026, raw, {1000: "<img src=x>", 1001: "Вася"}, 3, date(2026, 12, 31))
        slides = story.write(y, heroes, items)
        assert 6 <= len(slides) <= 13
        assert y.total.n == shape["n"] == sum(l.n for l in y.months.values()) == sum(l.n for l in y.hours.values()) == sum(l.n for _, l in y.heroes)
        for s in slides:
            words = " ".join(map(str, [s.title, *s.text, s.fine]))
            assert not any(x in words for x in ("OpenDota", "Dotabuff", "Valve"))    # источники на картинках не пишем
            assert "None" not in words and "nan" not in words and "<img" not in words and "<b>x" not in words


def test_traits():
    heroes, _ = consts()
    table = archetype.traits(heroes)
    words = [t[0] for t in table]
    assert len(set(words)) == len(words) and all(w.endswith(("ый", "ий", "ой")) or w.endswith("ся") or w.endswith("ший") for w in words)
    raw = matches(1, 400, 2026) + matches(2, 300, 2025)
    y = stats.build(777, "x", 2026, raw, {1000: "<b>Вася</b>"}, 3, date(2026, 12, 31))
    for word, measure, usual, limit, tell in table:
        assert limit > usual, word                       # иначе порог работает наоборот
        value = measure(y)
        if value is not None:
            why = str(tell(y, value))
            assert why.endswith(".") and "None" not in why and "<b>Вася" not in why, (word, why)


@pytest.mark.parametrize("shape, word", [
    (dict(n=300, hours=[22, 23, 0], win=.5), "ночной"), (dict(n=300, win=.75), "победный"), (dict(n=300, focus=.9), "верный"),
    (dict(n=150, mates=0), "одинокий")])
def test_type_matches_habit(shape, word):
    """Привычка, которую мы заложили в игрока, проходит порог."""
    heroes, _ = consts()
    y = stats.build(777, "x", 2026, matches(5, year=2026, **shape), {1000: "a", 1001: "b", 1002: "c"}, 3, date(2026, 12, 31))
    _, measure, usual, limit, _ = next(t for t in archetype.traits(heroes) if t[0] == word)
    assert (measure(y) - usual) / (limit - usual) >= 1


def test_store(tmp_path):
    from recap.store import Store
    s = Store(tmp_path / "a.db")
    assert s.tz(1, 3) == 3
    s.set_tz(1, 5)
    assert s.tz(1, 3) == 5
    assert [s.spend(1, 2) for _ in range(3)] == [True, True, False]
    s.refund(1)
    assert s.spend(1, 2)


def test_cards(tmp_path):
    import os
    import time

    from recap.cards import KEEP, Cards
    from recap.store import Store
    c = Cards(Store(tmp_path / "a.db"), tmp_path / "img", limit_gb=1)
    a = c.add("k", 1, 2025, "подпись", [("01-а.jpg", b"1"), ("02-б.jpg", b"2")], 60)
    assert c.fresh("k").token == a.token and c.fresh("other") is None and c.get("../../etc") is None
    c.remember(a, "photos", {1: "id"})
    c.remember(c.get(a.token), "photos", {0: "id0"})
    assert c.get(a.token).photos == ["id0", "id"] and c.get(a.token).path(1).read_bytes() == b"2"
    c.forget(a, "photos")
    assert c.get(a.token).photos == [None, None]
    assert c.fresh(c.add("old", 1, 2025, "", [("1", b"1")], -1).token) is None      # срок вышел

    os.utime(a.dir, (time.time() - KEEP - 9,) * 2)                                   # картинки старые
    c.clean()
    assert not a.dir.exists() and c.fresh("k") is None and c.get(a.token)
    b = c.add("k2", 1, 2025, "", [("1", b"x" * 100)], 60)
    os.utime(b.dir, (time.time() - 60,) * 2)
    c.limit = 150
    d = c.add("k3", 1, 2025, "", [("1", b"x" * 100)], 60)
    c.clean()                                                                        # места мало: уходит самое давнее
    assert not b.dir.exists() and d.dir.exists()


@pytest.mark.parametrize("text, name", [("ournicks", "@ournicks"), (" @ournicks ", "@ournicks"), ("https://t.me/ournicks/", "@ournicks"), ("", "")])
def test_channel_name(text, name):
    from recap.config import channel_name
    assert channel_name(text) == name


def post(n: int, body: str) -> str:
    return f'<div data-post="nicks/{n}"><div class="tgme_widget_message_text js-message_text" dir="auto">{body}</div></div>'


def test_nicks_from_channel_page():
    from recap.nicks import parse
    page = (post(12, "HuKo.B.Gelik") + post(13, "Подборка ников для модников<br/><br/>LADA-BRABUS<br/>K/\\UEHT&amp;KO<br/>nu3ga.Te6e") +
            post(14, '<a href="https://t.me/friend">friend</a><br/>Ad_Nick') + post(15, "предложка") + post(16, "Max+79990001122") +
            post(17, 'smile<i class="emoji"><b>x</b></i>') + post(18, "x" * 40) + post(19, "1. de_dust 5%"))
    assert parse(page) == (["HuKo.B.Gelik", "LADA-BRABUS", "K/\\UEHT&KO"], 12)
    assert parse("<html></html>") == ([], None)


@pytest.mark.parametrize("nick, bad", [("PENIS.HARD", True), ("xapakupu_xyem", True), ("e6y4uu_c/\\y4au", True), ("y6ePu_nu3Dy", True), ("a.MHe.xyJlu", True),
                                       ("6blJIA_KOMAH∆A", False), ("dBa_po_TpaNsLuTy", False), ("Yves_Saint_LAGMAN", False), ("HuKo.B.Gelik", False), ("xyJluraH", False)])
def test_rude_nicks(nick, bad):
    from recap.nicks import rude
    assert rude(nick) is bad


def test_nicks_pick():
    from recap.nicks import SHORT, SPARE, Nicks, fits, width
    assert all(fits(n) for n in SPARE)
    n = Nicks(None, "@nicks")
    assert n.pick("a") == SPARE                                  # канал ещё не прочитан
    n.pool = [f"nick_{i}" for i in range(20)] + [f"long_long_nick_{i}" for i in range(20)]
    picks = {n.pick(str(i)) for i in range(50)}
    assert len(picks) > 40 and n.pick("a") == n.pick("a")
    assert all(len(set(p)) == 4 and width(p[0]) <= SHORT and width(p[1]) <= SHORT for p in picks)
