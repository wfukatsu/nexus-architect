-- Initial state: two units of A-1 in stock. Synthetic rows.
INSERT INTO customers (customer_id, name, credit_status, fax_number) VALUES ('C-100', 'Customer One Hundred', 'A', NULL);
INSERT INTO items (item_id, unit_price, stock) VALUES ('A-1', 3.335, 2);
