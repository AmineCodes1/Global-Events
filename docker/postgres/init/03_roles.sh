#!/bin/bash
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv nifi_password NIFI_WRITER_PASSWORD
\getenv grafana_password GRAFANA_RO_PASSWORD

DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'nifi_writer') THEN
    CREATE ROLE nifi_writer LOGIN;
  END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'grafana_ro') THEN
    CREATE ROLE grafana_ro LOGIN;
  END IF;
END $$;

ALTER ROLE nifi_writer WITH LOGIN PASSWORD :'nifi_password';
ALTER ROLE grafana_ro WITH LOGIN PASSWORD :'grafana_password';

GRANT CONNECT ON DATABASE events TO nifi_writer, grafana_ro;
GRANT USAGE ON SCHEMA public TO nifi_writer, grafana_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO grafana_ro;
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO grafana_ro;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO nifi_writer;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO nifi_writer;
GRANT EXECUTE ON FUNCTION fn_new_alerts(double precision) TO nifi_writer;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT ON TABLES TO grafana_ro;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO nifi_writer;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO nifi_writer;
SQL
