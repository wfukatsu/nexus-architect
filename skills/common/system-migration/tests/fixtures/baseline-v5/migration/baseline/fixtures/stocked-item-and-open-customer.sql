-- Initial state: one customer in good standing, one stocked item, one placed order.
-- Synthetic rows written for the baseline; nothing here was copied from a live system.
INSERT INTO customers (customer_id, name, credit_status, fax_number) VALUES ('C-100', 'Customer One Hundred', 'A', NULL);
INSERT INTO items (item_id, unit_price, stock) VALUES ('A-1', 3.335, 5000);
INSERT INTO orders (order_id, customer_id, status, total) VALUES (9001, 'C-100', 'N', 10.00);
INSERT INTO order_lines (order_id, item_id, qty) VALUES (9001, 'A-1', 3);
