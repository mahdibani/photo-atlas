#!/bin/bash
# Runs once, when the database is empty: each service gets its own user, which can
# only use its own database.
set -eu
mongosh --quiet -u "$MONGO_INITDB_ROOT_USERNAME" -p "$MONGO_INITDB_ROOT_PASSWORD" --eval '
  for (const [name, pwd] of [["photographers", process.env.PHOTOGRAPHERS_PASSWORD], ["photos", process.env.PHOTOS_PASSWORD]])
    db.getSiblingDB(name).createUser({ user: name, pwd, roles: ["readWrite"] })
' >/dev/null
