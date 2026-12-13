-- Q1. Which countries bring the most revenue, and how much per customer?
-- Joins + aggregation + a share of total with a window function.
SELECT c.Country                                   AS country,
       COUNT(DISTINCT c.CustomerId)                AS customers,
       ROUND(SUM(i.Total), 2)                      AS revenue,
       ROUND(SUM(i.Total) / COUNT(DISTINCT c.CustomerId), 2) AS revenue_per_customer,
       ROUND(100.0 * SUM(i.Total) / SUM(SUM(i.Total)) OVER (), 1) AS share_pct
FROM Customer c
JOIN Invoice  i ON i.CustomerId = c.CustomerId
GROUP BY c.Country
ORDER BY revenue DESC
LIMIT 8;
