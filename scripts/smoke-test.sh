#!/bin/sh
# Checks that the services work together: creates two users and two photos, then
# reads the statistics. Start the services first: docker compose up -d --build --wait
set -eu

PHOTOGRAPHER=${PHOTOGRAPHER:-http://localhost:8001}
PHOTO=${PHOTO:-http://localhost:8002}
ANALYTICS=${ANALYTICS:-http://localhost:8003}/api/v1

# New names each time, so the test can run again. The header replaces the gateway.
RUN=$(date +%s)
A=a$RUN; B=b$RUN
as() { printf 'X-Userinfo: %s' "$(printf '{"sub":"%s"}' "$1" | base64 | tr -d '\n')"; }
DIR=$(mktemp -d); trap 'rm -rf "$DIR"' EXIT
# A small red PNG
base64 -d > "$DIR/photo.png" <<'PNG'
iVBORw0KGgoAAAANSUhEUgAAAAUAAAAFCAYAAACNbyblAAAAHElEQVQI12P4//8/w38GIAXDIBKE0DHxgljNBAAO9TXL0Y4OHwAAAABJRU5ErkJggg==
PNG

# expect STATUS DESCRIPTION curl-arguments...
expect() {
  want=$1; what=$2; shift 2
  got=$(curl -sS -o "$DIR/body" -w '%{http_code}' "$@")
  if [ "$got" != "$want" ]; then
    echo "FAIL $what: got $got, expected $want"; cat "$DIR/body"; exit 1
  fi
  echo "ok   $what ($got)"
}
contains() { grep -q "$1" "$DIR/body" || { echo "FAIL missing $1 in:"; cat "$DIR/body"; exit 1; }; }
json='Content-Type: application/json'

for name in "$A" "$B"; do
  expect 201 "create profile $name" -H "$(as "$name")" -H "$json" "$PHOTOGRAPHER/photographers" \
    -d "{\"display_name\":\"$name\",\"first_name\":\"Test\",\"last_name\":\"User\"}"
done
expect 401 "upload without identity" -F "file=@$DIR/photo.png" "$PHOTO/gallery/$A"
expect 403 "upload to somebody else" -H "$(as "$B")" -F "file=@$DIR/photo.png" "$PHOTO/gallery/$A"
for n in 1 2; do
  expect 201 "upload photo $n" -H "$(as "$A")" -F "file=@$DIR/photo.png" "$PHOTO/gallery/$A"
done
expect 200 "describe photo 1" -X PUT -H "$(as "$A")" -H "$json" "$PHOTO/photo/$A/1/attributes" \
  -d '{"title":"Summer swim","comment":"warm water and white sand","location":"Barcelona, Spain"}'
contains '"red"' # tag computed by tags-service
expect 200 "describe photo 2" -X PUT -H "$(as "$A")" -H "$json" "$PHOTO/photo/$A/2/attributes" \
  -d '{"title":"Beach holiday","comment":"swimming in the sea with friends","location":"Springfield"}'

expect 200 "statistics by country" "$ANALYTICS/photographers/$A/locations/statistics?group_by=country"
contains '"name":"Spain","photo_count":1'
contains '"unclassified_photos":1'
expect 200 "groups of similar photos" "$ANALYTICS/photographers/$A/semantic-groups"
contains '"total_groups":1' # two beach photos: one group
expect 200 "global statistics" "$ANALYTICS/locations/statistics?group_by=city"
expect 404 "unknown photographer" "$ANALYTICS/photographers/nobody/semantic-groups"

for n in 1 2; do expect 204 "delete photo $n" -X DELETE -H "$(as "$A")" "$PHOTO/photo/$A/$n"; done
for name in "$A" "$B"; do expect 204 "delete profile $name" -X DELETE -H "$(as "$name")" "$PHOTOGRAPHER/photographers/$name"; done
echo "All services work together."
