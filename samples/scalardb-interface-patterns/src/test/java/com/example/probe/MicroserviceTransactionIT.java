package com.example.probe;

import static org.assertj.core.api.Assertions.assertThat;

import com.scalar.db.api.BranchTransaction;
import com.scalar.db.api.GlobalTransaction;
import com.scalar.db.api.GlobalTransactionManager;
import com.scalar.db.api.Insert;
import com.scalar.db.io.Key;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * B1-B2. A use case that spans services runs on the Microservice Transaction API. Each service
 * has its own manager and writes only its own namespace; the tables are the ones the PostgreSQL
 * frontend created.
 */
@DisplayName("B. Cross-service transactions on the Microservice Transaction API")
class MicroserviceTransactionIT {

  static GlobalTransactionManager orderService;
  static GlobalTransactionManager inventoryService;

  @BeforeAll
  static void start() {
    Cluster.ensureSchema();
    orderService = Cluster.ORDER.newGlobalTransactionManager();
    inventoryService = Cluster.INVENTORY.newGlobalTransactionManager();
  }

  @AfterAll
  static void stop() {
    orderService.close();
    inventoryService.close();
  }

  static Insert order(String orderId) {
    return Insert.newBuilder()
        .namespace(Cluster.ORDER_NS)
        .table("orders")
        .partitionKey(Key.ofText("order_id", orderId))
        .textValue("item_id", "apple")
        .intValue("quantity", 1)
        .textValue("status", "PLACED")
        .build();
  }

  static Insert stock(String itemId, int quantity) {
    return Insert.newBuilder()
        .namespace(Cluster.INVENTORY_NS)
        .table("stock")
        .partitionKey(Key.ofText("item_id", itemId))
        .intValue("quantity", quantity)
        .build();
  }

  @Test
  @DisplayName("B1 Two services' branches commit as one transaction")
  void branchesCommitTogether() throws Exception {
    String orderId = Ids.next("b1-order");
    String itemId = Ids.next("b1-item");

    GlobalTransaction global = orderService.begin();
    BranchTransaction orderBranch = orderService.beginBranch(global.getId());
    orderBranch.insert(order(orderId));
    orderBranch.end(BranchTransaction.Status.SUCCESS);

    BranchTransaction inventoryBranch = inventoryService.beginBranch(global.getId());
    inventoryBranch.insert(stock(itemId, 5));
    inventoryBranch.end(BranchTransaction.Status.SUCCESS);

    assertThat(Cluster.ORDER.committed("orders", "order_id", orderId))
        .as("ending a branch commits nothing")
        .isEmpty();

    global.commit();

    assertThat(Cluster.ORDER.committed("orders", "order_id", orderId)).isPresent();
    assertThat(Cluster.INVENTORY.committed("stock", "item_id", itemId)).isPresent();
  }

  @Test
  @DisplayName("B2 One failed branch and a rollback leave no row in either service")
  void failedBranchRollsBackBoth() throws Exception {
    String orderId = Ids.next("b2-order");
    String itemId = Ids.next("b2-item");

    GlobalTransaction global = orderService.begin();
    BranchTransaction orderBranch = orderService.beginBranch(global.getId());
    orderBranch.insert(order(orderId));
    orderBranch.end(BranchTransaction.Status.SUCCESS);

    BranchTransaction inventoryBranch = inventoryService.beginBranch(global.getId());
    inventoryBranch.insert(stock(itemId, 5));
    inventoryBranch.end(BranchTransaction.Status.FAILURE);

    global.rollback();

    assertThat(Cluster.ORDER.committed("orders", "order_id", orderId)).isEmpty();
    assertThat(Cluster.INVENTORY.committed("stock", "item_id", itemId)).isEmpty();
  }
}
