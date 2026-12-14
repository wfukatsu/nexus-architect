package com.example.probe;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import com.example.probe.InterruptedCommitIT.Interrupted;
import com.example.probe.InterruptedCommitIT.Step;
import com.scalar.db.api.BranchTransaction;
import com.scalar.db.api.GlobalTransaction;
import com.scalar.db.api.GlobalTransactionManager;
import com.scalar.db.exception.transaction.UnknownTransactionStatusException;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * K1-K6. The separated clusters with a database server per service and a third for the
 * Coordinator tables, and the loss of one of the three. K2 to K4 lose a server inside a commit, at
 * a step a lock holds it at (see Backend and group H); K5 and K6 commit while a server is down.
 * The separated-dbs pattern only: they kill containers of the stack `run.sh` started.
 */
@DisplayName("K. A database server per service, and the loss of one")
class DatabaseLossIT {

  @BeforeAll
  static void schema() {
    assumeTrue(Cluster.SEPARATE_DATABASES, "runs on the separated-dbs pattern only");
    Cluster.ensureSchema();
  }

  @Test
  @DisplayName(
      "K1 Each service's rows are on its own database server and nowhere else, and the"
          + " Coordinator table is on the third server only")
  void eachServerHoldsItsOwnData() throws Exception {
    String orderId = Ids.next("k1-order");
    String itemId = Ids.next("k1-item");
    GlobalTransactionManager orderService = Cluster.ORDER.newGlobalTransactionManager();
    GlobalTransactionManager inventoryService = Cluster.INVENTORY.newGlobalTransactionManager();
    String transactionId;
    try {
      GlobalTransaction global = orderService.begin();
      transactionId = global.getId();
      BranchTransaction orderBranch = orderService.beginBranch(global.getId());
      orderBranch.insert(MicroserviceTransactionIT.order(orderId));
      orderBranch.end(BranchTransaction.Status.SUCCESS);
      BranchTransaction inventoryBranch = inventoryService.beginBranch(global.getId());
      inventoryBranch.insert(MicroserviceTransactionIT.stock(itemId, 5));
      inventoryBranch.end(BranchTransaction.Status.SUCCESS);
      global.commit();
    } finally {
      orderService.close();
      inventoryService.close();
    }

    assertThat(Backend.recordState("order_db", "order_svc.orders", "order_id", orderId))
        .as("the order is on the order service's server")
        .contains(Backend.COMMITTED);
    assertThat(Backend.recordState("inventory_db", "inventory_svc.stock", "item_id", itemId))
        .as("the stock row is on the inventory service's server")
        .contains(Backend.COMMITTED);
    assertThat(Backend.coordinatorState(transactionId))
        .as("the transaction's state is on the Coordinator tables' server")
        .contains(Backend.COMMITTED);
    assertThat(schemas("order_db")).contains(Cluster.ORDER_NS).doesNotContain(Cluster.INVENTORY_NS, "coordinator");
    assertThat(schemas("inventory_db")).contains(Cluster.INVENTORY_NS).doesNotContain(Cluster.ORDER_NS, "coordinator");
    assertThat(schemas("coordinator_db")).contains("coordinator").doesNotContain(Cluster.ORDER_NS, Cluster.INVENTORY_NS);
  }

  @Test
  @DisplayName(
      "K2 A participant's database server lost after both clusters prepared: commit() returns"
          + " success, the other service's row is there at once and the lost server's row on"
          + " the first read after it is back")
  void aParticipantsDatabaseLostAfterPrepareDoesNotStopTheCommit() throws Exception {
    String container = InterruptedCommitIT.containerOf("inventory-db");
    Interrupted tx;
    try {
      tx = InterruptedCommitIT.interruptCommit(container, Step.PREPARED, false, "k2");
      assertThat(tx.failure()).as("commit() returned without an exception").isNull();
      assertThat(tx.coordinatorState()).as("the commit state is written").contains(Backend.COMMITTED);
      assertThat(tx.orderRecord())
          .as("the order record is committed while the inventory service's server is down")
          .contains(Backend.COMMITTED);
      assertThat(Cluster.ORDER.committed("orders", "order_id", tx.orderId())).isPresent();
    } finally {
      InterruptedCommitIT.docker("start", container);
    }
    assertThat(awaitState("inventory_db", "inventory_svc.stock", "item_id", tx.itemId()))
        .as("the server came back with the record as it was left: prepared")
        .contains(Backend.PREPARED);
    assertThat(InterruptedCommitIT.awaitSettled(Cluster.INVENTORY, "stock", "item_id", tx.itemId()))
        .as("the first read commits the prepared record")
        .isPresent();
    InterruptedCommitIT.awaitCrossClusterCommit();
  }

