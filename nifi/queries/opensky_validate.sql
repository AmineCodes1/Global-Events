-- Keep only complete flight records before the database and lake fan-out.
SELECT * FROM FLOWFILE
WHERE latitude IS NOT NULL
  AND longitude IS NOT NULL
  AND icao24 IS NOT NULL
