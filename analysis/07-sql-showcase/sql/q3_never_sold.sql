-- Q3. How much of the catalog has never sold?
-- Anti-join: tracks with no invoice line.
SELECT COUNT(*)                     AS tracks,
       COUNT(*) - COUNT(il.TrackId) AS never_sold,
       ROUND(100.0 * (COUNT(*) - COUNT(il.TrackId)) / COUNT(*), 1) AS never_sold_pct
FROM Track t
LEFT JOIN (SELECT DISTINCT TrackId FROM InvoiceLine) il
       ON il.TrackId = t.TrackId;
