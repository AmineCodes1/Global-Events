SELECT
  (SELECT count(*) FROM flights_latest WHERE last_contact > now() - interval '5 minutes' AND NOT on_ground) AS aircraft,
  (SELECT count(*) FROM earthquakes WHERE event_time > now() - interval '24 hours') AS quakes,
  (SELECT coalesce(max(mag), 0) FROM earthquakes WHERE event_time > now() - interval '24 hours') AS max_magnitude,
  (SELECT count(*) FROM fires WHERE acq_datetime > now() - interval '24 hours') AS fires;
