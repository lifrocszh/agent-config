-- Orders per thousand block, for the pick-wave planner.
SELECT CAST(substr(order_id, 4) AS INTEGER) / 1000 AS block, count(*) AS orders
FROM shipped_orders
GROUP BY block
ORDER BY block;
