#!/usr/bin/env bash
# Настроить чистый сервер с Ubuntu и запустить бота. Повторный запуск безопасен.
#   ./server.sh       в первый раз спросит токен
#   ./server.sh new   спросит новый токен, чтобы сменить бота
set -euo pipefail
cd "$(dirname "$0")"
api=${TELEGRAM_API:-https://api.telegram.org}
die() { printf '\n%s\n' "$1" >&2; exit 1; }
get() { sed -n "s/^$1=//p" .env | tail -1 | tr -d '[:space:]'; }
put() {   # записать настройку в .env, раскомментировав строку, если она выключена
  if grep -qE "^(# *)?$1=" .env; then sed -E "s|^(# *)?$1=.*|$1=$2|" .env > .env.new && mv .env.new .env
  else printf '%s=%s\n' "$1" "$2" >> .env; fi
}
[ "$(id -u)" = 0 ] || die "Запусти от root: sudo ./server.sh"

echo "1/5 Проверяю, открывается ли Telegram…"
for url in "$api" https://t.me; do
  curl -sS -m 10 -o /dev/null "$url" 2>/dev/null || die "С этого сервера не открывается $url. Бот тут работать не будет, нужен сервер в другой стране."
done

# --- память ---
ram=$(free -m | awk '/^Mem:/ {print $2}'); swap=$(free -m | awk '/^Swap:/ {print $2}')
if [ "$ram" -lt 1800 ] && [ "$swap" -lt 1000 ] && [ ! -e /swapfile ]; then
  echo "2/5 Памяти $ram МБ, добавляю 2 ГБ запасной…"
  if fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile; then
    grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
  else
    rm -f /swapfile; echo "Не вышло, продолжаю без неё."
  fi
else
  echo "2/5 Памяти хватает."
fi

# --- Docker ---
if docker compose version >/dev/null 2>&1; then echo "3/5 Docker уже стоит."
else
  echo "3/5 Ставлю Docker, это пара минут…"
  curl -fsSL https://get.docker.com -o /tmp/get-docker.sh && sh /tmp/get-docker.sh >/tmp/get-docker.log 2>&1 || die "Docker не поставился. Подробности: tail /tmp/get-docker.log"
fi

echo "4/5 Настройки."
umask 077
[ -f .env ] || cp .env.example .env
token=$(get BOT_TOKEN)
if [ -z "$token" ] || [ "${1:-}" = new ]; then
  echo "Вставь токен от @BotFather и нажми Enter. На экране он не появится, это нормально."
  read -rs token; token=$(printf %s "$token" | tr -d '[:space:]')
fi
[[ $token =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]] || die "Это не похоже на токен. Он выглядит так: 123456789:ABC… Запусти ещё раз."
# адрес с токеном передаём через ввод, чтобы его не было видно в списке процессов
me=$(printf 'url = "%s/bot%s/getMe"\n' "$api" "$token" | curl -sS -m 20 -K -) || die "Telegram не ответил. Запусти ещё раз."
[[ $me == *'"ok":true'* ]] || die "Telegram не принял токен. Проверь его в @BotFather и запусти: ./server.sh new"
name=$(printf %s "$me" | sed -nE 's/.*"username": ?"([^"]+)".*/\1/p')
put BOT_TOKEN "$token"
if [ -z "$(get DOMAIN)" ]; then
  ip=$(curl -4 -sS -m 10 https://api.ipify.org || true)
  [[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ ]] || die "Не узнал IP сервера. Впиши DOMAIN в файл .env сам и запусти ещё раз."
  put DOMAIN "${ip//./-}.sslip.io"
fi
put COMPOSE_PROFILES web
if [ "$ram" -lt 1800 ]; then put RENDER_WORKERS 1; put IMAGES_GB 3; fi
host=$(get DOMAIN)
if command -v ufw >/dev/null && ufw status | grep -q '^Status: active'; then ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null; fi

echo
echo "Останови этого бота везде, где он ещё запущен: в Codespaces это Ctrl+C. Потом нажми здесь Enter."
read -r _ || true
echo "5/5 Собираю и запускаю. Первый раз это несколько минут…"
docker compose up -d --build --force-recreate || die "Не запустилось, причина в строках выше. Если там «port is already allocated» или «address already in use», порт 80 или 443 занят другой программой."
ready=
for _ in $(seq 60); do
  if [[ $(docker compose logs --no-color bot 2>/dev/null) == *"бот запущен"* ]]; then ready=1; break; fi
  sleep 2
done
[ -n "$ready" ] || { docker compose logs --no-color --tail 30 bot; die "Бот не запустился, причина в строках выше."; }
echo "Бот запущен, жду сертификат для приложения…"
seen=
for _ in $(seq 45); do
  if [ "$(curl -s -m 8 -o /dev/null -w '%{http_code}' "https://$host/app")" = 200 ]; then seen=1; break; fi
  sleep 2
done

echo
if [ -n "$seen" ]; then echo "Готово! Открой на телефоне https://t.me/$name, нажми /start, потом «Рекап»."
else echo "Бот работает, но приложение по адресу https://$host/app пока не отвечает. Подожди пару минут и открой адрес в браузере. Подробности: docker compose logs https"; fi
echo "Терминал можно закрыть, бот продолжит работать."
log=$(docker compose logs --no-color bot 2>/dev/null)
[[ $log != *"бот не администратор"* ]] || echo "ВАЖНО: добавь @$name в администраторы канала, без этого рекап не получит никто. Перезапускать не нужно."
[[ $log != *"inline-режим выключен"* ]] || echo "Включи /setinline в @BotFather и выполни: docker compose restart bot"
[[ $log != *"terminated by other getUpdates"* ]] || echo "ВНИМАНИЕ: этот же бот запущен где-то ещё, останови его там."
