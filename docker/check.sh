#!/bin/sh
# Check how an image starts and stops, with the hardening of compose.yaml.
#
#   sh docker/check.sh slicebook:e2e
set -eu

IMAGE="${1:?usage: check.sh <image>}"
NAME="slicebook-check-$$"
HARDENING="--read-only --tmpfs /tmp --cap-drop ALL --cap-add CHOWN --cap-add DAC_OVERRIDE
  --cap-add SETGID --cap-add SETUID --security-opt no-new-privileges:true"
# Keep Git Bash on Windows from rewriting the container paths.
export MSYS_NO_PATHCONV=1

cleanup() {
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  docker volume rm "$NAME" >/dev/null 2>&1 || true
}
trap cleanup EXIT

expect() { # expect <description> <wanted text> <actual text>
  case "$3" in
    *"$2"*) echo "ok    $1" ;;
    *) echo "FAIL  $1"; echo "      wanted: $2"; echo "      got:    $3"; exit 1 ;;
  esac
}
# The options are meant to be split into words.
# shellcheck disable=SC2086
run() {
  docker run --rm $HARDENING "$@" 2>&1 || true
}

expect "runs as PUID:PGID and can write to both volumes" "1234:1235 written" "$(run -e PUID=1234 -e PGID=1235 \
  "$IMAGE" sh -c 'touch /data/a /library/a && echo "$(stat -c %u:%g /library/a) written"')"
expect "refuses to run as root" "is refused" "$(run -e PUID=0 "$IMAGE" true)"
expect "refuses a PUID that is not a number" "must be numbers" "$(run -e PUID=abc "$IMAGE" true)"
expect "accepts an identity given with --user" "1500" "$(run --user 1500:1500 "$IMAGE" id -u)"

docker volume create "$NAME" >/dev/null
docker run --rm -v "$NAME:/library" --entrypoint sh "$IMAGE" -c 'touch /library/mine' >/dev/null
expect "explains a library it cannot write to" "/library is not writable" "$(run -v "$NAME:/library" "$IMAGE" true)"
expect "gives the reason" "Permission denied" "$(run -v "$NAME:/library" "$IMAGE" true)"
expect "leaves the owner of a filled library alone" "0:0" "$(docker run --rm -v "$NAME:/library" \
  --entrypoint stat "$IMAGE" -c %u:%g /library)"

# A shared folder of a NAS, that a group may write to and nobody else.
docker run --rm -v "$NAME:/library" --entrypoint sh "$IMAGE" -c 'chown 0:101 /library && chmod 770 /library' >/dev/null
expect "refuses a group that may not write" "not writable by 1026:100" "$(run -e PUID=1026 -e PGID=100 \
  -v "$NAME:/library" "$IMAGE" true)"
expect "writes as the group that may, and leaves nothing behind" "1026:101 mine note" "$(run -e PUID=1026 -e PGID=101 \
  -v "$NAME:/library" "$IMAGE" sh -c 'touch /library/note && echo "$(stat -c %u:%g /library/note)" $(ls -A /library)')"

# shellcheck disable=SC2086
docker run -d --name "$NAME" $HARDENING "$IMAGE" >/dev/null
tries=0
until [ "$(docker inspect -f '{{.State.Health.Status}}' "$NAME")" = healthy ]; do
  tries=$((tries + 1))
  [ "$tries" -lt 60 ] || { docker logs "$NAME"; echo "FAIL  becomes healthy"; exit 1; }
  sleep 0.5
done
echo "ok    becomes healthy"
expect "keeps no privilege" "CapEff:	0000000000000000" "$(docker exec "$NAME" grep CapEff /proc/1/status)"
code="$(docker exec "$NAME" python -m slicebook setup-code)"
expect "gives the setup code on demand" "ok" "$(echo "$code" | grep -Eqx '([0-9A-Z]{4}-){2}[0-9A-Z]{4}' && echo ok)"
expect "gives the same setup code in the logs" "$code" "$(docker logs "$NAME" 2>&1)"
expect "refuses a new password for nobody" "No account" "$(docker exec "$NAME" python -m slicebook \
  new-password nobody 2>&1 || true)"
expect "leaves no file of root in the data" "[]" "[$(docker exec "$NAME" find /data -user root)]"
docker exec "$NAME" python -c "
import urllib.error, urllib.request
try:
    urllib.request.urlopen('http://127.0.0.1:8020/s/secret-token?name=alice')
except urllib.error.HTTPError:
    pass"
logs="$(docker logs "$NAME" 2>&1)"
expect "logs the request without the share token" '/s/[token]' "$logs"
case "$logs" in *secret-token* | *alice*) echo "FAIL  a share token is in the logs"; exit 1 ;; esac
docker stop "$NAME" >/dev/null
expect "stops cleanly" "0" "$(docker inspect -f '{{.State.ExitCode}}' "$NAME")"
expect "had time to close the database" '"event": "stopped"' "$(docker logs "$NAME" 2>&1)"
