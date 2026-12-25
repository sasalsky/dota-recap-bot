#!/bin/sh
# Бот работает от обычного пользователя. На Amvera диск подключается уже после сборки и может принадлежать root, поэтому сначала отдаём папку боту.
if [ "$(id -u)" = 0 ]; then
  chown -R pwuser "$DATA_DIR" 2>/dev/null || true
  as="setpriv --reuid=pwuser --regid=pwuser --init-groups"
  if $as test -w "$DATA_DIR" 2>/dev/null; then
    export HOME=/home/pwuser
    exec $as "$@"
  fi
fi
exec "$@"
