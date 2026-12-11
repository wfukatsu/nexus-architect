# Reading of triggers, configuration and roles (legacy)

- `trg_order_audit` writes one `order_audit` row for every change of `orders.status`.
- `trg_stock_not_negative` raises ORA-20001 when an update would leave `stock.qty` below zero.
- `OrderService.create` takes 5% off the total when the quantity is 1000 or more, and refuses a customer whose `credit_status` is `H`.
- `config/app.properties` sets `rounding.mode=HALF_UP`; no class reads the key, and `OrderService.create` rounds with `RoundingMode.HALF_DOWN`.
- `/admin/reprice` is the only action restricted to a role (`order-admin`).
