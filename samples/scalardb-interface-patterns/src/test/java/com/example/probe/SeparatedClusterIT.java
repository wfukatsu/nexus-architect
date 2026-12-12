package com.example.probe;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import com.scalar.db.api.BranchTransaction;
import com.scalar.db.api.DistributedTransaction;
import com.scalar.db.api.DistributedTransactionManager;
import com.scalar.db.api.Get;
import com.scalar.db.api.GlobalTransaction;
import com.scalar.db.api.GlobalTransactionManager;
import com.scalar.db.io.Key;
import java.sql.Connection;
import java.sql.SQLException;
import java.sql.Statement;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * F1-F3. What makes the separated-cluster pattern a different deployment: each cluster reaches
 * only its own service's data, and the Transaction Coordinator is what puts two clusters' branches
 * in one transaction. Skipped on the shared-cluster pattern, where one node serves both services.
 */
@DisplayName("F. Separated clusters and the Transaction Coordinator")
class SeparatedClusterIT {

  @BeforeAll
  static void schema() {
    assumeTrue(Cluster.SEPARATED, "runs on the separated-cluster pattern only");
    Cluster.ensureSchema();
  }

  @Test
  @DisplayName("F1 The order service's cluster cannot read the inventory service's table")
  void aClusterReachesOnlyItsOwnData() throws Exception {
    DistributedTransactionManager orderCluster = Cluster.ORDER.newTransactionManager();
    try {
      DistributedTransaction tx = orderCluster.begin();
      assertThatThrownBy(
              () ->
                  tx.get(
                      Get.newBuilder()
                          .namespace(Cluster.INVENTORY_NS)
                          .table("stock")
                          .partitionKey(Key.ofText("item_id", "any"))
                          .build()))
          .isInstanceOf(IllegalArgumentException.class)
          .hasMessageContaining("DB-CORE-10016");
      tx.rollback();
    } finally {
      orderCluster.close();
    }
  }

  @Test
  @DisplayName(
      "F2 The order service's PostgreSQL frontend cannot read the inventory service's table")
  void aFrontendReachesOnlyItsOwnData() throws Exception {
    try (Connection c = Cluster.ORDER.postgres();
        Statement s = c.createStatement()) {
      assertThatThrownBy(() -> s.executeQuery("SELECT * FROM inventory_svc.stock"))
          .isInstanceOfSatisfying(
              SQLException.class, e -> assertThat(e.getSQLState()).isEqualTo("42P01"));
    }
  }

  @Test
  @DisplayName(
      "F3 Without the Transaction Coordinator setting, a branch on the other cluster cannot"
          + " join the transaction")
  void theCoordinatorIsWhatJoinsTheClusters() throws Exception {
    GlobalTransactionManager order = Cluster.ORDER.newGlobalTransactionManagerWithoutCoordinator();
    GlobalTransactionManager inventory =
        Cluster.INVENTORY.newGlobalTransactionManagerWithoutCoordinator();
    try {
      GlobalTransaction global = order.begin();
      assertThatThrownBy(
              () -> {
                BranchTransaction branch = inventory.beginBranch(global.getId());
                branch.insert(MicroserviceTransactionIT.stock(Ids.next("f3-item"), 1));
                branch.end(BranchTransaction.Status.SUCCESS);
              })
          .as("the inventory cluster has never heard of the order cluster's transaction")
          .hasMessageContaining("DB-CLUSTER-20001");
      global.rollback();
    } finally {
      order.close();
      inventory.close();
    }
  }
}
