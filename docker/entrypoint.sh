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
# By writing for real: a NAS such as a Synology has access rights of its own, which only know its users
# and its groups, and which the owner of a folder says nothing about.
for dir in /data /library; do
  # shellcheck disable=SC2016
  reason="$(as_user sh -c ': > "$1/.slicebook-test" && rm -f "$1/.slicebook-test"' sh "$dir" 2>&1)" ||
    fail "$dir is not writable by $PUID:$PGID ($reason).
  Set PUID and PGID in compose.yaml to someone who can write there, or change the owner of the folder.
  Only the group of PGID counts, and not the other groups of that person.
  On a Synology: https://github.com/WorldOfGZ/slicebook/blob/main/docs/install.md#on-a-synology-nas"
done

export HOME=/tmp
exec setpriv --reuid="$PUID" --regid="$PGID" --clear-groups --no-new-privs -- "$@"
