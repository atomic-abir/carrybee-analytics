-- =====================================================================
-- Q4. Top 3 Delivery Men per Delivery City
-- Engine: SQLite 3 (window functions require SQLite >= 3.25)
--
-- Assumptions (documented):
--  * "Performing" = number of successfully delivered orders
--    (order_status = 'Delivery') within that delivery_city.
--  * A delivery man can appear in several cities if he delivered there.
--  * Tie-breaking is deterministic: delivered count DESC, then delivery
--    success rate in that city DESC, then delivery_man_id ASC. ROW_NUMBER()
--    therefore returns exactly 3 rows per city. DENSE_RANK on the delivered
--    count alone is also returned so genuine ties stay visible.
-- =====================================================================

-- @query: main
WITH city_dm AS (
    SELECT
        o.delivery_city,
        o.delivery_man_id,
        dm.name                          AS delivery_man_name,
        SUM(o.order_status = 'Delivery') AS delivered_orders,
        COUNT(*)                         AS assigned_orders
    FROM orders o
    JOIN delivery_men dm ON dm.id = o.delivery_man_id
    GROUP BY o.delivery_city, o.delivery_man_id, dm.name
),
ranked AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY delivery_city
                           ORDER BY delivered_orders DESC,
                                    1.0 * delivered_orders / assigned_orders DESC,
                                    delivery_man_id ASC)            AS city_rank,
        DENSE_RANK() OVER (PARTITION BY delivery_city
                           ORDER BY delivered_orders DESC)          AS dense_rank_by_count
    FROM city_dm
    WHERE delivered_orders > 0
)
SELECT
    delivery_city,
    city_rank,
    delivery_man_id,
    delivery_man_name,
    delivered_orders                                               AS total_delivered_orders,
    assigned_orders,
    ROUND(100.0 * delivered_orders / assigned_orders, 2)           AS success_rate_pct,
    dense_rank_by_count
FROM ranked
WHERE city_rank <= 3
ORDER BY delivery_city, city_rank;
