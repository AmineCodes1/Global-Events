INSTALL azure;
LOAD azure;

-- Credentials are supplied at runtime through CREATE SECRET in lake_report.py.
-- Flights per continent over the available silver partitions
SELECT continent, count(*) AS records
FROM read_parquet('abfss://silver/opensky/dt=*/hour=*/*.parquet')
GROUP BY continent
ORDER BY records DESC;

-- Biggest earthquakes captured by the pipeline
SELECT id, mag, place, to_timestamp(event_time_epoch_ms / 1000) AS event_time
FROM read_parquet('abfss://silver/usgs/dt=*/hour=*/*.parquet')
ORDER BY mag DESC
LIMIT 10;

-- Fire hotspot grid
SELECT round(latitude) AS lat,
       round(longitude) AS lon,
       count(*) AS detections,
       round(sum(frp)) AS total_frp
FROM read_parquet('abfss://silver/firms/dt=*/hour=*/*.parquet')
GROUP BY 1, 2
ORDER BY detections DESC
LIMIT 15;
