# legacy-order-desk

A deliberately small legacy system with no automated tests, used as the input of the system-migration
skills (`/architect:discover-behaviors` onward) and as the source the fixture under
`skills/common/system-migration/tests/fixtures/baseline/` points at.

It is not meant to be built or run: it is what a discovery pass has to read. What it hides on purpose:

| Where | What a discovery pass should find |
|---|---|
| `web/WEB-INF/struts-config.xml` | three actions, one of them (`/admin/reprice`) restricted to a role |
| `web/order-entry.jsp` | the order entry screen and its cancel link |
| `src/order/OrderService.java` | totals rounded half down; a bulk discount that applies from 1000 units (a rare branch); an order on a credit-hold customer refused; a failed payment rolling the order back |
| `src/order/FaxNotifier.java` | a fax sent after commit — a side effect no screen shows |
| `db/triggers.sql` | an audit row written by a trigger, and stock refused below zero |
| `batch/ReconcileBatch.java` | a batch nothing in the repository starts — the scheduler is elsewhere |
| `config/app.properties` | `rounding.mode=HALF_UP`, which the code never reads — the configuration and the code disagree |
| `config/roles.xml` | the roles the actions check |

There is no test directory, no scheduler definition and no runtime log in the repository.
