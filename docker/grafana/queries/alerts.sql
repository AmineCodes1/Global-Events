SELECT created_at, severity, alert_type, title, message
FROM alerts
ORDER BY created_at DESC
LIMIT 10;
