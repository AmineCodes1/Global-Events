-- Add severity and discard incomplete earthquake records.
SELECT *,
       CASE
         WHEN mag >= 7 THEN 'major'
         WHEN mag >= 6 THEN 'strong'
         WHEN mag >= 4.5 THEN 'moderate'
         ELSE 'minor'
       END AS severity
FROM FLOWFILE
WHERE mag IS NOT NULL
  AND latitude IS NOT NULL
  AND longitude IS NOT NULL
