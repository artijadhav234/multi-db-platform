-- Oracle reporting tables (the "warehouse"), filled by the ETL job.
-- The API creates them automatically on first use and ignores "already exists" errors.
-- One statement per block, each ended with a semicolon.

CREATE TABLE sales_daily (
    sale_date     DATE          NOT NULL,
    category      VARCHAR2(60)  NOT NULL,
    revenue       NUMBER(12,2)  NOT NULL,
    units         NUMBER(10)    NOT NULL,
    orders_count  NUMBER(10)    NOT NULL,
    CONSTRAINT pk_sales_daily PRIMARY KEY (sale_date, category)
);

CREATE TABLE customer_summary (
    user_id          NUMBER(10)    PRIMARY KEY,
    name             VARCHAR2(100) NOT NULL,
    country          VARCHAR2(60),
    orders_count     NUMBER(10)    NOT NULL,
    total_spent      NUMBER(12,2)  NOT NULL,
    last_order_date  DATE
);

CREATE TABLE etl_runs (
    run_id       NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_at       TIMESTAMP DEFAULT SYSTIMESTAMP,
    rows_loaded  NUMBER(10),
    status       VARCHAR2(20)
);
