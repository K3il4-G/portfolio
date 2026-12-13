-- Q6. How is revenue trending?
-- LAG() gives the change on the year before; a running SUM() OVER gives the total to date.
WITH yearly AS (
    SELECT CAST(strftime('%Y', InvoiceDate) AS INTEGER) AS year,
           COUNT(*)              AS invoices,
           ROUND(SUM(Total), 2)  AS revenue
    FROM Invoice
    GROUP BY year
)
SELECT year, invoices, revenue,
       ROUND(100.0 * (revenue - LAG(revenue) OVER (ORDER BY year)) / LAG(revenue) OVER (ORDER BY year), 1) AS change_pct,
       ROUND(SUM(revenue) OVER (ORDER BY year), 2) AS running_total
FROM yearly
ORDER BY year;
