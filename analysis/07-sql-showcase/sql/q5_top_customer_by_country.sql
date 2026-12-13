-- Q5. Who is the top customer in each of the biggest markets?
-- Ranking inside each country with RANK() OVER (PARTITION BY ...).
WITH spend AS (
    SELECT c.Country, c.FirstName || ' ' || c.LastName AS customer,
           ROUND(SUM(i.Total), 2) AS spent,
           RANK() OVER (PARTITION BY c.Country ORDER BY SUM(i.Total) DESC) AS rnk,
           COUNT(*) OVER (PARTITION BY c.Country)                         AS customers_in_country
    FROM Customer c
    JOIN Invoice i ON i.CustomerId = c.CustomerId
    GROUP BY c.CustomerId
)
SELECT Country AS country, customer, spent, customers_in_country
FROM spend
WHERE rnk = 1 AND customers_in_country >= 3
ORDER BY spent DESC;
