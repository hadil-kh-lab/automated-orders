BEGIN;

-- Single-company access assumes accounts are created or invited by an administrator.
-- Public sign-up and anonymous sign-in must remain disabled in Supabase Auth.
-- Under this assumption, all authenticated users are employees sharing all orders.

CREATE TABLE public.orders (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_by uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id),
    order_number text,
    customer_name text,
    customer_address text,
    order_date date,
    source_text text, -- Original input text.
    status text NOT NULL DEFAULT 'needs_review',
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT orders_status_check CHECK (
        status IN ('pending', 'processing', 'needs_review', 'completed', 'failed')
    )
);

CREATE TABLE public.order_items (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id uuid NOT NULL REFERENCES public.orders(id) ON DELETE CASCADE,
    line_number integer NOT NULL,
    product_code text,
    description text,
    unit text,
    quantity numeric,
    CONSTRAINT order_items_line_number_check CHECK (line_number > 0),
    CONSTRAINT order_items_quantity_check CHECK (quantity > 0),
    CONSTRAINT order_items_order_line_unique UNIQUE (order_id, line_number)
);

CREATE INDEX orders_created_by_idx ON public.orders (created_by);
CREATE INDEX orders_created_at_idx ON public.orders (created_at DESC);
CREATE INDEX orders_status_created_at_idx ON public.orders (status, created_at DESC);
-- The unique (order_id, line_number) index also supports item lookups by order_id.

ALTER TABLE public.orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.order_items ENABLE ROW LEVEL SECURITY;

REVOKE ALL PRIVILEGES ON TABLE public.orders, public.order_items
    FROM PUBLIC, anon, authenticated;

GRANT USAGE ON SCHEMA public TO authenticated;
GRANT SELECT, INSERT ON TABLE public.orders, public.order_items TO authenticated;

-- Employees may edit business fields, but cannot change identity or audit columns.
GRANT UPDATE (
    order_number,
    customer_name,
    customer_address,
    order_date,
    source_text,
    status
) ON TABLE public.orders TO authenticated;

GRANT UPDATE (
    line_number,
    product_code,
    description,
    unit,
    quantity
) ON TABLE public.order_items TO authenticated;

CREATE POLICY orders_select_authenticated
    ON public.orders
    FOR SELECT
    TO authenticated
    USING (true);

CREATE POLICY orders_insert_authenticated
    ON public.orders
    FOR INSERT
    TO authenticated
    WITH CHECK (created_by = (SELECT auth.uid()));

CREATE POLICY orders_update_authenticated
    ON public.orders
    FOR UPDATE
    TO authenticated
    USING (true)
    WITH CHECK (true);

CREATE POLICY order_items_select_authenticated
    ON public.order_items
    FOR SELECT
    TO authenticated
    USING (true);

CREATE POLICY order_items_insert_authenticated
    ON public.order_items
    FOR INSERT
    TO authenticated
    WITH CHECK (true);

CREATE POLICY order_items_update_authenticated
    ON public.order_items
    FOR UPDATE
    TO authenticated
    USING (true)
    WITH CHECK (true);

COMMIT;
