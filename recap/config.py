"""Настройки из переменных окружения (или файла .env рядом с docker-compose.yml)."""
import os
from dataclasses import dataclass
from pathlib import Path


def _int(name: str, default: int) -> int:
    return int(os.getenv(name) or default)


def channel_name(text: str) -> str:
    """@канал из любой записи: ournicks, @ournicks, https://t.me/ournicks."""
    name = text.strip().rstrip("/").rpartition("/")[2].lstrip("@")
    return f"@{name}" if name else ""


AMVERA = bool(os.getenv("AMVERA"))      # эту переменную задаёт сам хостинг: порт там из amvera.yml, а места и памяти меньше


@dataclass(frozen=True)
class Config:
    token: str = os.getenv("BOT_TOKEN", "")
    opendota_key: str = os.getenv("OPENDOTA_API_KEY", "")
    data_dir: Path = Path(os.getenv("DATA_DIR", "data"))
    channel: str = channel_name(os.getenv("CHANNEL", ""))       # @канал для обязательной подписки, пусто = не нужна
    domain: str = os.getenv("DOMAIN", "").strip().removeprefix("https://").strip("/")    # адрес сервера для кнопки «В историю»
    port: int = 8080 if AMVERA else _int("PORT", 8080)
    images_gb: int = _int("IMAGES_GB", 3 if AMVERA else 5)                # сколько места отдать готовым картинкам
    default_tz: int = _int("DEFAULT_TZ", 3)              # часы от UTC, 3 = Москва
    render_workers: int = _int("RENDER_WORKERS", 1 if AMVERA else 2)      # сколько рекапов рисуем одновременно
    daily_limit: int = _int("DAILY_LIMIT_PER_USER", 20)  # новых рекапов на человека в сутки
    telegram_api: str = os.getenv("TELEGRAM_API", "")    # свой Bot API сервер, обычно не нужен
    chromium_path: str = os.getenv("CHROMIUM_PATH", "")  # обычно не нужен
