CREATE TABLE IF NOT EXISTS orders (
    order_id VARCHAR(18) PRIMARY KEY,
    status VARCHAR(20) NOT NULL DEFAULT 'NEW',
    name VARCHAR(120) NOT NULL,
    phone VARCHAR(40) NOT NULL,
    email VARCHAR(160),
    order_type VARCHAR(60) NOT NULL,
    product VARCHAR(80) NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity >= 1 AND quantity <= 1000),
    event_date DATE,
    fulfillment VARCHAR(40) NOT NULL,
    message VARCHAR(2000),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_orders_status
    ON orders (status);

CREATE INDEX IF NOT EXISTS idx_orders_created_at
    ON orders (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_orders_event_date
    ON orders (event_date);
