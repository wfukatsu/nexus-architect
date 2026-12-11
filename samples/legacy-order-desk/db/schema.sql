CREATE TABLE customers (customer_id VARCHAR2(10) PRIMARY KEY, credit_status CHAR(1), fax_no VARCHAR2(20));
CREATE TABLE prices (sku VARCHAR2(10) PRIMARY KEY, unit_price NUMBER(10,3));
CREATE TABLE stock (sku VARCHAR2(10) PRIMARY KEY, qty NUMBER(10));
CREATE TABLE orders (order_no VARCHAR2(12) PRIMARY KEY, customer_id VARCHAR2(10), total NUMBER(12,2), status CHAR(1));
CREATE TABLE order_lines (order_no VARCHAR2(12), sku VARCHAR2(10), qty NUMBER(10), unit_price NUMBER(10,3));
CREATE TABLE order_audit (order_no VARCHAR2(12), old_status CHAR(1), new_status CHAR(1), changed_at DATE);
