#!/bin/sh
# Asks Azure to stop ("deallocate") this server, so that it is no longer charged.
set -eu

METADATA=http://169.254.169.254/metadata # only reachable from the server itself

metadata() { curl -sSf --retry 5 --max-time 10 -H "Metadata: true" "$METADATA/$1"; }

server=$(metadata "instance/compute/resourceId?api-version=2021-02-01&format=text")
token=$(metadata "identity/oauth2/token?api-version=2018-02-01&resource=https%3A%2F%2Fmanagement.azure.com%2F" |
  python3 -c 'import json, sys; print(json.load(sys.stdin)["access_token"])')

# The token is sent through the standard input, so it is not visible in the process list.
printf 'Authorization: Bearer %s' "$token" |
  curl -sSf --retry 5 --max-time 30 -X POST -d "" -H @- \
    "https://management.azure.com$server/deallocate?api-version=2024-07-01"
