BEGIN;

-- Existing orders have no recorded source, so leave it unknown.
ALTER TABLE public.orders
    ADD COLUMN source_type text CHECK (source_type IN ('email', 'pdf'));

CREATE TABLE public.order_extraction_attempts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    succeeded boolean NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.order_extraction_attempts ENABLE ROW LEVEL SECURITY;

REVOKE ALL PRIVILEGES ON TABLE public.order_extraction_attempts
    FROM PUBLIC, anon, authenticated;
GRANT SELECT ON TABLE public.order_extraction_attempts TO authenticated;
GRANT INSERT (succeeded) ON TABLE public.order_extraction_attempts TO authenticated;

CREATE POLICY extraction_attempts_select_authenticated
    ON public.order_extraction_attempts FOR SELECT TO authenticated
    USING ((SELECT auth.uid()) IS NOT NULL);

CREATE POLICY extraction_attempts_insert_authenticated
    ON public.order_extraction_attempts FOR INSERT TO authenticated
    WITH CHECK ((SELECT auth.uid()) IS NOT NULL);

CREATE OR REPLACE FUNCTION public.create_order_with_items(
    p_order jsonb,
    p_items jsonb
)
RETURNS uuid
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    v_user_id uuid := auth.uid();
    v_order_id uuid;
BEGIN
    IF v_user_id IS NULL THEN
        RAISE EXCEPTION 'Authentication required'
            USING ERRCODE = '42501';
    END IF;

    IF pg_catalog.jsonb_typeof(p_order) IS DISTINCT FROM 'object' THEN
        RAISE EXCEPTION 'p_order must be a JSON object'
            USING ERRCODE = '22023';
    END IF;

    IF pg_catalog.jsonb_typeof(p_items) IS DISTINCT FROM 'array' THEN
        RAISE EXCEPTION 'p_items must be a JSON array'
            USING ERRCODE = '22023';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_catalog.jsonb_array_elements(p_items) AS item(value)
        WHERE pg_catalog.jsonb_typeof(item.value) IS DISTINCT FROM 'object'
    ) THEN
        RAISE EXCEPTION 'p_items must contain only JSON objects'
            USING ERRCODE = '22023';
    END IF;

    INSERT INTO public.orders (
        created_by,
        order_number,
        customer_name,
        customer_address,
        order_date,
        source_text,
        source_type,
        status
    )
    VALUES (
        v_user_id,
        p_order ->> 'order_number',
        p_order ->> 'customer_name',
        p_order ->> 'customer_address',
        (p_order ->> 'order_date')::date,
        p_order ->> 'source_text',
        p_order ->> 'source_type',
        CASE
            WHEN p_order ? 'status' THEN p_order ->> 'status'
            ELSE 'needs_review'
        END
    )
    RETURNING id INTO v_order_id;

    -- Unhandled errors keep the order and all its items atomic.
    INSERT INTO public.order_items (
        order_id,
        line_number,
        product_code,
        description,
        quantity,
        unit
    )
    SELECT
        v_order_id,
        item.position::integer,
        item.value ->> 'product_code',
        item.value ->> 'description',
        (item.value ->> 'quantity')::numeric,
        item.value ->> 'unit'
    FROM pg_catalog.jsonb_array_elements(p_items)
        WITH ORDINALITY AS item(value, position);

    RETURN v_order_id;
END;
$$;

CREATE FUNCTION public.get_order_dashboard_kpis()
RETURNS jsonb
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = ''
AS $$
    WITH boundaries AS (
        SELECT
            pg_catalog.now() AS as_of,
            (pg_catalog.now() AT TIME ZONE 'Europe/Berlin')::date AS local_day
    ),
    order_counts AS (
        SELECT
            count(*) AS total_orders,
            count(*) FILTER (
                WHERE created_at >= (local_day::timestamp AT TIME ZONE 'Europe/Berlin')
                  AND created_at <= as_of
            ) AS orders_today,
            count(*) FILTER (WHERE status = 'needs_review') AS needs_review,
            count(*) FILTER (
                WHERE status = 'needs_review' AND created_at < as_of - interval '24 hours'
            ) AS awaiting_review_over_24_hours,
            count(DISTINCT created_by) FILTER (
                WHERE created_at >= as_of - interval '720 hours' AND created_at <= as_of
            ) AS submitting_employees_30d,
            count(*) FILTER (WHERE source_type = 'email') AS email_orders,
            count(*) FILTER (WHERE source_type = 'pdf') AS pdf_orders,
            count(*) FILTER (WHERE source_type IS NULL) AS unknown_source_orders
        FROM public.orders
        CROSS JOIN boundaries
    ),
    oldest AS (
        SELECT
            order_number,
            greatest(0, floor(extract(epoch FROM as_of - created_at)))::bigint AS wait_seconds
        FROM public.orders
        CROSS JOIN boundaries
        WHERE status = 'needs_review'
        ORDER BY created_at, id
        LIMIT 1
    ),
    normalized_references AS (
        SELECT
            lower(regexp_replace(customer_name, '^[[:space:]]+|[[:space:]]+$', '', 'g')) AS customer,
            lower(regexp_replace(order_number, '^[[:space:]]+|[[:space:]]+$', '', 'g')) AS reference
        FROM public.orders
    ),
    duplicates AS (
        SELECT customer, reference
        FROM normalized_references
        WHERE customer <> '' AND reference <> ''
        GROUP BY customer, reference
        HAVING count(*) > 1
    ),
    attempts AS (
        SELECT
            count(*) AS extraction_attempts,
            count(*) FILTER (WHERE succeeded) AS successful_extractions
        FROM public.order_extraction_attempts
    )
    SELECT pg_catalog.jsonb_build_object(
        'total_orders', order_counts.total_orders,
        'orders_today', order_counts.orders_today,
        'needs_review', order_counts.needs_review,
        'awaiting_review_over_24_hours', order_counts.awaiting_review_over_24_hours,
        'submitting_employees_30d', order_counts.submitting_employees_30d,
        'email_orders', order_counts.email_orders,
        'pdf_orders', order_counts.pdf_orders,
        'unknown_source_orders', order_counts.unknown_source_orders,
        'oldest_awaiting_review', (
            SELECT pg_catalog.jsonb_build_object('order_number', order_number, 'wait_seconds', wait_seconds)
            FROM oldest
        ),
        'possible_duplicate_groups', (SELECT count(*) FROM duplicates),
        'extraction_attempts', attempts.extraction_attempts,
        'successful_extractions', attempts.successful_extractions
    )
    FROM order_counts
    CROSS JOIN attempts;
$$;

REVOKE ALL PRIVILEGES ON FUNCTION public.get_order_dashboard_kpis()
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_order_dashboard_kpis() TO authenticated;

COMMIT;
