-- Q4. How does each sales support agent perform, and who do they report to?
-- Self-join on Employee for the manager; revenue per customer handled.
SELECT e.FirstName || ' ' || e.LastName          AS agent,
       m.FirstName || ' ' || m.LastName          AS manager,
       e.HireDate                                AS hired,
       COUNT(DISTINCT c.CustomerId)              AS customers,
       COUNT(i.InvoiceId)                        AS invoices,
       ROUND(SUM(i.Total), 2)                    AS revenue,
       ROUND(SUM(i.Total) / COUNT(DISTINCT c.CustomerId), 2) AS revenue_per_customer
FROM Employee e
LEFT JOIN Employee m ON m.EmployeeId = e.ReportsTo
JOIN Customer c      ON c.SupportRepId = e.EmployeeId
JOIN Invoice  i      ON i.CustomerId = c.CustomerId
GROUP BY e.EmployeeId
ORDER BY revenue DESC;
