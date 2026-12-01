CREATE OR REPLACE FUNCTION tg_flights() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.longitude IS NOT NULL AND NEW.latitude IS NOT NULL THEN
    NEW.geom := ST_SetSRID(ST_MakePoint(NEW.longitude, NEW.latitude), 4326)::geography;
  END IF;
  IF NEW.last_contact_epoch IS NOT NULL THEN
    NEW.last_contact := to_timestamp(NEW.last_contact_epoch);
  END IF;
  NEW.ingested_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER trg_flights BEFORE INSERT OR UPDATE ON flights_latest
FOR EACH ROW EXECUTE FUNCTION tg_flights();

CREATE OR REPLACE FUNCTION tg_quakes() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.longitude IS NOT NULL AND NEW.latitude IS NOT NULL THEN
    NEW.geom := ST_SetSRID(ST_MakePoint(NEW.longitude, NEW.latitude), 4326)::geography;
  END IF;
  IF NEW.event_time_epoch_ms IS NOT NULL THEN
    NEW.event_time := to_timestamp(NEW.event_time_epoch_ms / 1000.0);
  END IF;
  NEW.ingested_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER trg_quakes BEFORE INSERT OR UPDATE ON earthquakes
FOR EACH ROW EXECUTE FUNCTION tg_quakes();

CREATE OR REPLACE FUNCTION tg_fires() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.longitude IS NOT NULL AND NEW.latitude IS NOT NULL THEN
    NEW.geom := ST_SetSRID(ST_MakePoint(NEW.longitude, NEW.latitude), 4326)::geography;
  END IF;
  IF NEW.acq_date IS NOT NULL AND NEW.acq_time IS NOT NULL THEN
    NEW.acq_datetime := to_timestamp(
      NEW.acq_date || ' ' || lpad(NEW.acq_time, 4, '0'),
      'YYYY-MM-DD HH24MI'
    );
  END IF;
  NEW.ingested_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER trg_fires BEFORE INSERT OR UPDATE ON fires
FOR EACH ROW EXECUTE FUNCTION tg_fires();

CREATE OR REPLACE FUNCTION tg_weather() RETURNS trigger LANGUAGE plpgsql AS $$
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
CREATE TRIGGER trg_weather BEFORE INSERT OR UPDATE ON weather_current
FOR EACH ROW EXECUTE FUNCTION tg_weather();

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
CREATE TRIGGER trg_weather_history BEFORE INSERT OR UPDATE ON weather_history
FOR EACH ROW EXECUTE FUNCTION tg_weather_history();

CREATE OR REPLACE FUNCTION fn_new_alerts(min_mag DOUBLE PRECISION DEFAULT 5.5)
RETURNS TABLE (
  o_alert_id BIGINT,
  o_type TEXT,
  o_severity TEXT,
  o_title TEXT,
  o_message TEXT
) LANGUAGE plpgsql AS $$
BEGIN
  RETURN QUERY
  WITH quake_alerts AS (
    INSERT INTO alerts (alert_type, ref_key, severity, title, message, payload)
    SELECT 'QUAKE', q.id,
      CASE WHEN q.mag >= 7 THEN 'CRITICAL' WHEN q.mag >= 6 THEN 'HIGH' ELSE 'MEDIUM' END,
      format('M%s earthquake - %s', q.mag, q.place),
      format('Magnitude %s, depth %s km, %s.', q.mag, round(q.depth_km::numeric, 1), q.place),
      jsonb_build_object('lat', q.latitude, 'lon', q.longitude, 'mag', q.mag, 'url', q.url)
    FROM earthquakes q
    WHERE q.mag >= min_mag AND q.event_time > now() - interval '24 hours'
    ON CONFLICT (alert_type, ref_key) DO NOTHING
    RETURNING alert_id, alert_type, severity, title, message
  ),
  airspace_alerts AS (
    INSERT INTO alerts (alert_type, ref_key, severity, title, message, payload)
    SELECT 'AIRSPACE', q.id, 'HIGH',
      format('%s aircraft within 300 km of the M%s quake', c.n, q.mag),
      format('%s airborne aircraft are within 300 km of the epicenter (%s).', c.n, q.place),
      jsonb_build_object('quake_id', q.id, 'aircraft', c.n)
    FROM earthquakes q
    CROSS JOIN LATERAL (
      SELECT count(*) AS n
      FROM flights_latest f
      WHERE NOT f.on_ground
        AND f.last_contact > now() - interval '10 minutes'
        AND f.geom IS NOT NULL
        AND q.geom IS NOT NULL
        AND ST_DWithin(f.geom, q.geom, 300000)
    ) c
    WHERE q.mag >= min_mag
      AND q.event_time > now() - interval '6 hours'
      AND c.n > 0
    ON CONFLICT (alert_type, ref_key) DO NOTHING
    RETURNING alert_id, alert_type, severity, title, message
  ),
  fire_alerts AS (
    INSERT INTO alerts (alert_type, ref_key, severity, title, message, payload)
    SELECT 'FIRE_CLUSTER',
      concat_ws(':',
        c.lat,
        c.lon,
        c.alert_date),
      'HIGH',
      format('%s fire detections in a 0.5 degree grid cell', c.n),
      format('%s high-confidence fire detections were observed near %s, %s.',
             c.n, round(c.lat::numeric, 3), round(c.lon::numeric, 3)),
      jsonb_build_object('detections', c.n, 'lat', c.lat, 'lon', c.lon)
    FROM (
      SELECT floor(latitude * 2) / 2 AS lat,
             floor(longitude * 2) / 2 AS lon,
             to_char(acq_datetime, 'YYYY-MM-DD') AS alert_date,
             count(*) AS n
      FROM fires
      WHERE acq_datetime > now() - interval '3 hours'
        AND confidence IN ('n', 'h')
      GROUP BY 1, 2, 3
      HAVING count(*) >= 25
    ) c
    ON CONFLICT (alert_type, ref_key) DO NOTHING
    RETURNING alert_id, alert_type, severity, title, message
  )
  SELECT alert_id, alert_type, severity, title, message FROM quake_alerts
  UNION ALL
  SELECT alert_id, alert_type, severity, title, message FROM airspace_alerts
  UNION ALL
  SELECT alert_id, alert_type, severity, title, message FROM fire_alerts;
END $$;
