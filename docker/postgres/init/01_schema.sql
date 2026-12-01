CREATE EXTENSION IF NOT EXISTS postgis;
ALTER DATABASE events SET timezone TO 'UTC';

CREATE TABLE flights_latest (
  icao24 TEXT PRIMARY KEY,
  callsign TEXT,
  origin_country TEXT,
  continent TEXT,
  longitude DOUBLE PRECISION,
  latitude DOUBLE PRECISION,
  baro_altitude_m DOUBLE PRECISION,
  geo_altitude_m DOUBLE PRECISION,
  velocity_ms DOUBLE PRECISION,
  heading_deg DOUBLE PRECISION,
  vertical_rate_ms DOUBLE PRECISION,
  on_ground BOOLEAN,
  squawk TEXT,
  last_contact_epoch BIGINT,
  last_contact TIMESTAMPTZ,
  ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  geom geography(Point,4326)
);
CREATE INDEX flights_geom_idx ON flights_latest USING GIST (geom);

CREATE TABLE flights_track (
  icao24 TEXT,
  ts TIMESTAMPTZ DEFAULT now(),
  longitude DOUBLE PRECISION,
  latitude DOUBLE PRECISION,
  altitude_m DOUBLE PRECISION
);
CREATE INDEX flights_track_idx ON flights_track (icao24, ts DESC);

CREATE TABLE earthquakes (
  id TEXT PRIMARY KEY,
  event_time_epoch_ms BIGINT,
  event_time TIMESTAMPTZ,
  updated_epoch_ms BIGINT,
  mag DOUBLE PRECISION,
  mag_type TEXT,
  place TEXT,
  depth_km DOUBLE PRECISION,
  longitude DOUBLE PRECISION,
  latitude DOUBLE PRECISION,
  tsunami SMALLINT,
  significance INTEGER,
  severity TEXT,
  url TEXT,
  source TEXT NOT NULL DEFAULT 'usgs',
  ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  geom geography(Point,4326)
);
CREATE INDEX quakes_geom_idx ON earthquakes USING GIST (geom);
CREATE INDEX quakes_time_idx ON earthquakes (event_time DESC);

CREATE TABLE quake_weather (
  quake_id TEXT PRIMARY KEY,
  temperature_c DOUBLE PRECISION,
  wind_speed_ms DOUBLE PRECISION,
  precipitation_mm DOUBLE PRECISION,
  fetched_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE fires (
  latitude DOUBLE PRECISION,
  longitude DOUBLE PRECISION,
  acq_date TEXT,
  acq_time TEXT,
  satellite TEXT,
  brightness DOUBLE PRECISION,
  frp DOUBLE PRECISION,
  confidence TEXT,
  frp_class TEXT,
  daynight TEXT,
  acq_datetime TIMESTAMPTZ,
  ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  geom geography(Point,4326),
  PRIMARY KEY (latitude, longitude, acq_date, acq_time, satellite)
);
CREATE INDEX fires_geom_idx ON fires USING GIST (geom);
CREATE INDEX fires_time_idx ON fires (acq_datetime DESC);

CREATE TABLE weather_current (
  location_id TEXT PRIMARY KEY,
  city TEXT,
  country TEXT,
  latitude DOUBLE PRECISION,
  longitude DOUBLE PRECISION,
  temperature_c DOUBLE PRECISION,
  wind_speed_ms DOUBLE PRECISION,
  precipitation_mm DOUBLE PRECISION,
  weather_code INTEGER,
  observed_at_text TEXT,
  observed_at TIMESTAMPTZ,
  ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  geom geography(Point,4326)
);

CREATE TABLE weather_history (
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
CREATE INDEX weather_history_time_idx ON weather_history (observed_at DESC);
CREATE INDEX weather_history_geom_idx ON weather_history USING GIST (geom);

CREATE TABLE alerts (
  alert_id BIGSERIAL PRIMARY KEY,
  alert_type TEXT NOT NULL,
  ref_key TEXT NOT NULL,
  severity TEXT NOT NULL,
  title TEXT NOT NULL,
  message TEXT NOT NULL,
  payload JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  notified_at TIMESTAMPTZ,
  UNIQUE (alert_type, ref_key)
);

CREATE TABLE pipeline_metrics (
  id BIGSERIAL PRIMARY KEY,
  source TEXT NOT NULL,
  status TEXT NOT NULL,
  records INTEGER,
  bytes BIGINT,
  batch_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX pipeline_metrics_idx ON pipeline_metrics (source, batch_at DESC);

CREATE VIEW v_events_map AS
  SELECT 'quake'::text AS event_type, id AS event_id, event_time AS ts,
         latitude, longitude, mag AS value, severity AS label, place AS detail
  FROM earthquakes
  WHERE event_time > now() - interval '24 hours'
  UNION ALL
  SELECT 'fire', concat_ws(':', latitude, longitude, acq_date, acq_time),
         acq_datetime, latitude, longitude, frp, frp_class, satellite
  FROM fires
  WHERE acq_datetime > now() - interval '24 hours';

CREATE VIEW v_flights_by_continent AS
  SELECT coalesce(continent, 'Unknown') AS continent,
         count(*) AS flights,
         round(avg(velocity_ms * 3.6)::numeric, 0) AS avg_speed_kmh
  FROM flights_latest
  WHERE last_contact > now() - interval '10 minutes' AND NOT on_ground
  GROUP BY 1;
