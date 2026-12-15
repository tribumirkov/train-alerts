#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username postgres --dbname railnudge --set=pw="$(cat /run/secrets/role)" <<'SQL'
CREATE ROLE rail LOGIN PASSWORD :'pw';
GRANT CONNECT ON DATABASE railnudge TO rail;
GRANT USAGE,CREATE ON SCHEMA public TO rail;
SQL
