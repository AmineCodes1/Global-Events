-- Fire heatmap weighted by FRP.
SELECT latitude, longitude, frp
FROM fires
WHERE acq_datetime > now() - interval '24 hours';
