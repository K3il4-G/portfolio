-- Q2. Does the catalog match what customers buy?
-- Share of tracks in the catalog vs share of tracks sold, by genre.
WITH catalog AS (
    SELECT GenreId, COUNT(*) AS tracks
    FROM Track
    GROUP BY GenreId
),
sold AS (
    SELECT t.GenreId, SUM(il.Quantity) AS units
    FROM InvoiceLine il
    JOIN Track t ON t.TrackId = il.TrackId
    GROUP BY t.GenreId
)
SELECT g.Name                                      AS genre,
       c.tracks                                    AS tracks_in_catalog,
       ROUND(100.0 * c.tracks / SUM(c.tracks) OVER (), 1)  AS catalog_pct,
       COALESCE(s.units, 0)                        AS units_sold,
       ROUND(100.0 * COALESCE(s.units, 0)
             / SUM(COALESCE(s.units, 0)) OVER (), 1)        AS sales_pct
FROM catalog c
JOIN Genre g     ON g.GenreId = c.GenreId
LEFT JOIN sold s ON s.GenreId = c.GenreId
ORDER BY c.tracks DESC
LIMIT 10;
