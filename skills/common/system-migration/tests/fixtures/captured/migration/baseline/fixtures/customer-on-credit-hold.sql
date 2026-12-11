-- Initial state: a customer on credit hold and a stocked item. Synthetic rows.
INSERT INTO customers (customer_id, name, credit_status, fax_number) VALUES ('C-200', 'Customer Two Hundred', 'H', NULL);
INSERT INTO items (item_id, unit_price, stock) VALUES ('A-1', 3.335, 5000);
