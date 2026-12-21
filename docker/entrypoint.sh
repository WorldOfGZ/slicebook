#!/bin/sh
# Start as PUID:PGID instead of root, so that files on the host belong to the expected user.
set -eu

fail() {
  echo "slicebook: $1" >&2
  exit 1
}

if [ "$(id -u)" -ne 0 ]; then
  # Started with `user:` or `--user`: the identity is already chosen.
  exec "$@"
fi

case "$PUID$PGID" in
  *[!0-9]*) fail "PUID and PGID must be numbers (PUID=$PUID, PGID=$PGID)" ;;
esac
[ "$PUID" -ne 0 ] || fail "PUID=0 would run the application as root, which is refused"

as_user() {
  setpriv --reuid="$PUID" --regid="$PGID" --clear-groups -- "$@"
}

# /data is ours. /library may be a large network share: only an empty folder, such as the one
# Docker creates as root on the first start, is handed over.
chown -R "$PUID:$PGID" /data 2>/dev/null || true
if [ -z "$(ls -A /library)" ]; then
  chown "$PUID:$PGID" /library 2>/dev/null || true
fi
for dir in /data /library; do
  as_user test -w "$dir" || fail "$dir is not writable by $PUID:$PGID. Change its owner on the host, or set PUID and PGID to match it."
done

export HOME=/tmp
exec setpriv --reuid="$PUID" --regid="$PGID" --clear-groups --no-new-privs -- "$@"
