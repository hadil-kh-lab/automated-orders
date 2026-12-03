BEGIN;

-- Aggregate the full period in the database, independent of the order list row limit.
CREATE FUNCTION public.get_order_dashboard_report(p_start_date date, p_end_date date)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = ''
AS $$
BEGIN
    IF p_start_date IS NULL OR p_end_date IS NULL
       OR p_start_date > p_end_date
       OR p_end_date > (pg_catalog.now() AT TIME ZONE 'Europe/Berlin')::date
       OR p_end_date - p_start_date >= 3660 THEN
        RAISE EXCEPTION 'Choose a date range of up to 10 years ending on or before today'
            USING ERRCODE = '22023';
    END IF;

    RETURN (
        WITH boundaries AS (
            SELECT
                pg_catalog.now() AS as_of,
                p_start_date::timestamp AT TIME ZONE 'Europe/Berlin' AS starts_at,
                (p_end_date + 1)::timestamp AT TIME ZONE 'Europe/Berlin' AS ends_at
        ),
        period_orders AS MATERIALIZED (
            SELECT o.*
            FROM public.orders o CROSS JOIN boundaries b
            WHERE o.created_at >= b.starts_at AND o.created_at < b.ends_at
              AND o.created_at <= b.as_of
        ),
        order_counts AS (
            SELECT
                count(*) AS total_orders,
                count(*) FILTER (WHERE status = 'completed') AS completed_orders,
                count(*) FILTER (WHERE status = 'needs_review') AS needs_review,
                count(*) FILTER (
                    WHERE status = 'needs_review' AND created_at < as_of - interval '24 hours'
                ) AS awaiting_review_over_24_hours,
                count(DISTINCT created_by) AS submitting_employees,
                count(*) FILTER (WHERE source_type = 'email') AS email_orders,
                count(*) FILTER (WHERE source_type = 'pdf') AS pdf_orders,
                count(*) FILTER (WHERE source_type IS NULL) AS unknown_source_orders
            FROM period_orders CROSS JOIN boundaries
        ),
        oldest AS (
            SELECT order_number,
                greatest(0, floor(extract(epoch FROM as_of - created_at)))::bigint AS wait_seconds
            FROM period_orders CROSS JOIN boundaries
            WHERE status = 'needs_review'
            ORDER BY created_at, id LIMIT 1
        ),
        normalized_references AS (
            SELECT
                lower(regexp_replace(customer_name, '^[[:space:]]+|[[:space:]]+$', '', 'g')) AS customer,
                lower(regexp_replace(order_number, '^[[:space:]]+|[[:space:]]+$', '', 'g')) AS reference
            FROM period_orders
        ),
        duplicates AS (
            SELECT customer, reference FROM normalized_references
            WHERE customer <> '' AND reference <> ''
            GROUP BY customer, reference HAVING count(*) > 1
        ),
        attempts AS (
            SELECT count(*) AS extraction_attempts,
                count(*) FILTER (WHERE succeeded) AS successful_extractions
            FROM public.order_extraction_attempts CROSS JOIN boundaries
            WHERE created_at >= starts_at AND created_at < ends_at AND created_at <= as_of
        ),
        daily_counts AS (
            SELECT (created_at AT TIME ZONE 'Europe/Berlin')::date AS day, count(*) AS count
            FROM period_orders GROUP BY 1
        ),
        days AS (
            SELECT p_start_date + offset_day AS day
            FROM pg_catalog.generate_series(0, p_end_date - p_start_date) AS offset_day
        )
        SELECT pg_catalog.jsonb_build_object(
            'kpis', pg_catalog.to_jsonb(order_counts) || pg_catalog.to_jsonb(attempts) ||
                pg_catalog.jsonb_build_object(
                    'oldest_awaiting_review', (
                        SELECT pg_catalog.jsonb_build_object('order_number', order_number, 'wait_seconds', wait_seconds)
                        FROM oldest
                    ),
                    'possible_duplicate_groups', (SELECT count(*) FROM duplicates)
                ),
            'order_trend', (
                SELECT pg_catalog.jsonb_agg(
                    pg_catalog.jsonb_build_object('date', days.day, 'count', coalesce(daily_counts.count, 0))
                    ORDER BY days.day
                )
                FROM days LEFT JOIN daily_counts ON daily_counts.day = days.day
            )
        ) FROM order_counts CROSS JOIN attempts
    );
END;
$$;

REVOKE ALL PRIVILEGES ON FUNCTION public.get_order_dashboard_report(date, date)
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_order_dashboard_report(date, date) TO authenticated;

COMMIT;
