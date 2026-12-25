"""Русские числа, даты и склонения."""
from datetime import date

NB = "\u00a0"
MONTH = "январь февраль март апрель май июнь июль август сентябрь октябрь ноябрь декабрь".split()
MONTH_GEN = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()
MONTH_ABBR = "Янв Фев Мар Апр Май Июн Июл Авг Сен Окт Ноя Дек".split()


def plural(n: int, one: str, few: str, many: str) -> str:
    n = abs(n)
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def num(n: float) -> str:
    return f"{round(n):,}".replace(",", NB)


def dec(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


def big(n: float) -> str:
    """15316785 -> 15,3 млн; 424673 -> 425 тыс."""
    if n >= 999_500:
        return f"{dec(n / 1e6).removesuffix(',0')}{NB}млн"
    if n >= 10_000:
        return f"{round(n / 1000)}{NB}тыс."
    return num(n)


def count(n: int, one: str, few: str, many: str) -> str:
    return f"{num(n)}{NB}{plural(n, one, few, many)}"


def games(n: int) -> str:
    return count(n, "катка", "катки", "каток")


def wins(n: int) -> str:
    return count(n, "победа", "победы", "побед")


def day(d: date) -> str:
    return f"{d.day}{NB}{MONTH_GEN[d.month - 1]}"


def day_short(d: date) -> str:
    return f"{d.day}{NB}{'мая' if d.month == 5 else MONTH_ABBR[d.month - 1].lower()}"


def span(a: date, b: date) -> str:
    if a == b:
        return day(a)
    if a.month == b.month:
        return f"{a.day}–{day(b)}"
    return f"{day(a)} – {day(b)}"


def clock(sec: int) -> str:
    return f"{sec // 60}:{sec % 60:02}"


def every(sec: float) -> str:
    """Интервал для «каждые ...»: 195 -> 3 минуты 15 секунд."""
    m, s = divmod(round(sec), 60)
    out = [count(m, "минуту", "минуты", "минут")] if m else []
    if s or not m:
        out.append(count(s, "секунду", "секунды", "секунд"))
    return " ".join(out)


def pct(x: float) -> str:
    return f"{int(x * 100 + .5)}%"
