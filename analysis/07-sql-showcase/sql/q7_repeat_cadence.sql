-- Q7. How often do customers come back?
-- Days between each customer's purchases, from LAG() over their invoices.
WITH gaps AS (
    SELECT CustomerId,
           julianday(InvoiceDate)
             - julianday(LAG(InvoiceDate) OVER (PARTITION BY CustomerId ORDER BY InvoiceDate)) AS days_since_last
    FROM Invoice
)
SELECT CAST(days_since_last AS INTEGER) AS days_between_purchases,
       COUNT(*)                         AS repeat_purchases,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS share_pct
FROM gaps
WHERE days_since_last IS NOT NULL
GROUP BY days_between_purchases
ORDER BY repeat_purchases DESC
LIMIT 6;
