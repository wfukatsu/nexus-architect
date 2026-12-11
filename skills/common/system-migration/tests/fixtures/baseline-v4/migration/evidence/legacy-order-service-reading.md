# Reading of OrderService (legacy)

- `OrderService.cancel` sets `orders.status = 'X'` and adds each line's quantity back to `stock.qty`.
- `FaxNotifier.send` is called after commit when `customers.fax_no` is not null.
- Nothing in the code base calls `ReconcileBatch` — it is started by a scheduler outside the repository.
