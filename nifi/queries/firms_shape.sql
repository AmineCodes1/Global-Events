-- Filter and normalize FIRMS detections.
SELECT CAST(latitude AS DOUBLE) AS latitude,
       CAST(longitude AS DOUBLE) AS longitude,
       CAST(bright_ti4 AS DOUBLE) AS brightness,
       CAST(frp AS DOUBLE) AS frp,
       confidence,
       satellite,
       daynight,
       acq_date,
       CAST(acq_time AS VARCHAR) AS acq_time,
       CASE
         WHEN CAST(frp AS DOUBLE) >= 100 THEN 'extreme'
         WHEN CAST(frp AS DOUBLE) >= 20 THEN 'high'
         WHEN CAST(frp AS DOUBLE) >= 5 THEN 'moderate'
         ELSE 'low'
       END AS frp_class
FROM FLOWFILE
WHERE confidence IN ('n', 'h')
  AND CAST(latitude AS DOUBLE) IS NOT NULL
  AND CAST(longitude AS DOUBLE) IS NOT NULL
