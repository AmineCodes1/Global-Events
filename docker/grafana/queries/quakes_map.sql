-- Quake markers sized and coloured by magnitude.
SELECT latitude, longitude, mag, place
FROM earthquakes
WHERE event_time > now() - interval '24 hours';
