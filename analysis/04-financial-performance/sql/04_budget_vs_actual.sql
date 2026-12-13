-- =====================================================================
-- 04 · Budget vs actual, profit and loss, USA Operations
--
--   * The general ledger (FactFinance) has budgets for 12 periods only,
--     December 2010 to November 2011. Actuals are compared on exactly
--     those posting dates.
--   * USA Operations = its five US divisions, all reported in US dollars,
--     so no currency conversion is needed.
--   * The chart of accounts is a tree. A recursive query walks each
--     posting account up to its profit-and-loss line (Net Sales, Cost of
--     Sales, Operating Expenses) and its expense group.
-- =====================================================================

WITH RECURSIVE tree AS (
  -- start from every account, then climb one parent per step
  SELECT AccountKey AS leaf, AccountKey AS node, ParentAccountKey AS parent, 0 AS depth
  FROM DimAccount
  UNION ALL
  SELECT t.leaf, a.AccountKey, a.ParentAccountKey, t.depth + 1
  FROM tree t
  JOIN DimAccount a ON a.AccountKey = t.parent
),
mapped AS (
  SELECT
    leaf,
    MAX(CASE WHEN node IN (50, 55, 58) THEN node END)          AS pl_key,
    MAX(CASE WHEN node IN (59, 63, 64, 70, 73, 74, 75, 78, 79, 87) THEN node END) AS group_key
  FROM tree
  GROUP BY leaf
),
periods AS (
  SELECT DISTINCT DateKey FROM FactFinance WHERE ScenarioKey = 2
)
SELECT
  pl.AccountDescription                                         AS pl_line,
  COALESCE(g.AccountDescription, a.AccountDescription)          AS line_group,
  a.AccountDescription                                          AS account,
  a.Operator                                                    AS sign,
  ROUND(SUM(CASE WHEN f.ScenarioKey = 1 THEN f.Amount ELSE 0 END), 2) AS actual,
  ROUND(SUM(CASE WHEN f.ScenarioKey = 2 THEN f.Amount ELSE 0 END), 2) AS budget
FROM FactFinance f
JOIN periods p      ON p.DateKey = f.DateKey
JOIN mapped m       ON m.leaf = f.AccountKey
JOIN DimAccount a   ON a.AccountKey = f.AccountKey
JOIN DimAccount pl  ON pl.AccountKey = m.pl_key
LEFT JOIN DimAccount g ON g.AccountKey = m.group_key
WHERE f.OrganizationKey IN (SELECT OrganizationKey FROM DimOrganization WHERE ParentOrganizationKey = 14)
GROUP BY pl.AccountDescription, line_group, a.AccountDescription, a.Operator
ORDER BY pl.AccountDescription, line_group, account;
