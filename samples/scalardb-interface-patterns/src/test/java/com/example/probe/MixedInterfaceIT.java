package com.example.probe;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.scalar.db.api.BranchTransaction;
import com.scalar.db.api.DistributedTransaction;
import com.scalar.db.api.DistributedTransactionManager;
import com.scalar.db.api.Get;
import com.scalar.db.api.GlobalTransaction;
import com.scalar.db.api.GlobalTransactionManager;
import com.scalar.db.api.Update;
import com.scalar.db.exception.transaction.CommitConflictException;
import com.scalar.db.io.Key;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.dao.CannotAcquireLockException;
import org.springframework.transaction.support.TransactionTemplate;

/**
 * C1-C7. What happens where the two interfaces meet: a PostgreSQL-frontend session is never part
 * of a Microservice Transaction, yet both interfaces work on the same rows and see each other's
 * conflicts.
 */
@SpringBootTest(classes = ProbeApplication.class)
@DisplayName("C. Where the PostgreSQL frontend and the Microservice Transaction API meet")
class MixedInterfaceIT {

  static GlobalTransactionManager orderService;
  static GlobalTransactionManager inventoryService;
  static DistributedTransactionManager crud;

  @Autowired TransactionTemplate tx;
  @Autowired StockRepository stockRepository;

  @BeforeAll
  static void start() {
    Cluster.ensureSchema();
    orderService = Cluster.ORDER.newGlobalTransactionManager();
    inventoryService = Cluster.INVENTORY.newGlobalTransactionManager();
    crud = Cluster.INVENTORY.newTransactionManager();
  }

  @AfterAll
  static void stop() {
    orderService.close();
    inventoryService.close();
    crud.close();
  }

  static Get stockRow(String itemId) {
    return Get.newBuilder()
        .namespace(Cluster.INVENTORY_NS)
        .table("stock")
        .partitionKey(Key.ofText("item_id", itemId))
        .build();
  }

  static Update stockQuantity(String itemId, int quantity) {
    return Update.newBuilder()
        .namespace(Cluster.INVENTORY_NS)
        .table("stock")
        .partitionKey(Key.ofText("item_id", itemId))
        .intValue("quantity", quantity)
        .build();
  }

  @Test
  @DisplayName(
      "C1 A JPA write made while a Microservice Transaction is open is not part of it:"
          + " it survives the rollback")
  void jpaWriteIsOutsideTheGlobalTransaction() throws Exception {
    String orderId = Ids.next("c1-order");
    String itemId = Ids.next("c1-item");

    GlobalTransaction global = orderService.begin();
    BranchTransaction orderBranch = orderService.beginBranch(global.getId());
    orderBranch.insert(MicroserviceTransactionIT.order(orderId));
    orderBranch.end(BranchTransaction.Status.SUCCESS);

    // The inventory service does "its part" through JPA instead of a branch.
    tx.executeWithoutResult(status -> stockRepository.save(new Stock(itemId, 5)));

    global.rollback();

    assertThat(Cluster.ORDER.committed("orders", "order_id", orderId)).isEmpty();
    assertThat(Cluster.INVENTORY.committed("stock", "item_id", itemId))
        .as("the JPA write committed on its own and was not rolled back with the order")
        .isPresent();
  }

  @Test
  @DisplayName(
      "C2 BEGIN BRANCH '<id>' over the PostgreSQL frontend is accepted but joins nothing:"
          + " the write survives the global rollback")
  void beginBranchOverPostgresDoesNotJoin() throws Exception {
    String itemId = Ids.next("c2-item");

    GlobalTransaction global = orderService.begin();
    try (Connection c = Cluster.INVENTORY.postgres();
        Statement s = c.createStatement()) {
      s.execute("BEGIN BRANCH '" + global.getId() + "'");
      s.execute("INSERT INTO stock (item_id, quantity) VALUES ('" + itemId + "', 1)");
      s.execute("END BRANCH WITH SUCCESS");
    }
    global.rollback();

    assertThat(Cluster.INVENTORY.committed("stock", "item_id", itemId))
        .as("the frontend read the statements as plain BEGIN and END (COMMIT)")
        .isPresent();
  }

  @Test
  @DisplayName("C3 A row written through JPA is read and updated by a branch, and JPA sees the result")
  void sameRowsBothWays() throws Exception {
    String itemId = Ids.next("c3-item");
    tx.executeWithoutResult(status -> stockRepository.save(new Stock(itemId, 10)));

    GlobalTransaction global = orderService.begin();
    BranchTransaction branch = inventoryService.beginBranch(global.getId());
    int before = branch.get(stockRow(itemId)).orElseThrow().getInt("quantity");
    branch.update(stockQuantity(itemId, before - 4));
    branch.end(BranchTransaction.Status.SUCCESS);
    global.commit();

    Integer after =
        tx.execute(status -> stockRepository.findById(itemId).orElseThrow().getQuantity());
    assertThat(before).isEqualTo(10);
    assertThat(after).isEqualTo(6);
  }

