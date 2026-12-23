#!/bin/sh
# Runs the tests of the services in Docker: nothing else to install.
#   sh scripts/unit-tests.sh           all the services
#   sh scripts/unit-tests.sh photo     only one
set -eu
cd "$(dirname "$0")/.."

NETWORK=photo-atlas-tests-$$
trap 'docker rm -f "$NETWORK-mongo" >/dev/null 2>&1 || true; docker network rm "$NETWORK" >/dev/null 2>&1 || true' EXIT

# run SERVICE TARGET [docker run arguments...]
run() {
  service=$1; target=$2; shift 2
  echo "== $service-service"
  docker build --quiet --target "$target" -t "photo-atlas-tests/$service" "services/$service-service" >/dev/null
  docker run --rm "$@"
}

for name in ${1:-location analytics photographer photo tags}; do
  case $name in
    location | analytics)
      run "$name" "$name-dev" "photo-atlas-tests/$name" pytest -q ;;
    photographer | photo) # with a real MongoDB
      if ! docker network inspect "$NETWORK" >/dev/null 2>&1; then
        docker network create "$NETWORK" >/dev/null
        docker run -d --name "$NETWORK-mongo" --network "$NETWORK" mongo:7.0 >/dev/null
      fi
      run "$name" test --network "$NETWORK" -e "MONGO_URL=mongodb://$NETWORK-mongo:27017" "photo-atlas-tests/$name" ;;
    tags)
      run tags test photo-atlas-tests/tags ;;
    *)
      echo "Unknown service: $name" >&2; exit 2 ;;
  esac
done

# A service and its client must have the same gRPC contract.
cmp services/location-service/proto/location.proto services/analytics-service/proto/location.proto
cmp services/tags-service/proto/tags.proto services/photo-service/proto/tags.proto
