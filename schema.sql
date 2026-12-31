CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'NEW',
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT,
    order_type TEXT NOT NULL,
    product TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (
        quantity >= 1 AND quantity <= 1000
    ),
    event_date TEXT,
    fulfillment TEXT NOT NULL,
    message TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_orders_status
    ON orders (status);

CREATE INDEX IF NOT EXISTS idx_orders_created_at
    ON orders (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_orders_event_date
    ON orders (event_date);


CREATE TABLE IF NOT EXISTS seller_accounts (
    seller_id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    account_status TEXT NOT NULL DEFAULT 'PENDING' CHECK (
        account_status IN ('PENDING', 'ACTIVE', 'SUSPENDED')
    ),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (seller_id)
        REFERENCES sellers (seller_id)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_seller_accounts_status
    ON seller_accounts (account_status);

CREATE TABLE IF NOT EXISTS sellers (
    seller_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    location TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT,
    messenger_url TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sellers_name
    ON sellers (name);


CREATE TABLE IF NOT EXISTS products (
    product_id TEXT PRIMARY KEY,
    seller_id TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    price REAL NOT NULL CHECK (
        price >= 0 AND price <= 10000000
    ),
    category TEXT NOT NULL,
    available_quantity INTEGER NOT NULL CHECK (
        available_quantity >= 0 AND available_quantity <= 1000000
    ),
    fulfillment TEXT NOT NULL,
    available INTEGER NOT NULL DEFAULT 1 CHECK (
        available IN (0, 1)
    ),
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (
        status IN ('PENDING', 'APPROVED', 'REJECTED')
    ),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (seller_id)
        REFERENCES sellers (seller_id)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_products_seller_id
    ON products (seller_id);

CREATE INDEX IF NOT EXISTS idx_products_status
    ON products (status);

CREATE INDEX IF NOT EXISTS idx_products_category
    ON products (category);

CREATE INDEX IF NOT EXISTS idx_products_created_at
    ON products (created_at DESC);


CREATE TABLE IF NOT EXISTS product_images (
    image_id TEXT PRIMARY KEY,
    product_id TEXT NOT NULL,
    image_url TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0 CHECK (
        sort_order >= 0 AND sort_order <= 7
    ),
    is_primary INTEGER NOT NULL DEFAULT 0 CHECK (
        is_primary IN (0, 1)
    ),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (product_id)
        REFERENCES products (product_id)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_product_images_product_id
    ON product_images (product_id);

CREATE INDEX IF NOT EXISTS idx_product_images_sort_order
    ON product_images (product_id, sort_order);
