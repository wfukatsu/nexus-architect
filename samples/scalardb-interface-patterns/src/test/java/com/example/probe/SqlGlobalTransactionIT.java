package com.example.probe;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.scalar.db.api.BranchTransaction;
import com.scalar.db.api.GlobalTransaction;
import com.scalar.db.api.GlobalTransactionManager;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * E1-E4. The SQL route into a Microservice Transaction is ScalarDB's own JDBC driver
 * (jdbc:scalardb:) in GLOBAL_TRANSACTION mode, not the PostgreSQL frontend. The release notes
 * announce it and deployment-patterns-for-microservices.md still says SQL is unsupported; these
 * probes say which one the running version agrees with.
 */
@DisplayName("E. ScalarDB SQL (jdbc:scalardb:) in GLOBAL_TRANSACTION mode")
class SqlGlobalTransactionIT {

  static final String MODE = "GLOBAL_TRANSACTION";

  static GlobalTransactionManager orderService;

  @BeforeAll
  static void start() {
    Cluster.ensureSchema();
    orderService = Cluster.ORDER.newGlobalTransactionManager();
  }

  @AfterAll
  static void stop() {
    orderService.close();
  }

  static String insertStock(String itemId) {
    return "INSERT INTO inventory_svc.stock (item_id, quantity) VALUES ('" + itemId + "', 3)";
  }

  /** BEGIN returns the transaction ID that the other services' branches need. */
  static String begin(Statement s) throws SQLException {
    assertThat(s.execute("BEGIN")).as("BEGIN returns a result set").isTrue();
    try (ResultSet r = s.getResultSet()) {
      assertThat(r.next()).isTrue();
      return r.getString("transactionId");
    }
  }

  @Test
  @DisplayName("E1 BEGIN returns the transaction ID; a DML statement outside a branch is refused")
  void dmlNeedsABranch() throws Exception {
    try (Connection c = Cluster.INVENTORY.scalarDbSql(MODE);
        Statement s = c.createStatement()) {
      assertThat(begin(s)).isNotBlank();
      assertThatThrownBy(() -> s.execute(insertStock(Ids.next("e1-item"))))
          .isInstanceOf(SQLException.class)
          .hasMessageContaining("DB-SQL-10107");
      s.execute("ROLLBACK");
    }
  }

  @Test
  @DisplayName("E2 Two SQL connections: BEGIN on one, BEGIN BRANCH on the other, one COMMIT")
  void sqlBranchCommitsWithItsGlobalTransaction() throws Exception {
    String itemId = Ids.next("e2-item");
    try (Connection coordinator = Cluster.ORDER.scalarDbSql(MODE);
        Connection participant = Cluster.INVENTORY.scalarDbSql(MODE);
        Statement cs = coordinator.createStatement();
        Statement ps = participant.createStatement()) {
      String id = begin(cs);

      ps.execute("BEGIN BRANCH '" + id + "'");
      ps.execute(insertStock(itemId));
      ps.execute("END BRANCH WITH SUCCESS");
      assertThat(Cluster.INVENTORY.committed("stock", "item_id", itemId))
          .as("ending a branch commits nothing")
          .isEmpty();

      cs.execute("COMMIT");
    }
    assertThat(Cluster.INVENTORY.committed("stock", "item_id", itemId)).isPresent();
  }

  @Test
  @DisplayName("E3 A SQL branch joins a transaction that the CRUD API began, and commits with it")
  void sqlBranchJoinsACrudTransaction() throws Exception {
    String orderId = Ids.next("e3-order");
    String itemId = Ids.next("e3-item");

    GlobalTransaction global = orderService.begin();
    BranchTransaction orderBranch = orderService.beginBranch(global.getId());
    orderBranch.insert(MicroserviceTransactionIT.order(orderId));
    orderBranch.end(BranchTransaction.Status.SUCCESS);

    try (Connection participant = Cluster.INVENTORY.scalarDbSql(MODE);
        Statement ps = participant.createStatement()) {
      ps.execute("BEGIN BRANCH '" + global.getId() + "'");
      ps.execute(insertStock(itemId));
      ps.execute("END BRANCH WITH SUCCESS");
    }
    global.commit();

    assertThat(Cluster.ORDER.committed("orders", "order_id", orderId)).isPresent();
    assertThat(Cluster.INVENTORY.committed("stock", "item_id", itemId)).isPresent();
  }

  @Test
  @DisplayName("E4 A SQL branch is rolled back with the CRUD transaction it joined")
  void sqlBranchRollsBackWithACrudTransaction() throws Exception {
    String orderId = Ids.next("e4-order");
    String itemId = Ids.next("e4-item");

    GlobalTransaction global = orderService.begin();
    BranchTransaction orderBranch = orderService.beginBranch(global.getId());
    orderBranch.insert(MicroserviceTransactionIT.order(orderId));
    orderBranch.end(BranchTransaction.Status.SUCCESS);

    try (Connection participant = Cluster.INVENTORY.scalarDbSql(MODE);
        Statement ps = participant.createStatement()) {
      ps.execute("BEGIN BRANCH '" + global.getId() + "'");
      ps.execute(insertStock(itemId));
      ps.execute("END BRANCH WITH SUCCESS");
    }
    global.rollback();

    assertThat(Cluster.ORDER.committed("orders", "order_id", orderId)).isEmpty();
    assertThat(Cluster.INVENTORY.committed("stock", "item_id", itemId)).isEmpty();
  }
}
