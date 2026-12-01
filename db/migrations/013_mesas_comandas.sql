-- =============================================================================
-- 013 - Mesas y comandas (atención presencial). Al cerrar la cuenta, cada línea de la
--       comanda se convierte en una fila de `sales` (source = 'MESA', order_id = comanda):
--       el trigger trg_sales_inventory descuenta el stock igual que en una venta manual.
-- Ejecutar en: Supabase Dashboard -> SQL Editor, DESPUES de 001-012.
-- Debe ejecutarse ANTES de desplegar el backend que la usa (sin ella /api/tables da 500).
-- =============================================================================
BEGIN;

-- 1. Mesas. El estado (disponible / ocupada / por cobrar) NO se guarda: sale de la comanda activa.
CREATE TABLE dining_tables (
    id           uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id  uuid        NOT NULL REFERENCES businesses (id),
    location_id  uuid,                                  -- sede; NULL = sin sede
    name         text        NOT NULL CHECK (length(trim(name)) > 0),
    seats        integer     CHECK (seats > 0),         -- puestos; NULL = sin definir
    is_active    boolean     NOT NULL DEFAULT true,     -- borrado lógico: conserva el historial
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, id),
    CONSTRAINT fk_dining_tables_location FOREIGN KEY (business_id, location_id)
        REFERENCES business_locations (business_id, id)
);
-- Nombre único por negocio y sede entre mesas activas.
CREATE UNIQUE INDEX ux_dining_tables_name_active ON dining_tables
    (business_id, COALESCE(location_id, '00000000-0000-0000-0000-000000000000'::uuid), lower(name))
    WHERE is_active;
CREATE TRIGGER trg_dining_tables_updated BEFORE UPDATE ON dining_tables
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- 2. Comandas (cuentas). OPEN = ocupada, BILLING = por cobrar, CLOSED = convertida en ventas.
CREATE TABLE orders (
    id           uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id  uuid        NOT NULL REFERENCES businesses (id),
    table_id     uuid        NOT NULL,
    status       text        NOT NULL DEFAULT 'OPEN'
                 CHECK (status IN ('OPEN', 'BILLING', 'CLOSED', 'CANCELLED')),
    opened_by    uuid        REFERENCES users (id),
    opened_at    timestamptz NOT NULL DEFAULT now(),
    closed_by    uuid        REFERENCES users (id),
    closed_at    timestamptz,                           -- cierre o cancelación
    UNIQUE (business_id, id),
    FOREIGN KEY (business_id, table_id) REFERENCES dining_tables (business_id, id),
    CONSTRAINT orders_closed_consistency CHECK ((status IN ('OPEN', 'BILLING')) = (closed_at IS NULL))
);
-- Una sola comanda activa por mesa (dos meseros abriendo a la vez: el segundo recibe 409).
CREATE UNIQUE INDEX ux_orders_table_active ON orders (table_id) WHERE status IN ('OPEN', 'BILLING');
CREATE INDEX ix_orders_business_status ON orders (business_id, status);

-- 3. Líneas de la comanda. unit_price se fija al agregar (precio vigente, con su descuento si lo tiene).
CREATE TABLE order_items (
    id           uuid          PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id  uuid          NOT NULL,
    order_id     uuid          NOT NULL,
    product_id   uuid          NOT NULL,
    quantity     integer       NOT NULL CHECK (quantity > 0),
    unit_price   numeric(12,2) NOT NULL CHECK (unit_price >= 0),
    notes        text,                                  -- p. ej. «sin cebolla»
    created_by   uuid          REFERENCES users (id),
    created_at   timestamptz   NOT NULL DEFAULT now(),
    updated_at   timestamptz   NOT NULL DEFAULT now(),
    FOREIGN KEY (business_id, order_id)   REFERENCES orders   (business_id, id) ON DELETE CASCADE,
    FOREIGN KEY (business_id, product_id) REFERENCES products (business_id, id)
);
CREATE INDEX ix_order_items_order   ON order_items (order_id);
CREATE INDEX ix_order_items_product ON order_items (business_id, product_id);
CREATE TRIGGER trg_order_items_updated BEFORE UPDATE ON order_items
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- 4. Ventas generadas por el cierre de una comanda.
ALTER TABLE sales ADD COLUMN order_id uuid;
ALTER TABLE sales ADD CONSTRAINT fk_sales_order
    FOREIGN KEY (business_id, order_id) REFERENCES orders (business_id, id);
CREATE INDEX ix_sales_order ON sales (order_id) WHERE order_id IS NOT NULL;
ALTER TABLE sales DROP CONSTRAINT sales_source_check;
ALTER TABLE sales ADD CONSTRAINT sales_source_check
    CHECK (source IN ('MANUAL', 'CSV', 'DEMO', 'MESA'));

-- 5. Solo el backend accede (ver sección 9 de schema.sql).
ALTER TABLE dining_tables ENABLE ROW LEVEL SECURITY;
ALTER TABLE orders        ENABLE ROW LEVEL SECURITY;
ALTER TABLE order_items   ENABLE ROW LEVEL SECURITY;
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE ALL ON dining_tables, orders, order_items FROM anon;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        REVOKE ALL ON dining_tables, orders, order_items FROM authenticated;
    END IF;
END;
$$;

COMMIT;
