SELECT DISTINCT ON (source)
       source,
       status,
       records,
       bytes,
       batch_at
FROM pipeline_metrics
ORDER BY source, batch_at DESC;
