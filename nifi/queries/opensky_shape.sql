-- Rename OpenSky array fields to the Postgres-shaped record fields.
SELECT icao24,
       TRIM(callsign) AS callsign,
       origin_country,
       continent,
       longitude,
       latitude,
       baro_altitude AS baro_altitude_m,
       geo_altitude AS geo_altitude_m,
       velocity AS velocity_ms,
       true_track AS heading_deg,
       vertical_rate AS vertical_rate_ms,
       on_ground,
       squawk,
       last_contact_epoch
FROM FLOWFILE
