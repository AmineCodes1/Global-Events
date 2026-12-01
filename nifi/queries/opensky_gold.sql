-- One row per continent for each flight batch.
SELECT continent,
       COUNT(*) AS flights,
       AVG(velocity_ms) AS avg_velocity_ms,
       MAX(baro_altitude_m) AS max_altitude_m,
       MAX(last_contact_epoch) AS batch_epoch
FROM FLOWFILE
WHERE on_ground = false
GROUP BY continent