  @Test
  @DisplayName(
      "K3 The Coordinator tables' server lost while the commit state is being written: commit()"
          + " throws UnknownTransactionStatusException, and once the server is back the first"
          + " read aborts the transaction: neither service holds a row")
  void theCoordinatorTablesLostBeforeTheCommitStateAbortsTheTransaction() throws Exception {
    String container = InterruptedCommitIT.containerOf("coordinator-db");
    Interrupted tx;
    try {
      tx = InterruptedCommitIT.interruptCommit(container, Step.PREPARED, false, "k3");
      assertThat(tx.failure())
          .as("the caller cannot tell whether the transaction committed")
          .isInstanceOf(UnknownTransactionStatusException.class);
      assertThat(tx.orderRecord()).as("the order record is left prepared").contains(Backend.PREPARED);
      assertThat(tx.stockRecord()).as("the stock record is left prepared").contains(Backend.PREPARED);
    } finally {
      InterruptedCommitIT.docker("start", container);
    }
    assertThat(awaitState("coordinator_db", "coordinator.state", "tx_id", tx.transactionId()))
        .as("the write that was waiting when the server was lost is not there")
        .isEmpty();
    assertThat(InterruptedCommitIT.awaitSettled(Cluster.ORDER, "orders", "order_id", tx.orderId()))
        .as("the transaction was aborted: no order")
        .isEmpty();
    assertThat(InterruptedCommitIT.awaitSettled(Cluster.INVENTORY, "stock", "item_id", tx.itemId()))
        .as("and no stock row")
        .isEmpty();
    assertThat(Backend.coordinatorState(tx.transactionId())).contains(Backend.ABORTED);
    InterruptedCommitIT.awaitCrossClusterCommit();
  }

  @Test
  @DisplayName(
      "K4 The Coordinator tables' server lost after the commit state is written: commit()"
          + " returns success, and both rows are read while that server is still down")
  void theCoordinatorTablesLostAfterTheCommitStateLeaveACommittedTransaction() throws Exception {
    String container = InterruptedCommitIT.containerOf("coordinator-db");
    try {
      Interrupted tx = InterruptedCommitIT.interruptCommit(container, Step.COMMIT_STATE_WRITTEN, false, "k4");
      assertThat(tx.failure()).as("commit() returned without an exception").isNull();
      assertThat(tx.orderRecord()).contains(Backend.COMMITTED);
      assertThat(tx.stockRecord()).contains(Backend.COMMITTED);
      assertThat(Cluster.ORDER.committedByTheClusterAlone("orders", "order_id", tx.orderId()))
          .as("a committed record is read without the Coordinator table")
          .isPresent();
      assertThat(Cluster.INVENTORY.committedByTheClusterAlone("stock", "item_id", tx.itemId())).isPresent();
    } finally {
      InterruptedCommitIT.docker("start", container);
    }
    InterruptedCommitIT.awaitCrossClusterCommit();
  }

  @Test
  @DisplayName(
      "K5 With the other service's database server down, a service's own transaction through"
          + " its PostgreSQL frontend commits")
  void aServiceCommitsWithoutTheOtherServicesDatabase() throws Exception {
    String container = InterruptedCommitIT.containerOf("inventory-db");
    String orderId = Ids.next("k5");
    InterruptedCommitIT.docker("kill", container);
    try {
      insertOrder(orderId);
      assertThat(Cluster.ORDER.committedByTheClusterAlone("orders", "order_id", orderId)).isPresent();
    } finally {
      InterruptedCommitIT.docker("start", container);
    }
    InterruptedCommitIT.awaitCrossClusterCommit();
  }

  @Test
  @DisplayName(
      "K6 With the Coordinator tables' server down, a service's own transaction does not commit"
          + " either: the PostgreSQL frontend answers SQLSTATE 40003 (DB-CORE-40003, the"
          + " coordinator status is unknown), and once the server is back the row is not there")
  void nothingCommitsWithoutTheCoordinatorTables() throws Exception {
    String container = InterruptedCommitIT.containerOf("coordinator-db");
    String orderId = Ids.next("k6");
    InterruptedCommitIT.docker("kill", container);
    try {
      long from = System.nanoTime();
      assertThatThrownBy(() -> insertOrder(orderId))
          .isInstanceOfSatisfying(
              SQLException.class,
              e -> assertThat(e.getSQLState()).as("statement completion unknown").isEqualTo("40003"))
          .hasMessageContaining("DB-CORE-40003");
      System.out.println(
          "K6 the commit failed after " + TimeUnit.NANOSECONDS.toSeconds(System.nanoTime() - from) + " s");
    } finally {
      InterruptedCommitIT.docker("start", container);
    }
    assertThat(InterruptedCommitIT.awaitSettled(Cluster.ORDER, "orders", "order_id", orderId))
        .as("the status was unknown to the caller; the transaction did not commit")
        .isEmpty();
    InterruptedCommitIT.awaitCrossClusterCommit();
  }

  private static void insertOrder(String orderId) throws SQLException {
    try (Connection connection = Cluster.ORDER.postgres();
        Statement statement = connection.createStatement()) {
      statement.execute(
          "INSERT INTO orders (order_id, item_id, quantity, status) VALUES ('"
              + orderId + "', 'apple', 1, 'PLACED')");
    }
  }

  /** The record's state once its server answers again, for up to a minute. */
  private static Optional<Integer> awaitState(String database, String table, String keyColumn, String key)
      throws Exception {
    SQLException last = null;
    for (int attempt = 0; attempt < 60; attempt++) {
      try {
        return Backend.recordState(database, table, keyColumn, key);
      } catch (SQLException e) {
        last = e;
        TimeUnit.SECONDS.sleep(1);
      }
    }
    throw new IllegalStateException(database + " did not come back within a minute", last);
  }

  private static List<String> schemas(String database) throws SQLException {
    List<String> names = new ArrayList<>();
    try (Connection connection = Backend.open(database);
        Statement statement = connection.createStatement();
        ResultSet rows = statement.executeQuery("SELECT schema_name FROM information_schema.schemata")) {
      while (rows.next()) {
        names.add(rows.getString(1));
      }
    }
    return names;
  }
}