  @Test
  @DisplayName(
      "C4 A PostgreSQL session that loses to a CRUD transaction fails at COMMIT with SQLSTATE 40001")
  void postgresSessionLosesConflict() throws Exception {
    String itemId = Ids.next("c4-item");
    tx.executeWithoutResult(status -> stockRepository.save(new Stock(itemId, 10)));

    try (Connection c = Cluster.INVENTORY.postgres();
        Statement s = c.createStatement()) {
      c.setAutoCommit(false);
      try (ResultSet r =
          s.executeQuery("SELECT quantity FROM stock WHERE item_id = '" + itemId + "'")) {
        assertThat(r.next()).isTrue();
      }
      s.executeUpdate("UPDATE stock SET quantity = 9 WHERE item_id = '" + itemId + "'");

      DistributedTransaction winner = crud.begin();
      winner.get(stockRow(itemId));
      winner.update(stockQuantity(itemId, 5));
      winner.commit();

      assertThatThrownBy(c::commit)
          .isInstanceOfSatisfying(
              SQLException.class, e -> assertThat(e.getSQLState()).isEqualTo("40001"));
    }

    assertThat(Cluster.INVENTORY.committed("stock", "item_id", itemId))
        .hasValueSatisfying(row -> assertThat(row.getInt("quantity")).isEqualTo(5));
  }

  @Test
  @DisplayName(
      "C5 A CRUD transaction that loses to a PostgreSQL session fails at commit()"
          + " with CommitConflictException")
  void crudTransactionLosesConflict() throws Exception {
    String itemId = Ids.next("c5-item");
    tx.executeWithoutResult(status -> stockRepository.save(new Stock(itemId, 10)));

    DistributedTransaction loser = crud.begin();
    loser.get(stockRow(itemId));

    try (Connection c = Cluster.INVENTORY.postgres();
        Statement s = c.createStatement()) {
      s.executeUpdate("UPDATE stock SET quantity = 9 WHERE item_id = '" + itemId + "'");
    }

    loser.update(stockQuantity(itemId, 5));
    assertThatThrownBy(loser::commit).isInstanceOf(CommitConflictException.class);
    loser.rollback();

    assertThat(Cluster.INVENTORY.committed("stock", "item_id", itemId))
        .hasValueSatisfying(row -> assertThat(row.getInt("quantity")).isEqualTo(9));
  }

  @Test
  @DisplayName(
      "C6 Spring reports a lost conflict at commit as CannotAcquireLockException:"
          + " retry the whole transaction")
  void springTranslatesTheConflict() throws Exception {
    String itemId = Ids.next("c6-item");
    tx.executeWithoutResult(status -> stockRepository.save(new Stock(itemId, 10)));

    assertThatThrownBy(
            () ->
                tx.executeWithoutResult(
                    status -> {
                      Stock stock = stockRepository.findById(itemId).orElseThrow();
                      stock.setQuantity(9);
                      stockRepository.flush();
                      commitElsewhere(itemId, 5);
                    }))
        .isInstanceOf(CannotAcquireLockException.class)
        .hasRootCauseInstanceOf(SQLException.class);

    assertThat(Cluster.INVENTORY.committed("stock", "item_id", itemId))
        .hasValueSatisfying(row -> assertThat(row.getInt("quantity")).isEqualTo(5));
  }

  @Test
  @DisplayName(
      "C7 NUMERIC(10,2) written through the frontend reads as a scaled BIGINT through the"
          + " CRUD API: 19.90 is 1990")
  void numericIsScaledForCrudClients() throws Exception {
    String orderId = Ids.next("c7-order");
    try (Connection c = Cluster.ORDER.postgres();
        Statement s = c.createStatement()) {
      s.executeUpdate(
          "INSERT INTO orders (order_id, item_id, quantity, status, amount) VALUES ('"
              + orderId
              + "', 'apple', 1, 'PLACED', 19.90)");
    }

    assertThat(Cluster.ORDER.committed("orders", "order_id", orderId))
        .hasValueSatisfying(row -> assertThat(row.getBigInt("amount")).isEqualTo(1990L));
  }

  private static void commitElsewhere(String itemId, int quantity) {
    try {
      DistributedTransaction other = crud.begin();
      other.get(stockRow(itemId));
      other.update(stockQuantity(itemId, quantity));
      other.commit();
    } catch (Exception e) {
      throw new IllegalStateException(e);
    }
  }
}
