#!/usr/bin/env bash
# Проверить бота без сервера и домена: в GitHub Codespaces или на своём компьютере с Docker.
set -euo pipefail
cd "$(dirname "$0")"
api=${TELEGRAM_API:-https://api.telegram.org}
dc() { docker compose -f docker-compose.yml -f docker-compose.test.yml "$@"; }
die() { printf '\n%s\n' "$1" >&2; exit 1; }

docker info >/dev/null 2>&1 || die "Docker не запущен. В Codespaces подожди минуту и попробуй снова, на компьютере открой Docker Desktop."

# --- токен ---
umask 077
[ -f .env ] || cp .env.example .env
token=$(sed -n 's/^BOT_TOKEN=//p' .env | tail -1 | tr -d '[:space:]')
if [ -z "$token" ]; then
  echo "Вставь токен от @BotFather и нажми Enter. На экране он не появится, это нормально."
  read -rs token
  token=$(printf %s "$token" | tr -d '[:space:]')
fi
[[ $token =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]] || die "Это не похоже на токен. Он выглядит так: 123456789:ABC… Запусти ещё раз."
# адрес с токеном передаём через ввод, чтобы его не было видно в списке процессов
me=$(printf 'url = "%s/bot%s/getMe"\n' "$api" "$token" | curl -sS -m 20 -K -) || die "Отсюда не открывается Telegram."
[[ $me == *'"ok":true'* || $me == *'"ok": true'* ]] || die "Telegram не принял токен. Проверь его в @BotFather, исправь BOT_TOKEN в файле .env и запусти ещё раз."
name=$(printf %s "$me" | sed -nE 's/.*"username": ?"([^"]+)".*/\1/p')
if grep -q '^BOT_TOKEN=' .env; then
  sed "s|^BOT_TOKEN=.*|BOT_TOKEN=$token|" .env > .env.new && mv .env.new .env
else
  printf '\nBOT_TOKEN=%s\n' "$token" >> .env
fi

# --- временный адрес ---
trap 'echo; echo "Останавливаю…"; dc stop >/dev/null 2>&1 || true' EXIT
echo "Получаю временный адрес…"
dc up -d --force-recreate --no-deps tunnel
host=
for _ in $(seq 45); do
  host=$(dc logs --no-color tunnel 2>/dev/null | grep -oE '[a-z0-9-]+\.trycloudflare\.com' | grep -v '^api\.' | tail -1 || true)
  [ -n "$host" ] && break
  sleep 1
done
[ -n "$host" ] || die "Cloudflare не выдал адрес. Подожди пару минут и запусти ещё раз. Подробности: docker compose -f docker-compose.yml -f docker-compose.test.yml logs tunnel"

# --- бот ---
echo "Собираю бота. Первый раз это займёт несколько минут…"
TEST_DOMAIN=$host dc up -d --build --force-recreate --no-deps bot
ready=
for _ in $(seq 60); do
  if [[ $(dc logs --no-color bot 2>/dev/null) == *"бот запущен"* ]]; then ready=1; break; fi
  sleep 1
done
[ -n "$ready" ] || { dc logs --no-color --tail 30 bot; die "Бот не запустился, причина в строках выше."; }

cat <<TEXT

Готово! Открой на телефоне:  https://t.me/$name
Нажми /start, потом «Рекап» рядом с полем ввода.

Бот работает, пока открыто это окно. Остановить: Ctrl+C.
TEXT
[[ $me == *'"supports_inline_queries":true'* || $me == *'"supports_inline_queries": true'* ]] || echo "Картинки друзьям пока не уходят: включи /setinline в @BotFather и запусти ещё раз."
if [[ $(dc logs --no-color bot 2>/dev/null) == *"бот не администратор"* ]]; then
  echo "ВАЖНО: добавь @$name в администраторы канала. Пока его там нет, рекап не получит никто. Перезапускать потом не нужно."
fi
echo
dc logs -f --no-log-prefix --since 5m bot
