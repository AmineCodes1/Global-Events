-- World-map flight markers, capped for presentation performance.
SELECT latitude, longitude, callsign, baro_altitude_m
FROM flights_latest
WHERE last_contact > now() - interval '5 minutes'
  AND NOT on_ground
  AND ('$continent' = 'All' OR continent = '$continent')
LIMIT 4000;
