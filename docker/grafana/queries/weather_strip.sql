SELECT city, temperature_c, wind_speed_ms, precipitation_mm, weather_code, ingested_at
FROM weather_current
WHERE location_id IN ('casablanca','london','new-york','tokyo','cape-town','dubai')
ORDER BY city;
