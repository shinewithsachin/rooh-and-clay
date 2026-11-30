#!/bin/sh
# Runs once, when the database volume is first created. The app gets its own role that
# owns its database but cannot create roles or databases (the superuser stays separate).
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<EOSQL
CREATE ROLE rooh_app LOGIN PASSWORD '${APP_DB_PASSWORD}';
CREATE DATABASE rooh_and_clay OWNER rooh_app;
EOSQL
