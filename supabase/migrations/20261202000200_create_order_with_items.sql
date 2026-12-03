BEGIN;

CREATE FUNCTION public.create_order_with_items(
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
        status
    )
    VALUES (
        v_user_id,
        p_order ->> 'order_number',
        p_order ->> 'customer_name',
        p_order ->> 'customer_address',
        (p_order ->> 'order_date')::date,
        p_order ->> 'source_text',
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

REVOKE ALL PRIVILEGES
    ON FUNCTION public.create_order_with_items(jsonb, jsonb)
    FROM PUBLIC, anon, authenticated;

GRANT EXECUTE
    ON FUNCTION public.create_order_with_items(jsonb, jsonb)
    TO authenticated;

COMMIT;
