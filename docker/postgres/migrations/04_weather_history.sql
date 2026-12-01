-- Store Open-Meteo hourly archive observations without overwriting current weather.
CREATE TABLE IF NOT EXISTS weather_history (
  location_id TEXT NOT NULL,
  observed_at_text TEXT NOT NULL,
  observed_at TIMESTAMPTZ NOT NULL,
  city TEXT,
  country TEXT,
  latitude DOUBLE PRECISION,
  longitude DOUBLE PRECISION,
  temperature_c DOUBLE PRECISION,
  wind_speed_ms DOUBLE PRECISION,
  precipitation_mm DOUBLE PRECISION,
  weather_code INTEGER,
  ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  geom geography(Point,4326),
  PRIMARY KEY (location_id, observed_at_text)
);

CREATE INDEX IF NOT EXISTS weather_history_time_idx
  ON weather_history (observed_at DESC);
CREATE INDEX IF NOT EXISTS weather_history_geom_idx
  ON weather_history USING GIST (geom);

CREATE OR REPLACE FUNCTION tg_weather_history() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.longitude IS NOT NULL AND NEW.latitude IS NOT NULL THEN
    NEW.geom := ST_SetSRID(ST_MakePoint(NEW.longitude, NEW.latitude), 4326)::geography;
  END IF;
  IF NEW.observed_at_text IS NOT NULL THEN
    NEW.observed_at := (NEW.observed_at_text || 'Z')::timestamptz;
  END IF;
  NEW.ingested_at := now();
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_weather_history ON weather_history;
CREATE TRIGGER trg_weather_history BEFORE INSERT OR UPDATE ON weather_history
FOR EACH ROW EXECUTE FUNCTION tg_weather_history();

GRANT SELECT, INSERT, UPDATE, DELETE ON weather_history TO nifi_writer;
GRANT SELECT ON weather_history TO grafana_ro;
