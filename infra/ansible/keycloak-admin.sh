#!/bin/sh
# Manages the accounts, on the server. The administration console of Keycloak is not
# public, so this uses its command line. Examples:
#   keycloak-admin get users --fields username,createdTimestamp
#   keycloak-admin update realms/photo-atlas -s registrationAllowed=false
set -eu
case "$*" in *realms/*) ;; *) set -- "$@" -r photo-atlas ;; esac

exec k3s kubectl -n photo-atlas exec deploy/keycloak -- sh -c '
  export JAVA_OPTS="-Xmx64m" # leave the memory to the server
  config=$(mktemp)
  trap "rm -f $config" EXIT
  /opt/keycloak/bin/kcadm.sh config credentials --config "$config" --realm master \
    --server http://localhost:8080/auth --user admin --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" 2>/dev/null
  /opt/keycloak/bin/kcadm.sh "$@" --config "$config"
' keycloak-admin "$@"
