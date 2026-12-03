BEGIN;

ALTER TABLE public.orders
    DROP CONSTRAINT orders_source_type_check,
    ADD CONSTRAINT orders_source_type_check
        CHECK (source_type IN ('email', 'pdf', 'demo'));

COMMIT;
